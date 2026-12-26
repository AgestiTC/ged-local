"""Planificateurs du worker (plan cohérence-structure, étape 14, lot B) : liste ordonnée, lancement, arrêt complet."""
import asyncio

import pytest

from services import scheduler
from services.scheduler import PLANIFICATEURS

HANDLERS_TOUS = {"inventaire_nuit", "docs_cockpit", "rattrapage_nuit", "mail_releve", "contacts_synchro",
                 "agenda_synchro", "taches_synchro", "remarkable_synchro", "plaud_synchro"}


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
    assert len(noms) == len(set(noms)) == 19
    assert noms[:7] == ["sauvegarde", "synchro", "prewarm", "notifications", "echeances", "matryoshka", "requetes"]
    assert noms[-9:] == ["mail.releve", "contacts.synchro", "agenda.synchro", "taches.synchro", "remarkable", "plaud",
                         "seedmover", "plex_titres", "veille_auto"]
    assert [p.nom for p in PLANIFICATEURS if p.apres] == ["requetes"]


async def test_sans_handler_neuf_taches(faux):
    taches = scheduler.lancer(set())
    try:
        assert len(taches) == 10 and "inventaire" not in taches and "seedmover" in taches and "plex_titres" in taches
        assert "veille_auto" in taches
    finally:
        await scheduler.arreter(taches)


async def test_avec_tous_les_handlers_dix_huit_taches(faux):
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


async def test_arreter_annule_les_dix_huit(faux):
    taches = scheduler.lancer(HANDLERS_TOUS)
    liste = list(taches.values())
    await scheduler.arreter(taches)
    assert len(liste) == 19 and all(t.cancelled() for t in liste) and not taches


async def test_une_tache_deja_en_echec_n_empeche_pas_l_annulation_des_autres(faux):
    taches = scheduler.lancer(set())
    async def _boum():
        raise RuntimeError("boum")
    taches["sauvegarde"].cancel()
    taches["sauvegarde"] = asyncio.create_task(_boum())
    await asyncio.sleep(0)
    autres = [t for n, t in taches.items() if n != "sauvegarde"]
    await scheduler.arreter(taches)
    assert all(t.cancelled() for t in autres) and not taches


async def test_fabrique_qui_leve_ne_laisse_aucune_tache(monkeypatch, faux):
    from dataclasses import replace

    def _casse():
        raise ImportError("module absent")

    liste = list(scheduler.PLANIFICATEURS)
    liste[3] = replace(liste[3], fabrique=_casse)
    monkeypatch.setattr(scheduler, "PLANIFICATEURS", tuple(liste))
    avant = {t for t in asyncio.all_tasks()}
    with pytest.raises(ImportError):
        scheduler.lancer(set())
    await asyncio.sleep(0)
    vivantes = [t for t in asyncio.all_tasks() - avant if t.get_name().startswith("planificateur:") and not t.done()]
    assert not vivantes


def test_fabriques_paresseuses_et_requetes_produisent_des_coroutines():
    for fab in (scheduler._mail_releve, scheduler._contacts_synchro, scheduler._agenda_synchro,
                scheduler._taches_synchro):
        coro = fab()
        assert asyncio.iscoroutine(coro)
        coro.close()
    coro = scheduler.requetes._requetes_scheduler(None)
    assert asyncio.iscoroutine(coro)
    coro.close()
