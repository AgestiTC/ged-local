"""
Réindexation automatique du wiki (03/12/2026) : une fois par nuit, seulement si BookStack est configuré et le
réglage actif, jamais en double (indexation déjà en file). Données FICTIVES.
"""
from contextlib import asynccontextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from models.job import Job
from services import runtime_config, wiki_auto

PARIS = ZoneInfo("Europe/Paris")


@pytest.fixture
def cadre(db_session, monkeypatch):
    """Le planificateur ouvre sa propre session : on lui donne celle du test, à 03:40 heure de Paris."""
    import database

    @asynccontextmanager
    async def session():
        yield db_session

    monkeypatch.setattr(database, "AsyncSessionLocal", session)
    monkeypatch.setattr(wiki_auto, "maintenant_local", lambda: datetime(2026, 12, 3, 3, 40, tzinfo=PARIS))
    monkeypatch.setattr("services.bookstack_service.BookStackService.configured", property(lambda self: True))
    reglages: dict[str, str] = {}
    monkeypatch.setattr(runtime_config, "effective",
                        lambda cle: reglages.get(cle, runtime_config._DEFAULTS[cle]() if cle in runtime_config._DEFAULTS else None))
    return db_session, reglages


async def _jobs(db) -> list[Job]:
    return list((await db.execute(select(Job).where(Job.type == "index_wiki"))).scalars().all())


@pytest.mark.asyncio
async def test_enfile_une_fois_par_nuit(cadre):
    db, _ = cadre
    assert await wiki_auto.planifier() is not None
    jobs = await _jobs(db)
    assert len(jobs) == 1 and jobs[0].parametres.get("auto") is True
    jobs[0].statut = "completed"
    jobs[0].created_at = datetime(2026, 12, 3, 3, 35, tzinfo=PARIS)   # l'horloge du test est figée à 03:40
    await db.commit()
    assert await wiki_auto.planifier() is None           # déjà passé cette nuit
    assert len(await _jobs(db)) == 1


@pytest.mark.asyncio
async def test_pas_de_doublon_si_une_indexation_attend(cadre):
    db, _ = cadre
    db.add(Job(type="index_wiki", statut="pending", parametres={}))   # lancée à la main, pas encore faite
    await db.commit()
    assert await wiki_auto.planifier() is None
    assert len(await _jobs(db)) == 1


@pytest.mark.asyncio
async def test_coupee_ou_sans_bookstack(cadre, monkeypatch):
    db, reglages = cadre
    reglages["wiki_reindex_actif"] = "false"
    assert await wiki_auto.planifier() is None
    reglages["wiki_reindex_actif"] = "true"
    monkeypatch.setattr("services.bookstack_service.BookStackService.configured", property(lambda self: False))
    assert await wiki_auto.planifier() is None
    assert await _jobs(db) == []


@pytest.mark.asyncio
async def test_pas_avant_l_heure(cadre, monkeypatch):
    db, _ = cadre
    monkeypatch.setattr(wiki_auto, "maintenant_local", lambda: datetime(2026, 12, 3, 14, 0, tzinfo=PARIS))
    assert await wiki_auto.planifier() is None


@pytest.mark.asyncio
async def test_etat_et_reglage_valide(client, db_session):
    r = await client.get("/api/wiki/index/etat")
    assert r.status_code == 200
    assert r.json()["heure"] == "03:30" and r.json()["actif"] is True and r.json()["dernier"] is None
    refus = await client.put("/api/system/config", json={"wiki_reindex_heure": "25:99"})
    assert refus.status_code == 422
    refus = await client.put("/api/system/config", json={"wiki_reindex_actif": "peut-être"})
    assert refus.status_code == 422
