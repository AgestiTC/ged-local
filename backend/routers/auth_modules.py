"""
Menus et outils d'une personne — /api/auth/utilisateurs/{id}/modules (plan menus par personne, étape 2, 26/12/2026)
=================================================================================================================
Administrateur seul (règle `/api/auth/utilisateurs/*` de services/acces.py, plus `admin_identifie` : le journal
sait QUI ferme quoi à qui). Tout est ouvert par défaut (D2) ; le plafond est le rôle (D3). Catalogue et règles :
services/modules_acces.py ; table : services/modules_fermes.py.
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
from services import acces, audit, modules_acces, modules_fermes
from services.acces import ADMIN, admin_identifie
from services.erreurs_metier import Introuvable, Invalide

log = get_logger(__name__)
router = APIRouter()


class ModulesIn(BaseModel):
    #: La liste COMPLÈTE des modules fermés (ce qui n'y est pas est ouvert).
    fermes: list[str] = Field(default_factory=list, max_length=len(modules_acces.MODULES))


async def _personne(db: AsyncSession, utilisateur_id: UUID) -> Utilisateur:
    u = await db.get(Utilisateur, utilisateur_id)
    if u is None:
        raise Introuvable("Personne inconnue.")
    return u


async def _etat(db: AsyncSession, u: Utilisateur) -> dict[str, Any]:
    fermes = await modules_fermes.lire(db, u.id, u.role)
    return {"role": u.role, "modifiable": u.role != ADMIN, "fermes": sorted(fermes), "modules": [{
        "id": m.id, "libelle": m.libelle, "theme": m.theme, "ferme": m.id in fermes,
        "raison": modules_acces.raison_indisponible(m, u.role),
    } for m in modules_acces.MODULES]}


@router.get("/auth/utilisateurs/{utilisateur_id}/modules")
async def lire_modules(utilisateur_id: UUID, response: Response, _: Utilisateur = Depends(admin_identifie),
                       db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Catalogue des menus, avec pour chacun : fermé ou non, et pourquoi il ne se règle pas (case grisée)."""
    response.headers["Cache-Control"] = "no-store"
    return await _etat(db, await _personne(db, utilisateur_id))


@router.put("/auth/utilisateurs/{utilisateur_id}/modules")
async def regler_modules(utilisateur_id: UUID, corps: ModulesIn, response: Response,
                         acteur: Utilisateur = Depends(admin_identifie),
                         db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Fixe les menus fermés de la personne. Refuse un administrateur, un module inconnu ou hors de son rôle."""
    response.headers["Cache-Control"] = "no-store"
    u = await _personne(db, utilisateur_id)
    if u.role == ADMIN:
        raise Invalide("Un administrateur a toujours tous les menus : rien à fermer.")
    voulus = frozenset(corps.fermes)
    if inconnus := sorted(voulus - modules_acces.MODULES_PAR_ID.keys()):
        raise Invalide(f"Menu inconnu : {', '.join(inconnus)}.")
    if hors_role := sorted(voulus - set(modules_acces.fermables(u.role))):
        raise Invalide(f"Déjà fermé par son rôle : {', '.join(hors_role)}.")
    fermes, ouverts = await modules_fermes.remplacer(db, u.id, voulus, acteur.identifiant)
    await db.commit()
    acces.invalider_utilisateur(u.id)   # après le commit : la requête suivante relit les fermetures
    if fermes or ouverts:
        log.warning("Menus d'une personne modifiés", acteur=acteur.identifiant, personne=u.identifiant,
                    fermes=fermes, ouverts=ouverts)
        await audit.emit("acces_modules", "info", acteur=acteur.identifiant or "admin", cible=u.identifiant,
                         message=_message(u, fermes, ouverts),
                         detail={"fermes": fermes, "ouverts": ouverts, "fermes_en_tout": sorted(voulus)})
    return await _etat(db, u)


def _message(u: Utilisateur, fermes: list[str], ouverts: list[str]) -> str:
    def noms(ids: list[str]) -> str:
        return ", ".join(modules_acces.MODULES_PAR_ID[i].libelle for i in ids)
    parties = ([f"fermé : {noms(fermes)}"] if fermes else []) + ([f"rouvert : {noms(ouverts)}"] if ouverts else [])
    return f"Menus de {u.nom or u.identifiant} — " + " ; ".join(parties)
