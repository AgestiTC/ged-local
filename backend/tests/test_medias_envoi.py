"""
lycostorrent piloté par Matothèque — étape 7a : envoi d'un résultat au client torrent (POST /api/medias/envoi).
Le lien est relu CHEZ lycostorrent par le serveur : il ne transite jamais par le navigateur. Faux lycostorrent via
MockTransport. Données FICTIVES.
"""
import json
import logging

from services.erreurs_metier import ErreurMetier
from structlog.testing import capture_logs

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from services import acces
from services.medias_recherche import client as lyco_client

URL = "http://192.168.0.10:5002"
CLE = "cle-api-fictive-123"
MAGNET = "magnet:?xt=urn:btih:abcdef0123456789&dn=Dune"
LIEN_INDEXEUR = "http://192.168.0.5:9117/dl/x?apikey=SECRET-INDEXEUR&file=1"
EXCEPTION_LYCO = "Échec de l'envoi : connexion refusée vers SECRET-INDEXEUR"


def _item(guid, download, categories=(2000,), titre="Titre.Fictif.2021"):
    return {"title": titre, "download": download, "guid": guid, "size": 1, "seeders": 5, "leechers": 1,
            "category": categories[0], "categories": list(categories), "indexer": "Idx"}


class FauxLyco:
    def __init__(self):
        self.cle = CLE
        self.reponse_download: dict | None = None
        self.panne_download: Exception | None = None
        self.appels: list[tuple[str, str]] = []
        self.downloads: list[dict] = []
        self.statut = "done"
        self.statut_download = 200
        self.resultats = [
            _item("g-magnet", MAGNET),
            _item("g-http", LIEN_INDEXEUR),
            _item("g-adulte", MAGNET, categories=(6040,)),
            _item("g-mixte", MAGNET, categories=(2000, 6050)),
            _item("g-js", "javascript:alert(1)"),
            _item("g-file", "file:///etc/passwd"),
            _item("g-vide", ""),
        ]

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.appels.append((req.method, req.url.path))
        if req.headers.get("x-api-key") != self.cle:
            return httpx.Response(401, json={"error": "Unauthorized"})
        p = req.url.path
        if p == "/api/lyco/search/results":
            if self.statut == "unknown" or req.url.params.get("key") != "abc123":
                return httpx.Response(200, json={"status": "unknown", "running": False, "count": 0, "results": []})
            return httpx.Response(200, json={"status": self.statut, "results": self.resultats if self.statut == "done" else []})
        if p == "/api/lyco/download" and req.method == "POST":
            self.downloads.append(json.loads(req.content))
            if self.panne_download is not None:
                raise self.panne_download
            if self.statut_download == 200:
                return httpx.Response(200, json=self.reponse_download if self.reponse_download is not None else {"client": "qbit"})
            if self.statut_download == 400:
                return httpx.Response(400, json={"error": EXCEPTION_LYCO})
            return httpx.Response(self.statut_download, json={"error": "client introuvable"})
        return httpx.Response(404)


def enveloppe(gerer):
    """Comme le vrai lycostorrent (`@json_api`) : un JSON 2xx est rendu dans `{"ok": true, "data": …}`."""
    def emballer(req: httpx.Request) -> httpx.Response:
        rep = gerer(req)
        if 200 <= rep.status_code < 300 and rep.headers.get("content-type", "").startswith("application/json"):
            corps = json.loads(rep.content)
            if isinstance(corps, dict) and "ok" not in corps:
                return httpx.Response(rep.status_code, json={"ok": True, "data": corps})
        return rep
    return emballer


@pytest.fixture
def faux(monkeypatch):
    f = FauxLyco()
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(enveloppe(f)))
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


async def _regler(api):
    return await api.put("/api/medias/reglages", json={"url": URL, "cle": CLE})


def _corps(**kw):
    return {"cle": "abc123", "guid": "g-magnet", "client_id": "1", **kw}


