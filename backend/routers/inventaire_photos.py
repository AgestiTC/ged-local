"""
API de *Rangement › Photos* (plan docs/plan-photos-synology.md) : les photos qui ne sont pas dans Synology Photos,
dossier par dossier (étape 2), et à qui elles sont (étape 3). Administrateur seulement (middleware, comme tout
`/api/inventaire`). Rien ne se déplace ici : « Préparer » pose des propositions validées, un lot de Rangement les range.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.job import Job
from services import audit
from services.rangement import photos_a_ranger, photos_decisions
from services.rangement.depot import Depot
from services.rangement.service import depot_de_requete as obtenir_depot

router = APIRouter(prefix="/inventaire/photos")


@router.get("")
async def lister(depot: Depot = Depends(obtenir_depot), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return {**await photos_a_ranger.lister(db), **await photos_decisions.etat(db, depot)}


class Decision(BaseModel):
    chemins: list[str]
    #: `thomas`, `marie_laure`, `commun`, `laisser` ; absent = retirer la décision.
    choix: str | None = None
    mode: str = "dossier"


@router.put("/decisions")
async def decider(corps: Decision, depot: Depot = Depends(obtenir_depot),
                  db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    try:
        return await photos_decisions.decider(db, depot, corps.chemins, corps.choix, corps.mode, audit.auteur_courant())
    except photos_decisions.PhotosRefus as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/preparer/{emplacement_id}")
async def preparer(emplacement_id: int, depot: Depot = Depends(obtenir_depot),
                   db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    emp = await depot.emplacement(emplacement_id)
    if emp is None:
        raise HTTPException(404, "Emplacement inconnu.")
    # Un calcul du plan EN COURS a chargé les propositions au départ : il écraserait celles-ci (même garde que la musique).
    for (params,) in (await db.execute(select(Job.parametres).where(
            Job.type.in_(("plan_propositions", "plan_regles")), Job.statut == "running"))).all():
        if int((params or {}).get("emplacement_id", -1)) == emp.id:
            raise HTTPException(409, "Un calcul du plan est en cours pour cet emplacement : réessaie quand il sera fini.")
    try:
        return await photos_decisions.preparer(db, depot, emp, audit.auteur_courant())
    except photos_decisions.PhotosRefus as exc:
        raise HTTPException(400, str(exc)) from exc
