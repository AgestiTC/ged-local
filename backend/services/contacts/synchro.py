"""
Synchro des carnets CardDAV → `contacts_cache` — plan mails/agenda, D4 (25/11/2026)
==================================================================================
Pour chaque compte DAV qui a des carnets (découverts par « Tester », D1) : une requête REPORT par
carnet, puis la copie locale est mise au niveau (ajout, mise à jour si l'ETag change, retrait de ce
qui a disparu du serveur). Lecture seule côté serveur. Tâche `contacts_synchro` (io), planifiée
toutes les 15 minutes, et « Synchroniser maintenant » sur l'écran Contacts.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, text

from database import AsyncSessionLocal
from logger import get_logger
from services import crypto
from services.dav import carnet, vcard
from services.dav.client import ErreurDav

log = get_logger(__name__)

INTERVALLE_MINUTES = 15
_LOCK = 724100611   # verrou d'avis : un seul processus planifie


def carnets_de(compte) -> list[dict]:
    return [c for c in (compte.collections or []) if c.get("type") == "carnet" and c.get("url")]


def texte_recherche(fiche: dict) -> str:
    """« nom organisation e-mails téléphones(normalisés) » en minuscules, pour une recherche ILIKE. PURE."""
    morceaux = [fiche.get("nom_affiche"), fiche.get("organisation"), *(fiche.get("emails") or []),
                *(fiche.get("telephones") or []),
                *(vcard.normaliser_telephone(t) for t in fiche.get("telephones") or [])]
    return " ".join(m for m in morceaux if m).lower()


def appliquer(contact, fiche: dict, *, vcard_texte: str, etag: str | None, maintenant: datetime) -> None:
    """Recopie une fiche lue dans la ligne du cache."""
    contact.uid = fiche.get("uid")
    contact.nom_affiche = fiche["nom_affiche"]
    contact.nom, contact.prenom = fiche.get("nom") or None, fiche.get("prenom") or None
    contact.organisation = fiche.get("organisation") or None
    contact.emails, contact.telephones = fiche.get("emails") or [], fiche.get("telephones") or []
    contact.adresses = fiche.get("adresses") or []
    contact.anniversaire, contact.note = fiche.get("anniversaire"), fiche.get("note") or None
    contact.recherche = texte_recherche(fiche)
    contact.vcard, contact.etag, contact.synchro_le = vcard_texte, etag, maintenant


async def synchroniser_compte(db, compte, *, transport=None) -> dict:
    """Met la copie locale d'UN compte au niveau du serveur. Lève `ErreurDav` (motif lisible)."""
    from models.contacts import ContactCache
    maintenant = datetime.now(timezone.utc)
    carnets = carnets_de(compte)
    try:
        secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
    except crypto.CleChangee as e:     # ce compte seul est en erreur
        raise ErreurDav(crypto.MESSAGE_CLE_CHANGEE) from e
    existants = {c.href: c for c in (await db.execute(
        select(ContactCache).where(ContactCache.dav_compte_id == compte.id))).scalars().all()}
    vus: set[str] = set()
    ajoutes = modifies = 0
    async with carnet.client(compte.identifiant, secret, compte.tls_verifier, transport) as cl:
        for col in carnets:
            for f in await carnet.lister(cl, col["url"]):
                vus.add(f["href"])
                c = existants.get(f["href"])
                if c is not None and c.etag and c.etag == f["etag"]:
                    continue
                fiche = vcard.lire(f["vcard"])
                if c is None:
                    c = ContactCache(utilisateur_id=compte.utilisateur_id, dav_compte_id=compte.id,
                                     carnet_url=col["url"], carnet_nom=col.get("nom"), href=f["href"])
                    db.add(c)
                    ajoutes += 1
                else:
                    modifies += 1
                c.carnet_url, c.carnet_nom = col["url"], col.get("nom")
                appliquer(c, fiche, vcard_texte=f["vcard"], etag=f["etag"], maintenant=maintenant)
    disparus = [c.id for href, c in existants.items() if href not in vus]
    if disparus:
        await db.execute(delete(ContactCache).where(ContactCache.id.in_(disparus)))
    compte.contacts_synchro_le, compte.contacts_erreur = maintenant, None
    await db.commit()
    stats = {"carnets": len(carnets), "ajoutes": ajoutes, "modifies": modifies, "retires": len(disparus)}
    log.info("Contacts synchronisés", compte=str(compte.id), **stats)
    return stats


async def synchroniser(compte_id: uuid.UUID) -> dict:
    """Synchro d'un compte dans sa propre session ; un échec est noté sur le compte, puis relevé."""
    from models.dav import DavCompte
    async with AsyncSessionLocal() as db:
        compte = await db.get(DavCompte, compte_id)
        if compte is None:
            return {"ignore": True}
        try:
            return await synchroniser_compte(db, compte)
        except ErreurDav as e:
            await db.rollback()
            compte = await db.get(DavCompte, compte_id)
            if compte is not None:
                compte.contacts_erreur = str(e)
                compte.contacts_synchro_le = datetime.now(timezone.utc)
                await db.commit()
            raise


# ─── Tâche durable + planificateur (worker) ───────────────────────────────────────────

from services.job_worker import JobContext, register  # noqa: E402


@register("contacts_synchro")
async def handler_contacts_synchro(ctx: JobContext) -> dict:
    return await synchroniser(uuid.UUID(ctx.parametres["compte_id"]))


async def deja_en_file(db, compte_id) -> bool:
    return bool((await db.execute(text(
        "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'contacts_synchro' "
        "AND parametres->>'compte_id' = :cid LIMIT 1"), {"cid": str(compte_id)})).scalar())


async def demander(db, compte) -> bool:
    """Met une synchro en file pour ce compte (sauf si une attend déjà). Ne commite pas."""
    from services import job_worker
    if await deja_en_file(db, compte.id):
        return False
    await job_worker.enqueue(db, "contacts_synchro", {"compte_id": str(compte.id), "cible": compte.libelle})
    return True


async def planifier() -> int:
    """Une synchro pour chaque compte avec carnets dont l'intervalle est écoulé."""
    from models.dav import DavCompte
    maintenant = datetime.now(timezone.utc)
    n = 0
    async with AsyncSessionLocal() as db:
        if not (await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK})).scalar():
            return 0
        for c in (await db.execute(select(DavCompte))).scalars().all():
            if not carnets_de(c):
                continue
            if c.contacts_synchro_le and c.contacts_synchro_le > maintenant - timedelta(minutes=INTERVALLE_MINUTES):
                continue
            if await demander(db, c):
                n += 1
        await db.commit()
    return n


async def planificateur() -> None:
    """Boucle du worker : une passe par minute ; une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(120)
    while True:
        try:
            await planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification de la synchro des contacts échouée", erreur=str(e))
        await asyncio.sleep(60)
