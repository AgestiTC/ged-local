"""
Réindexation automatique du wiki BookStack (03/12/2026)
=======================================================
Les pages du wiki sont indexées dans la GED (job `index_wiki`, catégorie « livre ») et servent aux questions
(Assistant, chat). Jusqu'ici l'indexation ne partait que par le bouton « Indexer le wiki » : une page créée ou
modifiée dans BookStack restait invisible aux questions jusqu'au clic suivant.

Désormais, une fois par nuit à `wiki_reindex_heure` (03:30 par défaut, heure de Paris — après le rattrapage de
02:00), si `wiki_reindex_actif`. Même mécanique que le rattrapage de nuit (`services/rattrapage_nuit.py`) :
verrou consultatif PostgreSQL (un seul enfilement même avec plusieurs process), fenêtre de passage, et la tâche
reste un LOT (pause IA, plage horaire). Coût faible : le handler saute les pages inchangées (empreinte) et
retire les pages disparues. Rien n'est enfilé si BookStack n'est pas configuré, ni si une indexation du wiki
attend ou tourne déjà.
"""
from __future__ import annotations

from datetime import timezone

from sqlalchemy import select

from logger import get_logger
from models.job import Job
from services import job_worker, runtime_config
from services.rattrapage_nuit import maintenant_local, passage_du

log = get_logger(__name__)

JOB = "index_wiki"


def actif() -> bool:
    return (runtime_config.effective("wiki_reindex_actif") or "true").strip().lower() not in ("false", "0", "non")


def heure_minutes() -> int | None:
    return runtime_config.lire_heure(runtime_config.effective("wiki_reindex_heure"))


async def planifier() -> str | None:
    """Enfile la réindexation du wiki si elle est due. Rend l'identifiant du job créé, ou None."""
    from sqlalchemy import text

    from database import AsyncSessionLocal, engine
    from services.bookstack_service import BookStackService

    heure = heure_minutes()
    if not actif() or heure is None or not BookStackService().configured:
        return None
    maintenant = maintenant_local()
    async with AsyncSessionLocal() as db:
        if engine.dialect.name.startswith("postgres") and not (await db.execute(
                text("SELECT pg_try_advisory_xact_lock(hashtext('wiki_reindex_auto'))"))).scalar():
            return None
        en_cours = (await db.execute(select(Job.id).where(
            Job.type == JOB, Job.statut.in_(("pending", "running"))).limit(1))).scalar()
        if en_cours is not None:
            await db.rollback()
            return None
        dernier = (await db.execute(
            select(Job.created_at).where(Job.type == JOB).order_by(Job.created_at.desc()).limit(1))).scalar()
        if dernier is not None and dernier.tzinfo is None:
            dernier = dernier.replace(tzinfo=timezone.utc)   # SQLite (tests) : dates naïves = UTC
        if not passage_du(maintenant, heure, dernier):
            await db.rollback()
            return None
        job_id = await job_worker.enqueue(db, JOB, {"auto": True})
        await db.commit()
    log.info("Réindexation du wiki planifiée", job_id=job_id)
    return job_id


async def etat(db) -> dict:
    """Le réglage et la dernière indexation du wiki (manuelle ou automatique) — pour la page Wiki."""
    job = (await db.execute(
        select(Job).where(Job.type == JOB).order_by(Job.created_at.desc()).limit(1))).scalars().first()
    dernier = None
    if job is not None:
        quand = job.completed_at or job.created_at
        dernier = {"date": quand.isoformat() if quand else None, "statut": job.statut,
                   "auto": bool((job.parametres or {}).get("auto")), "resultat": job.resultat or None}
    return {"actif": actif(), "heure": runtime_config.effective("wiki_reindex_heure") or "03:30", "dernier": dernier}
