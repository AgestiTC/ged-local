"""
Tests — restes de l'étape 2 (« 2 bis ») : liste blanche `hôte:port`, IP épinglée contre le rebinding DNS,
NAT64, garde des clients WebDAV et du vérificateur de liens ; et `CleChangee` (étape 3 bis).
Données fictives ; DNS simulé (conftest `dns_public_simule`) ; le seul vrai socket est une boucle locale
éphémère (test de bout en bout de l'épinglage).
"""

import asyncio
import ipaddress
import shutil
import socket
import ssl
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpcore
import httpx
import pytest

from services import destination_publique as dp
from services import runtime_config
from services.mail import epinglage

LAN = "192.168.42.130"
PUBLIQUE = "93.184.216.34"


def _bash() -> str | None:
    """bash utilisable, ou None. Sous Windows, `which("bash")` rend le lanceur de WSL (System32), qui ne lit
    pas les chemins `C:/…` et plante sans SYSTEMROOT : on prend celui livré avec Git."""
    if sys.platform != "win32":
        return shutil.which("bash")
    git = shutil.which("git")
    # git.exe est dans `cmd`, `bin` ou `mingw64/bin` selon la console : on remonte jusqu'à la racine de Git.
    for racine in Path(git).resolve().parents if git else ():
        if (racine / "bin" / "bash.exe").is_file():
            return str(racine / "bin" / "bash.exe")
    return None


def _resout(table: dict):
    async def faux(hote, port):
        if hote not in table:
            raise socket.gaierror("introuvable")
        return set(table[hote])
    return faux


class TestListeBlancheHotePort:
    @pytest.mark.asyncio
    async def test_entree_avec_port_n_ouvre_que_ce_port(self):
        runtime_config._overrides["reseau_hotes_autorises"] = f"{LAN}:5006"
        await dp.verifier_hote(LAN, 5006)
        for port in (22, 5000, 993):
            with pytest.raises(dp.DestinationInterdite):
                await dp.verifier_hote(LAN, port)

    @pytest.mark.asyncio
    async def test_entree_sans_port_autorise_tous_les_ports(self):
        runtime_config._overrides["reseau_hotes_autorises"] = LAN
        for port in (22, 993, 5006):
            await dp.verifier_hote(LAN, port)

    @pytest.mark.asyncio
    async def test_plusieurs_ports_et_entree_sans_port_prioritaire(self):
        runtime_config._overrides["reseau_hotes_autorises"] = f"{LAN}:993, {LAN}:587 10.0.0.9, 10.0.0.9:25"
        await dp.verifier_hote(LAN, 993)
        await dp.verifier_hote(LAN, 587)
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote(LAN, 80)
        await dp.verifier_hote("10.0.0.9", 80)       # « 10.0.0.9 » sans port l'emporte sur « 10.0.0.9:25 »

    @pytest.mark.asyncio
    async def test_nom_avec_port_et_url(self, monkeypatch):
        monkeypatch.setattr(dp, "_resoudre", _resout({"nas.exemple.test": ["192.168.42.200"]}))
        runtime_config._overrides["reseau_hotes_autorises"] = "NAS.exemple.test:5006"
        await dp.verifier_url("https://nas.exemple.test:5006/webdav/")
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_url("https://nas.exemple.test/webdav/")           # 443
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_url("https://nas.exemple.test:5007/webdav/")

    @pytest.mark.asyncio
    async def test_ipv6_entre_crochets_avec_port(self):
        runtime_config._overrides["reseau_hotes_autorises"] = "[fd00::5]:993"
        await dp.verifier_hote("fd00::5", 993)
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote("fd00::5", 25)

    def test_variante_synchrone(self):
        runtime_config._overrides["reseau_hotes_autorises"] = f"{LAN}:993"
        dp.verifier_hote_sync(LAN, 993)
        with pytest.raises(dp.DestinationInterdite):
            dp.verifier_hote_sync(LAN, 143)

    def test_hotes_autorises_ignore_les_ports(self):
        runtime_config._overrides["reseau_hotes_autorises"] = f"{LAN}:993, nas.exemple.test"
        assert dp.hotes_autorises() == {LAN, "nas.exemple.test"}


