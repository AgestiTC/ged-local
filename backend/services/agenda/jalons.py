"""
Jalons des dossiers publiés dans l'agenda Matothèque — plan mails/agenda, D5b (26/11/2026)
=========================================================================================
Remplace l'export `.ics` à réimporter à la main (décision du 06/09 rouverte) : chaque utilisateur coche
les dossiers dont les jalons partent dans SON agenda Matothèque (CalDAV, Synology), donc sur son
téléphone. Seuls les jalons à date PRÉCISE sont publiés (rendez-vous pris, examens en semaines
d'aménorrhée) : un repère « quelque part dans ce mois » n'a rien à faire dans un agenda de téléphone.

Matothèque est la source de vérité de ces événements : une ressource au nom FIXE par jalon
(`matotheque-jalon-<id>.ics`), réécrite sans condition quand le jalon change (empreinte), effacée
quand il n'est plus à publier (jalon supprimé, devenu imprécis, dossier décoché, agenda changé).
Tout est idempotent : une passe interrompue se rattrape à la suivante, sans doublon.
L'événement revient ensuite dans la vue par la relecture normale de l'agenda : il n'y figure qu'une fois.
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from logger import get_logger
from services import crypto
from services.dav import carnet
from services.dav.client import ErreurDav

log = get_logger(__name__)

TYPE_ICS = "text/calendar; charset=utf-8"


def nom_ressource(jalon_id: uuid.UUID | str) -> str:
    return f"matotheque-jalon-{jalon_id}.ics"


def calendrier(vevent: list[str]) -> str:
    """Enveloppe VCALENDAR d'UN événement, en CRLF (RFC 5545)."""
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Matotheque//Jalons//FR", "CALSCALE:GREGORIAN",
              *vevent, "END:VCALENDAR"]
    return "\r\n".join(lignes) + "\r\n"


def empreinte(texte: str) -> str:
    """Empreinte du contenu SANS l'horodatage DTSTAMP, qui change à chaque calcul."""
    utiles = [ligne for ligne in texte.split("\r\n") if not ligne.startswith("DTSTAMP")]
    return hashlib.sha256("\r\n".join(utiles).encode("utf-8")).hexdigest()


def _uuids(valeurs) -> list[uuid.UUID]:
    sortie = []
    for v in valeurs or []:
        try:
            sortie.append(uuid.UUID(str(v)))
        except ValueError:
            continue
    return sortie


async def jalons_a_publier(db, dossiers) -> dict[uuid.UUID, str]:
    """{jalon_id: VCALENDAR} des jalons à date précise des dossiers donnés."""
    from models.jalon import Jalon
    # Le format d'un jalon en VEVENT vit dans `services/agenda/vevent.py` (export .ics) : une seule écriture des règles.
    from services.agenda.vevent import vevent as _vevent
    from services.jalons_planning import ancre_courante as _ancre_courante, date_prevue as _date_prevue

    ids = _uuids(dossiers)
    if not ids:
        return {}
    ancre = _ancre_courante()
    horodatage = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    sortie: dict[uuid.UUID, str] = {}
    for j in (await db.execute(select(Jalon).where(Jalon.dossier_id.in_(ids)))).scalars().all():
        jour, precise = _date_prevue(j, ancre)
        if not jour or not precise:
            continue
        vevent = _vevent(j, ancre, horodatage)
        if vevent:
            sortie[j.id] = calendrier(vevent)
    return sortie


async def _client(db, source):
    from models.dav import DavCompte
    compte = await db.get(DavCompte, source.dav_compte_id) if source.dav_compte_id else None
    if compte is None:
        raise ErreurDav("Le compte DAV de cet agenda a été retiré.")
    try:
        secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
    except crypto.CleChangee as e:
        raise ErreurDav(crypto.MESSAGE_CLE_CHANGEE) from e
    return carnet.client(compte.identifiant, secret, compte.tls_verifier)


async def publier(db, source, *, maintenant: datetime | None = None) -> dict:
    """
    Met l'agenda CalDAV `source` en accord avec les jalons à publier. Ne commite pas (l'appelant le fait) ;
    lève ErreurDav au premier refus du serveur — ce qui a déjà été écrit est gardé, le reste se rattrape.
    Une source qui n'est pas (ou plus) l'agenda Matothèque voit ses jalons publiés retirés.
    """
    from models.agenda import AgendaPublication, AgendaSource

    if source.type != "caldav":
        return {"publies": 0, "retires": 0}
    maintenant = maintenant or datetime.now(timezone.utc)
    voulus = await jalons_a_publier(db, source.jalons_dossiers) if source.ecriture else {}

    lignes = (await db.execute(
        select(AgendaPublication, AgendaSource).join(AgendaSource, AgendaSource.id == AgendaPublication.source_id)
        .where(AgendaSource.utilisateur_id == source.utilisateur_id))).all()
    ici = {p.jalon_id: p for p, s in lignes if s.id == source.id}
    # Jalons laissés sur un ANCIEN agenda Matothèque (l'utilisateur en a changé) : l'actuel fait le ménage.
    ailleurs: dict[uuid.UUID, tuple] = {}
    if source.ecriture:
        for p, s in lignes:
            if s.id != source.id:
                ailleurs.setdefault(s.id, (s, []))[1].append(p)

    a_ecrire = {jid: t for jid, t in voulus.items() if jid not in ici or ici[jid].empreinte != empreinte(t)}
    a_retirer = [p for jid, p in ici.items() if jid not in voulus]
    publies = retires = 0

    if a_ecrire or a_retirer:
        async with await _client(db, source) as cl:
            for jid, texte in a_ecrire.items():
                p = ici.get(jid)
                href = p.href if p else source.url.rstrip("/") + "/" + nom_ressource(jid)
                etag = await carnet.ecrire(cl, href, texte, None, type_contenu=TYPE_ICS, forcer=True)
                if p:
                    p.etag, p.empreinte, p.publie_le = etag, empreinte(texte), maintenant
                else:
                    db.add(AgendaPublication(source_id=source.id, jalon_id=jid, href=href, etag=etag,
                                             empreinte=empreinte(texte), publie_le=maintenant))
                publies += 1
            for p in a_retirer:
                await carnet.supprimer(cl, p.href, None)          # 404 = déjà parti : accepté
                await db.delete(p)
                retires += 1

    for s, pubs in ailleurs.values():
        try:
            async with await _client(db, s) as cl:
                for p in pubs:
                    await carnet.supprimer(cl, p.href, None)
                    await db.delete(p)
                    retires += 1
        except ErreurDav as e:
            # Gardées : retentées à la prochaine passe. L'ancien agenda n'empêche pas de publier dans le nouveau.
            log.warning("Jalons de l'ancien agenda Matothèque non retirés", source=str(s.id), erreur=str(e))

    if publies or retires:
        log.info("Jalons publiés dans l'agenda", source=str(source.id), publies=publies, retires=retires)
    return {"publies": publies, "retires": retires}
