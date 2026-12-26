"""
Router Tiers — /api/tiers (ADMIN, cf. services/acces.py)
========================================================
Plan « Factures des tiers » (docs/plan-factures-tiers.md), étape 1 : déclarer les émetteurs de factures
depuis Paramètres › Intégrations › Tiers et factures. Aucune récupération, aucun appel réseau.

  GET    /tiers          → liste + listes fermées (catégories, voies, périodicités)
  POST   /tiers          → créer
  PUT    /tiers/{id}     → modifier
  DELETE /tiers/{id}     → supprimer (les documents déjà rangés restent dans la GED)
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.auth import Utilisateur
from models.tiers import CATEGORIES, PERIODICITES, VOIES, Tiers
from services import tiers as tiers_service

log = get_logger(__name__)
router = APIRouter()


class TiersIn(BaseModel):
    nom: str = Field(min_length=1, max_length=120)
    categorie: str = "autre"
    voies: list[str] = Field(default_factory=list, max_length=3)
    expediteurs: list[str] = Field(default_factory=list, max_length=30)
    dossier_cible: str | None = Field(default=None, max_length=1000)
    periodicite: str | None = None
    proprietaire_id: uuid.UUID | None = None
    actif: bool = False

    @field_validator("nom")
    @classmethod
    def _nom(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("nom vide")
        return v

    @field_validator("categorie")
    @classmethod
    def _categorie(cls, v: str) -> str:
        return tiers_service.verifier_categorie(v)

    @field_validator("voies")
    @classmethod
    def _voies(cls, v: list[str]) -> list[str]:
        return tiers_service.normaliser_voies(v)

    @field_validator("expediteurs")
    @classmethod
    def _expediteurs(cls, v: list[str]) -> list[str]:
        return tiers_service.normaliser_expediteurs(v)

    @field_validator("dossier_cible")
    @classmethod
    def _dossier(cls, v: str | None) -> str | None:
        return (v or "").strip() or None

    @field_validator("periodicite")
    @classmethod
    def _periodicite(cls, v: str | None) -> str | None:
        return tiers_service.verifier_periodicite(v)


def _dict(t: Tiers) -> dict:
    return {
        "id": str(t.id),
        "nom": t.nom,
        "categorie": t.categorie,
        "voies": list(t.voies or []),
        "expediteurs": list(t.expediteurs or []),
        "dossier_cible": t.dossier_cible,
        "periodicite": t.periodicite,
        "proprietaire_id": str(t.proprietaire_id) if t.proprietaire_id else None,
        "actif": t.actif,
    }


async def _charger(db: AsyncSession, tiers_id: str) -> Tiers:
    try:
        tid = uuid.UUID(tiers_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Identifiant de tiers invalide")
    tiers = (await db.execute(select(Tiers).where(Tiers.id == tid))).scalar_one_or_none()
    if tiers is None:
        raise HTTPException(status_code=404, detail="Tiers introuvable")
    return tiers


async def _verifier_proprietaire(db: AsyncSession, proprietaire_id: uuid.UUID | None) -> None:
    if proprietaire_id is None:
        return
    existe = (await db.execute(select(Utilisateur.id).where(Utilisateur.id == proprietaire_id))).first()
    if existe is None:
        raise HTTPException(status_code=400, detail="Propriétaire inconnu")


async def _enregistrer(db: AsyncSession) -> None:
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Un tiers porte déjà ce nom")


@router.get("/tiers")
async def lister(db: AsyncSession = Depends(get_db)) -> dict:
    tiers = (await db.execute(select(Tiers).order_by(Tiers.nom))).scalars().all()
    return {
        "tiers": [_dict(t) for t in tiers],
        "categories": list(CATEGORIES), "voies": list(VOIES), "periodicites": list(PERIODICITES),
    }


@router.post("/tiers")
async def creer(body: TiersIn, db: AsyncSession = Depends(get_db)) -> dict:
    await _verifier_proprietaire(db, body.proprietaire_id)
    tiers = Tiers(**body.model_dump())
    db.add(tiers)
    await _enregistrer(db)
    log.info("Tiers créé", nom=tiers.nom, categorie=tiers.categorie)
    return _dict(tiers)


@router.put("/tiers/{tiers_id}")
async def modifier(tiers_id: str, body: TiersIn, db: AsyncSession = Depends(get_db)) -> dict:
    tiers = await _charger(db, tiers_id)
    await _verifier_proprietaire(db, body.proprietaire_id)
    for cle, valeur in body.model_dump().items():
        setattr(tiers, cle, valeur)
    await _enregistrer(db)
    return _dict(tiers)


@router.delete("/tiers/{tiers_id}")
async def supprimer(tiers_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    tiers = await _charger(db, tiers_id)
    nom = tiers.nom
    await db.delete(tiers)
    await db.commit()
    log.info("Tiers supprimé", nom=nom)
    return {"supprime": True}
