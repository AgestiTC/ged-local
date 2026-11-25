"""
Comptes CalDAV / CardDAV d'un utilisateur — plan mails/agenda/contacts, étape D1 (25/11/2026)
============================================================================================
La base commune de l'agenda, des tâches et des contacts est le **Synology** de la maison
(Synology Calendar : CalDAV ; Synology Contacts : CardDAV — décision D0). Matothèque parle le
STANDARD, pas une API Synology : un autre serveur (Radicale, Nextcloud) se branche pareil.

Un compte appartient à UN utilisateur (ses identifiants DSM) : comme les boîtes mail, un agenda
est personnel. Le mot de passe est chiffré (Fernet, `services/crypto`) et jamais rendu par l'API.
`collections` garde la dernière découverte (agendas, listes de tâches, carnets d'adresses).
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class DavCompte(Base):
    __tablename__ = "dav_comptes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    libelle: Mapped[str] = mapped_column(Text, nullable=False)
    # Deux adresses : Synology sert l'agenda et les contacts sur deux chemins (/caldav/, /carddav/).
    url_caldav: Mapped[str | None] = mapped_column(Text)
    url_carddav: Mapped[str | None] = mapped_column(Text)
    identifiant: Mapped[str] = mapped_column(Text, nullable=False)
    secret_chiffre: Mapped[str | None] = mapped_column(Text)
    # Certificat auto-signé d'un NAS sur le réseau local : vérification désactivable, compte par compte.
    tls_verifier: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    collections: Mapped[list | None] = mapped_column(JSONB)
    verifie_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erreur: Mapped[str | None] = mapped_column(Text)
    # Synchro des carnets → contacts_cache (D4) : dernière passe et motif du dernier échec.
    contacts_synchro_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contacts_erreur: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