@pytest.mark.asyncio
async def test_envoi_magnet_corps_exact(api, faux):
    await _regler(api)
    r = await api.post("/api/medias/envoi", json=_corps(categorie="  films  "))
    assert r.status_code == 200 and r.json() == {"envoye": True, "client": "qbit"}
    assert faux.downloads == [{"url": MAGNET, "client_id": 1, "category": "films"}]


@pytest.mark.asyncio
async def test_categorie_avec_accents_espaces_et_points_acceptee(api, faux):
    await _regler(api)
    assert (await api.post("/api/medias/envoi", json=_corps(categorie="Séries.FR 2024-x"))).status_code == 200
    assert faux.downloads[0]["category"] == "Séries.FR 2024-x"


@pytest.mark.asyncio
async def test_envoi_sans_categorie_ne_l_envoie_pas(api, faux):
    await _regler(api)
    for cat in (None, "", "   "):
        assert (await api.post("/api/medias/envoi", json=_corps(categorie=cat))).status_code == 200
    assert faux.downloads == [{"url": MAGNET, "client_id": 1}] * 3


@pytest.mark.asyncio
async def test_client_id_non_numerique_reste_texte(api, faux):
    await _regler(api)
    await api.post("/api/medias/envoi", json=_corps(client_id="abc-1"))
    assert faux.downloads[0]["client_id"] == "abc-1"


def _journal(logs, caplog, capsys) -> str:
    sortie = capsys.readouterr()
    return json.dumps(logs, default=str) + caplog.text + sortie.out + sortie.err


@pytest.mark.asyncio
async def test_lien_d_indexeur_envoye_mais_jamais_rendu_ni_journalise(api, faux, caplog, capsys):
    await _regler(api)
    caplog.set_level(logging.DEBUG)
    with capture_logs() as logs:
        r = await api.post("/api/medias/envoi", json=_corps(guid="g-http", categorie="films"))
    assert r.status_code == 200
    assert faux.downloads[0]["url"] == LIEN_INDEXEUR
    assert "SECRET-INDEXEUR" not in r.text and "apikey" not in r.text
    assert any(l.get("event", "").startswith("lycostorrent : résultat envoyé") and l.get("client_id") == "1" for l in logs)
    texte = _journal(logs, caplog, capsys)
    for secret in ("SECRET-INDEXEUR", "apikey", MAGNET, CLE, "Titre.Fictif", "g-http", "abc123", "films"):
        assert secret not in texte


@pytest.mark.asyncio
async def test_le_controle_de_journal_detecte_vraiment_une_fuite(api, faux, caplog, capsys):
    """Garde-fou du test précédent : si le routeur journalisait le lien, le même contrôle échouerait."""
    from routers import medias_recherche
    with capture_logs() as logs:
        medias_recherche.log.info("fuite", lien=LIEN_INDEXEUR)
    assert "SECRET-INDEXEUR" in _journal(logs, caplog, capsys)


async def _lever(db, guid="g-http", **kw):
    """Appelle la route en direct pour inspecter l'exception rendue."""
    from routers import medias_recherche
    body = medias_recherche.EnvoiIn(**_corps(guid=guid, **kw))
    with pytest.raises(ErreurMetier) as ei:
        await medias_recherche.envoyer(body, db)
    return ei.value


@pytest.mark.asyncio
@pytest.mark.parametrize("cas", ["refus", "client_inconnu", "coupure", "reponse_vide"])
async def test_exception_rendue_sans_trace_du_lien(api, faux, db_session, cas):
    await _regler(api)
    if cas == "refus":
        faux.statut_download = 400
    elif cas == "client_inconnu":
        faux.statut_download = 404
    elif cas == "coupure":
        faux.panne_download = httpx.ReadError(LIEN_INDEXEUR)
    else:
        faux.reponse_download = {}
    e = await _lever(db_session)
    assert e.__cause__ is None and e.__context__ is None
    assert "SECRET-INDEXEUR" not in str(e.detail) and "apikey" not in str(e.detail)


