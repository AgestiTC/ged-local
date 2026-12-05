"""
Le classement apprend des retours 👍/👎 (plan prompts + RAG, étape B4). Questions et documents FICTIFS.

Le plan : pour une nouvelle question, les documents jugés pertinents pour des questions PROCHES montent,
ceux jugés hors sujet descendent ; effet borné, réversible, éteint tant que B0 n'a pas montré de gain.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from models.rag_question import RagQuestion
from models.rag_retour import RagRetour
from services import apprentissage_rag as ap

DOC_A = "11111111-1111-1111-1111-111111111111"
DOC_B = "22222222-2222-2222-2222-222222222222"
DOC_C = "33333333-3333-3333-3333-333333333333"

V_LICENCE = [1.0, 0.0, 0.0]          # « licence d'athlétisme de Léa »
V_PROCHE = [0.95, 0.31, 0.0]         # même question, autrement dite (cosinus ≈ 0,95)
V_LOIN = [0.0, 1.0, 0.0]             # rien à voir


@pytest.fixture
def allume():
    ap.FORCER = True
    yield
    ap.FORCER = None


@pytest.fixture
def base(test_engine):
    fabrique = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    with patch("database.AsyncSessionLocal", fabrique):
        yield fabrique


async def _jugee(db, sources: dict, vecteur=V_LICENCE, modele="emb-fictif", question="licence fictive") -> str:
    q = RagQuestion(origine="chat", auteur="api", question=question, statut="ok", reponse="r",
                    sources=[{"id": d, "nom": f"{d[:4]}.pdf", "passages": []} for d in sources])
    db.add(q)
    await db.flush()
    db.add(RagRetour(question_id=q.id, sources=sources, embedding_question=vecteur, modele_embedding=modele))
    await db.commit()
    return str(q.id)


# ─── Calculs ────────────────────────────────────────────────────────────────────────────────────

class TestCalculs:
    def test_cosinus(self):
        assert ap.cosinus(V_LICENCE, V_LICENCE) == pytest.approx(1.0)
        assert ap.cosinus(V_LICENCE, V_LOIN) == 0.0
        assert ap.cosinus([], V_LICENCE) == 0.0 and ap.cosinus([0, 0], [1, 0]) == 0.0

    def test_seule_une_question_proche_vote(self):
        retours = [{"vecteur": V_LICENCE, "sources": {DOC_A: "pertinent", DOC_B: "hors_sujet"}},
                   {"vecteur": V_LOIN, "sources": {DOC_C: "pertinent"}}]
        v = ap.votes(V_PROCHE, retours)
        assert v[DOC_A] > 0 > v[DOC_B] and DOC_C not in v

    def test_l_effet_est_borne(self):
        assert ap.facteur(50) < 1 + ap.BORNE + 1e-9 and ap.facteur(-50) > 1 - ap.BORNE - 1e-9
        assert ap.facteur(0) == 1.0

    def test_ajuster_reordonne_sans_retirer(self):
        cands = [("a", 0.80), ("b", 0.79), ("c", 0.10)]
        sortie, n = ap.ajuster(cands, {"a": -1.0, "b": 1.0}, cle=lambda t: t[0], score=lambda t: t[1],
                               avec_score=lambda t, s: (t[0], s))
        assert [t[0] for t in sortie] == ["b", "a", "c"] and n == 2
        assert len(sortie) == 3   # un document jugé hors sujet n'est jamais retiré

    def test_sans_vote_rien_ne_bouge(self):
        cands = [("a", 0.5), ("b", 0.9)]
        assert ap.ajuster(cands, {}, cle=lambda t: t[0], score=lambda t: t[1], avec_score=lambda t, s: t) == (cands, 0)


# ─── Réglage ────────────────────────────────────────────────────────────────────────────────────

class TestReglage:
    def test_eteint_par_defaut(self):
        assert ap.actif() is False

    @pytest.mark.asyncio
    async def test_eteint_aucune_lecture_ni_embedding(self):
        with patch("services.search_service.embed_query", AsyncMock()) as emb:
            assert await ap.votes_pour("question fictive", db=None) == {}
        emb.assert_not_awaited()


# ─── Dans la recherche de la GED ────────────────────────────────────────────────────────────────

def _doc(did):
    return SimpleNamespace(id=did, nom=f"{did[:4]}.pdf")


async def _chercher(db, q="licence athlétisme Léa"):
    from services import search_service as recherche
    hyb = recherche.Hybride(candidats=[(_doc(DOC_B), None, 0.80), (_doc(DOC_A), None, 0.78), (_doc(DOC_C), None, 0.5)],
                            cos_abs={DOC_A: 0.9, DOC_B: 0.9, DOC_C: 0.9}, ids_texte={DOC_A, DOC_B, DOC_C})
    with (patch.object(recherche, "recherche_hybride", AsyncMock(return_value=hyb)),
          patch.object(recherche, "embed_query", AsyncMock(return_value=V_PROCHE)),
          patch("services.runtime_config.usage_model", lambda u: "emb-fictif"),
          patch.object(recherche, "_doc_resultat", lambda d, m, s: {"id": str(d.id), "score": round(s, 4)})):
        return await recherche.rechercher(q=q, type="hybrid", limit=20, offset=0, categorie=None, extension=None,
                                      inclure_non_pertinents=False, db=db)


class TestRecherche:
    @pytest.mark.asyncio
    async def test_un_document_juge_pertinent_monte_un_hors_sujet_descend(self, db_session, allume):
        await _jugee(db_session, {DOC_A: "pertinent", DOC_B: "hors_sujet"})
        rep = await _chercher(db_session)
        assert [r["id"] for r in rep["resultats"]] == [DOC_A, DOC_B, DOC_C]
        assert rep["apprentissage"] == 2
        assert all(r["pertinent"] for r in rep["resultats"])   # le gate n'est pas touché

    @pytest.mark.asyncio
    async def test_eteint_l_ordre_reste_celui_de_la_recherche(self, db_session):
        await _jugee(db_session, {DOC_A: "pertinent", DOC_B: "hors_sujet"})
        rep = await _chercher(db_session)
        assert [r["id"] for r in rep["resultats"]] == [DOC_B, DOC_A, DOC_C] and rep["apprentissage"] == 0

    @pytest.mark.asyncio
    async def test_un_vecteur_d_un_autre_modele_ne_compte_pas(self, db_session, allume):
        await _jugee(db_session, {DOC_A: "pertinent", DOC_B: "hors_sujet"}, modele="ancien-modele")
        rep = await _chercher(db_session)
        assert [r["id"] for r in rep["resultats"]] == [DOC_B, DOC_A, DOC_C]

    @pytest.mark.asyncio
    async def test_reversible_effacer_le_retour_annule_l_effet(self, db_session, allume):
        qid = await _jugee(db_session, {DOC_A: "pertinent", DOC_B: "hors_sujet"})
        await db_session.delete(await db_session.get(RagRetour, uuid.UUID(qid)))
        await db_session.commit()
        rep = await _chercher(db_session)
        assert [r["id"] for r in rep["resultats"]] == [DOC_B, DOC_A, DOC_C]


# ─── Vecteurs des questions jugées ──────────────────────────────────────────────────────────────

class TestVecteurs:
    @pytest.mark.asyncio
    async def test_le_worker_calcule_les_vecteurs_manquants_seulement_s_il_y_a_des_sources(self, base):
        async with base() as db:
            await _jugee(db, {DOC_A: "pertinent"}, vecteur=None, modele=None, question="avec sources")
            q = RagQuestion(origine="chat", auteur="api", question="pouce seul", statut="ok", reponse="r", sources=[])
            db.add(q)
            await db.flush()
            db.add(RagRetour(question_id=q.id, avis="utile", sources={}))
            await db.commit()
        with (patch("services.ollama_service.OllamaService.embed", AsyncMock(return_value=[0.5] * 2000)) as emb,
              patch("services.runtime_config.usage_model", lambda u: "emb-fictif")):
            assert await ap.completer_vecteurs() == 1
            assert await ap.completer_vecteurs() == 0   # rien à refaire
        assert emb.await_args.args[0] == "avec sources"
        async with base() as db:
            r = (await db.execute(select(RagRetour).where(RagRetour.embedding_question.isnot(None)))).scalar_one()
            assert len(r.embedding_question) == ap.DIMENSIONS and r.modele_embedding == "emb-fictif"

    @pytest.mark.asyncio
    async def test_ollama_absent_ne_casse_rien(self, base):
        async with base() as db:
            await _jugee(db, {DOC_A: "pertinent"}, vecteur=None, modele=None)
        with patch("services.ollama_service.OllamaService.embed", AsyncMock(side_effect=RuntimeError("panne"))):
            assert await ap.completer_vecteurs() == 0

    @pytest.mark.asyncio
    async def test_juger_une_source_lance_le_calcul_en_tache_de_fond(self, client, db_session):
        q = RagQuestion(origine="chat", auteur="api", question="q fictive", statut="ok", reponse="r",
                        sources=[{"id": DOC_A, "nom": "a.pdf", "passages": []}])
        db_session.add(q)
        await db_session.commit()
        with patch.object(ap, "completer_vecteurs", AsyncMock(return_value=1)) as calc:
            r = await client.put(f"/api/journal-questions/{q.id}/retour", json={"sources": {DOC_A: "pertinent"}})
            assert r.status_code == 200
            calc.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_un_pouce_seul_ne_lance_rien(self, client, db_session):
        q = RagQuestion(origine="chat", auteur="api", question="q fictive", statut="ok", reponse="r", sources=[])
        db_session.add(q)
        await db_session.commit()
        with patch.object(ap, "completer_vecteurs", AsyncMock(return_value=0)) as calc:
            assert (await client.put(f"/api/journal-questions/{q.id}/retour", json={"avis": "utile"})).status_code == 200
        calc.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_le_journal_donne_le_bilan_de_l_apprentissage(self, client, db_session):
        await _jugee(db_session, {DOC_A: "pertinent"})
        corps = (await client.get("/api/journal-questions?tous=true")).json()
        assert corps["apprentissage"] == {"actif": False, "questions_jugees": 1, "vectorisees": 1}
        assert corps["fiches"] == {"actif": True, "nombre": 0}
