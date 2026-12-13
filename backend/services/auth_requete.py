"""
Ce que les routeurs d'authentification (`routers/auth.py`, `routers/auth_mail.py`) lisent et écrivent dans une requête :
adresse du client, corps borné, cookie de session, session de la personne. Un routeur n'importe pas un autre routeur.
"""
import ipaddress
import json
import re

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.auth import SessionAuth, Utilisateur
from services import acces, oidc_service, runtime_config
from services.erreurs_metier import NonAuthentifie, TropVolumineux
from services.session_auth import COOKIE, session_valide

log = get_logger(__name__)


def https(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return proto == "https" or (not proto and request.url.scheme == "https")


def no_store(rep):
    """Réponses d'authentification : jamais mises en cache (par le navigateur ou un proxy)."""
    rep.headers["Cache-Control"] = "no-store"
    return rep


def _reseaux_de_confiance() -> list:
    """Réglage `proxys_confiance` : adresses ou réseaux CIDR (virgules/espaces) des proxys qui posent `X-Forwarded-For`."""
    brut = runtime_config.effective("proxys_confiance") or ""
    reseaux = []
    for morceau in re.split(r"[,;\s]+", brut):
        if morceau:
            try:
                reseaux.append(ipaddress.ip_network(morceau, strict=False))
            except ValueError:
                log.warning("proxys_confiance : entrée ignorée (ni adresse ni réseau)", entree=morceau[:64])
    return reseaux


def _ip(texte: str):
    """Adresse valide (IPv4-mappée ramenée à l'IPv4), ou None pour tout texte libre (« unknown »…)."""
    try:
        ip = ipaddress.ip_address((texte or "").strip().strip("[]"))
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return ip.ipv4_mapped
    return ip


def _dans(adresse: str, reseaux: list) -> bool:
    ip = _ip(adresse)
    return ip is not None and any(ip in r for r in reseaux if r.version == ip.version)


_RESEAUX_INTERNES = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "::1/128", "fc00::/7", "fe80::/10"))


def _pair_interne(ip) -> bool:
    """Pair interne (RFC1918, boucle locale, lien local, fc00::/7) : un proxy de notre réseau.
    Liste explicite : `is_private` compte aussi les plages de documentation (203.0.113.0/24…)."""
    return ip is not None and any(ip in r for r in _RESEAUX_INTERNES if r.version == ip.version)


def ip_source(request: Request) -> str:
    """
    Adresse du client.
    - `proxys_confiance` renseigné : `X-Forwarded-For` n'est cru QUE si le pair est dans la liste. On lit
      l'en-tête de droite à gauche en sautant les proxys de confiance : la première adresse restante est
      celle que le premier proxy a vue (ce qui est écrit plus à gauche par l'appelant ne compte pas).
    - `proxys_confiance` vide (défaut) : si le pair est INTERNE (réseau Docker, LAN, boucle locale) et que
      l'en-tête est présent, on prend sa DERNIÈRE entrée, celle qu'a ajoutée le nginx du frontend. Suppose que
      ce dernier proxy écrit l'adresse qu'il voit à droite (`X-Forwarded-For $proxy_add_x_forwarded_for`,
      frontend/nginx.conf). Un pair public n'est jamais cru : son en-tête forgé est ignoré.
    - Entrée qui n'est pas une adresse (« unknown », texte libre) : ignorée, on garde l'adresse du pair.
    """
    pair = (request.client.host if request.client else "")[:64]
    brut = [p.strip() for p in (request.headers.get("x-forwarded-for") or "").split(",") if p.strip()]
    reseaux = _reseaux_de_confiance()
    if reseaux:
        if not _dans(pair, reseaux):
            return pair
        for candidate in reversed(brut):
            if _ip(candidate) is None:
                return pair
            if not _dans(candidate, reseaux):
                return str(_ip(candidate))
        return pair
    if brut and _pair_interne(_ip(pair)) and _ip(brut[-1]) is not None:
        return str(_ip(brut[-1]))
    return pair


def poser_session(request: Request, rep, jeton: str):
    """Le cookie de session, identique pour le SSO, les clés d'accès et le lien reçu par mail."""
    rep.set_cookie(COOKIE, jeton, max_age=oidc_service.duree_max_s(), httponly=True,
                   samesite="lax", path="/", secure=https(request))
    return rep

CORPS_CLE_MAX = 64 * 1024   # routes SANS session : un anonyme n'envoie pas un corps de 500 Mo


async def corps_borne(request: Request) -> dict:
    """Corps JSON (objet) d'au plus 64 Ko ; illisible = vide, donc refusé plus loin."""
    lu = bytearray()
    async for morceau in request.stream():
        lu.extend(morceau)
        if len(lu) > CORPS_CLE_MAX:
            raise TropVolumineux("Demande trop volumineuse.")
    try:
        corps = json.loads(lu or b"{}")
    except (ValueError, RecursionError):
        return {}
    return corps if isinstance(corps, dict) else {}


async def session_personnelle(request: Request, db: AsyncSession = Depends(get_db)) -> tuple[SessionAuth, Utilisateur]:
    """
    La session de la PERSONNE (lue en base) : le middleware laisse tout passer quand l'authentification est
    éteinte ou suspendue, une clé d'accès exige de savoir à qui elle est.
    """
    courante = await session_valide(request, db)
    if courante is None or courante[1].role not in acces.ROLES_PERSONNES:
        raise NonAuthentifie("Authentification requise")
    return courante


def nom_affiche(user: Utilisateur) -> str:
    return user.identifiant or user.nom or "inconnu"
