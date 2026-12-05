"""
Réponses validées = fiches réponses (plan prompts + RAG, étape B5). Questions et documents FICTIFS.

Acceptation du plan : une fiche disparaît quand sa source change ; une question proche la retrouve.
Plus : 👍 ou correction seulement, sans les sources « hors sujet », jamais sans source ; réglable.
"""
import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import unquote

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from models.document import Document
from models.rag_question import RagQuestion
from models.rag_retour import RagRetour
from services import reponses_validees as rv

V = [1.0, 0.0, 0.0]
V_PROCHE = [0.98, 0.2, 0.0]      # cosinus ≈ 0,98 : la même question, autrement dite
V_VOISINE = [0.85, 0.53, 0.0]    # cosinus ≈ 0,85 : assez pour le classement (B4), pas pour une fiche


async def _doc(db, nom, h="a" * 64, statut="enriched") -> str:
    d = Document(chemin=f"/fictif/{nom}", nom=nom, extension="pdf", hash_sha256=h, statut=statut)
    db.add(d)
    await db.flush()
    return str(d.id)


async def _question(db, sources: list[str], auteur="api", reponse="Réponse de l'IA fictive.") -> RagQuestion:
    q = RagQuestion(origine="chat", auteur=auteur, question="Quel est le numéro de licence fictif de Léa ?",
                    statut="ok", reponse=reponse, sources=[{"id": s, "nom": f"doc-{i}.pdf"} for i, s in enumerate(sources)])
    db.add(q)
    await db.commit()
    return q


def _juger(client, q, corps):
    return client.put(f"/api/journal-questions/{q.id}/retour", json=corps)


# ─── Calculs ────────────────────────────────────────────────────────────────────────────────────

class TestCalculs:
    def test_valide_si_pouce_ou_correction(self):
        assert rv.est_positif("utile", None) and rv.est_positif("inutile", "La bonne réponse")
        assert not rv.est_positif("inutile", "  ") and not rv.est_positif(None, None)

    def test_sources_retenues_sans_hors_sujet_ni_doublon(self):
        src = [{"id": "a", "nom": "a.pdf"}, {"id": "b", "nom": "b.pdf"}, {"id": None, "nom": "x"}, {"id": "a"}]
        assert [s["id"] for s in rv.sources_retenues(src, {"b": "hors_sujet"})] == ["a"]

    @pytest.mark.parametrize("actuelles, attendu", [
        ({"a": ("h1", "enriched")}, "active"),
        ({"a": ("h2", "enriched")}, "perimee"),     # la source a changé
        ({"a": ("h1", "absent")}, "perimee"),       # la source n'est plus sur le disque
        ({}, "perimee"),                            # la source a été supprimée
    ])
    def test_etat(self, actuelles, attendu):
        assert rv.etat({"a": "h1"}, actuelles)[0] == attendu


# ─── Validation par le retour (B3) ──────────────────────────────────────────────────────────────

class TestValidation:
    @pytest.mark.asyncio
    async def test_un_pouce_garde_l_empreinte_des_sources_retenues(self, client, db_session):
        a, b = await _doc(db_session, "a.pdf", "a" * 64), await _doc(db_session, "b.pdf", "b" * 64)
        q = await _question(db_session, [a, b])
        with patch("services.apprentissage_rag.completer_vecteurs", AsyncMock(return_value=0)) as calc:
            assert (await _juger(client, q, {"sources": {b: "hors_sujet"}})).status_code == 200
            assert (await _juger(client, q, {"avis": "utile"})).status_code == 200
        r = await db_session.get(RagRetour, q.id)
        await db_session.refresh(r)
        assert r.empreintes_sources == {a: "a" * 64}
        calc.assert_awaited()   # vecteur de la question : pour la retrouver

    @pytest.mark.asyncio
    async def test_un_pouce_rouge_sans_correction_n_est_pas_une_fiche(self, client, db_session):
        a = await _doc(db_session, "a.pdf")
        q = await _question(db_session, [a])
        await _juger(client, q, {"avis": "utile"})
        await _juger(client, q, {"avis": "inutile"})
        r = await db_session.get(RagRetour, q.id)
        await db_session.refresh(r)
        assert r.empreintes_sources is None
        await _juger(client, q, {"correction": "Le numéro fictif est 0042."})   # corrigée : c'est une fiche
        await db_session.refresh(r)
        assert r.empreintes_sources == {a: "a" * 64}

    @pytest.mark.asyncio
    async def test_jamais_de_fiche_sans_source(self, client, db_session):
        q = await _question(db_session, [])
        with patch("services.apprentissage_rag.completer_vecteurs", AsyncMock(return_value=0)) as calc:
            await _juger(client, q, {"avis": "utile"})
        r = await db_session.get(RagRetour, q.id)
        await db_session.refresh(r)
        assert r.empreintes_sources is None
        calc.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_le_detail_dit_si_la_fiche_est_active_ou_perimee(self, client, db_session):
        a = await _doc(db_session, "a.pdf")
        q = await _question(db_session, [a])
        await _juger(client, q, {"avis": "utile"})
        assert (await client.get(f"/api/journal-questions/{q.id}")).json()["fiche"] == {"etat": "active", "raison": None}
        d = await db_session.get(Document, uuid.UUID(a))
        d.hash_sha256 = "c" * 64                     # nouvelle version du fichier
        await db_session.commit()
        fiche = (await client.get(f"/api/journal-questions/{q.id}")).json()["fiche"]
        assert fiche["etat"] == "perimee" and "changé" in fiche["raison"]


