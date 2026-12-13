"""
CHECK `documents.source` : accepte 'remarkable' (note de la tablette devenue document). La 0001 est déjà jouée
partout : on ne la modifie pas, on refait la contrainte ici, seulement si elle diffère.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0019_source_remarkable"
DESCRIPTION = "CHECK documents (source) : + remarkable"
POSTGRES_SEULEMENT = True

SOURCES_DOC = ("watch", "upload", "drag_drop", "connector", "wiki", "smb", "synology", "scan", "mail", "remarkable")


async def appliquer(ctx: "Contexte") -> None:
    if await ctx.check_conforme("documents", "documents_source_check", SOURCES_DOC):
        return
    valeurs = ",".join(f"'{v}'" for v in SOURCES_DOC)   # constantes internes
    await ctx.ddl([
        "ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_source_check",
        f"ALTER TABLE documents ADD CONSTRAINT documents_source_check CHECK (source IN ({valeurs}))",
    ])
