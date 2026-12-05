"""Planificateurs du worker (plan cohérence-structure, étape 14, lot B) : liste ordonnée, lancement, arrêt complet."""
import asyncio

import pytest

from services import scheduler
from services.scheduler import PLANIFICATEURS

HANDLERS_TOUS = {"inventaire_nuit", "docs_cockpit", "rattrapage_nuit", "mail_releve", "contacts_synchro",
                 "agenda_synchro", "taches_synchro"}


@pytest.fixture
def faux(monkeypatch):
    """Remplace chaque fabrique par une coroutine qui dort ; note les appels et l'argument `apres`."""
    appels: list[tuple[str, object]] = []

    def fabrique_de(p):
        def _f(*args):
            appels.append((p.nom, args[0] if args else None))

            async def _dort():
                await asyncio.sleep(3600)
            return _dort()
        return _f

    from dataclasses import replace
    monkeypatch.setattr(scheduler, "PLANIFICATEURS", tuple(replace(p, fabrique=fabrique_de(p)) for p in PLANIFICATEURS))
    return appels


def test_noms_uniques_et_ordre_historique():
    noms = [p.nom for p in PLANIFICATEURS]
    assert len(noms) == len(set(noms)) == 14
    assert noms[:7] == ["sauvegarde", "synchro", "prewarm", "notifications", "echeances", "matryoshka", "requetes"]
    assert noms[-4:] == ["mail.releve", "contacts.synchro", "agenda.synchro", "taches.synchro"]
    assert [p.nom for p in PLANIFICATEURS if p.apres] == ["requetes"]


async def test_sans_handler_sept_taches(faux):
    taches = scheduler.lancer(set())
    try:
        assert len(taches) == 7 and "inventaire" not in taches
    finally:
        await scheduler.arreter(taches)


async def test_avec_tous_les_handlers_quatorze_taches(faux):
    taches = scheduler.lancer(HANDLERS_TOUS)
    try:
        assert list(taches) == [p.nom for p in PLANIFICATEURS]
    finally:
        await scheduler.arreter(taches)


async def test_requetes_recoit_la_tache_matryoshka(faux):
    taches = scheduler.lancer(set())
    try:
        recu = dict(faux)["requetes"]
        assert recu is taches["matryoshka"]
    finally:
        await scheduler.arreter(taches)


async def test_arreter_annule_les_quatorze(faux):
    taches = scheduler.lancer(HANDLERS_TOUS)
    liste = list(taches.values())
    await scheduler.arreter(taches)
    assert len(liste) == 14 and all(t.cancelled() for t in liste) and not taches
