"""
Routes des membres d'une boîte commune — plan-boite-commune, étape 1
====================================================================
Réservées au PROPRIÉTAIRE de la boîte (`la_mienne` sans droit) : lui seul décide qui la voit et jusqu'où.
"""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from services.acces import exiger_utilisateur_mail as exiger_utilisateur
from services.erreurs_metier import Introuvable
from services.mail import membres
from services.mail.proprietaire import la_mienne

log = get_logger(__name__)
router = APIRouter()


class MembreIn(BaseModel):
    droit: Literal["lecture", "traitement", "envoi"]


@router.get("/mail/comptes/{cid}/membres", tags=["Mails"])
async def lister_membres(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Qui a accès à ma boîte, avec quel droit, et qui je peux encore ajouter."""
    return await membres.lister(db, await la_mienne(db, cid, qui))


@router.put("/mail/comptes/{cid}/membres/{uid}", tags=["Mails"])
async def definir_membre(cid: str, uid: str, body: MembreIn, db: AsyncSession = Depends(get_db),
                         qui=Depends(exiger_utilisateur)) -> dict:
    """Ouvre ma boîte à cette personne, ou change son droit."""
    compte = await la_mienne(db, cid, qui)
    await membres.definir(db, compte, uid, body.droit, qui)
    await db.commit()
    log.info("Boîte commune : membre défini", compte=str(compte.id), droit=body.droit)   # jamais l'adresse
    return await membres.lister(db, compte)


@router.delete("/mail/comptes/{cid}/membres/{uid}", tags=["Mails"])
async def retirer_membre(cid: str, uid: str, db: AsyncSession = Depends(get_db),
                         qui=Depends(exiger_utilisateur)) -> dict:
    """Referme ma boîte à cette personne."""
    compte = await la_mienne(db, cid, qui)
    if not await membres.retirer(db, compte, uid):
        raise Introuvable("Cette personne n'a pas accès à la boîte")
    await db.commit()
    log.info("Boîte commune : membre retiré", compte=str(compte.id))
    return await membres.lister(db, compte)
