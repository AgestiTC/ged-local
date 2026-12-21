"""Rangement › Plan — cartouche « Métadonnées » (étape 3) : compter, montrer, décider par lot, annuler, lire maintenant."""
from datetime import date, datetime, timezone

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.document import Document
from models.document_infos import DocumentInfos, DocumentInfosChangement, DocumentInfosLot
from models.job import Job
from services.rangement import cartouche_infos as ci
from services.rangement import infos_documents as inf
from services.rangement import lecture_photos as lp
from services.rangement.service import depot_de_requete

RACINE = "smb://nas/homes/Tom"
JOUR = datetime(2026, 12, 21, tzinfo=timezone.utc)
BASE = "/api/inventaire/plan/infos"


# ─── La date d'un document ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("texte, attendu", [
    ("Facture du 12 novembre 2026", inf.DateLue(date(2026, 11, 12), "jour")),
    ("Facture du 12/11/2026, à payer avant le 05/01/2027", inf.DateLue(date(2026, 11, 12), "jour")),   # échéance future
    ("Période du 01/03/2024 au 31/03/2024", inf.DateLue(date(2024, 3, 1), "mois")),
    ("Relevé 12/03/2024, opérations du 02/04/2024", inf.DateLue(date(2024, 1, 1), "annee")),
    ("Contrat du 12/03/2019 modifié le 02/04/2024", None),
    ("M. Dupont, né le 12/03/1985. Fait le 4 mai 2022", inf.DateLue(date(2022, 5, 4), "jour")),
    ("Date de naissance : 12/03/1985", None), ("Rien", None), ("", None), (None, None),
])
def test_date_du_texte(texte, attendu):
    assert inf.date_du_texte(texte, JOUR) == attendu


@pytest.mark.parametrize("texte, nom, chemin, attendu", [
    ("le 12/11/2026", "2025-01-02_EDF.pdf", f"{RACINE}/2024/x.pdf", (date(2025, 1, 2), "nom")),
    ("le 12/11/2026", "EDF.pdf", f"{RACINE}/2024/x.pdf", (date(2026, 11, 12), "texte")),
    ("rien", "EDF.pdf", f"{RACINE}/2024/x.pdf", (date(2024, 1, 1), "dossier")),
    ("rien", "EDF.pdf", f"{RACINE}/Divers/x.pdf", None),
])
def test_date_d_un_document(texte, nom, chemin, attendu):
    v = inf.decider_date_document(texte, nom, chemin, JOUR)
    assert (v and (v.valeur, v.source)) == attendu and (v is None or v.etat == "proposee")


# ─── Le cartouche ─────────────────────────────────────────────────────────────────────────
@pytest.fixture
async def cadre(client, db_session):
    """Deux dossiers de photos, un document, et des voisins qui ne doivent jamais compter."""
    from main import app
    depot = DepotMemoire()
    emp = await depot.creer_emplacement("Tom", RACINE, "smb")
    app.dependency_overrides[depot_de_requete] = lambda: depot
    for t in (DocumentInfosChangement, DocumentInfosLot, DocumentInfos, Document, Job):
        await db_session.execute(t.__table__.delete())

    async def ajouter(chemin, statut="catalogued", **infos):
        nom = chemin.rsplit("/", 1)[-1]
        d = Document(nom=nom, chemin=chemin, extension=nom.rsplit(".", 1)[-1], hash_sha256=chemin[-60:], statut=statut,
                     texte_extrait="le 12/11/2026" if nom.endswith("pdf") else None)
        db_session.add(d)
        await db_session.flush()
        if infos:
            db_session.add(DocumentInfos(document_id=d.id, entete_empreinte=chemin[-60:], entete_lu_le=JOUR, **infos))
        return d.id

    def proposee(jour, evenement="Bretagne"):
        return dict(date_valeur=jour, date_precision="jour", date_source="nom", date_etat="proposee",
                    evenement_valeur=evenement, evenement_source="dossier", evenement_etat="proposee")
    b = f"{RACINE}/Photos/2019 Bretagne"
    ids = {
        "a": await ajouter(f"{b}/a.jpg", **proposee(date(2019, 7, 14))),
        "b": await ajouter(f"{b}/b.jpg", **proposee(date(2019, 7, 20))),
        "main": await ajouter(f"{b}/m.jpg", latitude=47.5, longitude=-3.1, date_valeur=date(2001, 1, 1), date_precision="jour",
                              date_source="main", date_etat="posee"),
        "douteuse": await ajouter(f"{RACINE}/Photos/d.jpg", date_valeur=date(2000, 1, 1), date_precision="jour",
                                  date_source="exif", date_etat="a_verifier", date_note="horloge remise à zéro ?"),
        "neuve": await ajouter(f"{RACINE}/Photos/n.jpg"),
        "pdf": await ajouter(f"{RACINE}/Papiers/f.pdf", "enriched"),
    }
    await ajouter("smb://nas/homes/Tomate/2019/x.jpg", **proposee(date(2019, 1, 1)))       # voisin au nom proche
    await ajouter(f"{RACINE}/Photos/partie.jpg", "absent", **proposee(date(2019, 1, 1)))
    await ajouter(f"{RACINE}/Papiers/note.txt")
    await db_session.commit()
    yield client, db_session, emp.id, ids
    app.dependency_overrides.pop(depot_de_requete, None)


