"""
API de l'inventaire — la musique par artiste et album (plan `docs/plan-rangement-musique.md`, 06/12/2026).
Préfixe `/api/inventaire/plan/musique`. Administrateur seulement (middleware, comme tout l'inventaire).
"""

from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.job import Job
from models.plan_classement import PlanAlbum
from services import audit, job_worker
from services.rangement import musique, musique_plan
from services.rangement.depot import Depot, Emplacement
from services.rangement.service import depot_de_requete as obtenir_depot

router = APIRouter(prefix="/inventaire/plan/musique")
IDS_MAX = 5000


async def _emplacement(depot: Depot, emplacement_id: int) -> Emplacement:
    emp = await depot.emplacement(emplacement_id)
    if emp is None:
        raise HTTPException(404, "Emplacement inconnu.")
    return emp


def _json(emp: Emplacement, x: PlanAlbum) -> dict[str, Any]:
    return {"id": x.id, "emplacement_id": x.emplacement_id, "type": x.type, "chemin": x.chemin, "fichiers": x.fichiers,
            "artiste": x.artiste, "album": x.album, "annee": x.annee, "compilation": x.compilation,
            "destination": musique_plan.destination_de(emp, x), "source": x.source, "confiance": x.confiance,
            "raison": x.raison, "nb_pistes": x.nb_pistes, "taille": x.taille, "corrige": x.corrige, "statut": x.statut}


@router.get("")
async def lister(emplacement_id: int, depot: Depot = Depends(obtenir_depot),
                 db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Les albums et copies d'un emplacement, et l'issue des dernières recherches. `concerne` : l'encart a un sens ici."""
    emp = await _emplacement(depot, emplacement_id)
    lignes = (await db.execute(select(PlanAlbum).where(
        PlanAlbum.emplacement_id == emp.id, PlanAlbum.type.in_(musique_plan.TYPES)))).scalars().all()
    lignes = sorted(lignes, key=lambda x: (x.type, x.compilation, musique.cle(x.artiste), x.annee or 0,
                                           musique.cle(x.album), x.chemin))
    derniers: dict[str, Any] = {}
    for j in (await db.execute(select(Job).where(Job.type.in_(("plan_musique", "plan_musique_ia")))
                               .order_by(Job.created_at.desc()).limit(50))).scalars().all():
        if j.type in derniers or int((j.parametres or {}).get("emplacement_id", -1)) != emp.id:
            continue
        derniers[j.type] = {"statut": j.statut, "resultat": j.resultat or {}}
    return {"concerne": bool(lignes) or await musique_plan.a_de_la_musique(db, emp),
            "musique": musique_plan.base_de(emp) is not None,
            "lignes": [_json(emp, x) for x in lignes], "derniers": derniers}


@router.post("/{emplacement_id}/chercher", status_code=202)
async def chercher(emplacement_id: int, depot: Depot = Depends(obtenir_depot),
                   db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    emp = await _emplacement(depot, emplacement_id)
    en_attente = await musique_plan.tache_en_attente(db, emp.id, "plan_musique")
    if en_attente:
        return {"job_id": en_attente, "statut": "deja_en_file"}
    job_id = await job_worker.enqueue(db, "plan_musique", {"emplacement_id": emp.id, "cible": f"emplacement:{emp.id}"})
    await db.commit()
    return {"job_id": job_id, "statut": "demarre"}


class Selection(BaseModel):
    ids: Annotated[list[int], Field(min_length=1, max_length=IDS_MAX)]


async def _selection(db: AsyncSession, emplacement_id: int, ids: list[int]) -> list[PlanAlbum]:
    """Les lignes cochées, TOUTES de cet emplacement : un identifiant étranger est refusé."""
    lignes = (await db.execute(select(PlanAlbum).where(
        PlanAlbum.emplacement_id == emplacement_id, PlanAlbum.id.in_(ids),
        PlanAlbum.type.in_(musique_plan.TYPES)))).scalars().all()
    if len(lignes) != len(set(ids)):
        raise HTTPException(404, "Certaines propositions n'existent plus : recharge la liste.")
    return list(lignes)


@router.post("/{emplacement_id}/accepter")
async def accepter(emplacement_id: int, corps: Selection, depot: Depot = Depends(obtenir_depot),
                   db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Les lignes choisies passent dans « Ranger ce qui est validé ». Rien n'est déplacé ici."""
    emp = await _emplacement(depot, emplacement_id)
    # Un calcul du plan EN COURS a chargé les propositions au départ : il écraserait celles-ci.
    for (params,) in (await db.execute(select(Job.parametres).where(
            Job.type.in_(("plan_propositions", "plan_regles")), Job.statut == "running"))).all():
        if int((params or {}).get("emplacement_id", -1)) == emp.id:
            raise HTTPException(409, "Un calcul du plan est en cours pour cet emplacement : réessaie quand il sera fini.")
    return await musique_plan.accepter(db, depot, emp, await _selection(db, emp.id, corps.ids), audit.auteur_courant())


@router.post("/{emplacement_id}/ignorer")
async def ignorer(emplacement_id: int, corps: Selection, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """« Ignorer » est retenu : plus jamais reproposé (sauf « Reprendre »)."""
    lignes = [x for x in await _selection(db, emplacement_id, corps.ids) if x.statut == "proposee"]
    for x in lignes:
        x.statut, x.decide_par, x.decide_le = "ignoree", audit.auteur_courant(), datetime.now(timezone.utc)
    await db.commit()
    return {"ignorees": len(lignes)}


@router.post("/{emplacement_id}/reprendre")
async def reprendre(emplacement_id: int, corps: Selection, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await musique_plan.revenir(db, await _selection(db, emplacement_id, corps.ids))


class Correction(BaseModel):
    artiste: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    album: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    annee: Annotated[int, Field(ge=1900, le=2100)] | None = None
    compilation: bool = False


@router.patch("/{emplacement_id}/{album_id}")
async def corriger(emplacement_id: int, album_id: int, corps: Correction, depot: Depot = Depends(obtenir_depot),
                   db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Corriger l'artiste, l'album ou l'année AVANT d'accepter ; un recalcul garde la correction."""
    emp = await _emplacement(depot, emplacement_id)
    [x] = await _selection(db, emp.id, [album_id])
    if x.type != "album" or x.statut != "proposee":
        raise HTTPException(400, "Seul un album encore à décider se corrige.")
    if not musique.destination("", corps.artiste, corps.album, corps.annee, corps.compilation):
        raise HTTPException(400, "Il faut un artiste (ou cocher « compilation ») et un album.")
    x.artiste, x.album, x.annee, x.compilation, x.corrige = corps.artiste, corps.album, corps.annee, corps.compilation, True
    await db.commit()
    return _json(emp, x)
