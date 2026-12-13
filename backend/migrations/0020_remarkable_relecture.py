"""
Notes reMarkable : le contrôle par un second modèle (« à vérifier », 13/12/2026). L'ORM lit ces colonnes à chaque
lecture de la table : elles sont garanties.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0020_remarkable_relecture"
DESCRIPTION = "remarkable_pages : texte_relu, modele_relu, relue_le, doute"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    await ctx.garantir("remarkable_pages", {"texte_relu": "TEXT", "modele_relu": "TEXT", "relue_le": "TIMESTAMPTZ",
                                            "doute": "TEXT"})
