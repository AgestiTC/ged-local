"""
Tests — assistant Rapports, entrée « depuis une liste » (Présentations / assistant, option restante)
=====================================================================================================
  - `lignes_liste` : puces et numéros retirés, vides et doublons écartés, 20 au plus ;
  - `POST /api/assistant/liste` : aucune IA appelée, une recherche hybride par pièce (simulée),
    ordre préservé, 422 si rien de lisible.
"""

from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from routers import assistant


@pytest_asyncio.fixture
async def client():
    from main import app
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class TestLignesListe:
    def test_nettoyage(self):
        res = assistant.lignes_liste([
            "- Pièce d'identité ", "1. Justificatif   de domicile", "2) Avis d'imposition",
            "• pièce d'identité", "", "   ", "* Bulletins de salaire",
        ])
        assert res == ["Pièce d'identité", "Justificatif de domicile", "Avis d'imposition", "Bulletins de salaire"]

    def test_plafond(self):
        assert len(assistant.lignes_liste([f"pièce {i}" for i in range(50)])) == assistant.MAX_PIECES_LISTE


@pytest.mark.asyncio
class TestRouteListe:
    async def test_une_recherche_par_piece_sans_ia(self, client):
        recherche = AsyncMock(side_effect=lambda lib: {"libelle": lib, "documents": [{"id": "d-" + lib[:3]}]})
        with patch.object(assistant, "_piece_isolee", recherche), \
             patch.object(assistant, "OllamaService", side_effect=AssertionError("l'IA ne doit pas être appelée")):
            r = await client.post("/api/assistant/liste", json={"pieces": ["- Bail", "Bail", "Quittances", ""]})
        assert r.status_code == 200, r.text
        assert [p["libelle"] for p in r.json()["pieces"]] == ["Bail", "Quittances"]
        assert r.json()["besoin"] == "liste de 2 pièces"
        assert recherche.await_count == 2

    async def test_rien_de_lisible(self, client):
        assert (await client.post("/api/assistant/liste", json={"pieces": ["", " - ", "3."]})).status_code == 422
        assert (await client.post("/api/assistant/liste", json={"pieces": []})).status_code == 422
