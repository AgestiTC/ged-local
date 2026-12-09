"""
Plan GED-dossiers, lot 3 — la proposition depuis un document ou un jalon. Données fictives.
Sur SQLite seule la recherche par les mots joue (le sens est vérifié sur une pile jetable).
"""
import uuid

import pytest

from models.document import Document
from models.dossier import DossierThematique, Ressource
from models.jalon import Jalon
from models.metadata import MetadonneeIA
from services import episodes_ged, propositions_ged
from tests.test_episodes_ged import _item, client  # noqa: F401 — fixture réutilisée


async def _deux_dossiers(db):
    parent = DossierThematique(id=uuid.uuid4(), titre="Devenir parent", slug="devenir-parent")
    autre = DossierThematique(id=uuid.uuid4(), titre="Jardin", slug="jardin")
    db.add_all([parent, autre])
    await db.flush()
    nid = Ressource(id=uuid.uuid4(), dossier_id=parent.id, titre="Le Nid", type="podcast")
    potager = Ressource(id=uuid.uuid4(), dossier_id=autre.id, titre="Potager", type="podcast")
    db.add_all([nid, potager])
    await db.flush()
    await episodes_ged.enregistrer(db, nid.id, [_item("ep1", "Le sommeil 0-3 mois")])
    await episodes_ged.enregistrer(db, potager.id, [_item("ep2", "Le sommeil des graines")])
    j = Jalon(id=uuid.uuid4(), dossier_id=parent.id, mois=8, titre="Sommeil", categorie="preparation")
    db.add(j)
    await db.commit()
    return parent, j


def test_texte_document_court_et_lisible():
    doc = Document(nom="compte-rendu_echo_T2.pdf", chemin="/x", extension="pdf", hash_sha256="0")
    meta = MetadonneeIA(categorie="Santé", tags=["grossesse", "échographie"], resume="mot " * 500)
    t = propositions_ged.texte_document(doc, meta)
    assert t.startswith("compte rendu echo T2 Santé grossesse échographie")
    assert len(t) <= propositions_ged.MAX_TEXTE
    assert propositions_ged.texte_document(doc, None) == "compte rendu echo T2"


@pytest.mark.asyncio
async def test_un_jalon_ne_propose_que_son_dossier(db_session):
    _p, j = await _deux_dossiers(db_session)
    res = await propositions_ged.pour_jalon(db_session, j.id)
    assert [e["titre"] for e in res["episodes"]] == ["Le sommeil 0-3 mois"]


@pytest.mark.asyncio
async def test_un_document_propose_dans_tous_les_dossiers(db_session):
    await _deux_dossiers(db_session)
    doc = Document(id=uuid.uuid4(), nom="sommeil.pdf", chemin="/docs/sommeil.pdf", extension="pdf",
                   hash_sha256="a" * 64)
    db_session.add(doc)
    await db_session.commit()
    res = await propositions_ged.pour_document(db_session, doc.id)
    assert sorted(e["titre"] for e in res["episodes"]) == ["Le sommeil 0-3 mois", "Le sommeil des graines"]
    assert res["ressources"] == []


@pytest.mark.asyncio
async def test_rien_a_proposer_rend_des_listes_vides(db_session):
    res = await propositions_ged.proposer("   ", db_session)
    assert res["ressources"] == [] and res["episodes"] == []


@pytest.mark.asyncio
async def test_routes_propositions(client, db_session):  # noqa: F811
    _p, j = await _deux_dossiers(db_session)
    async with client as c:
        r = await c.get(f"/api/dossiers/jalons/{j.id}/propositions")
        inconnu = await c.get(f"/api/documents/{uuid.uuid4()}/propositions")
        invalide = await c.get("/api/dossiers/jalons/pas-un-id/propositions")
    assert r.status_code == 200 and [e["titre"] for e in r.json()["episodes"]] == ["Le sommeil 0-3 mois"]
    assert inconnu.status_code == 404 and invalide.status_code == 400


def _r(titre, p, pertinent=False):
    return {"titre": titre, "pertinence": p, "pertinent": pertinent}


def test_le_filtre_garde_le_meilleur_et_ce_qui_le_suit_de_pres():
    # Mesuré sur PostgreSQL : le texte du jalon met le bon épisode à 72, le suivant à 62.
    assert [r["titre"] for r in propositions_ged.retenir([_r("chambre", 72), _r("sommeil", 62)], 0.65)] == ["chambre"]
    # Titre seul : tout « bébé » dépasse 0,72 — seuls les deux plus proches restent.
    res = propositions_ged.retenir([_r("chambre", 83, True), _r("sommeil", 81, True), _r("allaitement", 75, True)], 0.65)
    assert [r["titre"] for r in res] == ["chambre", "sommeil"]


def test_le_filtre_refuse_sous_le_seuil_bas():
    assert propositions_ged.retenir([_r("loin", 60)], 0.65) == []
    # Pertinent par les mots mais cosinus sous la marge du meilleur : écarté (filtre relatif).
    assert [r["titre"] for r in propositions_ged.retenir([_r("haut", 85), _r("mot", 70, True)], 0.65)] == ["haut"]
    # Sans cosinus (IA indisponible, SQLite), le match par les mots fait foi.
    assert [r["titre"] for r in propositions_ged.retenir([_r("mot", None, True), _r("non", None)], 0.65)] == ["mot"]


@pytest.mark.asyncio
async def test_sans_ia_le_repli_cherche_le_titre_court(db_session):
    """Le texte long d'un jalon n'a pas tous ses mots dans un titre d'épisode : le repli prend son titre,
    et un mot commun suffit (« Améliorer le sommeil » trouve « Le sommeil 0-3 mois »)."""
    parent, _j = await _deux_dossiers(db_session)
    j = Jalon(id=uuid.uuid4(), dossier_id=parent.id, mois=8, titre="Améliorer le sommeil",
              detail="Lit, matelas ferme, gigoteuse", categorie="preparation")
    db_session.add(j)
    await db_session.commit()
    res = await propositions_ged.pour_jalon(db_session, j.id)
    assert res["par_le_sens"] is False
    assert [e["titre"] for e in res["episodes"]] == ["Le sommeil 0-3 mois"]


@pytest.mark.asyncio
async def test_une_erreur_rend_une_proposition_vide(db_session):
    from unittest.mock import AsyncMock, patch
    with patch("services.ressources_ged.rechercher_ressources", AsyncMock(side_effect=RuntimeError("x"))):
        res = await propositions_ged.proposer("sommeil", db_session)
    assert res == {"requete": "sommeil", "par_le_sens": False, "ressources": [], "episodes": []}
