"""
Autovacuum par table (étape 16) : `documents` (texte, tsv) et `embeddings` (vecteurs) sont de grosses
tables réécrites en masse ; au défaut de 20 % de lignes mortes, le nettoyage arrive trop tard. 2 %
(vacuum) et 1 % (analyze). On lit `reloptions` d'abord : une fois posé, plus aucun verrou (le SET prend
SHARE UPDATE EXCLUSIVE, sans bloquer les lectures).
"""

NOM = "0007_autovacuum"
DESCRIPTION = "Autovacuum plus fréquent sur documents et embeddings"
POSTGRES_SEULEMENT = True

from sqlalchemy import text

NOM = "0007_autovacuum"
DESCRIPTION = "Autovacuum plus fréquent sur documents et embeddings"
POSTGRES_SEULEMENT = True


async def appliquer(ctx) -> None:
    try:
        async with ctx.moteur.connect() as conn:
            deja = {r[0] for r in await conn.execute(text(
                "SELECT relname FROM pg_class WHERE relname IN ('documents', 'embeddings') "
                "AND relnamespace = current_schema()::regnamespace "
                "AND reloptions @> ARRAY['autovacuum_vacuum_scale_factor=0.02']"))}
    except Exception:  # noqa: BLE001 — catalogue illisible : on rejoue (idempotent)
        deja = set()
    a_faire = [f"ALTER TABLE {table} SET (autovacuum_vacuum_scale_factor=0.02, "
               f"autovacuum_analyze_scale_factor=0.01)"
               for table in ("documents", "embeddings") if table not in deja]
    await ctx.ddl_unitaires(a_faire)
