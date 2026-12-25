"""
Boîtes Microsoft 365 / Exchange / Outlook.com en OAuth — étape 13 bis (25/11/2026)
==================================================================================
L'administrateur déclare l'application une fois ; chaque utilisateur (admin ou non) connecte SA
boîte. Vérifié : `state` signé lié à la session et borné dans le temps, adresse de retour déduite du
SSO, refus en clair si l'application n'est pas réglée, retour qui enregistre la boîte avec le seul
jeton de rafraîchissement CHIFFRÉ, chaîne XOAUTH2. Comptes et jetons FICTIFS ; aucun appel réel.
"""
import base64
import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.mail import MailCompte
from services.mail import connexion
from services.mail import oauth_microsoft as ms

CAMILLE = SimpleNamespace(id=uuid.uuid4())
REGLAGES = {"client_id": "id-client-fictif", "tenant": "organizations", "secret": "secret-fictif",
            "redirect": "https://ged.exemple/api/mail/oauth/microsoft/callback"}


class TestState:
    def test_aller_retour(self):
        ms.state_verifier(ms.state_emettre("u1", maintenant=1000), "u1", maintenant=1100)

    def test_autre_session_refusee(self):
        with pytest.raises(ms.ErreurOAuth, match="session"):
            ms.state_verifier(ms.state_emettre("u1", maintenant=1000), "u2", maintenant=1100)

    def test_expire(self):
        with pytest.raises(ms.ErreurOAuth, match="expirée"):
            ms.state_verifier(ms.state_emettre("u1", maintenant=1000), "u1", maintenant=1000 + ms.STATE_DUREE_S + 1)

    def test_illisible(self):
        with pytest.raises(ms.ErreurOAuth, match="illisible"):
            ms.state_verifier("bricole", "u1")


class TestReglages:
    def test_adresse_de_retour_deduite_du_sso(self):
        valeurs = {"oidc_redirect_uri": "https://ged.exemple/api/auth/callback", "ms_oauth_client_id": "x",
                   "ms_oauth_client_secret": "y"}
        with patch("services.runtime_config.effective", side_effect=lambda k: valeurs.get(k, "")):
            r = ms.reglages()
        assert r["redirect"] == "https://ged.exemple/api/mail/oauth/microsoft/callback"
        assert r["tenant"] == "organizations" and ms.configure(r)

    def test_url_autorisation(self):
        url = ms.url_autorisation(REGLAGES, "etat")
        assert url.startswith("https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize?")
        assert "IMAP.AccessAsUser.All" in url and "offline_access" in url and "state=etat" in url

    def test_xoauth2(self):
        assert connexion._sasl("camille@exemple.test", "oauth:JETON") == "user=camille@exemple.test\x01auth=Bearer JETON\x01\x01"


def _id_token(adresse: str) -> str:
    charge = base64.urlsafe_b64encode(json.dumps({"preferred_username": adresse}).encode()).decode().rstrip("=")
    return f"entete.{charge}.signature"


class TestEchange:
    @pytest.mark.asyncio
    async def test_code_echange_et_adresse_lue(self):
        def repondre(req: httpx.Request) -> httpx.Response:
            assert b"grant_type=authorization_code" in req.content
            return httpx.Response(200, json={"access_token": "A", "refresh_token": "R",
                                             "id_token": _id_token("camille@exemple.test")})
        j = await ms.echanger_code(REGLAGES, "code", transport=httpx.MockTransport(repondre))
        assert j == {"access_token": "A", "refresh_token": "R", "adresse": "camille@exemple.test"}

    @pytest.mark.asyncio
    async def test_refus_microsoft_lisible(self):
        transport = httpx.MockTransport(lambda req: httpx.Response(
            400, json={"error_description": "AADSTS65001: consentement requis.\r\nTrace ID: x"}))
        with pytest.raises(ms.ErreurOAuth, match="AADSTS65001"):
            await ms.echanger_code(REGLAGES, "code", transport=transport)


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


def _en_tant_que(app, qui):
    from routers.mail import exiger_utilisateur, utilisateur_ou_rien
    app.dependency_overrides[exiger_utilisateur] = lambda: qui
    app.dependency_overrides[utilisateur_ou_rien] = lambda: qui


