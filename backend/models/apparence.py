"""Apparence choisie par CHAQUE personne (barre ou menu, thème des saisons) — 15/12/2026, plan thèmes, étape 6."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class ApparenceUtilisateur(Base):
    """Une ligne par personne, ou pour le poste local quand l'authentification est éteinte (POSTE_LOCAL, comme
    les préférences d'alerte). Pas de ligne = le défaut de la maison s'applique."""
    __tablename__ = "apparence_utilisateur"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True,
                                                      comment="utilisateurs.id, ou POSTE_LOCAL")
    preferences: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'"),
                                              comment="services.theme_saison.PreferencesApparence")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(),
        onupdate=lambda: datetime.now(timezone.utc))
