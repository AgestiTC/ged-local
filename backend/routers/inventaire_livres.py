"""
API de l'inventaire — les livres audio par auteur et titre (plan `docs/plan-livres-audio.md`, 09/12/2026).
Préfixe `/api/inventaire/plan/livres`. Administrateur seulement (middleware, comme tout l'inventaire).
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
from services.rangement import livres, livres_plan, musique, musique_plan
from services.rangement.depot import Depot, Emplacement
from services.rangement.service import depot_de_requete as obtenir_depot

router = APIRouter(prefix="/inventaire/plan/livres")
IDS_MAX = 5000
TACHES = ("plan_livres", "plan_livres_ia", "plan_livres_numeros")


async def _emplacement(depot: Depot, emplacement_id: int) -> Emplacement:
    emp = await depot.emplacement(emplacement_id)
    if emp is None:
        raise HTTPException(404, "Emplacement inconnu.")
    return emp


def _json(emp: Emplacement, x: PlanAlbum) -> dict[str, Any]:
    return {"id": x.id, "emplacement_id": x.emplacement_id, "type": x.type, "chemin": x.chemin, "fichiers": x.fichiers,
            "auteur": x.artiste, "titre": x.album, "cycle": x.cycle or "", "numero": x.numero,
            "disques": x.disques or [], "destination": livres_plan.destination_de(emp, x), "source": x.source,
            "confiance": x.confiance, "douteux": (x.confiance or 0) < livres.DOUTEUX, "raison": x.raison,
            "nb_pistes": x.nb_pistes, "taille": x.taille, "corrige": x.corrige, "statut": x.statut}


@router.get("")
async def lister(emplacement_id: int, depot: Depot = Depends(obtenir_depot),
                 db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Les livres et copies d'un emplacement, et l'issue des dernières recherches. `concerne` : l'encart a un sens
    ici (des pistes sous « Livres Audio », même sans aucune proposition encore)."""
    emp = await _emplacement(depot, emplacement_id)
    lignes = (await db.execute(select(PlanAlbum).where(
        PlanAlbum.emplacement_id == emp.id, PlanAlbum.type.in_(livres_plan.TYPES)))).scalars().all()
    lignes = sorted(lignes, key=lambda x: (x.type, musique.cle(x.artiste), musique.cle(x.cycle or ""),
                                           x.numero or 0, musique.cle(x.album), x.chemin))
    derniers: dict[str, Any] = {}
    for j in (await db.execute(select(Job).where(Job.type.in_(TACHES))
                               .order_by(Job.created_at.desc()).limit(50))).scalars().all():
        if j.type in derniers or int((j.parametres or {}).get("emplacement_id", -1)) != emp.id:
            continue
        derniers[j.type] = {"statut": j.statut, "resultat": j.resultat or {}}
    return {"concerne": bool(lignes) or await livres_plan.a_des_livres(db, emp),
            "livres": livres_plan.base_de(emp) is not None,
            "lignes": [_json(emp, x) for x in lignes], "derniers": derniers}


async def _lancer(db: AsyncSession, emp: Emplacement, type_: str) -> dict[str, Any]:
    en_attente = await musique_plan.tache_en_attente(db, emp.id, type_)
    if en_attente:
        return {"job_id": en_attente, "statut": "deja_en_file"}
    job_id = await job_worker.enqueue(db, type_, {"emplacement_id": emp.id, "cible": f"emplacement:{emp.id}"})
    await db.commit()
    return {"job_id": job_id, "statut": "demarre"}


@router.post("/{emplacement_id}/chercher", status_code=202)
async def chercher(emplacement_id: int, depot: Depot = Depends(obtenir_depot),
                   db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Relit les noms des dossiers ; l'IA locale viendra la nuit s'il reste des cas douteux."""
    return await _lancer(db, await _emplacement(depot, emplacement_id), "plan_livres")


@router.post("/{emplacement_id}/numeroter", status_code=202)
async def numeroter(emplacement_id: int, depot: Depot = Depends(obtenir_depot),
                    db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Propose `001.mp3`, `002.mp3`… pour les pistes des livres déjà rangés (à valider dans le plan)."""
    return await _lancer(db, await _emplacement(depot, emplacement_id), "plan_livres_numeros")


class Selection(BaseModel):
    ids: Annotated[list[int], Field(min_length=1, max_length=IDS_MAX)]


async def _selection(db: AsyncSession, emplacement_id: int, ids: list[int]) -> list[PlanAlbum]:
    """Les lignes cochées, TOUTES de cet emplacement et des livres : un identifiant étranger est refusé."""
    lignes = (await db.execute(select(PlanAlbum).where(
        PlanAlbum.emplacement_id == emplacement_id, PlanAlbum.id.in_(ids),
        PlanAlbum.type.in_(livres_plan.TYPES)))).scalars().all()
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
    return await livres_plan.accepter(db, depot, emp, await _selection(db, emp.id, corps.ids), audit.auteur_courant())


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
    return await livres_plan.revenir(db, await _selection(db, emplacement_id, corps.ids))


Nom = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Correction(BaseModel):
    auteur: Nom
    titre: Nom
    cycle: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    numero: Annotated[int, Field(ge=1, le=199)] | None = None


@router.patch("/{emplacement_id}/{livre_id}")
async def corriger(emplacement_id: int, livre_id: int, corps: Correction, depot: Depot = Depends(obtenir_depot),
                   db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Corriger l'auteur, le titre, le cycle ou le tome AVANT d'accepter ; un recalcul garde la correction."""
    emp = await _emplacement(depot, emplacement_id)
    [x] = await _selection(db, emp.id, [livre_id])
    if x.type != "livre" or x.statut != "proposee":
        raise HTTPException(400, "Seul un livre encore à décider se corrige.")
    numero = corps.numero if corps.cycle else None
    if not livres.dossier_livre("", corps.auteur, corps.titre, corps.cycle, numero):
        raise HTTPException(400, "Ce nom ne peut pas devenir un nom de dossier.")
    x.artiste, x.album, x.cycle, x.numero, x.corrige = corps.auteur, corps.titre, corps.cycle, numero, True
    await db.commit()
    return _json(emp, x)