@pytest.mark.asyncio
async def test_delai_ou_coupure_pendant_le_post_message_dedie(api, faux):
    await _regler(api)
    for panne in (httpx.ReadTimeout("lent"), httpx.ReadError("coupé"), httpx.RemoteProtocolError("fermé")):
        faux.panne_download = panne
        r = await api.post("/api/medias/envoi", json=_corps())
        assert r.status_code == 502
        assert r.json()["detail"] == "L'envoi a peut-être abouti : vérifie dans le client torrent avant de réessayer."


@pytest.mark.asyncio
async def test_connexion_impossible_avant_l_envoi_message_ordinaire(api, faux):
    await _regler(api)
    faux.panne_download = httpx.ConnectError("refusé")
    r = await api.post("/api/medias/envoi", json=_corps())
    assert r.status_code == 502 and "lycostorrent ne répond pas" in r.json()["detail"] and "peut-être" not in r.json()["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize("reponse", [{}, {"client": ""}, {"client": "   "}, {"client": None}, {"client": 5}, []])
async def test_reponse_200_sans_nom_de_client_jamais_envoye_vrai(api, faux, reponse):
    await _regler(api)
    faux.reponse_download = reponse
    r = await api.post("/api/medias/envoi", json=_corps())
    assert r.status_code == 502 and "envoye" not in r.json() and "vérifie dans le client torrent" in r.json()["detail"]


@pytest.mark.asyncio
async def test_reponse_200_ok_false_refus_lisible(api, faux):
    await _regler(api)
    faux.reponse_download = {"ok": False, "client": "qbit", "error": "SECRET-INDEXEUR"}
    r = await api.post("/api/medias/envoi", json=_corps())
    assert r.status_code == 502 and "refusé l'envoi" in r.json()["detail"] and "envoye" not in r.json() and "SECRET" not in r.text


@pytest.mark.asyncio
async def test_etat_ok_ecrit_meme_si_le_refus_est_fonctionnel(api, faux):
    await _regler(api)
    faux.cle = "autre"
    t = await api.post("/api/medias/reglages/tester")
    assert t.json()["reglages"]["dernier_etat"] == "refuse"
    faux.cle = CLE
    r = await api.post("/api/medias/envoi", json=_corps(guid="inconnu"))
    assert r.status_code == 404
    assert (await api.get("/api/medias/reglages")).json()["reglages"]["dernier_etat"] == "ok"


@pytest.mark.asyncio
async def test_client_id_entier_seulement_si_aller_retour_exact(api, faux):
    await _regler(api)
    for cid in ("007", "1", "12"):
        await api.post("/api/medias/envoi", json=_corps(client_id=cid))
    assert [d["client_id"] for d in faux.downloads] == ["007", 1, 12]


@pytest.mark.asyncio
async def test_guid_inconnu_404(api, faux):
    await _regler(api)
    r = await api.post("/api/medias/envoi", json=_corps(guid="G-MAGNET"))       # exact : la casse compte
    assert r.status_code == 404 and "introuvable" in r.json()["detail"] and faux.downloads == []


@pytest.mark.asyncio
@pytest.mark.parametrize("guid", ["g-adulte", "g-mixte"])
async def test_adulte_refuse_sans_appel_download(api, faux, guid):
    await _regler(api)
    r = await api.post("/api/medias/envoi", json=_corps(guid=guid))
    assert r.status_code == 422 and "adultes" in r.json()["detail"]
    assert faux.downloads == [] and ("POST", "/api/lyco/download") not in faux.appels


@pytest.mark.asyncio
@pytest.mark.parametrize("guid", ["g-js", "g-file", "g-vide"])
async def test_lien_d_une_autre_forme_refuse(api, faux, guid):
    await _regler(api)
    r = await api.post("/api/medias/envoi", json=_corps(guid=guid))
    assert r.status_code == 422 and "lien d'envoi" in r.json()["detail"] and faux.downloads == []


@pytest.mark.asyncio
async def test_recherche_expiree_410(api, faux):
    await _regler(api)
    faux.statut = "unknown"
    r = await api.post("/api/medias/envoi", json=_corps())
    assert r.status_code == 410 and r.json()["detail"] == "La recherche a expiré : relance-la."
    r = await api.post("/api/medias/envoi", json=_corps(cle="autre"))
    assert r.status_code == 410 and faux.downloads == []


@pytest.mark.asyncio
async def test_recherche_pas_terminee_409(api, faux):
    await _regler(api)
    faux.statut = "running"
    r = await api.post("/api/medias/envoi", json=_corps())
    assert r.status_code == 409 and "pas terminée" in r.json()["detail"] and faux.downloads == []


@pytest.mark.asyncio
async def test_client_inconnu_message_dedie(api, faux):
    await _regler(api)
    faux.statut_download = 404
    r = await api.post("/api/medias/envoi", json=_corps(client_id="99"))
    assert r.status_code == 404
    assert r.json()["detail"] == "Client torrent introuvable dans lycostorrent, ou lycostorrent trop ancien pour l'envoi."


@pytest.mark.asyncio
async def test_refus_du_client_502_generique(api, faux):
    await _regler(api)
    faux.statut_download = 400
    r = await api.post("/api/medias/envoi", json=_corps(guid="g-http"))
    assert r.status_code == 502 and r.json()["detail"] == "lycostorrent a refusé l'envoi (client, catégorie ou lien)."
    assert "SECRET-INDEXEUR" not in r.text and "connexion refusée" not in r.text and "apikey" not in r.text


@pytest.mark.asyncio
async def test_lyco_injoignable_et_cle_refusee_502(api, faux, monkeypatch):
    await _regler(api)

    def coupe(req):
        raise httpx.ConnectError("refusé", request=req)
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(coupe))
    r = await api.post("/api/medias/envoi", json=_corps())
    assert r.status_code == 502 and "lycostorrent ne répond pas" in r.json()["detail"]


