"""
Publications d'un document dans le wiki (25/12/2026)
====================================================
Une ligne par document de la GED publié dans BookStack (bouton « Wiki » de sa fiche) : la page créée,
pour que la publication suivante la **mette à jour** au lieu d'en créer une seconde. Une page supprimée
dans BookStack depuis n'est pas une erreur : la publication suivante en recrée une et remplace la ligne.

Les rapports, eux, n'ont pas d'identifiant stable au moment de la publication : ils ne sont pas suivis.

Pourquoi pas la table `publications` de la passerelle : elle dit d'où vient une page (`services/propositions_wiki`
s'en sert pour router une proposition de modification). Une page publiée depuis une fiche y passerait pour celle
d'un projet externe, et ses propositions seraient « à reporter dans le projet » au lieu d'être appliquées.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class PublicationWiki(Base):
    __tablename__ = "publications_wiki"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, unique=True)
    page_id: Mapped[int] = mapped_column(Integer, nullable=False)
    page_url: Mapped[str] = mapped_column(Text, nullable=False)
    titre: Mapped[str] = mapped_column(Text, nullable=False)
    publie_par: Mapped[str | None] = mapped_column(Text, comment="identifiant de la personne (None : poste local)")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
