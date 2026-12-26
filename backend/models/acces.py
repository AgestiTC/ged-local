"""
Ouvertures d'accès — plan docs/plan-acces-par-dossier.md, étape 2 (12/12/2026)
==============================================================================
Ce qu'une personne NON administratrice voit des documents (D2 : rien, sauf ce qui est ouvert). Une ligne
ouvre, à UNE personne (D6) :

- `dossier`   : un préfixe de chemin de document (`smb://hôte/homes/MLB`) — le dossier et tout ce qu'il
                contient, jamais un voisin (`homes/MLB` n'ouvre pas `homes/MLBis`) ;
- `categorie` : une catégorie IA (`Recettes`), où que soient ses documents (D7 : dossier OU catégorie) ;
- `document`  : un document, un par un (liens de partage internes, étape 6) — `valeur` = son identifiant.

La base fait respecter ces ouvertures (politiques RLS, étape 3) : cette table en est la seule source.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from models.document import Base

TYPES_OUVERTURE = ("dossier", "categorie", "document")


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


class AccesOuverture(Base):
    __tablename__ = "acces_ouvertures"
    __table_args__ = (
        UniqueConstraint("utilisateur_id", "type", "valeur", name="uq_acces_ouverture"),
        Index("idx_acces_ouvertures_utilisateur", "utilisateur_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False, comment="dossier | categorie | document")
    valeur: Mapped[str] = mapped_column(Text, nullable=False,
                                        comment="préfixe de chemin, nom de catégorie ou identifiant de document")
    cree_par: Mapped[str | None] = mapped_column(Text, comment="identifiant de l'administrateur qui a ouvert")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)


class AccesModuleFerme(Base):
    """
    Un menu (module) fermé à une personne — plan docs/plan-menus-par-personne.md, étape 2 (26/12/2026).
    Tout est ouvert par défaut (D2) : seules les fermetures sont gardées. Lues par le contrôle d'accès
    (services/acces.py) avec la session ; jamais appliquées aux administrateurs ni aux jetons d'automates.
    """
    __tablename__ = "acces_modules_fermes"
    __table_args__ = (UniqueConstraint("utilisateur_id", "module", name="uq_acces_module_ferme"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False)
    module: Mapped[str] = mapped_column(Text, nullable=False, comment="identifiant de services/modules_acces.MODULES")
    cree_par: Mapped[str | None] = mapped_column(Text, comment="identifiant de l'administrateur qui a fermé")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
