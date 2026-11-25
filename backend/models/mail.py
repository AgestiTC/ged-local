"""
Boîtes mail d'un utilisateur — plan mails, étape 13 (25/11/2026)
================================================================
Une boîte = une connexion IMAP (lecture) et, en option, SMTP (envoi). Personnelle, comme un compte
DAV : seul son propriétaire la voit (la boîte COMMUNE à plusieurs utilisateurs viendra avec l'écran
« Mes mails », étape D2). Mot de passe chiffré (Fernet), jamais rendu par l'API.
`fournisseur` = clé du préréglage choisi (gmail, yahoo, microsoft365, imap…), cf.
`services/mail/fournisseurs.py`.
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class MailCompte(Base):
    __tablename__ = "mail_comptes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    fournisseur: Mapped[str] = mapped_column(Text, nullable=False, default="imap")
    libelle: Mapped[str] = mapped_column(Text, nullable=False)
    adresse: Mapped[str] = mapped_column(Text, nullable=False)
    imap_hote: Mapped[str] = mapped_column(Text, nullable=False)
    imap_port: Mapped[int] = mapped_column(Integer, nullable=False, default=993)
    imap_chiffrement: Mapped[str] = mapped_column(Text, nullable=False, default="ssl")   # ssl | starttls
    imap_verifier_tls: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    identifiant: Mapped[str] = mapped_column(Text, nullable=False)
    secret_chiffre: Mapped[str | None] = mapped_column(Text)
    smtp_hote: Mapped[str | None] = mapped_column(Text)
    smtp_port: Mapped[int | None] = mapped_column(Integer)
    smtp_chiffrement: Mapped[str | None] = mapped_column(Text)                            # ssl | starttls
    # Relève des N derniers jours seulement : on ne rapatrie pas dix ans d'archives.
    fenetre_jours: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    # Écrire la catégorie de l'IA comme étiquette IMAP sur la boîte : une ÉCRITURE → éteint par défaut.
    etiquette_imap: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Mode d'authentification : 'mot_de_passe' (IMAP/SMTP classiques) ou 'oauth_microsoft' (étape 13 bis :
    # Microsoft 365 / Exchange / Outlook.com, jeton de rafraîchissement CHIFFRÉ, aucun mot de passe stocké).
    auth: Mapped[str] = mapped_column(Text, nullable=False, default="mot_de_passe")
    oauth_refresh_chiffre: Mapped[str | None] = mapped_column(Text)
    resume: Mapped[dict | None] = mapped_column(JSONB)
    verifie_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erreur: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
