"""
Carnets d'adresses CardDAV — lire, écrire, supprimer une fiche — plan mails/agenda, D4 (25/11/2026)
==================================================================================================
Le serveur DAV (Synology Contacts, Radicale en repli) est la SOURCE : Matothèque n'en garde qu'une
copie pour chercher (`contacts_cache`). Toute écriture part au serveur d'abord, avec l'étiquette de
version (`ETag`) connue : si la fiche a changé ailleurs entre-temps (téléphone via DAVx⁵), le serveur
refuse (412) et on le dit, au lieu d'écraser la modification de l'autre.
"""
from __future__ import annotations

from urllib.parse import urljoin
from xml.etree import ElementTree as ET

import httpx

from logger import get_logger
from services.dav.client import DELAI_S, NS, ErreurDav, _message_erreur
from services.destination_publique import (MESSAGE_UNIFORME, DestinationInterdite, crochet_requete,
                                           transport_garde)

log = get_logger(__name__)

TAILLE_MAX = 20_000_000      # un carnet de quelques milliers de fiches avec photos

_CORPS_REPORT = ('<?xml version="1.0" encoding="utf-8"?>'
                 '<card:addressbook-query xmlns:d="DAV:" xmlns:card="urn:ietf:params:xml:ns:carddav">'
                 '<d:prop><d:getetag/><card:address-data/></d:prop></card:addressbook-query>').encode()


# Transport HTTP de remplacement (tests : faux serveur CardDAV en mémoire). None = réseau réel.
TRANSPORT: httpx.AsyncBaseTransport | None = None


class ConflitDav(ErreurDav):
    """La fiche a changé sur le serveur depuis la dernière synchro (412)."""


async def _garde(request: httpx.Request) -> None:
    """Garde anti-SSRF (rejouée à chaque redirection). Un refus devient une erreur de connexion ordinaire,
    donc le même message qu'un serveur injoignable (« Connexion impossible. »)."""
    try:
        await crochet_requete(request)
    except DestinationInterdite as e:
        log.warning("CalDAV/CardDAV refusé par le garde réseau", motif=str(e))
        raise httpx.ConnectError(MESSAGE_UNIFORME, request=request) from e


def client(identifiant: str, secret: str | None, verifier_tls: bool = True,
           transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    return httpx.AsyncClient(auth=(identifiant, secret or ""), verify=verifier_tls, timeout=DELAI_S,
                             follow_redirects=True, transport=transport or TRANSPORT or transport_garde(verifier_tls),
                             event_hooks={"request": [_garde]})


def analyser_report(corps: bytes, base: str) -> list[dict]:
    """Réponse 207 d'un addressbook-query → [{href (absolu), etag, vcard}]. PURE."""
    try:
        racine = ET.fromstring(corps)
    except ET.ParseError as e:
        raise ErreurDav(f"Réponse illisible du serveur (XML invalide : {e}).") from e
    fiches = []
    for rep in racine.iterfind("d:response", NS):
        href = (rep.findtext("d:href", default="", namespaces=NS) or "").strip()
        for propstat in rep.iterfind("d:propstat", NS):
            if "200" not in (propstat.findtext("d:status", default="", namespaces=NS) or ""):
                continue
            vcard = propstat.findtext("d:prop/card:address-data", default="", namespaces=NS) or ""
            etag = (propstat.findtext("d:prop/d:getetag", default="", namespaces=NS) or "").strip()
            if href and "BEGIN:VCARD" in vcard.upper():
                fiches.append({"href": urljoin(base, href), "etag": etag or None, "vcard": vcard})
    return fiches


async def lister(c: httpx.AsyncClient, url_carnet: str) -> list[dict]:
    """Toutes les fiches d'un carnet, en une requête REPORT."""
    try:
        async with c.stream("REPORT", url_carnet, content=_CORPS_REPORT, headers={
                "Depth": "1", "Content-Type": "application/xml; charset=utf-8"}) as rep:
            if rep.status_code in (401, 403):
                raise ErreurDav("Identifiant ou mot de passe refusé par le serveur.")
            if rep.status_code == 404:
                raise ErreurDav(f"Carnet introuvable sur le serveur : {url_carnet}")
            if rep.status_code != 207:
                raise ErreurDav(f"Le serveur refuse la lecture du carnet (HTTP {rep.status_code}).")
            lu = bytearray()
            async for morceau in rep.aiter_bytes():
                lu.extend(morceau)
                if len(lu) > TAILLE_MAX:
                    raise ErreurDav("Carnet trop volumineux pour être relu d'un coup.")
    except httpx.HTTPError as e:
        raise ErreurDav(_message_erreur(e)) from e
    return analyser_report(bytes(lu), url_carnet)


def _verifier(rep: httpx.Response, quoi: str) -> None:
    if rep.status_code == 412:
        raise ConflitDav("Cette fiche a été modifiée ailleurs (téléphone ?) depuis la dernière synchronisation : "
                         "synchronisez, puis recommencez.")
    if rep.status_code in (401, 403):
        raise ErreurDav("Le serveur refuse l'écriture (identifiant, ou carnet en lecture seule).")
    if rep.status_code >= 300 and not (quoi == "suppression" and rep.status_code == 404):
        raise ErreurDav(f"Le serveur refuse la {quoi} (HTTP {rep.status_code}).")


async def ecrire(c: httpx.AsyncClient, url_fiche: str, vcard: str, etag: str | None,
                 type_contenu: str = "text/vcard; charset=utf-8", *, forcer: bool = False) -> str | None:
    """Crée (etag=None : jamais d'écrasement) ou modifie (etag connu) une ressource DAV — fiche vCard ou,
    avec `type_contenu="text/calendar; charset=utf-8"`, événement d'agenda (D5). Rend le nouvel ETag.
    `forcer=True` : écrit sans condition — réservé aux ressources dont Matothèque est la seule source
    (jalons publiés, D5b), où la copie de Matothèque fait foi."""
    entetes = {"Content-Type": type_contenu}
    if not forcer:
        entetes["If-Match" if etag else "If-None-Match"] = etag or "*"
    try:
        rep = await c.put(url_fiche, content=vcard.encode("utf-8"), headers=entetes)
    except httpx.HTTPError as e:
        raise ErreurDav(_message_erreur(e)) from e
    _verifier(rep, "modification" if etag else "création")
    return rep.headers.get("ETag")


async def supprimer(c: httpx.AsyncClient, url_fiche: str, etag: str | None) -> None:
    try:
        rep = await c.delete(url_fiche, headers={"If-Match": etag} if etag else {})
    except httpx.HTTPError as e:
        raise ErreurDav(_message_erreur(e)) from e
    _verifier(rep, "suppression")


async def lire(c: httpx.AsyncClient, url_fiche: str) -> tuple[str, str | None]:
    """Le contenu ACTUEL d'une ressource DAV et son ETag (avant de la modifier : on part du serveur)."""
    try:
        rep = await c.get(url_fiche)
    except httpx.HTTPError as e:
        raise ErreurDav(_message_erreur(e)) from e
    if rep.status_code == 404:
        raise ErreurDav("Ce rendez-vous n'existe plus sur le serveur : synchronisez l'agenda.")
    if rep.status_code in (401, 403):
        raise ErreurDav("Identifiant ou mot de passe refusé par le serveur.")
    if rep.status_code >= 300:
        raise ErreurDav(f"Le serveur refuse la lecture (HTTP {rep.status_code}).")
    if len(rep.content) > TAILLE_MAX:
        raise ErreurDav("Ressource trop volumineuse.")
    return rep.content.decode("utf-8", errors="replace"), rep.headers.get("ETag")
