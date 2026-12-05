"""
Clients httpx partagés (plan cohérence-structure, étape 16)
===========================================================
Avant : chaque appel court (sonde, génération, extraction) créait un `httpx.AsyncClient`, donc une
nouvelle connexion TCP (et son contexte TLS) puis la fermait. Désormais : UN client — donc un pool de
connexions persistantes — par SERVICE et par PROCESSUS, créé à la première utilisation, fermé à l'arrêt
(`fermer_tout()`, appelé par le lifespan de l'API et par `worker.py`).

Ce qui reste propre à chaque appel (jamais figé dans le client partagé) : l'URL de base, les en-têtes
(l'usage IA et la priorité X-AI-* changent d'un appel à l'autre, le jeton HA peut être renouvelé), le
délai. `vue()` rend un petit objet qui se comporte comme un client dans un `async with` — sans le
fermer à la sortie — et les ajoute à chaque requête. Le code appelant garde donc ses
`async with ... as client: await client.get(...)`.

Précautions :
  - un client est lié à la boucle asyncio qui l'a créé : si la boucle courante est autre (tests,
    `asyncio.run` dans un thread), on en crée un nouveau, l'ancien est abandonné (on ne peut pas le
    fermer depuis une autre boucle) ;
  - le client est recréé si `httpx.AsyncClient` a été remplacé (tests qui injectent un transport simulé) :
    on ne réutilise jamais un client construit par une autre usine.
"""
import asyncio
from contextlib import asynccontextmanager

import httpx

from logger import get_logger

log = get_logger(__name__)

# Bornes du pool, par service et par processus. Les connexions longues (flux Ollama) en occupent chacune
# une ; 20 laisse de la marge aux sondes courtes sans laisser un service saturer le réseau.
LIMITES = httpx.Limits(max_connections=20, max_keepalive_connections=10)

# nom du service → (usine, boucle, client)
_registre: dict[str, tuple[object, asyncio.AbstractEventLoop, httpx.AsyncClient]] = {}


def client_partage(nom: str, timeout: httpx.Timeout | float | None = None) -> httpx.AsyncClient:
    """Le client du service `nom` (créé à la demande). `timeout` ne sert qu'à la création : chaque
    requête passée par `vue()` porte le sien."""
    usine = httpx.AsyncClient
    try:
        boucle = asyncio.get_running_loop()
    except RuntimeError:
        # Hors boucle (inspection synchrone, tests) : rien à partager, client jetable non enregistré.
        return usine(timeout=timeout if timeout is not None else httpx.Timeout(10.0),
                     limits=LIMITES, follow_redirects=False)
    gardee = _registre.get(nom)
    if gardee is not None:
        usine_g, boucle_g, client = gardee
        if usine_g is usine and boucle_g is boucle and not client.is_closed:
            return client
    client = usine(timeout=timeout if timeout is not None else httpx.Timeout(10.0),
                   limits=LIMITES, follow_redirects=False)
    _registre[nom] = (usine, boucle, client)
    return client


class VueClient:
    """Se comporte comme un `httpx.AsyncClient` dans un `async with`, sans fermer le client partagé."""

    def __init__(self, client: httpx.AsyncClient, base_url: str = "", headers: dict | None = None,
                 timeout: httpx.Timeout | float | None = None) -> None:
        self.client_reel = client
        self.base_url = base_url.rstrip("/")
        self.headers = httpx.Headers(headers or {})
        self.timeout = httpx.Timeout(timeout) if timeout is not None else client.timeout

    async def __aenter__(self) -> "VueClient":
        return self

    async def __aexit__(self, *exc) -> None:
        return None   # le client partagé survit à l'appel

    def _preparer(self, url: str, kw: dict) -> str:
        if self.base_url and not url.startswith(("http://", "https://")):
            url = self.base_url + "/" + url.lstrip("/")
        entetes = httpx.Headers(self.headers)
        entetes.update(kw.pop("headers", None) or {})
        kw["headers"] = entetes
        kw.setdefault("timeout", self.timeout)
        return url

    async def request(self, method: str, url: str, **kw) -> httpx.Response:
        try:
            return await self.client_reel.request(method, self._preparer(url, kw), **kw)
        finally:
            # Client partagé entre appels : aucun cookie ne doit fuir d'un appel (ou d'un service) à l'autre.
            self.client_reel.cookies.clear()

    async def get(self, url: str, **kw) -> httpx.Response:
        return await self.request("GET", url, **kw)

    async def post(self, url: str, **kw) -> httpx.Response:
        return await self.request("POST", url, **kw)

    async def put(self, url: str, **kw) -> httpx.Response:
        return await self.request("PUT", url, **kw)

    async def delete(self, url: str, **kw) -> httpx.Response:
        return await self.request("DELETE", url, **kw)

    @asynccontextmanager
    async def stream(self, method: str, url: str, **kw):
        """Gestionnaire de contexte (comme `AsyncClient.stream`)."""
        try:
            async with self.client_reel.stream(method, self._preparer(url, kw), **kw) as reponse:
                yield reponse
        finally:
            self.client_reel.cookies.clear()

    def __getattr__(self, nom: str):
        """Tout ce que la vue ne redéfinit pas (head, send…) va au client réel."""
        if nom == "client_reel":   # évite la récursion avant l'initialisation
            raise AttributeError(nom)
        return getattr(self.client_reel, nom)


def vue(nom: str, *, base_url: str = "", headers: dict | None = None,
        timeout: httpx.Timeout | float | None = None) -> VueClient:
    """Vue sur le client partagé du service `nom`, avec ses URL de base, en-têtes et délai."""
    return VueClient(client_partage(nom, timeout), base_url=base_url, headers=headers, timeout=timeout)


async def fermer_tout() -> None:
    """À l'arrêt du process : ferme les clients créés dans la boucle courante, oublie les autres."""
    boucle = asyncio.get_running_loop()
    for nom, (_, boucle_g, client) in list(_registre.items()):
        if boucle_g is boucle and not client.is_closed:
            try:
                await client.aclose()
            except Exception:  # noqa: BLE001 — l'arrêt ne doit pas échouer sur un client récalcitrant
                pass
        log.debug("Client HTTP partagé fermé", service=nom)
        _registre.pop(nom, None)
