"""
Usage confié à l'AIGUILLEUR (services/intentions.py) — demande de Thomas du 23/12/2026 :
« pas de modèle en dur, c'est l'AIGUILLEUR qui donne le meilleur ».

Ce qui est tenu ici :
  - l'alias `usage:<intention>` part TEL QUEL vers la passerelle, et seulement vers elle ;
  - vers un Ollama direct (retour arrière E4), on retombe sur le modèle par défaut au lieu d'un 404 ;
  - la fiche d'un document porte le modèle qui a VRAIMENT répondu, pas l'alias ;
  - le réglage est refusé pour les embeddings et la vision, et pour une intention que la passerelle ignore.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from models.document import Document
from routers.system import _valider_intentions
from services import intentions, runtime_config
from services.extraction import ExtractionService
from services.ollama_service import OllamaService

PASSERELLE = "http://passerelle.test:21450"
DIRECT = "http://pc-game.test:11434"


@pytest.fixture
def reglages():
    """Réglages en mémoire le temps d'un test : passerelle réglée et appelée, défaut llama3.1."""
    avant = dict(runtime_config._overrides)
    runtime_config._overrides.update({"aiguilleur_url": PASSERELLE, "ollama_url": PASSERELLE,
                                      "default_model": "llama3.1:latest", "usage_models": "{}"})
    yield runtime_config._overrides
    runtime_config._overrides.clear()
    runtime_config._overrides.update(avant)


def _client(reponse: dict) -> tuple[MagicMock, MagicMock]:
    rep = MagicMock()
    rep.json.return_value = reponse
    client = MagicMock()
    client.post = AsyncMock(return_value=rep)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=False)
    return client, cm


class TestAlias:
    @pytest.mark.parametrize("valeur, attendu", [
        ("usage:enrichissement", "enrichissement"), (" Usage:Rapport ", "rapport"),
        ("ministral-3:14b", ""), ("usage:", ""), ("", ""), (None, ""), (12, ""),
    ])
    def test_nom(self, valeur, attendu):
        assert intentions.nom(valeur) == attendu
        assert intentions.est_intention(valeur) is bool(attendu)

    def test_passerelle_reconnue_par_hote_et_port(self, reglages):
        assert intentions.vers_passerelle() is True
        assert intentions.vers_passerelle(PASSERELLE + "/") is True
        assert intentions.vers_passerelle(DIRECT) is False

    def test_sans_reglage_de_passerelle_rien_n_est_une_passerelle(self, reglages):
        reglages["aiguilleur_url"] = ""
        assert intentions.vers_passerelle(PASSERELLE) is False


class TestCeQuiPart:
    def test_un_vrai_nom_n_est_jamais_touche(self, reglages):
        assert intentions.modele_envoye("ministral-3:14b", DIRECT) == "ministral-3:14b"

    def test_l_intention_part_telle_quelle_vers_la_passerelle(self, reglages):
        assert intentions.modele_envoye("usage:enrichissement", PASSERELLE) == "usage:enrichissement"

    def test_vers_un_ollama_direct_on_retombe_sur_le_defaut(self, reglages):
        assert intentions.modele_envoye("usage:enrichissement", DIRECT) == "llama3.1:latest"

    @pytest.mark.asyncio
    async def test_generate_envoie_l_alias_et_retient_le_vrai_modele(self, reglages):
        client, cm = _client({"response": "{}", "model": "ministral-3:14b"})
        service = OllamaService(base_url=PASSERELLE)
        with patch.object(service, "_get_client", return_value=cm):
            await service.generate("prompt", model="usage:enrichissement", format="json")
        assert client.post.call_args.kwargs["json"]["model"] == "usage:enrichissement"
        assert intentions.modele_repondu("usage:enrichissement") == "ministral-3:14b"
        # Un nom demandé reste celui qu'on écrit, quoi que la réponse précédente ait laissé.
        assert intentions.modele_repondu("llama3.1:latest") == "llama3.1:latest"

    @pytest.mark.asyncio
    async def test_generate_vers_ollama_direct_envoie_le_defaut(self, reglages):
        client, cm = _client({"response": "ok", "model": "llama3.1:latest"})
        service = OllamaService(base_url=DIRECT)
        with patch.object(service, "_get_client", return_value=cm):
            await service.generate("prompt", model="usage:enrichissement")
        assert client.post.call_args.kwargs["json"]["model"] == "llama3.1:latest"


