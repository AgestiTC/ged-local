"""Infra (plan cohérence-structure, étape 16) : pool de base, compose, nginx, sourcemap."""
import re
from pathlib import Path

import pytest
import yaml

RACINE = Path(__file__).resolve().parents[2]
COMPOSES = ["docker-compose.yml", "docker-compose.proxmox.yml", "docker-compose.nas.yml", "docker-compose.dev.yml"]
COMPOSES_PG = COMPOSES[:2]   # ceux qui portent le bloc PostgreSQL commenté
pytestmark = pytest.mark.skipif(not (RACINE / "docker-compose.yml").exists(), reason="dépôt complet absent")


# ─── Pool de base ─────────────────────────────────────────────────────────────

def test_pool_par_defaut(monkeypatch):
    from config import Settings
    monkeypatch.delenv("DB_POOL_SIZE", raising=False)
    monkeypatch.delenv("DB_MAX_OVERFLOW", raising=False)
    s = Settings(database_url="postgresql+asyncpg://u:p@h/d")
    assert (s.db_pool_size, s.db_max_overflow) == (5, 10)


def test_pool_lu_de_l_environnement(monkeypatch):
    from config import Settings
    monkeypatch.setenv("DB_POOL_SIZE", "4")
    monkeypatch.setenv("DB_MAX_OVERFLOW", "6")
    s = Settings(database_url="postgresql+asyncpg://u:p@h/d")
    assert (s.db_pool_size, s.db_max_overflow) == (4, 6)


def test_parametres_du_moteur(monkeypatch):
    import database
    from config import Settings
    s = Settings(database_url="postgresql+asyncpg://u:p@h/d", db_pool_size=3, db_max_overflow=5)
    kw = database.parametres_moteur(s)
    assert kw["pool_size"] == 3 and kw["max_overflow"] == 5 and kw["pool_pre_ping"] is True
    sqlite = Settings(database_url="sqlite+aiosqlite:///:memory:")
    assert "pool_size" not in database.parametres_moteur(sqlite)


# ─── Compose ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nom", COMPOSES)
def test_healthcheck_du_worker(nom):
    svc = yaml.safe_load((RACINE / nom).read_text(encoding="utf-8"))["services"]["worker"]
    hc = svc["healthcheck"]
    assert not hc.get("disable")
    assert hc["test"] == ["CMD", "python", "-m", "outils.healthcheck_worker"]
    assert hc["interval"] == "60s" and hc["start_period"] == "120s"


@pytest.mark.parametrize("nom", COMPOSES)
def test_pool_transmis_au_backend_et_au_worker(nom):
    svcs = yaml.safe_load((RACINE / nom).read_text(encoding="utf-8"))["services"]
    for svc in ("backend", "worker"):
        env = svcs[svc]["environment"]
        assert env["DB_POOL_SIZE"] == "${DB_POOL_SIZE:-5}", (nom, svc)
        assert env["DB_MAX_OVERFLOW"] == "${DB_MAX_OVERFLOW:-10}", (nom, svc)


def test_reglages_postgres_chiffres_et_documentes(nom="docker-compose.proxmox.yml"):
    """16 bis (06/12/2026) : réglages chiffrés d'après le LXC 102 (6 Go, SSD) et appliqués en prod ; la règle de
    calcul reste en commentaire pour un autre hôte."""
    brut = (RACINE / nom).read_text(encoding="utf-8")
    docs = yaml.safe_load(brut)["services"]
    pg = docs["postgres"]
    commande = str(pg.get("command", ""))
    for reglage in ("shared_buffers=256MB", "effective_cache_size=1GB", "work_mem=16MB", "random_page_cost=1.1",
                    "max_connections=100", "wal_compression=on", "max_wal_size=4GB"):
        assert reglage in commande, reglage
    assert pg["shm_size"] == "512m"
    plafonds = {"postgres": "3g", "backend": "1536m", "worker": "2g"}
    for svc, valeur in plafonds.items():
        assert docs[svc]["mem_limit"] == valeur and docs[svc]["memswap_limit"] == valeur, svc
    assert "??" not in brut
    commentaires = "\n".join(l for l in brut.splitlines() if l.lstrip().startswith("#"))
    for mot in ("shared_buffers", "effective_cache_size", "work_mem", "maintenance_work_mem", "shm_size",
                "mem_limit", "free -m", "max_connections", "random_page_cost", "REDÉMARRAGE", "HNSW"):
        assert mot in commentaires, mot


