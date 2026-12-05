"""
Modèle SchemaMigration — registre des migrations de schéma jouées (`backend/migrations/NNNN_*.py`).

Une ligne par migration appliquée avec succès. `create_all` crée la table partout (PostgreSQL et SQLite).
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class SchemaMigration(Base):
    __tablename__ = "schema_migrations"

    nom: Mapped[str] = mapped_column(Text, primary_key=True, comment="nom du fichier, ex : 0003_colonnes_dossiers_jalons_nounou")
    appliquee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    duree_ms: Mapped[int | None] = mapped_column(Integer)
    version_app: Mapped[str | None] = mapped_column(Text)
