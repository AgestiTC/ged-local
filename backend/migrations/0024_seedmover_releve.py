"""
Relève de SeedMover (16/12/2026, plan lycostorrent + SeedMover étape 5) : le dernier transfert déjà signalé dans la
cloche, pour ne prévenir qu'une fois. L'ORM lit la colonne à chaque lecture du connecteur : elle est garantie.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0024_seedmover_releve"
DESCRIPTION = "Relève SeedMover : seedmover_connecteurs.dernier_transfert_signale"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    await ctx.garantir("seedmover_connecteurs", {"dernier_transfert_signale": "INTEGER"})
