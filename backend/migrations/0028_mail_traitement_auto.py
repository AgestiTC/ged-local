"""
Traitement automatique des mails (plan mails-traitement-automatique, étape 1, 23/12/2026) : l'interrupteur par
boîte (A4). La table `mail_actions` est neuve : `create_all` la crée.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0028_mail_traitement_auto"
DESCRIPTION = "mail_comptes.traitement_auto : la boîte est ouverte au traitement automatique"
POSTGRES_SEULEMENT = True

DDL = (
    "ALTER TABLE mail_comptes ADD COLUMN IF NOT EXISTS traitement_auto BOOLEAN NOT NULL DEFAULT false",
)


async def appliquer(ctx: "Contexte") -> None:
    await ctx.ddl_unitaires(list(DDL))
