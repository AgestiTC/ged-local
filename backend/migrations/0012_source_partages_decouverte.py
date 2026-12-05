"""
Plan partages NAS, étape 4a : colonne `decouverte`, ajoutée à la table créée en v1.284.1, puis coupée UNE
fois pour `homes` / `home` (un dossier par compte). Seulement si la table existe ET que la colonne manque :
un choix fait ensuite à l'écran n'est jamais réécrit.
"""
from typing import TYPE_CHECKING

from migrations import MigrationReportee

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0012_source_partages_decouverte"
DESCRIPTION = "source_partages.decouverte (coupée une fois pour home/homes)"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    if not ctx.lisible:   # catalogue illisible : ne RIEN décider (sinon la migration serait enregistrée à vide)
        raise MigrationReportee("catalogue illisible")
    table_existe = any(t == "source_partages" for t, _c in ctx.colonnes)
    if not table_existe or ("source_partages", "decouverte") in ctx.colonnes:
        return
    await ctx.ddl([
        "ALTER TABLE source_partages ADD COLUMN IF NOT EXISTS decouverte BOOLEAN NOT NULL DEFAULT true",
        "UPDATE source_partages SET decouverte = false WHERE lower(partage) IN ('home', 'homes')",
    ])
