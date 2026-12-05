"""
Clients httpx partagés (plan cohérence-structure, étape 16) : un client (donc un pool de connexions) par
service et par processus, créé paresseusement, rattaché à la boucle courante, fermé à l'arrêt.
Les en-têtes, l'URL de base et le délai restent propres à CHAQUE appel (vue sur le client).
"""
import asyncio
import threading

import httpx
import pytest

from services import http_partage


@pytest.fixture
def usine(monkeypatch):
    """Remplace httpx.AsyncClient par une usine qui compte les créations (transport simulé)."""
    vrai = httpx.AsyncClient
    etat = {"crees": [], "requetes": []}

    def repondre(requete: httpx.Request) -> httpx.Response:
        etat["requetes"].append(requete)
        return httpx.Response(200, json={"ok": True})

    def fabrique(**kw):
        kw["transport"] = httpx.MockTransport(repondre)
        c = vrai(**kw)
        etat["crees"].append((c, kw))
        return c

    monkeypatch.setattr(httpx, "AsyncClient", fabrique)
    http_partage._registre.clear()
    yield etat
    http_partage._registre.clear()


@pytest.mark.asyncio
async def test_un_seul_client_pour_plusieurs_appels(usine):
    for _ in range(3):
        async with http_partage.vue("svc-a") as c:
            await c.get("http://h.test/x")
    assert len(usine["crees"]) == 1


@pytest.mark.asyncio
async def test_quitter_le_with_ne_ferme_pas_le_client(usine):
    async with http_partage.vue("svc-a") as c:
        await c.get("http://h.test/x")
    assert usine["crees"][0][0].is_closed is False


@pytest.mark.asyncio
async def test_deux_services_deux_clients(usine):
    async with http_partage.vue("svc-a") as a, http_partage.vue("svc-b") as b:
        await a.get("http://h.test/x")
        await b.get("http://h.test/x")
    assert len(usine["crees"]) == 2


@pytest.mark.asyncio
async def test_limites_de_connexions(usine):
    async with http_partage.vue("svc-a") as c:
        await c.get("http://h.test/x")
    lim = usine["crees"][0][1]["limits"]
    assert lim.max_connections == 20 and lim.max_keepalive_connections == 10


@pytest.mark.asyncio
async def test_en_tetes_et_base_url_par_appel(usine):
    async with http_partage.vue("svc-a", base_url="http://un.test/", headers={"X-Usage": "rapport"}) as c:
        await c.post("/api/generate", json={})
    async with http_partage.vue("svc-a", base_url="http://deux.test", headers={"X-Usage": "chat"}) as c:
        await c.get("/api/tags", headers={"X-Plus": "1"})
    un, deux = usine["requetes"]
    assert str(un.url) == "http://un.test/api/generate" and un.headers["X-Usage"] == "rapport"
    assert str(deux.url) == "http://deux.test/api/tags"
    assert deux.headers["X-Usage"] == "chat" and deux.headers["X-Plus"] == "1"
    assert len(usine["crees"]) == 1


@pytest.mark.asyncio
async def test_delai_propre_a_chaque_appel(usine):
    async with http_partage.vue("svc-a", timeout=httpx.Timeout(7.0, connect=3.0)) as c:
        await c.get("http://h.test/x")
        await c.get("http://h.test/x", timeout=1.5)
    premier, second = usine["requetes"]
    assert premier.extensions["timeout"]["connect"] == 3.0 and premier.extensions["timeout"]["read"] == 7.0
    assert second.extensions["timeout"]["read"] == 1.5


@pytest.mark.asyncio
async def test_stream_passe_par_le_client_partage(usine):
    async with http_partage.vue("svc-a", base_url="http://h.test") as c:
        async with c.stream("POST", "/api/chat", json={}) as r:
            assert r.status_code == 200
            await r.aread()
    assert str(usine["requetes"][0].url) == "http://h.test/api/chat"


