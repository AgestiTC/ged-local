"""Créer / supprimer un RDV de l'agenda Matothèque : sur le serveur CalDAV d'abord, puis dans la copie locale.
Partagé par la route `POST /agenda/evenements` et par le traitement automatique des mails (étape 3)."""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from urllib.parse import quote

from sqlalchemy.ext.asyncio import AsyncSession

from models.agenda import AgendaEvenement, AgendaSource
from models.dav import DavCompte
from services import crypto
from services.agenda import ical
from services.dav import carnet

ICS = "text/calendar; charset=utf-8"


def client(compte: DavCompte):
    secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
    return carnet.client(compte.identifiant, secret, compte.tls_verifier)


def nom_ressource(uid: str) -> str:
    return quote(re.sub(r"[^A-Za-z0-9._-]", "-", uid)) + ".ics"


def adresse(source: AgendaSource, uid: str) -> str:
    return (source.url or "").rstrip("/") + "/" + nom_ressource(uid)


async def creer(db: AsyncSession, source: AgendaSource, compte: DavCompte, *, titre: str,
                debut: datetime | date, fin: datetime | date, lieu: str | None = None,
                description: str | None = None, uid: str | None = None) -> AgendaEvenement:
    """Lève `ErreurDav`. `date` = journée entière (fin EXCLUSIVE) ; `datetime` conscient sinon. Le commit reste
    à l'appelant."""
    texte, uid = ical.creer_evenement(titre=titre, debut=debut, fin=fin, lieu=lieu, description=description, uid=uid)
    href = adresse(source, uid)
    async with client(compte) as cl:
        etag = await carnet.ecrire(cl, href, texte, None, type_contenu=ICS)
    o = ical.occurrences(texte, datetime(1970, 1, 1, tzinfo=timezone.utc), datetime(2200, 1, 1, tzinfo=timezone.utc))[0]
    e = AgendaEvenement(source_id=source.id, utilisateur_id=source.utilisateur_id, uid=uid, occurrence=None, href=href,
                        etag=etag, titre=o["titre"], debut=o["debut"], fin=o["fin"], journee=o["journee"],
                        recurrent=False, lieu=o["lieu"], description=o["description"])
    db.add(e)
    return e


async def supprimer(db: AsyncSession, e: AgendaEvenement, compte: DavCompte) -> None:
    """Le serveur d'abord (lève `ErreurDav`), puis la copie locale. Le commit reste à l'appelant."""
    async with client(compte) as cl:
        await carnet.supprimer(cl, e.href, e.etag)
    await db.delete(e)
