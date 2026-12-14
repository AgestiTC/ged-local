"""
Résumé des alertes par mail (14/12/2026) : le choix de chaque personne et son dernier envoi. L'ORM lit ces colonnes à
chaque notification écrite : elles sont garanties.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0023_alertes_par_mail"
DESCRIPTION = "Alertes par mail : notification_preferences.mail_heure, mail_jour, mail_dernier, mail_erreur"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    await ctx.garantir("notification_preferences", {
        "mail_heure": "INTEGER", "mail_jour": "DATE", "mail_dernier": "TIMESTAMPTZ", "mail_erreur": "TEXT"})
