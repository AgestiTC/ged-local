"""
Colonnes ajoutées à chaud : jalons (rendez-vous pris, personne concernée), dossiers thématiques
(hiérarchie, modules), intervenants de l'emploi à domicile (portrait, identité chiffrée, disponibilités).
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0003_colonnes_dossiers_jalons_nounou"
DESCRIPTION = "Colonnes jalons, dossiers_thematiques, emploi_domicile_intervenants"
POSTGRES_SEULEMENT = True

DDL = (
    # Rendez-vous PRIS dans un rétroplanning : une date fixée, et son créneau. Sans ces
    # colonnes ici, un déploiement casse le planning — `jalons` existe déjà, donc
    # `create_all` ne la retouche pas.
    "ALTER TABLE jalons ADD COLUMN IF NOT EXISTS date_reelle DATE",
    "ALTER TABLE jalons ADD COLUMN IF NOT EXISTS heure_debut TEXT",
    "ALTER TABLE jalons ADD COLUMN IF NOT EXISTS heure_fin TEXT",
    # Personne concernée par un jalon (vide = le foyer) — briefing vocal, 29/11/2026.
    "ALTER TABLE jalons ADD COLUMN IF NOT EXISTS concerne TEXT",
    # Hiérarchie des dossiers thématiques (« MON BÉBÉ » → sous-dossiers par tranche d'âge).
    "ALTER TABLE dossiers_thematiques ADD COLUMN IF NOT EXISTS parent_id UUID "
    "REFERENCES dossiers_thematiques(id) ON DELETE CASCADE",
    "ALTER TABLE dossiers_thematiques ADD COLUMN IF NOT EXISTS position INTEGER NOT NULL DEFAULT 0",
    # Capacités du dossier (onglets supplémentaires) : {"emploi-domicile": {"profil": …}}.
    "ALTER TABLE dossiers_thematiques ADD COLUMN IF NOT EXISTS modules JSONB NOT NULL DEFAULT '{}'::jsonb",
    # Portrait d'un intervenant (v1.97.0). ⚠️ La table existait déjà depuis la v1.93.0, et
    # `create_all` ne fait que CREATE TABLE : sans ces deux lignes, le SELECT réclamait une
    # colonne absente et l'onglet « Visites » restait bloqué sur « Chargement… ».
    "ALTER TABLE emploi_domicile_intervenants ADD COLUMN IF NOT EXISTS photo TEXT",
    "ALTER TABLE emploi_domicile_intervenants ADD COLUMN IF NOT EXISTS photo_accord "
    "BOOLEAN NOT NULL DEFAULT false",
    # Identité administrative CHIFFRÉE (v1.105.0) : n° de sécurité sociale et IBAN.
    # Même raison qu'au-dessus — la table est antérieure, `create_all` n'ajoute rien.
    "ALTER TABLE emploi_domicile_intervenants ADD COLUMN IF NOT EXISTS numero_secu_chiffre TEXT",
    "ALTER TABLE emploi_domicile_intervenants ADD COLUMN IF NOT EXISTS iban_chiffre TEXT",
    # Date de disponibilité (v1.106.0), distincte du texte libre `disponibilite` qui dit
    # les JOURS et les horaires. Même raison qu'au-dessus : la table est antérieure.
    "ALTER TABLE emploi_domicile_intervenants ADD COLUMN IF NOT EXISTS disponible_le DATE",
    # Disponibilités structurées (v1.229.0) : places en trois états, grille d'horaires,
    # vacances scolaires. Même raison : la table est antérieure.
    "ALTER TABLE emploi_domicile_intervenants ADD COLUMN IF NOT EXISTS place_dispo TEXT",
    "ALTER TABLE emploi_domicile_intervenants ADD COLUMN IF NOT EXISTS horaires JSONB",
    "ALTER TABLE emploi_domicile_intervenants ADD COLUMN IF NOT EXISTS vacances_scolaires TEXT",
)


async def appliquer(ctx: "Contexte") -> None:
    """Une transaction par instruction : le report de l'une n'empêche pas les autres."""
    await ctx.ddl_unitaires(list(DDL))
