"""
Fiche de réunion PLAUD (21/12/2026) : les noms donnés aux interlocuteurs et la synthèse de l'IA. L'ORM lit ces colonnes à
chaque lecture d'un enregistrement : elles sont garanties.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0025_plaud_fiche_reunion"
DESCRIPTION = "PLAUD : plaud_enregistrements.locuteurs et .synthese"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    await ctx.garantir("plaud_enregistrements", {"locuteurs": "JSONB NOT NULL DEFAULT '{}'::jsonb", "synthese": "JSONB"})
