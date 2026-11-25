"""
Contacts — copie locale des carnets CardDAV — plan mails/agenda, D4 (25/11/2026)
================================================================================
La SOURCE est le serveur DAV (Synology Contacts) : c'est lui que voient Android (DAVx⁵) et les autres
clients. `contacts_cache` n'est qu'une copie pour chercher vite, dédoublonner et relier (expéditeurs
des mails, intervenants…). Elle est reconstruite par la synchro ; `vcard` garde la fiche brute pour
qu'une modification faite ici préserve tout ce que Matothèque ne gère pas (photo, champs Android).
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from models.document import Base


class ContactCache(Base):
    __tablename__ = "contacts_cache"
    __table_args__ = (
        UniqueConstraint("dav_compte_id", "href", name="uq_contact_href"),
        Index("ix_contacts_utilisateur_nom", "utilisateur_id", "nom_affiche"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False)
    dav_compte_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dav_comptes.id", ondelete="CASCADE"), nullable=False)
    carnet_url: Mapped[str] = mapped_column(Text, nullable=False)
    carnet_nom: Mapped[str | None] = mapped_column(Text)
    href: Mapped[str] = mapped_column(Text, nullable=False)
    etag: Mapped[str | None] = mapped_column(Text)
    uid: Mapped[str | None] = mapped_column(Text)
    nom_affiche: Mapped[str] = mapped_column(Text, nullable=False)
    nom: Mapped[str | None] = mapped_column(Text)
    prenom: Mapped[str | None] = mapped_column(Text)
    organisation: Mapped[str | None] = mapped_column(Text)
    emails: Mapped[list | None] = mapped_column(JSONB)
    telephones: Mapped[list | None] = mapped_column(JSONB)
    adresses: Mapped[list | None] = mapped_column(JSONB)
    # Texte à plat pour chercher (« a@x b@y 0600000000 ») : portable, sans opérateur JSONB.
    recherche: Mapped[str | None] = mapped_column(Text)
    anniversaire: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    vcard: Mapped[str] = mapped_column(Text, nullable=False)
    synchro_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
