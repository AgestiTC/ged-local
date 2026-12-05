"""
Recherche full-text : colonne `tsv` STOCKÉE (générée) sur `documents` → `ts_rank(tsv,…)` sans recalcul
(~20×). ⚠️ On VÉRIFIE le catalogue AVANT l'ALTER (lecture sans verrou) → on ne prend le verrou ACCESS
EXCLUSIVE que la 1ʳᵉ fois (colonne absente), plus jamais ensuite → redémarrages sûrs même worker à fond.
`lock_timeout` en dernier recours ; ANALYZE seulement si on a créé quelque chose. Un échec LÈVE
(`MigrationReportee`) : la migration n'est pas enregistrée et repasse au démarrage suivant.
"""
from typing import TYPE_CHECKING

from sqlalchemy import text

from migrations import MigrationReportee

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0010_documents_tsv"
DESCRIPTION = "documents.tsv (colonne générée) + index GIN, retrait de l'ancien index fts_nom"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    try:
        async with ctx.moteur.begin() as conn:
            await conn.execute(text("SET LOCAL lock_timeout = '4s'"))
            col = (await conn.execute(text(
                "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
                "AND table_name='documents' AND column_name='tsv'"))).scalar()
            if not col:
                await conn.execute(text(
                    "ALTER TABLE documents ADD COLUMN tsv tsvector GENERATED ALWAYS AS (to_tsvector('french', "
                    "COALESCE(texte_extrait, '') || ' ' || COALESCE(nom, ''))) STORED"))
            idx = (await conn.execute(text(
                "SELECT 1 FROM pg_indexes WHERE schemaname = current_schema() "
                "AND indexname='idx_documents_tsv'"))).scalar()
            if not idx:
                await conn.execute(text("CREATE INDEX idx_documents_tsv ON documents USING gin(tsv)"))
            # Index sur l'expression devenu redondant → retiré (drop seulement s'il existe).
            if (await conn.execute(text(
                    "SELECT 1 FROM pg_indexes WHERE schemaname = current_schema() "
                    "AND indexname='idx_documents_fts_nom'"))).scalar():
                await conn.execute(text("DROP INDEX idx_documents_fts_nom"))
            if not col or not idx:
                await conn.execute(text("ANALYZE documents"))
    except Exception as e:  # noqa: BLE001 — reporté : verrou non obtenu / timeout
        raise MigrationReportee(f"full-text documents (tsv) : {str(e) or type(e).__name__}") from e
