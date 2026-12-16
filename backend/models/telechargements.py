"""
Téléchargements — Matothèque cliente de SeedMover (plan docs/plan-integration-lycostorrent-seedmover.md, D1)
=============================================================================================================
Un seul SeedMover, sur le réseau local. Ses secrets (mot de passe ou jeton d'API) et la session ouverte chez lui
sont chiffrés (Fernet). La session est gardée EN BASE : l'API tourne sur deux processus et le worker sur un
troisième ; SeedMover n'accepte que 5 connexions par minute.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from models.document import Base


class SeedmoverConnecteur(Base):
    __tablename__ = "seedmover_connecteurs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    url: Mapped[str] = mapped_column(Text, nullable=False, comment="http://hôte:port, réseau local seulement")
    mode: Mapped[str] = mapped_column(Text, nullable=False, default="compte", comment="compte | jeton")
    compte: Mapped[str | None] = mapped_column(Text, comment="nom du compte SeedMover (mode compte)")
    secret_chiffre: Mapped[str | None] = mapped_column(Text, comment="mot de passe ou jeton d'API, chiffré (Fernet)")
    session_chiffree: Mapped[str | None] = mapped_column(Text, comment="cookies + jeton CSRF de la session ouverte, chiffrés")
    version: Mapped[str | None] = mapped_column(Text, comment="version de SeedMover lue au dernier essai")
    dernier_essai: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dernier_etat: Mapped[str | None] = mapped_column(
        Text, comment="ok | injoignable | refuse | trop_de_connexions | erreur : <message>")
    # Relève (étape 5) : identifiant du dernier transfert terminé déjà signalé ; None = pas encore relevé.
    dernier_transfert_signale: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
