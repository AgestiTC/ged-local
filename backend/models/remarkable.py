"""
Modèles reMarkable — la tablette, ses notes, leurs pages (docs/plan-remarkable.md, 13/12/2026)
==============================================================================================
- **RemarkableAppareil** : la tablette, jointe en SSH sur le réseau local (mot de passe chiffré,
  empreinte de la clé d'hôte retenue au premier contact). La synchronisation ne fait que lire ;
  seul un envoi confirmé (`services/remarkable/envoi.py`) y ajoute un document.
- **RemarkableNote** : un carnet ou un PDF annoté, reconnu par son identifiant sur la tablette.
- **RemarkablePage** : une page et sa transcription. Le texte lu par l'IA (`texte_brut`) et le texte
  corrigé à la main (`texte_corrige`) vivent côte à côte : la correction n'écrase jamais l'original.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base

STATUTS_NOTE = ("nouvelle", "rendue", "transcrite", "erreur")


class RemarkableAppareil(Base):
    __tablename__ = "remarkable_appareils"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nom: Mapped[str] = mapped_column(Text, nullable=False, default="reMarkable 2")
    adresse: Mapped[str] = mapped_column(Text, nullable=False, comment="IP ou nom sur le réseau local")
    port: Mapped[int] = mapped_column(Integer, nullable=False, default=22)
    secret_chiffre: Mapped[str | None] = mapped_column(Text, comment="mot de passe SSH, chiffré (Fernet)")
    # Retenue au premier contact réussi ; si elle change, le mot de passe n'est PAS envoyé.
    cle_hote: Mapped[str | None] = mapped_column(Text, comment="empreinte SHA256 de la clé d'hôte")
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    intervalle_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30, comment="0 = à la demande")
    dernier_essai: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    derniere_synchro: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dernier_etat: Mapped[str | None] = mapped_column(Text, comment="ok | en_veille | erreur : <message>")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RemarkableNote(Base):
    __tablename__ = "remarkable_notes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    uuid_tablette: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    nom: Mapped[str] = mapped_column(Text, nullable=False)
    dossier: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="dossier sur la tablette (« Travail/2026 »)")
    type: Mapped[str] = mapped_column(Text, nullable=False, default="notebook", comment="notebook | pdf")
    origine: Mapped[str] = mapped_column(Text, nullable=False, default="tablette", comment="tablette | depot")
    nb_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    modifie_tablette: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    empreinte: Mapped[str | None] = mapped_column(Text, comment="état de la tablette à la dernière copie")
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="nouvelle", comment="nouvelle | rendue | transcrite | erreur")
    erreur: Mapped[str | None] = mapped_column(Text)
    # Un carnet est suivi d'office ; un PDF (livre, notice) attend qu'on le demande.
    suivie: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    presente: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="encore sur la tablette ?")
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), index=True)
    # Texte corrigé depuis la dernière mise à jour de la fiche GED (elle suit deux minutes plus tard).
    corrigee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RemarkablePage(Base):
    __tablename__ = "remarkable_pages"
    __table_args__ = (UniqueConstraint("note_id", "page_tablette", name="uq_remarkable_page"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    note_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("remarkable_notes.id", ondelete="CASCADE"), nullable=False, index=True)
    page_tablette: Mapped[str] = mapped_column(Text, nullable=False, comment="identifiant de la page sur la tablette")
    numero: Mapped[int] = mapped_column(Integer, nullable=False, comment="1 = première page")
    empreinte: Mapped[str | None] = mapped_column(Text, comment="SHA256 des traits : une page inchangée n'est pas relue par l'IA")
    vide: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    texte_tape: Mapped[str | None] = mapped_column(Text, comment="texte tapé au clavier sur la tablette (exact, sans IA)")
    texte_brut: Mapped[str | None] = mapped_column(Text, comment="transcription ; NULL = pas encore lue")
    texte_corrige: Mapped[str | None] = mapped_column(Text, comment="correction de l'utilisateur ; NULL = aucune")
    # La page a changé sur la tablette après une correction : celle-ci est gardée ici, jamais perdue.
    texte_precedent: Mapped[str | None] = mapped_column(Text)
    modele: Mapped[str | None] = mapped_column(Text)
    # Contrôle par un second modèle (services/remarkable/relecture.py). `doute` = pourquoi la page est à vérifier ;
    # il ne s'efface que si l'utilisateur dit « C'est vérifié », ou si la page est relue.
    texte_relu: Mapped[str | None] = mapped_column(Text)
    modele_relu: Mapped[str | None] = mapped_column(Text)
    relue_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), comment="NULL = pas encore contrôlée")
    doute: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    @property
    def texte(self) -> str:
        return (self.texte_corrige if self.texte_corrige is not None else self.texte_brut) or ""

    def oublier_relecture(self) -> None:
        """Le texte lu n'est plus le même : le contrôle est à refaire."""
        self.texte_relu = self.modele_relu = self.relue_le = self.doute = None
