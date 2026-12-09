"""
Livres audio (plan `docs/plan-livres-audio.md`, 09/12/2026) : trois colonnes ajoutées à `plan_albums`, qui accueille
désormais les livres à côté des albums. L'ORM les lit à chaque lecture de la table : elles sont garanties.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0017_livres_audio"
DESCRIPTION = "Livres audio : plan_albums.cycle, numero, disques"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    await ctx.garantir("plan_albums", {"cycle": "TEXT NOT NULL DEFAULT ''", "numero": "INTEGER", "disques": "JSON"})