async def _etats(db, champ="date"):
    db.expire_all()
    return {str(i): e for i, e in (await db.execute(select(DocumentInfos.document_id, getattr(DocumentInfos, f"{champ}_etat")))).all()}


async def test_les_comptes(cadre):
    client, _, emp, _ = cadre
    r = (await client.get(f"{BASE}/{emp}")).json()
    assert (r["photos"]["total"], r["photos"]["a_lire"], r["photos"]["avec_position"]) == (5, 1, 1)
    assert r["photos"]["date"] == {"posee": 1, "proposee": 2, "a_verifier": 1, "refusee": 0, "inconnue": 1}
    assert r["photos"]["evenement"]["proposee"] == 2
    assert (r["documents"]["total"], r["documents"]["a_lire"]) == (1, 1) and r["lots"] == [] and r["lecture"] is None
    r = (await client.get(f"{BASE}/{emp}", params={"sous": "Photos/2019 Bretagne"})).json()
    assert r["photos"]["total"] == 3 and r["documents"]["total"] == 0
    assert (await client.get(f"{BASE}/{emp}", params={"sous": "../x"})).status_code == 400
    assert (await client.get(f"{BASE}/999")).status_code == 404


async def test_voir_par_dossier(cadre):
    client, _, emp, _ = cadre
    r = (await client.get(f"{BASE}/{emp}/groupes", params={"champ": "date"})).json()
    assert r["total"] == 2 and r["nb_groupes"] == 1
    g = r["groupes"][0]
    assert (g["dossier"], g["source"], g["nb"], g["de"], g["a"]) == ("Photos/2019 Bretagne", "nom", 2, "2019-07-14", "2019-07-20")
    g = (await client.get(f"{BASE}/{emp}/groupes", params={"champ": "evenement"})).json()["groupes"][0]
    assert (g["de"], g["nb"], g["exemple"]) == ("Bretagne", 2, "a.jpg")
    g = (await client.get(f"{BASE}/{emp}/groupes", params={"champ": "date", "etat": "a_verifier"})).json()["groupes"][0]
    assert g["note"] == "horloge remise à zéro ?"
    assert (await client.get(f"{BASE}/{emp}/groupes", params={"champ": "tags"})).status_code == 422


async def test_les_lieux_se_decident_commune_par_commune(cadre):
    client, db, emp, ids = cadre
    for nom, commune in (("a", "Quiberon"), ("b", "Carnac")):
        x = await db.get(DocumentInfos, ids[nom])
        x.lieu_valeur, x.lieu_pays, x.lieu_source, x.lieu_etat = commune, "France", "voisines", "proposee"
    await db.commit()
    r = (await client.get(f"{BASE}/{emp}/groupes", params={"champ": "lieu"})).json()
    assert [(g["de"], g["source"], g["nb"]) for g in r["groupes"]] == [("Quiberon", "voisines", 1), ("Carnac", "voisines", 1)]
    lot = (await client.post(f"{BASE}/{emp}/decision", json={"champ": "lieu", "decision": "posee", "groupe": {
        "dossier": "Photos/2019 Bretagne", "source": "voisines", "valeur": "Carnac"}})).json()
    e = await _etats(db, "lieu")
    assert lot["nb"] == 1 and (e[str(ids["a"])], e[str(ids["b"])]) == ("proposee", "posee")
    assert (await client.post(f"{BASE}/lots/{lot['lot_id']}/annuler")).json()["remis"] == 1
    x = await db.get(DocumentInfos, ids["b"], populate_existing=True)
    assert (x.lieu_valeur, x.lieu_pays, x.lieu_etat) == ("Carnac", "France", "proposee")


