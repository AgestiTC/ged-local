"""
Plafond de la réponse de l'IA (`num_predict`) sur le comparatif classique et les rapports (ROADMAP, 24/11/2026).

Sans plafond, un prompt qui remplit le contexte peut faire écrire le modèle sans fin et bloquer la file
d'Ollama (constaté sur la grille d'analyse le 01/10/2026 : 300 s puis 504). Documents et textes FICTIFS.
"""
import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from routers import compare
from services import rapport_jobs
from services.ollama_service import OllamaService


def _transport(captures: list):
    """`httpx.AsyncClient` sur transport simulé : capture le corps envoyé à /api/generate (flux NDJSON)."""
    vrai = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        captures.append(json.loads(request.content))
        corps = json.dumps({"response": "Texte fictif.", "done": False}) + "\n" + json.dumps({"response": "", "done": True})
        return httpx.Response(200, content=corps.encode())

    def fabrique(*a, **k):
        k.pop("transport", None)
        return vrai(*a, transport=httpx.MockTransport(handler), **k)
    return patch("services.ollama_service.httpx.AsyncClient", side_effect=fabrique)


class TestFlux:
    @pytest.mark.asyncio
    async def test_num_predict_transmis_a_ollama(self):
        captures: list = []
        with _transport(captures):
            morceaux = [m async for m in OllamaService().generate_stream("Prompt fictif", model="modele-fictif",
                                                                           num_predict=4096)]
        assert morceaux == ["Texte fictif."]
        assert captures[0]["options"]["num_predict"] == 4096
        assert "num_ctx" in captures[0]["options"]                 # les options communes restent

    @pytest.mark.asyncio
    async def test_sans_plafond_rien_d_ajoute(self):
        captures: list = []
        with _transport(captures):
            _ = [m async for m in OllamaService().generate_stream("Prompt fictif", model="modele-fictif")]
        assert "num_predict" not in captures[0].get("options", {})

    @pytest.mark.asyncio
    async def test_geco_recoit_le_plafond(self):
        recu = {}

        async def faux_geco(self, messages, model, usage=None, num_predict=None):
            recu["num_predict"] = num_predict
            yield "ok"
        with patch.object(OllamaService, "_stream_geco", faux_geco):
            _ = [m async for m in OllamaService().generate_stream("p", model="geco/modele-fictif", num_predict=4096)]
        assert recu["num_predict"] == 4096


class TestRapport:
    @pytest.mark.asyncio
    async def test_le_rapport_est_plafonne(self):
        recu = {}

        async def _gen(*_a, **k):
            recu.update(k)
            yield "# Rapport fictif\n"
        o = MagicMock()
        o.generate_stream = _gen
        ctx = MagicMock(job_id=str(uuid.uuid4()), cancelled=False, report=AsyncMock(),
                        parametres={"prompt": "Résume.", "model": "m", "document_ids": [], "sources": []})
        with patch("services.ollama_service.OllamaService", return_value=o), \
             patch.object(rapport_jobs, "_charger_documents", AsyncMock(return_value=[])), \
             patch.object(rapport_jobs, "_persister", AsyncMock()), \
             patch("routers.generate._archiver_rapport", AsyncMock()):
            await rapport_jobs.handler_rapport(ctx)
        assert recu["num_predict"] == rapport_jobs.TOKENS_RAPPORT_MAX == 4096


def _doc():
    return SimpleNamespace(id=uuid.uuid4(), nom="offre-fictive.pdf", texte_extrait="Prix : 100 €. Délai : 3 semaines.",
                           tika_metadata=None, date_modification_fichier=None, chemin="/fictif/offre.pdf",
                           extension="pdf", meta=None, metadonnees=None)


class TestComparatif:
    def test_plafond_des_valeurs_suit_le_nombre_de_criteres(self):
        assert compare.plafond_valeurs(3) == 2000                  # plancher
        assert compare.plafond_valeurs(30) == 4500                 # 150 par critère

    @pytest.mark.asyncio
    async def test_synthese_des_ecarts_plafonnee(self):
        o = MagicMock()
        o.generate = AsyncMock(return_value="- écart fictif")
        await compare._synthetiser_ecarts(["Prix"], [{"nom": "A", "valeurs": {"Prix": "100 €"}}], None, "m", o)
        assert o.generate.await_args.kwargs["num_predict"] == compare.TOKENS_ECARTS_MAX

    @pytest.mark.asyncio
    async def test_criteres_plafonnes(self):
        o = MagicMock()
        o.generate = AsyncMock(return_value='{"criteres": ["Prix", "Délai"]}')
        await compare._deduire_colonnes([_doc()], None, "m", o)
        assert o.generate.await_args.kwargs["num_predict"] == compare.TOKENS_CRITERES_MAX

    @pytest.mark.asyncio
    async def test_valeurs_d_un_candidat_plafonnees(self):
        o = MagicMock()
        o.generate = AsyncMock(return_value='{"Prix": "100 €", "Délai": "3 semaines"}')
        await compare._analyser_groupe("Candidat fictif", [_doc()], ["Prix", "Délai"], None, "m", o)
        assert o.generate.await_args.kwargs["num_predict"] == compare.plafond_valeurs(2)
