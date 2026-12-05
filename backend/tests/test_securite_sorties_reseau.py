"""
Tests — sorties réseau sous garde (plan cohérence/sécurité, étape 2) : iCal, IMAP/SMTP, CalDAV.
Données fictives ; la résolution DNS est simulée (conftest `dns_public_simule`) et jamais le réseau réel.
"""

import socket
from unittest.mock import patch

import httpx
import pytest

from services import destination_publique as dp
from services import runtime_config
from services.agenda import synchro
from services.dav import client as dav
from services.dav.client import ErreurDav
from services.mail import connexion

LAN = "192.168.42.130"
ICS = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"


def _transport_ics(vus: list):
    def f(req: httpx.Request) -> httpx.Response:
        vus.append(str(req.url))
        return httpx.Response(200, text=ICS)
    return httpx.MockTransport(f)


def _resout(table: dict):
    async def faux(hote, port):
        if hote not in table:
            raise socket.gaierror("introuvable")
        return set(table[hote])
    return faux


class TestVerifierHote:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("hote", ["127.0.0.1", LAN, "10.0.0.5", "::1", "169.254.169.254"])
    async def test_ip_non_publique_refusee(self, hote):
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote(hote, 993)

    @pytest.mark.asyncio
    async def test_nom_vers_le_lan_refuse(self, monkeypatch):
        monkeypatch.setattr(dp, "_resoudre", _resout({"imap.exemple.test": [LAN]}))
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote("imap.exemple.test", 993)

    @pytest.mark.asyncio
    async def test_nom_introuvable_refuse(self, monkeypatch):
        monkeypatch.setattr(dp, "_resoudre", _resout({}))
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote("nexiste.exemple.test", 993)

    @pytest.mark.asyncio
    async def test_hote_public_accepte(self):
        await dp.verifier_hote("imap.exemple.test", 993)
        await dp.verifier_hote("93.184.216.34", 993)

    @pytest.mark.asyncio
    async def test_hote_vide_refuse(self):
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote("", 993)


class TestListeBlanche:
    @pytest.mark.asyncio
    async def test_ip_autorisee(self):
        runtime_config._overrides["reseau_hotes_autorises"] = f" {LAN} , nas.exemple.test "
        await dp.verifier_hote(LAN, 993)
        await dp.verifier_url(f"http://{LAN}:5000/x")

    @pytest.mark.asyncio
    async def test_nom_autorise_meme_si_il_mene_au_lan(self, monkeypatch):
        monkeypatch.setattr(dp, "_resoudre", _resout({"nas.exemple.test": ["192.168.42.200"]}))
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote("nas.exemple.test", 993)
        runtime_config._overrides["reseau_hotes_autorises"] = "NAS.exemple.test"   # insensible à la casse
        await dp.verifier_hote("nas.exemple.test", 993)

    @pytest.mark.asyncio
    async def test_un_autre_hote_du_lan_reste_refuse(self):
        runtime_config._overrides["reseau_hotes_autorises"] = LAN
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote("192.168.42.131", 993)

    @pytest.mark.asyncio
    async def test_vide_par_defaut(self):
        assert runtime_config.effective("reseau_hotes_autorises") == ""
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote(LAN, 993)

    @pytest.mark.asyncio
    async def test_exposee_et_non_masquee_dans_la_config(self):
        from routers import system
        runtime_config._overrides["reseau_hotes_autorises"] = LAN
        cfg = system._mask_secrets(runtime_config.all_effective())
        assert cfg["reseau_hotes_autorises"]["valeur"] == LAN
        assert "reseau_hotes_autorises" not in runtime_config.SECRET_KEYS
        assert "reseau_hotes_autorises" in system.ConfigUpdate.model_fields


