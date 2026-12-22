"""Rangement › Photos (étape 3) : à qui sont les photos, et les préparer au rangement. Chemins fictifs, aucun réseau."""
from datetime import datetime, timezone

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.document import Document
from models.document_infos import DocumentInfos
from models.photo_decision import PhotoDecision
from models.plan_classement import PlanProposition
from services.rangement import deplacements, service
from services.rangement import photos_decisions as pd
from services.rangement.depot import Element, Emplacement

NAS = "smb://192.0.2.1"
TOM = f"{NAS}/homes/Tom"
LE = datetime(2024, 10, 2, 9, 30, 5)


# --------------------------------------------------------------------------- #
# Règles                                                                        #
# --------------------------------------------------------------------------- #
def test_la_decision_d_un_parent_vaut_pour_ses_sous_dossiers():
    decisions = {f"{TOM}/Images": ("thomas", "dossier"), f"{TOM}/Images/Perso": ("laisser", "dossier")}
    assert pd.decision_de(f"{TOM}/Images/Canada/jour1", decisions) == (f"{TOM}/Images", "thomas", "dossier")
    assert pd.decision_de(f"{TOM}/images/perso/x", decisions)[1] == "laisser"     # sans casse, la plus proche gagne
    assert pd.decision_de(f"{TOM}/Imagesbis", decisions) is None                   # un voisin au nom proche : non


def test_cibles():
    assert pd.cible(f"{TOM}/a/b.jpg", "thomas") == f"{TOM}/Photos"
    assert pd.cible(f"{TOM}/a/b.jpg", "marie_laure") == f"{NAS}/homes/MLB/Photos"
    assert pd.cible(f"{TOM}/a/b.jpg", "commun") == f"{NAS}/photo"
    assert pd.cible(f"{TOM}/a/b.jpg", "laisser") is None


def test_destinations():
    vers = f"{TOM}/Photos"
    canada = f"{TOM}/Images/2024-10 Canada"
    assert pd.destination(f"{canada}/jour1/a.jpg", canada, "dossier", LE, vers, TOM) == f"{vers}/2024-10 Canada/jour1"
    assert pd.destination(f"{canada}/a.jpg", canada, "dossier", LE, vers, TOM) == f"{vers}/2024-10 Canada"
    assert pd.destination(f"{canada}/a.jpg", canada, "mois", LE, vers, TOM) == f"{vers}/2024/2024-10"
    # Décidé à la racine du compte : « Photos/Tom » n'aurait pas de sens.
    assert pd.destination(f"{TOM}/Images/a.jpg", TOM, "dossier", LE, vers, TOM) == f"{vers}/2024/2024-10"


def _emp(i, racine, actif=True):
    return Emplacement(id=i, libelle=str(i), racine=racine, actif=actif, source="smb")


def test_ce_qu_attend_une_decision():
    emps = [_emp(3, TOM), _emp(5, f"{NAS}/photo")]
    assert pd.attente(f"{TOM}/Images", "thomas", emps) == (3, None)
    assert pd.attente(f"{NAS}/homes/MLB/ML", "marie_laure", emps) == (None, "emplacement")   # départ à déclarer
    assert pd.attente(f"{TOM}/Images", "marie_laure", emps) == (None, "arrivee")             # homes/MLB à déclarer
    assert pd.attente(f"{TOM}/Images", "commun", emps) == (3, None)                          # vers « photo » : étape 4
    assert pd.attente(f"{NAS}/homes/tclement/x", "thomas", emps) == (None, "emplacement")
    assert pd.attente(f"{NAS}/homes/tclement/x", "thomas", [*emps, _emp(7, f"{NAS}/homes/tclement")]) == (7, None)
    assert pd.attente(f"{TOM}/Images", "laisser", emps) == (None, None)
    assert pd.attente(f"{TOM}/Images", "thomas", [_emp(3, TOM, actif=False)]) == (None, "emplacement")


