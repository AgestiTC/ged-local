"""
Date, lieu et évènement d'un document (plan docs/plan-metadonnees-en-masse.md, étape 1, 21/12/2026)
====================================================================================================
Une ligne par fiche, À PART de `metadonnees_ia` : une photo cataloguée n'a pas de fiche IA, et lui en créer
une la ferait passer pour enrichie. Chaque champ porte sa valeur, d'où elle vient et son état ; les règles qui
décident sont dans `services/rangement/infos_documents.py`.

- La ligne survit à une nouvelle version du fichier (l'identifiant de la fiche ne change pas) : une valeur saisie
  à la main n'est pas perdue, et `entete_empreinte` dit que l'en-tête est à relire.
- `annee_fiscale` (documents) reste un choix distinct : rien ici ne l'écrit.
- Aucun fichier du NAS n'est modifié (décision D1).

`DocumentInfosLot` et `DocumentInfosChangement` : un remplissage en masse et ce qu'il a changé, pour l'annuler.
"""
import uuid
from datetime import date, datetime

from sqlalchemy import JSON, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base
from services.acces_base import personne_courante

ETATS = ("posee", "proposee", "a_verifier", "refusee")
PRECISIONS = ("jour", "mois", "annee")
CHAMPS = ("date", "lieu", "evenement")


def _parmi(colonne: str, valeurs: tuple[str, ...]) -> str:
    return f"{colonne} IS NULL OR {colonne} IN ({', '.join(repr(v) for v in valeurs)})"


class DocumentInfos(Base):
    __tablename__ = "documents_infos"
    __table_args__ = (
        *(CheckConstraint(_parmi(f"{c}_etat", ETATS), name=f"ck_documents_infos_{c}_etat") for c in CHAMPS),
        CheckConstraint(_parmi("date_precision", PRECISIONS), name="ck_documents_infos_date_precision"),
        Index("idx_documents_infos_date", "date_valeur"),
        Index("idx_documents_infos_lieu", "lieu_valeur"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)

    date_valeur: Mapped[date | None] = mapped_column(Date, comment="1er du mois ou de l'année si le jour est inconnu")
    date_precision: Mapped[str | None] = mapped_column(Text, comment="jour | mois | annee")
    date_source: Mapped[str | None] = mapped_column(Text, comment="main | exif | nom | dossier | texte")
    date_etat: Mapped[str | None] = mapped_column(Text, comment="posee | proposee | a_verifier | refusee")
    date_note: Mapped[str | None] = mapped_column(Text, comment="pourquoi c'est à vérifier")

    lieu_valeur: Mapped[str | None] = mapped_column(Text, comment="commune")
    lieu_pays: Mapped[str | None] = mapped_column(Text)
    lieu_source: Mapped[str | None] = mapped_column(Text, comment="main | gps | voisines | dossier")
    lieu_etat: Mapped[str | None] = mapped_column(Text)
    lieu_note: Mapped[str | None] = mapped_column(Text)
    # Écrites par l'appareil : elles restent quand le lieu est corrigé à la main.
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    prise_le: Mapped[datetime | None] = mapped_column(DateTime, comment="heure de l'appareil, sans fuseau")

    evenement_valeur: Mapped[str | None] = mapped_column(Text)
    evenement_source: Mapped[str | None] = mapped_column(Text, comment="main | dossier")
    evenement_etat: Mapped[str | None] = mapped_column(Text)
    evenement_note: Mapped[str | None] = mapped_column(Text)

    entete_lu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), comment="en-tête du fichier lu (étape 2)")
    entete_empreinte: Mapped[str | None] = mapped_column(Text, comment="hash_sha256 de la fiche à cette lecture")
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class DocumentInfosLot(Base):
    """Un remplissage en masse : annulable d'un bloc."""
    __tablename__ = "documents_infos_lots"
    __table_args__ = (
        CheckConstraint(_parmi("statut", ("applique", "annule", "annule_partiel")), name="ck_documents_infos_lots_statut"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    portee: Mapped[str] = mapped_column(Text, nullable=False, comment="dossier concerné, ou « sélection »")
    valeurs: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, comment="ce qui a été demandé, champ par champ")
    nb: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="valeurs changées : une par fichier et par champ")
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="applique", server_default="applique")
    cree_par: Mapped[str | None] = mapped_column(Text)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    annule_par: Mapped[str | None] = mapped_column(Text)
    annule_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proprietaire_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), default=personne_courante, index=True)


class DocumentInfosChangement(Base):
    """Un champ d'un document changé par un lot : avant et après (`avant` vide = il n'y avait rien)."""
    __tablename__ = "documents_infos_changements"
    __table_args__ = (Index("idx_documents_infos_changements_document", "document_id"),)

    lot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents_infos_lots.id", ondelete="CASCADE"), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    champ: Mapped[str] = mapped_column(Text, primary_key=True, comment="date | lieu | evenement | tags | personnes")
    # `none_as_null` : sans lui, None s'écrit en JSON `null`, et « il n'y avait rien » ne se filtre plus en SQL.
    avant: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    apres: Mapped[dict] = mapped_column(JSONB, nullable=False)
