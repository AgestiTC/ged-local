"""
Retrait de `idx_documents_fts` (15 bis, 06/12/2026) : index GIN sur `to_tsvector('french', texte_extrait)`,
redondant avec `idx_documents_tsv` (colonne `tsv` stockée, seule lue par la recherche). Aucune requête ne
reprend son expression ; en prod il pesait 132 Mo pour 0 parcours (`pg_stat_user_indexes.idx_scan`), et
chaque écriture de texte le réécrivait. Déjà retiré en prod à la main le 06/12 : la migration est sans effet
là-bas (IF EXISTS), elle aligne les autres bases.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0014_retrait_index_fts"
DESCRIPTION = "Retrait de l'index GIN idx_documents_fts, redondant avec idx_documents_tsv"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    # Rejouée sur une base où l'index est déjà absent : aucun DDL (le catalogue est lu par le contexte).
    if "idx_documents_fts" in ctx.index:
        await ctx.ddl(["DROP INDEX IF EXISTS idx_documents_fts"], timeout="10s")
