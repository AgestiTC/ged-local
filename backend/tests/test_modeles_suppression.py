"""
Tests — suppression d'un modèle Ollama depuis Paramètres › Services & modèles IA
================================================================================
Option « Administration des modèles IA » (archive ROADMAP) :
  - `OllamaService.delete_model` : DELETE /api/delete sur l'adresse DIRECTE (`ollama_direct_url`),
    jamais la passerelle ; 404 d'Ollama → `FileNotFoundError` ;
  - `modeles_reglages.references_modele` : les réglages qui nomment encore un modèle ;
  - `POST /api/system/models/supprimer` : refus si le nom recopié diffère (400), si un réglage le
    désigne (409), s'il n'est pas installé (404) ; sinon suppression + journal d'audit.

Aucun appel réseau réel : Ollama est simulé. Données fictives.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from services import modeles_reglages, runtime_config

INSTALLES = [{"name": "vieux-modele:7b", "size": 1}, {"name": "llama3.1:latest", "size": 2}]


def _faux_ollama(reponse: httpx.Response, appels: list):
    vrai = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        appels.append(request)
        return reponse

    def fabrique(*args, **kwargs):
        kwargs.pop("transport", None)
        return vrai(*args, transport=httpx.MockTransport(handler), **kwargs)

    return patch("services.ollama_modeles.httpx.AsyncClient", side_effect=fabrique)


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


@pytest.fixture
def ollama_simule():
    instance = MagicMock()
    instance.list_models_detailed = AsyncMock(return_value=list(INSTALLES))
    instance.delete_model = AsyncMock(return_value=None)
    with patch("routers.system_modeles.OllamaService", return_value=instance):
        yield instance


@pytest.fixture
def audit_simule():
    with patch("services.audit.emit", new=AsyncMock()) as emit:
        yield emit


# ─── Service ──────────────────────────────────────────────────────────────────

class TestDeleteModel:
    @pytest.mark.asyncio
    async def test_delete_sur_l_adresse_directe(self):
        from services.ollama_service import OllamaService
        runtime_config._overrides["ollama_url"] = "http://passerelle.test:21450"
        runtime_config._overrides["ollama_direct_url"] = "http://ollama-direct.test:11434"
        appels: list = []
        with _faux_ollama(httpx.Response(200, json={}), appels):
            await OllamaService().delete_model("vieux-modele:7b")
        assert len(appels) == 1
        assert appels[0].method == "DELETE"
        assert str(appels[0].url) == "http://ollama-direct.test:11434/api/delete"
        assert appels[0].read() == b'{"model":"vieux-modele:7b"}' or b"vieux-modele:7b" in appels[0].read()

    @pytest.mark.asyncio
    async def test_404_devient_file_not_found(self):
        from services.ollama_service import OllamaService
        with _faux_ollama(httpx.Response(404, json={"error": "model not found"}), []):
            with pytest.raises(FileNotFoundError):
                await OllamaService().delete_model("absent:1b")

    @pytest.mark.asyncio
    async def test_autre_erreur_remonte(self):
        from services.ollama_service import OllamaService
        with _faux_ollama(httpx.Response(500, json={"error": "boom"}), []):
            with pytest.raises(httpx.HTTPStatusError):
                await OllamaService().delete_model("vieux-modele:7b")


# ─── references_modele ────────────────────────────────────────────────────────

class TestReferencesModele:
    def test_rien_quand_personne_ne_le_nomme(self):
        runtime_config._overrides["default_model"] = "llama3.1:latest"
        assert modeles_reglages.references_modele("vieux-modele:7b") == []
        assert modeles_reglages.references_modele("") == []

    def test_defaut_usages_et_vision(self):
        runtime_config._overrides["default_model"] = "x:1b"
        runtime_config._overrides["usage_models"] = '{"rapport": "x:1b", "chat": "autre", "vision": "x:1b"}'
        runtime_config._overrides["vision_model"] = "x:1b"
        refs = modeles_reglages.references_modele("x:1b")
        assert refs == ["modèle par défaut", "usage « rapport »", "usage « vision »", "modèle vision"]

    def test_embeddings_et_repli_par_environnement(self):
        from config import get_settings
        s = get_settings()
        assert modeles_reglages.references_modele(s.ollama_model_embedding) == ["embeddings"]
        assert "repli des embeddings" in modeles_reglages.references_modele(s.ollama_model_embedding_fallback)

    def test_usage_models_illisible_ne_plante_pas(self):
        runtime_config._overrides["usage_models"] = "{pas du json"
        assert modeles_reglages.references_modele("x:1b") == []


# ─── Route ────────────────────────────────────────────────────────────────────

class TestRouteSupprimer:
    @pytest.mark.asyncio
    async def test_nom_recopie_different_400(self, client, ollama_simule, audit_simule):
        r = await client.post("/api/system/models/supprimer", json={"name": "vieux-modele:7b", "confirmation": "vieux"})
        assert r.status_code == 400
        ollama_simule.delete_model.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_modele_encore_designe_409(self, client, ollama_simule, audit_simule):
        runtime_config._overrides["usage_models"] = '{"enrichissement": "vieux-modele:7b"}'
        r = await client.post("/api/system/models/supprimer",
                              json={"name": "vieux-modele:7b", "confirmation": "vieux-modele:7b"})
        assert r.status_code == 409
        assert "usage « enrichissement »" in r.json()["detail"]
        ollama_simule.delete_model.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_modele_non_installe_404(self, client, ollama_simule, audit_simule):
        r = await client.post("/api/system/models/supprimer", json={"name": "absent:1b", "confirmation": "absent:1b"})
        assert r.status_code == 404
        ollama_simule.delete_model.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_modele_geco_400(self, client, ollama_simule, audit_simule):
        r = await client.post("/api/system/models/supprimer", json={"name": "geco/x", "confirmation": "geco/x"})
        assert r.status_code == 400
        ollama_simule.list_models_detailed.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_ollama_injoignable_503(self, client, ollama_simule, audit_simule):
        ollama_simule.list_models_detailed = AsyncMock(side_effect=ConnectionError("down"))
        r = await client.post("/api/system/models/supprimer",
                              json={"name": "vieux-modele:7b", "confirmation": "vieux-modele:7b"})
        assert r.status_code == 503

    @pytest.mark.asyncio
    async def test_suppression_journalisee(self, client, ollama_simule, audit_simule):
        runtime_config._overrides["default_model"] = "llama3.1:latest"
        r = await client.post("/api/system/models/supprimer",
                              json={"name": "vieux-modele:7b", "confirmation": " vieux-modele:7b "})
        assert r.status_code == 200
        assert r.json() == {"supprime": "vieux-modele:7b"}
        ollama_simule.delete_model.assert_awaited_once_with("vieux-modele:7b")
        audit_simule.assert_awaited_once()
        assert audit_simule.await_args.args[:2] == ("modele_supprime", "ok")
        assert audit_simule.await_args.kwargs["cible"] == "vieux-modele:7b"

    @pytest.mark.asyncio
    async def test_refus_d_ollama_502_et_journal_erreur(self, client, ollama_simule, audit_simule):
        ollama_simule.delete_model = AsyncMock(side_effect=RuntimeError("disque en lecture seule"))
        r = await client.post("/api/system/models/supprimer",
                              json={"name": "vieux-modele:7b", "confirmation": "vieux-modele:7b"})
        assert r.status_code == 502
        assert audit_simule.await_args.args[:2] == ("modele_supprime", "erreur")