def test_choisir_ecarte_doublons_et_autres_comptes():
    lignes = [
        (f"{NAS}/photo/x.jpg", 100, LE),                       # en place
        (f"{TOM}/Images/a.jpg", 100, LE),                      # même taille, même seconde : doublon probable
        (f"{TOM}/Images/b.jpg", 200, LE),
        (f"{TOM}/MobileBackup/c.jpg", 300, LE),                # jamais touchée
        (f"{TOM}/Perso/d.jpg", 400, LE),                       # laissée
        (f"{TOM}/Pour ML/e.jpg", 500, LE),                     # vers un compte qui n'est pas un emplacement
        (f"{TOM}/Rien/f.jpg", 600, LE),                        # pas décidée
        (f"{NAS}/homes/MLB/g.jpg", 700, LE),                   # hors de cet emplacement
    ]
    decisions = {f"{TOM}/Images": ("thomas", "dossier"), f"{TOM}/Perso": ("laisser", "dossier"),
                 f"{TOM}/Pour ML": ("marie_laure", "dossier"), f"{NAS}/homes/MLB": ("marie_laure", "mois")}
    retenues, compte = pd.choisir(lignes, decisions, TOM)
    assert [(c.chemin, c.vers) for c in retenues] == [(f"{TOM}/Images/b.jpg", f"{TOM}/Photos/Images")]
    assert dict(compte) == {"doublons": 1, "laissees": 1, "sans_arrivee": 1}
    # Étape 4 : homes/MLB déclaré → la photo part vers l'autre compte (le lot la copiera).
    retenues, compte = pd.choisir(lignes, decisions, TOM, [f"{NAS}/homes/MLB"])
    assert (f"{TOM}/Pour ML/e.jpg", f"{NAS}/homes/MLB/Photos/Pour ML") in [(c.chemin, c.vers) for c in retenues]
    assert "sans_arrivee" not in compte


# --------------------------------------------------------------------------- #
# Parcours complet, par les routes                                              #
# --------------------------------------------------------------------------- #
@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


async def _poser(db, depot, emp, fichiers: list[tuple[str, int, datetime | None]], scannes: bool = True):
    """(chemin dans l'emplacement, taille, prise de vue) : fiches de la GED, et vues au scan."""
    scan = await depot.ouvrir_scan(emp.id, "test") if scannes else None
    faits: set[str] = set()
    for chemin, taille, prise in fichiers:
        morceaux = chemin.split("/")
        if scannes:
            for i in range(1, len(morceaux)):
                d = "/".join(morceaux[:i])
                if d not in faits:
                    faits.add(d)
                    await depot.ajouter(emp.id, scan, "/".join(morceaux[:i - 1]),
                                        [Element(nom=morceaux[i - 1], est_dossier=True, taille=0, mtime=None)])
            await depot.ajouter(emp.id, scan, "/".join(morceaux[:-1]),
                                [Element(nom=morceaux[-1], est_dossier=False, taille=taille, mtime=None)])
        absolu = f"{emp.racine}/{chemin}"
        doc = Document(chemin=absolu, nom=morceaux[-1], extension="jpg", hash_sha256=absolu[-60:], taille_octets=taille,
                       statut="catalogued")
        db.add(doc)
        await db.flush()
        db.add(DocumentInfos(document_id=doc.id, entete_empreinte=absolu[-60:], entete_lu_le=datetime.now(timezone.utc),
                             prise_le=prise))
    await db.commit()


@pytest.fixture
async def tom(depot, db_session):
    for t in (PlanProposition, PhotoDecision, DocumentInfos, Document):
        await db_session.execute(t.__table__.delete())
    e = await depot.creer_emplacement("Home-TOM", TOM, source="smb", source_id="s", partage="homes", sous_dossier="/Tom")
    await _poser(db_session, depot, e, [
        ("Images/2024-10 Canada/a.jpg", 10, LE),
        ("Images/2024-10 Canada/jour1/b.jpg", 11, datetime(2024, 10, 3, 8)),
        ("Images/2024-10 Canada/plan.jpg", 12, None),                       # pas une photo : reste
        ("Images/2024-10 Canada/copie.jpg", 13, datetime(2023, 5, 1, 7)),   # déjà en place (ci-dessous)
        ("Photos/2023/x.jpg", 13, datetime(2023, 5, 1, 7)),
        ("vrac.jpg", 14, datetime(2022, 1, 9, 7)),
        ("MobileBackup/m.jpg", 15, LE),
    ])
    return e


