"""
Migrations de schéma numérotées (`backend/migrations/`, plan cohérence-structure, étape 14, lot A).

- SQLite (toujours joué) : conventions de nommage, lanceur (une seule exécution, report, ordre), `init_db`.
- PostgreSQL (variable `MIGRATIONS_TEST_DATABASE_URL`, ex. `postgresql+asyncpg://u:p@hote:5432/postgres`,
  rôle superutilisateur, image pgvector) : une base JETABLE est créée puis supprimée ; le scénario tourne dans
  un sous-processus SANS les adaptations de types de `conftest.py` (qui transforment UUID/JSONB/vector).
"""
import ast
import asyncio
import inspect
import json
import os
import re
import subprocess
import sys
import types
import uuid
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import migrations

RACINE = Path(__file__).resolve().parent.parent
URL_PG = os.environ.get("MIGRATIONS_TEST_DATABASE_URL", "")


# ─── Conventions ──────────────────────────────────────────────────────────────────────────

def _modules():
    return migrations.lister()


def test_les_migrations_existent_et_portent_le_nom_de_leur_fichier():
    fichiers = sorted(p.stem for p in (RACINE / "migrations").glob("[0-9]*.py"))
    assert len(fichiers) >= 13
    assert [m.NOM for m in _modules()] == fichiers
    for m in _modules():
        assert re.fullmatch(r"\d{4}_[a-z0-9_]+", m.NOM), m.NOM
        assert isinstance(m.DESCRIPTION, str) and m.DESCRIPTION
        assert isinstance(m.POSTGRES_SEULEMENT, bool)


def test_numeros_uniques_et_croissants():
    numeros = [int(m.NOM[:4]) for m in _modules()]
    assert numeros == sorted(set(numeros))
    assert numeros[0] == 1


def test_appliquer_est_une_coroutine():
    for m in _modules():
        assert inspect.iscoroutinefunction(m.appliquer), m.NOM


def test_seule_l_amorcage_tourne_sous_sqlite():
    assert [m.NOM for m in _modules() if not m.POSTGRES_SEULEMENT] == ["0013_amorcage_liste_blanche"]


def test_init_db_reste_courte():
    import database
    arbre = ast.parse(inspect.getsource(database.init_db))
    fonction = arbre.body[0]
    assert fonction.end_lineno - fonction.lineno + 1 < 60


def test_aucune_trace_d_alembic():
    import database
    assert "alembic" not in inspect.getsource(database).lower()
    assert not (RACINE / "alembic").exists() and not (RACINE / "alembic.ini").exists()


# ─── Lanceur (SQLite, fausses migrations) ─────────────────────────────────────────────────

@pytest_asyncio.fixture
async def banc(test_engine):
    fabrique = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    return test_engine, fabrique


def _fausse(nom: str, journal: list, *, echoue=None, postgres_seulement=False):
    async def appliquer(ctx):
        journal.append(nom)
        if echoue is not None:
            raise echoue

    return types.SimpleNamespace(NOM=nom, DESCRIPTION=nom, POSTGRES_SEULEMENT=postgres_seulement,
                                 appliquer=appliquer)


async def _enregistrees(fabrique) -> list[str]:
    async with fabrique() as db:
        return sorted(n for (n,) in await db.execute(text("SELECT nom FROM schema_migrations")))


async def test_deux_passages_un_seul_appel(banc, monkeypatch):
    moteur, fabrique = banc
    journal: list[str] = []
    monkeypatch.setattr(migrations, "lister", lambda: [_fausse("0001_a", journal), _fausse("0002_b", journal)])
    assert await migrations.appliquer_migrations(moteur, fabrique) == ["0001_a", "0002_b"]
    assert await migrations.appliquer_migrations(moteur, fabrique) == []
    assert journal == ["0001_a", "0002_b"]
    assert await _enregistrees(fabrique) == ["0001_a", "0002_b"]


async def test_migration_reportee_n_est_pas_enregistree_et_les_suivantes_passent(banc, monkeypatch):
    moteur, fabrique = banc
    journal: list[str] = []
    reportee = _fausse("0002_b", journal, echoue=migrations.MigrationReportee("verrou"))
    monkeypatch.setattr(migrations, "lister", lambda: [_fausse("0001_a", journal), reportee, _fausse("0003_c", journal)])
    assert await migrations.appliquer_migrations(moteur, fabrique) == ["0001_a", "0003_c"]
    assert await _enregistrees(fabrique) == ["0001_a", "0003_c"]
    # au démarrage suivant : seule la reportée est retentée
    journal.clear()
    assert await migrations.appliquer_migrations(moteur, fabrique) == []
    assert journal == ["0002_b"]


