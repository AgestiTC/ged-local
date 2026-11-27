"""
Listes de tâches et copie locale des tâches — plan mails/agenda, D6 (27/11/2026)
================================================================================
Une LISTE = une collection CalDAV à VTODO d'un compte DAV (Synology Calendar : « liste de tâches »,
personnelle ou partagée comme « Maison »). Le serveur est la SOURCE DE VÉRITÉ : Home Assistant
(intégration CalDAV) et le téléphone (DAVx⁵) y lisent et y cochent les mêmes tâches.

`taches` n'est qu'une copie pour afficher, trier et alerter : reconstruite à chaque synchro de la
liste, effacée avec elle. Toute écriture part au serveur d'abord (avec l'ETag connu).
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class TacheListe(Base):
    __tablename__ = "taches_listes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    dav_compte_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dav_comptes.id", ondelete="CASCADE"), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)                  # collection CalDAV
    libelle: Mapped[str] = mapped_column(Text, nullable=False)
    couleur: Mapped[str] = mapped_column(Text, nullable=False, default="#2563eb")
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # La liste où tombe une tâche ajoutée sans liste précisée (une seule par personne).
    defaut: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    intervalle_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    derniere_synchro: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erreur: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Tache(Base):
    __tablename__ = "taches"
    __table_args__ = (Index("ix_taches_utilisateur_echeance", "utilisateur_id", "fait", "echeance"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    liste_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("taches_listes.id", ondelete="CASCADE"), nullable=False, index=True)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False)
    uid: Mapped[str | None] = mapped_column(Text)
    href: Mapped[str] = mapped_column(Text, nullable=False)                 # ressource CalDAV
    etag: Mapped[str | None] = mapped_column(Text)
    titre: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    echeance: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    echeance_journee: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    priorite: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # 0 aucune, 1 haute … 9 basse
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="NEEDS-ACTION")
    fait: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    termine_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recurrent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
