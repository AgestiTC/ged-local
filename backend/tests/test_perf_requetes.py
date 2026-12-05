"""
Plan cohérence-structure, étape 15 — requêtes : texte_len, lots sans texte, index, total approché.
Les requêtes émises sont capturées (listener SQLAlchemy) ou compilées pour PostgreSQL.
"""
import pathlib
import re
import uuid

import pytest
import pytest_asyncio
import sqlalchemy as sa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.dialects import postgresql

from models.document import Document

RACINE = pathlib.Path(__file__).resolve().parent.parent


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def sans_audit(monkeypatch):
    """`enqueue` journalise via `audit.emit` : sans PostgreSQL, chaque appel attend une connexion qui n'existe pas."""
    from unittest.mock import AsyncMock
    from services import audit
    monkeypatch.setattr(audit, "emit", AsyncMock())


@pytest.fixture
def requetes(test_engine):
    """Capture le SQL émis (hors DDL) pendant le test."""
    vues: list[str] = []

    def _ecoute(conn, cursor, statement, params, context, executemany):
        vues.append(statement)

    event.listen(test_engine.sync_engine, "before_cursor_execute", _ecoute)
    yield vues
    event.remove(test_engine.sync_engine, "before_cursor_execute", _ecoute)


def _sans_lecture_du_texte(sql: str) -> bool:
    """Vrai si `texte_extrait` n'apparaît que dans `octet_length(...)` (taille TOAST, sans décompression)."""
    return "texte_extrait" not in re.sub(r"octet_length\(\s*documents\.texte_extrait\s*\)", "", sql)


def _doc(i: int, texte: str | None = "du texte", **kw) -> Document:
    return Document(chemin=f"/d/f{i}.pdf", nom=f"f{i}.pdf", extension="pdf", hash_sha256=f"{i:064d}",
                    statut=kw.pop("statut", "extracted"), texte_extrait=texte, **kw)


# ── texte_len alimenté à l'écriture ──────────────────────────────────────────────────────

async def test_texte_len_suit_texte_extrait(db_session):
    d = _doc(1, "héllo")
    db_session.add(d)
    await db_session.flush()
    assert d.texte_len == len("héllo".encode("utf-8"))
    d.texte_extrait = ""
    assert d.texte_len == 0
    d.texte_extrait = None
    assert d.texte_len == 0
    d.texte_extrait = "abc"
    assert d.texte_len == 3


def test_fusion_reporte_texte_len():
    src = (RACINE / "services/fusion_partages.py").read_text(encoding="utf-8")
    assert '"texte_len"' in src


# ── plus de décompression du texte ───────────────────────────────────────────────────────

def test_plus_de_length_coalesce_texte_extrait():
    for p in RACINE.rglob("*.py"):
        if "tests" in p.parts or "venv" in "".join(p.parts) or ".venv" in p.parts:
            continue
        src = p.read_text(encoding="utf-8")
        assert "func.length(func.coalesce(Document.texte_extrait" not in src, str(p)


@pytest.mark.parametrize("nom", ["a_reenrichir", "a_vectoriser", "texte_dormant"])
def test_selecteurs_de_lot_sans_texte(nom):
    from services import documents_maintenance as documents
    sql = str(getattr(documents, nom)().compile(dialect=postgresql.dialect()))
    entete = sql.split("FROM")[0]
    assert "texte_extrait" not in entete and "tika_metadata" not in entete, nom
    assert "length(coalesce" not in sql.lower().replace("  ", " ")
    assert _sans_lecture_du_texte(sql), nom   # le filtre passe par texte_len / octet_length


def test_scope_filter_sans_texte_extrait():
    from services import documents_maintenance as documents
    for scope in ("images", "media", "erreurs", "empty", "enriched_empty", "all"):
        sql = str(sa.select(Document.id).where(documents.scope_filter(scope)).compile(
            dialect=postgresql.dialect()))
        assert _sans_lecture_du_texte(sql), scope


async def test_reenrich_batch_ne_charge_pas_le_texte(client, db_session, requetes):
    for i in range(30):
        db_session.add(_doc(i, "x" * 50))
    await db_session.flush()
    requetes.clear()
    r = await client.post("/api/documents/reenrich-batch?limit=10000")
    assert r.status_code == 200, r.text
    assert r.json()["enqueued"] == 30
    selects = [s for s in requetes if s.lstrip().upper().startswith("SELECT") and "FROM documents" in s]
    assert selects, "aucune requête sur documents capturée"
    assert all(_sans_lecture_du_texte(s) and "tika_metadata" not in s for s in selects), selects


