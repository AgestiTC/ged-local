"""
Recherche de médias — Matothèque cliente de lycostorrent (plan docs/plan-integration-lycostorrent-seedmover.md, étape 6)
=======================================================================================================================
- `LycoConnecteur` : l'adresse de lycostorrent (réseau local) et sa clé d'API, chiffrée (Fernet). Pas de session :
  l'en-tête `X-Api-Key` suffit (ni CSRF ni limite de connexion chez lycostorrent).
- `PlexTitre` / `PlexTitresReleve` (D6) : le CACHE des titres que Plex possède, pour marquer « déjà possédé ». Ce n'est
  pas une copie de l'index de lycostorrent ni de Plex : seulement un titre normalisé et une année, rien d'autre.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from models.document import Base


class LycoConnecteur(Base):
    __tablename__ = "lyco_connecteurs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    url: Mapped[str] = mapped_column(Text, nullable=False, comment="http://hôte:port, réseau local seulement")
    cle_chiffree: Mapped[str | None] = mapped_column(Text, comment="clé d'API donnée par lycostorrent à Matothèque, chiffrée (Fernet)")
    nb_trackers: Mapped[int | None] = mapped_column(Integer, comment="trackers interrogeables lus au dernier essai")
    dernier_essai: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dernier_etat: Mapped[str | None] = mapped_column(Text, comment="ok | injoignable | refuse | erreur : <message>")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlexTitre(Base):
    """Un titre que Plex possède : `genre` film | serie, `cle` = titre normalisé, `annee` (0 = inconnue ou série)."""
    __tablename__ = "plex_titres"
    __table_args__ = (UniqueConstraint("genre", "cle", "annee", name="uq_plex_titres"),
                      Index("ix_plex_titres_genre_cle", "genre", "cle"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    genre: Mapped[str] = mapped_column(Text, nullable=False)
    cle: Mapped[str] = mapped_column(Text, nullable=False)
    annee: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class PlexTitresReleve(Base):
    """Une seule ligne (`id` = « plex ») : quand le cache a été rempli, et le dernier essai raté s'il y en a eu un."""
    __tablename__ = "plex_titres_releve"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default="plex")
    rafraichi_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tente_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erreur: Mapped[str | None] = mapped_column(Text)