class TestNat64:
    @pytest.mark.parametrize("adresse", [
        "64:ff9b::c0a8:2a82",        # 192.168.42.130
        "64:ff9b::7f00:1",           # 127.0.0.1
        "64:ff9b::a00:1",            # 10.0.0.1
        "64:ff9b::a9fe:a9fe",        # 169.254.169.254
        "::ffff:192.168.42.130",     # mappée
        "64:ff9b:1::c0a8:2a82",      # NAT64 « usage local » (RFC 8215), IPv4 en fin d'adresse
        "64:ff9b:1:c0a8:0:2a:8200:0",  # idem, IPv4 réparties selon le préfixe /48 de la RFC 6052
    ])
    def test_ipv4_privee_embarquee_refusee(self, adresse):
        assert not dp._publique(ipaddress.ip_address(adresse))

    def test_ipv4_publique_embarquee_dans_64_ff9b_acceptee(self):
        assert dp._publique(ipaddress.ip_address("64:ff9b::808:808"))          # 8.8.8.8
        assert dp._publique(ipaddress.ip_address("::ffff:8.8.8.8"))

    def test_ipv6_ordinaire_inchangee(self):
        assert dp._publique(ipaddress.ip_address("2606:4700:4700::1111"))
        assert not dp._publique(ipaddress.ip_address("fd00::1"))

    @pytest.mark.asyncio
    async def test_nom_qui_resout_vers_un_nat64_du_lan_refuse(self, monkeypatch):
        monkeypatch.setattr(dp, "_resoudre", _resout({"x.exemple.test": ["64:ff9b::c0a8:2a82"]}))
        with pytest.raises(dp.DestinationInterdite):
            await dp.verifier_hote("x.exemple.test", 443)


class TestEpinglageHttpx:
    @pytest.mark.asyncio
    async def test_le_backend_se_connecte_a_l_ip_validee_pas_au_nom(self, monkeypatch):
        """Rebinding : le DNS répond publique, puis LAN. On ne résout qu'une fois et on se connecte à la 1re."""
        reponses = iter([{PUBLIQUE}, {LAN}])

        async def dns(hote, port):
            return next(reponses)
        monkeypatch.setattr(dp, "_resoudre", dns)
        vus = []

        class Faux:
            async def connect_tcp(self, host, port, **kw):
                vus.append((host, port))
                return object()
        net = dp._ReseauEpingle()
        net._reel = Faux()
        await net.connect_tcp("rebind.exemple.test", 443)
        assert vus == [(PUBLIQUE, 443)]

    @pytest.mark.asyncio
    async def test_le_backend_refuse_un_nom_qui_mene_au_lan(self, monkeypatch):
        monkeypatch.setattr(dp, "_resoudre", _resout({"x.exemple.test": [LAN]}))
        net = dp._ReseauEpingle()
        net._reel = MagicMock()
        with pytest.raises(httpcore.ConnectError):
            await net.connect_tcp("x.exemple.test", 443)
        net._reel.connect_tcp.assert_not_called()

    @pytest.mark.asyncio
    async def test_de_bout_en_bout_connexion_a_l_ip_epinglee_et_host_conserve(self, monkeypatch):
        """Serveur HTTP local éphémère : le nom (fictif) résout vers 127.0.0.1, adresse autorisée à part."""
        recus = []

        async def serveur(lecteur, ecrivain):
            recus.append((await lecteur.readuntil(b"\r\n\r\n")).decode())
            ecrivain.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
            await ecrivain.drain()
            ecrivain.close()
        srv = await asyncio.start_server(serveur, "127.0.0.1", 0)
        port = srv.sockets[0].getsockname()[1]
        monkeypatch.setattr(dp, "_resoudre", _resout({"rebind.exemple.test": ["127.0.0.1"]}))
        runtime_config._overrides["reseau_hotes_autorises"] = "127.0.0.1"   # l'ADRESSE, pas le nom
        try:
            async with httpx.AsyncClient(transport=dp.transport_garde()) as c:
                r = await c.get(f"http://rebind.exemple.test:{port}/x")
        finally:
            srv.close()
        assert r.text == "ok"
        assert f"host: rebind.exemple.test:{port}" in recus[0].lower()

    @pytest.mark.asyncio
    async def test_le_transport_refuse_le_lan_sans_requete(self, monkeypatch):
        monkeypatch.setattr(dp, "_resoudre", _resout({"x.exemple.test": [LAN]}))
        async with httpx.AsyncClient(transport=dp.transport_garde()) as c:
            with pytest.raises(httpx.ConnectError) as e:
                await c.get("http://x.exemple.test:8080/")
        assert str(e.value) == dp.MESSAGE_UNIFORME


