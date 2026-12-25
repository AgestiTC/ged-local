"""
`POST /api/rag/question` (plan RAG ouvert aux applis, étape 3) : réponse ancrée, IA LOCALE seulement.
Le périmètre du jeton borne les extraits ; sans extrait, aucun appel à l'IA ; GECO n'est jamais sollicitée.
"""
from unittest.mock import AsyncMock, patch

import pytest

from models.auth import JetonPerimetre
from services import prompts, rag_reponse, runtime_config
from services.erreurs_metier import Conflit
from tests.test_rag_passages import (DEDANS, DEHORS, auth_on, bearer, ck, client, jeton_direct,  # noqa: F401
                                     journal, recherche, session, source_ged)


@pytest.fixture
def ia():
    with patch("services.ollama_service.OllamaService.generate",
               AsyncMock(return_value="Selon compose.yml, le service s'appelle web.")) as g:
        yield g


@pytest.fixture
def modele_local():
    runtime_config._overrides["usage_models"] = '{"rag_applis": "local-test"}'
    yield
    runtime_config._overrides.pop("usage_models", None)


async def jeton_avec_perimetre(db):
    s = await source_ged(db)
    clair, j = await jeton_direct(db)
    db.add(JetonPerimetre(jeton_id=j.id, type="partage", valeur=f"{s.id}:docker"))
    await db.commit()
    return clair, j


class TestQuestion:
    @pytest.mark.asyncio
    async def test_sans_jeton_401(self, client, auth_on):
        r = await client.post("/api/rag/question", json={"question": "docker compose"})
        assert r.status_code == 401

    @pytest.mark.asyncio
    async def test_jeton_sans_perimetre_403(self, client, auth_on, db_session, recherche, ia, journal):
        clair, _ = await jeton_direct(db_session)
        r = await client.post("/api/rag/question", json={"question": "docker compose"}, headers=bearer(clair))
        assert r.status_code == 403 and r.json()["detail"].startswith("perimetre_vide")
        ia.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_reponse_ancree_sur_le_perimetre(self, client, auth_on, db_session, recherche, ia, journal,
                                                   modele_local):
        clair, j = await jeton_avec_perimetre(db_session)
        r = await client.post("/api/rag/question", json={"question": "comment s'appelle le service docker ?"},
                              headers=bearer(clair))
        assert r.status_code == 200, r.text
        corps = r.json()
        assert corps["ancree"] is True and corps["reponse"].startswith("Selon compose.yml")
        assert [s["document_id"] for s in corps["sources"]] == [DEDANS["id"]]      # la paie du home ne sort jamais
        assert corps["modele"] == "local-test" and corps["perimetre"]["resume"]["partage"] == 1
        # L'IA n'a reçu que l'extrait du périmètre, dans le gabarit du prompt dédié.
        demande = ia.await_args.args[0]
        assert "services: web" in demande and "Bulletin de paie" not in demande
        assert ia.await_args.kwargs["model"] == "local-test"
        kw = journal.await_args.kwargs
        assert kw["origine"] == "rag_applis" and kw["auteur"] == f"jeton:{j.nom}" and kw["statut"] == "ok"
        assert kw["modele"] == "local-test" and kw["prompts_cles"] == ("rag.applis.reponse",)
        assert kw["reglages"]["route"] == "question"

    @pytest.mark.asyncio
    async def test_sans_extrait_pas_d_appel_ia(self, client, auth_on, db_session, ia, journal):
        clair, _ = await jeton_avec_perimetre(db_session)
        with patch("services.rag_extraits.rechercher_pertinents", AsyncMock(return_value=[DEHORS])):
            r = await client.post("/api/rag/question", json={"question": "docker compose"}, headers=bearer(clair))
        assert r.status_code == 200, r.text
        corps = r.json()
        assert corps["ancree"] is False and corps["sources"] == [] and corps["modele"] is None
        assert corps["reponse"].startswith("Les documents retrouvés ne le disent pas")
        ia.assert_not_awaited()
        assert journal.await_args.kwargs["prompts_cles"] == ()

    @pytest.mark.asyncio
    async def test_ia_en_panne_502_et_journal_erreur(self, client, auth_on, db_session, recherche, journal,
                                                      modele_local):
        clair, _ = await jeton_avec_perimetre(db_session)
        with patch("services.ollama_service.OllamaService.generate", AsyncMock(side_effect=RuntimeError("down"))):
            r = await client.post("/api/rag/question", json={"question": "docker compose"}, headers=bearer(clair))
        assert r.status_code == 502
        assert "passages" in r.json()["detail"]
        kw = journal.await_args.kwargs
        assert kw["statut"] == "erreur" and kw["reponse"].startswith("[erreur IA]")

    @pytest.mark.asyncio
    async def test_geco_reglee_par_erreur_409(self, client, auth_on, db_session, recherche, ia, journal):
        clair, _ = await jeton_avec_perimetre(db_session)
        runtime_config._overrides["usage_models"] = '{"rag_applis": "geco"}'
        try:
            with patch("services.ollama_service.est_geco", return_value=True):
                r = await client.post("/api/rag/question", json={"question": "docker compose"},
                                      headers=bearer(clair))
        finally:
            runtime_config._overrides.pop("usage_models", None)
        assert r.status_code == 409, r.text
        ia.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_nb_borne_a_8(self, client, auth_on, db_session, recherche, ia, journal):
        clair, _ = await jeton_avec_perimetre(db_session)
        r = await client.post("/api/rag/question", json={"question": "docker compose", "nb": 9}, headers=bearer(clair))
        assert r.status_code == 422

    @pytest.mark.asyncio
    async def test_session_utilisateur_admise(self, client, auth_on, db_session, recherche, ia, journal,
                                              modele_local):
        cookie = await session(db_session, role="utilisateur")
        r = await client.post("/api/rag/question", json={"question": "docker compose"}, headers=ck(cookie))
        assert r.status_code == 200, r.text
        assert r.json()["perimetre"] is None and r.json()["ancree"] is True


class TestService:
    def test_prompt_declare_et_usage_connu(self):
        assert "rag_applis" in prompts.USAGES
        assert "rag.applis.reponse" in prompts.cles()
        assert "rag.applis.reponse" in prompts.CLES_CONTENU_EXTERNE
        assert runtime_config._USAGE_FAMILLE["rag_applis"] == "texte"

    @pytest.mark.asyncio
    async def test_repondre_sans_extrait_ne_touche_pas_l_ia(self, ia):
        rendu = await rag_reponse.repondre("q", [])
        assert rendu == {"reponse": rag_reponse.AUCUNE_SOURCE, "ancree": False, "modele": None}
        ia.assert_not_awaited()

    def test_modele_geco_refuse(self):
        with patch("services.ollama_service.est_geco", return_value=True), pytest.raises(Conflit):
            rag_reponse.modele_du_rag()
