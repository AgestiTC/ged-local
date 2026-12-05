"""
Healthcheck du worker (plan cohérence-structure, étape 16) : un battement écrit en base par la boucle du
worker, lu par `python -m outils.healthcheck_worker` (code 1 si absent ou vieux de plus de 120 s).
Aucune donnée réelle, SQLite en mémoire.
"""
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from models.config import Config
from outils import healthcheck_worker
from services import battement_worker


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


@pytest.mark.asyncio
async def test_battement_recent_sain(db_session):
    await battement_worker.ecrire(db_session)
    code, _ = await healthcheck_worker.verifier(db_session)
    assert code == 0


@pytest.mark.asyncio
async def test_battement_ancien_malsain(db_session):
    await battement_worker.ecrire(db_session, maintenant=_maintenant() - timedelta(seconds=121))
    code, message = await healthcheck_worker.verifier(db_session)
    assert code == 1 and "121" in message


@pytest.mark.asyncio
async def test_battement_a_la_limite_reste_sain(db_session):
    await battement_worker.ecrire(db_session, maintenant=_maintenant() - timedelta(seconds=100))
    assert (await healthcheck_worker.verifier(db_session))[0] == 0


@pytest.mark.asyncio
async def test_battement_absent_malsain(db_session):
    code, message = await healthcheck_worker.verifier(db_session)
    assert code == 1 and message


@pytest.mark.asyncio
async def test_battement_illisible_malsain(db_session):
    db_session.add(Config(cle=battement_worker.CLE, valeur="pas une date"))
    await db_session.commit()
    assert (await healthcheck_worker.verifier(db_session))[0] == 1


@pytest.mark.asyncio
async def test_le_battement_est_un_upsert_une_seule_ligne(db_session):
    await battement_worker.ecrire(db_session)
    await battement_worker.ecrire(db_session)
    lignes = (await db_session.execute(select(Config).where(Config.cle == "worker_battement"))).scalars().all()
    assert len(lignes) == 1


@pytest.mark.asyncio
async def test_un_worker_bloque_passe_malsain(db_session):
    """Boucle bloquée = plus de battement : au-delà du seuil le verdict bascule."""
    t0 = _maintenant()
    await battement_worker.ecrire(db_session, maintenant=t0)
    assert (await healthcheck_worker.verifier(db_session, maintenant=t0 + timedelta(seconds=30)))[0] == 0
    assert (await healthcheck_worker.verifier(db_session, maintenant=t0 + timedelta(seconds=300)))[0] == 1


@pytest.mark.asyncio
async def test_tick_n_ecrit_qu_une_fois_par_intervalle(monkeypatch):
    ecrire = AsyncMock()
    monkeypatch.setattr(battement_worker, "_ecrire_en_base", ecrire)
    monkeypatch.setattr(battement_worker, "_dernier", 0.0)
    await battement_worker.tick()
    await battement_worker.tick()
    assert ecrire.await_count == 1
    # L'intervalle écoulé : on bat de nouveau.
    monkeypatch.setattr(battement_worker, "_dernier", time.monotonic() - battement_worker.INTERVALLE_S - 1)
    await battement_worker.tick()
    assert ecrire.await_count == 2


@pytest.mark.asyncio
async def test_tick_ne_leve_jamais(monkeypatch):
    monkeypatch.setattr(battement_worker, "_ecrire_en_base", AsyncMock(side_effect=RuntimeError("base HS")))
    monkeypatch.setattr(battement_worker, "_dernier", 0.0)
    await battement_worker.tick()   # un battement raté ne doit pas arrêter la boucle


@pytest.mark.asyncio
async def test_la_boucle_du_worker_bat(monkeypatch):
    import asyncio

    from services import job_worker
    tick = AsyncMock()
    monkeypatch.setattr(battement_worker, "tick", tick)
    monkeypatch.setattr(job_worker, "_relire_annulations", AsyncMock(side_effect=asyncio.CancelledError))
    with pytest.raises(asyncio.CancelledError):
        await job_worker._worker_loop()
    assert tick.await_count >= 1


@pytest.mark.asyncio
async def test_main_base_injoignable_donne_1(monkeypatch):
    class Cassee:
        def __call__(self):
            raise RuntimeError("base indisponible")
    monkeypatch.setattr(healthcheck_worker, "AsyncSessionLocal", Cassee())
    assert await healthcheck_worker.executer() == 1


def test_le_module_se_lance_en_ligne_de_commande():
    assert callable(healthcheck_worker.main)
