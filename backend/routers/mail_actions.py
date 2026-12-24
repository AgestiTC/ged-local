"""
API des SUITES du traitement automatique des mails (plan mails-traitement-automatique, étape 2).

- `POST /api/mail/actions/{id}/annuler` : défaire une suite FAITE par Matothèque (« marquer traité » revient
  au statut proposé d'avant ; une pièce rangée part en quarantaine `DOUBLON-MATOTEQUE`, journalisée, sa fiche est
  retirée ; une tâche / un RDV proposé est supprimé, serveur compris ; un brouillon préparé est oublié) — ou dire
  « ne rien faire » d'une suite encore prévue / à décider. Seules les suites de SES boîtes.
- `GET  /api/mail/actions/{id}/brouillon` (étape 4) : le brouillon de réponse préparé par l'IA locale, pour l'ouvrir
  dans la fenêtre « Répondre » — avec `depasse` si un mail plus récent du fil est arrivé depuis.
- `POST /api/mail/actions/{id}/faire` (étape 5, « Faire quand même ») : une suite « à décider » est faite sur
  décision de la personne — seuil et règle A2 levés ; « Ne rien faire » = `annuler`.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.mail import MailAction, MailCompte
from services.acces import exiger_utilisateur_mail as exiger_utilisateur
from services.dav.client import ErreurDav
from services.mail import brouillons, execution, traitement

log = get_logger(__name__)
router = APIRouter()


async def _ma_suite(db: AsyncSession, aid: str, qui) -> tuple[MailAction, MailCompte]:
    try:
        a = await db.get(MailAction, uuid.UUID(aid))
    except ValueError:
        a = None
    c = await db.get(MailCompte, a.compte_id) if a else None
    if a is None or c is None or c.utilisateur_id != qui.id:
        raise HTTPException(404, "Suite introuvable")
    return a, c


@router.post("/mail/actions/{aid}/annuler", tags=["Mails"])
async def annuler(aid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Annule la suite : ce qui a été fait est défait (voir `services/mail/execution.annuler`)."""
    a, _c = await _ma_suite(db, aid, qui)
    try:
        await execution.annuler(db, a, par=qui.id)
    except execution.ErreurAnnulation as e:
        raise HTTPException(409, str(e))
    except (RuntimeError, OSError, ErreurDav) as e:
        await db.rollback()
        log.warning("Suite de mail : annulation impossible", action=aid, erreur=str(e) or type(e).__name__)
        raise HTTPException(502, f"Impossible de défaire cette suite : {e}")
    await db.commit()
    log.info("Suite de mail annulée", action=aid, quoi=a.action)
    return traitement.action_dict(a)


@router.post("/mail/actions/{aid}/faire", tags=["Mails"])
async def faire(aid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Faire quand même » : la suite est faite maintenant, ou part en tâche de fond (voir `execution.forcer`)."""
    a, c = await _ma_suite(db, aid, qui)
    try:
        await execution.forcer(db, a, c, par=qui.id)
    except execution.ErreurAnnulation as e:
        await db.commit()      # une ligne annulée en chemin (statut posé) reste annulée
        raise HTTPException(409, str(e))
    await db.commit()
    log.info("Suite de mail faite à la demande", action=aid, quoi=a.action, etat=a.etat)
    return traitement.action_dict(a)


@router.get("/mail/actions/{aid}/brouillon", tags=["Mails"])
async def brouillon(aid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Le brouillon préparé par Matothèque (étape 4) : texte modifiable, au nom de qui, quand, et s'il est dépassé."""
    a, _c = await _ma_suite(db, aid, qui)
    b = await brouillons.lire(db, a)
    if b is None:
        raise HTTPException(404, "Aucun brouillon préparé pour cette suite.")
    return b
