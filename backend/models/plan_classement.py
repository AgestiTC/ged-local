"""
Plan de classement (module Rangement, étape 9) — conception : docs/conception-plan-classement.md.

Trois tables, petites (des centaines de lignes, pas des millions comme l'inventaire) : elles passent
par l'ORM et sont créées par `create_all`, sous PostgreSQL comme sous SQLite (tests).

- `plan_noeuds`        : l'arborescence cible, partage par partage ;
- `plan_regles`        : où va quoi, explicitement, dans l'ordre de priorité ;
- `plan_propositions`  : pour chaque grand dossier (ou fichier isolé) de l'inventaire, où il irait.

Le plan ne déplace RIEN : ranger, c'est l'étape 10.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from models.document import Base


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


class PlanNoeud(Base):
    __tablename__ = "plan_noeuds"
    __table_args__ = (UniqueConstraint("partage", "chemin", name="uq_plan_noeud_chemin"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    partage: Mapped[str] = mapped_column(Text, nullable=False, comment="partage Synology (1er niveau, jamais créé par le plan)")
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("plan_noeuds.id", ondelete="CASCADE"))
    nom: Mapped[str] = mapped_column(Text, nullable=False)
    chemin: Mapped[str] = mapped_column(Text, nullable=False, comment="chemin dans le partage, ex. 10-ADMINISTRATIF/Impôts")
    gabarit: Mapped[str | None] = mapped_column(Text, comment="sous-dossier calculé, ex. {annee}")
    verrouille: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="nom intouchable (ex. lu par Plex)")
    origine: Mapped[str] = mapped_column(Text, nullable=False, default="humain", comment="modele | humain | ia")
    description: Mapped[str | None] = mapped_column(Text, comment="ce qu'on y met — sert aussi d'indication à l'IA")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)


class PlanRegle(Base):
    __tablename__ = "plan_regles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    priorite: Mapped[int] = mapped_column(Integer, nullable=False, default=100, comment="la plus petite gagne")
    type: Mapped[str] = mapped_column(Text, nullable=False, comment="famille | extension | motif_nom | motif_chemin | categorie_ged")
    valeur: Mapped[str] = mapped_column(Text, nullable=False)
    noeud_id: Mapped[int] = mapped_column(ForeignKey("plan_noeuds.id", ondelete="CASCADE"), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    origine: Mapped[str] = mapped_column(Text, nullable=False, default="humain")
    description: Mapped[str | None] = mapped_column(Text)
    valide_par: Mapped[str | None] = mapped_column(Text)
    valide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)


class PlanProposition(Base):
    __tablename__ = "plan_propositions"
    __table_args__ = (UniqueConstraint("emplacement_id", "chemin", name="uq_plan_proposition"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    emplacement_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True, comment="inv_emplacements.id")
    chemin: Mapped[str] = mapped_column(Text, nullable=False, comment="chemin de l'élément, relatif à l'emplacement")
    est_dossier: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    taille: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, comment="au calcul : une autre taille la périme")
    destination: Mapped[str | None] = mapped_column(Text, comment="chemin du nœud cible dans le partage")
    noeud_id: Mapped[int | None] = mapped_column(ForeignKey("plan_noeuds.id", ondelete="SET NULL"))
    regle_id: Mapped[int | None] = mapped_column(ForeignKey("plan_regles.id", ondelete="SET NULL"))
    par: Mapped[str | None] = mapped_column(Text, comment="regle | ia | humain")
    raison: Mapped[str | None] = mapped_column(Text)
    confiance: Mapped[float | None] = mapped_column(Float)
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="proposee",
                                        comment="proposee | validee | refusee | en_place | sans_place")
    valide_par: Mapped[str | None] = mapped_column(Text)
    valide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    signale_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),
                                                        comment="hors plan signalé dans la cloche (étape 11)")
    contenu: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false",
                                          comment="déplacer le CONTENU du dossier (pack de série vidé dans S01)")
    nouveau_nom: Mapped[str | None] = mapped_column(Text, comment="renommage sur place (titre d'épisode)")
    # Aperçu (24/11/2026) : le nom que chaque épisode recevra de « Titres des épisodes (Plex) » une fois
    # rangé — {"par": "regle"|"plex", "noms": [[nom actuel, nom prévu], …]}. Jamais appliqué tel quel.
    # `none_as_null` : sans lui, None s'écrit en JSON `null` et « a un aperçu » ne se filtre plus en SQL.
    noms_prevus: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), comment="aperçu du futur nom des épisodes")



class PlanLot(Base):
    """Un lot de rangement (étape 10) : des propositions validées, rangées ensemble et annulables
    ensemble. `id` est le `batch_id` de leurs lignes dans `reorg_moves` (origine `rangement`)."""
    __tablename__ = "plan_lots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    emplacement_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    libelle: Mapped[str] = mapped_column(Text, nullable=False)
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="pret",
                                        comment="pret | en_cours | range | partiel | refuse | annule | annule_partiel")
    operations: Mapped[list] = mapped_column(JSON, nullable=False, default=list, comment="l'aperçu validé")
    nb: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    octets: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    message: Mapped[str | None] = mapped_column(Text)
    cree_par: Mapped[str | None] = mapped_column(Text)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    range_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    annule_par: Mapped[str | None] = mapped_column(Text)
    annule_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlanSaga(Base):
    """Une saga de films proposée (plan `docs/plan-sagas-films.md`, étape 2, 28/11/2026) : réunir ses films
    dans `<rubrique>/<nom>`. `cle` (rubrique + nom court d'origine, sans casse ni accents) reste stable
    quand Thomas renomme la saga. Un recalcul garde « acceptee » et « ignoree »."""
    __tablename__ = "plan_sagas"
    __table_args__ = (UniqueConstraint("emplacement_id", "cle", name="uq_plan_saga"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    emplacement_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    cle: Mapped[str] = mapped_column(Text, nullable=False)
    rubrique: Mapped[str] = mapped_column(Text, nullable=False)
    nom: Mapped[str] = mapped_column(Text, nullable=False, comment="nom du dossier, modifiable avant création")
    collection: Mapped[str | None] = mapped_column(Text, comment="nom d'origine (collection Plex)")
    source: Mapped[str] = mapped_column(Text, nullable=False, comment="plex | ia")
    confiance: Mapped[float | None] = mapped_column(Float)
    raison: Mapped[str | None] = mapped_column(Text)
    membres: Mapped[list] = mapped_column(JSON, nullable=False, default=list,
                                          comment="[{chemin, titre, annee, range}]")
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="proposee",
                                        comment="proposee | acceptee | ignoree")
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    decide_par: Mapped[str | None] = mapped_column(Text)
    decide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlanAlbum(Base):
    """Un album à ranger, ou des copies à mettre de côté (plan `docs/plan-rangement-musique.md`, 06/12/2026).
    Les livres audio (plan `docs/plan-livres-audio.md`, 09/12/2026) y vivent aussi : `type` « livre » (`artiste` =
    l'auteur, `album` = le titre, `cycle`, `numero`, `disques`), « livre_copie », et « livre_auteur » (une orthographe
    d'auteur corrigée par l'IA, retenue pour les calculs suivants).
    `cle` désigne le dossier d'origine : elle reste stable quand Thomas corrige l'artiste ou l'album. Un
    recalcul garde « acceptee », « ignoree » et ce qui est `corrige`."""
    __tablename__ = "plan_albums"
    __table_args__ = (UniqueConstraint("emplacement_id", "cle", name="uq_plan_album"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    emplacement_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    cle: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False, comment="album | copie | livre | livre_copie | livre_auteur")
    chemin: Mapped[str] = mapped_column(Text, nullable=False, comment="dossier d'origine, relatif à l'emplacement")
    fichiers: Mapped[list | None] = mapped_column(JSON(none_as_null=True), comment="ces fichiers seulement ; vide = tout le dossier")
    artiste: Mapped[str] = mapped_column(Text, nullable=False, default="")
    album: Mapped[str] = mapped_column(Text, nullable=False, default="")
    annee: Mapped[int | None] = mapped_column(Integer)
    compilation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    disque: Mapped[str] = mapped_column(Text, nullable=False, default="")
    cycle: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="", comment="livre : son cycle")
    numero: Mapped[int | None] = mapped_column(Integer, comment="livre : son rang dans le cycle")
    disques: Mapped[list | None] = mapped_column(JSON(none_as_null=True),
                                                 comment="livre : [{chemin, fichiers, disque}] — ses dossiers de pistes")
    source: Mapped[str] = mapped_column(Text, nullable=False, comment="plex | etiquettes | noms | ia")
    confiance: Mapped[float | None] = mapped_column(Float)
    raison: Mapped[str | None] = mapped_column(Text)
    nb_pistes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    taille: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    corrige: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="proposee",
                                        comment="proposee | acceptee | ignoree")
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    decide_par: Mapped[str | None] = mapped_column(Text)
    decide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
