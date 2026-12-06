"""
Client CalDAV / CardDAV minimal — découverte des collections (étape D1, 25/11/2026)
=================================================================================
Trois PROPFIND, dans l'ordre que prévoient les RFC 4791 (CalDAV) et 6352 (CardDAV) :
1. l'adresse donnée → `current-user-principal` (qui suis-je sur ce serveur ?) ;
2. le principal → `calendar-home-set` / `addressbook-home-set` (où sont mes collections ?) ;
3. le « home » en profondeur 1 → les agendas (composants VEVENT / VTODO) et carnets d'adresses.
Un serveur qui saute une étape (adresse donnée = déjà le home) est toléré : on retombe sur
l'adresse fournie.

Pas de bibliothèque CalDAV : `httpx` (déjà là) et `xml.etree` suffisent pour la découverte ; la
lecture des événements (étape D5) dira s'il en faut une. Les réponses sont BORNÉES en taille : le
serveur est choisi par l'utilisateur, on ne lit pas sans limite ce qu'il renvoie.
Les fonctions `analyser_*` sont PURES (testées sur des réponses enregistrées).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

import httpx

from logger import get_logger
from services.destination_publique import (MESSAGE_UNIFORME, DestinationInterdite, crochet_requete,
                                           transport_garde)
from utils.erreurs import motif

log = get_logger(__name__)

DAV, CALDAV, CARDDAV = "DAV:", "urn:ietf:params:xml:ns:caldav", "urn:ietf:params:xml:ns:carddav"
NS = {"d": DAV, "c": CALDAV, "card": CARDDAV}
TAILLE_MAX = 2_000_000
DELAI_S = 15.0

_CORPS_PRINCIPAL = ('<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:">'
                    '<d:prop><d:current-user-principal/></d:prop></d:propfind>').encode()
_CORPS_HOME = ('<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" '
               'xmlns:c="urn:ietf:params:xml:ns:caldav" xmlns:card="urn:ietf:params:xml:ns:carddav">'
               '<d:prop><c:calendar-home-set/><card:addressbook-home-set/></d:prop></d:propfind>').encode()
_CORPS_COLLECTIONS = ('<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" '
                      'xmlns:c="urn:ietf:params:xml:ns:caldav">'
                      '<d:prop><d:resourcetype/><d:displayname/><c:supported-calendar-component-set/>'
                      '</d:prop></d:propfind>').encode()


class ErreurDav(Exception):
    """Échec lisible (français), prêt à afficher."""


class ErreurMethode(ErreurDav):
    """HTTP 405 : l'adresse existe mais n'accepte pas PROPFIND — typiquement la barre finale oubliée
    (Synology DSM : `/caldav` → 405, `/caldav/` → CalDAV). Permet un second essai ciblé."""


def avec_barre(url: str) -> str | None:
    """L'adresse avec la barre finale du chemin, ou None si elle l'a déjà. PURE."""
    debut, sep, requete = url.partition("?")
    if debut.endswith("/"):
        return None
    return debut + "/" + (sep + requete if sep else "")


@dataclass(frozen=True)
class Collection:
    type: str            # "agenda" | "carnet"
    nom: str
    url: str
    composants: tuple[str, ...] = ()   # VEVENT, VTODO… (agendas seulement)

    def dict(self) -> dict:
        d = asdict(self)
        d["composants"] = list(self.composants)
        return d


# ─── Analyse (pure) ───────────────────────────────────────────────────────────────────

def _xml(corps: bytes) -> ET.Element:
    try:
        return ET.fromstring(corps)
    except ET.ParseError as e:
        raise ErreurDav(f"Réponse illisible du serveur (XML invalide : {e}).") from e


def analyser_lien(corps: bytes, prop: str, base: str) -> str | None:
    """Le premier `<d:href>` sous la propriété `prop` (chemin relatif à `d:response`), en absolu."""
    for rep in _xml(corps).iterfind("d:response", NS):
        for elem in rep.iterfind(f"{prop}/d:href", NS):
            if elem.text and elem.text.strip():
                return urljoin(base, elem.text.strip())
    return None


def analyser_collections(corps: bytes, base: str) -> list[Collection]:
    """Agendas et carnets d'une réponse PROPFIND (profondeur 1) ; le reste (dossiers, home) est ignoré."""
    resultat: list[Collection] = []
    for rep in _xml(corps).iterfind("d:response", NS):
        href = (rep.findtext("d:href", default="", namespaces=NS) or "").strip()
        if not href:
            continue
        for propstat in rep.iterfind("d:propstat", NS):
            if "200" not in (propstat.findtext("d:status", default="", namespaces=NS) or ""):
                continue
            prop = propstat.find("d:prop", NS)
            types = prop.find("d:resourcetype", NS) if prop is not None else None
            if types is None:
                continue
            nom = (prop.findtext("d:displayname", default="", namespaces=NS) or "").strip()
            url = urljoin(base, href)
            nom = nom or href.rstrip("/").rsplit("/", 1)[-1]
            if types.find("c:calendar", NS) is not None:
                comps = tuple(c.get("name") for c in prop.iterfind("c:supported-calendar-component-set/c:comp", NS)
                              if c.get("name"))
                resultat.append(Collection("agenda", nom, url, comps or ("VEVENT",)))
            elif types.find("card:addressbook", NS) is not None:
                resultat.append(Collection("carnet", nom, url))
    return resultat