async def test_decider_preparer_et_lot_des_photos_seulement(client, db_session, depot, tom):
    canada = f"{TOM}/Images/2024-10 Canada"
    r = await client.put("/api/inventaire/photos/decisions", json={"chemins": [canada], "choix": "thomas"})
    assert r.status_code == 200, r.text
    await client.put("/api/inventaire/photos/decisions", json={"chemins": [TOM], "choix": "thomas", "mode": "mois"})

    # Une proposition du plan, d'une autre origine, n'entre pas dans un lot de l'onglet Photos.
    db_session.add(PlanProposition(emplacement_id=tom.id, chemin="autre.pdf", est_dossier=False, taille=1,
                                   destination="Documents", par="regle", statut="validee"))
    await db_session.commit()

    r = await client.post(f"/api/inventaire/photos/preparer/{tom.id}")
    assert r.status_code == 200, r.text
    assert r.json() == {"preparees": 3, "doublons": 1, "sans_arrivee": 0, "laissees": 0, "introuvables": 0,
                        "deja_decidees": 0, "retirees": 0}
    props = {p.chemin: p.destination for p in (await db_session.execute(
        select(PlanProposition).where(PlanProposition.par == "photos"))).scalars().all()}
    assert props == {"Images/2024-10 Canada/a.jpg": "Photos/2024-10 Canada",
                     "Images/2024-10 Canada/jour1/b.jpg": "Photos/2024-10 Canada/jour1",
                     "vrac.jpg": "Photos/2022/2022-01"}

    ops = await deplacements.apercu(db_session, depot, tom, origine="photos")
    assert sorted((o["source"], o["dossier"]) for o in ops) == sorted(props.items())
    assert len(await deplacements.apercu(db_session, depot, tom)) == 4   # sans filtre : la proposition du plan aussi

    etat = (await client.get("/api/inventaire/photos")).json()
    assert {d["chemin"]: (d["choix"], d["emplacement_id"], d["attente"]) for d in etat["decisions"]} == {
        canada: ("thomas", tom.id, None), TOM: ("thomas", tom.id, None)}
    assert [(e["id"], e["preparees"]) for e in etat["emplacements"]] == [(tom.id, 3)]

    # Changer d'avis retire ce qui était préparé sous ce dossier, et pas le reste.
    r = await client.put("/api/inventaire/photos/decisions", json={"chemins": [canada], "choix": "laisser"})
    assert r.json() == {"dossiers": 1, "propositions_retirees": 2}
    r = await client.post(f"/api/inventaire/photos/preparer/{tom.id}")
    assert r.json()["preparees"] == 1 and r.json()["laissees"] == 3   # a, b et la copie
    # Retirer la décision de la racine retire aussi ce qu'elle avait préparé.
    r = await client.put("/api/inventaire/photos/decisions", json={"chemins": [TOM]})
    assert r.json() == {"dossiers": 1, "propositions_retirees": 1}
    r = await client.post(f"/api/inventaire/photos/preparer/{tom.id}")
    assert r.json()["preparees"] == 0
    assert (await db_session.execute(select(PlanProposition.par))).scalars().all() == ["regle"]


async def test_une_photo_pas_vue_au_scan_n_est_pas_preparee(client, db_session, depot, tom):
    await _poser(db_session, depot, tom, [("Nouveau/n.jpg", 20, LE)], scannes=False)
    await client.put("/api/inventaire/photos/decisions", json={"chemins": [f"{TOM}/Nouveau"], "choix": "thomas"})
    r = (await client.post(f"/api/inventaire/photos/preparer/{tom.id}")).json()
    assert (r["preparees"], r["introuvables"]) == (0, 1)


async def test_une_decision_deja_prise_dans_le_plan_est_gardee(client, db_session, depot, tom):
    db_session.add(PlanProposition(emplacement_id=tom.id, chemin="vrac.jpg", est_dossier=False, taille=14,
                                   destination="Divers", par="regle", statut="refusee"))
    await db_session.commit()
    await client.put("/api/inventaire/photos/decisions", json={"chemins": [TOM], "choix": "thomas"})
    r = (await client.post(f"/api/inventaire/photos/preparer/{tom.id}")).json()
    assert r["deja_decidees"] == 1


@pytest.mark.parametrize("corps, message", [
    ({"chemins": [f"{TOM}/Photos/2023"], "choix": "thomas"}, "déjà dans Synology Photos"),
    ({"chemins": [f"{TOM}/MobileBackup"], "choix": "thomas"}, "sauvegarde"),
    ({"chemins": [f"{TOM}/Images"], "choix": "tout"}, "Choix inconnu"),
    ({"chemins": [f"{TOM}/Images"], "choix": "thomas", "mode": "jour"}, "Mode inconnu"),
    ({"chemins": [], "choix": "thomas"}, "Aucun dossier"),
])
async def test_refus(client, tom, corps, message):
    r = await client.put("/api/inventaire/photos/decisions", json=corps)
    assert r.status_code == 400 and message in r.json()["detail"]


async def test_preparer_un_emplacement_inconnu(client, tom):
    assert (await client.post("/api/inventaire/photos/preparer/999")).status_code == 404
