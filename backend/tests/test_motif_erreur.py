"""
« Ollama injoignable : » suivi de RIEN (25/11/2026, vu au diagnostic IA) : les délais httpx n'ont pas
de texte. `utils.erreurs.motif` ne rend jamais une chaîne vide, et les routes l'utilisent.
"""

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from utils.erreurs import motif


class TestMotif:
    def test_garde_le_texte_quand_il_existe(self):
        assert motif(RuntimeError("Name or service not known")) == "Name or service not known"

    @pytest.mark.parametrize("exc, attendu", [
        (httpx.ConnectTimeout(""), "délai de connexion dépassé"),
        (httpx.ReadTimeout(""), "délai de réponse dépassé"),
        (httpx.ConnectError(""), "connexion impossible"),
    ])
    def test_delais_httpx_sans_texte(self, exc, attendu):
        assert motif(exc) == attendu

    def test_exception_inconnue_sans_texte_donne_son_nom(self):
        class Bizarre(Exception):
            pass
        assert motif(Bizarre()) == "Bizarre"

    def test_texte_fait_d_espaces_compte_comme_vide(self):
        assert motif(httpx.ReadTimeout("  ")) == "délai de réponse dépassé"


@pytest.mark.asyncio
async def test_la_liste_des_modeles_dit_pourquoi_ollama_est_injoignable(client):
    """La route ne renvoie plus « Ollama injoignable : » tout court."""
    from routers import system_modeles
    with patch.object(system_modeles, "OllamaService") as ollama:
        ollama.return_value.list_models_detailed = AsyncMock(side_effect=httpx.ConnectTimeout(""))
        r = await client.get("/api/system/models")
    assert r.status_code == 503
    assert r.json()["detail"] == "Ollama injoignable : délai de connexion dépassé"
