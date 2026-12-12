"""
Chacun les siennes (plan `docs/plan-acces-par-dossier.md`, étapes 4 et 5, 12/12/2026) : `proprietaire_id` sur ce
que les personnes produisent. NULL (tout l'existant) = administrateur. Garanties : l'ORM les lit à chaque
lecture, et les politiques RLS (`services/acces_base.py`) s'appuient dessus. Le bilan « idées d'évolution »,
jusque-là sans destinataire donc lisible de tous, devient réservé aux administrateurs.
"""
from typing import TYPE_CHECKING

from sqlalchemy import text

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0018_proprietaires"
DESCRIPTION = "proprietaire_id : tâches, rapports, présentations, regroupements, projets, corbeille, questions"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    from services.acces_base import TABLES_A_PROPRIETAIRE
    for table in TABLES_A_PROPRIETAIRE:
        await ctx.garantir(table, {"proprietaire_id": "UUID"})
        await ctx.ddl([f"CREATE INDEX IF NOT EXISTS ix_{table}_proprietaire_id ON {table} (proprietaire_id)"])
    async with ctx.moteur.begin() as conn:
        await conn.execute(text("UPDATE notifications SET pour_role = 'admin' "
                                "WHERE type = 'idees_evolution' AND pour_role IS NULL AND utilisateur_id IS NULL"))
