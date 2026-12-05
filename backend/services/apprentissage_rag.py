"""
Le classement apprend des retours 👍/👎 (plan prompts + RAG, étape B4)
=====================================================================
Sur une réponse de l'IA, l'utilisateur peut dire de chaque document fourni s'il était **pertinent**
ou **hors sujet** (B3, `rag_retours.sources`). Pour une nouvelle question, on retrouve les questions
déjà jugées qui lui sont **proches** (cosinus des vecteurs ≥ `SEUIL`), et :

  - un document jugé pertinent pour elles **monte** ;
  - un document jugé hors sujet **descend**.

Effet **borné** : le score est multiplié au plus par 1 ± `BORNE` (un retour ne fait jamais disparaître
un document, et ne change pas le gate de pertinence). **Réversible** : rien n'est écrit sur les
documents, l'ajustement est recalculé à chaque recherche ; effacer une question ou son retour l'annule.
**Éteint par défaut** (`rag_apprentissage`) : le plan ne le garde que si la mesure B0 montre un gain
(`python -m outils.mesure_rag_processus jeu.json --apprentissage`).

Vecteur d'une question jugée : calculé en tâche de fond après le retour, et repris par le worker
(`completer_vecteurs`) pour ceux qui manquent ou dont le modèle d'embeddings a changé. On garde le
préfixe 1024-d (Matryoshka, comme `embedding_small`) : assez pour comparer deux questions.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Sequence

from logger import get_logger

log = get_logger(__name__)

SEUIL = 0.80          # cosinus minimal entre deux questions pour que le retour compte
BORNE = 0.30          # ajustement maximal du score : × 0,7 à × 1,3
DIMENSIONS = 1024     # préfixe gardé du vecteur de la question
RETOURS_LUS = 2000    # retours examinés au plus par recherche (les plus récents)
LOT_VECTEURS = 20     # vecteurs calculés au plus par passage du worker

#: Forçage pour la mesure B0 (None = suivre le réglage `rag_apprentissage`).
FORCER: bool | None = None


def actif() -> bool:
    if FORCER is not None:
        return FORCER
    from services import runtime_config
    return (runtime_config.effective("rag_apprentissage") or "0").strip().lower() in ("1", "true", "oui", "on")


# ─── Calculs purs ────────────────────────────────────────────────────────────────────────────────

def cosinus(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosinus sur le préfixe commun (vecteurs non normalisés). 0 si l'un est nul. Fonction pure."""
    n = min(len(a), len(b))
    if n == 0:
        return 0.0
    pa, pb = a[:n], b[:n]
    na = math.sqrt(sum(x * x for x in pa))
    nb = math.sqrt(sum(x * x for x in pb))
    if na == 0 or nb == 0:
        return 0.0
    return sum(x * y for x, y in zip(pa, pb)) / (na * nb)


def votes(vecteur: Sequence[float], retours: list[dict], seuil: float = SEUIL) -> dict[str, float]:
    """
    `retours` : `[{"vecteur": [...], "sources": {id document: pertinent|hors_sujet}}]`. Chaque question
    proche vote pour ses documents, pondérée par sa proximité ramenée entre 0 (au seuil) et 1
    (identique). Renvoie {id document: somme des votes} (positif = pertinent). Fonction pure.
    """
    total: dict[str, float] = {}
    for r in retours:
        c = cosinus(vecteur, r.get("vecteur") or [])
        if c < seuil:
            continue
        poids = (c - seuil) / (1 - seuil) if seuil < 1 else 1.0
        poids = max(poids, 0.05)   # au seuil pile, le retour compte encore un peu
        for doc_id, jugement in (r.get("sources") or {}).items():
            signe = 1.0 if jugement == "pertinent" else -1.0 if jugement == "hors_sujet" else 0.0
            if signe:
                total[doc_id] = total.get(doc_id, 0.0) + signe * poids
    return {d: v for d, v in total.items() if v}


def facteur(vote: float, borne: float = BORNE) -> float:
    """Multiplicateur du score : 1 + borne × tanh(vote), donc dans ]1 - borne, 1 + borne[. Pure."""
    return 1.0 + borne * math.tanh(vote)


