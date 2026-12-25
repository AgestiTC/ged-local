"""
Router RAG pour les applis — /api/rag (plan docs/plan-rag-applis.md, D1 à D4)
=============================================================================
Une autre appli locale (NetSight MATO en premier) interroge la GED avec un jeton `mato_…` en lecture :

  POST /rag/passages   → {question, nb, taille} → les passages pertinents de SON périmètre (aucune génération)
  POST /rag/question   → {question, nb, taille} → une réponse courte, ancrée et sourcée, rédigée par l'IA LOCALE
                         (usage « rag_applis », jamais GECO) à partir de ces mêmes extraits

Le périmètre (sources, partages, catégories cochés pour le jeton dans Paramètres) est appliqué dans la
recherche puis revérifié ici avant tout envoi ; un jeton sans périmètre est refusé (403 `perimetre_vide`).
Une personne connectée peut appeler les mêmes routes : son périmètre est le filtre d'accès par dossier.
Chaque question est journalisée (origine `rag_applis`, auteur `jeton:<nom>`), jamais de flux : du JSON.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from services import journal_questions, rag_extraits, rag_perimetre, rag_reponse
from services.erreurs_metier import ErreurMetier, ServiceAmont

log = get_logger(__name__)
router = APIRouter()

NB_MAX = 10
TAILLE_MAX = 3000


class PassagesIn(BaseModel):
    question: str = Field(min_length=3, max_length=rag_extraits.QUESTION_MAX)
    nb: int = Field(default=5, ge=1, le=NB_MAX, description="documents au plus")
    taille: int = Field(default=1500, ge=200, le=TAILLE_MAX, description="caractères par extrait, au plus")


def _passage(e: dict) -> dict:
    from services.file_access import chemin_affichage

    return {"document_id": e.get("id"), "nom": e.get("nom"), "extension": e.get("extension"),
            "chemin": chemin_affichage(e.get("chemin") or ""), "categorie": e.get("categorie"),
            "extrait": e["extrait"], "score": e.get("score"), "pertinence": e.get("pertinence"),
            "chunks": e.get("passages") or []}


@router.post("/rag/passages")
async def passages(body: PassagesIn, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """Les passages de la GED qui répondent à la question, dans le périmètre de l'appelant. L'appli génère."""
    perimetre = await rag_perimetre.effectif(request, db)
    t0 = time.monotonic()
    # Seconde barrière dans _extraits_du_perimetre : rien ne sort d'un lieu ou d'une catégorie non cochés.
    trouves, nb_candidats = await _extraits_du_perimetre(body.question, body.nb, body.taille, perimetre)
    duree = int((time.monotonic() - t0) * 1000)
    qid = await journal_questions.ouvrir(
        origine="rag_applis", auteur=journal_questions.auteur_de(request), question=body.question,
        reglages={"route": "passages", "nb": body.nb, "taille": body.taille,
                  "perimetre": perimetre.fiche()["resume"] if perimetre is not None else None},
        sources=[{"id": e.get("id"), "nom": e.get("nom"), "passages": e.get("passages") or []} for e in trouves],
        reponse="", statut="ok", duree_ms=duree)
    log.info("RAG applis — passages", auteur=journal_questions.auteur_de(request), nb_candidats=nb_candidats,
             nb_extraits=len(trouves), duree_ms=duree)
    return {"question": body.question, "passages": [_passage(e) for e in trouves],
            "perimetre": perimetre.fiche() if perimetre is not None else None, "journal_id": qid}


@router.get("/rag/perimetre")
async def perimetre(request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """Ce que l'appelant peut lire : le périmètre de son jeton (même vide, pour qu'il l'affiche), ou « session »."""
    jeton = getattr(request.state, "jeton", None)
    if jeton is None:
        return {"mode": "session", **rag_perimetre.Perimetre().fiche(), "vide": False, "nb_documents": None,
                "note": "Personne connectée : ce que le filtre d'accès par dossier vous ouvre."}
    p = await rag_perimetre.charger(db, jeton.id)
    return {"mode": "jeton", "jeton": jeton.nom, **p.fiche(), "nb_documents": await rag_perimetre.compter(db, p)}


class QuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=rag_extraits.QUESTION_MAX)
    nb: int = Field(default=5, ge=1, le=8, description="documents au plus (le contexte du modèle est borné)")
    taille: int = Field(default=1500, ge=200, le=TAILLE_MAX, description="caractères par extrait, au plus")


async def _extraits_du_perimetre(question: str, nb: int, taille: int, perimetre) -> tuple[list[dict], int]:
    """Les extraits qui répondent, bornés au périmètre (recherche filtrée PUIS seconde barrière)."""
    candidats = await rag_extraits.rechercher_pertinents(question, nb, perimetre=perimetre)
    if perimetre is not None:
        candidats = [c for c in candidats if perimetre.admet(c.get("chemin"), c.get("categorie"))]
    trouves = await rag_extraits.extraits(question, candidats, nb, taille)
    return trouves, len(candidats)


def _source(e: dict) -> dict:
    from services.file_access import chemin_affichage

    return {"document_id": e.get("id"), "nom": e.get("nom"), "extension": e.get("extension"),
            "chemin": chemin_affichage(e.get("chemin") or ""), "chunks": e.get("passages") or []}


@router.post("/rag/question")
async def question(body: QuestionIn, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Réponse ancrée : les extraits du périmètre de l'appelant, puis l'IA locale rédige en citant ses sources —
    ou dit que les documents ne répondent pas. Sans extrait, aucun appel à l'IA. GECO n'est jamais sollicitée.
    """
    perimetre = await rag_perimetre.effectif(request, db)
    auteur = journal_questions.auteur_de(request)
    t0 = time.monotonic()
    trouves, nb_candidats = await _extraits_du_perimetre(body.question, body.nb, body.taille, perimetre)
    reglages = {"route": "question", "nb": body.nb, "taille": body.taille,
                "perimetre": perimetre.fiche()["resume"] if perimetre is not None else None}
    sources = [{"id": e.get("id"), "nom": e.get("nom"), "passages": e.get("passages") or []} for e in trouves]
    try:
        rendu = await rag_reponse.repondre(body.question, trouves)
    except Exception as exc:  # noqa: BLE001 — l'échec de l'IA est journalisé, puis rendu en 502 à l'appli
        duree = int((time.monotonic() - t0) * 1000)
        await journal_questions.ouvrir(origine="rag_applis", auteur=auteur, question=body.question,
                                       reglages=reglages, sources=sources, prompts_cles=(rag_reponse.CLE_PROMPT,),
                                       reponse=f"[erreur IA] {exc}", statut="erreur", duree_ms=duree)
        log.warning("RAG applis — réponse impossible", auteur=auteur, erreur=str(exc)[:200])
        if isinstance(exc, ErreurMetier):   # Conflit (GECO réglé par erreur) : tel quel, 409
            raise
        raise ServiceAmont("L'IA locale n'a pas pu répondre ; les passages restent disponibles "
                           "(POST /api/rag/passages).") from exc
    duree = int((time.monotonic() - t0) * 1000)
    qid = await journal_questions.ouvrir(
        origine="rag_applis", auteur=auteur, question=body.question, reglages=reglages, sources=sources,
        modele=rendu["modele"], prompts_cles=(rag_reponse.CLE_PROMPT,) if rendu["ancree"] else (),
        reponse=rendu["reponse"], statut="ok", duree_ms=duree)
    log.info("RAG applis — question", auteur=auteur, nb_candidats=nb_candidats, nb_extraits=len(trouves),
             ancree=rendu["ancree"], duree_ms=duree)
    return {"question": body.question, "reponse": rendu["reponse"], "ancree": rendu["ancree"],
            "sources": [_source(e) for e in trouves], "modele": rendu["modele"],
            "perimetre": perimetre.fiche() if perimetre is not None else None, "journal_id": qid}
