"""
À qui sont les photos d'un dossier (plan docs/plan-photos-synology.md, étape 3, 21/12/2026)
==========================================================================================
Une ligne par dossier décidé par Thomas dans *Rangement › Photos*. La décision vaut pour le dossier ET ses
sous-dossiers, sauf ceux qui ont la leur. Elle ne déplace rien : « Préparer » en tire des propositions validées du
plan (`par = "photos"`), qu'un lot range avec aperçu et annulation.

- `choix` : `thomas`, `marie_laure` (leur dossier `homes/<compte>/Photos`), `commun` (le partage `photo`, étape 4) ou
  `laisser` (rien ne bouge).
- `mode` : `dossier` (le dossier garde son nom dans `Photos/`, décision P5) ou `mois` (`Photos/AAAA/AAAA-MM`, pour des
  photos isolées).
"""
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base

CHOIX = ("thomas", "marie_laure", "commun", "laisser")
MODES = ("dossier", "mois")


class PhotoDecision(Base):
    __tablename__ = "photos_decisions"
    __table_args__ = (
        CheckConstraint(f"choix IN ({', '.join(repr(c) for c in CHOIX)})", name="ck_photos_decisions_choix"),
        CheckConstraint(f"mode IN ({', '.join(repr(m) for m in MODES)})", name="ck_photos_decisions_mode"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chemin: Mapped[str] = mapped_column(Text, nullable=False, unique=True, comment="dossier `smb://hote/partage/…`")
    choix: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str] = mapped_column(Text, nullable=False, default="dossier")
    decide_par: Mapped[str | None] = mapped_column(Text)
    decide_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), default=func.now())
