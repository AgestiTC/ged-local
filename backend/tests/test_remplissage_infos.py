"""Rangement › Plan — « Remplir en masse… » (étape 4) : niveaux, portée, étiquettes et personnes, annulation."""
from datetime import date, datetime, timezone

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.document import Document
from models.document_infos import DocumentInfos, DocumentInfosChangement, DocumentInfosLot
from models.metadata import MetadonneeIA
from services import corrections
from services.rangement import infos_documents as inf
from services.rangement import lecture_photos as lp
from services.rangement import remplissage_infos as ri
from services.rangement.infos_documents import DateLue, Valeur
from services.rangement.service import depot_de_requete

RACINE = "smb://nas/homes/Tom"
JOUR = datetime(2026, 12, 21, tzinfo=timezone.utc)
BASE = "/api/inventaire/plan/infos"
ANNEE = ("2020-01-01", "annee", "main", "posee")


# ─── Les règles ───────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("texte, attendu", [
    ("2019", DateLue(date(2019, 1, 1), "annee")), ("2019-07", DateLue(date(2019, 7, 1), "mois")),
    (" 2019-07-14 ", DateLue(date(2019, 7, 14), "jour")), ("1887", DateLue(date(1887, 1, 1), "annee")),
])
def test_date_saisie(texte, attendu):
    assert inf.lire_date_saisie(texte, JOUR) == attendu


@pytest.mark.parametrize("texte", ["", "19", "2019-13", "2019-02-30", "14/07/2019", "2027", "2026-12-22", "0019", "1700"])
def test_date_saisie_refusee(texte):
    with pytest.raises(ValueError):
        inf.lire_date_saisie(texte, JOUR)


@pytest.mark.parametrize("etat, source, permis", [      # vides · propositions · tout · tout + saisies
    (None, None, (True, True, True, True)), ("refusee", "nom", (True, True, True, True)),
    ("proposee", "nom", (False, True, True, True)), ("a_verifier", "exif", (False, True, True, True)),
    ("posee", "exif", (False, False, True, True)), ("posee", "main", (False, False, False, True)),
])
def test_les_niveaux(etat, source, permis):
    actuelle = Valeur("a", source, etat) if etat else None
    nouvelle = Valeur("b", "main", "posee")
    assert tuple(ri.permis(actuelle, nouvelle, n, s) for n, s in
                 (("vides", False), ("propositions", False), ("tout", False), ("tout", True))) == permis


def test_les_ajouts_ignorent_les_majuscules():
    assert ri.a_ajouter(["Mer", "jpg"], ("mer", "Vacances")) == ["Vacances"]
    assert ri.sans_doublon(["Mer", "", "mer", "Lac"]) == ("Mer", "Lac")


# ─── Le remplissage ───────────────────────────────────────────────────────────────────────
@pytest.fixture
async def cadre(client, db_session):
    from main import app
    depot = DepotMemoire()
    emp = await depot.creer_emplacement("Tom", RACINE, "smb")
    app.dependency_overrides[depot_de_requete] = lambda: depot
    for t in (DocumentInfosChangement, DocumentInfosLot, DocumentInfos, MetadonneeIA, Document):
        await db_session.execute(t.__table__.delete())

    async def ajouter(chemin, statut="catalogued", **infos):
        nom = chemin.rsplit("/", 1)[-1]
        d = Document(nom=nom, chemin=chemin, extension=nom.rsplit(".", 1)[-1], hash_sha256=chemin[-60:], statut=statut,
                     texte_extrait="texte" if nom.endswith("pdf") else None)
        db_session.add(d)
        await db_session.flush()
        if infos:
            db_session.add(DocumentInfos(document_id=d.id, entete_empreinte=chemin[-60:], entete_lu_le=JOUR, **infos))
        return d.id

    def dated(jour, source, etat, note=None):
        return dict(date_valeur=jour, date_precision="jour", date_source=source, date_etat=etat, date_note=note)
    p = f"{RACINE}/Photos"
    ids = {
        "vide": await ajouter(f"{p}/a.jpg"),
        "proposee": await ajouter(f"{p}/b.jpg", **dated(date(2019, 7, 14), "nom", "proposee")),
        "douteuse": await ajouter(f"{p}/c.jpg", **dated(date(1980, 1, 1), "exif", "a_verifier", "horloge ?")),
        "exif": await ajouter(f"{p}/d.jpg", **dated(date(2019, 7, 20), "exif", "posee"), latitude=47.5, longitude=-3.1),
        "main": await ajouter(f"{p}/sous/e.jpg", **dated(date(2001, 1, 1), "main", "posee")),
        "pdf": await ajouter(f"{RACINE}/Papiers/f.pdf", "enriched"),
    }
    db_session.add(MetadonneeIA(document_id=ids["pdf"], categorie="Facture", tags=["pdf", "Énergie"], champs_manuels=[],
                                entites={"personnes": ["Alice"], "lieux": ["Brest"]}, resume="r", modele_utilise="m"))
    autre = await ajouter("smb://nas/homes/Tomate/x.jpg")
    await ajouter(f"{p}/partie.jpg", "absent")
    await db_session.commit()
    yield client, db_session, emp.id, ids, autre
    app.dependency_overrides.pop(depot_de_requete, None)


