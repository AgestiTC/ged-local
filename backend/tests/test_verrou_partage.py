"""
Plan cohérence-structure, étape 12 — verrou de ressource partagé entre processus (Tika, Voxtral)
=============================================================================================
`tika_concurrence` était « par processus » : avec 2 workers API + 1 worker, jusqu'à 3 envois
simultanés. Le verrou consultatif PostgreSQL le rend GLOBAL. Sous SQLite (tests, mono-processus) il
se réduit au sémaphore local.

Les tests `postgres_only` exigent `PG_TEST_DATABASE_URL` (ou `INVENTAIRE_TEST_DATABASE_URL`).
"""
import asyncio
import contextvars
import os

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from services import verrou_partage
from services.verrou_partage import VerrouIndisponible, verrou

URL = os.environ.get("PG_TEST_DATABASE_URL") or os.environ.get("INVENTAIRE_TEST_DATABASE_URL", "")
postgres_only = pytest.mark.skipif(not URL, reason="PG_TEST_DATABASE_URL non définie")


async def _pic(n: int, **kw) -> int:
    """Lance `n` tâches qui tiennent le verrou 20 ms ; renvoie le plus grand nombre simultané."""
    en_cours = pic = 0
    local = asyncio.Semaphore(kw.pop("places_locales", 1))

    async def tache():
        nonlocal en_cours, pic
        async with verrou("tika", kw.get("places", 1), attente_max_s=kw.get("attente", 30), local=local):
            en_cours += 1
            pic = max(pic, en_cours)
            await asyncio.sleep(0.02)
            en_cours -= 1

    await asyncio.gather(*(tache() for _ in range(n)))
    return pic


def test_constantes():
    assert verrou_partage.CLASSE_VERROU == 0x4D41
    assert verrou_partage.RESSOURCES == {"tika": 1, "transcription": 2}
    assert issubclass(VerrouIndisponible, RuntimeError)


@pytest.mark.asyncio
async def test_sqlite_pas_de_moteur_partage_et_pic_un():
    assert verrou_partage._moteur_partage() is None
    assert await _pic(5) == 1


@pytest.mark.asyncio
async def test_sqlite_deux_places_locales_deux_en_parallele():
    assert await _pic(6, places_locales=2) == 2


@pytest.mark.asyncio
async def test_ressource_inconnue_est_refusee():
    with pytest.raises(KeyError):
        async with verrou("inconnue", 1, attente_max_s=1, local=asyncio.Semaphore(1)):
            pass


@pytest.mark.asyncio
async def test_le_verrou_local_est_libere_apres_une_exception():
    local = asyncio.Semaphore(1)
    with pytest.raises(ValueError):
        async with verrou("tika", 1, attente_max_s=1, local=local):
            raise ValueError("boum")
    assert not local.locked()


class _MoteurQuiEchoue:
    def connect(self):
        raise OSError("base injoignable")


@pytest.mark.asyncio
async def test_connexion_impossible_poursuit_avec_le_seul_verrou_local(monkeypatch):
    """Fail-open documenté : une base HS ne doit pas figer toute l'indexation (les jobs échoueraient de toute façon)."""
    monkeypatch.setattr(verrou_partage, "_moteur_partage", lambda: _MoteurQuiEchoue())
    assert await _pic(3) == 1


# ─── Tika : le verrou partagé et le nouvel essai ─────────────────────────────

@pytest.mark.asyncio
async def test_verrou_indisponible_n_est_pas_retente_par_tika(monkeypatch, tmp_path):
    import httpx
    from services import tika_service
    from services.tika_service import TikaService

    appels = 0
    f = tmp_path / "a.pdf"
    f.write_bytes(b"%PDF-1.4")

    def _faux_verrou():
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _cm():
            nonlocal appels
            appels += 1
            raise VerrouIndisponible("tika occupé depuis 30 min")
            yield  # pragma: no cover
        return _cm()

    monkeypatch.setattr(tika_service, "_verrou_tika", _faux_verrou)
    monkeypatch.setattr(TikaService, "_get_client",
                        lambda self, *_a, **_k: httpx.AsyncClient(base_url="http://tika"))
    monkeypatch.setattr(TikaService.extract_metadata.retry, "wait", lambda *_a, **_k: 0)
    with pytest.raises(VerrouIndisponible):
        await TikaService(base_url="http://tika").extract_metadata(f)
    assert appels == 1


# ─── Moteur simulé : pool saturé, annulation pendant l'ouverture ─────────────

