"""
Connexion par un lien reçu par mail (13/12/2026) : l'adresse confirmée de chaque personne. La table `liens_connexion`
vient de `create_all`. L'ORM lit cette colonne à CHAQUE requête authentifiée : elle est garantie.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0021_connexion_mail"
DESCRIPTION = "Connexion par mail : utilisateurs.mail_connexion (unique)"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    await ctx.garantir("utilisateurs", {"mail_connexion": "TEXT"})
    await ctx.ddl(["CREATE UNIQUE INDEX IF NOT EXISTS uq_utilisateurs_mail_connexion ON utilisateurs (mail_connexion)"])