async def _dates(db, ids):
    db.expire_all()
    lignes = {x.document_id: x for x in (await db.execute(select(DocumentInfos))).scalars()}
    return {k: (x.date_valeur and x.date_valeur.isoformat(), x.date_precision, x.date_source, x.date_etat)
            for k, i in ids.items() if (x := lignes.get(i))}


async def _fiche(db, i):
    return (await db.execute(select(MetadonneeIA).where(MetadonneeIA.document_id == i)
                             .execution_options(populate_existing=True))).scalar_one_or_none()


async def _post(client, emp, corps, fin=""):
    r = await client.post(f"{BASE}/{emp}/remplissage{fin}", json=corps)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("corps, touches, familles", [
    ({}, {"vide", "pdf"}, {"vides": 2, "gardees": 4}),
    ({"nature": "photos"}, {"vide"}, {"vides": 1, "gardees": 4}),
    ({"nature": "documents"}, {"pdf"}, {"vides": 1}),
    ({"niveau": "propositions"}, {"vide", "pdf", "proposee", "douteuse"}, {"vides": 2, "propositions": 2, "gardees": 2}),
    ({"niveau": "tout"}, {"vide", "pdf", "proposee", "douteuse", "exif"},
     {"vides": 2, "propositions": 2, "connues": 1, "gardees": 1}),
    ({"niveau": "tout", "saisies_aussi": True, "sous": "Photos/sous"}, {"main"}, {"saisies": 1}),
])
async def test_une_annee_selon_le_niveau_puis_annuler(cadre, corps, touches, familles):
    client, db, emp, ids, autre = cadre
    avant = await _dates(db, ids)
    corps = {"date": "2020", **corps}
    a = await _post(client, emp, corps, "/apercu")
    assert (a["changes"], a["champs"]["date"]) == (len(touches), familles)
    assert await _dates(db, ids) == avant and (await db.execute(select(DocumentInfosLot))).first() is None

    r = await _post(client, emp, corps)
    assert (r["nb"], r["fichiers"]) == (len(touches), len(touches))
    apres = await _dates(db, ids)
    assert {k for k, v in apres.items() if v == ANNEE} == touches
    assert all(apres[k] == v for k, v in avant.items() if k not in touches)
    assert await db.get(DocumentInfos, autre) is None                       # un voisin au nom proche
    assert (await _post(client, emp, corps))["nb"] == 0                       # rien à refaire, pas de lot vide

    lot = (await client.get(f"{BASE}/{emp}")).json()["lots"][0]
    assert (lot["champs"], lot["vers"], lot["nb"]) == (["date"], "remplie", len(touches))
    assert (await client.post(f"{BASE}/lots/{lot['id']}/annuler")).json() == {
        "statut": "annule", "remis": len(touches), "gardes": 0}
    assert {k: v for k, v in (await _dates(db, ids)).items() if v[3]} == avant
    if "douteuse" in touches:
        assert (await db.get(DocumentInfos, ids["douteuse"])).date_note == "horloge ?"


async def test_l_apercu_montre_avant_et_apres(cadre):
    client, _, emp, ids, _ = cadre
    a = await _post(client, emp, {"date": "2019-07", "niveau": "propositions", "nature": "photos"}, "/apercu")
    assert (a["fichiers"], a["changes"], a["photos_non_lues"]) == (5, 3, 1)
    assert (await _post(client, emp, {"lieu": "Brest"}, "/apercu"))["photos_non_lues"] == 1
    assert (await _post(client, emp, {"evenement": "Noël"}, "/apercu"))["photos_non_lues"] == 0
    b = next(x for x in a["lignes"] if x["id"] == str(ids["proposee"]))
    assert (b["nom"], b["dossier"]) == ("b.jpg", "Photos")
    assert b["changements"]["date"]["avant"]["valeur"] == "2019-07-14"
    assert (b["changements"]["date"]["apres"]["valeur"], b["changements"]["date"]["apres"]["precision"]) == ("2019-07-01", "mois")


async def test_cocher_et_viser_un_groupe(cadre):
    client, db, emp, ids, _ = cadre
    base = {"date": "2020", "niveau": "propositions"}
    a = await _post(client, emp, {**base, "exclure": [str(ids["pdf"]), str(ids["vide"])]}, "/apercu")
    assert {x["id"] for x in a["lignes"]} == {str(ids["proposee"]), str(ids["douteuse"])}
    a = await _post(client, emp, {**base, "seulement": [str(ids["vide"])]}, "/apercu")
    assert [x["id"] for x in a["lignes"]] == [str(ids["vide"])]
    # Le groupe « à vérifier » : sa voisine, proposée au jour près, n'est pas écrasée par une année.
    groupe = {"champ": "date", "etat": "a_verifier", "dossier": "Photos", "source": "exif"}
    assert (await _post(client, emp, {**base, "groupe": groupe}))["nb"] == 1
    d = await _dates(db, ids)
    assert d["douteuse"] == ANNEE and d["proposee"][0] == "2019-07-14"
    assert (await client.get(f"{BASE}/{emp}")).json()["lots"][0]["dossier"] == "Photos"


