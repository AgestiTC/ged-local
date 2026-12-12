"""
Ouvertures par personne — plan accès par dossier, étape 2 (12/12/2026, décisions D2, D3, D6, D7).

Critères d'acceptation :
  - un dossier ouvre lui-même et ce qu'il contient, jamais un voisin au nom proche, ni `_`/`%` pris en joker ;
  - une catégorie ouvre ses documents où qu'ils soient ; un document s'ouvre un par un ;
  - aucune ouverture = aucun document (liste blanche) ;
  - l'API est réservée aux administrateurs, idempotente, et refuse d'ouvrir à un administrateur ;
  - l'aperçu compte ce que les ouvertures donnent (copies exclues).
Données fictives, aucun appel réseau.
"""
import uuid

import pytest
from sqlalchemy import select

from models.auth import Utilisateur
from models.document import Document
from models.metadata import MetadonneeIA
from models.notification import Notification
from services import acces_ouvertures as ao
from services.erreurs_metier import Invalide
from tests.test_auth_protection import SYNC, auth_on, client, cookie, creer_session  # noqa: F401

NAS = "smb://192.168.42.200"


def _doc(chemin: str, **kw) -> Document:
    nom = chemin.rsplit("/", 1)[-1]
    return Document(nom=nom, chemin=chemin, extension="pdf", hash_sha256=uuid.uuid4().hex, statut="enriched",
                    taille_octets=1, **kw)


@pytest.fixture
async def docs(db_session):
    d = {
        "mlb": _doc(f"{NAS}/homes/MLB/recette.pdf"),
        "mlb_sous": _doc(f"{NAS}/homes/MLB/2024/impots.pdf"),
        "voisin": _doc(f"{NAS}/homes/MLBis/secret.pdf"),
        "joker": _doc(f"{NAS}/homes/01_bebe/a.pdf"),
        "joker_voisin": _doc(f"{NAS}/homes/01xbebe/b.pdf"),
        "tom": _doc(f"{NAS}/homes/Tom/facture.pdf"),
    }
    db_session.add_all(d.values())
    await db_session.flush()
    db_session.add(MetadonneeIA(document_id=d["tom"].id, categorie="Recettes", entites={}))
    db_session.add(_doc(f"{NAS}/homes/MLB/copie.pdf", doublon_de=d["mlb"].id))
    await db_session.commit()
    return d


async def _visibles(db, ouvertures) -> set:
    return set((await db.execute(select(Document.nom).where(
        Document.doublon_de.is_(None), ao.condition_visible(ouvertures)))).scalars().all())


class TestNormaliser:
    def test_dossier_sans_barre_finale(self):
        assert ao.normaliser("dossier", f" {NAS}/homes/MLB/ ") == ("dossier", f"{NAS}/homes/MLB")

    @pytest.mark.parametrize("valeur", ["smb:", NAS, f"{NAS}/", "", "   ", "a\nb"])
    def test_refuse_un_serveur_entier_ou_une_valeur_vide(self, valeur):
        with pytest.raises(Invalide):
            ao.normaliser("dossier", valeur)

    def test_type_inconnu_et_document_illisible(self):
        with pytest.raises(Invalide):
            ao.normaliser("tout", "x")
        with pytest.raises(Invalide):
            ao.normaliser("document", "pas-un-uuid")


class TestRegle:
    async def test_rien_ouvert_rien_visible(self, db_session, docs):
        assert await _visibles(db_session, []) == set()

    async def test_dossier_lui_et_dessous_jamais_le_voisin(self, db_session, docs):
        vus = await _visibles(db_session, [ao.Ouverture("dossier", f"{NAS}/homes/MLB")])
        assert vus == {"recette.pdf", "impots.pdf"}

    async def test_souligne_et_pourcent_ne_sont_pas_des_jokers(self, db_session, docs):
        assert await _visibles(db_session, [ao.Ouverture("dossier", f"{NAS}/homes/01_bebe")]) == {"a.pdf"}

    async def test_categorie_ou_dossier(self, db_session, docs):
        vus = await _visibles(db_session, [ao.Ouverture("dossier", f"{NAS}/homes/MLB"),
                                           ao.Ouverture("categorie", "Recettes")])
        assert vus == {"recette.pdf", "impots.pdf", "facture.pdf"}

    async def test_document_un_par_un(self, db_session, docs):
        assert await _visibles(db_session, [ao.Ouverture("document", str(docs["voisin"].id))]) == {"secret.pdf"}


async def _ids(db) -> dict:
    return {u.identifiant: u.id for u in (await db.execute(select(Utilisateur))).scalars().all()}


