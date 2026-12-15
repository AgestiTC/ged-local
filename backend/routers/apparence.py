"""
/api/apparence — barre ou menu, thème des saisons : le choix de CHAQUE personne (plan thèmes, étape 6, T5)
=========================================================================================================
- GET : mes préférences (null = je suis le défaut de la maison), le défaut de la maison, le choix de l'IA
  pour aujourd'hui (étape 7) et si je peux changer le défaut.
- PUT : enregistre mes préférences ; DELETE : je reviens au défaut de la maison.
- PUT /defaut : l'administrateur fixe le défaut de la maison.
Authentification éteinte : les préférences sont celles du poste local (POSTE_LOCAL), comme les alertes.
"""
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.apparence import ApparenceUtilisateur
from models.notification import POSTE_LOCAL
from services import runtime_config, theme_saison

log = get_logger(__name__)
router = APIRouter()

CLE_DEFAUT = "apparence_defaut"
CLE_CHOIX_IA = "theme_ia_choix"


def _auth_active() -> bool:
    from services import oidc_service
    return oidc_service.auth_active()


def _qui(request: Request):
    """La personne connectée (None : authentification éteinte, ou jeton d'automate)."""
    return getattr(request.state, "utilisateur", None)


def _uid(request: Request) -> uuid.UUID:
    u = _qui(request)
    if u is not None:
        return u.id
    if _auth_active():
        raise HTTPException(status_code=403, detail="Apparence réservée à une personne connectée")
    return POSTE_LOCAL


def _peut_admin(request: Request) -> bool:
    u = _qui(request)
    return not _auth_active() or (u is not None and u.role == "admin")


def choix_ia() -> dict | None:
    """Le thème choisi cette nuit (étape 7) : {jour, theme, raison, par}, ou None. `par` : « ia », ou
    « calendrier » quand l'IA n'a pas eu à trancher (un seul thème possible) ou n'a pas pu."""
    try:
        c = json.loads(runtime_config.effective(CLE_CHOIX_IA) or "null")
    except ValueError:
        return None
    if not isinstance(c, dict) or c.get("theme") not in theme_saison.THEMES or not c.get("jour"):
        return None
    return {"jour": str(c["jour"]), "theme": c["theme"], "raison": str(c.get("raison") or ""),
            "par": "ia" if c.get("par") == "ia" else "calendrier"}


@router.get("/apparence", tags=["Apparence"])
async def lire(request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    await runtime_config.rafraichir_si_perime(db)
    ligne = await db.get(ApparenceUtilisateur, _uid(request))
    preferences = None
    if ligne is not None:
        try:
            preferences = theme_saison.PreferencesApparence.model_validate(ligne.preferences).model_dump()
        except ValueError:
            preferences = None                     # ligne abîmée : le défaut de la maison s'applique
    return {
        "preferences": preferences,
        "defaut": theme_saison.defaut_maison(runtime_config.effective(CLE_DEFAUT)),
        "choix_ia": choix_ia(),
        "peut_admin": _peut_admin(request),
    }


@router.put("/apparence", tags=["Apparence"])
async def enregistrer(body: theme_saison.PreferencesApparence, request: Request,
                      db: AsyncSession = Depends(get_db)) -> dict:
    uid = _uid(request)
    ligne = await db.get(ApparenceUtilisateur, uid)
    if ligne is None:
        db.add(ApparenceUtilisateur(utilisateur_id=uid, preferences=body.model_dump()))
    else:
        ligne.preferences = body.model_dump()
    await db.commit()
    return {"preferences": body.model_dump()}


@router.delete("/apparence", tags=["Apparence"])
async def revenir_au_defaut(request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    ligne = await db.get(ApparenceUtilisateur, _uid(request))
    if ligne is not None:
        await db.delete(ligne)
        await db.commit()
    return {"preferences": None}


@router.put("/apparence/defaut", tags=["Apparence"])
async def fixer_defaut(body: theme_saison.PreferencesApparence, request: Request,
                       db: AsyncSession = Depends(get_db)) -> dict:
    if not _peut_admin(request):
        raise HTTPException(status_code=403, detail="Seul un administrateur fixe l'apparence par défaut")
    await runtime_config.set_many(db, {CLE_DEFAUT: json.dumps(body.model_dump())})
    await db.commit()
    log.info("Apparence par défaut de la maison modifiée", mode=body.mode, theme_fixe=body.theme_fixe)
    return {"defaut": body.model_dump()}