async def test_embed_batch_et_analyze_batch_ne_chargent_pas_le_texte(client, db_session, requetes):
    for i in range(5):
        db_session.add(_doc(i, "x" * 50))
    db_session.add(_doc(99, "", statut="extracted"))
    await db_session.flush()
    requetes.clear()
    assert (await client.post("/api/documents/embed-batch")).status_code == 200
    assert (await client.post("/api/documents/analyze-batch?scope=empty")).status_code == 200
    selects = [s for s in requetes if "FROM documents" in s and s.lstrip().upper().startswith("SELECT")]
    assert selects and all(_sans_lecture_du_texte(s) and "tika_metadata" not in s for s in selects), selects


async def test_compteurs_maintenance_sans_length_texte(client, db_session, requetes):
    db_session.add(_doc(1, "abc"))
    db_session.add(_doc(2, ""))
    db_session.add(_doc(3, None, statut="error"))
    await db_session.flush()
    requetes.clear()
    r = await client.get("/api/documents/maintenance/counts")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["reenrich"] == 1
    assert j["sans_texte"] == 2
    assert j["enrich_total"] == 1
    for s in requetes:
        assert _sans_lecture_du_texte(s), s


async def test_arborescence_texte_longueur_via_texte_len(client, db_session, requetes):
    db_session.add(_doc(1, "abcd"))
    await db_session.flush()
    requetes.clear()
    r = await client.get("/api/documents/tree", params={"prefixe": "/d/"})
    assert r.status_code == 200, r.text
    fichiers = r.json().get("fichiers") or []
    if fichiers:
        assert fichiers[0]["texte_longueur"] == 4 and fichiers[0]["exploitable"] is True
    assert all(_sans_lecture_du_texte(s) for s in requetes)


def test_rattrapage_et_wiki_sans_charger_le_texte():
    from services import rattrapage_nuit
    for volet, stmt in rattrapage_nuit._selecteurs().items():
        sql = str(stmt.compile(dialect=postgresql.dialect()))
        assert _sans_lecture_du_texte(sql) and "tika_metadata" not in sql, volet
    src = (RACINE / "services/wiki_jobs.py").read_text(encoding="utf-8")
    assert "defer(Document.texte_extrait" in src or "load_only" in src


def test_dossiers_ged_longueur_via_texte_len():
    from services import dossiers_ged
    assert _sans_lecture_du_texte(str(dossiers_ged._compteurs("postgresql")[1].compile(
        dialect=postgresql.dialect())))


# ── suppressions en masse ────────────────────────────────────────────────────────────────

async def test_purge_absents_supprime_en_sql_sans_charger_les_documents(client, db_session, requetes):
    from models.source import Source
    src = Source(libelle="loc", type="local", chemin_base="/d")
    db_session.add(src)
    for i in range(3):
        db_session.add(_doc(i, "t", statut="absent"))
    db_session.add(_doc(10, "t", statut="enriched"))
    await db_session.flush()
    requetes.clear()
    r = await client.post(f"/api/sources/{src.id}/purge-absents", json={"tout": True})
    assert r.status_code == 200, r.text
    assert r.json()["retires"] == 3
    assert all(_sans_lecture_du_texte(s) for s in requetes), requetes
    restants = (await db_session.execute(sa.select(sa.func.count()).select_from(Document))).scalar()
    assert restants == 1


async def test_retrait_dossier_surveille_supprime_en_sql(client, db_session, requetes):
    from models.folder import DossierSurveille
    dossier = DossierSurveille(chemin="/d/01_x", nom_affichage="x")
    db_session.add(dossier)
    db_session.add(Document(chemin="/d/01_x/a.pdf", nom="a", extension="pdf", hash_sha256="a" * 64))
    db_session.add(Document(chemin="/d/01Xx/b.pdf", nom="b", extension="pdf", hash_sha256="b" * 64))
    await db_session.flush()
    requetes.clear()
    r = await client.delete(f"/api/folders/{dossier.id}?supprimer_documents=true")
    assert r.status_code == 200, r.text
    assert r.json()["documents_supprimes"] == 1          # `_` pris littéralement
    restants = (await db_session.execute(sa.select(Document.chemin))).scalars().all()
    assert restants == ["/d/01Xx/b.pdf"]
    assert all(_sans_lecture_du_texte(s) for s in requetes)


# ── GET /api/documents : total approché sans filtre ──────────────────────────────────────