class _ConnFausse:
    def __init__(self, obtenu=True):
        self.obtenu, self.fermee, self.rollbacks = obtenu, False, 0

    async def execute(self, *_a, **_k):
        from unittest.mock import MagicMock
        r = MagicMock()
        r.scalar.return_value = self.obtenu
        return r

    async def rollback(self):
        self.rollbacks += 1

    async def close(self):
        self.fermee = True


@pytest.mark.asyncio
async def test_pool_sature_n_est_pas_un_fail_open(monkeypatch):
    """`sqlalchemy.exc.TimeoutError` = pas de connexion libre : on réessaie, on ne passe PAS sans verrou."""
    from sqlalchemy.exc import TimeoutError as PoolSature
    conn = _ConnFausse()
    essais = []

    class Moteur:
        async def connect(self):
            essais.append(1)
            if len(essais) == 1:
                raise PoolSature("QueuePool limit")
            return conn

    async def _sans_attente(_s):
        return None

    monkeypatch.setattr(verrou_partage, "_moteur_partage", lambda: Moteur())
    monkeypatch.setattr(verrou_partage.asyncio, "sleep", _sans_attente)
    async with verrou("tika", 1, attente_max_s=30, local=asyncio.Semaphore(1)):
        assert len(essais) == 2 and not conn.fermee   # verrou pris au 2e tour, connexion tenue
    assert conn.fermee and conn.rollbacks == 1


@pytest.mark.asyncio
async def test_pool_sature_jusqu_a_l_echeance_leve_verrou_indisponible(monkeypatch):
    from sqlalchemy.exc import TimeoutError as PoolSature

    class Moteur:
        async def connect(self):
            raise PoolSature("QueuePool limit")

    monkeypatch.setattr(verrou_partage, "_moteur_partage", lambda: Moteur())
    with pytest.raises(VerrouIndisponible):
        async with verrou("tika", 1, attente_max_s=0.2, local=asyncio.Semaphore(1)):
            pytest.fail("ne doit pas entrer sans verrou")


@pytest.mark.asyncio
async def test_annulation_pendant_l_ouverture_rend_la_connexion(monkeypatch):
    conn = _ConnFausse()
    ouverte = asyncio.Event()

    class Moteur:
        async def connect(self):
            ouverte.set()
            await asyncio.sleep(0.2)   # la connexion arrive APRÈS l'annulation
            return conn

    monkeypatch.setattr(verrou_partage, "_moteur_partage", lambda: Moteur())

    async def attendre():
        async with verrou("tika", 1, attente_max_s=30, local=asyncio.Semaphore(1)):
            pytest.fail("ne doit pas entrer")

    tache = asyncio.create_task(attendre())
    await ouverte.wait()
    tache.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tache
    await asyncio.sleep(0.4)
    assert conn.fermee and conn.rollbacks == 1


@pytest.mark.asyncio
async def test_verrou_tika_transmet_ressource_places_et_attente(monkeypatch):
    from config import get_settings
    from services import tika_service
    recu = {}

    def espion(ressource, places, *, attente_max_s, local):
        recu.update(ressource=ressource, places=places, attente_max_s=attente_max_s, local=local)
        return "contexte"

    monkeypatch.setattr(verrou_partage, "verrou", espion)
    assert tika_service._verrou_tika() == "contexte"
    assert recu["ressource"] == "tika" and recu["attente_max_s"] == 1800 == tika_service.ATTENTE_MAX_S
    assert recu["places"] == max(1, get_settings().tika_concurrence)
    assert isinstance(recu["local"], asyncio.Semaphore)


# ─── PostgreSQL réel : deux moteurs = deux processus ─────────────────────────

@pytest_asyncio.fixture
async def deux_moteurs(monkeypatch):
    if not URL:
        pytest.skip("PG_TEST_DATABASE_URL non définie")
    a, b = create_async_engine(URL), create_async_engine(URL)
    yield a, b
    await a.dispose()
    await b.dispose()


def _utiliser(monkeypatch, moteur):
    monkeypatch.setattr(verrou_partage, "_moteur_partage", lambda: moteur)


async def _verrous_tenus(moteur) -> int:
    async with moteur.connect() as c:
        return (await c.execute(text(
            "SELECT count(*) FROM pg_locks WHERE locktype='advisory' AND classid=:c"),
            {"c": verrou_partage.CLASSE_VERROU})).scalar()


_MOTEUR_COURANT: contextvars.ContextVar = contextvars.ContextVar("moteur_courant")