class TestIcal:
    @pytest.mark.asyncio
    async def test_hote_lan_refuse_comme_un_hote_inexistant(self, monkeypatch):
        vus: list = []
        monkeypatch.setattr(synchro, "TRANSPORT", _transport_ics(vus))
        monkeypatch.setattr(dp, "_resoudre", _resout({}))     # le nom n'existe pas
        with pytest.raises(ErreurDav) as inexistant:
            await synchro.telecharger_ics("https://nexiste.exemple.test/a.ics")
        with pytest.raises(ErreurDav) as lan:
            await synchro.telecharger_ics(f"http://{LAN}:11434/")
        assert str(lan.value) == str(inexistant.value)
        assert "impossible" in str(lan.value).lower()
        assert LAN not in str(lan.value)
        assert vus == []                                     # aucune requête n'est partie

    @pytest.mark.asyncio
    async def test_nom_qui_resout_vers_le_lan_refuse_pareil(self, monkeypatch):
        monkeypatch.setattr(synchro, "TRANSPORT", _transport_ics([]))
        monkeypatch.setattr(dp, "_resoudre", _resout({"agenda.exemple.test": [LAN]}))
        with pytest.raises(ErreurDav, match="(?i)connexion impossible"):
            await synchro.telecharger_ics("https://agenda.exemple.test/a.ics")

    @pytest.mark.asyncio
    async def test_hote_public_accepte(self, monkeypatch):
        vus: list = []
        monkeypatch.setattr(synchro, "TRANSPORT", _transport_ics(vus))
        assert "VCALENDAR" in await synchro.telecharger_ics("https://agenda.exemple.test/a.ics")
        assert len(vus) == 1

    @pytest.mark.asyncio
    async def test_hote_en_liste_blanche_accepte(self, monkeypatch):
        vus: list = []
        monkeypatch.setattr(synchro, "TRANSPORT", _transport_ics(vus))
        runtime_config._overrides["reseau_hotes_autorises"] = LAN
        assert "VCALENDAR" in await synchro.telecharger_ics(f"http://{LAN}:8080/a.ics")
        assert vus == [f"http://{LAN}:8080/a.ics"]

    @pytest.mark.asyncio
    async def test_redirection_vers_le_lan_refusee(self, monkeypatch):
        vus: list = []

        def f(req: httpx.Request) -> httpx.Response:
            vus.append(str(req.url))
            if req.url.host == "agenda.exemple.test":
                return httpx.Response(302, headers={"Location": f"http://{LAN}:11434/api"})
            return httpx.Response(200, text=ICS)
        monkeypatch.setattr(synchro, "TRANSPORT", httpx.MockTransport(f))
        with pytest.raises(ErreurDav, match="(?i)connexion impossible"):
            await synchro.telecharger_ics("https://agenda.exemple.test/a.ics")
        assert vus == ["https://agenda.exemple.test/a.ics"]    # le saut vers le LAN n'est jamais émis


class TestCalDav:
    @pytest.mark.asyncio
    async def test_decouverte_vers_le_lan_refusee(self):
        with pytest.raises(ErreurDav, match="(?i)connexion impossible"):
            await dav.decouvrir(f"http://{LAN}:5000/caldav/", "a", "b")

    @pytest.mark.asyncio
    async def test_decouverte_liste_blanche(self):
        runtime_config._overrides["reseau_hotes_autorises"] = LAN
        vus = []

        def f(req: httpx.Request) -> httpx.Response:
            vus.append(str(req.url))
            return httpx.Response(207, content=b'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:"/>')
        cols = await dav.decouvrir(f"http://{LAN}:5000/caldav/", "a", "b", transport=httpx.MockTransport(f))
        assert cols == [] and vus


