"""
SeedMover piloté par Matothèque — étape 4, les actions : pause, annulation, règle activée ou coupée, essai à
blanc, lancer maintenant. Le faux SeedMover répond avec l'enveloppe du vrai. Données FICTIVES.
"""
import json

import httpx
import pytest

from services.telechargements import client as sm_client
from tests.test_telechargements_connexion import FauxSeedMover, _regler, api  # noqa: F401


class FauxActions(FauxSeedMover):
    def __init__(self) -> None:
        super().__init__()
        self.appels: list[tuple[str, str, object]] = []
        self.delais: list[float | None] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        rep = super().__call__(req)
        chemin = req.url.path
        if rep.status_code != 200 or not chemin.startswith("/api/") or req.method == "GET":
            return rep
        self.appels.append((req.method, chemin, json.loads(req.content or b"null")))
        self.delais.append(req.extensions.get("timeout", {}).get("read"))
        ok = lambda d, code=200: httpx.Response(code, json={"ok": True, "data": d})   # noqa: E731
        if chemin == "/api/transfer/pause":
            return ok({"paused": json.loads(req.content)["paused"]})
        if chemin == "/api/transfer/7/cancel":
            return ok({"id": 7, "status": "cancelled"})
        if chemin == "/api/transfer/99/cancel":
            return httpx.Response(404, json={"ok": False, "error": "transfert inconnu : 99", "code": "NOT_FOUND"})
        if chemin == "/api/auto-download/rules/1":
            return ok({"id": 1, "enabled": json.loads(req.content)["enabled"]})
        if chemin == "/api/auto-download/rules/1/dry-run":
            return ok({"matches": [{"name": "Film (fictif)", "size": 1000, "src_path": "/films/Film",
                                    "dst_path": "/Films/Film (fictif)", "placement": {"is_fallback": True}}]})
        if chemin == "/api/auto-download/rules/2/dry-run":
            return ok({"error": "list échoue : délai", "matches": []})
        if chemin == "/api/auto-download/rules/1/run-now":
            return ok({"matched": 3, "enqueued": 1, "skipped_seen": 2, "skipped_exists": 0, "errors": ["x: refus"]})
        return rep


@pytest.fixture
def faux(monkeypatch):
    f = FauxActions()
    monkeypatch.setattr(sm_client, "TRANSPORT", httpx.MockTransport(f))
    return f


@pytest.mark.asyncio
async def test_pas_regle(api):
    assert (await api.post("/api/telechargements/pause", json={"en_pause": True})).status_code == 409


@pytest.mark.asyncio
async def test_pause_puis_reprise(api, faux):
    await _regler(api)
    assert (await api.post("/api/telechargements/pause", json={"en_pause": True})).json() == {"en_pause": True}
    assert (await api.post("/api/telechargements/pause", json={"en_pause": False})).json() == {"en_pause": False}
    assert [a[2] for a in faux.appels] == [{"paused": True}, {"paused": False}]
    assert faux.connexions == 1


@pytest.mark.asyncio
async def test_annuler(api, faux):
    await _regler(api)
    assert (await api.post("/api/telechargements/transferts/7/annuler")).json() == {"id": 7, "statut": "cancelled"}
    rep = await api.post("/api/telechargements/transferts/99/annuler")
    assert rep.status_code == 502 and "Introuvable" in rep.json()["detail"]


@pytest.mark.asyncio
async def test_regle_coupee(api, faux):
    await _regler(api)
    r = await api.put("/api/telechargements/regles/1/active", json={"active": False})
    assert r.json() == {"id": 1, "active": False}
    assert faux.appels[-1] == ("PUT", "/api/auto-download/rules/1", {"enabled": False})


@pytest.mark.asyncio
async def test_essai_a_blanc(api, faux):
    await _regler(api)
    r = (await api.post("/api/telechargements/regles/1/essai")).json()
    assert r == {"erreur": None, "elements": [{"nom": "Film (fictif)", "taille": 1000,
                                               "destination": "/Films/Film (fictif)", "rangement_par_defaut": True}]}
    assert faux.delais[-1] == 120.0                     # SeedMover liste la seedbox : délai long
    r = (await api.post("/api/telechargements/regles/2/essai")).json()
    assert r == {"erreur": "list échoue : délai", "elements": []}


@pytest.mark.asyncio
async def test_lancer(api, faux):
    await _regler(api)
    r = (await api.post("/api/telechargements/regles/1/lancer")).json()
    assert r == {"trouves": 3, "ajoutes": 1, "deja_vus": 2, "deja_presents": 0, "erreurs": ["x: refus"]}


@pytest.mark.asyncio
async def test_identifiants_refuses_oublient_la_session(api, faux, db_session):
    from services.telechargements import reglages
    await _regler(api, secret="faux-mot-de-passe")
    rep = await api.post("/api/telechargements/pause", json={"en_pause": True})
    assert rep.status_code == 502
    c = await reglages.connecteur(db_session)
    assert c.dernier_etat == "refuse" and c.session_chiffree is None


def test_actions_reservees_aux_admins():
    from services import acces
    for m, chemin in [("POST", "/api/telechargements/pause"), ("POST", "/api/telechargements/regles/1/lancer"),
                      ("PUT", "/api/telechargements/regles/1/active")]:
        assert acces.classer(m, chemin) == acces.ADMIN
