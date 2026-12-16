"""
Parler à lycostorrent sur le réseau local (plan docs/plan-integration-lycostorrent-seedmover.md, étape 6)
=========================================================================================================
Authentification service-à-service de lycostorrent : l'en-tête `X-Api-Key`, comparé à sa variable `LYCO_API_KEY`.
Pas de CSRF, pas de limite de connexion, pas de session à garder. (Repli « compte + session navigateur » NON repris :
lycostorrent peut exiger une double authentification sur /login, et `/api/version` n'accepte que la session.)

Garde-fous (comme PLAUD et SeedMover) : réseau local seulement, connexion sur l'IP vérifiée, aucune redirection suivie,
la clé ne sort que vers l'adresse saisie et n'apparaît dans aucun message ni journal.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import httpx

from services.remarkable import tablette

TRANSPORT: httpx.AsyncBaseTransport | None = None   # les tests y mettent un faux lycostorrent
_DELAI = httpx.Timeout(connect=5, read=30, write=10, pool=10)
REPONSE_MAX = 16 * 1024 * 1024


class ErreurLyco(RuntimeError):
    """Cause lisible, à montrer telle quelle."""


class LycoInjoignable(ErreurLyco):
    """lycostorrent arrêté, LXC redémarré, ou réseau coupé."""


class CleRefusee(ErreurLyco):
    """Clé d'API absente, fausse, ou non définie côté lycostorrent."""


def lire_url(url: str) -> str:
    """Forme canonique `http(s)://hôte[:port]`. Lève `ErreurLyco`."""
    try:
        u = httpx.URL((url or "").strip())
        ok = (u.scheme in ("http", "https") and bool(u.host) and not u.userinfo and u.path in ("", "/")
              and not u.query and not u.fragment)
    except httpx.InvalidURL:
        ok = False
    if not ok:
        raise ErreurLyco("Adresse illisible : attendu http://192.168.…:5002, sans rien après le port.")
    return str(u).rstrip("/")


def _port(u: httpx.URL) -> int:
    return u.port or (443 if u.scheme == "https" else 80)


async def verifier_adresse(url: str) -> str:
    """L'IP du réseau local à joindre. Lève `ErreurLyco` (adresse publique) ou `LycoInjoignable`."""
    u = httpx.URL(url)
    try:
        return await tablette.adresse_locale(u.host, _port(u))
    except tablette.ErreurTablette as e:
        if isinstance(e.__cause__, OSError):
            raise LycoInjoignable(str(e)) from e
        raise ErreurLyco("L'adresse de lycostorrent doit être sur le réseau local (ex. http://192.168.…:5002).") from e


def cle_lisible(cle: str) -> bool:
    return bool(cle) and cle.isascii() and cle.isprintable() and " " not in cle


class ClientLyco:
    """`async with ClientLyco(url, cle) as lyco: await lyco.trackers()`"""

    def __init__(self, url: str, cle: str) -> None:
        self._url = lire_url(url)
        self._cle = (cle or "").strip()
        self._http: httpx.AsyncClient | None = None

    async def __aenter__(self) -> ClientLyco:
        if not cle_lisible(self._cle):
            raise CleRefusee("Clé d'API de lycostorrent absente ou illisible : ressaisis-la dans "
                             "Paramètres › Intégrations › Recherche de médias.")
        ip = await verifier_adresse(self._url)
        u = httpx.URL(self._url)
        # En http, on vise l'IP VÉRIFIÉE : le nom n'est pas résolu une seconde fois.
        base = str(u.copy_with(host=ip)) if u.scheme == "http" else self._url
        self._http = httpx.AsyncClient(base_url=base, timeout=_DELAI, follow_redirects=False, trust_env=False,
                                       transport=TRANSPORT, headers={"Accept": "application/json", "X-Api-Key": self._cle})
        return self

    async def __aexit__(self, *exc) -> None:
        if self._http is not None:
            await self._http.aclose()

    @staticmethod
    def _juger(rep: httpx.Response) -> Any:
        if 300 <= rep.status_code < 400:
            # Lycostorrent renvoie les non-authentifiés vers /login ; toute autre redirection est une erreur d'adresse.
            if urlsplit(rep.headers.get("location", "")).path.startswith("/login"):
                raise CleRefusee("lycostorrent n'a pas accepté la clé d'API : vérifie qu'elle est la même que sa "
                                 "variable LYCO_API_KEY.")
            raise ErreurLyco("Redirection reçue de lycostorrent (non suivie) : vérifie l'adresse (http ou https).")
        if rep.status_code in (401, 403):
            raise CleRefusee("lycostorrent refuse la clé d'API : vérifie qu'elle est la même que sa variable "
                             "LYCO_API_KEY (définie dans l'environnement de lycostorrent).")
        if rep.status_code == 404:
            raise ErreurLyco("Introuvable dans lycostorrent (version trop ancienne ?).")
        if rep.status_code == 400:
            raise ErreurLyco("lycostorrent refuse la demande.")
        if not 200 <= rep.status_code < 300:
            raise ErreurLyco(f"Réponse inattendue de lycostorrent (HTTP {rep.status_code}).")
        if len(rep.content) > REPONSE_MAX:
            raise ErreurLyco("Réponse de lycostorrent trop grande.")
        try:
            return rep.json()
        except ValueError as e:
            raise ErreurLyco("Réponse de lycostorrent illisible (pas du JSON).") from e

    async def appeler(self, methode: str, chemin: str, *, json: Any = None, params: dict | None = None) -> Any:
        if not chemin.startswith("/api/lyco/"):
            raise ErreurLyco("Seule l'API de lycostorrent est appelée.")
        if self._http is None:
            raise ErreurLyco("Client lycostorrent non ouvert.")
        try:
            rep = await self._http.request(methode, chemin, json=json, params=params)
        except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError) as e:
            raise LycoInjoignable("lycostorrent ne répond pas : est-il démarré ?") from e
        except httpx.TransportError as e:
            raise LycoInjoignable(f"Échange réseau avec lycostorrent interrompu ({type(e).__name__}).") from e
        return self._juger(rep)

    @staticmethod
    def _liste(donnees: Any, cle: str) -> list[dict]:
        x = donnees.get(cle) if isinstance(donnees, dict) else None
        if not isinstance(x, list):
            raise ErreurLyco("Réponse de lycostorrent inattendue.")
        return [e for e in x if isinstance(e, dict)]

    async def trackers(self) -> list[dict]:
        return self._liste(await self.appeler("GET", "/api/lyco/trackers"), "trackers")

    async def clients(self) -> list[dict]:
        return self._liste(await self.appeler("GET", "/api/lyco/clients"), "clients")

    async def demarrer(self, q: str, cat: str | None, trackers: list[str]) -> str | None:
        """La clé de la recherche lancée chez lycostorrent ; None s'il n'a aucun tracker à interroger."""
        d = await self.appeler("POST", "/api/lyco/search/start", json={"q": q, "cat": cat, "trackers": trackers})
        if not isinstance(d, dict):
            raise ErreurLyco("Réponse de lycostorrent inattendue.")
        if d.get("no_tracker") or not d.get("key"):
            return None
        return str(d["key"])

    async def resultats(self, cle: str) -> dict:
        d = await self.appeler("GET", "/api/lyco/search/results", params={"key": cle})
        if not isinstance(d, dict):
            raise ErreurLyco("Réponse de lycostorrent inattendue.")
        return d
