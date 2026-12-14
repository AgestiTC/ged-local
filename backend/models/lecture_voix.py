"""Lecture à voix haute des réponses de l'IA : le choix de CHAQUE personne (appareil, voix) — 14/12/2026."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class LectureVoix(Base):
    __tablename__ = "lecture_voix"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), primary_key=True)
    cible: Mapped[str] = mapped_column(Text, nullable=False)          # assist_satellite.* ou media_player.*
    nom: Mapped[str] = mapped_column(Text, nullable=False)            # nom affiché par Home Assistant
    tts: Mapped[str | None] = mapped_column(Text)                     # tts.* (enceinte seulement)
    # La personne affirme que la voix est installée chez elle : Home Assistant ne le dit pas lui-même.
    voix_locale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())