async def test_toute_exception_reporte_aussi(banc, monkeypatch):
    moteur, fabrique = banc
    journal: list[str] = []
    monkeypatch.setattr(migrations, "lister",
                        lambda: [_fausse("0001_a", journal, echoue=RuntimeError("boum")), _fausse("0002_b", journal)])
    assert await migrations.appliquer_migrations(moteur, fabrique) == ["0002_b"]
    assert await _enregistrees(fabrique) == ["0002_b"]


async def test_ordre_lexicographique_du_lanceur_reel():
    noms = [m.NOM for m in migrations.lister()]
    assert noms == sorted(noms)


async def test_postgres_seulement_ignoree_et_non_enregistree_sous_sqlite(banc, monkeypatch):
    moteur, fabrique = banc
    journal: list[str] = []
    monkeypatch.setattr(migrations, "lister", lambda: [_fausse("0001_pg", journal, postgres_seulement=True),
                                                       _fausse("0002_tous", journal)])
    assert await migrations.appliquer_migrations(moteur, fabrique) == ["0002_tous"]
    assert journal == ["0002_tous"]
    assert await _enregistrees(fabrique) == ["0002_tous"]


async def test_init_db_sqlite_neuve(monkeypatch):
    import database
    moteur = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False})
    fabrique = async_sessionmaker(bind=moteur, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(database, "engine", moteur)
    monkeypatch.setattr(database, "AsyncSessionLocal", fabrique)
    try:
        await database.init_db()
        enregistrees = await _enregistrees(fabrique)
        assert enregistrees == ["0013_amorcage_liste_blanche"]      # aucune migration PostgreSQL enregistrée
        await database.init_db()                                     # idempotent
        assert await _enregistrees(fabrique) == enregistrees
    finally:
        await moteur.dispose()


# ─── PostgreSQL réel (sous-processus) ─────────────────────────────────────────────────────

SCENARIO = r'''
import asyncio, json, re
from sqlalchemy import event, text
import database
import migrations
from migrations._contexte import Contexte
from models import Base

DDL = re.compile(r"^\s*(ALTER\s|CREATE\s+(UNIQUE\s+)?INDEX|DROP\s)", re.I)

async def un(conn, sql):
    return (await conn.execute(text(sql))).scalar()

async def main():
    sortie = {}
    await database.init_db()
    moteur, fabrique = database.engine, database.AsyncSessionLocal
    async with moteur.connect() as c:
        sortie["registrees"] = [n for (n,) in await c.execute(text("SELECT nom FROM schema_migrations ORDER BY nom"))]
        reelles = {}
        for t, col in await c.execute(text("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = current_schema()")):
            reelles.setdefault(t, set()).add(col)
        sortie["manquantes"] = [f"{t.name}.{col.name}" for t in Base.metadata.sorted_tables if t.name in reelles
                                for col in t.columns if col.name not in reelles[t.name]]
        sortie["tsv_documents"] = bool(await un(c, "SELECT 1 FROM information_schema.columns WHERE table_name='documents' AND column_name='tsv'"))
        sortie["tsv_meta"] = bool(await un(c, "SELECT 1 FROM information_schema.columns WHERE table_name='metadonnees_ia' AND column_name='tsv'"))
        sortie["trigger"] = bool(await un(c, "SELECT 1 FROM pg_trigger WHERE tgname='trg_meta_tsv'"))
        sortie["index"] = sorted(r[0] for r in await c.execute(text("SELECT indexname FROM pg_indexes WHERE schemaname = current_schema() AND indexname IN ('idx_documents_tsv','idx_meta_tsv','idx_documents_chemin_motif','idx_jobs_created')")))
        sortie["checks"] = sorted(r[0] for r in await c.execute(text("SELECT conname FROM pg_constraint WHERE conname IN ('documents_statut_check','documents_source_check','templates_type_check','jobs_statut_check')")))
        sortie["tables_inv"] = bool(await un(c, "SELECT 1 FROM information_schema.tables WHERE table_name = 'inv_postes'"))
    sortie["second_passage"] = await migrations.appliquer_migrations(moteur, fabrique)
    await database.init_db()
    async with moteur.connect() as c:
        sortie["nb_apres_second_init"] = await un(c, "SELECT count(*) FROM schema_migrations")

    # Base « v1.302.0 » simulée : schéma complet, registre vide → les migrations rejouent sans toucher au schéma.
    async with moteur.begin() as c:
        await c.execute(text("DELETE FROM schema_migrations"))
    vus = []
    @event.listens_for(moteur.sync_engine, "before_cursor_execute")
    def _capture(conn, cursor, statement, parameters, context, executemany):
        vus.append(statement)
    sortie["rejouees"] = await migrations.appliquer_migrations(moteur, fabrique)
    sortie["ddl_rejoue"] = [s[:120] for s in vus if DDL.match(s)]
    sortie["fonction_remplacee"] = any(re.match(r"\s*CREATE OR REPLACE FUNCTION", s, re.I) for s in vus)

    # Chaque migration jouée deux fois : zéro DDL au second passage.
    sortie["ddl_second"] = {}
    for m in migrations.lister():
        if m.POSTGRES_SEULEMENT is False:
            continue
        ctx = Contexte(moteur, fabrique, True)
        await ctx.catalogue(); await m.appliquer(ctx)
        vus.clear()
        await ctx.catalogue(); await m.appliquer(ctx)
        ddl = [s[:120] for s in vus if DDL.match(s)]
        if ddl:
            sortie["ddl_second"][m.NOM] = ddl
    # Base ANCIENNE : on retire ce que les migrations ajoutent, elles doivent le rétablir.
    async with moteur.begin() as c:
        for sql in ("ALTER TABLE jobs DROP COLUMN progress", "DROP INDEX idx_jobs_created",
                    "ALTER TABLE documents DROP CONSTRAINT documents_statut_check",
                    "DROP TRIGGER trg_meta_tsv ON metadonnees_ia", "ALTER TABLE metadonnees_ia DROP COLUMN tsv",
                    "ALTER TABLE documents DROP COLUMN tsv", "ALTER TABLE documents DROP COLUMN texte_len",
                    "ALTER TABLE reorg_moves ALTER COLUMN document_id SET NOT NULL",
                    "ALTER TABLE sessions_auth DROP COLUMN methode",
                    "ALTER TABLE utilisateurs DROP COLUMN derniere_connexion_sso",
                    "INSERT INTO utilisateurs (id, emetteur, sub, role, bloque, premiere_connexion, derniere_connexion) VALUES (gen_random_uuid(), 'e', 's', 'utilisateur', false, now(), '2026-01-02 03:04:05+00')",
                    "DELETE FROM schema_migrations"):
            await c.execute(text(sql))
    sortie["ancienne_rejouees"] = len(await migrations.appliquer_migrations(moteur, fabrique))
    async with moteur.connect() as c:
        sortie["restaure"] = {
            "jobs.progress": bool(await un(c, "SELECT 1 FROM information_schema.columns WHERE table_name='jobs' AND column_name='progress'")),
            "documents.texte_len": bool(await un(c, "SELECT 1 FROM information_schema.columns WHERE table_name='documents' AND column_name='texte_len'")),
            "documents.tsv": bool(await un(c, "SELECT 1 FROM information_schema.columns WHERE table_name='documents' AND column_name='tsv'")),
            "metadonnees_ia.tsv": bool(await un(c, "SELECT 1 FROM information_schema.columns WHERE table_name='metadonnees_ia' AND column_name='tsv'")),
            "idx_jobs_created": bool(await un(c, "SELECT 1 FROM pg_indexes WHERE indexname='idx_jobs_created'")),
            "idx_documents_tsv": bool(await un(c, "SELECT 1 FROM pg_indexes WHERE indexname='idx_documents_tsv'")),
            "documents_statut_check": bool(await un(c, "SELECT 1 FROM pg_constraint WHERE conname='documents_statut_check'")),
            "trg_meta_tsv": bool(await un(c, "SELECT 1 FROM pg_trigger WHERE tgname='trg_meta_tsv'")),
            "sessions_auth.methode": (await un(c, "SELECT column_default FROM information_schema.columns WHERE table_name='sessions_auth' AND column_name='methode'") or "").startswith("'sso'"),
            "sso_repris": bool(await un(c, "SELECT derniere_connexion_sso = derniere_connexion FROM utilisateurs")),
            "reorg_document_id_nullable": await un(c, "SELECT is_nullable FROM information_schema.columns WHERE table_name='reorg_moves' AND column_name='document_id'") == "YES",
        }
    # Rejeu de 0016 : une date vidée (accès retiré au NAS) ne doit JAMAIS revenir.
    async with moteur.begin() as c:
        await c.execute(text("UPDATE utilisateurs SET derniere_connexion_sso = NULL"))
        await c.execute(text("DELETE FROM schema_migrations WHERE nom LIKE '0016%'"))
    await migrations.appliquer_migrations(moteur, fabrique)
    async with moteur.connect() as c:
        sortie["sso_vide_reste_vide"] = await un(c, "SELECT count(*) FROM utilisateurs WHERE derniere_connexion_sso IS NULL") == 1
    # Verrou global tenu par un autre processus : abandon après ATTENTE_VERROU_S, sans lever, rien de joué.
    migrations.ATTENTE_VERROU_S, migrations.PAS_VERROU_S = 1.5, 0.5
    async with moteur.begin() as c:
        await c.execute(text("DELETE FROM schema_migrations"))
    autre = await moteur.execution_options(isolation_level="AUTOCOMMIT").connect()
    await autre.execute(text("SELECT pg_advisory_lock(:k)"), {"k": migrations.CLE_VERROU_MIGRATIONS})
    try:
        sortie["verrou_tenu"] = await migrations.appliquer_migrations(moteur, fabrique)
    finally:
        await autre.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": migrations.CLE_VERROU_MIGRATIONS})
        await autre.close()
    sortie["apres_liberation"] = len(await migrations.appliquer_migrations(moteur, fabrique))

    # Remplissage tsv borné : budget à 0 et lignes sans tsv → MigrationReportee, rien d'enregistré ;
    # puis budget normal → le remplissage se termine.
    import importlib
    m11 = importlib.import_module("migrations.0011_metadonnees_ia_tsv")
    async with moteur.begin() as c:
        await c.execute(text("ALTER TABLE metadonnees_ia DISABLE TRIGGER trg_meta_tsv"))
        await c.execute(text("INSERT INTO documents (id, chemin, nom, extension, hash_sha256, statut, source) VALUES (gen_random_uuid(), '/fictif/a', 'a', 'txt', 'h1', 'pending', 'upload')"))
        await c.execute(text("INSERT INTO metadonnees_ia (id, document_id, resume, niveau_confidentialite) SELECT gen_random_uuid(), id, 'fictif', 'normal' FROM documents"))
        await c.execute(text("ALTER TABLE metadonnees_ia ENABLE TRIGGER trg_meta_tsv"))
        await c.execute(text("DELETE FROM schema_migrations WHERE nom = '0011_metadonnees_ia_tsv'"))
    ancien_budget = m11.BUDGET_REMPLISSAGE_S
    m11.BUDGET_REMPLISSAGE_S = 0.0
    try:
        sortie["budget_zero"] = await migrations.appliquer_migrations(moteur, fabrique)
    finally:
        m11.BUDGET_REMPLISSAGE_S = ancien_budget
    async with moteur.connect() as c:
        sortie["sans_tsv_apres_budget_zero"] = await un(c, "SELECT count(*) FROM metadonnees_ia WHERE tsv IS NULL")
        sortie["enregistree_apres_budget_zero"] = bool(await un(c, "SELECT 1 FROM schema_migrations WHERE nom = '0011_metadonnees_ia_tsv'"))
    sortie["budget_normal"] = await migrations.appliquer_migrations(moteur, fabrique)
    async with moteur.connect() as c:
        sortie["sans_tsv_final"] = await un(c, "SELECT count(*) FROM metadonnees_ia WHERE tsv IS NULL")

    print("SORTIE:" + json.dumps(sortie))
    await moteur.dispose()

asyncio.run(main())
'''


@pytest.fixture
def base_postgres_jetable():
    if not URL_PG:
        pytest.skip("MIGRATIONS_TEST_DATABASE_URL non définie")
    nom = f"test_mig_{uuid.uuid4().hex[:10]}"
    url = make_url(URL_PG).set(database=nom)

    async def _admin(sql: str):
        admin = create_async_engine(URL_PG, isolation_level="AUTOCOMMIT")
        try:
            async with admin.connect() as conn:
                await conn.execute(text(sql))
        finally:
            await admin.dispose()

    def _executer(coro):
        # Boucle dédiée : asyncio.run() fermerait la boucle courante et laisserait les tests
        # async suivants du fichier sans boucle (« no current event loop »).
        boucle = asyncio.new_event_loop()
        try:
            return boucle.run_until_complete(coro)
        finally:
            boucle.close()

    _executer(_admin(f'CREATE DATABASE "{nom}"'))
    try:
        yield url.render_as_string(hide_password=False)
    finally:
        _executer(_admin(f'DROP DATABASE IF EXISTS "{nom}" WITH (FORCE)'))


def test_postgres_base_vide_puis_v1_302_simulee(base_postgres_jetable):
    env = {**os.environ, "DATABASE_URL": base_postgres_jetable, "PYTHONPATH": str(RACINE)}
    r = subprocess.run([sys.executable, "-c", SCENARIO], cwd=RACINE, env=env, capture_output=True, text=True,
                       timeout=300)
    assert r.returncode == 0, (r.stdout + r.stderr)[-4000:]
    s = json.loads([l for l in r.stdout.splitlines() if l.startswith("SORTIE:")][-1][len("SORTIE:"):])
    noms = [m.NOM for m in migrations.lister()]

    # Base vide → create_all + toutes les migrations = schéma complet.
    assert s["registrees"] == sorted(noms)
    assert s["manquantes"] == []
    assert s["tsv_documents"] and s["tsv_meta"] and s["trigger"] and s["tables_inv"]
    assert s["index"] == ["idx_documents_chemin_motif", "idx_documents_tsv", "idx_jobs_created", "idx_meta_tsv"]
    assert s["checks"] == ["documents_source_check", "documents_statut_check", "jobs_statut_check",
                           "templates_type_check"]
    # Second démarrage : rien à rejouer.
    assert s["second_passage"] == [] and s["nb_apres_second_init"] == len(noms)

    # « v1.302.0 simulée » : toutes rejouent, sans AUCUN ALTER / CREATE INDEX / DROP.
    assert s["rejouees"] == sorted(noms)
    # Sauf la liste des sources d'un document : 0001, 0019 et 0022 la posent tour à tour, la dernière gagne.
    assert [d for d in s["ddl_rejoue"] if "documents_source_check" not in d] == []
    # Chaque migration, rejouée, ne fait aucun DDL.
    assert s["ddl_second"] == {}
    # Verrou tenu par un autre : on saute sans lever ; une fois libéré, toutes passent.
    assert s["verrou_tenu"] == [] and s["apres_liberation"] == len(noms)
    # Remplissage tsv borné : budget 0 → reporté (non enregistré, lignes encore sans tsv), puis terminé.
    assert s["budget_zero"] == [] and s["sans_tsv_apres_budget_zero"] == 1 and not s["enregistree_apres_budget_zero"]
    assert s["budget_normal"] == ["0011_metadonnees_ia_tsv"] and s["sans_tsv_final"] == 0
    # Base ancienne : tout ce qui manquait est rétabli.
    assert s["ancienne_rejouees"] == len(noms)
    assert all(s["restaure"].values()), s["restaure"]
    assert s["sso_vide_reste_vide"]


# ─── Base vide SANS init-db.sql (étape 14 bis) ────────────────────────────────────────────────
# `scripts/init-db.sql` ne crée plus que les extensions : `create_all` + migrations doivent donner TOUT le
# reste. La liste ci-dessous vient d'un `pg_dump --schema-only` d'une base initialisée AVEC l'ancien script,
# comparé à une base sans (tables, colonnes, index, déclencheurs, contraintes CHECK).

SCENARIO_SANS_INIT = r'''
import asyncio, json
from sqlalchemy import text
import database

async def lire(c, sql):
    return sorted(str(r[0]) for r in await c.execute(text(sql)))

async def main():
    async with database.engine.begin() as c:
        await c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await c.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    await database.init_db()
    s = {}
    async with database.engine.connect() as c:
        s["tables"] = await lire(c, "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        s["colonnes"] = await lire(c, "SELECT table_name || '.' || column_name FROM information_schema.columns WHERE table_schema = 'public'")
        s["index"] = await lire(c, "SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")
        s["triggers"] = await lire(c, "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")
        s["checks"] = await lire(c, "SELECT conname FROM pg_constraint WHERE contype = 'c' AND connamespace = 'public'::regnamespace")
        s["fonctions"] = await lire(c, "SELECT proname FROM pg_proc WHERE pronamespace = 'public'::regnamespace")
        s["type_embedding"] = (await c.execute(text("SELECT udt_name FROM information_schema.columns WHERE table_name = 'embeddings' AND column_name = 'embedding'"))).scalar()
    async with database.engine.connect() as c:
        s["checks_valides"] = bool((await c.execute(text("SELECT bool_and(convalidated) FROM pg_constraint WHERE conname IN ('metadonnees_ia_niveau_confidentialite_check','prompts_presets_categorie_check')"))).scalar())
    # Le déclencheur updated_at joue sur un UPDATE en SQL direct (ce que l'ORM ne couvre pas).
    async with database.engine.begin() as c:
        await c.execute(text("INSERT INTO documents (id, chemin, nom, extension, hash_sha256, statut, source, updated_at) "
                             "VALUES (gen_random_uuid(), '/fictif/a', 'a', 'txt', 'h1', 'pending', 'upload', '2000-01-01')"))
        await c.execute(text("UPDATE documents SET nom = 'b'"))
        s["updated_at_rafraichi"] = bool((await c.execute(text("SELECT updated_at > '2001-01-01' FROM documents"))).scalar())
    async with database.engine.begin() as c:
        # Les CHECK posés par la migration 0015 refusent une valeur hors liste.
        try:
            async with c.begin_nested():
                await c.execute(text("INSERT INTO prompts_presets (id, nom, prompt_text, categorie) VALUES (gen_random_uuid(), 'x', 'y', 'inconnue')"))
            s["check_prompts"] = "accepte"
        except Exception:
            s["check_prompts"] = "refuse"
    print("SORTIE:" + json.dumps(s))
    await database.engine.dispose()

asyncio.run(main())
'''

TABLES_DE_BASE = {"documents", "metadonnees_ia", "embeddings", "versions", "templates", "prompts_presets", "jobs",
                  "dossiers_surveilles"}
COLONNES_DE_BASE = {
    "documents.id", "documents.chemin", "documents.nom", "documents.extension", "documents.type_mime",
    "documents.hash_sha256", "documents.taille_octets", "documents.date_import",
    "documents.date_modification_fichier", "documents.date_derniere_extraction", "documents.texte_extrait",
    "documents.tika_metadata", "documents.statut", "documents.erreur", "documents.source",
    "documents.created_at", "documents.updated_at", "documents.tsv",
    "metadonnees_ia.document_id", "metadonnees_ia.categorie", "metadonnees_ia.sous_categorie",
    "metadonnees_ia.tags", "metadonnees_ia.resume", "metadonnees_ia.langue", "metadonnees_ia.entites",
    "metadonnees_ia.mots_cles", "metadonnees_ia.niveau_confidentialite", "metadonnees_ia.modele_utilise",
    "embeddings.document_id", "embeddings.chunk_index", "embeddings.chunk_text", "embeddings.embedding",
    "embeddings.modele_embedding", "versions.numero_version", "versions.hash_sha256", "versions.diff_resume",
    "versions.chemin_archive", "templates.type", "templates.champs", "prompts_presets.prompt_text",
    "prompts_presets.categorie", "jobs.type", "jobs.statut", "jobs.parametres", "jobs.resultat",
    "jobs.essais", "jobs.pas_avant", "dossiers_surveilles.chemin", "dossiers_surveilles.intervalle_scan_secondes",
}
INDEX_DE_BASE = {
    "idx_documents_hash", "idx_documents_chemin", "idx_documents_statut",   # nom_trgm et meta_tags : INDEX_LOURDS (worker)
    "idx_documents_tsv", "idx_meta_categorie", "idx_embeddings_document",
    "idx_versions_document", "idx_jobs_statut", "idx_jobs_type",
}
CHECKS_DE_BASE = {"documents_statut_check", "documents_source_check", "templates_type_check", "jobs_statut_check",
                  "metadonnees_ia_niveau_confidentialite_check", "prompts_presets_categorie_check"}


def test_postgres_base_vide_sans_init_db_sql(base_postgres_jetable):
    env = {**os.environ, "DATABASE_URL": base_postgres_jetable, "PYTHONPATH": str(RACINE)}
    r = subprocess.run([sys.executable, "-c", SCENARIO_SANS_INIT], cwd=RACINE, env=env, capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 0, (r.stdout + r.stderr)[-4000:]
    s = json.loads([l for l in r.stdout.splitlines() if l.startswith("SORTIE:")][-1][len("SORTIE:"):])
    assert TABLES_DE_BASE <= set(s["tables"])
    assert COLONNES_DE_BASE <= set(s["colonnes"]), sorted(COLONNES_DE_BASE - set(s["colonnes"]))
    assert INDEX_DE_BASE <= set(s["index"]), sorted(INDEX_DE_BASE - set(s["index"]))
    assert {"documents_updated_at", "templates_updated_at", "trg_meta_tsv"} <= set(s["triggers"])
    assert CHECKS_DE_BASE <= set(s["checks"]), sorted(CHECKS_DE_BASE - set(s["checks"]))
    assert "update_updated_at" in s["fonctions"]
    assert s["type_embedding"] == "halfvec"
    assert s["checks_valides"] is True
    assert s["updated_at_rafraichi"] is True
    assert s["check_prompts"] == "refuse"


def test_init_db_sql_ne_cree_que_les_extensions():
    """`scripts/init-db.sql` amorce seulement les extensions : le schéma est tenu par les modèles et les migrations."""
    chemin = None
    for parent in Path(__file__).resolve().parents:
        if (parent / "scripts" / "init-db.sql").exists():
            chemin = parent / "scripts" / "init-db.sql"
            break
    if chemin is None:
        pytest.skip("scripts/init-db.sql absent de l'image de test")
    instructions = [re.sub(r"--[^\n]*", "", bloc).strip() for bloc in chemin.read_text(encoding="utf-8").split(";")]
    instructions = [i for i in instructions if i]
    assert instructions, "init-db.sql ne crée plus rien"
    for i in instructions:
        assert re.match(r"CREATE EXTENSION IF NOT EXISTS", i, re.I), f"init-db.sql doit rester aux extensions : {i[:60]}"


# ─── Verrou global et catalogue illisible (SQLite, connexion factice) ─────────────────────

class _Conn:
    def __init__(self, reponses):
        self.reponses = list(reponses)
        self.appels = 0

    async def execute(self, *_a, **_k):
        self.appels += 1
        valeur = self.reponses.pop(0) if self.reponses else False
        return types.SimpleNamespace(scalar=lambda: valeur)


async def test_prendre_verrou_obtenu_au_deuxieme_essai(monkeypatch):
    monkeypatch.setattr(migrations, "PAS_VERROU_S", 0)
    conn = _Conn([False, True])
    assert await migrations._prendre_verrou(conn) is True and conn.appels == 2


async def test_prendre_verrou_jamais_obtenu(monkeypatch):
    monkeypatch.setattr(migrations, "ATTENTE_VERROU_S", 0)
    assert await migrations._prendre_verrou(_Conn([])) is False


async def test_0012_leve_si_le_catalogue_est_illisible():
    import importlib
    m = importlib.import_module("migrations.0012_source_partages_decouverte")
    ctx = types.SimpleNamespace(lisible=False, colonnes=set())
    with pytest.raises(migrations.MigrationReportee):
        await m.appliquer(ctx)


async def test_0012_non_enregistree_si_catalogue_illisible(banc, monkeypatch):
    import importlib
    m = importlib.import_module("migrations.0012_source_partages_decouverte")
    moteur, fabrique = banc
    monkeypatch.setattr(migrations, "lister", lambda: [m])
    monkeypatch.setattr(m, "POSTGRES_SEULEMENT", False)
    from migrations._contexte import Contexte

    async def illisible(self):
        self.lisible = False
    monkeypatch.setattr(Contexte, "catalogue", illisible)
    assert await migrations.appliquer_migrations(moteur, fabrique) == []
    assert await _enregistrees(fabrique) == []


async def test_delai_de_verrou_invalide_refuse():
    from migrations._contexte import Contexte
    ctx = Contexte(None, None, True)
    with pytest.raises(ValueError):
        await ctx.ddl(["SELECT 1"], timeout="4s; DROP")
