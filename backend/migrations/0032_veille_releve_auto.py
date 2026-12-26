"""
Veille thématique, étape 2 (26/12/2026) : relevé automatique des flux, autorisé dossier par dossier.
Éteint par défaut : aucun dossier n'est relevé tout seul tant qu'un administrateur ne l'a pas coché.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0032_veille_releve_auto"
DESCRIPTION = "Veille : case « relever automatiquement » du dossier, date du dernier relevé auto, erreurs de suite d'un flux"
POSTGRES_SEULEMENT = True

DDL = (
    "ALTER TABLE dossiers_thematiques ADD COLUMN IF NOT EXISTS releve_auto BOOLEAN NOT NULL DEFAULT false",
    "ALTER TABLE dossiers_thematiques ADD COLUMN IF NOT EXISTS veille_auto_le TIMESTAMPTZ",
    "ALTER TABLE flux_rss ADD COLUMN IF NOT EXISTS erreurs_suivies INTEGER NOT NULL DEFAULT 0",
)


async def appliquer(ctx: "Contexte") -> None:
    await ctx.ddl_unitaires(list(DDL))
