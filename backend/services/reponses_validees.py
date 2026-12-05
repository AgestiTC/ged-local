"""
Réponses validées = connaissances (plan prompts + RAG, étape B5)
===============================================================
Une réponse de l'IA marquée 👍, ou corrigée par la personne qui a posé la question (B3), devient une
**fiche réponse** : la question, la réponse retenue (la correction si elle existe), et ses sources —
celles de la réponse, moins les documents jugés « hors sujet ». Quand une question **proche** revient
(cosinus ≥ `SEUIL`, plus strict que l'apprentissage du classement), la fiche est proposée en tête :
« déjà répondu le …, d'après … » — dans le chat (donnée à l'IA comme appui) et en mode Question.

Ce n'est PAS un cache : à la validation, on garde l'**empreinte** de chaque source
(`rag_retours.empreintes_sources`) ; la fiche n'est proposée que si toutes ses sources existent encore,
ne sont pas `absent` et ont gardé leur empreinte. Une source modifiée → la fiche disparaît d'elle-même.
Une fiche sans source n'est jamais créée (rien ne permettrait de la périmer).

Pas de table à part : une fiche est une question du journal + son retour positif. Elle est donc effacée
avec la question (conservation, effacement par l'utilisateur).

Partage entre utilisateurs (décision Q5) : oui, si l'autre a accès à toutes les sources. Matothèque n'a
pas (encore) de droits par document — `sources_accessibles` est l'endroit où les brancher.
"""
from __future__ import annotations

import uuid
from typing import Any

from logger import get_logger

log = get_logger(__name__)

SEUIL = 0.90          # cosinus minimal : une fiche ne sert que pour la même question, autrement dite
FICHES_LUES = 500     # fiches examinées au plus par question (les plus récentes)


def actif() -> bool:
    from services import runtime_config
    return (runtime_config.effective("rag_fiches") or "1").strip().lower() in ("1", "true", "oui", "on")


# ─── Calculs purs ────────────────────────────────────────────────────────────────────────────────

def est_positif(avis: str | None, correction: str | None) -> bool:
    """Une réponse validée : 👍, ou corrigée (la correction est la bonne réponse, même après un 👎)."""
    return avis == "utile" or bool((correction or "").strip())


def sources_retenues(sources_question: list | None, jugements: dict | None) -> list[dict]:
    """Sources de la fiche : celles de la réponse qui ont un identifiant, moins les « hors sujet ». Pure."""
    jugements = jugements or {}
    vus, sortie = set(), []
    for s in sources_question or []:
        did = str(s.get("id") or "")
        if did and did not in vus and jugements.get(did) != "hors_sujet":
            vus.add(did)
            sortie.append({"id": did, "nom": s.get("nom")})
    return sortie


def etat(empreintes: dict | None, actuelles: dict[str, tuple[str | None, str | None]]) -> tuple[str, str | None]:
    """
    État d'une fiche d'après les empreintes gardées et l'état ACTUEL des documents
    (`{id: (hash, statut)}`, document disparu = absent du dict). Rend ("active" | "perimee" | "aucune",
    raison). Pure.
    """
    if not empreintes:
        return "aucune", None
    for did, empreinte in empreintes.items():
        if did not in actuelles:
            return "perimee", "une source a été supprimée"
        h, statut = actuelles[did]
        if statut == "absent":
            return "perimee", "une source est absente du disque"
        if h != empreinte:
            return "perimee", "une source a changé depuis la validation"
    return "active", None


# ─── Base ───────────────────────────────────────────────────────────────────────────────────────

async def documents_actuels(db, ids: list[str]) -> dict[str, tuple[str | None, str | None]]:
    from sqlalchemy import select

    from models.document import Document
    uids = []
    for i in ids:
        try:
            uids.append(uuid.UUID(str(i)))
        except ValueError:
            continue
    if not uids:
        return {}
    lignes = (await db.execute(select(Document.id, Document.hash_sha256, Document.statut)
                               .where(Document.id.in_(uids)))).all()
    return {str(i): (h, s) for i, h, s in lignes}