class TestCandidats:
    @pytest.mark.asyncio
    async def test_l_intention_est_le_seul_candidat(self, reglages):
        reglages["usage_models"] = '{"enrichissement": "usage:enrichissement"}'
        installes = [{"name": "ministral-3:14b", "size": 9}, {"name": "llama3.1:latest", "size": 5},
                     {"name": "qwen3-embedding:8b", "size": 4}]
        with patch.object(OllamaService, "list_models_detailed", new=AsyncMock(return_value=installes)):
            candidats = await runtime_config.model_candidates("enrichissement")
        # Pas de repli « même famille » : un autre modèle chargé d'ici évincerait celui de la passerelle.
        assert candidats == ["usage:enrichissement"]

    def test_model_for_rend_l_alias(self, reglages):
        reglages["usage_models"] = '{"enrichissement": "usage:enrichissement"}'
        assert runtime_config.model_for("enrichissement") == "usage:enrichissement"
        assert runtime_config.model_for("rapport") == "llama3.1:latest"


class TestFiche:
    @pytest.mark.asyncio
    async def test_la_fiche_porte_le_modele_qui_a_repondu(self, reglages):
        doc = Document(id=uuid.uuid4(), nom="facture.pdf", extension="pdf", chemin="/x/facture.pdf",
                       hash_sha256="h", texte_extrait="texte")
        async def generer(prompt, model=None, **_):
            intentions.noter_reponse("ministral-3:14b")
            return '{"categorie": "facture", "tags": []}'

        ollama = MagicMock()
        ollama.generate = AsyncMock(side_effect=generer)
        service = ExtractionService(MagicMock(), ollama, MagicMock())
        data, modele = await service._interroger_candidats(doc, "prompt", ["usage:enrichissement"], False)
        assert data["categorie"] == "facture"
        assert modele == "ministral-3:14b"


class TestReglage:
    @pytest.mark.asyncio
    async def test_intention_publiee_acceptee(self, reglages):
        with patch("services.intentions.publiees", new=AsyncMock(return_value=["chat", "enrichissement"])):
            await _valider_intentions({"usage_models": '{"enrichissement": "usage:enrichissement"}'})

    @pytest.mark.asyncio
    async def test_le_plan_de_classement_se_confie_a_l_intention_plan(self, reglages):
        # L'usage s'appelle `classement_plan` ici et `plan` chez l'AIGUILLEUR : c'est l'intention qui compte.
        with patch("services.intentions.publiees", new=AsyncMock(return_value=["enrichissement", "plan"])):
            await _valider_intentions({"usage_models": '{"classement_plan": "usage:plan"}'})
        reglages["usage_models"] = '{"classement_plan": "usage:plan"}'
        assert runtime_config.model_for("classement_plan") == "usage:plan"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("tableau, morceau", [
        ('{"embeddings": "usage:embeddings"}', "modèle nommé"),
        ('{"vision": "usage:vision"}', "modèle nommé"),
        ('{"enrichissement": "usage:inconnue"}', "ne connaît pas"),
    ])
    async def test_refus(self, reglages, tableau, morceau):
        with patch("services.intentions.publiees",
                   new=AsyncMock(return_value=["chat", "embeddings", "enrichissement", "vision"])):
            with pytest.raises(HTTPException) as refus:
                await _valider_intentions({"usage_models": tableau})
        assert refus.value.status_code == 422
        assert morceau in refus.value.detail

    @pytest.mark.asyncio
    async def test_refus_sans_passerelle(self, reglages):
        reglages["ollama_url"] = DIRECT
        with patch("services.intentions.publiees", new=AsyncMock(return_value=["enrichissement"])):
            with pytest.raises(HTTPException) as refus:
                await _valider_intentions({"usage_models": '{"enrichissement": "usage:enrichissement"}'})
        assert "passerelle" in refus.value.detail

    @pytest.mark.asyncio
    async def test_passerelle_muette_ne_bloque_pas_le_reglage(self, reglages):
        with patch("services.intentions.publiees", new=AsyncMock(return_value=None)):
            await _valider_intentions({"usage_models": '{"enrichissement": "usage:enrichissement"}'})

    @pytest.mark.asyncio
    async def test_le_modele_par_defaut_reste_un_nom(self, reglages):
        with pytest.raises(HTTPException) as refus:
            await _valider_intentions({"default_model": "usage:enrichissement"})
        assert refus.value.status_code == 422


class TestDiagnostic:
    def test_un_usage_confie_n_est_pas_un_modele_absent(self):
        from services import diagnostic_ia
        faits = {"modeles": [{
            "nom": "ministral-3:14b", "taille_go": 9.1, "parametres": "", "quantisation": "Q4_K_M",
            "architecture": "x", "moe": False, "experts": 0, "experts_actifs": 0, "contexte_max": 262144,
            "capacites": ["completion"], "projecteur": False, "template_ok": True, "analyse_complete": True,
        }]}
        constats = diagnostic_ia.analyser(faits, {"enrichissement": "usage:enrichissement"}, 16)
        assert not any("usage:enrichissement" in str(c) for c in constats)
