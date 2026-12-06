"""
Clés d'accès (passkeys) : colonnes ajoutées aux tables d'authentification existantes. Les tables nouvelles
(`cles_acces`, `webauthn_defis`) viennent de `create_all`.

- `sessions_auth.methode` : toutes les sessions d'avant viennent du SSO, d'où le défaut `sso` ;
- `utilisateurs.derniere_connexion_sso` : reprise de `derniere_connexion` (le SSO était la seule connexion),
  UNE fois, quand la colonne manquait. Jamais au rejeu : une date vidée (accès retiré au NAS) le reste.
L'ORM lit ces colonnes à CHAQUE requête authentifiée : elles sont garanties (nouveaux essais), pas tentées.
"""
from typing import TYPE_CHECKING

from sqlalchemy import text

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0016_cles_acces"
DESCRIPTION = "Clés d'accès : sessions_auth.methode, utilisateurs.derniere_connexion_sso"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    # Catalogue illisible : on ne sait pas si la colonne manquait, donc pas de reprise (une connexion SSO suffira).
    manquait = ctx.lisible and ("utilisateurs", "derniere_connexion_sso") not in ctx.colonnes
    await ctx.garantir("sessions_auth", {"methode": "TEXT NOT NULL DEFAULT 'sso'"})
    await ctx.garantir("utilisateurs", {"derniere_connexion_sso": "TIMESTAMPTZ"})
    if manquait:
        async with ctx.moteur.begin() as conn:
            await conn.execute(text("UPDATE utilisateurs SET derniere_connexion_sso = derniere_connexion "
                                    "WHERE derniere_connexion_sso IS NULL"))
