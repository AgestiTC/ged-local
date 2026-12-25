"""
Congés de naissance dans l'agenda sur toute leur durée (25/12/2026) : un jalon peut porter un dernier jour.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0030_jalons_date_fin"
DESCRIPTION = "jalons.date_fin : dernier jour d'une période (congé), vide = un seul jour"
POSTGRES_SEULEMENT = True

DDL = (
    "ALTER TABLE jalons ADD COLUMN IF NOT EXISTS date_fin DATE",
)


async def appliquer(ctx: "Contexte") -> None:
    await ctx.ddl_unitaires(list(DDL))
