"""
Traitement automatique des mails (plan mails-traitement-automatique, étape 3, 23/12/2026) : un rendez-vous ou une
tâche créé par Matothèque seule est « proposé » — l'écran Agenda / Tâches le dit.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0029_mail_liens_propose"
DESCRIPTION = "mail_liens.propose : créé par le traitement automatique, pas par un clic"
POSTGRES_SEULEMENT = True

DDL = (
    "ALTER TABLE mail_liens ADD COLUMN IF NOT EXISTS propose BOOLEAN NOT NULL DEFAULT false",
)


async def appliquer(ctx: "Contexte") -> None:
    await ctx.ddl_unitaires(list(DDL))
