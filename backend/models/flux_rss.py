"""
Modèles Veille RSS — flux abonnés à un dossier thématique & items reçus
======================================================================
La **veille** prolonge un dossier thématique : au lieu de ne contenir que des
ressources choisies à la main, un dossier peut s'**abonner à des flux RSS/Atom**
(un blog, une chaîne YouTube, un podcast, une revue…). Les nouveautés arrivent
dans une **liste d'items** que l'utilisateur lit, puis **promeut** en ressource
permanente (`ressources`) si elles méritent d'être gardées, ou écarte.

⚠️ **100 % local / sortie réseau autorisée** : le téléchargement des flux se déclenche
sur action explicite de l'utilisateur (bouton « Rafraîchir la veille » →
`POST /dossiers/{ref}/veille/refresh`, avec confirmation), OU en tâche de fond pour un
dossier qu'un administrateur a coché « Relever automatiquement » ET tant que
l'interrupteur général `veille_auto_active` est allumé (plan-veille-thematique, D2 ;
`services/veille_auto.py`). Les deux sont éteints par défaut.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class FluxRss(Base):
    __tablename__ = "flux_rss"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dossier_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dossiers_thematiques.id", ondelete="CASCADE"), nullable=False
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    # Titre du flux : renseigné par l'utilisateur ou, à défaut, déduit du flux au 1er fetch.
    titre: Mapped[str | None] = mapped_column(Text)
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    # Trace du dernier rafraîchissement (pour l'UI) : quand, et si ça s'est bien passé.
    dernier_fetch: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dernier_etat: Mapped[str | None] = mapped_column(Text, comment="'ok' | 'erreur: …'")
    # Relevés en erreur D'AFFILÉE (remis à 0 au premier succès). Au-delà de `rss_service.PAUSE_APRES`,
    # le relevé AUTOMATIQUE saute ce flux ; un « Rafraîchir » manuel le retente et le relance s'il passe.
    erreurs_suivies: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        # Un même flux ne s'abonne qu'une fois par dossier.
        UniqueConstraint("dossier_id", "url", name="uq_flux_dossier_url"),
    )


class VeilleItem(Base):
    __tablename__ = "veille_items"
    __table_args__ = (
        # Dédup : un item d'un flux est identifié par son guid (sinon son lien).
        UniqueConstraint("flux_id", "guid", name="uq_veille_flux_guid"),
        # Listing d'un dossier : items récents d'abord, non-lus mis en avant.
        Index("ix_veille_dossier", "dossier_id", "lu", "date_pub"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    flux_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("flux_rss.id", ondelete="CASCADE"), nullable=False
    )
    # Dénormalisé (le dossier du flux) : évite une jointure pour lister/compter la veille d'un dossier.
    dossier_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dossiers_thematiques.id", ondelete="CASCADE"), nullable=False
    )
    guid: Mapped[str] = mapped_column(Text, nullable=False)
    titre: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    auteur: Mapped[str | None] = mapped_column(Text)
    resume: Mapped[str | None] = mapped_column(Text)
    date_pub: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lu: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # `true` = déjà transformé en ressource permanente du dossier (n'encombre plus la veille).
    promu: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VeilleAbonnement(Base):
    """
    Une personne SUIT la veille d'un dossier (plan-veille-thematique, D4) : elle sera prévenue des
    nouveautés et les retrouvera dans « Ma veille ». Personne n'est abonné d'office.
    """
    __tablename__ = "veille_abonnements"
    __table_args__ = (UniqueConstraint("utilisateur_id", "dossier_id", name="uq_veille_abonnement"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False
    )
    dossier_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dossiers_thematiques.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VeilleLecture(Base):
    """
    « Lu » d'un article POUR UNE PERSONNE (D5). Sans ligne, c'est `VeilleItem.lu` qui vaut : la
    colonne commune garde l'état d'avant la mise en service (ce qui était lu le reste pour tous), et
    sert encore quand l'authentification est éteinte (personne d'identifié).
    """
    __tablename__ = "veille_lectures"
    __table_args__ = (UniqueConstraint("utilisateur_id", "item_id", name="uq_veille_lecture"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("veille_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lu: Mapped[bool] = mapped_column(Boolean, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
