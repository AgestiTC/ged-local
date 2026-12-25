"""
Agenda unique — sources et copie locale des rendez-vous — plan mails/agenda, D5 (26/11/2026)
============================================================================================
Une SOURCE = un agenda à afficher : un agenda CalDAV d'un compte DAV (Synology Calendar), ou un
abonnement iCal par adresse (agenda Gmail « adresse secrète au format iCal », Outlook publié…).
Les sources sont relues (LECTURE seule, décision D-4) ; UNE source CalDAV par utilisateur peut être
l'« agenda Matothèque », où s'écrivent les rendez-vous créés ici (visibles sur Android).

`agenda_evenements` n'est qu'une copie des OCCURRENCES dans une fenêtre glissante (répétitions
dépliées) : reconstruite à chaque synchro de la source, effacée avec elle — jamais la source de vérité.
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class AgendaSource(Base):
    __tablename__ = "agenda_sources"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    type: Mapped[str] = mapped_column(Text, nullable=False)                 # caldav | ics
    libelle: Mapped[str] = mapped_column(Text, nullable=False)
    couleur: Mapped[str] = mapped_column(Text, nullable=False, default="#2563eb")
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # L'« agenda Matothèque » de l'utilisateur : là où s'écrivent les RDV créés ici (une seule par personne).
    ecriture: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # On peut AUSSI y poser des RDV depuis Matothèque, en le choisissant à la création (25/12/2026) : agenda
    # partagé du foyer, par exemple. Éteint par défaut : un agenda reste en lecture seule tant qu'on ne l'ouvre pas.
    inscriptible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    dav_compte_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dav_comptes.id", ondelete="CASCADE"))
    url: Mapped[str | None] = mapped_column(Text)                           # collection CalDAV (en clair)
    # Adresse iCal CHIFFRÉE : l'« adresse secrète » de Google donne accès à l'agenda à qui la connaît.
    url_chiffree: Mapped[str | None] = mapped_column(Text)
    # Agenda CalDAV RELU par son lien iCal (30/11/2026, PRO-MIS) : son serveur écrit vite mais met plus d'une
    # minute à répondre à une relecture CalDAV. L'écriture reste en CalDAV. Lien CHIFFRÉ, jamais rendu.
    url_lecture_chiffree: Mapped[str | None] = mapped_column(Text)
    # Lu « par liste » comme DAVx⁵ (PROPFIND puis calendar-multiget par paquets), sans filtre de dates côté
    # serveur (02/12/2026, PRO-MIS) : posé SEUL au premier dépassement de délai d'une relecture bornée.
    lecture_liste: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    intervalle_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    derniere_synchro: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erreur: Mapped[str | None] = mapped_column(Text)
    # Dossiers dont les jalons DATÉS sont publiés dans cet agenda (seulement l'agenda Matothèque, D5b).
    jalons_dossiers: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AgendaPublication(Base):
    """
    Un jalon de dossier publié par Matothèque dans un agenda CalDAV (D5b). Matothèque est la source de
    vérité de ces événements : nom de ressource fixe par jalon, réécrit quand le jalon change (empreinte),
    effacé quand il n'est plus à publier. Sans clé étrangère vers `jalons` : un jalon supprimé doit
    encore être retrouvé ici pour être effacé de l'agenda.
    """
    __tablename__ = "agenda_publications"
    __table_args__ = (UniqueConstraint("source_id", "jalon_id", name="uq_agenda_publication"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agenda_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    jalon_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    href: Mapped[str] = mapped_column(Text, nullable=False)
    etag: Mapped[str | None] = mapped_column(Text)
    empreinte: Mapped[str] = mapped_column(Text, nullable=False)    # SHA-256 du VCALENDAR, hors DTSTAMP
    publie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AgendaEvenement(Base):
    __tablename__ = "agenda_evenements"
    __table_args__ = (Index("ix_agenda_evenements_periode", "utilisateur_id", "debut"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agenda_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False)
    uid: Mapped[str | None] = mapped_column(Text)
    occurrence: Mapped[str | None] = mapped_column(Text)          # clé de l'occurrence d'un RDV répété
    href: Mapped[str | None] = mapped_column(Text)                # ressource CalDAV (modifier / supprimer)
    etag: Mapped[str | None] = mapped_column(Text)
    titre: Mapped[str] = mapped_column(Text, nullable=False)
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fin: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    journee: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recurrent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    lieu: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    # Organisateur + invités tels que l'agenda les porte : [{nom, email, organisateur, reponse}].
    # Reliés aux contacts À LA LECTURE (par e-mail) : un contact ajouté plus tard est reconnu sans resynchro.
    participants: Mapped[list | None] = mapped_column(JSONB)
