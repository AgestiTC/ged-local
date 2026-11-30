"""
Synchro des agendas → `agenda_evenements` — plan mails/agenda, D5 (26/11/2026)
==============================================================================
Deux sortes de sources, toutes deux LUES seulement :
- **CalDAV** (Synology Calendar d'un compte DAV, sur le réseau local) : une requête REPORT
  `calendar-query` bornée à la fenêtre ;
- **iCal par adresse** (« adresse secrète » d'un agenda Gmail, agenda Outlook publié…) : un GET de
  l'adresse, rien d'autre n'est envoyé. C'est une SORTIE INTERNET : confirmée à l'ajout de la source.

Les répétitions sont dépliées (`ical.occurrences`) dans une fenêtre glissante, et la copie locale de
la source est REMPLACÉE à chaque passe. Tâche `agenda_synchro` (io) ; planificateur à la minute,
chaque source a son intervalle.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

import httpx
from sqlalchemy import delete, select, text

from database import AsyncSessionLocal
from logger import get_logger
from services import crypto
from services.agenda import ical
from services.dav import carnet
from services.dav.client import NS, ErreurDav, _message_erreur

log = get_logger(__name__)

JOURS_AVANT, JOURS_APRES = 60, 400
TAILLE_ICS_MAX = 15_000_000
# Relecture CalDAV : un serveur qui déroule beaucoup d'événements (Dolibarr, PRO-MIS) prend son temps. 60 s pour
# lire la réponse, 10 s pour se connecter : un serveur vraiment injoignable reste signalé vite.
DELAI_LECTURE_S = 60.0
DELAI_LECTURE = httpx.Timeout(DELAI_LECTURE_S, connect=10.0)
DELAI_ICS_S = 20.0
_LOCK = 724100727
# Transport HTTP de remplacement pour l'iCal (tests : faux serveur). None = réseau réel.
TRANSPORT: httpx.AsyncBaseTransport | None = None


def fenetre(maintenant: datetime | None = None) -> tuple[datetime, datetime]:
    m = maintenant or datetime.now(timezone.utc)
    return m - timedelta(days=JOURS_AVANT), m + timedelta(days=JOURS_APRES)


def normaliser_url_ics(url: str) -> str:
    """« webcal:// » (lien d'abonnement d'Apple / Outlook) → https ; seuls http et https sont acceptés."""
    u = url.strip()
    if u.lower().startswith("webcal://"):
        u = "https://" + u[len("webcal://"):]
    if not u.lower().startswith(("http://", "https://")):
        raise ErreurDav("Adresse iCal attendue en https:// (ou webcal://).")
    return u


async def telecharger_ics(url: str) -> str:
    """Le contenu d'un abonnement iCal (GET, lecture seule)."""
    url = normaliser_url_ics(url)
    try:
        async with httpx.AsyncClient(timeout=DELAI_ICS_S, follow_redirects=True, transport=TRANSPORT,
                                     headers={"User-Agent": "Matotheque-Agenda"}) as c:
            async with c.stream("GET", url) as rep:
                if rep.status_code == 404:
                    raise ErreurDav("Adresse introuvable : l'adresse secrète a peut-être été réinitialisée "
                                    "chez le fournisseur.")
                if rep.status_code in (401, 403):
                    raise ErreurDav("Accès refusé par le fournisseur (adresse privée expirée ou révoquée ?).")
                if rep.status_code >= 300:
                    raise ErreurDav(f"Le fournisseur refuse l'agenda (HTTP {rep.status_code}).")
                lu = bytearray()
                async for morceau in rep.aiter_bytes():
                    lu.extend(morceau)
                    if len(lu) > TAILLE_ICS_MAX:
                        raise ErreurDav("Agenda trop volumineux.")
    except httpx.HTTPError as e:
        raise ErreurDav(_message_erreur(e)) from e
    return bytes(lu).decode("utf-8", errors="replace")


def _corps_requete(debut: datetime, fin: datetime) -> bytes:
    f = "%Y%m%dT%H%M%SZ"
    return ('<?xml version="1.0" encoding="utf-8"?>'
            '<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
            '<d:prop><d:getetag/><c:calendar-data/></d:prop>'
            '<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">'
            f'<c:time-range start="{debut.astimezone(timezone.utc).strftime(f)}" '
            f'end="{fin.astimezone(timezone.utc).strftime(f)}"/>'
            '</c:comp-filter></c:comp-filter></c:filter></c:calendar-query>').encode()