class TestEpinglageSockets:
    """imaplib / smtplib : la socket part vers l'IP validée, le TLS garde le NOM (SNI, certificat)."""

    @staticmethod
    def _ctx_espion(noms: list):
        ctx = MagicMock(spec=ssl.SSLContext)

        def wrap(sock, server_hostname=None):
            noms.append(server_hostname)
            raise ssl.SSLError("stop")
        ctx.wrap_socket.side_effect = wrap
        return ctx

    @pytest.mark.parametrize("protocole", ["imap", "smtp"])
    def test_ssl_connexion_a_l_ip_et_sni_au_nom(self, protocole):
        adresses, noms = [], []

        def cc(adresse, *a, **k):
            adresses.append(adresse)
            return MagicMock()
        ouvrir = epinglage.ouvrir_imap if protocole == "imap" else epinglage.ouvrir_smtp
        with patch("socket.create_connection", cc), pytest.raises(ssl.SSLError):
            ouvrir("mail.exemple.test", 993, "ssl", self._ctx_espion(noms), 5)
        assert adresses == [(PUBLIQUE, 993)]
        assert noms == ["mail.exemple.test"]

    @pytest.mark.parametrize("protocole", ["imap", "smtp"])
    def test_starttls_connexion_a_l_ip(self, protocole):
        adresses = []

        def cc(adresse, *a, **k):
            adresses.append(adresse)
            raise OSError("stop")
        ouvrir = epinglage.ouvrir_imap if protocole == "imap" else epinglage.ouvrir_smtp
        with patch("socket.create_connection", cc), pytest.raises(OSError):
            ouvrir("mail.exemple.test", 143, "starttls", ssl.create_default_context(), 5)
        assert adresses == [(PUBLIQUE, 143)]

    @pytest.mark.parametrize("protocole", ["imap", "smtp"])
    def test_lan_refuse_avant_toute_socket(self, monkeypatch, protocole):
        monkeypatch.setattr(dp, "_resoudre_sync", lambda h, p: {LAN})
        ouvrir = epinglage.ouvrir_imap if protocole == "imap" else epinglage.ouvrir_smtp
        with patch("socket.create_connection") as cc, pytest.raises(dp.DestinationInterdite):
            ouvrir("mail.exemple.test", 993, "ssl", ssl.create_default_context(), 5)
        cc.assert_not_called()

    def test_liste_blanche_hote_port(self):
        runtime_config._overrides["reseau_hotes_autorises"] = f"{LAN}:993"
        with patch("imaplib.IMAP4_SSL") as ssl_:
            epinglage.ouvrir_imap(LAN, 993, "ssl", ssl.create_default_context(), 5)
        ssl_.assert_called_once()
        with patch("imaplib.IMAP4_SSL") as ssl_, pytest.raises(dp.DestinationInterdite):
            epinglage.ouvrir_imap(LAN, 143, "ssl", ssl.create_default_context(), 5)
        ssl_.assert_not_called()


