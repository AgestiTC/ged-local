"""
Rappels vocaux de rendez-vous — réglages par personne — plan mails/agenda, D7 (27/11/2026)
==========================================================================================
Décision D-6 : « seulement quand le téléphone est à la maison » est décidé PAR HOME ASSISTANT
(condition `person.x = home` de son automatisation), jamais par Matothèque, qui ne connaît ni ne
suit la position de personne. Matothèque garde ici les CHOIX de la personne (quel agenda HA, quelle
personne, où annoncer, combien de minutes avant, plage silencieuse) pour : tester une annonce et
générer l'automatisation prête à coller dans HA.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class RappelVocal(Base):
    __tablename__ = "rappels_vocaux"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), primary_key=True)
    calendrier: Mapped[str | None] = mapped_column(Text)        # calendar.* (agenda CalDAV vu par HA)
    personne: Mapped[str | None] = mapped_column(Text)          # person.*
    # « satellite » : assist_satellite.announce (assistant vocal HA) ; « tts » : tts.speak sur une enceinte.
    mode: Mapped[str] = mapped_column(Text, nullable=False, default="satellite")
    cible: Mapped[str | None] = mapped_column(Text)             # assist_satellite.* ou media_player.*
    tts: Mapped[str | None] = mapped_column(Text)               # tts.* (mode « tts » seulement)
    delai_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    silence_debut: Mapped[str] = mapped_column(Text, nullable=False, default="22:00")
    silence_fin: Mapped[str] = mapped_column(Text, nullable=False, default="07:30")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())
