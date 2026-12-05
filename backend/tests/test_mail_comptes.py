"""
Boîtes mail — étape 13 du plan mails (25/11/2026)
=================================================
Préréglages des fournisseurs courants, « Tester et connecter » (rien n'est enregistré si la
connexion échoue), boîtes personnelles (409 sans session, 404 chez un autre), secret chiffré jamais
rendu, Microsoft refusé en clair (OAuth pas encore branché), motifs d'échec en français, connecteur
Mailjet. Comptes et serveurs FICTIFS ; aucune connexion réelle.
"""
import imaplib
import smtplib
import socket
import ssl
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.mail import MailCompte
from services.mail import connexion, fournisseurs, mailjet


class TestFournisseurs:
    def test_courants_presents_et_preregles(self):
        f = {x["cle"]: x for x in fournisseurs.liste()}
        for cle in ("gmail", "yahoo", "microsoft365", "outlook", "icloud", "orange", "free", "ovh", "synology", "imap"):
            assert cle in f
        assert (f["gmail"]["imap_hote"], f["gmail"]["imap_port"], f["gmail"]["imap_chiffrement"]) == ("imap.gmail.com", 993, "ssl")
        assert f["gmail"]["mot_de_passe_application"] and f["yahoo"]["mot_de_passe_application"]
        assert f["microsoft365"]["oauth"] and fournisseurs.exige_oauth("outlook")
        assert f["imap"]["imap_hote"] == "" and f["synology"]["local"]


class TestMotifs:
    @pytest.mark.parametrize("exc, attendu", [
        (imaplib.IMAP4.error("AUTHENTICATIONFAILED"), "mot de passe refusé"),
        (ssl.SSLCertVerificationError("x"), "certificat"),
        (socket.gaierror("x"), "connexion impossible"),
        (TimeoutError(), "connexion impossible"),
        (ConnectionRefusedError(), "connexion impossible"),
    ])
    def test_chaque_echec_dit_quoi_corriger(self, exc, attendu):
        assert attendu in connexion.traduire(exc, "IMAP")

    def test_conseil_mot_de_passe_application(self):
        m = connexion.traduire(smtplib.SMTPAuthenticationError(535, b"no"), "SMTP", mdp_application=True)
        assert "SMTP" in m and "mot de passe d'application" in m


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


CAMILLE = SimpleNamespace(id=uuid.uuid4())
DOMINIQUE = SimpleNamespace(id=uuid.uuid4())
BOITE = {"fournisseur": "gmail", "libelle": "Perso", "adresse": "camille@exemple.test",
         "imap_hote": "imap.gmail.com", "imap_port": 993, "imap_chiffrement": "ssl",
         "identifiant": "camille@exemple.test", "secret": "mdp-application-fictif",
         "smtp_hote": "smtp.gmail.com", "smtp_port": 587, "smtp_chiffrement": "starttls"}


def _en_tant_que(app, qui):
    from routers.mail import exiger_utilisateur
    app.dependency_overrides[exiger_utilisateur] = lambda: qui


class TestRoutes:
    @pytest.mark.asyncio
    async def test_sans_session_409(self, client):
        _app, c = client
        async with c:
            assert (await c.get("/api/mail/comptes")).status_code == 409

    @pytest.mark.asyncio
    async def test_tester_et_connecter_enregistre_si_ca_repond(self, client, db_session):
        app, c = client
        _en_tant_que(app, CAMILLE)
        with patch.object(connexion, "tester", AsyncMock(return_value={"dossiers": 9, "inbox": 120, "smtp": True})) as t:
            async with c:
                r = await c.post("/api/mail/comptes", json=BOITE)
        assert r.status_code == 201 and r.json()["resume"]["inbox"] == 120
        assert "mdp-application-fictif" not in r.text and r.json()["secret_defini"] is True
        assert t.await_args.kwargs["mdp_application"] is True          # Gmail : le conseil suivra un refus
        brut = (await db_session.execute(select(MailCompte.secret_chiffre))).scalar_one()
        assert "mdp-application-fictif" not in brut

    @pytest.mark.asyncio
    async def test_echec_rien_n_est_enregistre(self, client, db_session):
        app, c = client
        _en_tant_que(app, CAMILLE)
        refus = connexion.ErreurConnexion("IMAP : identifiant ou mot de passe refusé.")
        with patch.object(connexion, "tester", AsyncMock(side_effect=refus)):
            async with c:
                r = await c.post("/api/mail/comptes", json=BOITE)
        assert r.status_code == 422 and "refusé" in r.json()["detail"]
        assert (await db_session.execute(select(MailCompte))).first() is None

    @pytest.mark.asyncio
    async def test_microsoft_refuse_en_clair_sans_tenter(self, client):
        app, c = client
        _en_tant_que(app, CAMILLE)
        with patch.object(connexion, "tester", AsyncMock()) as t:
            async with c:
                r = await c.post("/api/mail/comptes", json={**BOITE, "fournisseur": "microsoft365",
                                                             "imap_hote": "outlook.office365.com"})
        assert r.status_code == 409 and "OAuth" in r.json()["detail"]
        t.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_la_boite_d_un_autre_est_introuvable(self, client):
        app, c = client
        _en_tant_que(app, CAMILLE)
        with patch.object(connexion, "tester", AsyncMock(return_value={"dossiers": 1, "inbox": 0})):
            async with c:
                cid = (await c.post("/api/mail/comptes", json=BOITE)).json()["id"]
                _en_tant_que(app, DOMINIQUE)
                assert (await c.get("/api/mail/comptes")).json()["comptes"] == []
                assert (await c.post(f"/api/mail/comptes/{cid}/tester")).status_code == 404
                assert (await c.delete(f"/api/mail/comptes/{cid}")).status_code == 404

    @pytest.mark.asyncio
    @pytest.mark.parametrize("champ, valeur", [("imap_hote", "imap.exemple.test/../x"), ("adresse", "pas-une-adresse"),
                                               ("imap_chiffrement", "aucun")])
    async def test_saisies_refusees(self, client, champ, valeur):
        app, c = client
        _en_tant_que(app, CAMILLE)
        async with c:
            r = await c.post("/api/mail/comptes", json={**BOITE, champ: valeur})
        assert r.status_code == 422

    @pytest.mark.asyncio
    async def test_fournisseurs_listes(self, client):
        _app, c = client
        async with c:
            f = (await c.get("/api/mail/fournisseurs")).json()["fournisseurs"]
        assert any(x["cle"] == "yahoo" for x in f)


class TestMailjet:
    @pytest.mark.asyncio
    async def test_expediteurs_listes(self):
        def repondre(req: httpx.Request) -> httpx.Response:
            assert req.url.path.endswith("/sender")
            return httpx.Response(200, json={"Data": [{"Email": "lettre@exemple.test", "Status": "Active"}]})
        r = await mailjet.tester("cle-fictive", "secret-fictif", transport=httpx.MockTransport(repondre))
        assert r["expediteurs"] == [{"adresse": "lettre@exemple.test", "etat": "Active"}]

    @pytest.mark.asyncio
    async def test_cles_refusees(self):
        transport = httpx.MockTransport(lambda req: httpx.Response(401))
        with pytest.raises(mailjet.ErreurMailjet, match="refusées"):
            await mailjet.tester("cle", "faux", transport=transport)

    @pytest.mark.asyncio
    async def test_sans_cles_pas_d_appel(self):
        with pytest.raises(mailjet.ErreurMailjet, match="Renseignez"):
            await mailjet.tester("", "")
