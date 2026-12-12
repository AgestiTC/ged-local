"""
Router Jobs — /api/jobs
=======================
Suivi des tâches durables (file `jobs` consommée par le worker) : lister les jobs en
cours / récents, consulter un job (statut + progression + résultat), annuler.

  GET  /api/jobs?statut=&type=&limit=   → liste (plus récents d'abord)
  GET  /api/jobs/summary                → compteurs + 5 derniers (badge de l'en-tête)
  GET  /api/jobs/{id}                   → détail (statut, progression, résultat)
  POST /api/jobs/{id}/cancel            → demande d'annulation
  POST /api/jobs/demo                   → (dev) met un job de démo en file
"""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.job import Job
from services import job_worker

log = get_logger(__name__)
router = APIRouter()


def _job_dict(job: Job) -> dict:
    return {
        "id": str(job.id),
        "type": job.type,
        "statut": job.statut,
        "progress": job.progress or 0,
        "progress_message": job.progress_message,
        "document_id": str(job.document_id) if job.document_id else None,
        "parametres": job.parametres,
        "resultat": job.resultat,
        "erreur": job.erreur,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


# Clés de `parametres` utiles au libellé du badge (dossier / partage visé) ; tout le reste reste côté serveur.
_CLES_LIBELLE = ("cible", "chemin", "partage")


def _job_resume(job: Job, avec_resultat: bool = False) -> dict:
    """
    Job allégé pour le badge : `parametres` réduits à de quoi nommer la tâche ; `resultat` seulement si demandé
    (jobs en cours : il porte le compteur fait/total d'où se déduit le temps restant).
    """
    d = _job_dict(job)
    if not avec_resultat:
        d.pop("resultat", None)
    p = d.pop("parametres", None) or {}
    d["parametres"] = {k: p[k] for k in _CLES_LIBELLE if isinstance(p.get(k), str)} or None
    return d


def _refus_pilotage(request: Request, job: Job) -> str | None:
    """
    Pourquoi l'appelant ne peut PAS arrêter ni faire passer devant cette tâche (None = il peut).
    Admin (ou authentification éteinte) : tout. Utilisateur : seulement une tâche de « Créer » qu'il
    a lancée lui-même (étape 5) — une tâche sans propriétaire (lancée auth éteinte) reste aux admins.
    """
    from services.acces import ADMIN, role_appelant

    role, qui = role_appelant(request)
    if role == ADMIN:
        return None
    if job_worker.priorite(job.type) != 0:
        return "Réservé aux administrateurs : tâche de fond"
    if (job.parametres or {}).get("proprietaire") != qui:
        return "Tâche lancée par quelqu'un d'autre"
    return None


@router.get("/jobs")
async def list_jobs(
    statut: str | None = Query(default=None, description="pending|running|completed|failed|cancelled (CSV possible)"),
    type: str | None = Query(default=None, description="Filtrer par type de job"),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Liste les jobs, plus récents d'abord. `statut` accepte plusieurs valeurs séparées par des virgules."""
    stmt = select(Job)
    if statut:
        statuts = [s.strip() for s in statut.split(",") if s.strip()]
        if statuts:
            stmt = stmt.where(Job.statut.in_(statuts))
    if type:
        stmt = stmt.where(Job.type == type)
    stmt = stmt.order_by(Job.created_at.desc()).limit(limit)
    jobs = (await db.execute(stmt)).scalars().all()
    return {"jobs": [_job_dict(j) for j in jobs]}


@router.get("/jobs/stats")
async def jobs_stats(db: AsyncSession = Depends(get_db)) -> dict:
    """
    Compteurs RÉELS des jobs actifs (COUNT en base, non plafonné par la pagination) : `running`
    (en cours) et `pending` (en file). Sert au badge « Tâches » de l'en-tête → chiffres exacts
    au lieu d'une fenêtre d'affichage trompeuse. Détail par type pour une éventuelle ventilation.
    """
    from sqlalchemy import func

    async def _count(cond):
        return (await db.execute(select(func.count()).select_from(Job).where(cond))).scalar() or 0

    running = await _count(Job.statut == "running")
    pending = await _count(Job.statut == "pending")
    return {"running": running, "pending": pending, "actifs": running + pending}


FENETRE_ECHECS = timedelta(hours=24)   # « échecs récents » = les dernières 24 h
NB_DERNIERS = 10
NB_ACTIFS_MAX = 8


@router.get("/jobs/summary")
async def jobs_summary(db: AsyncSession = Depends(get_db)) -> dict:
    """
    Résumé pour le badge « Tâches » de l'en-tête, en UN appel (remplace list + list + stats) :
    compteurs RÉELS (COUNT groupé par statut, non plafonné), `derniers` = les 10 jobs les plus
    récents, `actifs` = jobs qui tournent (plus anciens que les derniers sur un gros lot : la
    mini-barre suit un job réel). Même règle d'accès que `GET /api/jobs`.
    """
    depuis = datetime.now(tz=timezone.utc) - FENETRE_ECHECS
    # Compte groupé : seulement les jobs actifs (running / pending).
    lignes = (await db.execute(
        select(Job.statut, func.count()).where(Job.statut.in_(("running", "pending"))).group_by(Job.statut)
    )).all()
    par_statut = {statut: n for statut, n in lignes}
    # Échecs récents : requête à part, bornée par la date de fin (ou de création si jamais renseignée).
    echecs = (await db.execute(
        select(func.count()).select_from(Job).where(
            Job.statut == "failed",
            or_(Job.completed_at >= depuis, and_(Job.completed_at.is_(None), Job.created_at >= depuis)),
        )
    )).scalar() or 0
    derniers = (await db.execute(
        select(Job).order_by(Job.created_at.desc()).limit(NB_DERNIERS)
    )).scalars().all()
    actifs = (await db.execute(
        select(Job).where(Job.statut == "running").order_by(Job.created_at.desc()).limit(NB_ACTIFS_MAX)
    )).scalars().all()
    return {
        "en_cours": par_statut.get("running", 0),
        "en_attente": par_statut.get("pending", 0),
        "echecs_recents": int(echecs),
        "derniers": [_job_resume(j) for j in derniers],
        "actifs": [_job_resume(j, avec_resultat=True) for j in actifs],
    }


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Détail d'un job (statut, progression, résultat)."""
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de job invalide")
    job = await db.get(Job, job_uuid)
    if not job:
        raise HTTPException(status_code=404, detail="Job non trouvé")
    return _job_dict(job)


async def _job_ou_404(db: AsyncSession, job_id: str) -> Job:
    try:
        job_uuid = uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de job invalide")
    job = await db.get(Job, job_uuid)
    if not job:
        raise HTTPException(status_code=404, detail="Job non trouvé")
    return job


@router.get("/jobs/{job_id}/file")
async def file_job(job_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Pourquoi la tâche attend (pause, tâches devant, carte occupée), sa position, ce qui tourne et
    ce qui passe devant, et un démarrage estimé (services/file_ia.py). Jamais le contenu des tâches.
    `peut_agir` : l'appelant peut-il Continuer / Annuler (propriétaire ou admin) ?
    """
    from services import file_ia
    job = await _job_ou_404(db, job_id)
    from services import acces_base
    if acces_base.perimetre.get() is None:
        etat = await file_ia.etat_file(db, job)
    else:      # sa tâche est vérifiée ci-dessus ; la FILE se compte en entier (types et durées, aucun contenu)
        async with acces_base.session_selon(db, None) as tout:
            etat = await file_ia.etat_file(tout, job)
    etat["peut_agir"] = _refus_pilotage(request, job) is None
    etat["peut_prioriser"] = etat["peut_prioriser"] and etat["peut_agir"]
    return etat


@router.post("/jobs/{job_id}/prioriser")
async def prioriser_job(job_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """
    « Continuer » : la tâche part au PROCHAIN créneau GPU libre, devant tout le reste. Ne coupe
    jamais une tâche en cours. Réservé aux tâches de « Créer » en attente ; idempotent.
    """
    from services import audit
    from services.acces import role_appelant

    job = await _job_ou_404(db, job_id)
    if job_worker.priorite(job.type) == 0 and (refus := _refus_pilotage(request, job)):
        raise HTTPException(status_code=403, detail=refus)
    if job.statut != "pending" or job_worker.priorite(job.type) != 0:
        raise HTTPException(status_code=409, detail="Seule une tâche de « Créer » en attente peut passer devant")
    if not job.priorite_forcee:
        job.priorite_forcee = True
        await db.commit()
        await audit.emit("job_prioriser", "info", acteur=role_appelant(request)[1], cible=job.type,
                         detail={"job_id": job_id})
    return {"job_id": job_id, "prioritaire": True}


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Demande l'annulation d'un job (immédiate si `pending`, best effort si `running`).
    Rôle utilisateur : seulement une tâche de « Créer » qu'il a lancée ; le reste aux administrateurs.
    """
    from services import audit
    from services.acces import role_appelant

    job = await _job_ou_404(db, job_id)
    _, qui = role_appelant(request)
    if refus := _refus_pilotage(request, job):
        raise HTTPException(status_code=403, detail=refus)
    statut = await job_worker.request_cancel(db, job_id)
    if statut is None:
        raise HTTPException(status_code=404, detail="Job non trouvé")
    await audit.emit("job_annuler", "info", acteur=qui, cible=job.type, detail={"job_id": job_id, "statut": statut})
    return {"job_id": job_id, "statut": statut}


_TERMINES = ("completed", "failed", "cancelled")


@router.get("/jobs/purge/count")
async def purge_count(days: int = Query(365, ge=1, le=3650), db: AsyncSession = Depends(get_db)) -> dict:
    """Compteurs pour la fenêtre de confirmation : historique total + entrées > N jours."""
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=days)
    total = (await db.execute(select(func.count()).select_from(Job).where(Job.statut.in_(_TERMINES)))).scalar() or 0
    anciens = (await db.execute(
        select(func.count()).select_from(Job).where(Job.statut.in_(_TERMINES), Job.completed_at < cutoff)
    )).scalar() or 0
    return {"total_termines": total, "anciens": anciens, "days": days}


@router.post("/jobs/purge")
async def purge_jobs(
    scope: str = Query("older_than", pattern="^(all|older_than)$"),
    days: int = Query(365, ge=1, le=3650),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Purge l'**historique** des tâches TERMINÉES (completed|failed|cancelled). Ne touche **jamais**
    aux tâches `pending`/`running`. `scope=all` (tout l'historique) | `older_than` (> N jours).
    """
    cond = Job.statut.in_(_TERMINES)
    if scope == "older_than":
        cond = cond & (Job.completed_at < datetime.now(tz=timezone.utc) - timedelta(days=days))
    n = (await db.execute(select(func.count()).select_from(Job).where(cond))).scalar() or 0
    await db.execute(delete(Job).where(cond))
    await db.commit()
    log.info("Purge historique tâches", scope=scope, days=days, supprimes=n)
    return {"supprimes": n, "scope": scope, "days": days if scope == "older_than" else None}


class DemoRequest(BaseModel):
    etapes: int = Field(default=5, ge=1, le=60, description="Nombre d'étapes (≈ secondes)")


@router.post("/jobs/demo")
async def enqueue_demo(body: DemoRequest, db: AsyncSession = Depends(get_db)) -> dict:
    """(Dev) Met en file un job de démonstration pour valider le pipeline durable."""
    job_id = await job_worker.enqueue(db, "demo", {"etapes": body.etapes})
    await db.commit()
    return {"job_id": job_id, "statut": "pending"}
