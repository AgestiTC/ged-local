"""
Plan GED-dossiers, lot 1 — les ressources des Dossiers trouvables depuis la recherche de la GED.
Données fictives seulement. La recherche PAR LE SENS demande PostgreSQL (vérifiée sur une pile
jetable) ; ici : le texte indexé, la recherche par les mots, l'indexation et les routes.
"""
import uuid
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from models.dossier import DossierThematique, Ressource
from models.vecteur_dossier import VecteurDossier
from services import ressources_ged


def _ressource(dossier, titre, **kw):
    return Ressource(id=uuid.uuid4(), dossier_id=dossier.id, titre=titre, type=kw.pop("type", "podcast"), **kw)


async def _famille(db):
    parent = DossierThematique(id=uuid.uuid4(), titre="Devenir parent", slug="devenir-parent")
    enfant = DossierThematique(id=uuid.uuid4(), titre="0-1 an", slug="zero-un-an", parent_id=parent.id)
    autre = DossierThematique(id=uuid.uuid4(), titre="Jardin", slug="jardin")
    db.add_all([parent, enfant, autre])
    await db.flush()
    r1 = _ressource(parent, "La Matrescence", auteur="Studio fictif",
                    note="Le podcast qui raconte la naissance d'une mère.", tags=["maternité"])
    r2 = _ressource(enfant, "Le Nid", note="Sommeil du nourrisson et premiers mois.")
    r3 = _ressource(autre, "Potager facile", type="livre", note="Semer des tomates.")
    db.add_all([r1, r2, r3])
    await db.commit()
    return parent, enfant, autre, r1, r2, r3


class FauxEmbeddings:
    """Service d'embeddings sans réseau : une ligne par texte, avec un préfixe 1024-d constant (un calcul
    réussi ; un préfixe absent n'est pas écrit — cf. test_un_prefixe_absent_n_est_pas_compte_indexe)."""

    def __init__(self, petit=True):
        self.appels: list[str] = []
        self.petit = "[0.5]" if petit else None   # SQLite ne lie pas une liste : un texte suffit ici

    async def calculer(self, texte):
        self.appels.append(texte)
        return [(0, texte, [0.0], self.petit, ressources_ged._modele())]


# ── Texte indexé ───────────────────────────────────────────────────────────────────────────────

def test_texte_ressource_reunit_ce_qu_on_en_dit():
    r = Ressource(titre="Le Nid", auteur="A. Fictif", note="Une note", resume_ia="Un résumé",
                  contenu="Le texte", tags=["bébé", "sommeil"])
    t = ressources_ged.texte_ressource(r)
    for morceau in ("Le Nid", "A. Fictif", "Une note", "Un résumé", "bébé sommeil", "Le texte"):
        assert morceau in t


def test_l_empreinte_change_avec_la_note():
    r = Ressource(titre="Le Nid", note="avant", tags=[])
    a = ressources_ged.empreinte(ressources_ged.texte_ressource(r))
    r.note = "après"
    assert ressources_ged.empreinte(ressources_ged.texte_ressource(r)) != a


# ── Recherche par les mots ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_matrescence_rend_la_ressource_et_son_dossier(db_session):
    await _famille(db_session)
    res = await ressources_ged.rechercher_ressources("matrescence", db_session)
    assert [r["titre"] for r in res] == ["La Matrescence"]
    assert res[0]["type_resultat"] == "ressource"
    assert res[0]["dossier"]["slug"] == "devenir-parent"
    assert res[0]["pertinent"] is True


@pytest.mark.asyncio
async def test_sans_rapport_rien(db_session):
    await _famille(db_session)
    assert await ressources_ged.rechercher_ressources("déclaration d'impôts", db_session) == []


@pytest.mark.asyncio
async def test_accents_et_tous_les_mots(db_session):
    await _famille(db_session)
    assert [r["titre"] for r in await ressources_ged.rechercher_ressources("Maternite", db_session)] \
        == ["La Matrescence"]
    # Les mots se cumulent (ET) : « sommeil tomates » ne rend ni l'un ni l'autre.
    assert await ressources_ged.rechercher_ressources("sommeil tomates", db_session) == []


@pytest.mark.asyncio
async def test_plafond_par_type(db_session):
    d = DossierThematique(id=uuid.uuid4(), titre="Podcasts", slug="podcasts")
    db_session.add(d)
    await db_session.flush()
    db_session.add_all([_ressource(d, f"Épisode {i}", note="parle de sommeil") for i in range(12)])
    await db_session.commit()
    assert len(await ressources_ged.rechercher_ressources("sommeil", db_session)) == ressources_ged.LIMITE


# ── Indexation ─────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def fabrique(test_engine):
    return async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.mark.asyncio