# ─── Une question proche la retrouve ; elle disparaît quand sa source change ────────────────────

@pytest.fixture
def base(test_engine):
    fabrique = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    with patch("database.AsyncSessionLocal", fabrique):
        yield fabrique


async def _fiche_en_base(db, correction=None, avis="utile") -> tuple[str, str]:
    a = await _doc(db, "licence-fictive.pdf", "a" * 64)
    q = await _question(db, [a])
    db.add(RagRetour(question_id=q.id, avis=avis, correction=correction, sources={},
                     embedding_question=V, modele_embedding="emb-fictif", empreintes_sources={a: "a" * 64}))
    await db.commit()
    return str(q.id), a


def _vecteur(v):
    return (patch("services.search_service.embed_query", AsyncMock(return_value=v)),
            patch("services.runtime_config.usage_model", lambda u: "emb-fictif"))


class TestTrouver:
    @pytest.mark.asyncio
    async def test_une_question_proche_la_retrouve(self, db_session):
        qid, a = await _fiche_en_base(db_session, correction="Le numéro fictif est 0042.")
        p1, p2 = _vecteur(V_PROCHE)
        with p1, p2:
            f = await rv.trouver("Numéro de licence de Léa ?", db_session)
        assert f["question_id"] == qid and f["reponse"] == "Le numéro fictif est 0042." and f["corrigee"]
        assert f["sources"] == [{"id": a, "nom": "doc-0.pdf"}]

    @pytest.mark.asyncio
    async def test_elle_disparait_quand_sa_source_change(self, db_session):
        _, a = await _fiche_en_base(db_session)
        d = await db_session.get(Document, uuid.UUID(a))
        d.hash_sha256 = "c" * 64
        await db_session.commit()
        p1, p2 = _vecteur(V_PROCHE)
        with p1, p2:
            assert await rv.trouver("Numéro de licence de Léa ?", db_session) is None

    @pytest.mark.asyncio
    async def test_une_question_seulement_voisine_ne_la_retrouve_pas(self, db_session):
        await _fiche_en_base(db_session)
        p1, p2 = _vecteur(V_VOISINE)
        with p1, p2:
            assert await rv.trouver("Licence de quelqu'un ?", db_session) is None

    @pytest.mark.asyncio
    async def test_coupee_par_le_reglage(self, db_session):
        await _fiche_en_base(db_session)
        p1, p2 = _vecteur(V_PROCHE)
        with p1, p2, patch("services.runtime_config.effective", lambda c: "0" if c == "rag_fiches" else ""):
            assert await rv.trouver("Numéro de licence de Léa ?", db_session) is None

    @pytest.mark.asyncio
    async def test_sans_aucune_fiche_aucun_embedding(self, db_session):
        with patch("services.search_service.embed_query", AsyncMock()) as emb:
            assert await rv.trouver("Question fictive ?", db_session) is None
        emb.assert_not_awaited()


# ─── Proposée en tête : chat et mode Question ───────────────────────────────────────────────────

FICHE = {"question_id": "33333333-3333-3333-3333-333333333333", "question": "Numéro de licence de Léa ?",
         "reponse": "Le numéro fictif est 0042.", "corrigee": True, "date": "2026-11-12T10:00:00+00:00",
         "sources": [{"id": "d1", "nom": "licence-fictive.pdf"}], "proximite": 0.97}


class TestProposee:
    @pytest.mark.asyncio
    async def test_chat_donne_la_fiche_a_l_ia_et_l_annonce(self, client, base):
        envoyes = []

        class _Ollama:
            async def chat_stream(self, messages, model=None, think=False):
                envoyes.extend(messages)
                yield "Déjà répondu."

        async def _resoudre(demande=None, usage="rapport"):
            from services.modeles_externes import ModeleResolu
            return ModeleResolu("modele-fictif")

        with (patch("routers.generate._resoudre_complet", new=AsyncMock(side_effect=_resoudre)),
              patch("routers.generate._contexte_ged", new=AsyncMock(
                  return_value=SimpleNamespace(contexte="", sources=[], documentaire=True))),
              patch("services.reponses_validees.trouver_isole", AsyncMock(return_value=FICHE)),
              patch("routers.generate.OllamaService", _Ollama)):
            r = await client.post("/api/generate/chat", json={
                "messages": [{"role": "user", "content": "Quel est le numéro de licence de Léa ?"}], "ged_mode": "toujours"})
        assert r.status_code == 200
        entete = json.loads(unquote(r.headers["X-Rag-Fiche"]))
        assert entete == {"question_id": FICHE["question_id"], "date": FICHE["date"], "corrigee": True,
                          "sources": ["licence-fictive.pdf"]}
        systeme = "\n".join(m["content"] for m in envoyes if m["role"] == "system")
        assert "réponse VALIDÉE" in systeme and "Le numéro fictif est 0042." in systeme and "12/11/2026" in systeme
        assert "Je n'ai pas trouvé ce document" not in systeme   # la fiche remplace la consigne « rien trouvé »

    @pytest.mark.asyncio
    async def test_mode_question_renvoie_la_fiche(self, client, base):
        rep = {"question": "q", "intent": {}, "reponse": "", "confiance": "Faible", "documents": [], "approchant": True}
        with (patch("services.qa_service.repondre", AsyncMock(return_value=rep)),
              patch("services.reponses_validees.trouver_isole", AsyncMock(return_value=FICHE))):
            r = await client.post("/api/assistant/question", json={"question": "Numéro de licence de Léa ?"})
        assert r.status_code == 200 and r.json()["fiche"]["reponse"] == "Le numéro fictif est 0042."
