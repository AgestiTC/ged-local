"""Les connexions tenues longtemps (verrou Tika partagé) portent un keepalive TCP côté serveur (asyncpg)."""
from types import SimpleNamespace

from database import parametres_moteur

CLES = {"tcp_keepalives_idle": "60", "tcp_keepalives_interval": "10", "tcp_keepalives_count": "5"}


def _cfg(url):
    return SimpleNamespace(database_url=url, debug=False, db_pool_size=5, db_max_overflow=10)


def test_asyncpg_porte_les_reglages_keepalive():
    kw = parametres_moteur(_cfg("postgresql+asyncpg://u:p@h/db"))
    assert kw["connect_args"]["server_settings"] == CLES
    assert kw["pool_size"] == 5 and kw["pool_pre_ping"] is True


def test_sqlite_n_en_a_pas():
    kw = parametres_moteur(_cfg("sqlite+aiosqlite:///:memory:"))
    assert "connect_args" not in kw and "pool_size" not in kw
