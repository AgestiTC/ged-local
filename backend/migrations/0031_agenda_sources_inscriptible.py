"""
Choisir l'agenda où poser un rendez-vous (25/12/2026) : un agenda CalDAV autre que l'agenda Matothèque
peut être ouvert aux rendez-vous créés ici. Éteint par défaut : rien ne devient modifiable tout seul.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0031_agenda_sources_inscriptible"
DESCRIPTION = "agenda_sources.inscriptible : agenda CalDAV ouvert aux rendez-vous créés dans Matothèque"
POSTGRES_SEULEMENT = True

DDL = (
    "ALTER TABLE agenda_sources ADD COLUMN IF NOT EXISTS inscriptible BOOLEAN NOT NULL DEFAULT false",
)


async def appliquer(ctx: "Contexte") -> None:
    await ctx.ddl_unitaires(list(DDL))
