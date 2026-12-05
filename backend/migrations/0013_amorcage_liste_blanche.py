"""
Garde anti-SSRF (étape 2 du plan cohérence/sécurité) : on inscrit UNE fois, dans la liste blanche, les
hôtes du LAN déjà configurés (boîtes, DAV, iCal, wiki) pour que le déploiement ne casse rien.
`reseau_amorcage.amorcer` pose lui-même son drapeau en base : l'appel reste sûr s'il est rejoué.
Tous moteurs (la table `config` existe aussi sous SQLite).
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0013_amorcage_liste_blanche"
DESCRIPTION = "Amorçage de la liste blanche réseau depuis la configuration existante"
POSTGRES_SEULEMENT = False


async def appliquer(ctx: "Contexte") -> None:
    from services import reseau_amorcage

    async with ctx.fabrique() as db:
        await reseau_amorcage.amorcer(db)
