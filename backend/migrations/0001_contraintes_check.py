"""
Contraintes CHECK des tables `documents`, `templates` et `jobs`.

On ne les recrée QUE si leur définition en base diffère (audit du 28/09/2026, M4) : avant, DROP + ADD à
chaque démarrage, par chacun des 3 process ; l'ADD revalide toute la table sous verrou exclusif, même quand
la contrainte est identique. Le catalogue est lu avant d'agir (`ctx.check_conforme`).
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0001_contraintes_check"
DESCRIPTION = "CHECK documents (statut, source), templates (type), jobs (statut)"
POSTGRES_SEULEMENT = True

STATUTS_DOC = ("pending", "extracted", "enriched", "error", "catalogued", "absent")
SOURCES_DOC = ("watch", "upload", "drag_drop", "connector", "wiki", "smb", "synology", "scan", "mail")
STATUTS_JOB = ("pending", "running", "completed", "failed", "cancelled")
TYPES_TEMPLATE = ("docx", "pdf", "xlsx")


def _en_sql(valeurs) -> str:
    return ",".join(f"'{v}'" for v in valeurs)   # constantes internes


async def appliquer(ctx: "Contexte") -> None:
    echecs = []

    async def refaire(table: str, nom: str, valeurs, sqls: list[str]) -> None:
        if await ctx.check_conforme(table, nom, valeurs):
            return
        try:
            await ctx.ddl(sqls)
        except Exception as e:  # noqa: BLE001 — on tente les autres, on reporte à la fin
            echecs.append(e)

    # Statuts 'catalogued'/'absent' autorisés (bases créées via init-db.sql).
    await refaire("documents", "documents_statut_check", STATUTS_DOC, [
        "ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_statut_check",
        f"ALTER TABLE documents ADD CONSTRAINT documents_statut_check "
        f"CHECK (statut IN ({_en_sql(STATUTS_DOC)}))",
    ])
    # Origines 'scan' (module Scan → GED) et 'mail' (pièce jointe rangée, M5) : init-db.sql portait un CHECK fermé.
    await refaire("documents", "documents_source_check", SOURCES_DOC, [
        "ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_source_check",
        f"ALTER TABLE documents ADD CONSTRAINT documents_source_check "
        f"CHECK (source IN ({_en_sql(SOURCES_DOC)}))",
    ])
    # Modèles Excel (.xlsx, dont les grilles d'analyse) : le CHECK d'init-db.sql n'acceptait que
    # docx/pdf — tout envoi de modèle Excel finissait en 500 (constaté le 01/10/2026).
    await refaire("templates", "templates_type_check", TYPES_TEMPLATE, [
        "ALTER TABLE templates DROP CONSTRAINT IF EXISTS templates_type_check",
        f"ALTER TABLE templates ADD CONSTRAINT templates_type_check "
        f"CHECK (type IN ({_en_sql(TYPES_TEMPLATE)}))",
    ])
    # Jobs : types applicatifs (retrait du CHECK type), statut 'cancelled'.
    await refaire("jobs", "jobs_statut_check", STATUTS_JOB, [
        "ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_type_check",
        "ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_statut_check",
        f"ALTER TABLE jobs ADD CONSTRAINT jobs_statut_check "
        f"CHECK (statut IN ({_en_sql(STATUTS_JOB)}))",
    ])
    if echecs:
        raise echecs[0]
