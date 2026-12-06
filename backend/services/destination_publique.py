"""
Garde « destination publique » — refuse qu'une URL saisie par un utilisateur fasse
interroger le RÉSEAU LOCAL par le backend (SSRF).
=====================================================================================
Un flux RSS est une URL libre. Sans garde, `http://192.168.42.200:5000/…` (NAS),
`http://backend:8000/api/…` ou `http://127.0.0.1:…` serait appelé PAR le serveur, depuis
l'intérieur du LAN — et la réponse (ou son message d'erreur) renvoyée à l'écran.

Règle (décision du 31/10/2026) : **toute adresse non publique est refusée**. Seule exception :
la liste blanche `reseau_hotes_autorises` (Paramètres, admin ; hôtes ou IP séparés par des virgules,
vide par défaut) — le NAS lui-même héberge IMAP / CalDAV. Le contrôle porte sur
TOUTES les adresses que le nom résout, et il est rejoué à chaque saut de redirection
(crochet httpx `request`) : un flux public qui redirige vers le LAN est refusé aussi.

Liste blanche `hôte:port` : une entrée peut porter un port (`nas.local:5006`, `[::1]:993` pour une IPv6) ;
sans port, tous les ports de l'hôte restent autorisés (les entrées existantes ne changent pas de sens).

Rebinding DNS — IP ÉPINGLÉE : vérifier un nom puis laisser la bibliothèque le re-résoudre à la connexion
laisserait un DNS hostile répondre « publique » la 1re fois, « LAN » la 2e. La connexion se fait donc
sur l'adresse DÉJÀ validée, jamais sur le nom :
  - httpx (DAV, iCal, RSS, désinscription, WebDAV, liens officiels) : `TransportEpingle`, un transport dont
    le « backend réseau » httpcore résout, valide ET connecte dans le même geste (`connect_tcp`). Le nom
    reste celui de l'URL pour l'en-tête `Host` et le TLS (SNI + vérification du certificat), puisque
    httpcore ne remplace que l'adresse de la socket. Le crochet `crochet_requete` reste posé : il refuse
    tôt (et sur les transports simulés des tests) ; le transport est la barrière qui fait foi, redirections
    comprises (chaque saut ouvre sa propre connexion).
  - IMAP/SMTP : `services/mail/epinglage.py` (sous-classes de imaplib/smtplib qui se connectent à l'IP).
NAT64 / IPv4 « mappée » : le test porte sur l'IPv4 embarquée (voir `_publique`) ; 6to4 et Teredo sont refusés.

Deux limites ASSUMÉES :
  - `TransportEpingle` ignore l'environnement (`trust_env=False`) : ni proxy, ni `SSL_CERT_FILE` / `SSL_CERT_DIR`.
    Une autorité de certification interne fournie par cette variable n'est donc PAS reconnue par ces clients
    (le certificat serait refusé) ; pour un serveur du LAN à certificat privé, cocher « certificat auto-signé
    accepté » sur la source ou le compte concerné.
  - Une adresse IP en liste blanche reste atteignable si un DNS attaquant fait pointer un nom vers elle : c'est la
    logique même de la liste blanche (on autorise cette adresse, pas un nom). Le port est respecté (`hôte:port`).
"""

import asyncio
import ipaddress
import re
import socket

import httpcore
import httpx

from logger import get_logger

log = get_logger(__name__)

_SCHEMAS = ("http", "https")

# Message UNIQUE montré à l'utilisateur pour tout hôte refusé, introuvable ou muet : distinguer les
# trois ferait du serveur un scanneur de ports du LAN. Le détail ne va qu'au journal.
MESSAGE_UNIFORME = "Connexion impossible."


class DestinationInterdite(ValueError):
    """L'URL vise une adresse non publique (LAN, boucle locale, lien local…) ou un schéma exotique."""


_NAT64 = ipaddress.ip_network("64:ff9b::/96")          # RFC 6052 : IPv4 dans les 32 derniers bits
_NAT64_LOCAL = ipaddress.ip_network("64:ff9b:1::/48")   # RFC 8215 : usage local, jamais « le web public »
# Tunnels qui encapsulent une IPv4 : 6to4 (2002::/16) et Teredo (2001::/32) n'ont aucune raison de viser un
# serveur public ici, et l'IPv4 qu'ils portent pourrait être celle du LAN : refusés d'office.
_TUNNELS = (ipaddress.ip_network("2002::/16"), ipaddress.ip_network("2001::/32"))


