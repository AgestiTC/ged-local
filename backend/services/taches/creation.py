"""Créer une tâche : sur le serveur CalDAV d'abord, puis dans la copie locale (écran Tâches et actions PLAUD)."""
from __future__ import annotations

import re
from datetime import date, datetime
from urllib.parse import quote

from sqlalchemy.ext.asyncio import AsyncSession

from models.dav import DavCompte
from models.taches import Tache, TacheListe
from services import crypto
from services.dav import carnet
from services.taches import vtodo

ICS = "text/calendar; charset=utf-8"


def client(compte: DavCompte):
    secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
    return carnet.client(compte.identifiant, secret, compte.tls_verifier)


def adresse(li: TacheListe, uid: str) -> str:
    return li.url.rstrip("/") + "/" + quote(re.sub(r"[^A-Za-z0-9._-]", "-", uid)) + ".ics"


def appliquer(t: Tache, o: dict, etag: str | None) -> None:
    """Recopie dans la ligne locale ce que dit la tâche du serveur."""
    t.etag, t.titre, t.description, t.echeance = etag, o["titre"], o["description"], o["echeance"]
    t.echeance_journee, t.priorite, t.statut, t.fait = o["echeance_journee"], o["priorite"], o["statut"], o["fait"]
    t.termine_le, t.recurrent = o["termine_le"], o["recurrent"]


async def creer(db: AsyncSession, li: TacheListe, compte: DavCompte, *, titre: str,
                echeance: date | datetime | None = None, priorite: int = 0, description: str | None = None,
                uid: str | None = None) -> Tache:
    """Lève `ErreurDav` ; `ConflitDav` = cette tâche (même `uid`) est déjà sur le serveur. Le commit reste à l'appelant."""
    texte, uid = vtodo.creer_tache(titre=titre, echeance=echeance, priorite=priorite, description=description, uid=uid)
    href = adresse(li, uid)
    async with client(compte) as cl:
        etag = await carnet.ecrire(cl, href, texte, None, type_contenu=ICS)
    o = vtodo.lire_taches(texte)[0]
    t = Tache(liste_id=li.id, utilisateur_id=li.utilisateur_id, uid=uid, href=href, titre=o["titre"])
    appliquer(t, o, etag)
    db.add(t)
    return t
