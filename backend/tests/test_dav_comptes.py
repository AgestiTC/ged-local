"""
Comptes CalDAV / CardDAV — étape D1 du plan mails/agenda/contacts (25/11/2026)
==============================================================================
Base commune = Synology Calendar / Contacts (standard CalDAV/CardDAV). Vérifié : la découverte en
trois PROPFIND (principal → home → collections) sur des réponses au format Synology, les messages
d'échec en français, et les routes personnelles (409 sans session, aucun accès au compte d'un
autre, secret chiffré jamais rendu). Serveur et comptes FICTIFS.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.dav import DavCompte
from services.dav import client as dav

BASE = "https://nas.exemple:5001"

PRINCIPAL = b"""<?xml version="1.0"?><d:multistatus xmlns:d="DAV:"><d:response><d:href>/caldav/</d:href>
<d:propstat><d:prop><d:current-user-principal><d:href>/caldav/camille/</d:href></d:current-user-principal>
</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response></d:multistatus>"""

HOME = b"""<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
<d:response><d:href>/caldav/camille/</d:href><d:propstat><d:prop>
<c:calendar-home-set><d:href>/caldav/camille/</d:href></c:calendar-home-set></d:prop>
<d:status>HTTP/1.1 200 OK</d:status></d:propstat><d:propstat><d:prop><card:addressbook-home-set xmlns:card="urn:ietf:params:xml:ns:carddav"/></d:prop>
<d:status>HTTP/1.1 404 Not Found</d:status></d:propstat></d:response></d:multistatus>"""

COLLECTIONS = b"""<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"
 xmlns:card="urn:ietf:params:xml:ns:carddav">