async def test_liste_sans_filtre_total_approche(client, db_session, monkeypatch):
    from services import comptage
    appels = []

    async def _estime(db):
        appels.append(1)
        return 550_000

    monkeypatch.setattr(comptage, "estimer_documents", _estime)
    r = await client.get("/api/documents", params={"page_size": 20})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["total_approx"] is True and j["total"] == 550_000 and j["pages"] == 27_500
    assert appels


async def test_liste_avec_filtre_total_exact(client, db_session, monkeypatch, requetes):
    from services import comptage

    async def _estime(db):   # ne doit pas servir
        raise AssertionError("estimation utilisée alors qu'un filtre est posé")

    monkeypatch.setattr(comptage, "estimer_documents", _estime)
    db_session.add(_doc(1))
    db_session.add(_doc(2, statut="enriched"))
    await db_session.flush()
    j = (await client.get("/api/documents", params={"statut": "enriched"})).json()
    assert j["total"] == 1 and j["total_approx"] is False


async def test_liste_sans_filtre_petite_table_exacte(client, db_session):
    for i in range(3):
        db_session.add(_doc(i))
    await db_session.flush()
    j = (await client.get("/api/documents")).json()
    assert j["total"] == 3 and j["total_approx"] is False   # SQLite : pas de pg_class → compte exact


async def test_total_approche_petite_estimation_donne_le_compte_exact(db_session, monkeypatch):
    from services import comptage

    async def _estime(db):
        return 12   # table petite ou jamais analysée : l'estimation n'est pas crue
    monkeypatch.setattr(comptage, "estimer_documents", _estime)
    db_session.add(_doc(1))
    await db_session.flush()
    total, approx = await comptage.total_documents(db_session, sa.select(Document), filtre=False)
    assert (total, approx) == (1, False)


# ── Migrations : index et colonne ────────────────────────────────────────────────────────

def test_index_lourds_declares():
    import database
    noms = {n for n, _ in database.INDEX_LOURDS}
    assert {"idx_documents_date_import", "idx_documents_nom_trgm", "idx_embeddings_small_a_remplir"} <= noms
    ddl = dict(database.INDEX_LOURDS)
    assert "date_import DESC" in ddl["idx_documents_date_import"]
    assert "gin_trgm_ops" in ddl["idx_documents_nom_trgm"]
    assert "WHERE embedding_small IS NULL" in ddl["idx_embeddings_small_a_remplir"]
    for n, sql in database.INDEX_LOURDS:
        assert "CONCURRENTLY IF NOT EXISTS" in sql and n in sql


def test_aucun_index_non_concurrent_nouveau_au_demarrage():
    """Les index de l'étape 15 sont créés par le worker (CONCURRENTLY), jamais par `init_db`."""
    sources = [RACINE / "database.py", *sorted((RACINE / "migrations").glob("*.py"))]
    for fichier in sources:
        src = fichier.read_text(encoding="utf-8")
        if fichier.name == "database.py":
            continue   # INDEX_LOURDS y vit : ses lignes sont CONCURRENTLY, vérifiées par le test voisin
        for nom in ("idx_jobs_pending_ordre", "idx_documents_date_import", "idx_documents_nom_trgm",
                    "idx_embeddings_small_a_remplir", "idx_reorg_moves_document"):
            for ligne in src.splitlines():
                if nom in ligne and "CREATE" in ligne:
                    assert "CONCURRENTLY" in ligne, (fichier.name, ligne)


def test_index_fk_vers_documents_declares():
    import database
    ddl = dict(database.INDEX_LOURDS)
    assert "reorg_moves (document_id)" in ddl["idx_reorg_moves_document"]
    assert "document_links (cible_document_id)" in ddl["idx_document_links_cible"]
    assert "emploi_domicile_contrats (document_id)" in ddl["idx_emploi_domicile_contrats_document"]


def test_colonne_texte_len_garantie():
    src = (RACINE / "migrations" / "0008_colonnes_garanties.py").read_text(encoding="utf-8")
    assert '"texte_len"' in src


async def test_remplissage_texte_len_sans_postgres_ne_fait_rien(test_engine, monkeypatch):
    """Sans PostgreSQL, ni remplissage ni index : rien n'est tenté (et rien ne plante)."""
    import database
    monkeypatch.setattr(database, "engine", test_engine)
    assert await database.remplir_texte_len(lot=2) == 0
    assert await database.creer_index_lourds() == []