async def test_indexer_couvre_les_sous_dossiers_et_ne_refait_pas(db_session, fabrique):
    parent, _enfant, _autre, r1, r2, r3 = await _famille(db_session)
    service = FauxEmbeddings()
    res = await ressources_ged.indexer_dossier(parent.id, service, fabrique)
    assert res["total"] == 2 and res["indexees"] == 2 and res["deja_a_jour"] == 0
    assert len(service.appels) == 2   # le Jardin n'est pas de la famille

    async with fabrique() as db:
        etat = await ressources_ged.etat_indexation(db, parent.id)
        assert etat == {"total": 2, "a_jour": 2, "a_indexer": 0}
        # Relancer ne recalcule rien.
        res2 = await ressources_ged.indexer_dossier(parent.id, service, fabrique)
        assert res2["indexees"] == 0 and res2["deja_a_jour"] == 2
        # Une note modifiée rend la ressource « à indexer », et seule elle est recalculée.
        r = await db.get(Ressource, r2.id)
        r.note = "Nouvelle note"
        await db.commit()
        assert (await ressources_ged.etat_indexation(db, parent.id))["a_indexer"] == 1
    res3 = await ressources_ged.indexer_dossier(parent.id, service, fabrique)
    assert res3["indexees"] == 1
    async with fabrique() as db:
        nb = (await db.execute(select(func.count()).select_from(VecteurDossier)
                               .where(VecteurDossier.ressource_id == r2.id))).scalar()
        assert nb == 1   # remplacé, pas ajouté


@pytest.mark.asyncio
async def test_interrompre_s_arrete_proprement(db_session, fabrique):
    parent, *_ = await _famille(db_session)
    res = await ressources_ged.indexer_dossier(parent.id, FauxEmbeddings(), fabrique, annule=lambda: True)
    assert res["interrompu"] is True and res["indexees"] == 0


@pytest.mark.asyncio
async def test_ressource_supprimee_pendant_le_calcul_ignoree(db_session, fabrique):
    parent, _e, _a, r1, _r2, _r3 = await _famille(db_session)

    class Supprime(FauxEmbeddings):
        async def calculer(self, texte):
            async with fabrique() as db:
                r = await db.get(Ressource, r1.id)
                if r is not None:
                    await db.delete(r)
                    await db.commit()
            return await super().calculer(texte)

    res = await ressources_ged.indexer_dossier(parent.id, Supprime(), fabrique)
    assert res["laissees"] >= 1


# ── Routes ─────────────────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_recherche_ged_rend_les_ressources_a_cote(client, db_session):
    await _famille(db_session)
    async with client as c:
        with patch("services.search_service._recherche_fulltext", AsyncMock(return_value=[])), \
             patch("services.search_service._recherche_semantique", AsyncMock(return_value=[])):
            data = (await c.get("/api/search", params={"q": "matrescence", "type": "text"})).json()
            filtre = (await c.get("/api/search", params={"q": "matrescence", "type": "text",
                                                          "extension": "pdf"})).json()
            page2 = (await c.get("/api/search", params={"q": "matrescence", "type": "text", "offset": 20})).json()
    assert [r["titre"] for r in data["ressources"]] == ["La Matrescence"]
    assert data["resultats"] == []   # les documents ne changent pas
    assert filtre["ressources"] == [] and page2["ressources"] == []


@pytest.mark.asyncio
async def test_une_panne_des_dossiers_ne_coute_pas_la_recherche(client, db_session):
    async with client as c:
        with patch("services.search_service._recherche_fulltext", AsyncMock(return_value=[])), \
             patch("services.ressources_ged.rechercher_ressources", AsyncMock(side_effect=RuntimeError("x"))):
            resp = await c.get("/api/search", params={"q": "matrescence", "type": "text"})
    assert resp.status_code == 200 and resp.json()["ressources"] == []


@pytest.mark.asyncio
async def test_une_panne_des_dossiers_garde_les_documents_trouves(client, db_session):
    """Relecture : un rollback de session expirait les documents déjà trouvés → 500 sur toute la
    recherche. Ici un document est rendu ET les deux recherches annexes échouent."""
    from sqlalchemy import text

    from models.document import Document
    doc = Document(id=uuid.uuid4(), nom="matrescence.pdf", chemin="/fictif/m.pdf", extension="pdf",
                   hash_sha256="c" * 64, statut="enriched")
    db_session.add(doc)
    await db_session.commit()

    async def plein_texte(q, db, *a, **k):
        await db.execute(text("SELECT 1"))   # comme la vraie recherche : une transaction est ouverte
        return [(doc, None, 1.0)]

    async with client as c:
        with patch("services.search_service._recherche_fulltext", plein_texte), \
             patch("services.ressources_ged.rechercher_ressources", AsyncMock(side_effect=RuntimeError("x"))), \
             patch("services.episodes_ged.rechercher_episodes", AsyncMock(side_effect=RuntimeError("y"))):
            resp = await c.get("/api/search", params={"q": "matrescence", "type": "text"})
    assert resp.status_code == 200
    data = resp.json()
    assert [r["nom"] for r in data["resultats"]] == ["matrescence.pdf"]
    assert data["ressources"] == [] and data["episodes"] == []


@pytest.mark.asyncio
async def test_routes_indexation(client, db_session):
    await _famille(db_session)
    async with client as c:
        etat = (await c.get("/api/dossiers/devenir-parent/indexation")).json()
        r1 = await c.post("/api/dossiers/devenir-parent/indexer")
        r2 = await c.post("/api/dossiers/devenir-parent/indexer")
        inconnu = await c.post("/api/dossiers/n-existe-pas/indexer")
    assert etat == {"total": 2, "a_jour": 0, "a_indexer": 2}
    assert r1.status_code == 202 and r1.json()["statut"] == "demarre"
    assert r2.json()["job_id"] == r1.json()["job_id"] and r2.json()["statut"] == "deja_en_cours"
    assert inconnu.status_code == 404
