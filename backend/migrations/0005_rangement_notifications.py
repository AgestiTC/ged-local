"""
Rangement et cloche : journal des déplacements (origine, dossier, annulation, `document_id` nullable et
clé étrangère `ON DELETE SET NULL`), notifications par personne ou par rôle (+ 2 index), propositions du plan.
"""
from typing import TYPE_CHECKING

from sqlalchemy import text

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0005_rangement_notifications"
DESCRIPTION = "Colonnes reorg_moves, notifications, plan_propositions (+ index, clé étrangère)"
POSTGRES_SEULEMENT = True

DDL = (
    # Journal des déplacements commun (plan rangement + mails, décision n° 3) : d'où vient
    # le déplacement, s'il porte sur un dossier, et qui l'a annulé quand. `reorg_moves`
    # existe depuis la v1.8 : `create_all` n'y ajoute rien.
    "ALTER TABLE reorg_moves ADD COLUMN IF NOT EXISTS origine TEXT NOT NULL DEFAULT 'ged_reorg'",
    "ALTER TABLE reorg_moves ADD COLUMN IF NOT EXISTS est_dossier BOOLEAN NOT NULL DEFAULT false",
    "ALTER TABLE reorg_moves ADD COLUMN IF NOT EXISTS annule_le TIMESTAMPTZ",
    "ALTER TABLE reorg_moves ADD COLUMN IF NOT EXISTS annule_par TEXT",
    # Étape 10 (rangement) : un déplacement du Rangement n'a pas forcément de fiche GED, et supprimer
    # une fiche ne doit plus effacer la trace de ses déplacements (décision d'architecture n° 3).
    "ALTER TABLE reorg_moves ALTER COLUMN document_id DROP NOT NULL",
    "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'reorg_moves_document_id_fkey' "
    "AND confdeltype <> 'n') THEN ALTER TABLE reorg_moves DROP CONSTRAINT reorg_moves_document_id_fkey; "
    "ALTER TABLE reorg_moves ADD CONSTRAINT reorg_moves_document_id_fkey FOREIGN KEY (document_id) "
    "REFERENCES documents(id) ON DELETE SET NULL; END IF; END $$",
    # Étape 11 (rangement) — cloche par personne ou par rôle, dédoublonnée, heures de silence
    # (décision d'architecture n° 4). `notifications` existe depuis le 11/10 : rien par create_all.
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS utilisateur_id UUID "
    "REFERENCES utilisateurs(id) ON DELETE CASCADE",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS pour_role TEXT",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS cle TEXT",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS lien TEXT",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS visible_le TIMESTAMPTZ",
    "CREATE INDEX IF NOT EXISTS idx_notifications_utilisateur ON notifications (utilisateur_id)",
    # Une seule notification NON LUE par (destinataire, clé) : la suivante la remplace.
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_notifications_cle_non_lue ON notifications "
    "(COALESCE(utilisateur_id::text, ''), cle) WHERE NOT lu AND cle IS NOT NULL",
    # Un élément hors plan n'est signalé qu'une fois (la table date de l'étape 9).
    "ALTER TABLE plan_propositions ADD COLUMN IF NOT EXISTS signale_le TIMESTAMPTZ",
    # Règle des séries (15/11/2026) : un pack d'épisodes est vidé dans `Titre/S01`.
    "ALTER TABLE plan_propositions ADD COLUMN IF NOT EXISTS contenu BOOLEAN NOT NULL DEFAULT false",
    # Titre des épisodes (15/11/2026) : renommer sur place, d'après Plex.
    "ALTER TABLE plan_propositions ADD COLUMN IF NOT EXISTS nouveau_nom TEXT",
    # Aperçu du futur nom des épisodes (24/11/2026).
    "ALTER TABLE plan_propositions ADD COLUMN IF NOT EXISTS noms_prevus JSONB",
)

ALTER_DOCUMENT_ID_NULLABLE = "ALTER TABLE reorg_moves ALTER COLUMN document_id DROP NOT NULL"


async def _document_id_deja_nullable(ctx) -> bool:
    """`DROP NOT NULL` prend un verrou exclusif MÊME quand la colonne l'est déjà : on lit le catalogue avant."""
    try:
        async with ctx.moteur.connect() as conn:
            nullable = (await conn.execute(text(
                "SELECT is_nullable FROM information_schema.columns WHERE table_schema = current_schema() "
                "AND table_name = 'reorg_moves' AND column_name = 'document_id'"))).scalar()
    except Exception:  # noqa: BLE001 — catalogue illisible : on rejoue (idempotent)
        return False
    return nullable == "YES"


async def appliquer(ctx: "Contexte") -> None:
    """Une transaction par instruction : le report de l'une n'empêche pas les autres."""
    sqls = list(DDL)
    if await _document_id_deja_nullable(ctx):
        sqls.remove(ALTER_DOCUMENT_ID_NULLABLE)
    await ctx.ddl_unitaires(sqls)