# ─── Réseau ───────────────────────────────────────────────────────────────────────────

def _message_erreur(exc: Exception) -> str:
    # Connexion impossible (refusée, délai, hôte inconnu) : UNE phrase, pour ne pas servir de scanneur.
    certificat = "certificate" in str(exc).lower() or "CERTIFICATE_VERIFY_FAILED" in str(exc)
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)) and not certificat:
        return MESSAGE_UNIFORME
    texte = str(exc)
    if "CERTIFICATE_VERIFY_FAILED" in texte or "certificate" in texte.lower():
        return ("Certificat du serveur refusé (auto-signé ?). Sur le réseau local, cochez « Certificat "
                "auto-signé accepté » pour ce compte.")
    return f"Serveur injoignable : {motif(exc)}"


async def _propfind(client: httpx.AsyncClient, url: str, profondeur: str, corps: bytes) -> bytes:
    try:
        async with client.stream("PROPFIND", url, content=corps, headers={
                "Depth": profondeur, "Content-Type": "application/xml; charset=utf-8"}) as rep:
            if rep.status_code in (401, 403):
                raise ErreurDav("Identifiant ou mot de passe refusé par le serveur.")
            if rep.status_code == 404:
                raise ErreurDav(f"Adresse introuvable sur le serveur : {url}")
            if rep.status_code == 405:
                raise ErreurMethode(f"Le serveur ne répond pas en CalDAV/CardDAV (HTTP 405) : {url} — "
                                    "vérifiez l'adresse (souvent une barre « / » finale manquante).")
            if rep.status_code != 207:
                raise ErreurDav(f"Le serveur ne répond pas en CalDAV/CardDAV (HTTP {rep.status_code}) : {url}")
            lu = bytearray()
            async for morceau in rep.aiter_bytes():
                lu.extend(morceau)
                if len(lu) > TAILLE_MAX:
                    raise ErreurDav("Réponse du serveur trop volumineuse.")
            return bytes(lu)
    except httpx.HTTPError as e:
        raise ErreurDav(_message_erreur(e)) from e


async def decouvrir(url: str, identifiant: str, secret: str | None, verifier_tls: bool = True,
                    transport: httpx.AsyncBaseTransport | None = None) -> list[Collection]:
    """Les collections visibles depuis `url` (agendas ET carnets : un même serveur peut servir les deux)."""
    return (await decouvrir_adresse(url, identifiant, secret, verifier_tls, transport))[1]


async def decouvrir_adresse(url: str, identifiant: str, secret: str | None, verifier_tls: bool = True,
                            transport: httpx.AsyncBaseTransport | None = None) -> tuple[str, list[Collection]]:
    """
    Comme `decouvrir`, mais rend aussi l'adresse qui a RÉPONDU. Si la première renvoie 405 et n'a pas de
    barre finale, on réessaie UNE fois avec la barre (`/caldav` → `/caldav/`, piège du Synology) : l'appelant
    peut alors corriger l'adresse enregistrée. Aucun autre code ne déclenche de second essai.
    """
    if not url.lower().startswith(("http://", "https://")):
        raise ErreurDav("Adresse http:// ou https:// attendue.")
    try:
        return await _decouvrir(url, identifiant, secret, verifier_tls, transport)
    except DestinationInterdite as e:
        log.warning("Découverte CalDAV refusée par le garde réseau", motif=str(e))
        raise ErreurDav(MESSAGE_UNIFORME) from e


async def _decouvrir(url: str, identifiant: str, secret: str | None, verifier_tls: bool,
                     transport: httpx.AsyncBaseTransport | None) -> tuple[str, list[Collection]]:
    # Garde anti-SSRF rejoué à chaque requête, redirections comprises (liste blanche : `reseau_hotes_autorises`).
    async with httpx.AsyncClient(auth=(identifiant, secret or ""), verify=verifier_tls, timeout=DELAI_S,
                                 follow_redirects=True, transport=transport or transport_garde(verifier_tls),
                                 event_hooks={"request": [crochet_requete]}) as client:
        try:
            corps = await _propfind(client, url, "0", _CORPS_PRINCIPAL)
        except ErreurMethode:
            corrigee = avec_barre(url)
            if corrigee is None:
                raise
            corps = await _propfind(client, corrigee, "0", _CORPS_PRINCIPAL)
            url = corrigee
        principal = analyser_lien(corps, "d:propstat/d:prop/d:current-user-principal", url) or url
        corps_home = await _propfind(client, principal, "0", _CORPS_HOME)
        homes = [h for h in (analyser_lien(corps_home, "d:propstat/d:prop/c:calendar-home-set", principal),
                             analyser_lien(corps_home, "d:propstat/d:prop/card:addressbook-home-set", principal)) if h]
        vues: dict[str, Collection] = {}
        for home in dict.fromkeys(homes or [url]):
            for c in analyser_collections(await _propfind(client, home, "1", _CORPS_COLLECTIONS), home):
                vues.setdefault(c.url, c)
        return url, list(vues.values())
