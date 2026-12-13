"""
Lire OpenPlaud sur le réseau local — LECTURE SEULE (API v1, relevée dans l'image riffado 0.6.4)
=================================================================================================
- **Réseau local seulement** : une adresse publique est refusée, et aucune redirection n'est suivie — la clé ne part
  qu'à l'adresse saisie par l'administrateur.
- **La clé** ne sort que dans l'en-tête `Authorization`, jamais dans un message ni dans un journal.
- **PC-GAME éteint n'est pas une panne** : `PlaudInjoignable`.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

import httpx

from services.remarkable import tablette

TRANSPORT: httpx.AsyncBaseTransport | None = None   # les tests y mettent un faux OpenPlaud
PAGE = 100
PAGES_MAX = 200            # 20 000 enregistrements : au-delà, la source tourne en rond
ESSAIS_429 = 3
ATTENTE_429_MAX_S = 60
REPONSE_MAX = 32 * 1024 * 1024
AUDIO_MAX = 1024 * 1024 * 1024
_DELAI = httpx.Timeout(connect=5, read=30, write=10, pool=10)
_DELAI_AUDIO = httpx.Timeout(connect=5, read=120, write=10, pool=10)
IDENTIFIANT = re.compile(r"^(?!\.+$)[A-Za-z0-9_.-]{1,200}$")
EXTENSIONS = {"audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/ogg": "ogg", "audio/opus": "opus", "audio/wav": "wav",
              "audio/x-wav": "wav", "audio/mp4": "m4a", "audio/x-m4a": "m4a", "audio/aac": "aac", "audio/flac": "flac"}


class ErreurPlaud(RuntimeError):
    """Cause lisible, à montrer telle quelle."""


class PlaudInjoignable(ErreurPlaud):
    """PC-GAME éteint, OpenPlaud arrêté, ou réseau coupé."""


class CleRefusee(ErreurPlaud):
    """Clé absente, fausse ou révoquée."""


class EnregistrementAbsent(ErreurPlaud):
    """Supprimé dans OpenPlaud."""


def lire_url(url: str) -> str:
    """Forme canonique `http(s)://hôte[:port]`. Lève `ErreurPlaud`."""
    try:
        u = httpx.URL(url.strip())
        ok = (u.scheme in ("http", "https") and bool(u.host) and not u.userinfo and u.path in ("", "/")
              and not u.query and not u.fragment)
    except httpx.InvalidURL:
        ok = False
    if not ok:
        raise ErreurPlaud("Adresse illisible : attendu http://192.168.…:3002, sans rien après le port.")
    return str(u).rstrip("/")


def _port(u: httpx.URL) -> int:
    return u.port or (443 if u.scheme == "https" else 80)


async def verifier_adresse(url: str) -> str:
    """L'IP du réseau local à joindre. Lève `ErreurPlaud` (adresse publique) ou `PlaudInjoignable` (nom inconnu)."""
    u = httpx.URL(url)
    try:
        return await tablette.adresse_locale(u.host, _port(u))
    except tablette.ErreurTablette as e:
        if isinstance(e.__cause__, OSError):
            raise PlaudInjoignable(str(e)) from e
        raise ErreurPlaud("L'adresse d'OpenPlaud doit être sur le réseau local (ex. http://192.168.…:3002).") from e


async def joignable(url: str) -> bool:
    """OpenPlaud tourne-t-il ? Une simple ouverture de connexion, sans la clé."""
    u = httpx.URL(url)
    return await tablette.joignable(u.host, _port(u))


def _attente(rep: httpx.Response) -> float:
    try:
        return max(1.0, min(float(rep.headers.get("Retry-After", "5")), ATTENTE_429_MAX_S))
    except ValueError:
        return 5.0