async def test_valider_tout_puis_annuler(cadre):
    client, db, emp, ids = cadre
    r = (await client.post(f"{BASE}/{emp}/decision", json={"champ": "date", "decision": "posee"})).json()
    assert r["nb"] == 2
    e = await _etats(db)
    assert e[str(ids["a"])] == e[str(ids["b"])] == "posee" and e[str(ids["douteuse"])] == "a_verifier"
    assert sum(v == "proposee" for v in e.values()) == 2                     # ni le voisin, ni l'absent
    assert (await _etats(db, "evenement"))[str(ids["a"])] == "proposee"
    lot = (await client.get(f"{BASE}/{emp}")).json()["lots"][0]
    assert (lot["id"], lot["nb"], lot["champs"], lot["dossier"]) == (r["lot_id"], 2, ["date"], "")

    # Corrigée entre-temps à la main : l'annulation ne touche pas à la correction.
    (await db.get(DocumentInfos, ids["b"], populate_existing=True)).date_valeur = date(2018, 2, 3)
    await db.commit()
    r = (await client.post(f"{BASE}/lots/{lot['id']}/annuler")).json()
    assert r == {"statut": "annule_partiel", "remis": 1, "gardes": 1}
    b = await db.get(DocumentInfos, ids["b"], populate_existing=True)
    assert (b.date_valeur, b.date_etat) == (date(2018, 2, 3), "posee")
    assert (await _etats(db))[str(ids["a"])] == "proposee"
    assert (await client.post(f"{BASE}/lots/{lot['id']}/annuler")).status_code == 409
    assert (await client.post(f"{BASE}/lots/00000000-0000-0000-0000-000000000000/annuler")).status_code == 404
    assert (await client.get(f"{BASE}/{emp}")).json()["lots"] == []


async def test_decider_un_groupe(cadre):
    client, db, emp, ids = cadre
    g = {"dossier": "Photos/2019 Bretagne", "source": "dossier", "valeur": "Bretagne"}
    ailleurs = {**g, "valeur": "Alpes"}
    decision = {"champ": "evenement", "decision": "refusee"}
    assert (await client.post(f"{BASE}/{emp}/decision", json={**decision, "groupe": ailleurs})).json() == {"lot_id": None, "nb": 0}
    assert (await client.post(f"{BASE}/{emp}/decision", json={**decision, "groupe": g})).json()["nb"] == 2
    assert (await _etats(db, "evenement"))[str(ids["a"])] == "refusee"
    assert (await client.get(f"{BASE}/{emp}")).json()["lots"][0]["dossier"] == "Photos/2019 Bretagne"
    # Une date douteuse que l'on confirme.
    r = await client.post(f"{BASE}/{emp}/decision", json={
        "champ": "date", "etat": "a_verifier", "decision": "posee", "groupe": {"dossier": "Photos", "source": "exif"}})
    assert r.json()["nb"] == 1 and (await _etats(db))[str(ids["douteuse"])] == "posee"
    # Un refus tient : la lecture suivante ne repropose pas la même chose.
    x = await db.get(DocumentInfos, ids["a"], populate_existing=True)
    lp.appliquer(x, "a.jpg", f"{RACINE}/Photos/2019 Bretagne/a.jpg", "h", None, JOUR)
    assert x.evenement_etat == "refusee"


@pytest.mark.parametrize("corps", [{"champ": "date", "decision": "effacer"}, {"champ": "date", "decision": "posee", "etat": "posee"}])
async def test_une_decision_impossible_est_refusee(cadre, corps):
    client, _, emp, _ = cadre
    assert (await client.post(f"{BASE}/{emp}/decision", json=corps)).status_code == 422


async def test_lire_maintenant(cadre):
    client, db, emp, _ = cadre
    r = (await client.post(f"{BASE}/{emp}/lecture", params={"sous": "Photos"})).json()
    assert r["statut"] == "demarre"
    job = (await db.execute(select(Job))).scalar_one()
    assert (job.type, job.parametres["prefixe"]) == (lp.JOB, f"{RACINE}/Photos")
    assert (await client.post(f"{BASE}/{emp}/lecture")).json()["statut"] == "deja_en_file"
    assert (await client.get(f"{BASE}/{emp}")).json()["lecture"]["statut"] == "pending"


async def test_la_lecture_date_les_documents_et_respecte_le_dossier(cadre, test_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker
    _, db, _, ids = cadre
    fabrique = async_sessionmaker(bind=test_engine, expire_on_commit=False, autoflush=False)
    bilan = await lp.lire(fabrique, 0, prefixe=f"{RACINE}/Papiers")
    assert (bilan["documents"], bilan["documents_dates"], bilan["restantes"]) == (1, 1, 0)
    x = await db.get(DocumentInfos, ids["pdf"])
    assert (x.date_valeur, x.date_source, x.date_etat, x.evenement_etat) == (date(2026, 11, 12), "texte", "proposee", None)
    assert await lp.documents_a_lire(db) == []