@pytest.mark.asyncio
async def test_fermer_tout_ferme_et_un_appel_suivant_recree(usine):
    async with http_partage.vue("svc-a") as c:
        await c.get("http://h.test/x")
    premier = usine["crees"][0][0]
    await http_partage.fermer_tout()
    assert premier.is_closed is True
    async with http_partage.vue("svc-a") as c:
        await c.get("http://h.test/x")
    assert len(usine["crees"]) == 2


def test_une_nouvelle_boucle_recree_le_client(usine):
    async def appel():
        async with http_partage.vue("svc-a") as c:
            await c.get("http://h.test/x")
    # Dans un thread : `asyncio.run` dans le thread principal retirerait la boucle de session aux tests suivants.
    for _ in range(2):
        t = threading.Thread(target=lambda: asyncio.run(appel()))
        t.start()
        t.join()
    assert len(usine["crees"]) == 2


@pytest.mark.asyncio
async def test_usine_remplacee_nouveau_client(usine, monkeypatch):
    """Un test (ou un code) qui remplace httpx.AsyncClient ne récupère jamais le client d'avant."""
    async with http_partage.vue("svc-a") as c:
        await c.get("http://h.test/x")
    autres = []
    vrai = httpx.AsyncClient

    def autre(**kw):
        autres.append(kw)
        return vrai(**kw)
    monkeypatch.setattr(httpx, "AsyncClient", autre)
    async with http_partage.vue("svc-a") as c:
        assert c.client_reel is not usine["crees"][0][0]
    assert len(autres) == 1


# ─── Services branchés ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_ollama_reutilise_le_client_et_garde_ses_en_tetes(usine):
    from services.ollama_service import OllamaService
    svc = OllamaService(base_url="http://ollama.test")
    for _ in range(3):
        async with svc._get_client() as c:
            await c.get("/api/tags")
    assert len(usine["crees"]) == 1
    assert all(r.headers["X-AI-Project"] and r.headers["X-AI-Usage"] for r in usine["requetes"])
    assert str(usine["requetes"][0].url) == "http://ollama.test/api/tags"
    assert svc._get_client().timeout.connect == 10.0


@pytest.mark.asyncio
async def test_tika_reutilise_le_client(usine):
    from services.tika_service import TikaService
    svc = TikaService(base_url="http://tika")
    for _ in range(2):
        async with svc._get_client() as c:
            await c.get("/tika")
    assert len(usine["crees"]) == 1 and str(usine["requetes"][0].url) == "http://tika/tika"


@pytest.mark.asyncio
async def test_maison_reutilise_le_client(usine, monkeypatch):
    from services import maison_service
    monkeypatch.setattr(maison_service, "configure", lambda: True)
    monkeypatch.setattr(maison_service, "_base", lambda: "http://ha.test")
    monkeypatch.setattr(maison_service, "_entetes", lambda: {"Authorization": "Bearer x"})
    assert await maison_service.check_health() is True
    assert await maison_service.check_health() is True
    assert len(usine["crees"]) == 1


@pytest.mark.asyncio
async def test_transcription_sonde_reutilise_le_client(usine, monkeypatch):
    from services import transcription_service
    monkeypatch.setattr(transcription_service, "_base_url", lambda: "http://voxtral.test")
    await transcription_service.check_health()
    await transcription_service.check_health()
    assert len(usine["crees"]) == 1


@pytest.mark.asyncio
async def test_aucun_cookie_ne_fuit_entre_appels(usine):
    async with http_partage.vue("svc-a") as c:
        await c.get("http://h.test/x", headers={"Cookie": "a=1"})
        c.client_reel.cookies.set("fuite", "1")
        await c.get("http://h.test/x")
    assert len(c.client_reel.cookies) == 0


@pytest.mark.asyncio
async def test_la_vue_delegue_le_reste_au_client(usine):
    async with http_partage.vue("svc-a") as c:
        assert c.is_closed is False
        r = await c.head("http://h.test/x")
        assert r.status_code == 200
