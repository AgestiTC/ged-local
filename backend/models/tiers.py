"""
Modèle Tiers — émetteur de factures du foyer (EDF, Foncia, Free, Veolia, Amazon…)
================================================================================
Plan « Factures des tiers » (docs/plan-factures-tiers.md), étape 1 : le REGISTRE seulement. Aucune
récupération ici : la voie mail (étape 2), le dépôt (étape 3) et le portail (étape 4) s'appuieront sur
ces fiches. Un tiers n'est PAS un contact (D3) : un contact est une personne synchronisée, un tiers
est un émetteur de documents.
"""
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from models.document import Base

#: Catégories (liste fermée, D2).
CATEGORIES: tuple[str, ...] = (
    "energie", "eau", "logement", "telecom", "achats", "banque_assurance", "autre",
)
#: Voies de récupération, dans l'ordre de préférence (D1).
VOIES: tuple[str, ...] = ("mail", "depot", "portail")
#: Périodicité attendue des factures (sert aux « mois manquants », étape 5). Vide = non précisée.
PERIODICITES: tuple[str, ...] = (
    "mensuelle", "bimestrielle", "trimestrielle", "semestrielle", "annuelle", "a_l_achat",
)


class Tiers(Base):
    __tablename__ = "tiers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nom: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    categorie: Mapped[str] = mapped_column(Text, nullable=False, default="autre")
    voies: Mapped[list] = mapped_column(JSON, nullable=False, default=list,
                                        comment="Voies de récupération : mail | depot | portail")
    expediteurs: Mapped[list] = mapped_column(JSON, nullable=False, default=list,
                                              comment="Adresses ou domaines d'où partent ses factures")
    dossier_cible: Mapped[str | None] = mapped_column(Text, comment="Dossier de la GED où ranger ses factures")
    periodicite: Mapped[str | None] = mapped_column(Text)
    proprietaire_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="SET NULL"), nullable=True)
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
