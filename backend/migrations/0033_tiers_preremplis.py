"""
Factures des tiers, étape 1 (26/12/2026) : les six tiers cités par Thomas (EDF, Foncia, Free, CDC,
Veolia, Amazon), DÉSACTIVÉS, à compléter dans Paramètres › Intégrations › Tiers et factures.
La table `tiers` elle-même est créée par `create_all`. Jouée une seule fois : un tiers supprimé
ensuite ne revient pas. `preremplir` ignore un nom déjà présent : l'appel reste sûr s'il est rejoué.
PostgreSQL seulement, comme toute migration hors amorçage réseau : sous SQLite (tests), le
préremplissage est essayé directement (`tests/test_tiers.py`).
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0033_tiers_preremplis"
DESCRIPTION = "Factures des tiers : EDF, Foncia, Free, CDC, Veolia, Amazon préremplis et désactivés"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    from services import tiers

    async with ctx.fabrique() as db:
        await tiers.preremplir(db)
