"""
Propriété des boîtes et des messages — plan cohérence-structure, étape 11, lot C
================================================================================
404 si la boîte ou le message n'est pas à l'utilisateur (décision 10 du plan mails), par
`Introuvable` : la même règle sert tous les routeurs mail.
"""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from models.mail import MailCompte, MailMessage
from services.erreurs_metier import Introuvable


async def la_mienne(db: AsyncSession, cid: str, qui) -> MailCompte:
    try:
        c = await db.get(MailCompte, uuid.UUID(cid))
    except ValueError:
        c = None
    if c is None or str(c.utilisateur_id) != str(qui.id):
        raise Introuvable("Boîte introuvable")
    return c


async def message_a_moi(db: AsyncSession, mid: str, qui):
    """Le message et sa boîte — 404 s'il n'est pas dans une boîte de l'utilisateur."""
    try:
        m = await db.get(MailMessage, uuid.UUID(mid))
    except ValueError:
        m = None
    c = await db.get(MailCompte, m.compte_id) if m else None
    if m is None or c is None or c.utilisateur_id != qui.id:
        raise Introuvable("Mail introuvable")
    return m, c
