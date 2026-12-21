"""Rangement › Photos (étape 2) : ce qui est hors de Synology Photos, par dossier. Chemins fictifs, rien n'est écrit."""
from datetime import datetime, timezone

import pytest
from fakes.depot_memoire import DepotMemoire

from models.document import Document
from models.document_infos import DocumentInfos
from services.rangement import photos_a_ranger as pr
from services.rangement import service

NAS = "smb://nas"
LE = datetime(2019, 7, 14, 10, 30, 5)


@pytest.mark.parametrize("chemin, attendu", [
    ("photo/a.jpg", ("en_place", None)), ("Photo/2019/a.jpg", ("en_place", None)),
    ("homes/Tom/Photos/a.jpg", ("en_place", None)), ("homes/Tom/photos/x/y/a.jpg", ("en_place", None)),
    ("homes/Tom/Photos/MobileBackup/a.jpg", ("en_place", None)),
    ("homes/Tom/MobileBackup/2020/a.jpg", ("telephone", None)),
    ("music/Album/cover.jpg", ("ignoree", None)), ("video/Film/poster.jpg", ("ignoree", None)),
    ("homes/Tom/images/Photos/a.jpg", ("ailleurs", f"{NAS}/homes/Tom")),
    ("homes/Photos/a.jpg", ("ailleurs", f"{NAS}/homes/Photos")), ("homes/a.jpg", ("ailleurs", f"{NAS}/homes")),
    ("photos/a.jpg", ("ailleurs", f"{NAS}/photos")), ("Partage/x/a.jpg", ("ailleurs", f"{NAS}/Partage")),
])
def test_ou_est_une_image(chemin, attendu):
    assert pr.situer(f"{NAS}/{chemin}") == attendu


def test_un_fichier_du_serveur_ne_compte_pas():
    assert pr.situer("/app/storage/uploads/a.jpg") == ("ignoree", None)


def test_doublons_probables():
    t = f"{NAS}/homes/Tom"
    r = pr.regrouper([
        (f"{NAS}/photo/x.jpg", 100, LE, None, 0),
        (f"{t}/a/x.jpg", 100, LE, None, 0),                               # déjà dans Synology Photos
        (f"{t}/a/taille.jpg", 101, LE, None, 0),                          # même seconde, autre taille
        (f"{t}/a/y.jpg", 200, LE, None, 0), (f"{t}/b/y.jpg", 200, LE, None, 0),   # deux fois ailleurs
        (f"{t}/b/s1.jpg", None, LE, None, 0), (f"{t}/b/s2.jpg", None, LE, None, 0),   # taille inconnue : on ne dit rien
        (f"{NAS}/photo/logo.jpg", 300, None, None, 0), (f"{t}/b/logo.jpg", 300, None, None, 0),
    ])
    assert [(d["chemin"][len(t) + 1:], d["photos"], d["deja"], d["doubles"], d["autres"]) for d in r["dossiers"]] == [
        ("a", 3, 1, 1, 0), ("b", 3, 0, 1, 1)]


@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


async def test_par_dossier(client, db_session, depot):
    for t in (DocumentInfos, Document):
        await db_session.execute(t.__table__.delete())

    async def ajouter(chemin, statut="catalogued", lu=True, **infos):
        nom, chemin = chemin.rsplit("/", 1)[-1], f"{NAS}/{chemin}"
        d = Document(nom=nom, chemin=chemin, extension=nom.rsplit(".", 1)[-1], hash_sha256=chemin[-60:], statut=statut, taille_octets=10)
        db_session.add(d)
        await db_session.flush()
        if lu:
            db_session.add(DocumentInfos(document_id=d.id, entete_empreinte=chemin[-60:], entete_lu_le=datetime.now(timezone.utc), **infos))

    canada = "homes/MLB/ML/2024-10 Canada"
    await ajouter(f"{canada}/a.jpg", prise_le=datetime(2024, 10, 2, 9), lieu_valeur="Québec", lieu_etat="posee")
    await ajouter(f"{canada}/b.heic", prise_le=datetime(2024, 10, 9, 9), lieu_valeur="Lyon", lieu_etat="proposee")
    await ajouter(f"{canada}/plan.jpg")
    await ajouter(f"{canada}/c.jpg", lu=False)
    await ajouter(f"{canada}/parti.jpg", statut="absent", prise_le=LE)
    await ajouter("homes/MLB/site/logo.jpg")
    await ajouter("homes/Tom/vrac/d.jpg", lu=False)
    await ajouter("homes/Tom/MobileBackup/e.jpg", prise_le=LE)
    await ajouter("photo/f.jpg", prise_le=LE)
    await ajouter("homes/Tom/film.mp4", prise_le=LE)
    await db_session.commit()

    r = (await client.get("/api/inventaire/photos")).json()
    assert (r["decisions"], r["emplacements"]) == ([], [])   # étape 3 : rien de décidé, aucun emplacement déclaré
    assert r["telephone"] == 1
    assert r["endroits"] == [{"chemin": f"{NAS}/homes/MLB", "images": 5, "photos": 2, "a_lire": 1},
                             {"chemin": f"{NAS}/homes/Tom", "images": 1, "photos": 0, "a_lire": 1}]
    assert r["dossiers"] == [{   # un dossier sans aucune photo n'est pas listé
        "chemin": f"{NAS}/{canada}", "endroit": f"{NAS}/homes/MLB", "photos": 2, "autres": 1, "a_lire": 1, "octets": 20,
        "de": "2024-10-02", "a": "2024-10-09", "lieux": {"Québec": 1}, "deja": 0, "doubles": 0}]
