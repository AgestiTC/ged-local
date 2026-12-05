"""
Colonnes ajoutées à chaud aux tables antérieures : sources (synchro, usage), jobs (annulation,
reprises, progression), audit, embeddings (Matryoshka), ressources, documents, SSO, modèles IA, versions,
dossiers surveillés. `create_all` ne fait que CREATE TABLE : c'est ici que ces colonnes se rattrapent.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0002_colonnes_sources_jobs_ged"
DESCRIPTION = "Colonnes sources, jobs, audit, embeddings, ressources, documents, model_meta, versions"
POSTGRES_SEULEMENT = True

DDL = (
    "ALTER TABLE sources ADD COLUMN IF NOT EXISTS sync_intervalle_minutes INTEGER",
    "ALTER TABLE sources ADD COLUMN IF NOT EXISTS dernier_sync TIMESTAMPTZ",
    "ALTER TABLE sources ADD COLUMN IF NOT EXISTS dernier_sync_recap JSONB",
    "ALTER TABLE sources ADD COLUMN IF NOT EXISTS sync_dossiers JSONB",
    # Usage d'une source (14/11/2026) : `rangement` = jamais utilisée par la GED (models/source.py).
    "ALTER TABLE sources ADD COLUMN IF NOT EXISTS usage TEXT NOT NULL DEFAULT 'ged'",
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS annulation_demandee BOOLEAN DEFAULT false",
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS reprises INTEGER DEFAULT 0",
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS priorite_forcee BOOLEAN DEFAULT false",
    # Qui a fait l'action (authentification, étape 5) : identifiant SSO ou « jeton:<nom> ».
    "ALTER TABLE audit_events ADD COLUMN IF NOT EXISTS auteur TEXT",
    "ALTER TABLE embeddings ADD COLUMN IF NOT EXISTS embedding_small halfvec(1024)",
    "ALTER TABLE ressources ADD COLUMN IF NOT EXISTS contenu TEXT",
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS antivirus TEXT",
    # IP source d'une tentative de connexion SSO (limite par IP, étape 2 du plan cohérence/sécurité).
    "ALTER TABLE oidc_tentatives ADD COLUMN IF NOT EXISTS ip TEXT NOT NULL DEFAULT ''",
    "CREATE INDEX IF NOT EXISTS idx_oidc_tentatives_ip_creee ON oidc_tentatives (ip, creee)",
    # Année de revenus confirmée à la main (Administration → Aide à la déclaration) : la
    # date du fichier ne dit pas quand la dépense a eu lieu.
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS annee_fiscale INTEGER",
    # Évaluation du tableau comparatif des modèles IA, recalculée depuis les faits
    # (Paramètres → « Mettre à jour le tableau ») et conservée entre deux affichages.
    "ALTER TABLE model_meta ADD COLUMN IF NOT EXISTS evaluation JSONB",
    "ALTER TABLE model_meta ADD COLUMN IF NOT EXISTS evaluee_le TIMESTAMPTZ",
    "ALTER TABLE ressources ADD COLUMN IF NOT EXISTS resume_ia TEXT",
    "ALTER TABLE ressources ADD COLUMN IF NOT EXISTS flux_url TEXT",
    # Doc des applications (plan-reception-doc-applications, étape 3) : version de l'en-tête.
    "ALTER TABLE versions ADD COLUMN IF NOT EXISTS libelle TEXT",
    # Dossier surveillé devenu inaccessible : la raison, visible dans Paramètres (audit
    # du 28/09/2026) — `dossiers_surveilles` existe déjà, `create_all` n'ajoute rien.
    "ALTER TABLE dossiers_surveilles ADD COLUMN IF NOT EXISTS dernier_scan_erreur TEXT",
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS progress INTEGER DEFAULT 0",
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS progress_message TEXT",
)


async def appliquer(ctx: "Contexte") -> None:
    """Une transaction par instruction : le report de l'une n'empêche pas les autres."""
    await ctx.ddl_unitaires(list(DDL))
