"""
Amorçage de la liste blanche réseau `reseau_hotes_autorises` (étape 2 du plan cohérence/sécurité)
================================================================================================
Le garde anti-SSRF refuse tout hôte non public. Pour qu'un déploiement ne casse rien de ce que
l'administrateur a DÉJÀ configuré (boîtes IMAP/SMTP, comptes CalDAV/CardDAV, agendas iCal, wiki), la
première fois on y inscrit les hôtes non publics déjà enregistrés. Une seule fois (drapeau en table
`config`) et seulement si la liste est vide : ensuite, seuls les NOUVEAUX hôtes du LAN passent par
Paramètres › Authentification. Ne touche jamais à une liste déjà renseignée.
"""

import asyncio
import ipaddress
import time
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.config import Config

log = get_logger(__name__)

CLE = "reseau_hotes_autorises"
DRAPEAU = "reseau_hotes_autorises_seed_fait"


def _hote_de_url(url: str | None) -> str | None:
    try:
        return urlsplit((url or "").strip()).hostname
    except ValueError:
        return None


DELAI_HOTE_S = 3.0        # résolution d'un nom
DELAI_TOTAL_S = 15.0      # plafond de tout l'amorçage : le démarrage ne doit pas attendre un DNS muet


async def est_non_public(hote: str, delai: float = DELAI_HOTE_S) -> bool:
    """Vrai si l'hôte est une IP non publique, ou un nom qui résout (ou ne peut pas être résolu à temps)
    vers le LAN. Un nom qui résout vers une adresse publique n'est pas retenu ; un nom introuvable ou trop
    lent l'est (prudence : l'admin l'a configuré, mieux vaut ne rien casser au déploiement)."""
    from services import destination_publique as dp
    h = dp._normaliser(hote)
    if not h:
        return False
    try:
        return not dp._publique(ipaddress.ip_address(h))
    except ValueError:
        pass
    try:
        adresses = await asyncio.wait_for(asyncio.to_thread(dp._resoudre_sync, h, 443), delai)
    except (TimeoutError, asyncio.TimeoutError):
        log.warning("Amorçage réseau : résolution trop lente, hôte inscrit sans vérification", hote=h)
        return True
    except OSError:
        return True
    return any(not dp._publique(ipaddress.ip_address(a)) for a in adresses)


async def _hotes_enregistres(db: AsyncSession) -> list[str]:
    from models.agenda import AgendaSource
    from models.dav import DavCompte
    from models.mail import MailCompte
    from services import crypto

    hotes: list[str] = []
    for imap, smtp in (await db.execute(select(MailCompte.imap_hote, MailCompte.smtp_hote))).all():
        hotes += [imap or "", smtp or ""]
    for caldav, carddav in (await db.execute(select(DavCompte.url_caldav, DavCompte.url_carddav))).all():
        hotes += [_hote_de_url(caldav) or "", _hote_de_url(carddav) or ""]
    for url, chiffree, lecture in (await db.execute(select(
            AgendaSource.url, AgendaSource.url_chiffree, AgendaSource.url_lecture_chiffree))).all():
        hotes.append(_hote_de_url(url) or "")
        for c in (chiffree, lecture):
            if c:
                try:
                    hotes.append(_hote_de_url(crypto.decrypt(c)) or "")
                except crypto.CleChangee:
                    log.warning("Amorçage réseau : URL d'agenda illisible (clé de chiffrement changée), ignorée")
    # L'hôte BookStack n'est PAS amorcé : bookstack_service n'est pas derrière le garde (URL d'admin),
    # et l'inscrire élargirait la liste blanche pour les iCal et flux RSS (relecture sécurité, B3).
    return hotes


async def amorcer(db: AsyncSession) -> list[str] | None:
    """Rend les hôtes ajoutés (liste, éventuellement vide), ou None si l'amorçage a déjà eu lieu."""
    try:
        async with db.begin_nested():
            db.add(Config(cle=DRAPEAU, valeur="1"))
            await db.flush()
    except IntegrityError:
        return None            # déjà fait (ou fait par l'autre worker au même instant)
    actuelle = (await db.execute(select(Config).where(Config.cle == CLE))).scalar_one_or_none()
    if actuelle is not None and (actuelle.valeur or "").strip():
        await db.commit()      # liste déjà renseignée par l'admin : on n'y touche pas
        return []
    ajoutes: list[str] = []
    fin = time.monotonic() + DELAI_TOTAL_S
    for h in await _hotes_enregistres(db):
        h = h.strip().lower()
        if not h or h in ajoutes:
            continue
        reste = fin - time.monotonic()
        if reste <= 0:
            log.warning("Amorçage réseau : plafond de durée atteint, hôte inscrit sans vérification", hote=h)
            ajoutes.append(h)
        elif await est_non_public(h, min(DELAI_HOTE_S, reste)):
            ajoutes.append(h)
    if ajoutes:
        if actuelle is None:
            db.add(Config(cle=CLE, valeur=", ".join(ajoutes)))
        else:
            actuelle.valeur = ", ".join(ajoutes)
    await db.commit()
    log.info("Liste blanche réseau amorcée depuis la configuration existante", hotes=ajoutes)
    return ajoutes
