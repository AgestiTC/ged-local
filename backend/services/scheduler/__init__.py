"""
Planificateurs de fond du worker (plan cohérence-structure, étape 14, lot B).

Avant : 14 tâches asyncio lancées à la main dans `job_worker.start()`, chacune dans une variable globale, et un
`stop()` qui en oubliait quatre (mails, contacts, agendas, tâches). Désormais une LISTE ordonnée
(`PLANIFICATEURS`) : `lancer` les démarre, `arreter` les annule TOUTES. Pour en ajouter un : un module ici, une
ligne dans la liste.

`exige_handler` : le planificateur ne tourne que là où le handler de sa tâche est enregistré (le worker, pas
l'API). `apres` : nom d'un planificateur dont la tâche lui est passée (attendre sa fin avant de commencer).
Ce paquet importe `job_worker` ; `job_worker.start()` l'importe DANS la fonction (jamais au chargement).
"""
import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from logger import get_logger
from services.scheduler import (
    docs_cockpit,
    echeances,
    inventaire,
    matryoshka,
    notifications,
    prewarm,
    rattrapage,
    requetes,
    sauvegarde,
    synchro,
)

log = get_logger(__name__)


@dataclass(frozen=True)
class Planificateur:
    nom: str
    fabrique: Callable[..., Coroutine[Any, Any, None]]
    exige_handler: str | None = None
    apres: str | None = None


def _mail_releve():
    from services.mail import releve
    return releve.planificateur()


def _contacts_synchro():
    from services.contacts import synchro as contacts
    return contacts.planificateur()


def _agenda_synchro():
    from services.agenda import synchro as agenda
    return agenda.planificateur()


def _taches_synchro():
    from services.taches import synchro as taches
    return taches.planificateur()


def _remarkable():
    from services.remarkable import taches as remarkable
    return remarkable.planificateur()


def _plaud():
    from services.plaud import taches as plaud
    return plaud.planificateur()


def _seedmover():
    from services.telechargements import releve
    return releve.planificateur()


def _plex_titres():
    from services.medias_recherche import possession
    return possession.planificateur()


def _veille_auto():
    from services import veille_auto
    return veille_auto.planificateur()


# Même ordre que l'ancien `start()`. Les 5 derniers : import paresseux, là où leur tâche est enregistrée.
PLANIFICATEURS: tuple[Planificateur, ...] = (
    Planificateur("sauvegarde", sauvegarde._backup_scheduler),                   # sauvegarde auto de la base
    Planificateur("synchro", synchro._sync_scheduler),                           # synchro auto des sources
    Planificateur("prewarm", prewarm._prewarm_scheduler),                        # garde le modèle de rapport chaud
    Planificateur("notifications", notifications._notifications_scheduler),      # bilan « idées d'évolution »
    Planificateur("echeances", echeances._jalons_scheduler),                     # échéances du planning (cloche)
    # Backfill + index HNSW (E7, une fois). Référence GARDÉE et arrêt propre (audit du 28/09/2026).
    Planificateur("matryoshka", matryoshka._matryoshka_scheduler),
    Planificateur("requetes", requetes._requetes_scheduler, apres="matryoshka"),  # après Matryoshka
    Planificateur("inventaire", inventaire._inventaire_scheduler, exige_handler="inventaire_nuit"),
    Planificateur("docs_cockpit", docs_cockpit._docs_cockpit_scheduler, exige_handler="docs_cockpit"),
    Planificateur("rattrapage", rattrapage._rattrapage_scheduler, exige_handler="rattrapage_nuit"),
    Planificateur("mail.releve", _mail_releve, exige_handler="mail_releve"),
    Planificateur("contacts.synchro", _contacts_synchro, exige_handler="contacts_synchro"),
    Planificateur("agenda.synchro", _agenda_synchro, exige_handler="agenda_synchro"),
    Planificateur("taches.synchro", _taches_synchro, exige_handler="taches_synchro"),
    Planificateur("remarkable", _remarkable, exige_handler="remarkable_synchro"),
    Planificateur("plaud", _plaud, exige_handler="plaud_synchro"),
    Planificateur("seedmover", _seedmover),                                      # relève SeedMover → cloche
    Planificateur("plex_titres", _plex_titres),                                  # cache des titres Plex (recherche de médias)
    # Relevé automatique de la veille : sans effet tant que l'interrupteur général est éteint (défaut).
    Planificateur("veille_auto", _veille_auto),
)


def lancer(handlers) -> dict[str, asyncio.Task]:
    """Démarre les planificateurs applicables (handlers = noms de types enregistrés) ; rend leurs tâches par nom."""
    taches: dict[str, asyncio.Task] = {}
    try:
        for p in PLANIFICATEURS:
            if p.exige_handler is not None and p.exige_handler not in handlers:
                continue
            coro = p.fabrique(taches.get(p.apres)) if p.apres else p.fabrique()
            taches[p.nom] = asyncio.create_task(coro, name=f"planificateur:{p.nom}")
    except Exception:
        # Une fabrique paresseuse a échoué (ImportError…) : rien ne doit rester orphelin.
        for tache in taches.values():
            tache.cancel()
        raise
    return taches


async def arreter(taches: dict[str, asyncio.Task]) -> None:
    """Annule TOUTES les tâches des planificateurs et attend leur fin."""
    for tache in taches.values():
        tache.cancel()
    resultats = await asyncio.gather(*taches.values(), return_exceptions=True)
    for nom, res in zip(taches, resultats):
        if isinstance(res, Exception):
            log.warning("Planificateur terminé en erreur", planificateur=nom, erreur=str(res) or type(res).__name__)
    taches.clear()