class TestGardesManquantes:
    @pytest.mark.asyncio
    async def test_webdav_vers_le_lan_refuse_avec_le_message_uniforme(self, monkeypatch):
        from models.source import Source
        from services.connectors import webdav
        src = Source(hote=f"http://{LAN}:5005/", identifiant="u", chemin_base="/")
        with pytest.raises(webdav.WebDAVError) as e:
            await webdav.WebDAVConnector().test(src)
        assert str(e.value) == dp.MESSAGE_UNIFORME

    @pytest.mark.asyncio
    async def test_webdav_nom_vers_le_lan_refuse(self, monkeypatch):
        from models.source import Source
        from services.connectors import webdav
        monkeypatch.setattr(dp, "_resoudre", _resout({"cloud.exemple.test": [LAN]}))
        src = Source(hote="https://cloud.exemple.test/dav/", identifiant="u", chemin_base="/")
        with pytest.raises(webdav.WebDAVError, match="(?i)connexion impossible"):
            await webdav.WebDAVConnector().browse(src, "/")

    @pytest.mark.asyncio
    async def test_webdav_telechargement_vers_le_lan_refuse(self):
        from models.source import Source
        from services.connectors import webdav
        src = Source(hote=f"http://{LAN}:5005/", identifiant="u")
        with pytest.raises(webdav.WebDAVError):
            async for _ in webdav.WebDAVConnector().stream_file(src, "/a.pdf"):
                pass

    @pytest.mark.asyncio
    async def test_verificateur_de_conges_client_par_defaut_sous_garde(self, monkeypatch):
        from services.conges import verification
        crees = []
        vrai = httpx.AsyncClient

        def espion(*a, **k):
            crees.append(k)
            return vrai(*a, **k)
        monkeypatch.setattr(verification.httpx, "AsyncClient", espion)
        monkeypatch.setattr(verification.regles, "controles", lambda d: [])
        await verification.verifier()
        assert isinstance(crees[0]["transport"], dp.TransportEpingle)
        assert dp.crochet_requete in crees[0]["event_hooks"]["request"]

    @pytest.mark.asyncio
    async def test_redirection_du_verificateur_vers_le_lan_refusee(self, monkeypatch):
        from services.conges import verification
        monkeypatch.setattr(dp, "_resoudre", _resout({"service-public.exemple.test": [LAN]}))
        monkeypatch.setattr(verification.regles, "controles",
                            lambda d: [MagicMock(url="http://service-public.exemple.test/p")])
        monkeypatch.setattr(verification, "controler", lambda textes, erreurs, m: erreurs)
        erreurs = await verification.verifier()
        assert list(erreurs) == ["http://service-public.exemple.test/p"]


class TestCleChangee:
    def test_decrypt_leve_cle_changee_en_francais(self, monkeypatch):
        from cryptography.fernet import Fernet
        from services import crypto
        jeton = crypto.encrypt("tres-secret")
        monkeypatch.setattr(crypto, "_fernet", Fernet(Fernet.generate_key()))
        with pytest.raises(crypto.CleChangee) as e:
            crypto.decrypt(jeton)
        assert isinstance(e.value, crypto.ErreurCrypto)
        assert "clé" in str(e.value) and "journal" in str(e.value)
        assert "SECRET_KEY" not in str(e.value) and ".secret.key" not in str(e.value)   # le détail va au journal
        assert "SECRET_KEY_FILE" in crypto.DETAIL_CLE_CHANGEE
        assert "tres-secret" not in str(e.value) and jeton not in str(e.value)

    def test_state_oauth_emis_avec_une_autre_cle_est_illisible(self, monkeypatch):
        from cryptography.fernet import Fernet
        from services import crypto
        from services.mail import oauth_microsoft as ms
        state = ms.state_emettre("u1")
        monkeypatch.setattr(crypto, "_fernet", Fernet(Fernet.generate_key()))
        with pytest.raises(ms.ErreurOAuth, match="illisible"):
            ms.state_verifier(state, "u1")

    def test_secret_de_source_cle_changee_donne_un_400(self, monkeypatch):
        from cryptography.fernet import Fernet
        from fastapi import HTTPException
        from models.source import Source
        from routers import sources
        from services import crypto
        src = Source(secret_chiffre=crypto.encrypt("pw"))
        monkeypatch.setattr(crypto, "_fernet", Fernet(Fernet.generate_key()))
        with pytest.raises(HTTPException) as e:
            sources._secret_clair(src)
        assert e.value.status_code == 400 and "illisible" in e.value.detail

    @pytest.mark.asyncio
    async def test_amorcage_ignore_une_url_d_agenda_illisible(self, db_session, monkeypatch):
        import uuid

        from models.agenda import AgendaSource
        from services import crypto, reseau_amorcage
        db_session.add(AgendaSource(utilisateur_id=uuid.uuid4(), type="ics", libelle="i",
                                    url_chiffree=crypto.encrypt("http://10.0.0.7/a.ics")))
        await db_session.commit()
        monkeypatch.setattr(crypto, "decrypt", MagicMock(side_effect=crypto.CleChangee("x")))
        assert not any(await reseau_amorcage._hotes_enregistres(db_session))


