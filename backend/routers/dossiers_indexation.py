"""
Router « Indexer ce dossier » — plan GED-dossiers, lot 1
========================================================
Rend les ressources d'un dossier (et de ses sous-dossiers) cherchables PAR LE SENS depuis la GED.
Par les mots, elles le sont déjà sans rien faire (`services/ressources_ged`).

  POST /dossiers/{ref}/indexer     → lance la tâche `dossier_indexer` (IA locale, aucune sortie réseau)
  GET  /dossiers/{ref}/indexation  → combien de ressources sont à jour dans l'index
  GET  /dossiers/{ref}/episodes     → podcasts avec / sans flux, épisodes gardés et indexés (lot 2)
  POST /dossiers/{ref}/episodes/lire → lit les flux (SORTIE RÉSEAU, confirmée à l'écran) puis indexe
  GET  /documents/{id}/propositions  → ressources et épisodes qui parlent du document (lot 3)
  GET  /dossiers/jalons/{jid}/propositions → idem pour un jalon, limité à son dossier (lot 3)
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.job import Job
from services import episodes_ged, job_worker, propositions_ged, ressources_ged
from services.dossiers_thematiques import get_dossier

router = APIRouter()

JOB = "dossier_indexer"


@router.get("/dossiers/{ref}/indexation", tags=["Dossiers"])
async def etat(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    d = await get_dossier(db, ref)
    return await ressources_ged.etat_indexation(db, d.id)


async def _lancer(db: AsyncSession, ref: str, types: tuple[str, ...]) -> dict:
    """Une seule tâche à la fois par dossier : un second clic rend celle déjà en file."""
    d = await get_dossier(db, ref)
    en_cours = (await db.execute(
        select(Job).where(Job.type.in_(types), Job.statut.in_(("pending", "running")))
    )).scalars().all()
    for job in en_cours:
        if (job.parametres or {}).get("dossier_id") == str(d.id):
            return {"job_id": str(job.id), "statut": "deja_en_cours", "type": job.type}
    job_id = await job_worker.enqueue(db, types[0], {"dossier_id": str(d.id), "cible": f"dossier:{d.slug}"})
    await db.commit()
    return {"job_id": job_id, "statut": "demarre", "type": types[0]}


@router.post("/dossiers/{ref}/indexer", status_code=202, tags=["Dossiers"])
async def indexer(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    return await _lancer(db, ref, (JOB,))


@router.get("/dossiers/{ref}/episodes", tags=["Dossiers"])
async def etat_episodes(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    d = await get_dossier(db, ref)
    return await episodes_ged.etat(db, d.id)


@router.post("/dossiers/{ref}/episodes/lire", status_code=202, tags=["Dossiers"])
async def lire_episodes(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    """
    SORTIE RÉSEAU, sur clic confirmé : lit le flux de chaque podcast du dossier (seule l'URL du flux
    sort), garde les épisodes, puis met leur indexation en file. Tant qu'une lecture OU une indexation
    d'épisodes de ce dossier est en cours, un nouveau clic rend celle-là.
    """
    return await _lancer(db, ref, ("dossier_episodes", "dossier_episodes_indexer"))


def _id(v: str) -> uuid.UUID:
    try:
        return uuid.UUID(v)
    except ValueError:
        raise HTTPException(status_code=400, detail="Identifiant invalide")


@router.get("/documents/{document_id}/propositions", tags=["Dossiers"])
async def propositions_document(document_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Lot 3 : « des ressources de vos dossiers parlent de ça ». Lecture seule, sur clic : IA locale
    (un vecteur de requête), aucune sortie réseau, rien n'est écrit ni diffusé.
    """
    res = await propositions_ged.pour_document(db, _id(document_id))
    if res is None:
        raise HTTPException(status_code=404, detail="Document non trouvé")
    return res


@router.get("/dossiers/jalons/{jid}/propositions", tags=["Dossiers"])
async def propositions_jalon(jid: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Lot 3 : ce que le dossier du jalon contient sur son sujet (ressources, épisodes)."""
    res = await propositions_ged.pour_jalon(db, _id(jid))
    if res is None:
        raise HTTPException(status_code=404, detail="Jalon non trouvé")
    return res
