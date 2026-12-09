"""
Modèle VecteurDossier — les ressources des Dossiers, cherchables par le sens
===========================================================================
Plan « Dossiers trouvables depuis la GED » (docs/plan-ged-dossiers.md), lot 1.

Le plan prévoyait d'ajouter `ressource_id` à la table `embeddings`. Écarté à la mise en œuvre
(09/12/2026) : 45 fichiers lisent `embeddings` en supposant qu'une ligne appartient à un DOCUMENT
(comptes d'indexation, recherche, doublons, réindexation…). Rendre `document_id` facultatif les
aurait tous exposés, pour une poignée de centaines de vecteurs. Une table à part ne touche à rien
de la GED ; la recherche réunit les deux au moment de répondre.

On ne garde que le préfixe Matryoshka 1024-d : c'est lui que la recherche des documents compare
(1ʳᵉ passe HNSW, `cos_abs` du gate de pertinence). Les deux mesures restent ainsi comparables.
Pas d'index ANN : quelques milliers de lignes au plus, la distance exacte se calcule en un éclair.

`empreinte` = SHA-256 du texte indexé : une ressource inchangée n'est pas recalculée quand on
relance « Indexer ce dossier ».
"""

import uuid
from datetime import datetime

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import DateTime, ForeignKey, Index, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class VecteurDossier(Base):
    __tablename__ = "vecteurs_dossiers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ressource_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ressources.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    empreinte: Mapped[str] = mapped_column(Text, nullable=False, comment="SHA-256 du texte indexé")
    embedding_small: Mapped[list[float] | None] = mapped_column(
        HALFVEC(1024), nullable=True, comment="Préfixe Matryoshka 1024-d, comparable à celui des documents"
    )
    modele: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_vecteurs_dossiers_ressource", "ressource_id"),)
