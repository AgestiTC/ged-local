"""
Modèles « Partages & droits » — la CIBLE proposée pour le NAS (docs/plan-rangement-partages-droits.md, étape 3)
==================================================================================================================
L'actuel vient de NetSight (`nas_releves`). Ici vit la cible, ligne par ligne, chacune avec son origine (`par` :
gabarit du 13/11, règle, IA, humain), sa raison et sa décision (proposee → validee | refusee, horodatée et signée).
Rien n'est appliqué par Matothèque : la sortie (étape 6) est une feuille de route DSM, une référence NetSight et
des scripts `net use`.

Règle commune : un recalcul (gabarit, règles, IA) ne touche jamais une ligne `validee`, `refusee` ou `par=humain`.
"""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from models.document import Base

STATUTS = ("proposee", "validee", "refusee")
ORIGINES = ("gabarit", "regle", "ia", "humain")
DOMAINES = ("fam", "pro", "sys", "bkp", "systeme")      # systeme = partage DSM ou paquet, gardé tel quel
GENRES_GROUPE = ("grp", "app", "systeme")
DROITS = ("E", "L", "-")
ACTIONS_PARTAGE = ("renommer", "deplacer", "garder", "creer", "trier")
ACTIONS_LECTEUR = ("garder", "monter", "retirer")


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


class _Ligne:
    """Les colonnes communes à toute ligne de la cible."""
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="proposee", comment="proposee | validee | refusee")
    par: Mapped[str] = mapped_column(Text, nullable=False, default="gabarit", comment="gabarit | regle | ia | humain")
    raison: Mapped[str | None] = mapped_column(Text)
    confiance: Mapped[float | None] = mapped_column(Float)
    decide_par: Mapped[str | None] = mapped_column(Text)
    decide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant, nullable=False)


class PartageCible(_Ligne, Base):
    __tablename__ = "partages_cible"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(Text, nullable=False, unique=True, comment="fam-documents, pro-geco, docker…")
    domaine: Mapped[str] = mapped_column(Text, nullable=False, comment="fam | pro | sys | bkp | systeme")
    description: Mapped[str | None] = mapped_column(Text, comment="propriétaire, contenu, qui écrit, sauvegardé où")
    proprietaire: Mapped[str | None] = mapped_column(Text, comment="personne ou service responsable")
    action: Mapped[str] = mapped_column(Text, nullable=False, default="garder",
                                        comment="renommer | deplacer | garder | creer | trier")
    # Ce que la cible reprend de l'actuel : [{"partage": "Partage-Nas-Mato", "dossier": null}, {"partage": "homes", "dossier": "Tom"}]
    reprend: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    dependances: Mapped[str | None] = mapped_column(Text, comment="à vérifier avant le geste (GED, lecteur, service…)")
    ordre: Mapped[int] = mapped_column(Integer, nullable=False, default=100, comment="rang dans la feuille de route")


class PartageCibleDossier(_Ligne, Base):
    __tablename__ = "partages_cible_dossiers"
    __table_args__ = (UniqueConstraint("partage_id", "nom", name="uq_partage_cible_dossier"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    partage_id: Mapped[int] = mapped_column(ForeignKey("partages_cible.id", ondelete="CASCADE"), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(Text, nullable=False, comment="dossier de premier niveau")
    description: Mapped[str | None] = mapped_column(Text)
    reprend: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)


class GroupeCible(_Ligne, Base):
    __tablename__ = "groupes_cible"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(Text, nullable=False, unique=True, comment="grp-famille, app-photos, administrators…")
    genre: Mapped[str] = mapped_column(Text, nullable=False, comment="grp (rôle) | app (application) | systeme")
    description: Mapped[str | None] = mapped_column(Text)
    membres: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, comment="comptes DSM")
    remplace: Mapped[str | None] = mapped_column(Text, comment="ce que ce groupe remplace dans les ACL actuelles")
    dans_acl: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True,
                                           comment="faux = ne doit figurer dans aucune ACL (app-*)")


class DroitCible(_Ligne, Base):
    """Une case de la matrice : un partage × un titulaire (groupe cible, ou compte de service) → E | L | -."""
    __tablename__ = "droits_cible"
    __table_args__ = (UniqueConstraint("partage_id", "groupe_id", "compte", name="uq_droit_cible"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    partage_id: Mapped[int] = mapped_column(ForeignKey("partages_cible.id", ondelete="CASCADE"), nullable=False, index=True)
    groupe_id: Mapped[int | None] = mapped_column(ForeignKey("groupes_cible.id", ondelete="CASCADE"), index=True)
    compte: Mapped[str | None] = mapped_column(Text, comment="compte de service, quand le droit ne passe pas par un groupe")
    droit: Mapped[str] = mapped_column(Text, nullable=False, comment="E (écriture) | L (lecture) | - (rien)")
    portee: Mapped[str | None] = mapped_column(Text, comment="précision : « dossiers choisis », « son home »…")


class LecteurCible(_Ligne, Base):
    __tablename__ = "lecteurs_cible"
    __table_args__ = (UniqueConstraint("personne", "lettre", name="uq_lecteur_cible"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    personne: Mapped[str] = mapped_column(Text, nullable=False, comment="compte DSM de la personne")
    lettre: Mapped[str] = mapped_column(Text, nullable=False, comment="T:, X:…")
    chemin: Mapped[str | None] = mapped_column(Text, comment="\\\\NAS-MATO\\fam-documents ; vide quand on retire")
    action: Mapped[str] = mapped_column(Text, nullable=False, default="monter", comment="garder | monter | retirer")
    poste: Mapped[str | None] = mapped_column(Text, comment="déclaré à la main (D3)")
