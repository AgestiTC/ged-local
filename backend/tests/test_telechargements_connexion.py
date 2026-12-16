"""
SeedMover piloté par Matothèque — étape 2, la connexion (plan lycostorrent + SeedMover, D1 « cliente »).
Un FAUX SeedMover reproduit le vrai : formulaire /login avec CSRF, cookie de session, jeton CSRF dans la page,
401 sur l'API sans session, 5 connexions par minute. Aucune vraie appli n'est appelée. Données FICTIVES.
"""
import json
import secrets

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.telechargements import SeedmoverConnecteur
from services import acces, crypto
from services.telechargements import client as sm_client
from services.telechargements import reglages

URL = "http://192.168.0.10:8780"
COMPTE, MDP = "admin", "mot-de-passe-fictif"


class FauxSeedMover:
    """Le strict nécessaire du vrai SeedMover (Flask, session signée remplacée par un dictionnaire)."""

    def __init__(self, jeton: str | None = None) -> None:
        self.sessions: dict[str, dict] = {}
        self.connexions = 0
        self.limite = 5
        self.jeton = jeton
        self.ecritures: list[dict] = []

    def _session(self, req: httpx.Request) -> tuple[str, dict]:
        sid = req.headers.get("cookie", "").partition("session=")[2].split(";")[0]
        if sid not in self.sessions:
            sid = secrets.token_hex(8)
            self.sessions[sid] = {"csrf": secrets.token_hex(8)}
        return sid, self.sessions[sid]

    def __call__(self, req: httpx.Request) -> httpx.Response:
        sid, s = self._session(req)
        cookie = {"set-cookie": f"session={sid}; HttpOnly; Path=/"}
        chemin = req.url.path
        if chemin == "/login" and req.method == "GET":
            return httpx.Response(200, headers=cookie, text=f'<form><input type="hidden" name="csrf" value="{s["csrf"]}">')
        if chemin == "/login" and req.method == "POST":
            self.connexions += 1
            if self.connexions > self.limite:
                return httpx.Response(429, headers=cookie, text="trop")
            form = dict(x.split("=", 1) for x in req.content.decode().split("&"))
            if form.get("csrf") != s["csrf"]:
                return httpx.Response(400, headers=cookie, text="CSRF token invalide")
            if form.get("username") != COMPTE or form.get("password") != MDP.replace("-", "-"):
                return httpx.Response(401, headers=cookie, text="Identifiants invalides")
            nouveau = secrets.token_hex(8)                  # session.clear() puis nouveau jeton CSRF
            self.sessions[nouveau] = {"csrf": secrets.token_hex(8), "user": COMPTE}
            return httpx.Response(302, headers={"location": "/", "set-cookie": f"session={nouveau}; HttpOnly; Path=/"})
        if chemin == "/":
            if not s.get("user"):
                return httpx.Response(302, headers={"location": "/login?next=/"})
            return httpx.Response(302, headers={"location": "/transferts"})
        if chemin == "/transferts":
            return httpx.Response(200, text=f'<head><meta name="csrf-token" content="{s["csrf"]}"></head>')
        if chemin.startswith("/api/"):
            jeton_ok = self.jeton and req.headers.get("authorization") == f"Bearer {self.jeton}"
            if not (s.get("user") or jeton_ok):
                return httpx.Response(401, json={"error": "Non authentifié."})
            if req.method != "GET" and not jeton_ok:
                if req.headers.get("x-csrf-token") != s["csrf"]:
                    return httpx.Response(400, json={"error": "CSRF token invalide"})
                self.ecritures.append(json.loads(req.content or b"null"))
            if chemin == "/api/version":
                return httpx.Response(200, json={"version": "0.10.0"})
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404)


@pytest.fixture
def faux(monkeypatch):
    f = FauxSeedMover()
    monkeypatch.setattr(sm_client, "TRANSPORT", httpx.MockTransport(f))
    return f


