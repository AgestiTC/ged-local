"""
API — corbeille et suppression définitive des mails, à la main (plan mails-ecrire-boite, étape 4, décision B1).

- `POST /api/mail/messages/supprimer` `{ids}` : met les mails dans la CORBEILLE DU SERVEUR (déplacement journalisé
  `supprimer`, mode manuel, annulable par `POST /api/mail/actions/{id}/annuler` = retour au dossier d'origine).
- `POST /api/mail/messages/restaurer` `{ids}` : sort des mails de la corbeille (retour d'origine, sinon réception).
- `POST /api/mail/messages/supprimer-definitivement` `{ids, confirmation?}` : `\\Deleted` + `EXPUNGE`, IRRÉVERSIBLE —
  mails de la corbeille seulement ; `confirmation` = « SUPPRIMER » dès deux mails (400 sinon) ; 409 si un mail porte une
  pièce jointe non rangée sans être archivé dans la GED. Une trace (30 jours) est gardée.
- `POST /api/mail/dossiers/{did}/vider` `{jours?, confirmation}` : vide la corbeille (tout, ou plus vieux que N jours),
  confirmation toujours ; les mails à pièce jointe non rangée sont gardés et nommés.
- `GET  /api/mail/corbeille/traces?compte_id=` : les suppressions définitives des 30 derniers jours (quand, qui, quoi).
Seules mes boîtes ; une sélection ne mélange pas deux boîtes (409).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.mail import MailCompte, MailMessage
from services.acces import exiger_utilisateur_mail as exiger_utilisateur
from services.mail import connexion, corbeille, deplacement, dossiers, traitement

log = get_logger(__name__)
router = APIRouter()


class IdsIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)


class DefinitifIn(IdsIn):
    confirmation: str | None = Field(default=None, max_length=50)


class ViderIn(BaseModel):
    jours: int | None = Field(default=None, ge=1, le=3650)
    confirmation: str | None = Field(default=None, max_length=50)


async def _mes_mails(db: AsyncSession, ids: list[str], qui, droit: str | None = None) -> tuple[MailCompte, list]:
    """Les mails demandés, s'ils sont tous à moi et d'UNE seule boîte (404 sinon ; 409 si plusieurs boîtes).
    Avec `droit`, les mails d'une boîte commune ouverte à la personne avec au moins ce droit comptent aussi."""
    from services.mail import proprietaire
    a_moi = (MailCompte.utilisateur_id == qui.id if droit is None
             else MailCompte.id.in_(proprietaire.boites_accessibles(qui.id, droit)))
    try:
        uids = {uuid.UUID(i) for i in ids}
    except ValueError:
        raise HTTPException(404, "Mail introuvable")
    mails = (await db.execute(select(MailMessage).join(MailCompte, MailCompte.id == MailMessage.compte_id).where(
        MailMessage.id.in_(uids), a_moi))).scalars().all()
    if len(mails) != len(uids):
        if droit is None and (await db.execute(select(MailMessage.id).where(
                MailMessage.id.in_(uids), MailMessage.compte_id.in_(proprietaire.boites_accessibles(qui.id))))).first():
            # Membre d'une boîte commune : il voit ce mail, mais ce geste n'est pas le sien — on le lui dit.
            raise HTTPException(403, "Cette action est réservée au propriétaire de la boîte.")
        raise HTTPException(404, "Un de ces mails n'est plus dans Mes mails.")
    boites = {m.compte_id for m in mails}
    if len(boites) > 1:
        raise HTTPException(409, "Les mails choisis viennent de plusieurs boîtes : faites-le boîte par boîte.")
    return await db.get(MailCompte, boites.pop()), list(mails)


async def _echec(db: AsyncSession, e: Exception) -> HTTPException:
    """Après une erreur, ce que le serveur a déjà fait reste suivi dans le cache (commit), puis le motif lisible."""
    await db.commit()
    if isinstance(e, corbeille.ErreurConfirmation):
        return HTTPException(400, str(e))
    if isinstance(e, connexion.ErreurConnexion):
        return HTTPException(502, str(e))
    return HTTPException(409, str(e))


