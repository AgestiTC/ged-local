"""
Full-text sur les MÉTADONNÉES IA : une image sans texte extrait n'a « Fanny Jovignot » que dans son
résumé/tags/entités → invisible si l'on ne cherche que `documents.tsv` (texte+nom). Colonne tsvector
`metadonnees_ia.tsv` (résumé + tags + mots-clés + catégorie + ENTITÉS IA : personnes/organisations/lieux/
dates), cherchée EN PLUS.

Une colonne GÉNÉRÉE ne peut pas aplatir le JSONB des entités (conversion jsonb→text non immutable → PG
refuse). On maintient donc `tsv` par un TRIGGER (aucune contrainte d'immutabilité), qui inclut les VALEURS
des entités. Des entités qui ne sont pas un objet (JSON `null`, tableau : 12 fiches anciennes en prod)
comptent pour vides : sinon `jsonb_each` refusait TOUTE mise à jour de ces fiches (relevé par la fusion
home → homes sur copie de prod, 04/12/2026).

⚠️ La fonction `metadonnees_ia_maj_tsv` n'est PLUS rejouée à chaque démarrage : toute modification future
de son corps = une NOUVELLE migration (`CREATE OR REPLACE FUNCTION`), pas une retouche de celle-ci.

Pas de verrou d'avis interne : le verrou global du lanceur (`pg_advisory_lock(461203880)`) sérialise déjà
les processus (l'ancien 771038 entrait en collision avec le verrou des requêtes du worker).
"""
from typing import TYPE_CHECKING

import time

from sqlalchemy import text

from logger import get_logger
from migrations import MigrationReportee

log = get_logger(__name__)

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0011_metadonnees_ia_tsv"
DESCRIPTION = "metadonnees_ia.tsv : fonction, déclencheur, index GIN, remplissage par lots"
POSTGRES_SEULEMENT = True

LOT = 3000
BUDGET_REMPLISSAGE_S = 30.0   # le remplissage tourne sous le verrou global : on le borne, il reprend ensuite

FN_TSV = """
    CREATE OR REPLACE FUNCTION metadonnees_ia_maj_tsv() RETURNS trigger AS $$
    BEGIN
      NEW.tsv := to_tsvector('french',
        coalesce(NEW.resume,'') || ' ' ||
        coalesce(array_to_string(NEW.tags,' '),'') || ' ' ||
        coalesce(array_to_string(NEW.mots_cles,' '),'') || ' ' ||
        coalesce(NEW.categorie,'') || ' ' || coalesce(NEW.sous_categorie,'') || ' ' ||
        coalesce((
          SELECT string_agg(elem, ' ')
          FROM jsonb_each(CASE WHEN jsonb_typeof(NEW.entites)='object'
                               THEN NEW.entites ELSE '{}'::jsonb END) AS kv(k, val)
          CROSS JOIN LATERAL jsonb_array_elements_text(
            CASE WHEN jsonb_typeof(val)='array' THEN val ELSE '[]'::jsonb END) AS elem
        ), ''));
      RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
"""


async def appliquer(ctx: "Contexte") -> None:
    try:
        async with ctx.moteur.begin() as conn:
            await conn.execute(text(FN_TSV))   # fonction idempotente (sûre en concurrence)

        # DDL SEUL (colonne + trigger + index vide) dans une transaction COURTE qui COMMITTE tout de
        # suite → `m.tsv` existe immédiatement, la recherche ne plante plus. ⚠️ Le backfill des 66 k
        # lignes est SÉPARÉ (ci-dessous) : le mettre ici (UPDATE massif) rendait la transaction longue
        # et fragile — un redéploiement pendant le backfill la ROLLBACKAIT → colonne jamais créée
        # (« column m.tsv does not exist » en prod, 05/08).
        async with ctx.moteur.begin() as conn:
            await conn.execute(text("SET LOCAL lock_timeout = '4s'"))
            existe = (await conn.execute(text(
                "SELECT 1 FROM pg_trigger WHERE tgname='trg_meta_tsv' "
                "AND tgrelid='metadonnees_ia'::regclass"))).scalar()
            if not existe:
                await conn.execute(text("ALTER TABLE metadonnees_ia DROP COLUMN IF EXISTS tsv"))
                await conn.execute(text("ALTER TABLE metadonnees_ia ADD COLUMN tsv tsvector"))
                await conn.execute(text(
                    "CREATE TRIGGER trg_meta_tsv BEFORE INSERT OR UPDATE ON metadonnees_ia "
                    "FOR EACH ROW EXECUTE FUNCTION metadonnees_ia_maj_tsv()"))
                await conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_meta_tsv ON metadonnees_ia USING gin(tsv)"))
                log.info("metadonnees_ia.tsv (colonne + trigger + index) créé")

        # BACKFILL par LOTS (résumable + idempotent) : ne traite que les lignes `tsv IS NULL`, par
        # paquets committés séparément. `FOR UPDATE SKIP LOCKED` → plusieurs workers peuvent aider sans
        # se marcher dessus. Le trigger recalcule `tsv` (SET tsv=NULL → BEFORE trigger le remplit).
        # Interruptible : au prochain démarrage on reprend là où on s'était arrêté.
        total = 0
        debut = time.monotonic()
        while True:
            if time.monotonic() - debut >= BUDGET_REMPLISSAGE_S:
                async with ctx.moteur.connect() as conn:
                    reste = (await conn.execute(text("SELECT 1 FROM metadonnees_ia WHERE tsv IS NULL LIMIT 1"))).scalar()
                if reste:
                    log.warning("Remplissage tsv incomplet, reprise au prochain démarrage", lignes_faites=total)
                    raise MigrationReportee("remplissage tsv incomplet (budget de temps atteint)")
                break
            async with ctx.moteur.begin() as conn:
                res = await conn.execute(text("""
                    WITH lot AS (
                        SELECT ctid FROM metadonnees_ia WHERE tsv IS NULL
                        LIMIT :lot FOR UPDATE SKIP LOCKED
                    )
                    UPDATE metadonnees_ia m SET tsv = NULL FROM lot WHERE m.ctid = lot.ctid
                """), {"lot": LOT})
            n = res.rowcount or 0
            total += n
            if n < LOT:
                break
        if total:
            log.info("Backfill metadonnees_ia.tsv terminé", lignes=total)
            # ANALYZE seulement si le backfill a réellement traité des lignes (sinon inutile) — sous
            # `lock_timeout` pour ne jamais bloquer si un autre ANALYZE/VACUUM tourne.
            async with ctx.moteur.begin() as conn:
                await conn.execute(text("SET LOCAL lock_timeout = '4s'"))
                await conn.execute(text("ANALYZE metadonnees_ia"))
    except MigrationReportee:
        raise
    except Exception as e:  # noqa: BLE001 — reprise au prochain démarrage (le remplissage est résumable)
        raise MigrationReportee(f"full-text métadonnées (meta.tsv, trigger) : {str(e) or type(e).__name__}") from e
