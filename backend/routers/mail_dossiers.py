"""
API — dossiers IMAP d'une boîte, en lecture (plan mails-ecrire-boite, étape 1).

- `GET   /api/mail/dossiers?compte_id=` : l'arbre des dossiers de mes boîtes tel que le serveur le donne (`LIST` relu
  à chaque relève), avec usage spécial (RFC 6154), état « suivi » et compteurs du cache.
- `PATCH /api/mail/dossiers/{did}` `{suivi}` : cocher / décocher « suivre ce dossier » (décision B5). Cocher lance
  une relève de la boîte ; décocher retire ses mails du cache. La réception et le Spam sont toujours suivis (400).
Seules mes boîtes ; rien n'est écrit sur le serveur.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.mail import MailCompte
from services.acces import exiger_utilisateur_mail as exiger_utilisateur
from services.mail import dossiers

router = APIRouter()


class SuiviIn(BaseModel):
    suivi: bool


async def _mes_boites(db: AsyncSession, qui, compte_id: str | None) -> list:
    req = select(MailCompte).where(MailCompte.utilisateur_id == qui.id).order_by(MailCompte.created_at)
    if compte_id:
        req = req.where(MailCompte.id == compte_id)
    boites = (await db.execute(req)).scalars().all()
    if compte_id and not boites:
        raise HTTPException(404, "Boîte introuvable")
    return list(boites)


@router.get("/mail/dossiers", tags=["Mails"])
async def lister_dossiers(compte_id: str | None = None, db: AsyncSession = Depends(get_db),
                          qui=Depends(exiger_utilisateur)) -> dict:
    """L'arbre des dossiers de mes boîtes (ordre du serveur), compteurs du cache pour les dossiers suivis."""
    boites = await _mes_boites(db, qui, compte_id)
    return {"dossiers": await dossiers.lister(db, boites)}


@router.patch("/mail/dossiers/{did}", tags=["Mails"])
async def suivre_dossier(did: str, body: SuiviIn, db: AsyncSession = Depends(get_db),
                         qui=Depends(exiger_utilisateur)) -> dict:
    """« Suivre ce dossier » : coché, ses mails sont relevés (une relève part tout de suite) ; décoché, ils
    quittent le cache. Réception, Spam et dossiers sans mails : refusés (400)."""
    d = await dossiers.dossier_a_moi(db, did, qui.id)
    if d is None:
        raise HTTPException(404, "Dossier introuvable")
    try:
        await dossiers.changer_suivi(db, d, body.suivi)
    except ValueError as e:
        raise HTTPException(400, str(e))
    lancee = False
    if body.suivi:
        compte = await db.get(MailCompte, d.compte_id)
        lancee = await dossiers.enfiler_releve(db, compte)
    await db.commit()
    nombres = await dossiers.compteurs(db, [d.compte_id])
    return {"dossier": dossiers.dossier_dict(d, *nombres.get((d.compte_id, dossiers.nom_cache(d)), (0, 0))),
            "releve_lancee": lancee}
