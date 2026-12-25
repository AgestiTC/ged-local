"""
« Une page porte déjà ce titre » (25/12/2026) : la comparaison des titres, la recherche dans un
BookStack SIMULÉ (httpx.MockTransport, aucun appel réseau) et la route qui ne bloque jamais.
"""
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from services import bookstack_service as bs

PAGES = [
    {"id": 7, "name": "Mon  Tuto", "slug": "mon-tuto", "book_id": 3, "book_slug": "atelier"},
    {"id": 8, "name": "Mon tuto avancé", "slug": "mon-tuto-avance", "book_id": 3, "book_slug": "atelier"},
]


def _service(pages=PAGES, statut=200):
    def repondre(requete: httpx.Request) -> httpx.Response:
        if requete.url.path == "/api/pages":
            return httpx.Response(statut, json={"data": pages})
        return httpx.Response(200, json={"data": [{"id": 3, "name": "Atelier"}]})
    s = bs.BookStackService(base_url="https://wiki.exemple.test", token_id="id", token_secret="secret")
    s._get_client = lambda: httpx.AsyncClient(base_url=s.base_url, transport=httpx.MockTransport(repondre))
    return s


class TestComparaison:
    def test_casse_et_espaces_ignores(self):
        assert bs.meme_titre("Mon  Tuto ", "mon tuto")
        assert not bs.meme_titre("Mon tuto avancé", "mon tuto")
        assert not bs.meme_titre("", "")


class TestService:
    @pytest.mark.asyncio
    async def test_titre_identique_trouve_titre_voisin_ignore(self):
        pages = await _service().pages_de_titre("mon tuto")
        assert [p["id"] for p in pages] == [7]
        assert pages[0]["livre"] == "Atelier" and pages[0]["url"].endswith("/books/atelier/page/mon-tuto")

    @pytest.mark.asyncio
    async def test_aucun_doublon(self):
        assert await _service().pages_de_titre("Autre page") == []

    @pytest.mark.asyncio
    async def test_erreur_du_wiki_remonte(self):
        with pytest.raises(httpx.HTTPStatusError):
            await _service(statut=500).pages_de_titre("mon tuto")


@pytest.fixture
def client():
    from main import app
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class TestRoute:
    @pytest.mark.asyncio
    async def test_non_configure_ne_bloque_pas(self, client):
        with patch.object(bs.BookStackService, "configured", new=False):
            async with client:
                r = await client.get("/api/bookstack/titre-existe", params={"titre": "x"})
        assert r.status_code == 200 and r.json() == {"verifie": False, "motif": "BookStack non configuré.",
                                                     "existe": False, "pages": []}

    @pytest.mark.asyncio
    async def test_injoignable_ne_bloque_pas(self, client):
        with patch.object(bs.BookStackService, "configured", new=True), \
             patch.object(bs.BookStackService, "pages_de_titre", AsyncMock(side_effect=httpx.ConnectError("refusé"))):
            async with client:
                r = await client.get("/api/bookstack/titre-existe", params={"titre": "x"})
        assert r.status_code == 200 and r.json()["verifie"] is False and "injoignable" in r.json()["motif"]

    @pytest.mark.asyncio
    async def test_doublon_signale(self, client):
        page = {"id": 7, "titre": "Mon tuto", "livre": "Atelier", "url": "https://wiki.exemple.test/link/7"}
        with patch.object(bs.BookStackService, "configured", new=True), \
             patch.object(bs.BookStackService, "pages_de_titre", AsyncMock(return_value=[page])):
            async with client:
                r = await client.get("/api/bookstack/titre-existe", params={"titre": "Mon tuto"})
        assert r.json() == {"verifie": True, "motif": None, "existe": True, "pages": [page]}