class TestTunnelsEtDegradation:
    @pytest.mark.parametrize("adresse", ["2002:c0a8:2a82::1", "2002:0808:0808::1", "2001:0:4136:e378:8000:63bf:3fff:fdd2"])
    def test_6to4_et_teredo_refuses(self, adresse):
        assert not dp._publique(ipaddress.ip_address(adresse))

    def test_ipv6_publique_voisine_de_teredo_acceptee(self):
        assert dp._publique(ipaddress.ip_address("2001:4860:4860::8888"))

    def test_synology_passe_par_le_transport_garde(self):
        from services.connectors import synology
        c = synology._client("https://nas.exemple.test:5001", 5.0)
        assert isinstance(c._transport, dp.TransportEpingle)

    @pytest.mark.asyncio
    async def test_synology_vers_le_lan_refuse(self):
        from services.connectors import synology
        async with synology._client(f"http://{LAN}:5000", 5.0) as c:
            with pytest.raises(httpx.ConnectError):
                await c.get(f"http://{LAN}:5000/webapi/entry.cgi")

    @pytest.mark.asyncio
    async def test_releve_cle_changee_devient_une_erreur_de_connexion(self, monkeypatch):
        from cryptography.fernet import Fernet
        from services import crypto
        from services.mail import connexion, releve
        jeton = crypto.encrypt("pw")
        monkeypatch.setattr(crypto, "_fernet", Fernet(Fernet.generate_key()))
        c = MagicMock(auth="imap", secret_chiffre=jeton)
        with pytest.raises(connexion.ErreurConnexion) as e:
            await releve.secret_de(None, c)
        assert str(e.value) == crypto.MESSAGE_CLE_CHANGEE

    @pytest.mark.asyncio
    async def test_agenda_cle_changee_ne_fait_echouer_que_cette_source(self, monkeypatch):
        from services import crypto
        from services.agenda import synchro
        from services.dav.client import ErreurDav
        monkeypatch.setattr(crypto, "decrypt", MagicMock(side_effect=crypto.CleChangee("x")))
        source = MagicMock(type="ics", url_chiffree="enc::zz", id="s1")
        with pytest.raises(ErreurDav) as e:
            await synchro.evenements_de(None, source, None, None)
        assert str(e.value) == crypto.MESSAGE_CLE_CHANGEE

    def test_script_d_entree_verifie_csp_img_src(self):
        import os
        import subprocess
        script = Path(__file__).resolve().parents[2] / "frontend" / "docker-entrypoint.d" / "05-verifier-csp.sh"
        texte = script.read_text(encoding="utf-8")
        assert "\r" not in texte and "[!A-Za-z0-9:/." in texte           # motif du jeu permis
        bash = _bash()
        if not bash:
            pytest.skip("bash absent : le motif a été vérifié ci-dessus")

        def lancer(valeur):
            env = {"PATH": os.environ["PATH"], "CSP_IMG_SRC": valeur}
            return subprocess.run([bash, script.as_posix()], env=env, capture_output=True, text=True)
        for bon in ["'self' data: blob: http: https:", "'self' data: blob: https://wiki.agesti.fr"]:
            r = lancer(bon)
            assert r.returncode == 0, (bon, r.stderr)
        for mauvais in ['x"; script-src *', "'self'; img-src *", "a\nb", "$(id)", "a{b}", ""]:
            r = lancer(mauvais)
            # Le message, pas seulement le code 1 : un bash qui plante rend 1 lui aussi.
            assert r.returncode == 1 and r.stderr.startswith("05-verifier-csp: CSP_IMG_SRC"), (mauvais, r.stderr)