class TestRoutes:
    @pytest.mark.asyncio
    async def test_demarrer_sans_application_reglee_409(self, client):
        app, c = client
        _en_tant_que(app, CAMILLE)
        with patch.object(ms, "reglages", return_value={**REGLAGES, "client_id": ""}):
            async with c:
                r = await c.get("/api/mail/oauth/microsoft/demarrer")
        assert r.status_code == 409 and "administrateur" in r.json()["detail"]

    @pytest.mark.asyncio
    async def test_demarrer_donne_l_adresse_microsoft(self, client):
        app, c = client
        _en_tant_que(app, CAMILLE)
        with patch.object(ms, "reglages", return_value=REGLAGES):
            async with c:
                r = await c.get("/api/mail/oauth/microsoft/demarrer")
        assert r.status_code == 200 and r.json()["url"].startswith("https://login.microsoftonline.com/")

    @pytest.mark.asyncio
    async def test_retour_enregistre_la_boite_jeton_chiffre(self, client, db_session):
        app, c = client
        _en_tant_que(app, CAMILLE)
        state = ms.state_emettre(str(CAMILLE.id))
        with patch.object(ms, "reglages", return_value=REGLAGES), \
             patch.object(ms, "echanger_code", AsyncMock(return_value={
                 "access_token": "A", "refresh_token": "REFRESH-FICTIF", "adresse": "camille@exemple.test"})), \
             patch.object(connexion, "tester", AsyncMock(return_value={"dossiers": 5, "inbox": 42, "smtp": True})) as t:
            async with c:
                r = await c.get("/api/mail/oauth/microsoft/callback", params={"code": "c", "state": state})
        assert r.status_code == 302 and r.headers["location"].startswith("/mails/boites?mail=ok")
        assert t.await_args.kwargs["secret"] == "oauth:A"
        boite = (await db_session.execute(select(MailCompte))).scalar_one()
        assert boite.auth == "oauth_microsoft" and boite.adresse == "camille@exemple.test"
        assert boite.secret_chiffre is None and "REFRESH-FICTIF" not in (boite.oauth_refresh_chiffre or "")

    @pytest.mark.asyncio
    async def test_retour_avec_state_d_une_autre_session(self, client, db_session):
        app, c = client
        _en_tant_que(app, CAMILLE)
        with patch.object(ms, "reglages", return_value=REGLAGES):
            async with c:
                r = await c.get("/api/mail/oauth/microsoft/callback",
                                params={"code": "c", "state": ms.state_emettre("quelqu-un-d-autre")})
        assert r.status_code == 302 and "mail_erreur=" in r.headers["location"]
        assert (await db_session.execute(select(MailCompte))).first() is None

    @pytest.mark.asyncio
    async def test_retour_refuse_par_l_utilisateur(self, client):
        app, c = client
        _en_tant_que(app, CAMILLE)
        async with c:
            r = await c.get("/api/mail/oauth/microsoft/callback",
                            params={"error": "access_denied", "error_description": "L'utilisateur a refusé."})
        assert r.status_code == 302 and "mail_erreur=" in r.headers["location"]

    @pytest.mark.asyncio
    async def test_retour_boite_deja_connectee_par_un_autre(self, client, db_session):
        """Boîte commune : l'adresse choisie chez Microsoft est déjà connectée par quelqu'un d'autre → rien
        n'est enregistré sans accord ; le `state` « malgré le doublon » enregistre."""
        import uuid
        db_session.add(MailCompte(utilisateur_id=uuid.uuid4(), fournisseur="autre", libelle="Famille",
                                  adresse="Famille@Exemple.test", imap_hote="imap.exemple.test", imap_port=993,
                                  imap_chiffrement="ssl", identifiant="famille@exemple.test"))
        await db_session.flush()
        app, c = client
        _en_tant_que(app, CAMILLE)
        jetons = {"access_token": "A", "refresh_token": "R", "adresse": "famille@exemple.test"}
        with patch.object(ms, "reglages", return_value=REGLAGES), \
             patch.object(ms, "echanger_code", AsyncMock(return_value=jetons)), \
             patch.object(connexion, "tester", AsyncMock(return_value={"dossiers": 1, "inbox": 0, "smtp": True})):
            async with c:
                refus = await c.get("/api/mail/oauth/microsoft/callback",
                                    params={"code": "c", "state": ms.state_emettre(str(CAMILLE.id))})
                avant = len((await db_session.execute(select(MailCompte))).scalars().all())
                force = await c.get("/api/mail/oauth/microsoft/callback",
                                    params={"code": "c", "state": ms.state_emettre(str(CAMILLE.id), malgre_doublon=True)})
        assert refus.status_code == 302 and refus.headers["location"].startswith("/mails/boites?mail_deja=")
        assert avant == 1
        assert force.headers["location"].startswith("/mails/boites?mail=ok")
        assert len((await db_session.execute(select(MailCompte))).scalars().all()) == 2