def ajuster(candidats: list, votes_docs: dict[str, float], *, cle: Callable[[Any], str],
            score: Callable[[Any], float], avec_score: Callable[[Any, float], Any]) -> tuple[list, int]:
    """
    Réordonne `candidats` selon le score ajusté (tri stable : à score égal, l'ordre d'origine).
    `cle`/`score`/`avec_score` lisent et réécrivent un candidat, quelle que soit sa forme (tuple de la
    recherche, dict du mode Question). Renvoie (candidats, nombre de documents ajustés). Pure.
    """
    if not votes_docs:
        return candidats, 0
    ajustes = 0
    sortie = []
    for c in candidats:
        v = votes_docs.get(cle(c))
        if v:
            ajustes += 1
            c = avec_score(c, score(c) * facteur(v))
        sortie.append(c)
    return sorted(sortie, key=lambda c: -score(c)), ajustes


# ─── Base ───────────────────────────────────────────────────────────────────────────────────────

def _modele() -> str:
    from services import runtime_config
    return runtime_config.usage_model("embeddings") or ""


async def _retours_vectorises(db) -> list[dict]:
    from sqlalchemy import select

    from models.rag_retour import RagRetour
    lignes = (await db.execute(
        select(RagRetour.embedding_question, RagRetour.sources)
        .where(RagRetour.embedding_question.isnot(None), RagRetour.modele_embedding == _modele())
        .order_by(RagRetour.updated_at.desc())
        .limit(RETOURS_LUS)
    )).all()
    return [{"vecteur": v, "sources": s} for v, s in lignes if v and s]


async def votes_pour(question: str | None, db) -> dict[str, float]:
    """Votes des questions jugées proches de `question`. {} si éteint, sans retour ou sans vecteur.
    Ne lève jamais : l'apprentissage est un plus, jamais une cause d'échec de la recherche."""
    if not question or not actif():
        return {}
    try:
        retours = await _retours_vectorises(db)
        if not retours:
            return {}
        from services.search_service import embed_query   # même cache que la recherche : souvent déjà calculé
        vecteur = await embed_query(question)
        if not vecteur:
            return {}
        return votes(vecteur[:DIMENSIONS], retours)
    except Exception as exc:  # noqa: BLE001
        log.warning("Apprentissage du classement indisponible", erreur=str(exc) or type(exc).__name__)
        return {}


async def completer_vecteurs(limite: int = LOT_VECTEURS) -> int:
    """Calcule le vecteur des questions jugées qui n'en ont pas (ou d'un autre modèle). Rend le nombre
    calculé. Ne lève jamais. Appelé après un retour (tâche de fond) et par le worker."""
    from sqlalchemy import Text, cast, or_, select

    from database import AsyncSessionLocal
    from models.rag_question import RagQuestion
    from models.rag_retour import RagRetour
    from services.ollama_service import OllamaService

    modele = _modele()
    faits = 0
    try:
        async with AsyncSessionLocal() as db:
            lignes = (await db.execute(
                select(RagRetour, RagQuestion.question)
                .join(RagQuestion, RagQuestion.id == RagRetour.question_id)
                # Retours qui jugent des documents (B4) ou réponses validées avec sources = fiches (B5).
                # `sources == {}` sans fiche = 👍/👎 sans source : rien à retrouver.
                .where(or_(cast(RagRetour.sources, Text) != "{}", RagRetour.empreintes_sources.isnot(None)),
                       or_(RagRetour.embedding_question.is_(None), RagRetour.modele_embedding.is_distinct_from(modele)))
                .limit(limite)
            )).all()
            for retour, question in lignes:
                vecteur = await OllamaService().embed(question, model=modele or None, timeout=60.0)
                if not vecteur:
                    continue
                retour.embedding_question = [round(float(x), 6) for x in vecteur[:DIMENSIONS]]
                retour.modele_embedding = modele
                faits += 1
            await db.commit()
    except Exception as exc:  # noqa: BLE001
        log.warning("Vecteurs des questions jugées non calculés", erreur=str(exc) or type(exc).__name__)
    if faits:
        log.info("Vecteurs des questions jugées calculés", nombre=faits)
    return faits
