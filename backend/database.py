"""
Moteur de base de données — DocFlow AI
=======================================
Moteur SQLAlchemy async + factory de sessions + dépendance FastAPI.

Usage dans un router :
    from database import get_db
    from sqlalchemy.ext.asyncio import AsyncSession

    @router.get("/exemple")
    async def exemple(db: AsyncSession = Depends(get_db)):
        ...
"""

import re
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import get_settings
from logger import get_logger

log = get_logger(__name__)

settings = get_settings()

# --- Moteur async ---
_is_sqlite = settings.database_url.startswith("sqlite")


def parametres_moteur(cfg) -> dict:
    """
    Paramètres du moteur. Le pool est PAR PROCESSUS : 2 process API + 1 worker = 3 pools, donc au pire
    3 × (`db_pool_size` + `db_max_overflow`) connexions ouvertes contre `max_connections` de PostgreSQL
    (100 par défaut). 5 + 10 → 45 : large marge sous la limite (sauvegardes, psql, 2ᵉ pile de test). Si on
    relève ces valeurs, relever `max_connections` côté PostgreSQL (docker-compose, bloc commenté) — ce réglage ne
    s'applique qu'après un REDÉMARRAGE de la base.
    """
    kwargs: dict = {"echo": cfg.debug}
    if not cfg.database_url.startswith("sqlite"):
        kwargs["pool_size"] = cfg.db_pool_size
        kwargs["max_overflow"] = cfg.db_max_overflow
        kwargs["pool_pre_ping"] = True  # Vérifier la connexion avant chaque utilisation
        if "asyncpg" in cfg.database_url:
            # Keepalive TCP côté serveur : une connexion tenue longtemps SANS trafic (verrou Tika partagé,
            # jusqu'à 10 min ; transcription, 1 h) ne doit pas être coupée par un pare-feu / conntrack
            # intermédiaire (le LXC et la base sont sur des réseaux Docker distincts). Réglages
            # utilisateur de PostgreSQL, posés au démarrage de la session.
            kwargs["connect_args"] = {"server_settings": {
                "tcp_keepalives_idle": "60", "tcp_keepalives_interval": "10", "tcp_keepalives_count": "5"}}
    return kwargs


_engine_kwargs: dict = parametres_moteur(settings)

engine = create_async_engine(settings.database_url, **_engine_kwargs)

# --- Factory de sessions ---
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,       # Éviter les lazy-load après commit
    autoflush=False,
    autocommit=False,
)

# Toute transaction ORM ouverte pour une personne non administratrice endosse le rôle restreint
# (services/acces_base.py) : posé une fois, pour toutes les sessions, de toutes les fabriques.
from services import acces_base as _acces_base  # noqa: E402

_acces_base.installer_ecouteur()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dépendance FastAPI — fournit une session DB async.
    La session est fermée automatiquement après la requête.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


_AJOUT_COLONNE = re.compile(r"^\s*ALTER\s+TABLE\s+(\w+)\s+ADD\s+COLUMN\s+IF\s+NOT\s+EXISTS\s+(\w+)\b", re.I)
_CREATION_INDEX = re.compile(r"^\s*CREATE\s+(?:UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+(\w+)\b", re.I)


def deja_applique(sql: str, colonnes: set[tuple[str, str]], index: set[str]) -> bool:
    """
    Cette migration idempotente est-elle déjà faite ? Fonction PURE.

    Ne reconnaît que les deux formes sans ambiguïté — ajout de colonne, création d'index. Tout le
    reste (contraintes, fonctions, déclencheurs) renvoie False et reste rejoué comme avant.
    """
    m = _AJOUT_COLONNE.match(sql)
    if m:
        return (m.group(1).lower(), m.group(2).lower()) in colonnes
    m = _CREATION_INDEX.match(sql)
    return bool(m) and m.group(1).lower() in index


async def garantir_colonnes(table: str, colonnes: dict[str, str], *, essais: int = 6, pause: float = 2.0,
                            moteur=None) -> bool:
    """
    Garantit des colonnes dont l'ABSENCE casserait les lectures de la table (l'ORM les sélectionne
    toutes). Lit d'abord le catalogue (sans verrou : aucun ACCESS EXCLUSIVE aux démarrages suivants),
    ajoute celles qui manquent en UN SEUL `ALTER TABLE` (`lock_timeout` 5 s), et RÉESSAIE si le verrou
    n'est pas obtenu (worker chargé). Seulement PostgreSQL. Après `essais` échecs : erreur bruyante.
    Rend True si les colonnes sont présentes à la fin (ou s'il n'y avait rien à faire), False sinon.
    `moteur` : par défaut le moteur de ce module, résolu à l'appel.
    """
    import asyncio as _asyncio

    moteur = moteur if moteur is not None else engine
    if not moteur.dialect.name.startswith("postgres") or not colonnes:
        return True
    for essai in range(1, essais + 1):
        try:
            async with moteur.connect() as conn:
                presentes = {r[0] for r in await conn.execute(text(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() "
                    "AND table_name = :t"), {"t": table})}
            manquantes = {c: t for c, t in colonnes.items() if c not in presentes}
            if not manquantes:
                return True
            ajouts = ", ".join(f"ADD COLUMN IF NOT EXISTS {c} {t}" for c, t in manquantes.items())
            async with moteur.begin() as conn:
                await conn.execute(text("SET LOCAL lock_timeout = '5s'"))
                await conn.execute(text(f"ALTER TABLE {table} {ajouts}"))
            log.info("Colonnes ajoutées à chaud", table=table, colonnes=sorted(manquantes))
            return True
        except Exception as e:  # noqa: BLE001 — verrou non obtenu : la table est occupée
            log.warning("Ajout de colonnes en attente d'un verrou — nouvel essai", table=table,
                        colonnes=sorted(colonnes), essai=essai, erreur=str(e) or type(e).__name__)
            await _asyncio.sleep(pause)
    log.error("COLONNES NON AJOUTÉES — les lectures de la table échoueront jusqu'au prochain démarrage",
              table=table, colonnes=sorted(colonnes))
    return False