@postgres_only
@pytest.mark.asyncio
async def test_pg_deux_processus_un_seul_a_la_fois(deux_moteurs, monkeypatch):
    """Chaque tâche asyncio a son contexte : elle joue un « processus » avec SON moteur."""
    a, b = deux_moteurs
    monkeypatch.setattr(verrou_partage, "_moteur_partage", lambda: _MOTEUR_COURANT.get())
    dedans = pic = 0

    async def processus(moteur):
        nonlocal dedans, pic
        _MOTEUR_COURANT.set(moteur)
        async with verrou("tika", 1, attente_max_s=30, local=asyncio.Semaphore(1)):
            dedans += 1
            pic = max(pic, dedans)
            await asyncio.sleep(0.3)
            dedans -= 1

    await asyncio.gather(processus(a), processus(b))
    assert pic == 1


@postgres_only
@pytest.mark.asyncio
async def test_pg_le_second_entre_apres_liberation(deux_moteurs, monkeypatch):
    a, b = deux_moteurs
    ordre = []
    _utiliser(monkeypatch, a)
    async with verrou("tika", 1, attente_max_s=5, local=asyncio.Semaphore(1)):
        ordre.append("premier")
        second = asyncio.create_task(_entrer(ordre, "second"))
        await asyncio.sleep(0.8)
        assert ordre == ["premier"]
    await asyncio.wait_for(second, 5)
    assert ordre == ["premier", "second"]


async def _entrer(ordre, nom):
    async with verrou("tika", 1, attente_max_s=5, local=asyncio.Semaphore(1)):
        ordre.append(nom)


@postgres_only
@pytest.mark.asyncio
async def test_pg_attente_max_depassee(deux_moteurs, monkeypatch):
    a, _ = deux_moteurs
    _utiliser(monkeypatch, a)
    async with verrou("tika", 1, attente_max_s=5, local=asyncio.Semaphore(1)):
        with pytest.raises(VerrouIndisponible, match="tika occupé"):
            async with verrou("tika", 1, attente_max_s=0.3, local=asyncio.Semaphore(1)):
                pytest.fail("ne devrait pas entrer")


@postgres_only
@pytest.mark.asyncio
async def test_pg_liberation_apres_exception_et_apres_annulation(deux_moteurs, monkeypatch):
    a, b = deux_moteurs
    _utiliser(monkeypatch, a)
    with pytest.raises(ValueError):
        async with verrou("tika", 1, attente_max_s=5, local=asyncio.Semaphore(1)):
            raise ValueError("boum")
    assert await _verrous_tenus(b) == 0

    entre = asyncio.Event()

    async def tenir():
        async with verrou("tika", 1, attente_max_s=5, local=asyncio.Semaphore(1)):
            entre.set()
            await asyncio.sleep(60)

    tache = asyncio.create_task(tenir())
    await asyncio.wait_for(entre.wait(), 5)
    assert await _verrous_tenus(b) == 1
    tache.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tache
    await asyncio.sleep(0.3)
    assert await _verrous_tenus(b) == 0


@postgres_only
@pytest.mark.asyncio
async def test_pg_deux_places_deux_entrent_pas_trois(deux_moteurs, monkeypatch):
    a, _ = deux_moteurs
    _utiliser(monkeypatch, a)
    assert await _pic(4, places=2, places_locales=4) == 2


@postgres_only
@pytest.mark.asyncio
async def test_pg_pool_reellement_sature_puis_annulation_sans_fuite(monkeypatch):
    """Pool d'UNE connexion tenue par ailleurs : TimeoutError réel → attente, pas de fail-open ; après
    `cancel()`, plus aucune connexion sortie du pool."""
    moteur = create_async_engine(URL, pool_size=1, max_overflow=0, pool_timeout=0.2)
    monkeypatch.setattr(verrou_partage, "_moteur_partage", lambda: moteur)
    try:
        async with moteur.connect() as occupee:
            await occupee.execute(text("SELECT 1"))
            with pytest.raises(VerrouIndisponible):
                async with verrou("tika", 1, attente_max_s=1.0, local=asyncio.Semaphore(1)):
                    pytest.fail("ne doit pas entrer sans verrou")

            async def attendre():
                async with verrou("tika", 1, attente_max_s=30, local=asyncio.Semaphore(1)):
                    pytest.fail("ne doit pas entrer")

            tache = asyncio.create_task(attendre())
            await asyncio.sleep(0.3)
            tache.cancel()
            with pytest.raises(asyncio.CancelledError):
                await tache
        await asyncio.sleep(0.5)
        assert moteur.pool.checkedout() == 0
    finally:
        await moteur.dispose()
