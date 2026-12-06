"""
Objets que seul `scripts/init-db.sql` créait (étape 14 bis) : de quoi réduire ce script aux extensions.

Une base neuve, construite par `create_all` + migrations SANS `init-db.sql`, n'avait PAS :
  - les index `idx_documents_nom_trgm` et `idx_meta_tags` : ils sont créés CONCURRENTLY par le worker
    (`database.INDEX_LOURDS`), jamais au démarrage ;
  - la fonction `update_updated_at()` et les déclencheurs `documents_updated_at` / `templates_updated_at`
    (ils couvrent les UPDATE en SQL direct, que l'`onupdate` de l'ORM ne voit pas) ;
  - les CHECK `metadonnees_ia_niveau_confidentialite_check` et `prompts_presets_categorie_check`.

Tout est créé seulement s'il MANQUE (lecture du catalogue d'abord) : sur une base issue d'`init-db.sql`
(la prod) cette migration ne fait aucun DDL. Les CHECK sont posés `NOT VALID` (verrou bref) puis validés
à part (`VALIDATE CONSTRAINT`, qui ne bloque pas les écritures) : une base neuve finit `convalidated = true`.

Écarts de schéma VOLONTAIREMENT non repris (sans effet : l'ORM fournit toujours les valeurs) : types
`text` d'init-db contre `varchar(n)` des modèles, valeurs par défaut serveur (`gen_random_uuid()`, `now()`,
`'pending'`…) et colonnes nullables d'init-db contre NOT NULL des modèles, extension `uuid-ossp` (aucun
code n'appelle `uuid_generate_*`).
"""
from typing import TYPE_CHECKING

from sqlalchemy import text

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0015_amorce_init_db"
DESCRIPTION = "Déclencheurs updated_at et CHECK que seul init-db.sql créait"
POSTGRES_SEULEMENT = True

FN_UPDATED_AT = """
    CREATE OR REPLACE FUNCTION update_updated_at() RETURNS trigger AS $$
    BEGIN
        NEW.updated_at = NOW();
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
"""

# (déclencheur, table)
DECLENCHEURS = (("documents_updated_at", "documents"), ("templates_updated_at", "templates"))

# (table, contrainte, définition)
CHECKS = (
    ("metadonnees_ia", "metadonnees_ia_niveau_confidentialite_check",
     "CHECK (niveau_confidentialite IN ('normal', 'confidentiel', 'restreint'))"),
    ("prompts_presets", "prompts_presets_categorie_check",
     "CHECK (categorie IN ('rapport', 'classement', 'extraction', 'analyse'))"),
)


async def appliquer(ctx: "Contexte") -> None:
    async with ctx.moteur.connect() as conn:
        fonction = bool((await conn.execute(text(
            "SELECT 1 FROM pg_proc WHERE proname = 'update_updated_at' "
            "AND pronamespace = current_schema()::regnamespace"))).scalar())
        # Déclencheurs et contraintes cherchés sur LEUR table (un même nom peut exister ailleurs).
        declencheurs = {(table, nom) for nom, table in DECLENCHEURS if (await conn.execute(text(
            "SELECT 1 FROM pg_trigger WHERE tgname = :n AND NOT tgisinternal AND tgrelid = to_regclass(:t)"),
            {"n": nom, "t": table})).scalar()}
        contraintes: dict[tuple[str, str], bool] = {}   # (table, nom) -> validée ? ; absentes : non listées
        for table, nom, _ in CHECKS:
            ligne = (await conn.execute(text(
                "SELECT convalidated FROM pg_constraint WHERE conname = :n AND conrelid = to_regclass(:t)"),
                {"n": nom, "t": table})).first()
            if ligne is not None:
                contraintes[(table, nom)] = bool(ligne[0])

    if not fonction:
        await ctx.ddl([FN_UPDATED_AT])
    await ctx.ddl([
        f"CREATE TRIGGER {nom} BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION update_updated_at()"
        for nom, table in DECLENCHEURS if (table, nom) not in declencheurs])
    # Posée NOT VALID (verrou bref, aucun parcours), puis validée à part : la validation ne bloque pas les
    # écritures. Une contrainte restée NOT VALID (validation reportée) est revalidée au démarrage suivant.
    await ctx.ddl([
        f"ALTER TABLE {table} ADD CONSTRAINT {nom} {definition} NOT VALID"
        for table, nom, definition in CHECKS if (table, nom) not in contraintes])
    await ctx.ddl([
        f"ALTER TABLE {table} VALIDATE CONSTRAINT {nom}"
        for table, nom, _ in CHECKS if not contraintes.get((table, nom), False)],
        timeout="10s")
