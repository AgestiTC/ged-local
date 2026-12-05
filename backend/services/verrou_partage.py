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
- Base injoignable (OperationalError, InterfaceError, OSError…) : fail-open ci-dessus. En revanche un POOL
  SATURÉ (`sqlalchemy.exc.TimeoutError`) n'est PAS une panne : c'est « pas de connexion libre », donc
  « place occupée » — on attend et on réessaie jusqu'à l'échéance (puis `VerrouIndisponible`). Le
  fail-open n'a jamais lieu quand Tika est le plus chargé.
- SQLite (tests, mono-processus) : pas de verrou partagé, le sémaphore local suffit.

Consommation de connexions (pool PAR processus) : somme des budgets des classes du worker (gpu + io +
fond + depot) + verrous tenus (≤ `places`) + sessions de l'API ≤ `db_pool_size` + `db_max_overflow`. Un
verrou tenu garde SA connexion pendant tout le bloc (jusqu'à 10 min pour Tika) ; une tâche qui attend
ne garde une connexion que le temps d'un essai.
"""
from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.exc import TimeoutError as PoolSature
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from logger import get_logger

log = get_logger(__name__)

# `classid` des verrous d'avis de ce module (« MA » de Matothèque) ; ≠ `_REPRISE_LOCK` du worker, qui
# utilise la forme à UNE clé bigint (espace de verrous distinct).
CLASSE_VERROU = 0x4D41
# Numéro de ressource : l'objet du verrou vaut `numéro × 1000 + place`.
RESSOURCES: dict[str, int] = {"tika": 1, "transcription": 2}


class VerrouIndisponible(RuntimeError):
    """La ressource est restée occupée au-delà de `attente_max_s` : ne PAS réessayer à l'aveugle."""


def _moteur_partage() -> AsyncEngine | None:
    """Moteur PostgreSQL de l'application, ou None (SQLite : pas de verrou partagé). Point de patch des tests."""
    from database import engine
    return engine if engine.dialect.name.startswith("postgres") else None


async def _fermer(conn: AsyncConnection) -> None:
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


_en_fermeture: set[asyncio.Task] = set()   # références gardées : une tâche sans référence peut être ramassée


async def _ouvrir(moteur: AsyncEngine) -> AsyncConnection:
    """Ouvre une connexion SANS la perdre si l'appelant est annulé pendant l'attente : la connexion sortie
    du pool est alors rendue (rollback + fermeture) dès qu'elle arrive, au lieu d'attendre le ramasse-miettes."""
    tache = asyncio.ensure_future(moteur.connect())
    try:
        return await asyncio.shield(tache)
    except asyncio.CancelledError:
        def _rendre(t: asyncio.Future) -> None:
            if t.cancelled() or t.exception() is not None:
                return
            suite = asyncio.ensure_future(_fermer(t.result()))
            _en_fermeture.add(suite)
            suite.add_done_callback(_en_fermeture.discard)
        if tache.done():
            _rendre(tache)
        else:
            tache.add_done_callback(_rendre)
        raise


async def _acquerir(moteur: AsyncEngine, ressource: str, places: int,
                    attente_max_s: float) -> AsyncConnection | None:
    """Connexion tenant une place, ou None si la base est injoignable (fail-open). Lève `VerrouIndisponible`."""
    echeance = asyncio.get_running_loop().time() + attente_max_s
    base = RESSOURCES[ressource] * 1000
    while True:
        conn: AsyncConnection | None = None
        try:
            conn = await _ouvrir(moteur)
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
        except PoolSature:
            # Pool saturé : pas une panne, une place « occupée » — on attend et on réessaie plus bas.
            log.warning("Verrou partagé : pool de connexions saturé, nouvel essai", ressource=ressource)
        except Exception as e:  # noqa: BLE001 — base injoignable : fail-open documenté en tête de module
            log.warning("Verrou partagé indisponible — poursuite avec le seul verrou local",
                        ressource=ressource, erreur=str(e))
            if conn is not None:
                await _fermer(conn)
            return None
        if conn is not None:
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
