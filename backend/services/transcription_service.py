"""
Service Transcription audio — parole → texte (local)
====================================================
Transcrit les fichiers audio (dictaphone Plaud/openplaud, mémos, réunions…) pour
les rendre **indexables et recherchables** dans la GED, au même titre qu'un document
texte. 100 % local : appelle un **serveur de transcription auto-hébergé** exposant
l'API **compatible OpenAI** `POST /v1/audio/transcriptions` — standard couvrant
faster-whisper-server / Speaches, LocalAI, whisper.cpp (mode server), vLLM…

Configuration (Paramètres → Transcription audio, surchargeable en base) :
  - `transcription_url`     : URL de base du serveur (ex. `http://localhost:8001`) ; vide = désactivé ;
  - `transcription_model`   : modèle (ex. `Systran/faster-whisper-large-v3`, `whisper-1`) ;
  - `transcription_langue`  : langue attendue (ex. `fr`) — indice, améliore la précision ;
  - `transcription_api_key` : clé d'API éventuelle (chiffrée) — souvent inutile en local.

Aucun envoi réseau externe : le seul flux part vers TON serveur de transcription.
"""
from __future__ import annotations

import asyncio
from contextlib import AbstractAsyncContextManager
from pathlib import Path

import httpx

from logger import get_logger
from services import crypto, http_partage, runtime_config, verrou_partage
from utils.erreurs import motif

log = get_logger(__name__)

# Extensions audio prises en charge (parole). Les vidéos ne sont pas transcrites ici.
AUDIO_EXTENSIONS = {
    "mp3", "wav", "flac", "aac", "ogg", "wma", "m4a", "opus", "aiff", "alac", "amr", "3ga",
}

# Timeout généreux : une longue dictée peut être lente à transcrire (facteur temps réel).
_TIMEOUT = httpx.Timeout(connect=10.0, read=1800.0, write=60.0, pool=10.0)

# Délai de la SONDE d'état, volontairement court : elle alimente les voyants de l'en-tête. Voxtral
# arrêté sur PC-GAME (pare-feu qui jette les paquets) la faisait durer 30 s, et tous les voyants
# passaient au rouge — Ollama compris, alors que l'IA répondait (09/10/2026).
_TIMEOUT_SONDE = httpx.Timeout(connect=2.0, read=3.0, write=3.0, pool=3.0)


class TranscriptionError(RuntimeError):
    pass


# Une transcription à la fois AU TOTAL (tous processus : verrou en base, `verrou_partage`, étape 12) :
# elle charge la même carte graphique que l'IA, et `indexation` (classe io, 3 places) pourrait sinon en
# lancer trois ensemble, hors budget GPU. Même patron que `tika_service._verrou_tika` (un sémaphore par
# boucle d'événements pour la part locale).
_verrous: dict[int, asyncio.Semaphore] = {}


# Attente maximale d'une place de transcription (secondes) : au-delà, `VerrouIndisponible`.
ATTENTE_MAX_S = 3600


def _verrou_transcription() -> AbstractAsyncContextManager[None]:
    """Contexte d'une transcription : l'unique place partagée (tous processus) + le sémaphore local."""
    return verrou_partage.verrou("transcription", 1, attente_max_s=ATTENTE_MAX_S, local=_verrou_local())


def _verrou_local() -> asyncio.Semaphore:
    boucle = id(asyncio.get_running_loop())
    if boucle not in _verrous:
        _verrous.clear()                       # boucle précédente terminée : son verrou ne sert plus
        _verrous[boucle] = asyncio.Semaphore(1)
    return _verrous[boucle]


def _base_url() -> str:
    """URL de base du serveur de transcription (sans slash final), ou '' si non configurée."""
    return (runtime_config.effective("transcription_url") or "").strip().rstrip("/")


def is_enabled() -> bool:
    """La transcription est active dès qu'une URL de serveur est configurée."""
    return bool(_base_url())


def _api_key() -> str:
    brut = runtime_config.effective("transcription_api_key") or ""
    return crypto.decrypt(brut).strip() if brut else ""


def _headers() -> dict:
    key = _api_key()
    return {"Authorization": f"Bearer {key}"} if key else {}