@pytest_asyncio.fixture
async def api(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def _regler(api, **kw):
    corps = {"url": URL, "mode": "compte", "compte": COMPTE, "secret": MDP, **kw}
    return await api.put("/api/telechargements/reglages", json=corps)


# ─── Client seul ─────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_connexion_puis_session_reutilisee(faux):
    async with sm_client.ClientSeedMover(URL, mode="compte", compte=COMPTE, secret=MDP) as sm:
        assert await sm.version() == "0.10.0"
        await sm.appeler("POST", "/api/queue/add", json={"chemin": "/a"})   # écriture : CSRF de la session
        session = sm.session
    assert faux.connexions == 1 and faux.ecritures == [{"chemin": "/a"}]
    async with sm_client.ClientSeedMover(URL, mode="compte", compte=COMPTE, secret=MDP, session=session) as sm:
        assert await sm.version() == "0.10.0"
        assert sm.session_changee is False
    assert faux.connexions == 1                  # aucune nouvelle connexion : la limite de 5/min tient


@pytest.mark.asyncio
async def test_session_expiree_une_seule_reconnexion(faux):
    perimee = {"cookies": {"session": "inconnue"}, "csrf": "x"}
    async with sm_client.ClientSeedMover(URL, mode="compte", compte=COMPTE, secret=MDP, session=perimee) as sm:
        assert await sm.version() == "0.10.0"
        assert sm.session_changee and sm.session["cookies"]["session"] != "inconnue"
    assert faux.connexions == 1


@pytest.mark.asyncio
async def test_mauvais_mot_de_passe(faux):
    with pytest.raises(sm_client.IdentifiantsRefuses):
        async with sm_client.ClientSeedMover(URL, mode="compte", compte=COMPTE, secret="faux") as sm:
            await sm.version()


@pytest.mark.asyncio
async def test_trop_de_connexions(faux):
    faux.limite = 0
    with pytest.raises(sm_client.TropDeConnexions):
        async with sm_client.ClientSeedMover(URL, mode="compte", compte=COMPTE, secret=MDP) as sm:
            await sm.version()


@pytest.mark.asyncio
async def test_mode_jeton_sans_connexion(faux):
    faux.jeton = "jeton-fictif"
    async with sm_client.ClientSeedMover(URL, mode="jeton", secret="jeton-fictif") as sm:
        assert await sm.version() == "0.10.0"
        await sm.appeler("POST", "/api/transfer/pause", json={})
    assert faux.connexions == 0


@pytest.mark.asyncio
async def test_injoignable(monkeypatch):
    def coupe(req):
        raise httpx.ConnectError("refusé", request=req)
    monkeypatch.setattr(sm_client, "TRANSPORT", httpx.MockTransport(coupe))
    with pytest.raises(sm_client.SeedMoverInjoignable):
        async with sm_client.ClientSeedMover(URL, mode="compte", compte=COMPTE, secret=MDP) as sm:
            await sm.version()


@pytest.mark.parametrize("url", ["http://8.8.8.8:8780", "ftp://192.168.0.10", "http://192.168.0.10:8780/chemin",
                                 "http://user:mdp@192.168.0.10:8780"])
@pytest.mark.asyncio
async def test_adresses_refusees(url):
    with pytest.raises(sm_client.ErreurSeedMover):
        async with sm_client.ClientSeedMover(url, mode="compte", compte=COMPTE, secret=MDP):
            pass


@pytest.mark.asyncio
async def test_seule_l_api_est_appelee(faux):
    async with sm_client.ClientSeedMover(URL, mode="compte", compte=COMPTE, secret=MDP) as sm:
        with pytest.raises(sm_client.ErreurSeedMover):
            await sm.appeler("POST", "/logout")


# ─── Réglages et Tester (routes) ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_regler_tester_et_secret_jamais_rendu(api, faux, db_session):
    r = await _regler(api)
    assert r.status_code == 200
    corps = r.text
    assert MDP not in corps and r.json()["reglages"]["secret_defini"] is True
    t = await api.post("/api/telechargements/reglages/tester")
    assert t.status_code == 200 and t.json()["ok"] is True and "0.10.0" in t.json()["message"]
    assert MDP not in t.text and t.json()["reglages"]["session_ouverte"] is True
    c = await reglages.connecteur(db_session)
    assert crypto.decrypt(c.secret_chiffre) == MDP and MDP not in (c.session_chiffree or "")
    # Deuxième essai : la session gardée en base sert, pas de nouvelle connexion.
    await api.post("/api/telechargements/reglages/tester")
    assert faux.connexions == 1


@pytest.mark.asyncio
async def test_tester_echec_lisible(api, faux):
    await _regler(api, secret="faux")
    t = await api.post("/api/telechargements/reglages/tester")
    assert t.json()["ok"] is False and t.json()["reglages"]["dernier_etat"] == "refuse"


@pytest.mark.asyncio
async def test_secret_garde_mais_pas_vers_une_autre_adresse(api, faux):
    await _regler(api)
    assert (await _regler(api, secret=None)).status_code == 200           # inchangé : gardé
    r = await _regler(api, url="http://192.168.0.11:8780", secret=None)
    assert r.status_code == 400 and "ressaisis" in r.json()["detail"]


@pytest.mark.asyncio
async def test_adresse_publique_refusee(api):
    r = await _regler(api, url="http://8.8.8.8:8780")
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_oublier(api, faux, db_session):
    await _regler(api)
    assert (await api.delete("/api/telechargements/reglages")).json() == {"supprime": True}
    assert await reglages.connecteur(db_session) is None
    assert (await api.post("/api/telechargements/reglages/tester")).status_code == 409


def test_reserve_a_l_admin_et_interdit_aux_jetons():
    for methode in ("GET", "PUT", "POST", "DELETE"):
        assert acces.classer(methode, "/api/telechargements/reglages") == acces.ADMIN
    assert "/api/telechargements/*" in acces.INTERDIT_AUX_JETONS


def test_modele_enregistre():
    import models
    assert "SeedmoverConnecteur" in models.__all__ and SeedmoverConnecteur.__tablename__ == "seedmover_connecteurs"
