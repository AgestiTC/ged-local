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

Limite connue : entre notre résolution DNS et celle d'httpx, un serveur DNS hostile
pourrait changer de réponse (rebinding). Le risque est jugé faible ici (DNS local maîtrisé,
action déclenchée par un utilisateur connecté) ; le fermer demanderait d'épingler l'IP
dans le transport.
"""

import asyncio
import ipaddress
import re
import socket

import httpx

_SCHEMAS = ("http", "https")

# Message UNIQUE montré à l'utilisateur pour tout hôte refusé, introuvable ou muet : distinguer les
# trois ferait du serveur un scanneur de ports du LAN. Le détail ne va qu'au journal.
MESSAGE_UNIFORME = "Connexion impossible."


class DestinationInterdite(ValueError):
    """L'URL vise une adresse non publique (LAN, boucle locale, lien local…) ou un schéma exotique."""


def _publique(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    # ::ffff:192.168.1.1 est une adresse IPv4 déguisée : on juge l'IPv4.
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


async def _resoudre(hote: str, port: int) -> set[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(hote, port, type=socket.SOCK_STREAM)
    # sockaddr[0] ; une IPv6 lien-local peut porter un « %zone » qu'ipaddress refuse.
    return {info[4][0].split("%")[0] for info in infos}


def _normaliser(hote: str) -> str:
    return hote.strip().lower().strip("[]")


def hotes_autorises() -> set[str]:
    """Liste blanche LAN (réglage `reseau_hotes_autorises`, lu à chaud ; virgules, point-virgules ou espaces)."""
    from services import runtime_config
    brut = runtime_config.effective("reseau_hotes_autorises") or ""
    return {_normaliser(h) for h in re.split(r"[,;\s]+", brut) if h.strip()}


def _juger(hote: str, adresses: set[str], autorises: set[str]) -> None:
    if not adresses:
        raise DestinationInterdite(f"nom « {hote} » introuvable")
    for a in adresses:
        if _normaliser(a) in autorises:
            continue
        if not _publique(ipaddress.ip_address(a)):
            raise DestinationInterdite(
                f"« {hote} » mène au réseau local ({a}) : refusé par sécurité")


def _litterale(hote: str) -> bool:
    try:
        ipaddress.ip_address(hote)
        return True
    except ValueError:
        return False


async def verifier_hote(hote: str, port: int) -> None:
    """
    Lève `DestinationInterdite` si `hote` (nom ou IP) ne mène pas exclusivement à des adresses publiques.
    Un hôte (ou une adresse) de la liste blanche passe sans autre contrôle. Sert aux protocoles hors
    HTTP (IMAP, SMTP) ; `verifier_url` s'appuie dessus.
    """
    hote = _normaliser(hote or "")
    if not hote:
        raise DestinationInterdite("hôte vide")
    autorises = hotes_autorises()
    if hote in autorises:
        return
    if _litterale(hote):
        adresses = {hote}
    else:
        try:
            adresses = await _resoudre(hote, port)
        except (socket.gaierror, OSError) as e:
            raise DestinationInterdite(f"nom « {hote} » introuvable") from e
    _juger(hote, adresses, autorises)


def verifier_hote_sync(hote: str, port: int) -> None:
    """Même contrôle que `verifier_hote`, pour le code SYNCHRONE exécuté dans un thread (imaplib, smtplib)."""
    hote = _normaliser(hote or "")
    if not hote:
        raise DestinationInterdite("hôte vide")
    autorises = hotes_autorises()
    if hote in autorises:
        return
    if _litterale(hote):
        adresses = {hote}
    else:
        try:
            adresses = _resoudre_sync(hote, port)
        except OSError as e:
            raise DestinationInterdite(f"nom « {hote} » introuvable") from e
    _juger(hote, adresses, autorises)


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