@router.post("/mail/messages/supprimer", tags=["Mails"])
async def supprimer(body: IdsIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Supprimer » : vers la corbeille du serveur ; annulable depuis la suite du mail (dans la corbeille)."""
    compte, mails = await _mes_mails(db, body.ids, qui, droit="traitement")
    try:
        actions, cible = await corbeille.mettre_a_la_corbeille(db, compte, mails, par=qui.id)
    except (corbeille.ErreurCorbeille, deplacement.ErreurDeplacement, connexion.ErreurConnexion) as e:
        raise await _echec(db, e)
    await db.commit()
    return {"supprimes": len(actions), "actions": [traitement.action_dict(a) for a in actions],
            "dossier": dossiers.dossier_dict(cible)}


@router.post("/mail/messages/restaurer", tags=["Mails"])
async def restaurer(body: IdsIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Restaurer » : les mails de la corbeille reviennent d'où ils venaient (sinon dans la réception)."""
    compte, mails = await _mes_mails(db, body.ids, qui, droit="traitement")
    try:
        n = await corbeille.restaurer(db, compte, mails, par=qui.id)
    except (corbeille.ErreurCorbeille, deplacement.ErreurDeplacement, connexion.ErreurConnexion) as e:
        raise await _echec(db, e)
    await db.commit()
    return {"restaures": n}


@router.post("/mail/messages/supprimer-definitivement", tags=["Mails"])
async def supprimer_definitivement(body: DefinitifIn, db: AsyncSession = Depends(get_db),
                                   qui=Depends(exiger_utilisateur)) -> dict:
    """IRRÉVERSIBLE : `\\Deleted` + `EXPUNGE` de mails déjà dans la corbeille. Texte « SUPPRIMER » dès deux mails.
    Réservé au propriétaire de la boîte : un membre met à la corbeille et restaure, il n'efface pas."""
    compte, mails = await _mes_mails(db, body.ids, qui)
    try:
        traces = await corbeille.supprimer_definitivement(db, compte, mails, par=qui.id, confirmation=body.confirmation)
    except (corbeille.ErreurCorbeille, connexion.ErreurConnexion) as e:
        raise await _echec(db, e)
    await db.commit()
    log.info("Suppression définitive à la demande", compte=str(compte.id), nb=len(traces))
    return {"supprimes": len(traces), "traces": [corbeille.trace_dict(a) for a in traces]}


@router.post("/mail/dossiers/{did}/vider", tags=["Mails"])
async def vider_corbeille(did: str, body: ViderIn, db: AsyncSession = Depends(get_db),
                          qui=Depends(exiger_utilisateur)) -> dict:
    """Vide la corbeille du serveur (tout, ou plus vieux que `jours`) ; confirmation « SUPPRIMER » toujours."""
    d = await dossiers.dossier_a_moi(db, did, qui.id)
    if d is None:
        raise HTTPException(404, "Dossier introuvable")
    compte = await db.get(MailCompte, d.compte_id)
    try:
        bilan = await corbeille.vider(db, compte, d, par=qui.id, jours=body.jours, confirmation=body.confirmation)
    except (corbeille.ErreurCorbeille, connexion.ErreurConnexion) as e:
        raise await _echec(db, e)
    await db.commit()
    return bilan


@router.get("/mail/corbeille/traces", tags=["Mails"])
async def traces(compte_id: str | None = None, db: AsyncSession = Depends(get_db),
                 qui=Depends(exiger_utilisateur)) -> dict:
    """Les mails supprimés définitivement ces 30 derniers jours (mes boîtes) : quand, par qui, lesquels."""
    req = select(MailCompte.id).where(MailCompte.utilisateur_id == qui.id)
    if compte_id:
        req = req.where(MailCompte.id == compte_id)
    ids = list((await db.execute(req)).scalars().all())
    return {"traces": await corbeille.traces(db, ids), "jours": corbeille.TRACE_JOURS}
