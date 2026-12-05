"""
Verrou de ressource PARTAGÉ entre processus (plan cohérence-structure, étape 12)
=================================================================================
Tika (et la transcription Voxtral) ne supportent qu'un nombre borné de requêtes simultanées. Le
sémaphore asyncio d'avant ne bornait que le PROCESSUS : avec 2 workers API + 1 worker dédié, jusqu'à 3
envois simultanés à un Tika de 2 cœurs. Ce module ajoute un verrou consultatif PostgreSQL
(`pg_try_advisory_xact_lock`) pour que `tika_concurrence` soit le total TOUS processus confondus.

Principe
--------
1. le sémaphore LOCAL (`local`) d'abord : au plus `places` tâches d'un processus interrogent la base ;
2. puis une « place » libre parmi `places` clés (`classid` = `CLASSE_VERROU`, `objid` =
   ressource × 1000 + place), prise par INTERROGATION (`try`, jamais bloquante : une connexion
   bloquée dans `pg_advisory_lock` ne serait pas annulable proprement) toutes les 0,5 à 1 s ;
3. le verrou est TRANSACTIONNEL et vit sur une connexion DÉDIÉE tenue ouverte pendant tout le bloc ;
   `rollback` + fermeture le libèrent — et la mort du processus aussi (la base ferme la connexion).
   Jamais de verrou de SESSION : il fuirait sur une connexion rendue au pool (piège documenté dans
   `job_worker.start`).

Limites assumées
----------------
- Sans équité : le premier qui interroge au bon moment passe (pas de file FIFO globale).
- Une transaction reste ouverte jusqu'à 10 min (délai de lecture Tika) : PostgreSQL ne doit PAS avoir
  d'`idle_in_transaction_session_timeout` plus court, sinon il tuerait la connexion et le verrou serait
  perdu (la requête Tika, elle, continuerait : on retombe alors sur le seul verrou local).
- Fail-open : si la base est injoignable au moment de prendre le verrou, on poursuit avec le seul
  verrou local (la même base est de toute façon nécessaire au job ; une panne de base ne doit pas
  figer l'indexation en plus).
- SQLite (tests, mono-processus) : pas de verrou partagé, le sémaphore local suffit.
"""
from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text

from logger import get_logger

log = get_logger(__name__)

# `classid` des verrous d'avis de ce module (« MA » de Matothèque) ; ≠ `_REPRISE_LOCK` du worker, qui
# utilise la forme à UNE clé bigint (espace de verrous distinct).
CLASSE_VERROU = 0x4D41
# Numéro de ressource : l'objet du verrou vaut `numéro × 1000 + place`.
RESSOURCES: dict[str, int] = {"tika": 1, "transcription": 2}


class VerrouIndisponible(RuntimeError):
    """La ressource est restée occupée au-delà de `attente_max_s` : ne PAS réessayer à l'aveugle."""


def _moteur_partage():
    """Moteur PostgreSQL de l'application, ou None (SQLite : pas de verrou partagé). Point de patch des tests."""
    from database import engine
    return engine if engine.dialect.name.startswith("postgres") else None


async def _fermer(conn) -> None:
    """Rollback (libère le verrou transactionnel) puis fermeture, à l'abri d'une annulation. Ne lève jamais."""
    async def _liberer() -> None:
        try:
            await conn.rollback()
        finally:
            await conn.close()

    try:
        await asyncio.shield(_liberer())
    except Exception as e:  # noqa: BLE001 — la base ferme de toute façon la connexion à la mort du processus
        log.warning("Libération du verrou partagé incomplète", erreur=str(e))


async def _acquerir(moteur, ressource: str, places: int, attente_max_s: float):
    """Connexion tenant une place, ou None si la base est injoignable (fail-open). Lève `VerrouIndisponible`."""
    echeance = asyncio.get_running_loop().time() + attente_max_s
    base = RESSOURCES[ressource] * 1000
    while True:
        conn = None
        try:
            conn = await moteur.connect()
            for place in range(places):
                obtenu = (await conn.execute(
                    text("SELECT pg_try_advisory_xact_lock(CAST(:c AS integer), CAST(:o AS integer))"),
                    {"c": CLASSE_VERROU, "o": base + place})).scalar()
                if obtenu:
                    return conn
        except asyncio.CancelledError:
            if conn is not None:
                await _fermer(conn)
            raise
        except Exception as e:  # noqa: BLE001 — fail-open documenté en tête de module
            log.warning("Verrou partagé indisponible — poursuite avec le seul verrou local",
                        ressource=ressource, erreur=str(e))
            if conn is not None:
                await _fermer(conn)
            return None
        await _fermer(conn)   # aucune place : on rend la connexion pendant l'attente
        if asyncio.get_running_loop().time() >= echeance:
            raise VerrouIndisponible(f"{ressource} occupé depuis {int(attente_max_s // 60)} min")
        await asyncio.sleep(0.5 + random.random() * 0.5)


@asynccontextmanager
async def verrou(ressource: str, places: int, *, attente_max_s: float,
                 local: asyncio.Semaphore) -> AsyncIterator[None]:
    """
    Tient une des `places` places de `ressource` pour toute la durée du bloc `async with`.

    `local` : sémaphore du processus (déjà dimensionné sur `places`), pris en premier.
    Lève `VerrouIndisponible` si aucune place ne se libère en `attente_max_s` secondes.
    """
    if ressource not in RESSOURCES:
        raise KeyError(f"Ressource de verrou inconnue : {ressource}")
    places = max(1, places)
    async with local:
        moteur = _moteur_partage()
        conn = await _acquerir(moteur, ressource, places, attente_max_s) if moteur is not None else None
        try:
            yield
        finally:
            if conn is not None:
                await _fermer(conn)