async def empreintes_pour(db, sources: list[dict]) -> dict[str, str] | None:
    """Empreintes actuelles des sources retenues (à la validation). None si aucune source utilisable."""
    actuelles = await documents_actuels(db, [s["id"] for s in sources])
    empreintes = {did: h for did, (h, statut) in actuelles.items() if h and statut != "absent"}
    return empreintes or None


async def sources_accessibles(db, qui: str | None, ids: list[str]) -> bool:
    """Q5 : l'appelant a-t-il accès à toutes les sources ? Sans droits par document dans Matothèque,
    tout utilisateur connecté voit toute la GED : l'existence des documents (vérifiée par `etat`) suffit.
    À brancher ici le jour où des droits par partage existeront."""
    return True


async def etat_de(db, question, retour) -> dict:
    """État de la fiche d'une question du journal (détail du journal)."""
    if retour is None or not est_positif(retour.avis, retour.correction):
        return {"etat": "aucune", "raison": None}
    if not retour.empreintes_sources:
        return {"etat": "aucune", "raison": "aucune source utilisable"}
    e, raison = etat(retour.empreintes_sources,
                     await documents_actuels(db, list(retour.empreintes_sources)))
    return {"etat": e, "raison": raison}


async def trouver(question: str | None, db, qui: str | None = None) -> dict | None:
    """
    La fiche active la plus proche de `question`, ou None (éteint, aucune fiche, aucune assez proche,
    sources périmées, vecteur indisponible). Ne lève jamais : une fiche est un plus.
    """
    if not question or not actif():
        return None
    try:
        from sqlalchemy import or_, select

        from models.rag_question import RagQuestion
        from models.rag_retour import RagRetour
        from services import apprentissage_rag
        lignes = (await db.execute(
            select(RagQuestion, RagRetour)
            .join(RagRetour, RagRetour.question_id == RagQuestion.id)
            .where(RagRetour.empreintes_sources.isnot(None), RagRetour.embedding_question.isnot(None),
                   RagRetour.modele_embedding == apprentissage_rag._modele(),
                   or_(RagRetour.avis == "utile", RagRetour.correction.isnot(None)))
            .order_by(RagRetour.updated_at.desc())
            .limit(FICHES_LUES)
        )).all()
        if not lignes:
            return None
        from services.search_service import embed_query
        vecteur = await embed_query(question)
        if not vecteur:
            return None
        vecteur = vecteur[:apprentissage_rag.DIMENSIONS]
        proches = sorted(((apprentissage_rag.cosinus(vecteur, r.embedding_question), q, r) for q, r in lignes),
                         key=lambda t: -t[0])
        for cos, q, r in proches:
            if cos < SEUIL:
                break
            if not est_positif(r.avis, r.correction):
                continue
            ids = list(r.empreintes_sources)
            e, _ = etat(r.empreintes_sources, await documents_actuels(db, ids))
            if e != "active" or not await sources_accessibles(db, qui, ids):
                continue   # périmée : elle « disparaît », on regarde la suivante
            return _fiche(q, r, cos)
    except Exception as exc:  # noqa: BLE001
        log.warning("Fiches réponses indisponibles", erreur=str(exc) or type(exc).__name__)
    return None


async def trouver_isole(question: str | None, qui: str | None = None) -> dict | None:
    """`trouver` dans sa propre session — pour le chat et le mode Question, qui n'en ont pas. Une base
    indisponible rend None : une fiche ne doit jamais faire échouer une réponse."""
    if not question or not actif():
        return None
    try:
        from database import AsyncSessionLocal
        async with AsyncSessionLocal() as db:
            return await trouver(question, db, qui)
    except Exception as exc:  # noqa: BLE001
        log.warning("Fiches réponses indisponibles", erreur=str(exc) or type(exc).__name__)
        return None


def _fiche(q, r, cos: float) -> dict[str, Any]:
    sources = sources_retenues(q.sources, r.sources)
    return {
        "question_id": str(q.id),
        "question": q.question,
        "reponse": (r.correction or "").strip() or (q.reponse or ""),
        "corrigee": bool((r.correction or "").strip()),
        "date": (r.updated_at or q.created_at).isoformat() if (r.updated_at or q.created_at) else None,
        "sources": [s for s in sources if s["id"] in (r.empreintes_sources or {})],
        "proximite": round(cos, 3),
    }
