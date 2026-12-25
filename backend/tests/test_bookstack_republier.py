"""
Republier un document dans le wiki (25/12/2026) : la première publication crée la page et la retient,
la suivante la MET À JOUR, une page supprimée depuis est recréée, « nouvelle page » en crée une seconde.
BookStack SIMULÉ (méthodes du service remplacées), document FICTIF.

Et les tests du client BookStack laissés au backlog du socle : configuré, adresse d'une page, santé,
existence d'une page, étagère idempotente (httpx.MockTransport, aucun appel réseau).
"""
import uuid
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from models.document import Document
from models.publication_wiki import PublicationWiki
from services import bookstack_service as bs

PAGE = {"id": 41, "slug": "notice-four", "book_slug": "maison", "book_id": 3}


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def _doc(db) -> Document:
    d = Document(chemin="/fictif/notice-four.pdf", nom="notice-four.pdf", extension="pdf",
                 hash_sha256="f" * 64, texte_extrait="Texte fictif de la notice.", statut="enriched")
    db.add(d)
    await db.commit()
    return d


def _bookstack(existe=True):
    return [patch.object(bs.BookStackService, "configured", new=True),
            patch.object(bs.BookStackService, "create_page", AsyncMock(return_value=PAGE)),
            patch.object(bs.BookStackService, "update_page", AsyncMock(return_value=PAGE)),
            patch.object(bs.BookStackService, "page_existe", AsyncMock(return_value=existe))]


class TestRepublier:
    @pytest.mark.asyncio
    async def test_premiere_puis_mise_a_jour_sans_cible(self, client, db_session):
        d = await _doc(db_session)
        p = _bookstack()
        for x in p: x.start()
        try:
            async with client:
                r1 = await client.post("/api/bookstack/publish", json={"titre": "Notice", "document_id": str(d.id), "book_id": 3})
                pub = await client.get("/api/bookstack/publication", params={"document_id": str(d.id)})
                r2 = await client.post("/api/bookstack/publish", json={"titre": "Notice v2", "document_id": str(d.id)})
            assert r1.json()["mode"] == "creee"
            assert pub.json()["publication"]["page_id"] == 41
            assert r2.status_code == 200 and r2.json()["mode"] == "mise_a_jour"
            bs.BookStackService.update_page.assert_awaited_once()
            assert bs.BookStackService.create_page.await_count == 1
            ligne = (await db_session.execute(select(PublicationWiki))).scalar_one()
            assert ligne.titre == "Notice v2"
        finally:
            for x in p: x.stop()

    @pytest.mark.asyncio
    async def test_page_supprimee_dans_le_wiki_recreee(self, client, db_session):
        d = await _doc(db_session)
        db_session.add(PublicationWiki(document_id=d.id, page_id=9, page_url="https://wiki.exemple.test/link/9", titre="Ancienne"))
        await db_session.commit()
        p = _bookstack(existe=False)
        for x in p: x.start()
        try:
            async with client:
                sans_cible = await client.post("/api/bookstack/publish", json={"titre": "Notice", "document_id": str(d.id)})
                r = await client.post("/api/bookstack/publish", json={"titre": "Notice", "document_id": str(d.id), "book_id": 3})
            assert sans_cible.status_code == 422          # page disparue et aucun emplacement : on le demande
            assert r.json()["mode"] == "creee"
            assert (await db_session.execute(select(PublicationWiki))).scalar_one().page_id == 41
        finally:
            for x in p: x.stop()

    @pytest.mark.asyncio
    async def test_nouvelle_page_demandee(self, client, db_session):
        d = await _doc(db_session)
        db_session.add(PublicationWiki(document_id=d.id, page_id=9, page_url="u", titre="Ancienne"))
        await db_session.commit()
        p = _bookstack()
        for x in p: x.start()
        try:
            async with client:
                r = await client.post("/api/bookstack/publish", json={"titre": "Notice", "document_id": str(d.id),
                                                                      "book_id": 3, "nouvelle_page": True})
            assert r.json()["mode"] == "creee"
            bs.BookStackService.update_page.assert_not_awaited()
        finally:
            for x in p: x.stop()

    @pytest.mark.asyncio
    async def test_document_jamais_publie(self, client, db_session):
        async with client:
            r = await client.get("/api/bookstack/publication", params={"document_id": str(uuid.uuid4())})
        assert r.json() == {"publication": None}


def _service(repondre):
    s = bs.BookStackService(base_url="https://wiki.exemple.test", token_id="id", token_secret="secret")
    s._get_client = lambda: httpx.AsyncClient(base_url=s.base_url, transport=httpx.MockTransport(repondre))
    return s


class TestClient:
    def test_configure(self):
        assert bs.BookStackService(base_url="https://w", token_id="a", token_secret="b").configured
        assert not bs.BookStackService(base_url="https://w", token_id="a", token_secret="").configured

    def test_adresse_d_une_page(self):
        s = bs.BookStackService(base_url="https://wiki.exemple.test/", token_id="a", token_secret="b")
        assert s.page_url(PAGE) == "https://wiki.exemple.test/books/maison/page/notice-four"
        assert s.page_url({"id": 5}) == "https://wiki.exemple.test/link/5"

    @pytest.mark.asyncio
    async def test_sante(self):
        assert await _service(lambda r: httpx.Response(200, json={"data": []})).check_health() is True
        assert await _service(lambda r: httpx.Response(401)).check_health() is False

    @pytest.mark.asyncio
    async def test_page_existe(self):
        assert await _service(lambda r: httpx.Response(200, json=PAGE)).page_existe(41) is True
        assert await _service(lambda r: httpx.Response(404)).page_existe(41) is False
        with pytest.raises(httpx.HTTPStatusError):
            await _service(lambda r: httpx.Response(500)).page_existe(41)

    @pytest.mark.asyncio
    async def test_etagere_idempotente(self):
        ecrits = []

        def repondre(r: httpx.Request) -> httpx.Response:
            if r.method == "PUT":
                ecrits.append(r.content)
                return httpx.Response(200, json={})
            return httpx.Response(200, json={"id": 12, "books": [{"id": 3}]})
        s = _service(repondre)
        await s.ensure_book_in_shelf(12, 3)          # déjà rangé : rien n'est réécrit
        assert ecrits == []
        await s.ensure_book_in_shelf(12, 7)          # ajouté, sans retirer le livre 3
        assert ecrits and b"3" in ecrits[0] and b"7" in ecrits[0]
