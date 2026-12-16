"""
SeedMover piloté par Matothèque — étape 4, les règles : destination prise dans le plan de classement (D5),
traduite pour la connexion de SeedMover choisie ; règle créée ARRÊTÉE. Données FICTIVES.
"""
import json

import httpx
import pytest

from models.plan_classement import PlanNoeud
from services.telechargements import client as sm_client
from services.telechargements.regles import destination_pour
from tests.test_telechargements_connexion import FauxSeedMover, _regler, api  # noqa: F401

CONNS = [
    {"id": "sb", "name": "Seedbox", "kind": "sftp", "root_path": "/home/x", "readonly": True},
    {"id": "nas", "name": "NAS", "kind": "sftp", "root_path": "/", "readonly": False},
    {"id": "video", "name": "NAS vidéo", "kind": "local", "root_path": "/volume1/video", "readonly": False},
    {"id": "autre", "name": "Disque", "kind": "local", "root_path": "/mnt/disque", "readonly": False},
]


@pytest.mark.parametrize("racine,partage,chemin,attendu", [
    ("/", "video", "Films", "/video/Films"),
    ("/volume1", "video", "Films", "/video/Films"),
    ("/volume1/video", "video", "Films", "/Films"),
    ("/volume1/video/", "video", "Films/Sagas", "/Films/Sagas"),
    ("/volume1/video/Films", "video", "Films/Sagas", "/Sagas"),
    ("/volume1/video/Films", "video", "Séries", None),
    ("/volume1/music", "video", "Films", None),
    ("/mnt/disque", "video", "Films", None),
    ("/", "video", "../etc", None),
])
def test_destination_pour(racine, partage, chemin, attendu):
    assert destination_pour(racine, partage, chemin) == attendu


class FauxRegles(FauxSeedMover):
    def __init__(self) -> None:
        super().__init__()
        self.ecrit: list[tuple[str, str, object]] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        rep = super().__call__(req)
        chemin = req.url.path
        if rep.status_code != 200 or not chemin.startswith("/api/") or chemin == "/api/version":
            return rep
        ok = lambda d, code=200: httpx.Response(code, json={"ok": True, "data": d})   # noqa: E731
        if req.method == "GET" and chemin == "/api/connections":
            return ok(CONNS)
        if req.method == "GET" and chemin == "/api/auto-download/strategies":
            return ok([{"name": "flat", "label": "Plat"}, {"name": "movie_by_letter", "label": "Films — par lettre"}])
        corps = json.loads(req.content or b"null")
        self.ecrit.append((req.method, chemin, corps))
        if req.method == "POST" and chemin == "/api/auto-download/rules":
            return ok({"id": 5, **corps}, 201)
        if req.method == "PUT":
            return ok({"id": 5, "enabled": True, **corps})
        if req.method == "DELETE":
            return httpx.Response(204)
        return rep


@pytest.fixture
def faux(monkeypatch):
    f = FauxRegles()
    monkeypatch.setattr(sm_client, "TRANSPORT", httpx.MockTransport(f))
    return f


@pytest.fixture
async def plan(db_session):
    films = PlanNoeud(partage="video", nom="Films", chemin="Films", origine="modele")
    musique = PlanNoeud(partage="music", nom="Albums", chemin="Albums", origine="modele")
    db_session.add_all([films, musique])
    await db_session.commit()
    return {"films": films.id, "musique": musique.id}


def _regle(**kw):
    return {"nom": "Films", "source_conn": "sb", "sous_dossier": "/films/", "filtre": "", "dest_conn": "video",
            "noeud_id": 0, "strategie": "movie_by_letter", "si_existe": "skip", **kw}


@pytest.mark.asyncio
async def test_options(api, faux, plan):
    await _regler(api)
    o = (await api.get("/api/telechargements/regles/options")).json()
    assert [s["id"] for s in o["strategies"]] == ["flat", "movie_by_letter"]
    dest = {(d["connexion"], d["libelle"]): d["chemin"] for d in o["destinations"]}
    assert dest == {("nas", "music › Albums"): "/music/Albums", ("nas", "video › Films"): "/video/Films",
                    ("video", "video › Films"): "/Films"}
    assert "root_path" not in str(o) and "/home/x" not in str(o)    # la racine de la seedbox ne sort pas


@pytest.mark.asyncio
async def test_creer_regle_arretee_destination_recalculee(api, faux, plan):
    await _regler(api)
    r = await api.post("/api/telechargements/regles", json=_regle(noeud_id=plan["films"]))
    assert r.status_code == 200 and r.json() == {"id": 5, "active": False}
    methode, chemin, corps = faux.ecrit[-1]
    assert (methode, chemin) == ("POST", "/api/auto-download/rules")
    assert corps == {"name": "Films", "source_conn": "sb", "source_subfolder": "films", "name_regex": ".*",
                     "dest_conn": "video", "dest_root": "/Films", "strategy": "movie_by_letter",
                     "on_existing": "skip", "enabled": False}


@pytest.mark.asyncio
async def test_refus(api, faux, plan):
    await _regler(api)
    # Musique n'est pas visible depuis la connexion « video » ; la seedbox est en lecture seule ; filtre cassé.
    for corps, morceau in [(_regle(noeud_id=plan["musique"]), "pas visible"),
                           (_regle(noeud_id=plan["films"], dest_conn="sb"), "lecture seule"),
                           (_regle(noeud_id=plan["films"], filtre="(abc"), "Filtre de noms invalide"),
                           (_regle(noeud_id=999), "plus dans le plan")]:
        r = await api.post("/api/telechargements/regles", json=corps)
        assert r.status_code == 400 and morceau in r.json()["detail"], corps
    assert faux.ecrit == []


@pytest.mark.asyncio
async def test_modifier_puis_supprimer(api, faux, plan):
    await _regler(api)
    r = await api.put("/api/telechargements/regles/5", json=_regle(noeud_id=plan["films"], dest_conn="nas"))
    assert r.json() == {"id": 5, "active": True}
    assert faux.ecrit[-1][2]["dest_root"] == "/video/Films" and "enabled" not in faux.ecrit[-1][2]
    r = await api.delete("/api/telechargements/regles/5")
    assert r.json() == {"id": 5, "supprimee": True}
