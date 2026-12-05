"""
Modèle Document — Table principale des fichiers indexés
========================================================
Chaque ligne représente un fichier unique (identifié par son hash SHA256).
Le texte extrait et les métadonnées Tika brutes sont stockés ici.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, Index, Integer, String, Text, event
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func

if TYPE_CHECKING:
    from models.job import Job
    from models.embedding import Embedding
    from models.version import Version
    from models.metadata import MetadonneeIA


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    chemin: Mapped[str] = mapped_column(Text, nullable=False, comment="Chemin absolu du fichier source")
    nom: Mapped[str] = mapped_column(Text, nullable=False, comment="Nom du fichier")
    extension: Mapped[str] = mapped_column(String(20), nullable=False, comment="pdf, docx, pptx...")
    type_mime: Mapped[str | None] = mapped_column(Text, comment="Type MIME retourné par Tika")
    hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, comment="Hash SHA256 pour déduplication")
    taille_octets: Mapped[int | None] = mapped_column(BigInteger)
    date_import: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    date_modification_fichier: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    date_derniere_extraction: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Année de revenus à laquelle cette pièce se rattache, CONFIRMÉE par l'utilisateur.
    # Distincte des dates ci-dessus, qui disent quand le fichier a été touché ou rangé — jamais
    # quand la dépense a eu lieu. `null` = jamais tranché : on retombe sur la date du fichier,
    # en le signalant (cf. services/fiscalite/datation).
    annee_fiscale: Mapped[int | None] = mapped_column(Integer, comment="Année de revenus confirmée")
    texte_extrait: Mapped[str | None] = mapped_column(Text, comment="Texte brut extrait par Tika")
    # Taille du texte en OCTETS, tenue à jour à chaque écriture de `texte_extrait` (événement ORM en bas de
    # fichier) : les compteurs ne décompressent plus le texte (étape 15). 0 = pas de texte ; NULL = pas encore
    # calculé (base d'avant la colonne, remplie par `database.remplir_texte_len`) — ne PAS le lire comme « vide ».
    texte_len: Mapped[int | None] = mapped_column(Integer, comment="Taille de texte_extrait en octets (NULL = inconnue)")
    tika_metadata: Mapped[dict | None] = mapped_column(JSONB, comment="Métadonnées brutes Tika")
    statut: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        comment="pending | extracted | enriched | error",
    )
    erreur: Mapped[str | None] = mapped_column(Text, comment="Message d'erreur si échec")
    # État vis-à-vis de l'antivirus : sain | infecte | non_scanne | desactive.
    # « non_scanne » (trop gros pour clamd, clamd muet) N'EST PAS « sain » : le document est
    # indexé quand même, mais il reste retrouvable pour être examiné plus tard.
    antivirus: Mapped[str | None] = mapped_column(
        Text, comment="Etat du scan antivirus (sain|infecte|non_scanne|desactive)")
    source: Mapped[str] = mapped_column(
        String(20),
        default="watch",
        comment="watch | upload | drag_drop",
    )
    # Copie d'un contenu déjà indexé ailleurs : identifiant de l'ORIGINAL (vide = original).
    # Pas de clé étrangère, volontairement : la poser sur une table « chaude » demande un verrou
    # de plus au démarrage, et un original retiré de l'index ne doit pas bloquer ses copies.
    doublon_de: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relations
    metadonnees_ia: Mapped["MetadonneeIA"] = relationship(back_populates="document", uselist=False, cascade="all, delete-orphan")
    embeddings: Mapped[list["Embedding"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    versions: Mapped[list["Version"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    jobs: Mapped[list["Job"]] = relationship(back_populates="document", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_documents_hash", "hash_sha256"),
        Index("idx_documents_chemin", "chemin"),
        Index("idx_documents_statut", "statut"),
    )


def taille_texte(valeur) -> int:
    """Taille en octets d'un texte (0 si absent) — même mesure que `octet_length` côté PostgreSQL."""
    return len(valeur.encode("utf-8", "replace")) if isinstance(valeur, str) else 0


@event.listens_for(Document.texte_extrait, "set")
def _maj_texte_len(cible: Document, valeur, _ancienne, _initiateur) -> None:
    """Toute écriture ORM de `texte_extrait` (extraction, reprise, wiki, copie…) met `texte_len` à jour."""
    cible.texte_len = taille_texte(valeur)
