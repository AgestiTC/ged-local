"""
Colonnes ajoutées à chaud : boîtes mail (OAuth, relève incrémentale, signature), messages (suivi),
comptes DAV (contacts) et agenda (jalons publiés, participants).
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0004_colonnes_mails_dav_agenda"
DESCRIPTION = "Colonnes mail_comptes, mail_messages, dav_comptes, agenda_sources, agenda_evenements"
POSTGRES_SEULEMENT = True

DDL = (
    # Boîtes Microsoft en OAuth (v1.233.0, étape 13 bis) : `mail_comptes` existe depuis la v1.232.0.
    "ALTER TABLE mail_comptes ADD COLUMN IF NOT EXISTS auth TEXT NOT NULL DEFAULT 'mot_de_passe'",
    "ALTER TABLE mail_comptes ADD COLUMN IF NOT EXISTS oauth_refresh_chiffre TEXT",
    # Relève incrémentale (v1.234.0, étape 14).
    "ALTER TABLE mail_comptes ADD COLUMN IF NOT EXISTS derniere_releve TIMESTAMPTZ",
    "ALTER TABLE mail_comptes ADD COLUMN IF NOT EXISTS uidvalidity BIGINT",
    "ALTER TABLE mail_comptes ADD COLUMN IF NOT EXISTS dernier_uid INTEGER",
    # Signature de la boîte, ajoutée aux réponses (étapes 16/18, v1.262.0).
    "ALTER TABLE mail_comptes ADD COLUMN IF NOT EXISTS signature TEXT",
    # Écran « Mes mails » (v1.237.0, D2) : suivi par message (statut, par qui, quand).
    "ALTER TABLE mail_messages ADD COLUMN IF NOT EXISTS statut TEXT",
    "ALTER TABLE mail_messages ADD COLUMN IF NOT EXISTS statut_par UUID REFERENCES utilisateurs(id) ON DELETE SET NULL",
    "ALTER TABLE mail_messages ADD COLUMN IF NOT EXISTS statut_le TIMESTAMPTZ",
    # Contacts (v1.244.0, D4) : état de la synchro des carnets, par compte DAV.
    "ALTER TABLE dav_comptes ADD COLUMN IF NOT EXISTS contacts_synchro_le TIMESTAMPTZ",
    # Agenda (D5b) : dossiers dont les jalons sont publiés dans l'agenda Matothèque.
    "ALTER TABLE agenda_sources ADD COLUMN IF NOT EXISTS jalons_dossiers JSONB NOT NULL DEFAULT '[]'::jsonb",
    # Agenda (D5) : participants des rendez-vous, reliés aux contacts par e-mail.
    "ALTER TABLE agenda_evenements ADD COLUMN IF NOT EXISTS participants JSONB",
    "ALTER TABLE dav_comptes ADD COLUMN IF NOT EXISTS contacts_erreur TEXT",
)


async def appliquer(ctx: "Contexte") -> None:
    """Une transaction par instruction : le report de l'une n'empêche pas les autres."""
    await ctx.ddl_unitaires(list(DDL))