def _ipv4_embarquees(ip: ipaddress.IPv6Address) -> list[ipaddress.IPv4Address]:
    """Les IPv4 portées par une IPv6 « mappée » (::ffff:a.b.c.d) ou NAT64 ; [] pour une IPv6 ordinaire."""
    if ip.ipv4_mapped:
        return [ip.ipv4_mapped]
    brut = ip.packed
    if ip in _NAT64:
        return [ipaddress.IPv4Address(brut[12:16])]
    if ip in _NAT64_LOCAL:
        # Préfixe /48 de la RFC 6052 : octets 6-7 puis 9-10 (l'octet 8 est réservé), et, par prudence,
        # les 32 derniers bits (certaines passerelles les placent là) : refusé si l'une des deux est privée.
        return [ipaddress.IPv4Address(brut[6:8] + brut[9:11]), ipaddress.IPv4Address(brut[12:16])]
    return []


def _publique(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    # ::ffff:192.168.1.1 et 64:ff9b::c0a8:101 sont des IPv4 déguisées : on juge l'IPv4 embarquée.
    if isinstance(ip, ipaddress.IPv6Address):
        if any(ip in reseau for reseau in _TUNNELS):
            return False
        embarquees = _ipv4_embarquees(ip)
        if embarquees:
            return all(_publique(v4) for v4 in embarquees)
    return ip.is_global and not ip.is_multicast


async def _resoudre(hote: str, port: int) -> set[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(hote, port, type=socket.SOCK_STREAM)
    # sockaddr[0] ; une IPv6 lien-local peut porter un « %zone » qu'ipaddress refuse.
    return {info[4][0].split("%")[0] for info in infos}


def _normaliser(hote: str) -> str:
    return hote.strip().lower().strip("[]")


_PORT = re.compile(r"^(?P<hote>\[[^\]]+\]|[^:\[\]]+):(?P<port>\d{1,5})$")


def _regles() -> dict[str, set[int] | None]:
    """
    Liste blanche LAN (réglage `reseau_hotes_autorises`, lu à chaud ; virgules, point-virgules ou espaces).
    hôte → None (tous les ports) ou l'ensemble des ports autorisés (`hote:port`). Une entrée sans port
    l'emporte sur les entrées avec port du même hôte.
    """
    from services import runtime_config
    brut = runtime_config.effective("reseau_hotes_autorises") or ""
    regles: dict[str, set[int] | None] = {}
    for entree in re.split(r"[,;\s]+", brut):
        if not entree.strip():
            continue
        m = _PORT.match(entree.strip())
        if not m:
            regles[_normaliser(entree)] = None
            continue
        hote = _normaliser(m.group("hote"))
        if hote in regles and regles[hote] is None:
            continue
        regles.setdefault(hote, set()).add(int(m.group("port")))  # type: ignore[union-attr]
    return regles


def hotes_autorises() -> set[str]:
    """Les hôtes de la liste blanche (tous ports confondus)."""
    return set(_regles())


def _autorise(hote: str, port: int | None, regles: dict[str, set[int] | None]) -> bool:
    """Vrai si `hote` (déjà normalisé) est en liste blanche pour ce port. Port inconnu + entrée restreinte : refus."""
    if hote not in regles:
        return False
    ports = regles[hote]
    return ports is None or (port is not None and port in ports)


def _juger(hote: str, adresses: set[str], regles: dict[str, set[int] | None], port: int | None = None) -> str:
    """Valide TOUTES les adresses du nom ; rend celle à laquelle se connecter (IPv4 d'abord)."""
    if not adresses:
        raise DestinationInterdite(f"nom « {hote} » introuvable")
    for a in adresses:
        if _autorise(_normaliser(a), port, regles):
            continue
        if not _publique(ipaddress.ip_address(a)):
            raise DestinationInterdite(
                f"« {hote} » mène au réseau local ({a}) : refusé par sécurité")
    return sorted(adresses, key=lambda a: (":" in a, a))[0]


def _litterale(hote: str) -> bool:
    try:
        ipaddress.ip_address(hote)
        return True
    except ValueError:
        return False


async def verifier_hote(hote: str, port: int) -> str | None:
    """
    Lève `DestinationInterdite` si `hote` (nom ou IP) ne mène pas exclusivement à des adresses publiques.
    Un hôte (ou une adresse) de la liste blanche (pour ce port) passe sans autre contrôle. Sert aux protocoles
    hors HTTP (IMAP, SMTP) ; `verifier_url` s'appuie dessus.
    Rend l'adresse VALIDÉE à laquelle se connecter (épinglage anti-rebinding), ou None si rien à épingler
    (hôte en liste blanche, ou IP littérale : on se connecte tel quel).
    """
    hote = _normaliser(hote or "")
    if not hote:
        raise DestinationInterdite("hôte vide")
    regles = _regles()
    if _autorise(hote, port, regles):
        return None
    if _litterale(hote):
        _juger(hote, {hote}, regles, port)
        return None
    try:
        adresses = await _resoudre(hote, port)
    except (socket.gaierror, OSError) as e:
        raise DestinationInterdite(f"nom « {hote} » introuvable") from e
    return _juger(hote, adresses, regles, port)


def verifier_hote_sync(hote: str, port: int) -> str | None:
    """Même contrôle (et même retour) que `verifier_hote`, pour le code SYNCHRONE exécuté dans un thread."""
    hote = _normaliser(hote or "")
    if not hote:
        raise DestinationInterdite("hôte vide")
    regles = _regles()
    if _autorise(hote, port, regles):
        return None
    if _litterale(hote):
        _juger(hote, {hote}, regles, port)
        return None
    try:
        adresses = _resoudre_sync(hote, port)
    except OSError as e:
        raise DestinationInterdite(f"nom « {hote} » introuvable") from e
    return _juger(hote, adresses, regles, port)


def _resoudre_sync(hote: str, port: int) -> set[str]:
    infos = socket.getaddrinfo(hote, port, type=socket.SOCK_STREAM)
    return {info[4][0].split("%")[0] for info in infos}


async def verifier_url(url: str | httpx.URL) -> None:
    """Lève `DestinationInterdite` si `url` ne vise pas exclusivement des adresses publiques."""
    u = httpx.URL(str(url))
    if u.scheme not in _SCHEMAS:
        raise DestinationInterdite(f"schéma « {u.scheme} » refusé (http ou https seulement)")
    if not u.host:
        raise DestinationInterdite("URL sans hôte")
    await verifier_hote(u.host, u.port or (443 if u.scheme == "https" else 80))


async def crochet_requete(request: httpx.Request) -> None:
    """Crochet httpx `event_hooks={"request": [...]}` — appelé avant CHAQUE requête, redirections comprises."""
    await verifier_url(request.url)


class _ReseauEpingle(httpcore.AsyncNetworkBackend):
    """
    Backend réseau httpcore : au moment de la connexion, résout le nom, valide les adresses et se connecte à
    l'IP validée — la même qu'on a jugée, donc aucun rebinding possible entre contrôle et connexion. Le nom
    d'origine reste utilisé par httpcore pour le TLS (SNI, certificat) et par httpx pour `Host`.
    """

    def __init__(self) -> None:
        self._reel = httpcore.AnyIOBackend()

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            ip = await verifier_hote(host, port)
        except DestinationInterdite as e:
            log.warning("Connexion refusée par le garde réseau (transport épinglé)", motif=str(e))
            raise httpcore.ConnectError(MESSAGE_UNIFORME) from e
        return await self._reel.connect_tcp(ip or host, port, timeout=timeout, local_address=local_address,
                                            socket_options=socket_options)

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise httpcore.ConnectError(MESSAGE_UNIFORME)   # jamais de socket Unix pour une destination « publique »

    async def sleep(self, seconds: float) -> None:
        await self._reel.sleep(seconds)


class TransportEpingle(httpx.AsyncHTTPTransport):
    """
    Transport httpx qui ne se connecte qu'à une adresse validée (voir le docstring du module).
    À passer en `transport=` d'un `httpx.AsyncClient` ; `verify` remplace celui du client (ignoré dès
    qu'un transport est fourni). Pas de proxy d'environnement : la sortie est directe.
    """

    def __init__(self, verify: bool = True, **kw) -> None:
        super().__init__(verify=verify, trust_env=False, **kw)
        limites = kw.get("limits", httpx.Limits(max_connections=100, max_keepalive_connections=20,
                                                keepalive_expiry=5.0))
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=httpx.create_ssl_context(verify=verify, trust_env=False),
            max_connections=limites.max_connections,
            max_keepalive_connections=limites.max_keepalive_connections,
            keepalive_expiry=limites.keepalive_expiry,
            http1=True, http2=False, network_backend=_ReseauEpingle())


def transport_garde(verify: bool = True) -> TransportEpingle:
    """Transport « destination publique, IP épinglée » pour tout client httpx qui sort vers une URL libre."""
    return TransportEpingle(verify=verify)