class ClientPlaud:
    """`async with ClientPlaud(url, cle) as p: fiches = await p.lister()`"""

    def __init__(self, url: str, cle: str) -> None:
        self._url, self._cle = lire_url(url), cle.strip()
        self._http: httpx.AsyncClient | None = None

    async def __aenter__(self) -> ClientPlaud:
        if not self._cle or not self._cle.isascii() or not self._cle.isprintable():
            raise CleRefusee("Clé d'API OpenPlaud absente ou illisible : ressaisis-la dans Paramètres › Intégrations › PLAUD.")
        ip = await verifier_adresse(self._url)
        u = httpx.URL(self._url)
        # En http, la connexion vise l'IP VÉRIFIÉE : le nom n'est pas résolu une seconde fois. En https, c'est le
        # certificat qui garantit l'hôte.
        base = str(u.copy_with(host=ip)) if u.scheme == "http" else self._url
        self._http = httpx.AsyncClient(
            base_url=base, timeout=_DELAI, follow_redirects=False, trust_env=False, transport=TRANSPORT,
            headers={"Authorization": f"Bearer {self._cle}"})
        return self

    async def __aexit__(self, *exc) -> None:
        if self._http is not None:
            await self._http.aclose()

    @staticmethod
    def _juger(rep: httpx.Response) -> None:
        if rep.status_code in (401, 403):
            raise CleRefusee("OpenPlaud refuse la clé : crée-en une nouvelle dans ses réglages.")
        if rep.status_code == 404:
            raise EnregistrementAbsent("Introuvable dans OpenPlaud.")
        if rep.status_code == 429:
            raise ErreurPlaud("OpenPlaud demande de patienter (trop de requêtes).")
        if rep.status_code not in (200, 206):
            raise ErreurPlaud(f"Réponse inattendue d'OpenPlaud (HTTP {rep.status_code}).")

    @asynccontextmanager
    async def _ouvrir(self, chemin: str, **kw) -> AsyncIterator[httpx.Response]:
        """Une réponse 200/206, à lire au fil de l'eau ; un 429 attend ce que demande `Retry-After`."""
        assert self._http is not None
        try:
            for essai in range(ESSAIS_429):
                async with self._http.stream("GET", chemin, **kw) as rep:
                    if rep.status_code != 429 or essai == ESSAIS_429 - 1:
                        self._juger(rep)
                        yield rep
                        return
                    attente = _attente(rep)
                await asyncio.sleep(attente)
        except httpx.ConnectError as e:
            raise PlaudInjoignable("OpenPlaud ne répond pas (PC-GAME éteint ?).") from e
        except httpx.TimeoutException as e:
            raise PlaudInjoignable("OpenPlaud ne répond pas à temps.") from e
        except httpx.HTTPError as e:
            raise PlaudInjoignable(f"Connexion à OpenPlaud interrompue ({type(e).__name__}).") from e

    async def _json(self, chemin: str, params: dict | None = None) -> dict:
        brut = bytearray()
        async with self._ouvrir(chemin, params=params) as rep:
            async for morceau in rep.aiter_bytes():
                brut += morceau
                if len(brut) > REPONSE_MAX:
                    raise ErreurPlaud("Réponse d'OpenPlaud démesurée : ignorée.")
        try:
            corps = json.loads(bytes(brut))
        except ValueError:
            corps = None
        if not isinstance(corps, dict):
            raise ErreurPlaud("Réponse illisible : est-ce bien l'adresse d'OpenPlaud ?")
        return corps

    async def page(self, curseur: str | None = None, limite: int = PAGE) -> tuple[list[dict], str | None]:
        corps = await self._json("/api/v1/recordings", {"limit": limite, **({"cursor": curseur} if curseur else {})})
        fiches, suivant = corps.get("data"), corps.get("next_cursor")
        if not isinstance(fiches, list) or any(
                not isinstance(f, dict) or not IDENTIFIANT.match(str(f.get("id") or "")) for f in fiches):
            raise ErreurPlaud("Réponse inattendue d'OpenPlaud : sa version a peut-être changé.")
        return fiches, suivant if isinstance(suivant, str) and suivant else None

    async def lister(self) -> list[dict]:
        """TOUTES les fiches, pages suivies jusqu'au bout. Lève plutôt que de rendre une liste incomplète : une fiche
        manquante serait prise pour une suppression."""
        fiches: dict[str, dict] = {}
        curseur, vus = None, set()
        for _ in range(PAGES_MAX):
            lot, curseur = await self.page(curseur)
            fiches.update({str(f["id"]): f for f in lot})
            if curseur is None:
                return list(fiches.values())
            if curseur in vus:
                break
            vus.add(curseur)
        raise ErreurPlaud("La liste d'OpenPlaud ne se termine pas.")

    async def detail(self, identifiant: str) -> dict:
        return await self._json(f"/api/v1/recordings/{quote(identifiant, safe='')}")

    @asynccontextmanager
    async def audio(self, identifiant: str, portion: str | None = None) -> AsyncIterator[httpx.Response]:
        """Le son, au fil de l'eau. `portion` : l'en-tête `Range` du lecteur audio."""
        entetes = {"Accept-Encoding": "identity", **({"Range": portion} if portion else {})}
        async with self._ouvrir(f"/api/v1/recordings/{quote(identifiant, safe='')}/audio", headers=entetes,
                                timeout=_DELAI_AUDIO) as rep:
            yield rep

    async def audio_vers(self, identifiant: str, dossier: Path) -> Path:
        """Copie le son dans `dossier` (provisoire) et rend le fichier."""
        async with self.audio(identifiant) as rep:
            genre = rep.headers.get("Content-Type", "").split(";")[0].strip().lower()
            chemin, taille = dossier / f"son.{EXTENSIONS.get(genre, 'mp3')}", 0
            with chemin.open("wb") as f:
                async for morceau in rep.aiter_bytes(1024 * 1024):
                    taille += len(morceau)
                    if taille > AUDIO_MAX:
                        raise ErreurPlaud("Enregistrement trop gros pour être transcrit ici.")
                    await asyncio.to_thread(f.write, morceau)
        if not taille:
            raise ErreurPlaud("OpenPlaud rend un fichier son vide.")
        return chemin
