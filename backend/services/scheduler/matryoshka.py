"""
Préparation de la recherche sémantique accélérée (Matryoshka) : backfill puis index HNSW, une seule fois.

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio

from sqlalchemy import text

from database import AsyncSessionLocal, engine
from logger import get_logger


log = get_logger(__name__)


_MATRYOSHKA_LOCK = 771037  # clé de verrou d'avis dédiée au backfill/index Matryoshka (E7)


async def _matryoshka_scheduler() -> None:
    """
    Prépare la recherche sémantique accélérée (E7), **une seule fois**, en tâche de fond :
      1. **backfill** de `embedding_small` (préfixe 1024-d L2-normalisé du 4096) pour les lignes
         existantes — dérivé en SQL via `l2_normalize(subvector(embedding, 1, 1024))`, sans ré-embed ;
      2. création de l'**index HNSW** (cosine) sur `embedding_small` — indexable car ≤ 2000 dims.

    Idempotent et best-effort : par lots pour ne pas verrouiller la table, protégé par un verrou
    d'avis (un seul process uvicorn le fait), `CREATE INDEX CONCURRENTLY` en AUTOCOMMIT (non bloquant).
    Après le 1ᵉ passage, les nouveaux embeddings sont déjà remplis à l'insertion → plus rien à faire.
    """
    await asyncio.sleep(20)  # laisse le démarrage se stabiliser
    try:
        async with AsyncSessionLocal() as db:
            got = (await db.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _MATRYOSHKA_LOCK})).scalar()
            if not got:
                log.info("Backfill Matryoshka délégué à un autre worker (verrou pris)")
                return
            try:
                total = 0
                while True:
                    res = await db.execute(text("""
                        UPDATE embeddings SET embedding_small = l2_normalize(subvector(embedding, 1, 1024))
                        WHERE id IN (
                            SELECT id FROM embeddings
                            WHERE embedding_small IS NULL AND embedding IS NOT NULL
                            LIMIT 2000
                        )
                    """))
                    await db.commit()
                    n = res.rowcount or 0
                    total += n
                    if n:
                        log.info("Backfill embedding_small", lot=n, cumul=total)
                    if n < 2000:
                        break
                if total:
                    log.info("Backfill Matryoshka terminé", lignes=total)
            finally:
                await db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _MATRYOSHKA_LOCK})
                await db.commit()

        # Index HNSW en AUTOCOMMIT (CREATE INDEX CONCURRENTLY interdit en transaction).
        # Opérateur choisi d'après le type RÉEL de la colonne : `halfvec` depuis le 29/09/2026
        # (scripts/migrer-halfvec.sql), `vector` sur une base pas encore migrée — le code
        # fonctionne sur les deux, l'index doit suivre.
        autocommit = engine.execution_options(isolation_level="AUTOCOMMIT")
        async with autocommit.connect() as conn:
            type_col = (await conn.execute(text(
                "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                "WHERE attrelid = 'embeddings'::regclass AND attname = 'embedding_small'"
            ))).scalar() or ""
            ops = "halfvec_cosine_ops" if type_col.startswith("halfvec") else "vector_cosine_ops"
            # Construction HNSW (~550 000 lignes de 1024 d ≈ 2,2 Go) : sous 256 Mo (réglage global voulu) elle
            # sortirait du cache mémoire et durerait des heures. Réglage de SESSION, rendu juste après (la
            # connexion retourne au pool) ; AUTOCOMMIT l'autorise. À ajuster à la RAM du conteneur.
            await conn.execute(text("SET maintenance_work_mem = '2GB'"))
            try:
                await conn.execute(text(
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_embeddings_small_hnsw "
                    f"ON embeddings USING hnsw (embedding_small {ops})"
                ))
            finally:
                await conn.execute(text("RESET maintenance_work_mem"))
        log.info("Index HNSW embedding_small prêt (recherche sémantique accélérée)")
    except Exception as e:  # noqa: BLE001 — ne jamais laisser ce préparatif tuer le worker
        log.warning("Préparation recherche accélérée (Matryoshka) — échec non bloquant",
                    erreur=str(e) or type(e).__name__)
