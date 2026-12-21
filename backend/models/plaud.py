"""
Modèles PLAUD — les enregistrements du boîtier, reçus par OpenPlaud (docs/plan-connecteur-plaud.md, 13/12/2026)
================================================================================================================
- **PlaudConnecteur** : l'OpenPlaud du réseau local (adresse, clé d'API en lecture seule, chiffrée) et son état.
- **PlaudEnregistrement** : un enregistrement, reconnu par son identifiant OpenPlaud, et son document dans la GED.
- **PlaudAction** : une action tirée du résumé. Elle ne devient une tâche que si l'utilisateur le demande.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base

#: `documents.source` d'un enregistrement.
SOURCE = "plaud"


class PlaudConnecteur(Base):
    __tablename__ = "plaud_connecteurs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    url: Mapped[str] = mapped_column(Text, nullable=False, comment="http://hôte:port, réseau local seulement")
    cle_chiffree: Mapped[str | None] = mapped_column(Text, comment="clé d'API OpenPlaud, chiffrée (Fernet)")
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    intervalle_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15, comment="0 = à la demande")
    dernier_essai: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    derniere_synchro: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dernier_etat: Mapped[str | None] = mapped_column(Text, comment="ok | injoignable | cle_refusee | erreur : <message>")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlaudEnregistrement(Base):
    __tablename__ = "plaud_enregistrements"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    identifiant: Mapped[str] = mapped_column(Text, nullable=False, unique=True, comment="identifiant OpenPlaud")
    titre: Mapped[str] = mapped_column(Text, nullable=False)
    enregistre_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    duree_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    appareil: Mapped[str | None] = mapped_column(Text)
    # Ce que la source disait à la dernière lecture : inchangé = rien à relire.
    empreinte: Mapped[str | None] = mapped_column(Text)
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="nouveau",
                                        comment="nouveau | a_transcrire | transcrit | sans_parole | erreur")
    erreur: Mapped[str | None] = mapped_column(Text)
    transcription: Mapped[str | None] = mapped_column(Text)
    origine_texte: Mapped[str | None] = mapped_column(Text, comment="openplaud | plaud | voxtral | geco")
    langue: Mapped[str | None] = mapped_column(Text)
    resume: Mapped[str | None] = mapped_column(Text)
    # Noms donnés aux interlocuteurs : {étiquette de la transcription: nom}. La transcription, elle, ne change pas.
    locuteurs: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    # Synthèse de l'IA (services/plaud/synthese.py), avec l'empreinte du texte lu. `none_as_null` : NULL, pas « null ».
    synthese: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    points_cles: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    tentatives: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="essais de transcription ratés")
    prochain_essai: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    presente: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, comment="encore dans OpenPlaud ?")
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), index=True)
    # Publié puis document absent = supprimé de la GED par l'utilisateur : il ne revient pas tout seul.
    publie_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlaudAction(Base):
    __tablename__ = "plaud_actions"
    __table_args__ = (UniqueConstraint("enregistrement_id", "cle", name="uq_plaud_action"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enregistrement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("plaud_enregistrements.id", ondelete="CASCADE"), nullable=False)
    cle: Mapped[str] = mapped_column(Text, nullable=False, comment="empreinte du texte, accents et casse ignorés")
    texte: Mapped[str] = mapped_column(Text, nullable=False)
    rang: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    etat: Mapped[str] = mapped_column(Text, nullable=False, default="proposee", comment="proposee | creee | ecartee")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