def test_compose_de_dev_reste_sans_plafond():
    """Le compose de dev (machine du développeur) garde le bloc commenté : pas de chiffrage pour un hôte inconnu."""
    brut = (RACINE / "docker-compose.yml").read_text(encoding="utf-8")
    docs = yaml.safe_load(brut)["services"]
    assert "shared_buffers" not in str(docs["postgres"].get("command", ""))
    for svc in ("postgres", "worker", "backend"):
        assert "mem_limit" not in docs[svc], svc


# ─── nginx ────────────────────────────────────────────────────────────────────

def _nginx() -> str:
    txt = (RACINE / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    return "\n".join(re.sub(r"(^|\s)#.*$", "", l) for l in txt.splitlines())


def _bloc(txt: str, debut: int) -> str:
    i = txt.index("{", debut)
    prof, j = 0, i
    while True:
        prof += {"{": 1, "}": -1}.get(txt[j], 0)
        if prof == 0:
            return txt[i + 1:j]
        j += 1


def _location(txt: str, motif: str) -> str:
    m = re.search(r"location\s+" + motif + r"\s*\{", txt)
    assert m, motif
    return _bloc(txt, m.start())


def test_gzip_complet():
    txt = _nginx()
    for d in ("gzip on;", "gzip_vary on;", "gzip_min_length 1024;", "gzip_comp_level 5;", "gzip_proxied any;"):
        assert d in txt, d
    types = re.search(r"gzip_types([^;]+);", txt).group(1)
    for t in ("image/svg+xml", "application/json", "application/wasm", "text/css", "application/javascript"):
        assert t in types, t


def test_pas_de_buffering_coupe_sur_l_api_generale():
    api = _location(_nginx(), r"/api/")
    assert not re.search(r"proxy_buffering\s+off", api)
    assert re.search(r"proxy_buffering\s+on;", api)


def test_buffering_coupe_sur_les_routes_sse_seulement():
    txt = _nginx()
    m = re.search(r"location\s+~\s+(\^/api/\S+)\s*\{", txt)
    assert m, "location regex SSE absente"
    motif = m.group(1)
    sse = _bloc(txt, m.start())
    assert re.search(r"proxy_buffering\s+off;", sse)
    assert re.search(r"proxy_cache\s+off;", sse) and "proxy_read_timeout" in sse
    assert "proxy_pass" in sse
    for chemin in ("/api/generate/stream/abc", "/api/generate/compare/stream/abc", "/api/generate/chat",
                   "/api/system/models/pull"):
        assert re.match(motif, chemin), chemin
    for chemin in ("/api/documents", "/api/generate/report", "/api/search"):
        assert not re.match(motif, chemin), chemin


def test_les_routes_sse_du_backend_sont_couvertes():
    """Toute route backend qui répond en flux doit être dans la location regex."""
    txt = _nginx()
    motif = re.search(r"location\s+~\s+(\^/api/\S+)\s*\{", txt).group(1)
    for chemin in ("/api/generate/stream/{job_id}", "/api/generate/compare/stream/{job_id}",
                   "/api/generate/chat", "/api/system/models/pull"):
        assert re.match(motif, re.sub(r"\{[^}]+\}", "x", chemin)), chemin


def test_les_en_tetes_de_securite_survivent_dans_la_location_sse():
    txt = _nginx()
    m = re.search(r"location\s+~\s+(\^/api/\S+)\s*\{", txt)
    assert "security-headers.conf" in _bloc(txt, m.start())


# ─── Vite ─────────────────────────────────────────────────────────────────────

def test_sourcemap_cachee():
    vite = (RACINE / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    assert re.search(r"sourcemap:\s*'hidden'", vite)


def test_autovacuum_par_table_dans_les_migrations():
    src = (RACINE / "backend" / "migrations" / "0007_autovacuum.py").read_text(encoding="utf-8")
    assert "autovacuum_vacuum_scale_factor=0.02" in src and "autovacuum_analyze_scale_factor=0.01" in src
    assert '("documents", "embeddings")' in src


def test_flux_non_compresses_et_cartes_de_sources_refusees():
    txt = _nginx()
    m = re.search(r"location\s+~\s+(\^/api/\S+)\s*\{", txt)
    assert re.search(r"gzip\s+off;", _bloc(txt, m.start()))
    assert "x-ndjson" not in re.search(r"gzip_types([^;]+);", txt).group(1)
    carte = _location(txt, r"~\s+\\.map\$")
    assert re.search(r"return\s+404;", carte)