async def init_db() -> None:
    """
    Initialise la base de données au démarrage : extensions pgvector/pg_trgm, tables manquantes
    (`create_all`), puis migrations numérotées (`backend/migrations/`, jouées une fois chacune), enfin
    les gestes rejoués à chaque démarrage (inventaire, amorçages, contrôle des colonnes).
    """
    from migrations import appliquer_migrations, permanentes
    from models import Base  # Import ici pour éviter les imports circulaires

    # `create_all` (checkfirst) ne CRÉE que les tables manquantes et ne touche PAS aux tables existantes :
    # aucun verrou sur les tables « chaudes ». On l'ISOLE pour qu'un report de migration ne l'annule jamais.
    async with engine.begin() as conn:
        # Plusieurs processus démarrent ensemble (uvicorn --workers 2, worker) : sans verrou, deux
        # `CREATE TABLE` d'une table NOUVELLE se croisent (pg_type_typname_nsp_index, 14/11/2026).
        if engine.dialect.name.startswith("postgres"):
            await conn.execute(text("SELECT pg_advisory_xact_lock(461203878)"))
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.run_sync(Base.metadata.create_all)

    await appliquer_migrations(engine, AsyncSessionLocal)
    await permanentes._schema_inventaire()
    await permanentes.amorcages_de_demarrage()
    await permanentes._verifier_colonnes()   # dernier geste : dire tout de suite ce qui manquera plus tard
    # Filtre d'accès dans la base (RLS) : après les tables, et APRÈS le schéma complet. Un échec ne bloque
    # pas le démarrage : les administrateurs travaillent, les autres personnes sont refusées (503).
    from services import acces_base
    await acces_base.installer(engine)


# ── Index lourds et remplissage, HORS du démarrage (étape 15) ────────────────────────────────────────
# Sur ~550 000 fiches, un `CREATE INDEX` ordinaire verrouille les écritures le temps de la construction et ne
# tient pas sous le `lock_timeout` des migrations de démarrage. `CONCURRENTLY` est interdit dans une
# transaction : on procède comme l'index HNSW de `scheduler.matryoshka._matryoshka_scheduler` — connexion AUTOCOMMIT,
# lancée par le WORKER en tâche de fond (jamais par le démarrage du backend). Idempotent (`IF NOT EXISTS`).
INDEX_LOURDS: tuple[tuple[str, str], ...] = (
    # Tri par défaut de la liste GED (`ORDER BY date_import DESC LIMIT n`).
    ("idx_documents_date_import",
     "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_documents_date_import ON documents (date_import DESC)"),
    # Recherche par nom (`ilike '%q%'`) : n'existait que dans scripts/init-db.sql, donc absent des bases
    # créées autrement.
    ("idx_documents_nom_trgm",
     "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_documents_nom_trgm ON documents USING gin (nom gin_trgm_ops)"),
    # Étiquettes des fiches IA (`tags @> …`) : n'existait que dans scripts/init-db.sql (la prod l'a déjà).
    ("idx_meta_tags",
     "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_meta_tags ON metadonnees_ia USING gin (tags)"),
    # Backfill Matryoshka : retrouve les lignes sans `embedding_small` sans parcourir toute la table.
    ("idx_embeddings_small_a_remplir",
     "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_embeddings_small_a_remplir ON embeddings (id) "
     "WHERE embedding_small IS NULL"),
    # Clés étrangères vers `documents` sans index : chaque DELETE de document les parcourait en entier.
    ("idx_reorg_moves_document",
     "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_reorg_moves_document ON reorg_moves (document_id)"),
    ("idx_document_links_cible",
     "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_document_links_cible ON document_links (cible_document_id)"),
    ("idx_emploi_domicile_contrats_document",
     "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_emploi_domicile_contrats_document "
     "ON emploi_domicile_contrats (document_id)"),
)


