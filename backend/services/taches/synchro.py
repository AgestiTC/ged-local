"""
Synchro des listes de tâches → `taches` — plan mails/agenda, D6 (27/11/2026)
============================================================================
Une requête REPORT `calendar-query` (filtre VTODO, sans borne de dates : une tâche n'a pas toujours
d'échéance) par liste ; la copie locale est REMPLACÉE à chaque passe. Gardées : les tâches à faire,
et les faites depuis moins de `JOURS_FAITES` jours (« Terminées récemment ») ; les annulées et les
vieilles faites restent sur le serveur, pas dans Matothèque.

Tâche durable `taches_synchro` (io) ; planificateur à la minute, chaque liste a son intervalle.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import delete, select, text

from database import AsyncSessionLocal
from logger import get_logger
from services import crypto
from services.agenda import ical
from services.agenda.synchro import TAILLE_ICS_MAX, analyser_report
from services.dav import carnet
from services.dav.client import ErreurDav, _message_erreur
from services.taches import vtodo

log = get_logger(__name__)

JOURS_FAITES = 30
_LOCK = 724100728

_CORPS = ('<?xml version="1.0" encoding="utf-8"?>'
          '<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
          '<d:prop><d:getetag/><c:calendar-data/></d:prop>'
          '<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VTODO"/></c:comp-filter></c:filter>'
          '</c:calendar-query>').encode()


async def lire_liste(cl: httpx.AsyncClient, url: str) -> list[dict]:
    """[{href, etag, ics}] des tâches d'une collection CalDAV. Lève ErreurDav."""
    try:
        async with cl.stream("REPORT", url, content=_CORPS, headers={
                "Depth": "1", "Content-Type": "application/xml; charset=utf-8"}) as rep:
            if rep.status_code in (401, 403):
                raise ErreurDav("Identifiant ou mot de passe refusé par le serveur.")
            if rep.status_code == 404:
                raise ErreurDav(f"Liste de tâches introuvable sur le serveur : {url}")
            if rep.status_code != 207:
                raise ErreurDav(f"Le serveur refuse la lecture de la liste (HTTP {rep.status_code}).")
            lu = bytearray()
            async for morceau in rep.aiter_bytes():
                lu.extend(morceau)
                if len(lu) > TAILLE_ICS_MAX:
                    raise ErreurDav("Liste de tâches trop volumineuse pour être relue d'un coup.")
    except httpx.HTTPError as e:
        raise ErreurDav(_message_erreur(e)) from e
    return analyser_report(bytes(lu), url)


def a_garder(t: dict, maintenant: datetime) -> bool:
    if t["statut"] == vtodo.ANNULE:
        return False
    if t["fait"]:
        return t["termine_le"] is None or t["termine_le"] >= maintenant - timedelta(days=JOURS_FAITES)
    return True


async def taches_de(db, liste, maintenant: datetime) -> list[dict]:
    from models.dav import DavCompte
    compte = await db.get(DavCompte, liste.dav_compte_id)
    if compte is None:
        raise ErreurDav("Le compte DAV de cette liste a été retiré.")
    secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
    sortie = []
    async with carnet.client(compte.identifiant, secret, compte.tls_verifier) as cl:
        for r in await lire_liste(cl, liste.url):
            try:
                taches = vtodo.lire_taches(r["ics"])
            except ical.ErreurIcal:
                continue          # une ressource illisible ne bloque pas la liste
            for t in taches[:1]:  # une ressource = une tâche (les exceptions d'une répétée sont ignorées)
                if a_garder(t, maintenant):
                    sortie.append({**t, "href": r["href"], "etag": r["etag"]})
    return sortie


async def synchroniser_liste(db, liste, *, maintenant: datetime | None = None) -> dict:
    """Remplace la copie locale d'UNE liste. Lève ErreurDav — la copie reste alors intacte."""
    from models.taches import Tache
    m = maintenant or datetime.now(timezone.utc)
    taches = await taches_de(db, liste, m)
    # Mise à jour EN PLACE (par ressource) : une tâche garde son identifiant d'une synchro à l'autre,
    # sans quoi une page ouverte pendant la passe de fond (toutes les 15 min) cocherait une tâche « introuvable ».
    existantes = {t.href: t for t in (await db.execute(select(Tache).where(Tache.liste_id == liste.id))).scalars()}
    vues = set()
    for t in taches:
        if t["href"] in vues:
            continue
        vues.add(t["href"])
        ligne = existantes.get(t["href"])
        if ligne is None:
            ligne = Tache(liste_id=liste.id, utilisateur_id=liste.utilisateur_id, href=t["href"])
            db.add(ligne)
        ligne.uid, ligne.etag, ligne.titre, ligne.description = t["uid"], t["etag"], t["titre"], t["description"]
        ligne.echeance, ligne.echeance_journee, ligne.priorite = t["echeance"], t["echeance_journee"], t["priorite"]
        ligne.statut, ligne.fait, ligne.termine_le, ligne.recurrent = t["statut"], t["fait"], t["termine_le"], t["recurrent"]
    partis = [h for h in existantes if h not in vues]
    if partis:
        await db.execute(delete(Tache).where(Tache.liste_id == liste.id, Tache.href.in_(partis)))
    liste.derniere_synchro, liste.erreur = m, None
    await db.commit()
    log.info("Liste de tâches synchronisée", liste=str(liste.id), taches=len(taches))
    return {"taches": len(taches)}


async def synchroniser(liste_id: uuid.UUID) -> dict:
    from models.taches import TacheListe
    async with AsyncSessionLocal() as db:
        liste = await db.get(TacheListe, liste_id)
        if liste is None or not liste.actif:
            return {"ignore": True}
        try:
            return await synchroniser_liste(db, liste)
        except ErreurDav as e:
            await db.rollback()
            liste = await db.get(TacheListe, liste_id)
            if liste is not None:
                liste.erreur, liste.derniere_synchro = str(e), datetime.now(timezone.utc)
                await db.commit()
            raise


# ─── Tâche durable + planificateur (worker) ───────────────────────────────────────────

from services.job_worker import JobContext, register  # noqa: E402


@register("taches_synchro")
async def handler_taches_synchro(ctx: JobContext) -> dict:
    return await synchroniser(uuid.UUID(ctx.parametres["liste_id"]))


async def demander(db, liste) -> bool:
    """Met une synchro en file pour cette liste (sauf si une attend déjà). Ne commite pas."""
    from services import job_worker
    deja = (await db.execute(text(
        "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'taches_synchro' "
        "AND parametres->>'liste_id' = :lid LIMIT 1"), {"lid": str(liste.id)})).scalar()
    if deja:
        return False
    await job_worker.enqueue(db, "taches_synchro", {"liste_id": str(liste.id), "cible": liste.libelle})
    return True


async def planifier() -> int:
    from models.taches import TacheListe
    maintenant = datetime.now(timezone.utc)
    n = 0
    async with AsyncSessionLocal() as db:
        if not (await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK})).scalar():
            return 0
        for li in (await db.execute(select(TacheListe).where(TacheListe.actif.is_(True)))).scalars().all():
            if li.derniere_synchro and li.derniere_synchro > maintenant - timedelta(minutes=max(5, li.intervalle_minutes)):
                continue
            if await demander(db, li):
                n += 1
        await db.commit()
    return n


async def planificateur() -> None:
    """Boucle du worker : une passe par minute ; une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(160)
    while True:
        try:
            await planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification de la synchro des tâches échouée", erreur=str(e))
        await asyncio.sleep(60)
