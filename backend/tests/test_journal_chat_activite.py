"""
Journal d'activité du chat — UNE ligne par message, SANS contenu (décision de Thomas, 24/11/2026).
Questions, réponses, modèles et auteurs FICTIFS.

Ce qu'on vérifie : chaque message envoyé au chat (bulle de chat, IA Internet, diagnostic IA : la même
route) laisse une ligne `chat` dans `audit_events`, quel que soit le mode GED et l'issue (réponse,
erreur, interruption) ; ni la question ni la réponse n'y figurent ; un journal en panne ne casse pas
le chat.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from models.audit import AuditEvent
from routers import generate
from services import audit, journal_questions

QUESTION = "Question secrète fictive sur le dossier Exemple ?"
REPONSE = ["Réponse ", "confidentielle fictive."]


class _OllamaFactice:
    async def chat_stream(self, messages, model=None, think=False):
        for morceau in REPONSE:
            yield morceau


class _OllamaEnPanne:
    async def chat_stream(self, messages, model=None, think=False):
        raise ConnectionError("Ollama fictif injoignable")
        yield ""  # fait de la méthode un générateur asynchrone


@pytest.fixture
def chat_isole():
    """Chat sans GED ni Ollama réels ; journal des questions (B2) neutralisé : on ne regarde que l'audit."""
    async def _resoudre(demande=None, usage="rapport"):
        from services.modeles_externes import ModeleResolu
        return ModeleResolu(demande or "modele-fictif")
    with patch("routers.generate._resoudre_complet", new=AsyncMock(side_effect=_resoudre)), \
         patch("routers.generate._contexte_ged", new=AsyncMock(return_value=generate._AUCUN_CONTEXTE)), \
         patch("services.reponses_validees.trouver_isole", new=AsyncMock(return_value=None)), \
         patch.object(journal_questions, "ouvrir", AsyncMock(return_value="22222222-2222-2222-2222-222222222222")), \
         patch.object(journal_questions, "clore", AsyncMock()), \
         patch("routers.generate.OllamaService", _OllamaFactice):
        yield


@pytest.fixture
def emis():
    """Remplace `audit.emit` : enregistre les appels sans toucher la base."""
    appels: list[SimpleNamespace] = []

    async def _emit(action, statut, **kw):
        appels.append(SimpleNamespace(action=action, statut=statut, **kw))
    with patch.object(audit, "emit", _emit):
        yield appels


def _chat(client, question=QUESTION, **extra):
    return client.post("/api/generate/chat", json={"messages": [{"role": "user", "content": question}], **extra})


def _sans_contenu(appel) -> None:
    tout = repr(vars(appel))
    assert "secrète" not in tout and "Exemple" not in tout and "confidentielle" not in tout


class TestUneLigneParMessage:
    @pytest.mark.asyncio
    async def test_message_trace_sans_contenu(self, client, chat_isole, emis):
        r = await _chat(client, ged_mode="auto")
        assert r.status_code == 200 and r.text == "".join(REPONSE)
        [a] = emis
        assert a.action == "chat" and a.statut == "success" and a.cible == "modele-fictif"
        assert a.detail["nb_chars_question"] == len(QUESTION)
        assert a.detail["nb_chars_reponse"] == len("".join(REPONSE))
        assert a.detail["ged_mode"] == "auto" and a.detail["geco"] is False and a.detail["nb_messages"] == 1
        assert a.duree_ms is not None and a.duree_ms >= 0
        _sans_contenu(a)

    @pytest.mark.asyncio
    async def test_mode_jamais_trace_aussi(self, client, chat_isole, emis):
        """Le journal des questions (B2) ignore « Jamais » ; le journal d'activité, lui, voit chaque message."""
        r = await _chat(client, ged_mode="jamais")
        assert r.status_code == 200
        [a] = emis
        assert a.action == "chat" and a.detail["ged_mode"] == "jamais" and a.detail["question_id"] is None
        _sans_contenu(a)

    @pytest.mark.asyncio
    async def test_conversation_longue_une_seule_ligne(self, client, chat_isole, emis):
        r = await client.post("/api/generate/chat", json={"ged_mode": "jamais", "messages": [
            {"role": "user", "content": "Premier message fictif"},
            {"role": "assistant", "content": "Première réponse fictive"},
            {"role": "user", "content": QUESTION}]})
        assert r.status_code == 200
        [a] = emis                                  # l'historique renvoyé n'est pas recompté
        assert a.detail["nb_messages"] == 3 and a.detail["nb_chars_question"] == len(QUESTION)
        assert "Premier message" not in repr(vars(a))

    @pytest.mark.asyncio
    async def test_ia_injoignable_trace_en_erreur(self, client, chat_isole, emis):
        with patch("routers.generate.OllamaService", _OllamaEnPanne):
            r = await _chat(client, ged_mode="jamais")
        assert r.status_code == 200 and "IA injoignable" in r.text
        [a] = emis
        assert a.statut == "error"

    @pytest.mark.asyncio
    async def test_reponse_interrompue_tracee(self, chat_isole, emis):
        corps = generate.ChatRequest(messages=[{"role": "user", "content": QUESTION}], ged_mode="jamais")
        rep = await generate.chat(corps, SimpleNamespace(state=SimpleNamespace()))
        flux = rep.body_iterator
        assert await flux.__anext__() == REPONSE[0]
        await flux.aclose()                         # le navigateur coupe (bouton Arrêter)
        [a] = emis
        assert a.statut == "cancelled" and a.detail["nb_chars_reponse"] == len(REPONSE[0])

    @pytest.mark.asyncio
    async def test_auteur_lu_dans_le_contexte_de_la_requete(self, chat_isole, emis):
        """L'auteur est capté à la requête : le flux, consommé ailleurs, garde le bon nom."""
        audit.definir_auteur("alice-fictive")
        try:
            corps = generate.ChatRequest(messages=[{"role": "user", "content": QUESTION}], ged_mode="jamais")
            rep = await generate.chat(corps, SimpleNamespace(state=SimpleNamespace()))
        finally:
            audit.definir_auteur(None)
        async for _ in rep.body_iterator:          # consommé APRÈS la remise à zéro du contexte
            pass
        [a] = emis
        assert a.auteur == "alice-fictive"


class TestEnBase:
    @pytest.mark.asyncio
    async def test_ligne_ecrite_dans_audit_events(self, client, chat_isole, test_engine):
        fabrique = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
        with patch("services.audit.AsyncSessionLocal", fabrique):
            r = await _chat(client, ged_mode="jamais")
        assert r.status_code == 200
        async with fabrique() as db:
            [ev] = (await db.execute(select(AuditEvent).where(AuditEvent.action == "chat"))).scalars().all()
        assert ev.statut == "success" and ev.cible == "modele-fictif"
        assert "secrète" not in (ev.message or "") and "confidentielle" not in (ev.message or "")
        assert "secrète" not in repr(ev.detail) and "confidentielle" not in repr(ev.detail)

    @pytest.mark.asyncio
    async def test_journal_en_panne_le_chat_repond(self, client, chat_isole):
        with patch("services.audit.AsyncSessionLocal", MagicMock(side_effect=RuntimeError("base fictive en panne"))):
            r = await _chat(client, ged_mode="jamais")
        assert r.status_code == 200 and r.text == "".join(REPONSE)