def analyser_report(corps: bytes, base: str) -> list[dict]:
    """Réponse 207 d'un calendar-query → [{href (absolu), etag, ics}]. PURE."""
    try:
        racine = ET.fromstring(corps)
    except ET.ParseError as e:
        raise ErreurDav(f"Réponse illisible du serveur (XML invalide : {e}).") from e
    ressources = []
    for rep in racine.iterfind("d:response", NS):
        href = (rep.findtext("d:href", default="", namespaces=NS) or "").strip()
        for propstat in rep.iterfind("d:propstat", NS):
            if "200" not in (propstat.findtext("d:status", default="", namespaces=NS) or ""):
                continue
            donnees = propstat.findtext("d:prop/c:calendar-data", default="", namespaces=NS) or ""
            etag = (propstat.findtext("d:prop/d:getetag", default="", namespaces=NS) or "").strip()
            if href and "BEGIN:VCALENDAR" in donnees.upper():
                ressources.append({"href": urljoin(base, href), "etag": etag or None, "ics": donnees})
    return ressources


async def lire_caldav(cl: httpx.AsyncClient, url: str, debut: datetime, fin: datetime) -> list[dict]:
    """La relecture d'un agenda CalDAV sur la fenêtre. Délai PROPRE (`DELAI_LECTURE_S`, 30/11/2026) : un serveur
    qui doit dérouler beaucoup d'événements (Dolibarr de PRO-MIS) dépassait les 15 s du client DAV et tombait en
    « Serveur injoignable » alors qu'il répondait. La durée est journalisée, pour juger si le délai suffit."""
    depart = time.monotonic()
    hote = urlsplit(url).hostname or "?"
    try:
        async with cl.stream("REPORT", url, content=_corps_requete(debut, fin), timeout=DELAI_LECTURE, headers={
                "Depth": "1", "Content-Type": "application/xml; charset=utf-8"}) as rep:
            if rep.status_code in (401, 403):
                raise ErreurDav("Identifiant ou mot de passe refusé par le serveur.")
            if rep.status_code == 404:
                raise ErreurDav(f"Agenda introuvable sur le serveur : {url}")
            if rep.status_code != 207:
                raise ErreurDav(f"Le serveur refuse la lecture de l'agenda (HTTP {rep.status_code}).")
            lu = bytearray()
            async for morceau in rep.aiter_bytes():
                lu.extend(morceau)
                if len(lu) > TAILLE_ICS_MAX:
                    raise ErreurDav("Agenda trop volumineux pour être relu d'un coup.")
    except httpx.ReadTimeout as e:
        log.warning("Agenda CalDAV trop lent", hote=hote, duree_s=round(time.monotonic() - depart, 1))
        raise ErreurDav(f"Le serveur met trop de temps à envoyer cet agenda (plus de {int(DELAI_LECTURE_S)} s). "
                        "Il répond, mais trop lentement : réessayez plus tard.") from e
    except httpx.HTTPError as e:
        raise ErreurDav(_message_erreur(e)) from e
    log.info("Agenda CalDAV relu", hote=hote, duree_s=round(time.monotonic() - depart, 1), octets=len(lu))
    return analyser_report(bytes(lu), url)


async def hrefs_connus(db, source) -> dict[str, str]:
    """UID → adresse CalDAV de ce que MATOTHÈQUE a écrit dans cet agenda : les rendez-vous créés ici (copie
    locale précédente) et les jalons publiés (`jalon-<id>@matotheque`, cf. `routers.dossiers._vevent`)."""
    from models.agenda import AgendaEvenement, AgendaPublication
    connus: dict[str, str] = {}
    for uid, href in (await db.execute(select(AgendaEvenement.uid, AgendaEvenement.href).where(
            AgendaEvenement.source_id == source.id, AgendaEvenement.href.isnot(None)))).all():
        if uid:
            connus[uid] = href
    for jalon_id, href in (await db.execute(select(AgendaPublication.jalon_id, AgendaPublication.href).where(
            AgendaPublication.source_id == source.id))).all():
        connus[f"jalon-{jalon_id}@matotheque"] = href
    return connus


async def _par_lien_ical(db, source, debut: datetime, fin: datetime) -> list[dict]:
    """Agenda CalDAV RELU par son lien iCal (30/11/2026) : le CalDAV de PRO-MIS (Dolibarr) dépasse la minute en
    relecture, son lien iCal répond aussitôt. Ce que Matothèque a écrit garde son adresse CalDAV (modification et
    suppression possibles) ; l'etag est relu sur le serveur au moment de modifier. Le reste est en lecture seule."""
    contenu = await telecharger_ics(crypto.decrypt(source.url_lecture_chiffree or "") or "")
    connus = await hrefs_connus(db, source)
    return [{**o, "href": connus.get(o["uid"] or ""), "etag": None} for o in ical.occurrences(contenu, debut, fin)]


