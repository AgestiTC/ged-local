"""
Router « Indexer ce dossier » — plan GED-dossiers, lot 1
========================================================
Rend les ressources d'un dossier (et de ses sous-dossiers) cherchables PAR LE SENS depuis la GED.
Par les mots, elles le sont déjà sans rien faire (`services/ressources_ged`).

  POST /dossiers/{ref}/indexer     → lance la tâche `dossier_indexer` (IA locale, aucune sortie réseau)
  GET  /dossiers/{ref}/indexation  → combien de ressources sont à jour dans l'index
"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.job import Job
from services import job_worker, ressources_ged
from services.dossiers_thematiques import get_dossier

router = APIRouter()

JOB = "dossier_indexer"


@router.get("/dossiers/{ref}/indexation", tags=["Dossiers"])
async def etat(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    d = await get_dossier(db, ref)
    return await ressources_ged.etat_indexation(db, d.id)


@router.post("/dossiers/{ref}/indexer", status_code=202, tags=["Dossiers"])
async def indexer(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Une seule indexation à la fois par dossier : un second clic rend la tâche déjà en file."""
    d = await get_dossier(db, ref)
    en_cours = (await db.execute(
        select(Job).where(Job.type == JOB, Job.statut.in_(("pending", "running")))
    )).scalars().all()
    for job in en_cours:
        if (job.parametres or {}).get("dossier_id") == str(d.id):
            return {"job_id": str(job.id), "statut": "deja_en_cours"}
    job_id = await job_worker.enqueue(db, JOB, {"dossier_id": str(d.id), "cible": f"dossier:{d.slug}"})
    await db.commit()
    return {"job_id": job_id, "statut": "demarre"}
