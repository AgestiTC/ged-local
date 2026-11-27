"""
Briefing « tasse de café » — plan mails/agenda, D8 (27/11/2026)
================================================================
Le résumé du jour d'une personne (rendez-vous, tâches, mails prioritaires, échéances des dossiers),
écrit par l'IA LOCALE vers 6 h et à la demande. UN briefing par personne et par jour, remplacé à chaque
nouvelle génération. `liste` garde la version SANS IA (les mêmes faits, mis en phrases par le code) :
c'est elle qu'on sert quand l'IA est absente, et c'est contre elle qu'on vérifie que l'IA n'a rien inventé.

`BriefingAcces` : le jeton PERSONNEL qui permet à Home Assistant de lire le briefing de cette personne
à voix haute — et rien d'autre (les jetons d'automates n'atteignent aucune donnée personnelle). Seul son
SHA-256 est conservé ; il est affiché une seule fois, à la création.
"""
import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class Briefing(Base):
    __tablename__ = "briefings"
    __table_args__ = (UniqueConstraint("utilisateur_id", "jour", name="uq_briefing_jour"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    jour: Mapped[date] = mapped_column(Date, nullable=False)
    texte: Mapped[str] = mapped_column(Text, nullable=False)           # ce qui est lu (IA, sinon = liste)
    liste: Mapped[str] = mapped_column(Text, nullable=False)           # les faits, sans IA
    sources: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)   # [{type, titre, detail, lien}]
    par: Mapped[str] = mapped_column(Text, nullable=False, default="liste")       # ia | liste
    modele: Mapped[str | None] = mapped_column(Text)
    repli: Mapped[str | None] = mapped_column(Text)                    # pourquoi la liste plutôt que l'IA
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BriefingAcces(Base):
    __tablename__ = "briefing_acces"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), primary_key=True)
    empreinte: Mapped[str] = mapped_column(Text, unique=True, nullable=False)    # SHA-256 (hex) du jeton
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    utilise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