async def test_remplissage_texte_len_par_lots_sur_la_cle(monkeypatch):
    """Faux PostgreSQL : lots de `lot` lignes parcourus par clé primaire, UPDATE gardé par `texte_len IS NULL`."""
    import database
    from types import SimpleNamespace
    emis: list[tuple[str, dict]] = []
    paquets = [[uuid.uuid4() for _ in range(2)], [uuid.uuid4()]]

    class _Res:
        def __init__(self, ids):
            self._ids = ids

        def scalars(self):
            return SimpleNamespace(all=lambda: self._ids)

    class _Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def execute(self, stmt, params=None):
            sql = str(stmt)
            emis.append((sql, params or {}))
            return _Res(paquets.pop(0) if sql.lstrip().startswith("SELECT") else [])

        async def commit(self):
            pass

    monkeypatch.setattr(database, "engine", SimpleNamespace(dialect=SimpleNamespace(name="postgresql")))
    monkeypatch.setattr(database, "AsyncSessionLocal", lambda: _Session())
    assert await database.remplir_texte_len(lot=2, pause=0) == 3
    updates = [s for s, _ in emis if s.lstrip().startswith("UPDATE")]
    assert len(updates) == 2
    assert all("octet_length(texte_extrait)" in u and "texte_len IS NULL" in u for u in updates)
    selects = [(s, p) for s, p in emis if s.lstrip().startswith("SELECT")]
    assert "ORDER BY id" in selects[0][0] and "LIMIT" in selects[0][0]
    assert selects[1][1]["apres"] is not None          # le 2ᵉ lot reprend après le dernier id du 1ᵉʳ


# ── Recherche sémantique : ef_search ≥ sonde ─────────────────────────────────────────────

async def test_ef_search_au_moins_la_sonde(monkeypatch):
    from services import search_service as search

    vues: list[str] = []

    class _Res:
        def fetchall(self):
            return []

    class _Db:
        async def execute(self, stmt, params=None):
            vues.append(str(stmt))
            return _Res()

        async def rollback(self):
            pass

    async def _emb(q):
        return [0.1] * 4096

    monkeypatch.setattr(search, "embed_query", _emb)
    await search._recherche_semantique("bonjour", _Db(), limit=20)
    import re
    ef = [int(m.group(1)) for s in vues for m in [re.search(r"hnsw\.ef_search\s*=\s*(\d+)", s)] if m]
    assert ef, vues
    assert ef[0] >= search.PROBE_ANN >= 400
    assert ef[0] <= 1000          # plafond de pgvector


async def test_remplissage_texte_len_arretable_depuis_la_base(monkeypatch):
    import database
    from types import SimpleNamespace
    from services import runtime_config
    runtime_config._overrides["texte_len_remplissage"] = "0"
    monkeypatch.setattr(database, "engine", SimpleNamespace(dialect=SimpleNamespace(name="postgresql")))
    monkeypatch.setattr(database, "AsyncSessionLocal", lambda: (_ for _ in ()).throw(AssertionError("session ouverte")))
    assert await database.remplir_texte_len() == 0


def test_reglages_texte_len_par_defaut():
    from services import runtime_config
    assert runtime_config.effective("texte_len_lot") == "1000"
    assert runtime_config.effective("texte_len_pause_s") == "10"
    assert runtime_config.effective("texte_len_remplissage") == "0"   # arrêté par défaut


async def test_preparer_requetes_s_abstient_sans_le_verrou(monkeypatch):
    from types import SimpleNamespace
    import database
    from services.scheduler import requetes

    class _Res:
        def scalar(self):
            return False

    class _Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def execute(self, stmt, params=None):
            assert "pg_try_advisory_lock" in str(stmt)
            return _Res()

    async def _interdit(*a, **k):
        raise AssertionError("travail lancé sans le verrou")

    monkeypatch.setattr(requetes, "engine", SimpleNamespace(dialect=SimpleNamespace(name="postgresql")))
    monkeypatch.setattr(requetes, "AsyncSessionLocal", lambda: _Session())
    monkeypatch.setattr(database, "creer_index_lourds", _interdit)
    monkeypatch.setattr(database, "remplir_texte_len", _interdit)
    await requetes._preparer_requetes()


async def test_texte_len_inconnu_compte_quand_meme_comme_avec_texte(client, db_session):
    """Fiche d'avant la colonne (texte_len NULL) : le compteur « avec texte » la compte, sans remplissage."""
    d = _doc(1, "du vrai texte")
    db_session.add(d)
    db_session.add(_doc(2, ""))
    await db_session.flush()
    await db_session.execute(sa.update(Document).values(texte_len=None))
    await db_session.commit()
    j = (await client.get("/api/documents/maintenance/counts")).json()
    assert j["enrich_total"] == 1 and j["reenrich"] == 1 and j["sans_texte"] == 1
