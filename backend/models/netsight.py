"""
Modèles NetSight — le relevé des comptes, groupes et droits du NAS (docs/plan-rangement-partages-droits.md, étape 2)
=====================================================================================================================
- **NetsightConnecteur** : le serveur NetSight du réseau local, le site dont le NAS est lu, la clé de lecture
  dédiée (chiffrée, jamais réaffichée) et le dernier état. Une seule ligne.
- **NasReleve** : un relevé tel que NetSight l'a rendu (ou tel qu'un fichier JSON de repli l'a apporté), gardé
  entier dans `donnees`. On garde l'historique ; le dernier fait foi. Matothèque ne lit jamais DSM elle-même.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class NetsightConnecteur(Base):
    __tablename__ = "netsight_connecteur"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    url: Mapped[str] = mapped_column(Text, nullable=False, comment="http://hôte:port, réseau local seulement")
    site_id: Mapped[int] = mapped_column(Integer, nullable=False, comment="le site NetSight dont le NAS est lu")
    cle_chiffree: Mapped[str | None] = mapped_column(Text, comment="clé de lecture dédiée à Matothèque, chiffrée (Fernet)")
    dernier_essai: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dernier_etat: Mapped[str | None] = mapped_column(Text, comment="ok | injoignable | refuse | sans_cle | erreur : <message>")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NasReleve(Base):
    __tablename__ = "nas_releves"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source: Mapped[str] = mapped_column(Text, nullable=False, comment="netsight | import")
    releve_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), comment="dernier relevé du proxy, dit par NetSight")
    # Défaut Python à la microseconde : `dernier()` trie dessus, et le `now()` de SQLite (tests) n'a que la seconde.
    recu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True,
                                              default=lambda: datetime.now(timezone.utc), server_default=func.now())
    donnees: Mapped[dict] = mapped_column(JSONB, nullable=False, comment="le corps rendu par NetSight, tel quel")
    empreinte: Mapped[str] = mapped_column(Text, nullable=False, index=True, comment="SHA-256 du corps : deux relevés identiques n'en font qu'un")
    hostname: Mapped[str | None] = mapped_column(Text)
    site_nom: Mapped[str | None] = mapped_column(Text)
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="module « comptes et droits » actif sur le proxy")
    nb_comptes: Mapped[int | None] = mapped_column(Integer, comment="None = non lus")
    nb_groupes: Mapped[int | None] = mapped_column(Integer)
    nb_partages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
