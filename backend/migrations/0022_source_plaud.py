"""
Connecteur PLAUD (13/12/2026) : `documents.source` accepte 'plaud', et un index partiel sur ces documents (la fonction
`matotheque_docs_visibles` les écarte d'un partage par CATÉGORIE à chaque requête d'une personne). Les tables `plaud_*`
viennent de `create_all`.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0022_source_plaud"
DESCRIPTION = "CHECK documents (source) : + plaud ; index partiel des documents PLAUD"
POSTGRES_SEULEMENT = True

SOURCES_DOC = ("watch", "upload", "drag_drop", "connector", "wiki", "smb", "synology", "scan", "mail", "remarkable", "plaud")


async def appliquer(ctx: "Contexte") -> None:
    await ctx.ddl(["CREATE INDEX IF NOT EXISTS idx_documents_plaud ON documents (id) WHERE source = 'plaud'"], timeout="10s")
    if await ctx.check_conforme("documents", "documents_source_check", SOURCES_DOC):
        return
    valeurs = ",".join(f"'{v}'" for v in SOURCES_DOC)   # constantes internes
    await ctx.ddl([
        "ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_source_check",
        f"ALTER TABLE documents ADD CONSTRAINT documents_source_check CHECK (source IN ({valeurs}))",
    ])