class TestApi:
    async def test_ouvrir_apercu_fermer(self, client, auth_on, db_session, docs):
        admin = await creer_session(db_session, "admin")
        await creer_session(db_session, "enfant")
        uid = (await _ids(db_session))["enfant"]
        url = f"/api/auth/utilisateurs/{uid}/acces"
        h = {**cookie(admin), **SYNC}

        r = await client.post(url, json={"type": "dossier", "valeur": f"{NAS}/homes/MLB/"}, headers=h)
        assert r.status_code == 201, r.text
        assert r.json()["valeur"] == f"{NAS}/homes/MLB" and r.json()["cree_par"] == "admin"
        again = await client.post(url, json={"type": "dossier", "valeur": f"{NAS}/homes/MLB"}, headers=h)
        assert again.json()["id"] == r.json()["id"]                      # idempotent
        await client.post(url, json={"type": "categorie", "valeur": "Recettes"}, headers=h)

        lu = (await client.get(url, headers=h)).json()
        assert lu["role"] == "enfant" and lu["voit_tout"] is False and len(lu["ouvertures"]) == 2
        assert lu["apercu"]["documents"] == 3                            # 2 du dossier + 1 par catégorie, copie exclue
        assert {d["valeur"]: d["documents"] for d in lu["apercu"]["detail"]} == {f"{NAS}/homes/MLB": 2, "Recettes": 1}

        f = await client.delete(f"{url}/{r.json()['id']}", headers=h)
        assert f.status_code == 200
        assert (await client.get(url, headers=h)).json()["apercu"]["documents"] == 1

    async def test_reserve_aux_administrateurs(self, client, auth_on, db_session, docs):
        utilisateur = await creer_session(db_session, "utilisateur")
        uid = (await _ids(db_session))["utilisateur"]
        r = await client.post(f"/api/auth/utilisateurs/{uid}/acces", json={"type": "categorie", "valeur": "X"},
                              headers={**cookie(utilisateur), **SYNC})
        assert r.status_code == 403

    async def test_rien_a_ouvrir_a_un_administrateur(self, client, auth_on, db_session, docs):
        admin = await creer_session(db_session, "admin")
        uid = (await _ids(db_session))["admin"]
        r = await client.post(f"/api/auth/utilisateurs/{uid}/acces", json={"type": "categorie", "valeur": "X"},
                              headers={**cookie(admin), **SYNC})
        assert r.status_code in (400, 422), r.text

    async def test_fermer_l_ouverture_d_un_autre_repond_404(self, client, auth_on, db_session, docs):
        admin = await creer_session(db_session, "admin")
        await creer_session(db_session, "enfant", identifiant="enfant1", sub="s1")
        await creer_session(db_session, "enfant", identifiant="enfant2", sub="s2")
        ids = await _ids(db_session)
        h = {**cookie(admin), **SYNC}
        r = await client.post(f"/api/auth/utilisateurs/{ids['enfant1']}/acces",
                              json={"type": "categorie", "valeur": "Recettes"}, headers=h)
        f = await client.delete(f"/api/auth/utilisateurs/{ids['enfant2']}/acces/{r.json()['id']}", headers=h)
        assert f.status_code == 404

    async def test_document_inconnu_refuse(self, client, auth_on, db_session, docs):
        admin = await creer_session(db_session, "admin")
        await creer_session(db_session, "enfant")
        uid = (await _ids(db_session))["enfant"]
        r = await client.post(f"/api/auth/utilisateurs/{uid}/acces",
                              json={"type": "document", "valeur": str(uuid.uuid4())}, headers={**cookie(admin), **SYNC})
        assert r.status_code == 404

    async def test_partager_un_document_avec_une_personne(self, client, auth_on, db_session, docs):
        """Étape 6 : qui voit ce document, partager (la cloche l'annonce une fois), retirer."""
        admin = await creer_session(db_session, "admin")
        await creer_session(db_session, "enfant", identifiant="enfant1", sub="s1")
        await creer_session(db_session, "utilisateur", identifiant="mlb", sub="s2")
        ids = await _ids(db_session)
        h = {**cookie(admin), **SYNC}
        doc = str(docs["mlb"].id)
        await client.post(f"/api/auth/utilisateurs/{ids['mlb']}/acces",
                          json={"type": "dossier", "valeur": f"{NAS}/homes/MLB"}, headers=h)

        async def qui():
            r = await client.get(f"/api/auth/utilisateurs/partages/{doc}", headers=h)
            assert r.status_code == 200, r.text
            return {p["id"]: (p["par_regle"], bool(p["ouverture_id"])) for p in r.json()["personnes"]}
        enfant, mlb = str(ids["enfant1"]), str(ids["mlb"])
        assert await qui() == {enfant: (False, False), mlb: (True, False)}     # pas l'administrateur

        url = f"/api/auth/utilisateurs/{enfant}/acces"
        o = (await client.post(url, json={"type": "document", "valeur": doc}, headers=h)).json()
        await client.post(url, json={"type": "document", "valeur": doc}, headers=h)
        assert await qui() == {enfant: (False, True), mlb: (True, False)}
        annonces = select(Notification).where(Notification.utilisateur_id == ids["enfant1"])
        (n,) = (await db_session.execute(annonces)).scalars().all()
        assert n.lien == f"/ged?doc={doc}" and "recette.pdf" in n.titre

        await client.delete(f"{url}/{o['id']}", headers=h)
        assert await qui() == {enfant: (False, False), mlb: (True, False)}
        assert (await db_session.execute(annonces)).scalars().all() == []

    async def test_partages_reserves_a_l_administrateur(self, client, auth_on, db_session, docs):
        u = await creer_session(db_session, "utilisateur")
        r = await client.get(f"/api/auth/utilisateurs/partages/{docs['mlb'].id}", headers=cookie(u))
        assert r.status_code == 403


def test_les_pages_du_wiki_s_ouvrent_en_bloc():
    assert ao.normaliser("dossier", "wiki://") == ("dossier", "wiki:")


def test_toute_tache_d_une_personne_est_filtree_sauf_celles_de_l_application():
    """Un type de tâche nouveau, inconnu de la liste, est filtré : l'oubli cache, il n'expose pas."""
    from services.job_politique import filtre_de
    qui = uuid.uuid4()
    assert filtre_de("rapport", qui) == str(qui) and filtre_de("type_de_demain", qui) == str(qui)
    assert filtre_de("extraction", qui) is None and filtre_de("rapport", None) is None
