"""
API du cartouche « Métadonnées » de *Rangement › Plan* (plan docs/plan-metadonnees-en-masse.md, étape 3) :
compter, montrer, valider ou refuser en masse, annuler, lancer la lecture. Administrateur seulement (middleware,
comme tout `/api/inventaire`). Aucune route n'écrit sur le NAS.
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.job import Job
from services import audit, job_worker
from services.rangement import cartouche_infos, lecture_photos
from services.rangement.depot import Depot, Emplacement
from services.rangement.plan import normaliser_sous
from services.rangement.service import depot_de_requete as obtenir_depot

router = APIRouter(prefix="/inventaire/plan/infos")

Champ = Literal["date", "evenement"]
EtatOuvert = Literal["proposee", "a_verifier"]


async def _ou(depot: Depot, emplacement_id: int, sous: str | None) -> tuple[Emplacement, str | None]:
    emp = await depot.emplacement(emplacement_id)
    if emp is None:
        raise HTTPException(404, "Emplacement inconnu.")
    try:
        return emp, normaliser_sous(sous)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


async def _lectures(db: AsyncSession, *statuts: str) -> list[Job]:
    return list((await db.execute(select(Job).where(Job.type == lecture_photos.JOB, Job.statut.in_(statuts))
                                  .order_by(Job.created_at.desc()).limit(20))).scalars().all())


@router.get("/{emplacement_id}")
async def lire(emplacement_id: int, sous: str | None = None, depot: Depot = Depends(obtenir_depot),
               db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    emp, sous = await _ou(depot, emplacement_id, sous)
    en_cours = next(iter(await _lectures(db, "running", "pending")), None)
    return {**await cartouche_infos.comptes(db, emp, sous), "lots": await cartouche_infos.derniers_lots(db, emp),
            "lecture": None if en_cours is None else {"statut": en_cours.statut, "message": en_cours.progress_message}}


@router.get("/{emplacement_id}/groupes")
async def groupes(emplacement_id: int, champ: Champ, etat: EtatOuvert = "proposee", sous: str | None = None,
                  depot: Depot = Depends(obtenir_depot), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    emp, sous = await _ou(depot, emplacement_id, sous)
    return await cartouche_infos.groupes(db, emp, sous, champ, etat)


class Groupe(BaseModel):
    dossier: Annotated[str, StringConstraints(max_length=4000)]
    source: str | None = None
    valeur: str | None = None          # évènement seulement : « Bretagne »


class Decision(BaseModel):
    champ: Champ
    etat: EtatOuvert = "proposee"
    decision: Literal["posee", "refusee"]
    sous: str | None = None
    groupe: Groupe | None = None       # absent = tout le périmètre


@router.post("/{emplacement_id}/decision")
async def decider(emplacement_id: int, corps: Decision, depot: Depot = Depends(obtenir_depot),
                  db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    emp, sous = await _ou(depot, emplacement_id, corps.sous)
    g = corps.groupe
    return await cartouche_infos.decider(db, emp, sous, corps.champ, corps.etat, corps.decision, audit.auteur_courant(),
                                         groupe=None if g is None else (g.dossier, g.source, g.valeur))


@router.post("/lots/{lot_id}/annuler")
async def annuler(lot_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    r = await cartouche_infos.annuler(db, lot_id, audit.auteur_courant())
    if r is None:
        raise HTTPException(404, "Lot inconnu.")
    if r["remis"] == 0 and r["gardes"] == 0:
        raise HTTPException(409, "Ce lot est déjà annulé.")
    return r


@router.post("/{emplacement_id}/lecture", status_code=202)
async def lancer_lecture(emplacement_id: int, sous: str | None = None, depot: Depot = Depends(obtenir_depot),
                         db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Lire maintenant, sans attendre la nuit, ce qui ne l'a pas encore été sous ce dossier."""
    emp, sous = await _ou(depot, emplacement_id, sous)
    prefixe = cartouche_infos.perimetre(emp, sous)
    # Une lecture à la fois : deux passes liraient les mêmes fichiers.
    if deja := await _lectures(db, "running", "pending"):
        return {"job_id": str(deja[0].id), "statut": "deja_en_file"}
    job_id = await job_worker.enqueue(db, lecture_photos.JOB, {
        # Un clic lit même si la lecture de nuit est coupée (plafond à 0).
        "prefixe": prefixe, "plafond": lecture_photos.PLAFOND_DEFAUT, "cible": f"métadonnées de {prefixe}"})
    await db.commit()
    return {"job_id": job_id, "statut": "demarre"}
