"""
Lieu des photos (21/12/2026) : l'heure de prise de vue rapproche une photo sans position de ses voisines qui en ont une.
Les photos déjà lues sont à relire une fois, à la lecture suivante : leur heure n'avait pas été gardée.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0026_photos_heure_de_prise"
DESCRIPTION = "documents_infos.prise_le, et photos déjà lues à relire"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    await ctx.garantir("documents_infos", {"prise_le": "TIMESTAMP"})
    await ctx.ddl(["UPDATE documents_infos SET entete_empreinte = NULL, entete_lu_le = NULL FROM documents "
                   "WHERE documents.id = documents_infos.document_id AND documents_infos.prise_le IS NULL "
                   "AND documents.extension IN ('jpg', 'jpeg', 'heic', 'heif') "
                   "AND (documents_infos.entete_empreinte IS NOT NULL OR documents_infos.entete_lu_le IS NOT NULL)"])