@pytest.mark.asyncio
async def test_non_regle_409(api, faux):
    r = await api.post("/api/medias/envoi", json=_corps())
    assert r.status_code == 409 and "Règle d'abord" in r.json()["detail"] and faux.appels == []


@pytest.mark.asyncio
@pytest.mark.parametrize("corps", [
    {"cle": "a b", "guid": "g", "client_id": "1"}, {"cle": "a" * 101, "guid": "g", "client_id": "1"}, {"cle": "", "guid": "g", "client_id": "1"},
    {"cle": "abc", "guid": "", "client_id": "1"}, {"cle": "abc", "guid": "g" * 501, "client_id": "1"},
    {"cle": "abc", "guid": "g", "client_id": "../x"}, {"cle": "abc", "guid": "g", "client_id": ""}, {"cle": "abc", "guid": "g", "client_id": "1" * 51},
    {"cle": "abc", "guid": "g", "client_id": "1", "categorie": "x" * 101},
    {"cle": "abc", "guid": "g", "client_id": "1", "categorie": "a\nb"}, {"cle": "abc", "guid": "g", "client_id": "1", "categorie": "a/b"},
    {"cle": "abc", "guid": "g", "client_id": "1", "categorie": "a\\b"}, {"cle": "abc", "guid": "g", "client_id": "1", "categorie": "../x"}, {"cle": "abc", "guid": "g", "client_id": "1", "categorie": "a\x00b"},
    {"cle": "abc", "client_id": "1"},
])
async def test_validation_refuse_avant_tout_appel(api, faux, corps):
    await _regler(api)
    r = await api.post("/api/medias/envoi", json=corps)
    assert r.status_code == 422 and faux.appels == [] and faux.downloads == []


@pytest.mark.asyncio
async def test_le_navigateur_ne_peut_pas_fournir_le_lien(api, faux):
    """Un champ « url » ou « lien » dans le corps est ignoré : seul le lien relu chez lycostorrent part."""
    await _regler(api)
    await api.post("/api/medias/envoi", json=_corps(url="http://evil.example/x", lien="magnet:?xt=urn:btih:evil"))
    assert faux.downloads == [{"url": MAGNET, "client_id": 1}]


def test_reserve_a_l_admin_et_interdit_aux_jetons():
    assert acces.classer("POST", "/api/medias/envoi") == acces.ADMIN
    assert "/api/medias/*" in acces.INTERDIT_AUX_JETONS