async def evenements_de(db, source, debut: datetime, fin: datetime) -> list[dict]:
    """Les occurrences d'une source dans [debut, fin[, avec href / etag pour le CalDAV. Lève ErreurDav."""
    try:
        if source.type == "ics":
            contenu = await telecharger_ics(crypto.decrypt(source.url_chiffree or "") or "")
            return ical.occurrences(contenu, debut, fin)
        if source.url_lecture_chiffree:
            return await _par_lien_ical(db, source, debut, fin)
        from models.dav import DavCompte
        compte = await db.get(DavCompte, source.dav_compte_id)
        if compte is None:
            raise ErreurDav("Le compte DAV de cet agenda a été retiré.")
        secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
        sortie = []
        async with carnet.client(compte.identifiant, secret, compte.tls_verifier) as cl:
            for r in await lire_caldav(cl, source.url, debut, fin):
                for o in ical.occurrences(r["ics"], debut, fin):
                    sortie.append({**o, "href": r["href"], "etag": r["etag"]})
        return sortie
    except ical.ErreurIcal as e:
        raise ErreurDav(str(e)) from e


async def synchroniser_source(db, source, *, maintenant: datetime | None = None) -> dict:
    """Remplace la copie locale d'UNE source. Lève ErreurDav (motif lisible) — la copie reste alors intacte."""
    from models.agenda import AgendaEvenement
    from services.agenda import jalons
    debut, fin = fenetre(maintenant)
    # D5b : les jalons des dossiers sont écrits AVANT la relecture — ils reviennent ainsi dans la copie
    # locale comme n'importe quel rendez-vous de l'agenda, une seule fois. Un refus n'empêche pas la relecture.
    avertissement = None
    try:
        await jalons.publier(db, source, maintenant=maintenant)
    except ErreurDav as e:
        avertissement = f"Jalons des dossiers non publiés : {e}"
        log.warning("Publication des jalons échouée", source=str(source.id), erreur=str(e))
    occs = await evenements_de(db, source, debut, fin)
    await db.execute(delete(AgendaEvenement).where(AgendaEvenement.source_id == source.id))
    for o in occs:
        db.add(AgendaEvenement(source_id=source.id, utilisateur_id=source.utilisateur_id, uid=o["uid"],
                               occurrence=o["occurrence"], href=o.get("href"), etag=o.get("etag"), titre=o["titre"],
                               debut=o["debut"], fin=o["fin"], journee=o["journee"], recurrent=o["recurrent"],
                               lieu=o["lieu"], description=o["description"],
                               participants=o.get("participants") or None))
    source.derniere_synchro, source.erreur = maintenant or datetime.now(timezone.utc), avertissement
    await db.commit()
    log.info("Agenda synchronisé", source=str(source.id), type=source.type, evenements=len(occs))
    return {"evenements": len(occs)}


async def synchroniser(source_id: uuid.UUID) -> dict:
    """Synchro d'une source dans sa propre session ; un échec est noté sur la source, puis relevé."""
    from models.agenda import AgendaSource
    async with AsyncSessionLocal() as db:
        source = await db.get(AgendaSource, source_id)
        if source is None or not source.actif:
            return {"ignore": True}
        try:
            return await synchroniser_source(db, source)
        except ErreurDav as e:
            await db.rollback()
            source = await db.get(AgendaSource, source_id)
            if source is not None:
                source.erreur, source.derniere_synchro = str(e), datetime.now(timezone.utc)
                await db.commit()
            raise


# ─── Tâche durable + planificateur (worker) ───────────────────────────────────────────

from services.job_worker import JobContext, register  # noqa: E402


@register("agenda_synchro")
async def handler_agenda_synchro(ctx: JobContext) -> dict:
    return await synchroniser(uuid.UUID(ctx.parametres["source_id"]))


async def demander(db, source) -> bool:
    """Met une synchro en file pour cette source (sauf si une attend déjà). Ne commite pas."""
    from services import job_worker
    deja = (await db.execute(text(
        "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'agenda_synchro' "
        "AND parametres->>'source_id' = :sid LIMIT 1"), {"sid": str(source.id)})).scalar()
    if deja:
        return False
    await job_worker.enqueue(db, "agenda_synchro", {"source_id": str(source.id), "cible": source.libelle})
    return True


async def planifier() -> int:
    from models.agenda import AgendaSource
    maintenant = datetime.now(timezone.utc)
    n = 0
    async with AsyncSessionLocal() as db:
        if not (await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK})).scalar():
            return 0
        for s in (await db.execute(select(AgendaSource).where(AgendaSource.actif.is_(True)))).scalars().all():
            if s.derniere_synchro and s.derniere_synchro > maintenant - timedelta(minutes=max(5, s.intervalle_minutes)):
                continue
            if await demander(db, s):
                n += 1
        await db.commit()
    return n


async def planificateur() -> None:
    """Boucle du worker : une passe par minute ; une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(150)
    while True:
        try:
            await planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification de la synchro des agendas échouée", erreur=str(e))
        await asyncio.sleep(60)