async def test_plusieurs_champs_puis_un_seul_change_depuis(cadre):
    client, db, emp, ids, _ = cadre
    r = await _post(client, emp, {"sous": "Photos", "lieu": "Quiberon", "pays": "France", "evenement": "Vacances", "date": "2020"})
    assert (r["nb"], r["fichiers"]) == (11, 5)            # 5 lieux, 5 évènements, 1 date
    e = (await client.get(f"{BASE}/{emp}")).json()
    assert e["photos"]["lieu"]["posee"] == 5 and e["lots"][0]["champs"] == ["date", "lieu", "evenement"]
    x = await db.get(DocumentInfos, ids["exif"], populate_existing=True)
    assert (x.lieu_valeur, x.lieu_pays, x.lieu_source, x.evenement_valeur) == ("Quiberon", "France", "main", "Vacances")
    x.lieu_pays = "Bretagne"
    await db.commit()
    assert (await client.post(f"{BASE}/lots/{r['lot_id']}/annuler")).json() == {"statut": "annule_partiel", "remis": 10, "gardes": 1}
    x = await db.get(DocumentInfos, ids["exif"], populate_existing=True)
    assert (x.lieu_valeur, x.lieu_pays, x.evenement_valeur) == ("Quiberon", "Bretagne", None)


async def test_etiquettes_et_personnes_ajoutees_protegees_annulees(cadre):
    client, db, emp, ids, _ = cadre
    corps = {"tags": ["énergie", "Vacances"], "personnes": ["Bob"]}
    a = await _post(client, emp, corps, "/apercu")
    assert a["champs"] == {"tags": {"ajouts": 6}, "personnes": {"ajouts": 6}}
    r = await _post(client, emp, corps)
    assert (r["nb"], r["fichiers"]) == (12, 6)
    f = await _fiche(db, ids["pdf"])
    assert f.tags == ["pdf", "Énergie", "Vacances"] and f.entites == {"personnes": ["Alice", "Bob"], "lieux": ["Brest"]}
    assert corrections.manuels(f) == {"tags", "entites"} and (f.resume, f.categorie) == ("r", "Facture")
    # L'IA ne les remplace plus.
    assert corrections.valeurs_a_ecrire(f, {"tags": ["ia"], "resume": "neuf"}) == {"tags": f.tags, "resume": "neuf"}
    photo = await _fiche(db, ids["vide"])
    assert (photo.tags, photo.entites, photo.niveau_confidentialite) == (["énergie", "Vacances"], {"personnes": ["Bob"]}, "normal")
    assert (await db.get(Document, ids["vide"])).statut == "catalogued"
    assert (await _post(client, emp, corps))["nb"] == 0

    # Une photo réétiquetée depuis garde son changement.
    (await _fiche(db, ids["vide"])).tags = ["autre"]
    await db.commit()
    assert (await client.post(f"{BASE}/lots/{r['lot_id']}/annuler")).json() == {"statut": "annule_partiel", "remis": 11, "gardes": 1}
    f = await _fiche(db, ids["pdf"])
    assert (f.tags, f.entites) == (["pdf", "Énergie"], {"personnes": ["Alice"], "lieux": ["Brest"]})
    assert corrections.manuels(f) == set()
    assert (await _fiche(db, ids["vide"])).tags == ["autre"]
    assert await _fiche(db, ids["exif"]) is None                             # sa fiche était née du lot


@pytest.mark.parametrize("corps, code", [
    ({}, 400), ({"tags": ["  "]}, 400), ({"pays": "France"}, 400), ({"date": "2099"}, 400), ({"date": "hier"}, 400),
    ({"date": "2020", "niveau": "force"}, 422), ({"date": "2020", "sous": "../x"}, 400), ({"evenement": "x" * 201}, 422),
])
async def test_une_demande_impossible_est_refusee(cadre, corps, code):
    client, _, emp, _, _ = cadre
    for fin in ("", "/apercu"):
        assert (await client.post(f"{BASE}/{emp}/remplissage{fin}", json=corps)).status_code == code


async def test_la_lecture_de_nuit_respecte_une_saisie_faite_avant_elle(cadre):
    client, db, emp, ids, _ = cadre
    await _post(client, emp, {"date": "2020", "nature": "photos"})
    x = await db.get(DocumentInfos, ids["vide"], populate_existing=True)
    assert x.entete_lu_le is None and ids["vide"] in await lp.a_lire(db, JOUR)        # encore à lire
    assert await lp.assurer_lignes(db, DocumentInfos, [ids["vide"]]) == set()         # la ligne existe : pas de heurt
    lp.appliquer(x, "a.jpg", f"{RACINE}/Photos/2018/a.jpg", "h", lp.Entete(prise=datetime(2018, 5, 1)), JOUR)
    assert (x.date_valeur, x.date_source) == (date(2020, 1, 1), "main")
