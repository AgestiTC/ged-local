"""
Routeur Système — vérification des liens d'administration et test Mailjet (sorties réseau confirmées).

Découpé de routers/system.py (plan cohérence-structure, étape 14, lot C) : chemins inchangés.
"""

import asyncio
import json

import httpx
from fastapi import APIRouter
from pydantic import BaseModel

from logger import get_logger
from services import runtime_config


log = get_logger(__name__)
router = APIRouter()


# ─── Catalogue de services publics + vérification des liens Administration ─────

class VerifierLiensRequest(BaseModel):
    """Liste d'URLs à sonder. Rien d'autre n'est transmis au réseau."""
    urls: list[str]


def _hote_url(url: str) -> str:
    """Hôte normalisé (minuscule, sans « www. ») pour comparer une URL avant/après redirection."""
    try:
        h = httpx.URL(url if "://" in url else f"https://{url}").host or ""
    except Exception:  # noqa: BLE001
        h = ""
    return h.lower().removeprefix("www.")


@router.get("/system/admin-catalogue", tags=["Système"])
async def get_admin_catalogue() -> dict:
    """
    Catalogue de services publics activables dans l'éditeur de liens Administration.
    Piloté par la config `admin_catalogue` (rechargeable / extensible sans rebuild). 100 % local.
    """
    try:
        cat = json.loads(runtime_config.effective("admin_catalogue") or "[]")
    except ValueError:
        cat = []
    return {"catalogue": cat if isinstance(cat, list) else []}


def _cible_interdite(url: str) -> str | None:
    """
    Raison de refuser de sonder `url`, ou None. La route sonde des URL fournies par l'écran :
    sans garde-fou, n'importe quel poste du réseau pouvait lui faire interroger les services
    INTERNES du serveur (audit du 28/09/2026, M9). On garde le cas d'usage — des services du
    LAN, 192.168… compris — et on refuse ce qui n'est jamais un lien d'administration :
    autre schéma que http(s), boucle locale, adresse de métadonnées (169.254…), et nom d'hôte
    sans domaine (`postgres`, `backend`, `tika` : des conteneurs voisins).
    """
    import ipaddress
    try:
        u = httpx.URL(url)
    except Exception:  # noqa: BLE001
        return "adresse illisible"
    if u.scheme not in ("http", "https"):
        return "seuls http et https sont vérifiés"
    hote = (u.host or "").lower()
    if not hote or hote == "localhost" or hote.endswith(".localhost"):
        return "adresse locale du serveur"
    try:
        ip = ipaddress.ip_address(hote)
    except ValueError:
        return None if "." in hote else "nom interne (conteneur voisin ?)"
    if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast:
        return "adresse réservée"
    return None


@router.post("/system/admin-links/verifier", tags=["Système"])
async def verifier_admin_links(body: VerifierLiensRequest) -> dict:
    """
    Vérifie l'état des liens Administration — **SORTIE RÉSEAU**, sur action confirmée de l'utilisateur
    (bouton « Vérifier les liens », passant par la confirmation « Demandes Mise à jour internet »).
    N'envoie QUE les URLs à tester : jamais un document, un tag, un résumé, un chemin ni un nom de fichier.

    Par URL :
      - `ok`          : le site répond (2xx/3xx sur le même hôte) ;
      - `deplace`     : redirigé vers un AUTRE hôte → `url_finale` proposée (service déplacé) ;
      - `mort`        : 404 / 410 (page supprimée) ;
      - `injoignable` : DNS / timeout / erreur réseau / code ≥ 400.
    """
    async def sonde(client: httpx.AsyncClient, method: str, url: str) -> tuple[int, str]:
        if method == "HEAD":
            r = await client.head(url)
            return r.status_code, str(r.url)
        # GET en streaming : suit les redirections sans télécharger le corps de la page.
        async with client.stream("GET", url) as r:
            return r.status_code, str(r.url)

    async def tester(client: httpx.AsyncClient, url: str) -> dict:
        raison = _cible_interdite(url)
        if raison:
            return {"url": url, "statut": "injoignable", "code": None, "raison": raison}
        try:
            code, finale = await sonde(client, "HEAD", url)
            if code in (403, 405, 501):        # HEAD refusé → on retente en GET
                code, finale = await sonde(client, "GET", url)
        except Exception:  # noqa: BLE001
            try:
                code, finale = await sonde(client, "GET", url)
            except Exception:  # noqa: BLE001
                return {"url": url, "statut": "injoignable", "code": None}
        if code in (404, 410):
            return {"url": url, "statut": "mort", "code": code}
        if 200 <= code < 400:
            deplace = _hote_url(finale) != _hote_url(url)
            res = {"url": url, "statut": "deplace" if deplace else "ok", "code": code}
            if deplace:
                res["url_finale"] = finale
            return res
        return {"url": url, "statut": "injoignable", "code": code}

    urls = [u for u in dict.fromkeys(body.urls) if u and u.strip()]
    if not urls:
        return {"resultats": []}
    timeout = httpx.Timeout(connect=5.0, read=8.0, write=5.0, pool=5.0)
    async with httpx.AsyncClient(
        timeout=timeout, follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (Matotheque LinkCheck)"},
    ) as client:
        resultats = await asyncio.gather(*[tester(client, u) for u in urls])
    return {"resultats": list(resultats)}


@router.post("/system/mailjet/tester")
async def tester_mailjet() -> dict:
    """Connecteur Mailjet (mailing, offre gratuite) : vérifie les clés et liste les expéditeurs.
    SORTIE INTERNET — l'écran la fait confirmer. Un échec est une réponse (ok=false + motif)."""
    from services.mail import mailjet
    try:
        r = await mailjet.tester(runtime_config.effective("mailjet_api_key"),
                                 runtime_config.effective("mailjet_api_secret"))
        return {"ok": True, **r}
    except mailjet.ErreurMailjet as e:
        return {"ok": False, "erreur": str(e)}
