"""
Cache des titres Plex (étape 6, lycostorrent) sur un VRAI PostgreSQL
=====================================================================
La réservation du droit de lire Plex (`possession._reserver`) passe par un INSERT … ON CONFLICT DO NOTHING
du dialecte PostgreSQL et un UPDATE conditionnel sur des `timestamptz` : la suite normale (SQLite) n'exerce
ni l'un ni l'autre. Ces tests ne tournent qu'avec `PG_TEST_DATABASE_URL` (base jetable).
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

from models.medias_recherche import PlexTitre, PlexTitresReleve
from services.medias_recherche import possession

PG_URL = os.environ.get("PG_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not PG_URL, reason="PG_TEST_DATABASE_URL non définie")


@pytest_asyncio.fixture
async def fabrique_pg(monkeypatch):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    moteur = create_async_engine(PG_URL)
    async with moteur.begin() as conn:
        await conn.execute(text("DROP TABLE IF EXISTS plex_titres, plex_titres_releve CASCADE"))
        for table in (PlexTitre.__table__, PlexTitresReleve.__table__):
            await conn.run_sync(lambda c, t=table: t.create(c))
    # Plex « réglé » (adresse et jeton fictifs) et lu par un faux client : aucun appel réseau.
    monkeypatch.setattr(possession, "_config", lambda: ("http://plex.test:32400", "jeton-fictif"))
    appels = {"n": 0}

    async def fausse_lecture(*_a, **_k):
        appels["n"] += 1
        await asyncio.sleep(0.05)   # laisse à l'autre processus le temps de tenter sa chance
        return []

    monkeypatch.setattr(possession.plex, "bibliotheques_films", fausse_lecture)
    monkeypatch.setattr(possession.plex, "bibliotheques_series", fausse_lecture)
    yield async_sessionmaker(moteur, class_=AsyncSession, expire_on_commit=False), appels
    async with moteur.begin() as conn:
        await conn.execute(text("DROP TABLE IF EXISTS plex_titres, plex_titres_releve CASCADE"))
    await moteur.dispose()


async def test_pg_un_seul_processus_obtient_le_droit_de_lire_plex(fabrique_pg):
    fabrique, _ = fabrique_pg

    async def tenter():
        async with fabrique() as s:
            return await possession._reserver(s)

    resultats = await asyncio.gather(*(tenter() for _ in range(6)))
    assert sorted(resultats) == [False] * 5 + [True]


async def test_pg_rafraichissement_concurrent_puis_cache_frais(fabrique_pg):
    fabrique, appels = fabrique_pg

    async def passe():
        async with fabrique() as s:
            return await possession.rafraichir_si_perime(s)

    etats = await asyncio.gather(passe(), passe())
    assert sorted(etats) == ["ok", "pause"]
    assert appels["n"] == 2          # films + séries, lus UNE fois (un seul processus)
    async with fabrique() as s:
        assert await possession.rafraichir_si_perime(s) == "frais"
        assert await possession.etat_plex(s) == "ok"
        assert await possession.charger(s) is not None


async def test_pg_cache_perime_relu_apres_la_pause(fabrique_pg):
    from sqlalchemy import update

    fabrique, appels = fabrique_pg
    async with fabrique() as s:
        assert await possession.rafraichir_si_perime(s) == "ok"
        vieux = datetime.now(timezone.utc) - possession.VALIDITE - timedelta(minutes=1)
        # Cache périmé mais essai récent : on attend la fin de la pause.
        await s.execute(update(PlexTitresReleve).values(rafraichi_le=vieux))
        await s.commit()
        assert await possession.rafraichir_si_perime(s) == "pause"
        # Pause écoulée : relu.
        await s.execute(update(PlexTitresReleve).values(
            tente_le=datetime.now(timezone.utc) - possession.PAUSE_APRES_ESSAI - timedelta(seconds=5)))
        await s.commit()
        assert await possession.rafraichir_si_perime(s) == "ok"
    assert appels["n"] == 4