class TestImapSmtp:
    ARGS = dict(verifier=True, identifiant="u", secret="s")

    @pytest.mark.asyncio
    async def test_imap_lan_refuse_sans_connexion(self):
        with patch.object(connexion, "_imap") as imap:
            with pytest.raises(connexion.ErreurConnexion) as e:
                await connexion.tester(imap=(LAN, 993, "ssl"), smtp=None, **self.ARGS)
        imap.assert_not_called()
        assert "connexion impossible" in str(e.value).lower()

    @pytest.mark.asyncio
    async def test_message_identique_refuse_introuvable_delai_refus(self, monkeypatch):
        """Refusé par le garde, introuvable, délai dépassé, port fermé : une seule phrase."""
        messages = set()
        for exc in (socket.gaierror("x"), TimeoutError(), ConnectionRefusedError(), OSError("route")):
            with patch.object(connexion, "_imap", side_effect=exc):
                with pytest.raises(connexion.ErreurConnexion) as e:
                    await connexion.tester(imap=("imap.exemple.test", 993, "ssl"), smtp=None, **self.ARGS)
            messages.add(str(e.value))
        with pytest.raises(connexion.ErreurConnexion) as e:
            await connexion.tester(imap=(LAN, 993, "ssl"), smtp=None, **self.ARGS)
        messages.add(str(e.value))
        monkeypatch.setattr(dp, "_resoudre", _resout({}))
        with pytest.raises(connexion.ErreurConnexion) as e:
            await connexion.tester(imap=("nexiste.exemple.test", 993, "ssl"), smtp=None, **self.ARGS)
        messages.add(str(e.value))
        assert len(messages) == 1

    @pytest.mark.asyncio
    async def test_smtp_lan_refuse(self):
        with patch.object(connexion, "_imap", return_value={"dossiers": 1, "inbox": 0}), \
                patch.object(connexion, "_smtp") as smtp:
            with pytest.raises(connexion.ErreurConnexion, match="(?i)connexion impossible"):
                await connexion.tester(imap=("imap.exemple.test", 993, "ssl"), smtp=(LAN, 587, "starttls"),
                                       **self.ARGS)
        smtp.assert_not_called()

    @pytest.mark.asyncio
    async def test_liste_blanche_laisse_passer(self):
        runtime_config._overrides["reseau_hotes_autorises"] = LAN
        with patch.object(connexion, "_imap", return_value={"dossiers": 3, "inbox": 7}) as imap:
            r = await connexion.tester(imap=(LAN, 993, "ssl"), smtp=None, **self.ARGS)
        imap.assert_called_once()
        assert r["inbox"] == 7

    @pytest.mark.asyncio
    async def test_echec_d_identifiants_garde_son_motif(self):
        import imaplib
        with patch.object(connexion, "_imap", side_effect=imaplib.IMAP4.error("AUTHENTICATIONFAILED")):
            with pytest.raises(connexion.ErreurConnexion, match="mot de passe refusé"):
                await connexion.tester(imap=("imap.exemple.test", 993, "ssl"), smtp=None, **self.ARGS)


class TestCarnetEtBoitesEnregistrees:
    @pytest.mark.asyncio
    async def test_client_carddav_caldav_refuse_le_lan_avec_le_message_uniforme(self):
        from services.dav import carnet
        vus = []
        t = httpx.MockTransport(lambda r: vus.append(str(r.url)) or httpx.Response(207))
        async with carnet.client("u", "s", True, t) as c:
            with pytest.raises(httpx.ConnectError) as e:
                await c.request("PROPFIND", f"http://{LAN}:5000/carddav/")
        assert vus == []
        assert dav._message_erreur(e.value) == dp.MESSAGE_UNIFORME

    @pytest.mark.asyncio
    async def test_client_carddav_liste_blanche(self):
        from services.dav import carnet
        runtime_config._overrides["reseau_hotes_autorises"] = LAN
        t = httpx.MockTransport(lambda r: httpx.Response(207))
        async with carnet.client("u", "s", True, t) as c:
            assert (await c.request("PROPFIND", f"http://{LAN}:5000/carddav/")).status_code == 207

    def test_garde_synchrone_imap_lan_refuse(self):
        from services.mail import releve
        with patch("imaplib.IMAP4_SSL") as ssl_:
            with pytest.raises(dp.DestinationInterdite):
                releve._connecter(LAN, 993, "ssl", True, "u", "s")
        ssl_.assert_not_called()

    def test_garde_synchrone_liste_blanche(self):
        from services.mail import releve
        runtime_config._overrides["reseau_hotes_autorises"] = LAN
        with patch("imaplib.IMAP4_SSL") as ssl_:
            releve._connecter(LAN, 993, "ssl", True, "u", "s")
        ssl_.assert_called_once()

    def test_envoi_smtp_lan_refuse(self):
        from email.message import EmailMessage
        from services.mail import reponse
        with patch("smtplib.SMTP") as smtp:
            with pytest.raises(dp.DestinationInterdite):
                reponse._envoyer_sync((LAN, 587, "starttls"), True, "u", "s", EmailMessage(), "a@exemple.test")
        smtp.assert_not_called()

    def test_l_erreur_d_une_boite_enregistree_est_uniforme(self):
        assert "connexion impossible" in connexion.traduire(dp.DestinationInterdite("x"), "IMAP").lower()