<d:response><d:href>/caldav/camille/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype>
</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>
<d:response><d:href>/caldav/camille/perso/</d:href><d:propstat><d:prop>
<d:resourcetype><d:collection/><c:calendar/></d:resourcetype><d:displayname>Perso</d:displayname>
<c:supported-calendar-component-set><c:comp name="VEVENT"/><c:comp name="VTODO"/></c:supported-calendar-component-set>
</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>
<d:response><d:href>/caldav/camille/famille/</d:href><d:propstat><d:prop>
<d:resourcetype><d:collection/><c:calendar/></d:resourcetype></d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>
<d:response><d:href>/carddav/camille/contacts/</d:href><d:propstat><d:prop>
<d:resourcetype><d:collection/><card:addressbook/></d:resourcetype><d:displayname>Contacts</d:displayname>
</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>
</d:multistatus>"""


class TestAnalyse:
    def test_lien_du_principal_en_absolu(self):
        assert dav.analyser_lien(PRINCIPAL, "d:propstat/d:prop/d:current-user-principal", f"{BASE}/caldav/") \
            == f"{BASE}/caldav/camille/"

    def test_collections_agendas_taches_et_carnets(self):
        cols = dav.analyser_collections(COLLECTIONS, f"{BASE}/caldav/camille/")
        assert [(c.type, c.nom, c.composants) for c in cols] == [
            ("agenda", "Perso", ("VEVENT", "VTODO")),
            ("agenda", "famille", ("VEVENT",)),            # sans nom → fin du chemin ; sans composants → VEVENT
            ("carnet", "Contacts", ()),
        ]
        assert cols[0].url == f"{BASE}/caldav/camille/perso/"

    def test_xml_invalide_message_lisible(self):
        with pytest.raises(dav.ErreurDav, match="XML invalide"):
            dav.analyser_collections(b"<pas du xml", BASE)


def _serveur(reponses: dict, statut: int = 207):
    vus = []

    def repondre(req: httpx.Request) -> httpx.Response:
        vus.append((req.method, str(req.url), req.headers.get("Depth")))
        if statut != 207:
            return httpx.Response(statut)
        return httpx.Response(207, content=reponses[(str(req.url), req.headers.get("Depth"))])
    return httpx.MockTransport(repondre), vus


class TestDecouverte:
    @pytest.mark.asyncio
    async def test_trois_propfind_principal_home_collections(self):
        transport, vus = _serveur({
            (f"{BASE}/caldav/", "0"): PRINCIPAL,
            (f"{BASE}/caldav/camille/", "0"): HOME,
            (f"{BASE}/caldav/camille/", "1"): COLLECTIONS,
        })
        cols = await dav.decouvrir(f"{BASE}/caldav/", "camille", "secret", transport=transport)
        assert {c.nom for c in cols} == {"Perso", "famille", "Contacts"}
        assert [m for m, _u, _d in vus] == ["PROPFIND"] * 3

    @pytest.mark.asyncio
    async def test_mot_de_passe_refuse(self):
        transport, _ = _serveur({}, statut=401)
        with pytest.raises(dav.ErreurDav, match="mot de passe refusé"):
            await dav.decouvrir(f"{BASE}/caldav/", "camille", "faux", transport=transport)

    @pytest.mark.asyncio
    async def test_serveur_qui_n_est_pas_dav(self):
        transport, _ = _serveur({}, statut=200)
        with pytest.raises(dav.ErreurDav, match="HTTP 200"):
            await dav.decouvrir(f"{BASE}/", "camille", "x", transport=transport)

    @pytest.mark.asyncio
    async def test_adresse_non_http_refusee(self):
        with pytest.raises(dav.ErreurDav, match="http"):
            await dav.decouvrir("ftp://nas/", "a", "b")

    @pytest.mark.asyncio
    async def test_405_sans_barre_finale_reessaye_avec_la_barre(self):
        """Synology DSM : `/caldav` → 405, `/caldav/` → CalDAV (constaté le 29/11/2026)."""
        reponses = {(f"{BASE}/caldav/", "0"): PRINCIPAL, (f"{BASE}/caldav/camille/", "0"): HOME,
                    (f"{BASE}/caldav/camille/", "1"): COLLECTIONS}
        vus = []

        def repondre(req: httpx.Request) -> httpx.Response:
            vus.append(str(req.url))
            if str(req.url) == f"{BASE}/caldav":
                return httpx.Response(405)
            return httpx.Response(207, content=reponses[(str(req.url), req.headers.get("Depth"))])

        retenue, cols = await dav.decouvrir_adresse(f"{BASE}/caldav", "camille", "s",
                                                    transport=httpx.MockTransport(repondre))
        assert retenue == f"{BASE}/caldav/"
        assert {c.nom for c in cols} == {"Perso", "famille", "Contacts"}
        assert vus[:2] == [f"{BASE}/caldav", f"{BASE}/caldav/"]

    @pytest.mark.asyncio
    async def test_405_avec_barre_finale_pas_de_second_essai(self):
        transport, vus = _serveur({}, statut=405)
        with pytest.raises(dav.ErreurDav, match="405"):
            await dav.decouvrir(f"{BASE}/caldav/", "camille", "x", transport=transport)
        assert len(vus) == 1

    @pytest.mark.asyncio
    async def test_autre_code_pas_de_second_essai(self):
        transport, vus = _serveur({}, statut=404)
        with pytest.raises(dav.ErreurDav, match="introuvable"):
            await dav.decouvrir(f"{BASE}/caldav", "camille", "x", transport=transport)
        assert len(vus) == 1

    @pytest.mark.parametrize("url,attendu", [
        ("https://nas:5001/caldav", "https://nas:5001/caldav/"),
        ("https://nas:5001/caldav/", None),
        ("https://h/dav/server.php?x=1", "https://h/dav/server.php/?x=1"),
    ])
    def test_avec_barre(self, url, attendu):
        assert dav.avec_barre(url) == attendu


# ─── Routes ───────────────────────────────────────────────────────────────────────────

CAMILLE = SimpleNamespace(id=uuid.uuid4())
DOMINIQUE = SimpleNamespace(id=uuid.uuid4())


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
    from routers.dav import exiger_utilisateur
    app.dependency_overrides[exiger_utilisateur] = lambda: qui


COMPTE = {"libelle": "Synology", "url_caldav": f"{BASE}/caldav/", "url_carddav": f"{BASE}/carddav/",
          "identifiant": "camille", "secret": "mot-de-passe-fictif"}


class TestRoutes:
    @pytest.mark.asyncio
    async def test_sans_session_409(self, client):
        _app, c = client
        async with c:
            r = await c.get("/api/dav/comptes")
        assert r.status_code == 409 and "Connectez-vous" in r.json()["detail"]

    @pytest.mark.asyncio
    async def test_secret_chiffre_jamais_rendu(self, client, db_session):
        app, c = client
        _en_tant_que(app, CAMILLE)
        async with c:
            r = await c.post("/api/dav/comptes", json=COMPTE)
        assert r.status_code == 201
        assert "mot-de-passe-fictif" not in r.text and r.json()["secret_defini"] is True
        brut = (await db_session.execute(select(DavCompte.secret_chiffre))).scalar_one()
        assert brut and "mot-de-passe-fictif" not in brut

    @pytest.mark.asyncio
    async def test_le_compte_d_un_autre_est_introuvable(self, client):
        app, c = client
        _en_tant_que(app, CAMILLE)
        async with c:
            cid = (await c.post("/api/dav/comptes", json=COMPTE)).json()["id"]
            _en_tant_que(app, DOMINIQUE)
            assert (await c.get("/api/dav/comptes")).json()["comptes"] == []
            assert (await c.post(f"/api/dav/comptes/{cid}/tester")).status_code == 404
            assert (await c.delete(f"/api/dav/comptes/{cid}")).status_code == 404

    @pytest.mark.asyncio
    @pytest.mark.parametrize("url", ["ftp://nas/", "https://camille:mdp@nas/caldav/"])
    async def test_adresses_refusees(self, client, url):
        app, c = client
        _en_tant_que(app, CAMILLE)
        async with c:
            r = await c.post("/api/dav/comptes", json={**COMPTE, "url_caldav": url})
        assert r.status_code == 422

    @pytest.mark.asyncio
    async def test_tester_memorise_les_collections_ou_le_motif(self, client):
        app, c = client
        _en_tant_que(app, CAMILLE)
        trouve = [dav.Collection("agenda", "Perso", f"{BASE}/caldav/camille/perso/", ("VEVENT", "VTODO"))]
        async with c:
            cid = (await c.post("/api/dav/comptes", json={**COMPTE, "url_carddav": None})).json()["id"]
            with patch.object(dav, "decouvrir_adresse",
                              AsyncMock(return_value=(f"{BASE}/caldav/", trouve))) as decouvrir:
                ok = (await c.post(f"/api/dav/comptes/{cid}/tester")).json()
            assert decouvrir.await_args.args[2] == "mot-de-passe-fictif"   # déchiffré pour l'appel seulement
            assert ok["ok"] is True and ok["compte"]["collections"][0]["composants"] == ["VEVENT", "VTODO"]
            refus = dav.ErreurDav("Identifiant ou mot de passe refusé par le serveur.")
            with patch.object(dav, "decouvrir_adresse", AsyncMock(side_effect=refus)):
                ko = (await c.post(f"/api/dav/comptes/{cid}/tester")).json()
        assert ko["ok"] is False and "refusé" in ko["erreur"]
        assert ko["compte"]["collections"][0]["nom"] == "Perso", "un échec n'efface pas la dernière découverte"

    @pytest.mark.asyncio
    async def test_tester_enregistre_l_adresse_corrigee(self, client):
        app, c = client
        _en_tant_que(app, CAMILLE)
        async with c:
            cid = (await c.post("/api/dav/comptes", json={**COMPTE, "url_caldav": f"{BASE}/caldav",
                                                          "url_carddav": None})).json()["id"]
            with patch.object(dav, "decouvrir_adresse", AsyncMock(return_value=(f"{BASE}/caldav/", []))):
                ok = (await c.post(f"/api/dav/comptes/{cid}/tester")).json()
        assert ok["ok"] is True and ok["compte"]["url_caldav"] == f"{BASE}/caldav/"

    @pytest.mark.asyncio
    async def test_modifier_garde_le_mot_de_passe_si_vide(self, client, db_session):
        app, c = client
        _en_tant_que(app, CAMILLE)
        async with c:
            cid = (await c.post("/api/dav/comptes", json=COMPTE)).json()["id"]
            avant = (await db_session.execute(select(DavCompte.secret_chiffre))).scalar_one()
            r = await c.patch(f"/api/dav/comptes/{cid}", json={
                "libelle": "NAS", "url_caldav": f"{BASE}/caldav/", "url_carddav": None,
                "identifiant": "camille", "tls_verifier": False})
        assert r.status_code == 200
        d = r.json()
        assert (d["libelle"], d["url_carddav"], d["tls_verifier"], d["secret_defini"]) == ("NAS", None, False, True)
        db_session.expire_all()
        assert (await db_session.execute(select(DavCompte.secret_chiffre))).scalar_one() == avant
