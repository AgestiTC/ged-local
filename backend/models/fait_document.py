"""
Faits extraits d'un document par l'IA (plan prompts + RAG, étape B6)
====================================================================
Le mode Question (`services/qa_service.py`, étape ③) demande à l'IA, pour chaque document candidat,
des faits structurés (est-ce une paie ? employeur, salarié, période). C'était un cache EN MÉMOIRE :
perdu à chaque redémarrage, et propre à chacun des 2 processus du backend — la même fiche de paie
était relue par l'IA encore et encore.

Ici, en base : UNE ligne par (document, extraction). La ligne ne sert que si elle a été produite à
partir du MÊME texte envoyé à l'IA (`empreinte_texte`) et du MÊME prompt (`empreinte_prompt`) :
un document modifié, une extraction relancée ou un prompt changé dans Paramètres › Prompts la
rendent périmée, et elle est réécrite au prochain passage. Supprimée avec le document, et dès
qu'une nouvelle version du fichier est détectée.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class FaitDocument(Base):
    __tablename__ = "faits_documents"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    extraction: Mapped[str] = mapped_column(
        Text, primary_key=True, comment="clé du prompt d'extraction (registre), ex. « qa.extraire »")
    empreinte_texte: Mapped[str] = mapped_column(Text, comment="SHA-256 du nom + texte envoyés à l'IA")
    empreinte_prompt: Mapped[str] = mapped_column(Text, comment="SHA-256 du prompt servi")
    version_prompt: Mapped[int | None] = mapped_column(Integer, comment="version du prompt (0 = origine du code)")
    modele: Mapped[str | None] = mapped_column(Text, comment="modèle qui a extrait (information)")
    faits: Mapped[dict] = mapped_column(JSONB, comment="faits extraits (forme propre à l'extraction)")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
