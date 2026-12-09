"""
Épisodes de podcast conservés, et leurs vecteurs — plan GED-dossiers, lot 2
==========================================================================
Jusqu'ici, lire le flux d'un podcast rendait la liste de ses épisodes puis l'oubliait. On la GARDE
désormais, pour qu'un épisode soit cherchable depuis la GED sans relire le flux à chaque requête.

- `episodes_podcast` : ce que porte l'`<enclosure>` d'un item. Unicité `(ressource_id, guid)` :
  relire un flux COMPLÈTE la liste, sans doublon. `vu_le` = dernière lecture du flux où l'épisode
  figurait — l'âge de l'index se lit là (plan §5, « Fraîcheur »).
- `vecteurs_episodes` : le préfixe Matryoshka 1024-d du texte « Émission — titre de l'épisode ».
  Une table à part plutôt qu'une colonne `episode_id` dans `vecteurs_dossiers` (livrée en v1.313.0) :
  deux tables neuves se créent seules au démarrage, une colonne ajoutée demanderait une migration.

Aucun flux n'est relu automatiquement : la lecture est toujours un clic, annoncé (plan §2).
"""

import uuid
from datetime import datetime

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import DateTime, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class EpisodePodcast(Base):
    __tablename__ = "episodes_podcast"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ressource_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ressources.id", ondelete="CASCADE"), nullable=False
    )
    guid: Mapped[str] = mapped_column(Text, nullable=False, comment="Identité de l'épisode dans le flux")
    titre: Mapped[str] = mapped_column(Text, nullable=False)
    date_pub: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duree: Mapped[int | None] = mapped_column(Integer, comment="Durée en secondes, si l'éditeur la publie")
    audio_url: Mapped[str] = mapped_column(Text, nullable=False)
    audio_type: Mapped[str | None] = mapped_column(Text)
    page_url: Mapped[str | None] = mapped_column(Text)
    vu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                            comment="Dernière lecture du flux où l'épisode figurait")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("ressource_id", "guid", name="uq_episodes_podcast_ressource_guid"),
        Index("ix_episodes_podcast_ressource", "ressource_id"),
    )


class VecteurEpisode(Base):
    __tablename__ = "vecteurs_episodes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    episode_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("episodes_podcast.id", ondelete="CASCADE"), nullable=False
    )
    empreinte: Mapped[str] = mapped_column(Text, nullable=False, comment="SHA-256 du texte indexé")
    embedding_small: Mapped[list[float] | None] = mapped_column(
        HALFVEC(1024), nullable=True, comment="Préfixe Matryoshka 1024-d, comparable à celui des documents"
    )
    modele: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_vecteurs_episodes_episode", "episode_id", unique=True),)
