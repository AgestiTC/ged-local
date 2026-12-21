"""
Lieu et évènement dans la recherche (21/12/2026) : index sur les mots de `documents_infos`. L'expression doit rester celle
de `services.infos_ged.MOTS_SQL` (un test compare les deux).
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0027_infos_cherchables"
DESCRIPTION = "documents_infos : index sur le lieu, le pays, l'évènement et l'année connus"
POSTGRES_SEULEMENT = True

EXPRESSION = (
    "to_tsvector('french', replace(translate(lower("
    "CASE WHEN lieu_etat = 'posee' THEN coalesce(lieu_valeur, '') || ' ' || coalesce(lieu_pays, '') ELSE '' END || ' ' || "
    "CASE WHEN evenement_etat = 'posee' THEN coalesce(evenement_valeur, '') ELSE '' END || ' ' || "
    "CASE WHEN date_etat = 'posee' AND date_valeur IS NOT NULL "
    "THEN CAST(CAST(extract(year FROM date_valeur) AS integer) AS text) ELSE '' END"
    "), 'àâäáãåçéèêëíìîïñóòôöõúùûüýÿ-''’', 'aaaaaaceeeeiiiinooooouuuuyy   '), 'œ', 'oe'))"
)


async def appliquer(ctx: "Contexte") -> None:
    await ctx.ddl([f"CREATE INDEX IF NOT EXISTS idx_documents_infos_mots ON documents_infos USING gin ({EXPRESSION})"],
                  timeout="10s")
