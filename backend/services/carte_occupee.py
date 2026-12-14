"""
« La carte graphique est occupée » — dit en clair, et vite (14/12/2026)
======================================================================
La carte est partagée (jeux, assistant vocal, autres applis). Quand elle est pleine, Ollama n'arrive pas
à charger le modèle et ne répond RIEN : la passerelle coupe à 300 s, l'appel était rejoué, et l'écran
affichait « échec » dix minutes plus tard, sans dire pourquoi.

Le seul signe fiable est l'absence du PREMIER MOT : `/api/ps` cite aussi un modèle encore en cours de
chargement, et Ollama ne donne pas la mémoire libre. Un chargement normal prend quelques secondes.
"""
from __future__ import annotations

import asyncio
import json

import httpx

from services.classement_echecs import EchecAttendu, cause_reelle

# Attente du premier mot pour un geste fait à l'écran. Chargement normal mesuré : 3 à 8 s.
ATTENTE_PREMIER_MOT_S = 90.0

OCCUPEE = ("La carte graphique est occupée (un jeu ou une autre tâche l'utilise) : l'IA n'a pas pu répondre. "
           "Réessaie plus tard.")
SANS_DOUTE_OCCUPEE = ("L'IA n'a pas répondu à temps : la carte graphique est sans doute occupée (un jeu ou une autre "
                      "tâche l'utilise). Réessaie plus tard.")

_CHEMINS_IA = ("/api/generate", "/api/chat")


class CarteOccupee(EchecAttendu):
    """Aucun premier mot dans le délai accordé : ni rejoué, ni reporté, le message va tel quel à l'écran."""

    def __init__(self, message: str = OCCUPEE):
        super().__init__(message)


def delai_ia_depasse(exc: BaseException | None) -> bool:
    """
    L'IA (et elle seule) a-t-elle laissé passer son délai ? Vrai pour un 504 de la passerelle ou une lecture
    sans réponse sur un appel de génération. Un délai de Tika, du NAS ou d'un site n'est pas concerné.
    """
    exc = cause_reelle(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        if exc.response.status_code != 504:
            return False
    elif not isinstance(exc, httpx.ReadTimeout):
        return False
    try:
        return exc.request.url.path.endswith(_CHEMINS_IA)
    except RuntimeError:   # exception httpx sans requête attachée
        return False


async def generer_sans_attendre(client, payload: dict, attente_max: float) -> dict:
    """
    `/api/generate` en flux, pour voir arriver le premier mot. Rend la même chose qu'une réponse d'un bloc
    (`response` = texte complet, plus les mesures de fin). Passé `attente_max` sans rien : `CarteOccupee`.
    Une fois l'IA partie, plus de limite ici : seul compte le délai habituel entre deux morceaux.
    """
    morceaux: list[str] = []
    try:
        async with asyncio.timeout(attente_max) as limite:
            async with client.stream("POST", "/api/generate", json={**payload, "stream": True}) as reponse:
                if reponse.status_code >= 400:
                    await reponse.aread()   # le motif d'Ollama est dans le corps : lu avant de lever
                reponse.raise_for_status()
                async for ligne in reponse.aiter_lines():
                    if not ligne:
                        continue
                    limite.reschedule(None)
                    donnees = json.loads(ligne)
                    if erreur := donnees.get("error"):
                        raise RuntimeError(f"Ollama : {str(erreur)[:200]}")
                    morceaux.append(donnees.get("response") or "")
                    if donnees.get("done"):
                        return {**donnees, "response": "".join(morceaux)}
    except TimeoutError as e:   # seul `asyncio.timeout` lève celui-ci : les délais httpx ont leur propre type
        raise CarteOccupee() from e
    raise RuntimeError("Réponse de l'IA interrompue avant la fin.")