def _content_type(ext: str) -> str:
    return {
        "mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac", "ogg": "audio/ogg",
        "m4a": "audio/mp4", "aac": "audio/aac", "opus": "audio/opus", "wma": "audio/x-ms-wma",
    }.get(ext, "application/octet-stream")


def _extraire_texte(payload: object) -> str:
    """Extrait le texte d'une réponse (JSON `{text}` / segments, ou texte brut)."""
    if isinstance(payload, str):
        return payload.strip()
    if isinstance(payload, dict):
        if isinstance(payload.get("text"), str):
            return payload["text"].strip()
        segs = payload.get("segments")
        if isinstance(segs, list):
            return " ".join(s.get("text", "").strip() for s in segs if isinstance(s, dict)).strip()
    return ""


async def transcribe(file_path: str | Path) -> str:
    """
    Transcrit un fichier audio en texte via le serveur configuré. Lève `TranscriptionError`
    si le service est indisponible ou répond en erreur (l'appelant retombe alors sur le
    catalogage média sans texte).
    """
    base = _base_url()
    if not base:
        raise TranscriptionError("Transcription non configurée (URL manquante)")

    p = Path(file_path)
    ext = p.suffix.lstrip(".").lower()
    model = runtime_config.effective("transcription_model").strip()
    langue = (runtime_config.effective("transcription_langue") or "").strip()

    data = {"model": model, "response_format": "json"}
    if langue:
        data["language"] = langue

    try:
        async with _verrou_transcription():
            with p.open("rb") as fh:
                files = {"file": (p.name, fh, _content_type(ext))}
                async with http_partage.vue("transcription", timeout=_TIMEOUT, headers=_headers()) as client:
                    r = await client.post(f"{base}/v1/audio/transcriptions", data=data, files=files)
    except verrou_partage.VerrouIndisponible as exc:
        raise TranscriptionError(f"Transcription occupée : {exc}") from exc
    except httpx.HTTPError as exc:
        raise TranscriptionError(f"Serveur de transcription injoignable : {motif(exc)}") from exc

    if r.status_code >= 400:
        raise TranscriptionError(f"Transcription HTTP {r.status_code} : {r.text[:200]}")

    try:
        payload = r.json()
    except ValueError:
        payload = r.text
    texte = _extraire_texte(payload)
    log.info("Transcription audio", fichier=p.name, modele=model, nb_chars=len(texte))
    return texte


async def check_health() -> bool:
    """Teste la joignabilité du serveur (liste des modèles ou racine). Non bloquant."""
    base = _base_url()
    if not base:
        return False
    # Proxy Voxtral de PC-GAME : `/voxtral/state` dit, en quelques millisecondes, si Voxtral LUI-MÊME
    # répond (en veille compris : il se réveille à la transcription suivante). À privilégier sur
    # `/v1/models`, que ce proxy fusionne avec la liste d'Ollama : une passerelle Ollama injoignable
    # y fait attendre 30 s et passait la pastille au rouge alors que la transcription n'en dépend pas
    # (20/11/2026). Un autre serveur (faster-whisper, Speaches…) répond 404 ici : on retombe sur les
    # chemins génériques.
    try:
        async with http_partage.vue("transcription", timeout=_TIMEOUT_SONDE, headers=_headers()) as client:
            r = await client.get(f"{base}/voxtral/state")
        if r.status_code == 200:
            try:
                return r.json().get("sleeping") is not None   # None = vLLM injoignable derrière le proxy
            except ValueError:
                pass
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return False   # serveur injoignable : inutile d'essayer les autres chemins
    except httpx.HTTPError:
        pass
    for chemin in ("/v1/models", "/health", "/"):
        try:
            async with http_partage.vue("transcription", timeout=_TIMEOUT_SONDE, headers=_headers()) as client:
                r = await client.get(f"{base}{chemin}")
            if r.status_code < 500:
                return True
        except (httpx.ConnectError, httpx.ConnectTimeout):
            # Serveur injoignable : les autres chemins échoueraient pareil. Les essayer quand
            # même coûtait 3 × 10 s — plus que le délai du navigateur (voir `_TIMEOUT_SONDE`).
            return False
        except httpx.HTTPError:
            continue
    return False
