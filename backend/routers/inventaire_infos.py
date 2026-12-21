"""
API du cartouche « Métadonnées » de *Rangement › Plan* (plan docs/plan-metadonnees-en-masse.md, étapes 3
et 4) : compter, montrer, valider, refuser ou remplir en masse, annuler, lancer la lecture. Administrateur seulement (middleware,
comme tout `/api/inventaire`). Aucune route n'écrit sur le NAS.
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.job import Job
from services import audit, job_worker
from services.rangement import cartouche_infos, infos_documents, lecture_photos, remplissage_infos
from services.rangement.depot import Depot, Emplacement
from services.rangement.plan import normaliser_sous
from services.rangement.service import depot_de_requete as obtenir_depot
from services.rattrapage_nuit import maintenant_local

router = APIRouter(prefix="/inventaire/plan/infos")

Champ = Literal["date", "lieu", "evenement"]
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
    valeur: str | None = None          # lieu ou évènement : « Quiberon »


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


def _court(maximum: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=maximum)]


class GroupeVise(Groupe):
    champ: Champ
    etat: EtatOuvert


class Remplissage(BaseModel):
    """Un champ vide ou absent n'est pas touché."""
    sous: str | None = None
    nature: Literal["tout", "photos", "documents"] = "tout"
    groupe: GroupeVise | None = None                    # une ligne de « Voir » ; absent = le dossier affiché
    seulement: list[uuid.UUID] | None = Field(None, max_length=5000)      # les fichiers cochés, après « Tout décocher »
    exclure: list[uuid.UUID] = Field([], max_length=5000)                 # les fichiers décochés
    niveau: Literal["vides", "propositions", "tout"] = "vides"
    saisies_aussi: bool = False
    date: _court(10) = ""
    lieu: _court(120) = ""
    pays: _court(80) = ""
    evenement: _court(200) = ""
    tags: list[_court(60)] = Field([], max_length=30)
    personnes: list[_court(80)] = Field([], max_length=30)


def _demande(corps: Remplissage, sous: str | None) -> tuple[remplissage_infos.Portee, remplissage_infos.Saisie]:
    if corps.pays and not corps.lieu:
        raise HTTPException(400, "Indique la commune, pas seulement le pays.")
    try:
        jour = infos_documents.lire_date_saisie(corps.date, maintenant_local()) if corps.date else None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    saisie = remplissage_infos.Saisie(
        date=jour, lieu=corps.lieu or None, pays=corps.pays or None, evenement=corps.evenement or None,
        tags=remplissage_infos.sans_doublon(corps.tags), personnes=remplissage_infos.sans_doublon(corps.personnes),
        niveau=corps.niveau, saisies_aussi=corps.saisies_aussi)
    if not saisie.champs:
        raise HTTPException(400, "Rien à remplir : donne au moins une valeur.")
    g = corps.groupe
    return remplissage_infos.Portee(
        sous=sous, nature=corps.nature, groupe=g and (g.champ, g.etat, g.dossier, g.source, g.valeur),
        seulement=None if corps.seulement is None else frozenset(corps.seulement), exclure=frozenset(corps.exclure)), saisie


@router.post("/{emplacement_id}/remplissage/apercu")
async def apercu_remplissage(emplacement_id: int, corps: Remplissage, depot: Depot = Depends(obtenir_depot),
                             db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Avant → après, sans rien écrire."""
    emp, sous = await _ou(depot, emplacement_id, corps.sous)
    return await remplissage_infos.apercu(db, emp, *_demande(corps, sous))


@router.post("/{emplacement_id}/remplissage")
async def remplir(emplacement_id: int, corps: Remplissage, depot: Depot = Depends(obtenir_depot),
                  db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    emp, sous = await _ou(depot, emplacement_id, corps.sous)
    return await remplissage_infos.remplir(db, emp, *_demande(corps, sous), audit.auteur_courant())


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
