"""
Ce qu'une personne voit — /api/auth/utilisateurs/{id}/acces (plan accès par dossier, étape 2, 12/12/2026).

Administrateur seul (règle `/api/auth/utilisateurs/*` de services/acces.py, plus `admin_identifie` : le
journal sait QUI ouvre quoi à qui). Logique : services/acces_ouvertures.py.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.auth import Utilisateur
from services import acces_ouvertures as ao
from services import audit
from services.acces import ADMIN, admin_identifie
from services.erreurs_metier import Introuvable, Invalide

log = get_logger(__name__)
router = APIRouter()


class OuvertureIn(BaseModel):
    type: str = Field(..., max_length=20)
    valeur: str = Field(..., max_length=ao.VALEUR_MAX)


def _json(o) -> dict[str, Any]:
    return {"id": str(o.id), "type": o.type, "valeur": o.valeur, "cree_par": o.cree_par,
            "cree_le": o.cree_le.isoformat() if o.cree_le else None}


async def _personne(db: AsyncSession, utilisateur_id: UUID) -> Utilisateur:
    u = await db.get(Utilisateur, utilisateur_id)
    if u is None:
        raise Introuvable("Personne inconnue.")
    return u


@router.get("/auth/utilisateurs/partages/{document_id}")
async def partages(document_id: UUID, response: Response, _: Utilisateur = Depends(admin_identifie),
                   db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Qui voit ce document parmi les personnes non administratrices (« Partager avec… » de la fiche)."""
    response.headers["Cache-Control"] = "no-store"
    return {"personnes": await ao.partages_du_document(db, document_id)}


@router.get("/auth/utilisateurs/{utilisateur_id}/acces")
async def lire_acces(utilisateur_id: UUID, response: Response, _: Utilisateur = Depends(admin_identifie),
                     db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Les ouvertures de la personne et l'aperçu (combien de documents elles donnent)."""
    response.headers["Cache-Control"] = "no-store"
    u = await _personne(db, utilisateur_id)
    lignes = await ao.ouvertures_de(db, u.id)
    noms = await ao.noms_des_documents(db, lignes)
    return {"role": u.role, "voit_tout": u.role == ADMIN, "ouvertures": [{**_json(o), "nom": noms.get(o.valeur)} for o in lignes],
            "apercu": await ao.apercu(db, [ao.Ouverture(o.type, o.valeur) for o in lignes])}


@router.post("/auth/utilisateurs/{utilisateur_id}/acces", status_code=201)
async def ouvrir_acces(utilisateur_id: UUID, corps: OuvertureIn, acteur: Utilisateur = Depends(admin_identifie),
                       db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    u = await _personne(db, utilisateur_id)
    if u.role == ADMIN:
        raise Invalide("Un administrateur voit déjà tout : rien à ouvrir.")
    o = await ao.ouvrir(db, u.id, corps.type, corps.valeur, acteur.identifiant)
    if o.type == "document":
        await ao.prevenir_partage(db, u.id, o.valeur, acteur.nom or acteur.identifiant)
    await db.commit()
    log.warning("Accès ouvert", acteur=acteur.identifiant, personne=u.identifiant, type=o.type, valeur=o.valeur)
    await audit.emit("acces_ouvert", "info", acteur=acteur.identifiant or "admin", cible=u.identifiant,
                     detail={"type": o.type, "valeur": o.valeur})
    return _json(o)


@router.delete("/auth/utilisateurs/{utilisateur_id}/acces/{ouverture_id}")
async def fermer_acces(utilisateur_id: UUID, ouverture_id: UUID, acteur: Utilisateur = Depends(admin_identifie),
                       db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    u = await _personne(db, utilisateur_id)
    o = await ao.fermer(db, u.id, ouverture_id)
    if o.type == "document":
        await ao.oublier_partage(db, u.id, o.valeur)
    await db.commit()
    log.warning("Accès fermé", acteur=acteur.identifiant, personne=u.identifiant, type=o.type, valeur=o.valeur)
    await audit.emit("acces_ferme", "info", acteur=acteur.identifiant or "admin", cible=u.identifiant,
                     detail={"type": o.type, "valeur": o.valeur})
    return {"ferme": str(ouverture_id)}
