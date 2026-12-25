"""
Qui a accès à quelle boîte, et jusqu'où — point de passage unique des routeurs mail
===================================================================================
Une boîte a UN propriétaire (`MailCompte.utilisateur_id`) et, si elle est commune, des membres
(`MailCompteAcces`) avec un droit : `lecture` < `traitement` < `envoi` (plan-boite-commune, C-1).

`droit=None` = réservé au propriétaire (réglages de la boîte, membres, rangement dans la GED) : c'est le
défaut, pour qu'une route qui n'a pas été ouverte explicitement aux membres leur reste fermée.
404 si la personne n'a aucun accès (elle n'a pas à savoir que la boîte existe), 403 si elle en est
membre sans le droit demandé.
"""
import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.mail import MailCompte, MailCompteAcces, MailMessage
from services.erreurs_metier import Interdit, Introuvable

PROPRIETAIRE = "proprietaire"
DROITS = ("lecture", "traitement", "envoi")
LIBELLES = {"lecture": "lecture seule", "traitement": "lecture et traitement", "envoi": "lecture, traitement et envoi"}


def au_moins(droit: str) -> tuple[str, ...]:
    """Les droits qui suffisent pour `droit` (lui et les plus larges)."""
    return DROITS[DROITS.index(droit):]


def boites_accessibles(utilisateur_id, droit: str = "lecture"):
    """Sous-requête des ids des boîtes que la personne possède ou qu'on lui a ouvertes avec au moins `droit`."""
    ouvertes = select(MailCompteAcces.compte_id).where(
        MailCompteAcces.utilisateur_id == utilisateur_id, MailCompteAcces.droit.in_(au_moins(droit)))
    return select(MailCompte.id).where(or_(MailCompte.utilisateur_id == utilisateur_id, MailCompte.id.in_(ouvertes)))


async def droit_sur(db: AsyncSession, compte: MailCompte, qui) -> str | None:
    """`proprietaire`, le droit du membre, ou None si la personne n'a aucun accès à cette boîte."""
    if str(compte.utilisateur_id) == str(qui.id):
        return PROPRIETAIRE
    return (await db.execute(select(MailCompteAcces.droit).where(
        MailCompteAcces.compte_id == compte.id, MailCompteAcces.utilisateur_id == qui.id))).scalar_one_or_none()


async def droits_par_boite(db: AsyncSession, qui, comptes: list[MailCompte]) -> dict:
    """{id de boîte: `proprietaire` | droit} pour une liste de boîtes accessibles (une seule requête)."""
    miens = {c.id: PROPRIETAIRE for c in comptes if str(c.utilisateur_id) == str(qui.id)}
    autres = [c.id for c in comptes if c.id not in miens]
    if autres:
        for cid, droit in (await db.execute(select(MailCompteAcces.compte_id, MailCompteAcces.droit).where(
                MailCompteAcces.utilisateur_id == qui.id, MailCompteAcces.compte_id.in_(autres)))).all():
            miens[cid] = droit
    return miens


def _verifier(possede: str | None, demande: str | None, introuvable: str) -> None:
    if possede == PROPRIETAIRE:
        return
    if possede not in DROITS:
        raise Introuvable(introuvable)
    if demande is None:
        raise Interdit("Cette action est réservée au propriétaire de la boîte.")
    if DROITS.index(possede) < DROITS.index(demande):
        raise Interdit(f"Votre accès à cette boîte ({LIBELLES[possede]}) ne permet pas cette action.")


async def la_mienne(db: AsyncSession, cid: str, qui, droit: str | None = None) -> MailCompte:
    """La boîte, si la personne en est propriétaire — ou membre avec au moins `droit` quand il est donné."""
    try:
        c = await db.get(MailCompte, uuid.UUID(str(cid)))
    except ValueError:
        c = None
    if c is None:
        raise Introuvable("Boîte introuvable")
    _verifier(await droit_sur(db, c, qui), droit, "Boîte introuvable")
    return c


async def message_a_moi(db: AsyncSession, mid: str, qui, droit: str | None = None):
    """Le message et sa boîte — mêmes règles que `la_mienne`, appliquées à la boîte du message."""
    try:
        m = await db.get(MailMessage, uuid.UUID(str(mid)))
    except ValueError:
        m = None
    c = await db.get(MailCompte, m.compte_id) if m else None
    if m is None or c is None:
        raise Introuvable("Mail introuvable")
    _verifier(await droit_sur(db, c, qui), droit, "Mail introuvable")
    return m, c
