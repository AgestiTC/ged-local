"""Pause des LOTS IA pendant une transcription Voxtral (27/11/2026).

Ollama et Voxtral partagent la carte de PC-GAME. Mesuré par AIGUILLEUR le 01/10 : un lot GED qui calcule
en même temps qu'une transcription fait passer un morceau de 6 min à plus de 20 min (ReadTimeout), et
GED reçoit des 504 en retour. Ce n'est pas la mémoire, c'est le calcul simultané. Choix de Thomas : le
worker ne DÉMARRE plus de lot GPU tant qu'une transcription est en cours — même conduite que la pause IA
(les tâches de « Créer » partent toujours, une tâche déjà lancée se termine).

Source : `GET {voxtral_proxy_url}/voxtral/state` → `{"sleeping", "busy", "transcribing", "idle_s"}`.
`transcribing` compte les transcriptions entières (diarisation comprise) ; tant que le proxy ne le sert
pas, on retombe sur `busy` (qui retombe à 0 entre deux morceaux : mieux que rien). Proxy non réglé,
injoignable ou réponse illisible → AUCUNE retenue : un doute ne doit pas figer la file.
"""
from __future__ import annotations

import time

import httpx

from logger import get_logger
from services import http_partage

log = get_logger(__name__)

RELECTURE_S = 30.0   # l'état est relu au plus toutes les 30 s (la boucle du worker tourne à 0,3 s)

_cache: tuple[float, bool] | None = None
_avant = False   # pour ne journaliser que les changements


def transcription_en_cours(etat: dict | None) -> bool:
    """Lecture PURE de la réponse du proxy."""
    if not isinstance(etat, dict):
        return False
    champ = "transcribing" if "transcribing" in etat else "busy"
    try:
        return int(etat.get(champ) or 0) > 0
    except (TypeError, ValueError):
        return False


async def _lire_etat() -> dict | None:
    """Délai COURT (2 s) : cette lecture se fait dans la boucle du worker, qu'elle ne doit pas freiner."""
    try:
        from services.video_jobs import proxy_url
        url = proxy_url()
        if not url:
            return None
        async with http_partage.vue("voxtral_etat", timeout=httpx.Timeout(2.0, connect=2.0)) as c:
            r = await c.get(f"{url}/voxtral/state")
        r.raise_for_status()
        return r.json()
    except Exception as e:  # noqa: BLE001
        log.debug("État de Voxtral illisible — lots non retenus", erreur=str(e) or type(e).__name__)
        return None


async def lots_retenus() -> bool:
    """Vrai si une transcription Voxtral est en cours — cache `RELECTURE_S`, ne lève jamais."""
    global _cache, _avant
    maintenant = time.monotonic()
    if _cache is not None and maintenant - _cache[0] < RELECTURE_S:
        return _cache[1]
    occupe = transcription_en_cours(await _lire_etat())
    _cache = (maintenant, occupe)
    if occupe != _avant:
        if occupe:
            log.info("Transcription Voxtral en cours — lots IA en attente")
        else:
            log.info("Voxtral libre — lots IA repris")
        _avant = occupe
    return occupe


def _reinitialiser() -> None:
    """Pour les tests."""
    global _cache, _avant
    _cache, _avant = None, False
