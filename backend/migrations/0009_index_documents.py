"""
Index de `documents` : copies (`doublon_de`, index partiel) et explorateur de dossiers (`chemin LIKE
'préfixe%'`). La base est en collation en_US.utf8, où l'index B-tree ordinaire ne sert PAS un LIKE par
préfixe : il faut `text_pattern_ops` (29/11/2026), avec un délai de verrou plus large (10 s).
"""
from typing import TYPE_CHECKING

from migrations import MigrationReportee

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0009_index_documents"
DESCRIPTION = "Index documents.doublon_de et documents.chemin (text_pattern_ops)"
POSTGRES_SEULEMENT = True

INDEX = (
    ("CREATE INDEX IF NOT EXISTS idx_documents_doublon_de ON documents (doublon_de) "
     "WHERE doublon_de IS NOT NULL", "4s"),
    ("CREATE INDEX IF NOT EXISTS idx_documents_chemin_motif ON documents (chemin text_pattern_ops)", "10s"),
)


async def appliquer(ctx: "Contexte") -> None:
    echecs: list[MigrationReportee] = []
    for sql, delai in INDEX:
        try:
            await ctx.ddl([sql], timeout=delai)
        except MigrationReportee as e:
            echecs.append(e)
    if echecs:
        raise echecs[0]
