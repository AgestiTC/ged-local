"""
Journal de la fusion de deux partages (plan partages NAS, étape 5)
==================================================================
`home` (le dossier personnel du compte de la source) et `homes/Tom` sont le MÊME dossier du NAS,
indexé deux fois. La fusion garde la fiche de `homes/Tom`, y reporte ce que l'autre avait de plus,
puis retire l'ancienne de l'index (aucun fichier n'est touché sur le NAS).

Une ligne par fiche retirée : qui a été gardé à sa place, ce qui a été reporté, et l'instantané de
l'ancienne fiche (sans son texte ni ses vecteurs, reportés ou identiques à ceux de la fiche gardée).
C'est la trace qui permet de répondre « où est passée telle fiche ? » après coup ; le retour arrière
complet, lui, passe par la sauvegarde de la base prise juste avant l'application.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class FusionFiche(Base):
    """Écrit par services/fusion_partages.py (outil python -m outils.fusion_partages), jamais lu par
    l'application : journal consulté à la main (SQL) pour retrouver une fiche retirée. Ne pas supprimer."""

    __tablename__ = "fusion_fiches"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    operation: Mapped[str] = mapped_column(Text, index=True, comment="ex. « home→homes/Tom »")
    lot: Mapped[int] = mapped_column(Integer, comment="numéro du lot (une transaction par lot)")
    ancien_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True, comment="fiche retirée")
    ancien_chemin: Mapped[str] = mapped_column(Text)
    garde_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), index=True, comment="fiche gardée (vide : adresse simplement réécrite)")
    garde_chemin: Mapped[str] = mapped_column(Text)
    reporte: Mapped[list] = mapped_column(JSONB, default=list, comment="ce qui est passé sur la fiche gardée")
    instantane: Mapped[dict] = mapped_column(JSONB, default=dict, comment="l'ancienne fiche, sans texte ni vecteurs")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
