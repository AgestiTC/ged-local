"""
Router /api/auth/mail — connexion par un lien reçu par mail. La logique est dans `services/connexion_mail.py` ; ici :
IP, cookies, réponses.
"""
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.auth import Utilisateur
from services import connexion_mail, oidc_service
from services.acces import admin_identifie
from services.auth_requete import corps_borne, ip_source, no_store, nom_affiche, poser_session, session_personnelle

router = APIRouter()


# ─── Sans session ─────────────────────────────────────────────────────────────

@router.post("/auth/mail/demande")
async def demander_lien(request: Request, response: Response, taches: BackgroundTasks,
                        db: AsyncSession = Depends(get_db)) -> dict:
    """Demande un lien de connexion. Réponse IDENTIQUE que l'adresse soit connue ou non."""
    no_store(response)
    corps = await corps_borne(request)
    retour = corps.get("retour")
    envoi = await connexion_mail.demander(db, corps.get("adresse"), ip_source(request),
                                          retour if isinstance(retour, str) else "/")
    if envoi is not None:
        taches.add_task(connexion_mail.envoyer_lien, *envoi)
    return {"demande": True}


@router.post("/auth/mail/connexion")
async def connexion_par_lien(request: Request, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Le lien reçu est suivi et confirmé d'un clic : ouvre la session et dit où revenir."""
    jeton, retour = await connexion_mail.terminer(db, (await corps_borne(request)).get("jeton"))
    return no_store(poser_session(request, JSONResponse({"retour": oidc_service.retour_sur(retour)}), jeton))


# ─── Mon adresse ──────────────────────────────────────────────────────────────

class AdresseIn(BaseModel):
    adresse: str = Field(min_length=3, max_length=connexion_mail.ADRESSE_MAX)


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=20)


@router.get("/auth/mail/adresse")
async def mon_adresse(response: Response, courante=Depends(session_personnelle)) -> dict:
    """L'adresse qui reçoit MES liens de connexion, et si cette session peut la changer."""
    no_store(response)
    return connexion_mail.mon_etat(*courante)


@router.post("/auth/mail/adresse")
async def proposer_adresse(corps: AdresseIn, request: Request, response: Response, courante=Depends(session_personnelle),
                           db: AsyncSession = Depends(get_db)) -> dict:
    """Envoie un code à l'adresse ; elle ne sert à rien tant qu'il n'est pas recopié ici."""
    no_store(response)
    return {"envoye_a": await connexion_mail.proposer_adresse(db, *courante, corps.adresse, ip_source(request))}


@router.post("/auth/mail/adresse/confirmer")
async def confirmer_adresse(corps: CodeIn, response: Response, courante=Depends(session_personnelle),
                            db: AsyncSession = Depends(get_db)) -> dict:
    """Confirme l'adresse avec le code reçu."""
    no_store(response)
    return {"adresse": await connexion_mail.confirmer_adresse(db, *courante, corps.code)}


@router.delete("/auth/mail/adresse")
async def retirer_mon_adresse(response: Response, courante=Depends(session_personnelle),
                              db: AsyncSession = Depends(get_db)) -> dict:
    """Plus de connexion par mail pour moi."""
    no_store(response)
    await connexion_mail.retirer_adresse(db, courante[1].id, nom_affiche(courante[1]))
    return {"retiree": True}


# ─── Réglage (administrateurs) ────────────────────────────────────────────────

class ReglagesIn(BaseModel):
    active: bool
    compte_id: UUID | None = None


@router.get("/auth/mail/reglages")
async def lire_reglages(response: Response, admin: Utilisateur = Depends(admin_identifie),
                        db: AsyncSession = Depends(get_db)) -> dict:
    """L'option, mes boîtes capables d'envoyer, et les personnes qui ont une adresse."""
    no_store(response)
    return await connexion_mail.reglages(db, admin)


@router.put("/auth/mail/reglages")
async def ecrire_reglages(corps: ReglagesIn, response: Response, admin: Utilisateur = Depends(admin_identifie),
                          db: AsyncSession = Depends(get_db)) -> dict:
    """Allume ou éteint l'option, désigne la boîte d'envoi."""
    no_store(response)
    await connexion_mail.regler(db, admin, corps.active, corps.compte_id)
    return await connexion_mail.reglages(db, admin)


@router.delete("/auth/mail/reglages/personnes/{utilisateur_id}")
async def retirer_adresse_personne(utilisateur_id: UUID, response: Response,
                                   admin: Utilisateur = Depends(admin_identifie),
                                   db: AsyncSession = Depends(get_db)) -> dict:
    """Retire l'adresse d'une personne (un administrateur ne peut pas en saisir une à sa place)."""
    no_store(response)
    await connexion_mail.retirer_adresse(db, utilisateur_id, nom_affiche(admin))
    return await connexion_mail.reglages(db, admin)