async def creer_index_lourds(noms: tuple[str, ...] | None = None) -> list[str]:
    """Crée (CONCURRENTLY, AUTOCOMMIT) les index de `INDEX_LOURDS` qui manquent — tous, ou ceux de `noms`.
    Rend les noms créés. Sans PostgreSQL : ne fait rien. Un échec est journalisé et n'arrête pas les autres
    (un index CONCURRENTLY interrompu laisse un index INVALIDE : on le retire avant de le recréer)."""
    if not engine.dialect.name.startswith("postgres"):
        return []
    crees: list[str] = []
    autocommit = engine.execution_options(isolation_level="AUTOCOMMIT")
    async with autocommit.connect() as conn:
        for nom, ddl in INDEX_LOURDS:
            if noms is not None and nom not in noms:
                continue
            try:
                etat = (await conn.execute(text(
                    "SELECT i.indisvalid FROM pg_class c JOIN pg_index i ON i.indexrelid = c.oid "
                    "WHERE c.relname = :n AND c.relnamespace = current_schema()::regnamespace"), {"n": nom})).scalar()
                if etat is True:
                    continue
                if etat is False:          # reste d'une construction interrompue
                    await conn.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS {nom}"))
                await conn.execute(text(ddl))
                crees.append(nom)
                log.info("Index créé", index=nom)
            except Exception as e:  # noqa: BLE001 — non bloquant : reprise au prochain passage du worker
                log.warning("Index lourd non créé", index=nom, erreur=str(e) or type(e).__name__)
    return crees


async def remplir_texte_len(lot: int | None = None, pause: float | None = None) -> int:
    """
    Remplit `documents.texte_len` (taille du texte en octets) pour les lignes où elle est NULL, en parcourant la
    clé primaire (jamais deux fois la même ligne). Rend le nombre de lignes remplies. Sans PostgreSQL : rien.

    LENT à dessein : chaque UPDATE n'est « HOT » que rarement et réécrit les deux index GIN (`tsv`, `fts`), soit
    ~40-55 Ko de WAL par ligne. Réglages relus à CHAQUE lot (runtime_config, donc modifiables depuis la base) :
    `texte_len_lot` (1000 par défaut), `texte_len_pause_s` (10 s) et `texte_len_remplissage`.
    **ARRÊTÉ par défaut** (`texte_len_remplissage` = "0") : le remplissage de masse n'est PAS nécessaire à la
    justesse des compteurs (ils retombent sur `octet_length(texte_extrait)` quand `texte_len` est NULL) et il pèse
    en WAL/disque. L'admin le met à "1" en base après avoir vérifié l'espace disque ; les écritures neuves
    renseignent la colonne quoi qu'il arrive.
    `lot` / `pause` forcent les valeurs (tests). Avancement journalisé tous les 20 lots.
    """
    if not engine.dialect.name.startswith("postgres"):
        return 0
    import asyncio

    from services import runtime_config

    def _entier(cle: str, defaut: int) -> int:
        try:
            return max(1, int(float(runtime_config.effective(cle) or defaut)))
        except (TypeError, ValueError):
            return defaut

    def _reel(cle: str, defaut: float) -> float:
        try:
            return max(0.0, float(runtime_config.effective(cle) or defaut))
        except (TypeError, ValueError):
            return defaut

    total = 0
    nb_lots = 0
    apres = None
    restant = None
    while True:
        if lot is None and (runtime_config.effective("texte_len_remplissage") or "0").strip().lower() not in ("1", "oui", "true", "on", "yes"):
            log.info("Remplissage de texte_len arrêté (texte_len_remplissage=0)", remplies=total)
            return total
        n = lot if lot is not None else _entier("texte_len_lot", 1000)
        async with AsyncSessionLocal() as db:
            if restant is None and nb_lots == 0:
                restant = (await db.execute(text(
                    "SELECT count(*) FROM documents WHERE texte_len IS NULL"))).scalar() if lot is None else None
            ids = (await db.execute(text(
                "SELECT id FROM documents WHERE texte_len IS NULL "
                "AND (CAST(:apres AS uuid) IS NULL OR id > CAST(:apres AS uuid)) ORDER BY id LIMIT :n"),
                {"apres": str(apres) if apres else None, "n": n})).scalars().all()
            if not ids:
                return total
            await db.execute(text(
                "UPDATE documents SET texte_len = coalesce(octet_length(texte_extrait), 0) "
                "WHERE id = ANY(CAST(:ids AS uuid[])) AND texte_len IS NULL"), {"ids": [str(i) for i in ids]})
            await db.commit()
        total += len(ids)
        nb_lots += 1
        apres = ids[-1]
        if nb_lots % 20 == 0:
            log.info("Remplissage de texte_len", remplies=total, lots=nb_lots,
                     restant_estime=max(0, restant - total) if restant is not None else None)
        if len(ids) < n:
            return total
        await asyncio.sleep(pause if pause is not None else _reel("texte_len_pause_s", 10.0))


async def close_db() -> None:
    """Ferme le pool de connexions proprement à l'arrêt."""
    await engine.dispose()
