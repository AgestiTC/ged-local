"""
Modèles d'authentification — SSO OpenID Connect (plan docs/plan-authentification.md, étape 1)
==============================================================================================
Tout est EN BASE : la prod tourne en `uvicorn --workers 2`, un état en mémoire ne serait vu que
d'un process sur deux. Matothèque ne stocke aucun mot de passe : les comptes vivent sur le NAS
(SSO), la fiche locale est créée à la première connexion (just-in-time).

- `utilisateurs`     : fiche locale d'une personne (clé = `sub` du SSO) ;
- `sessions_auth`    : sessions ouvertes. L'`id` est le SHA-256 du jeton du cookie — la base ne
                       contient jamais le jeton lui-même (une fuite de base ne donne aucune session) ;
- `cles_acces`       : clés d'accès (passkeys) d'une personne — clé PUBLIQUE seulement ;
- `webauthn_defis`   : défis en cours d'une clé d'accès — usage unique, 5 min ;
- `liens_connexion`  : liens (ou codes) envoyés par mail — empreinte seule, usage unique, 15 min ;
- `oidc_tentatives`  : état d'une connexion en cours (state, nonce, PKCE) — usage unique, 10 min ;
- `jetons_api`       : jetons des automates (scripts), empreinte seule, comme les sessions.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, LargeBinary, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from models.document import Base


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    emetteur: Mapped[str] = mapped_column(Text, nullable=False, default="", comment="émetteur (issuer) du SSO")
    sub: Mapped[str] = mapped_column(Text, nullable=False, comment="identifiant stable du SSO, propre à l'émetteur")
    identifiant: Mapped[str | None] = mapped_column(Text, comment="preferred_username (compte DSM)")
    nom: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    groupes: Mapped[list | None] = mapped_column(JSONB, comment="groupes du SSO à la dernière connexion")
    role: Mapped[str] = mapped_column(Text, nullable=False, comment="admin | utilisateur (lu du groupe)")
    bloque: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                         comment="frein d'urgence : refus même si le SSO accepte")
    premiere_connexion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    derniere_connexion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_maintenant, comment="dernière connexion, SSO ou clé d'accès")
    derniere_connexion_sso: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        comment="dernière connexion ACCEPTÉE par le SSO ; vidée quand il la refuse : sans elle, clés inutilisables")

    mail_connexion: Mapped[str | None] = mapped_column(
        Text, comment="adresse (minuscules) où CETTE personne reçoit un lien de connexion, confirmée par un code ; "
                      "vide = pas de connexion par mail")

    # `mail_connexion` est unique aussi : index posé par la migration 0021 (create_all échouerait sur une base existante).
    __table_args__ = (UniqueConstraint("emetteur", "sub", name="uq_utilisateurs_emetteur_sub"),)


class SessionAuth(Base):
    __tablename__ = "sessions_auth"

    id: Mapped[str] = mapped_column(Text, primary_key=True, comment="SHA-256 (hex) du jeton du cookie")
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False)
    creee: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    derniere_activite: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    expire_max: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    methode: Mapped[str] = mapped_column(Text, nullable=False, default="sso", server_default="sso",
                                         comment="sso | cle (clé d'accès) | mail (lien reçu) : comment la session a été ouverte")

    __table_args__ = (Index("idx_sessions_auth_utilisateur", "utilisateur_id"),
                      Index("idx_sessions_auth_expire_max", "expire_max"))


class JetonApi(Base):
    """
    Jeton d'automate (scripts ; n8n retiré le 18/11/2026) — étape 4 du plan. Comme pour les sessions, la base ne garde que
    l'EMPREINTE SHA-256 : le jeton en clair est montré une seule fois, à la création.
    `role` dit QUELLES routes (même classement que pour les personnes), `portee` dit SI l'automate
    peut écrire : un jeton `lecture` n'a que GET/HEAD/OPTIONS.
    """
    __tablename__ = "jetons_api"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nom: Mapped[str] = mapped_column(Text, unique=True, nullable=False, comment="ex. « script — sauvegarde »")
    empreinte: Mapped[str] = mapped_column(Text, unique=True, nullable=False, comment="SHA-256 (hex) du jeton")
    role: Mapped[str] = mapped_column(Text, nullable=False, default="utilisateur", comment="admin | utilisateur")
    portee: Mapped[str] = mapped_column(Text, nullable=False, default="lecture", comment="lecture | ecriture")
    createur: Mapped[str | None] = mapped_column(Text, comment="identifiant de l'admin qui l'a créé")
    createur_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="SET NULL"),
        comment="bloquer cette personne révoque ses jetons")
    cree: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    derniere_utilisation: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expire: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), comment="échéance (obligatoire à la création)")
    revoque: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), comment="date de révocation (définitive)")
    revoque_par: Mapped[str | None] = mapped_column(Text)


class CleAcces(Base):
    """Clé d'accès (passkey) d'une personne : la base ne garde que la clé PUBLIQUE, jamais de secret."""
    __tablename__ = "cles_acces"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False)
    identifiant_cle: Mapped[str] = mapped_column(Text, unique=True, nullable=False,
                                                 comment="credential id WebAuthn (base64url)")
    cle_publique: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, comment="clé publique COSE")
    compteur: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, comment="compteur de signature")
    nom: Mapped[str] = mapped_column(Text, nullable=False)
    creee: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    derniere_utilisation: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("idx_cles_acces_utilisateur", "utilisateur_id"),)


class DefiWebauthn(Base):
    """Défi d'une clé d'accès. Consommé = `consomme` daté (et non supprimé) : il compte encore dans la limite par IP."""
    __tablename__ = "webauthn_defis"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    defi: Mapped[str] = mapped_column(Text, nullable=False, comment="défi aléatoire (base64url)")
    usage: Mapped[str] = mapped_column(Text, nullable=False, comment="inscription | connexion")
    utilisateur_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), comment="inscription : la personne")
    navigateur: Mapped[str] = mapped_column(Text, unique=True, nullable=False,
                                            comment="SHA-256 du cookie `matotheque_cle` (lie le défi au navigateur)")
    retour: Mapped[str] = mapped_column(Text, nullable=False, default="/", comment="chemin relatif après connexion")
    ip: Mapped[str] = mapped_column(Text, nullable=False, default="")
    creee: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    consomme: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("idx_webauthn_defis_creee", "creee"),
                      Index("idx_webauthn_defis_ip_creee", "ip", "creee"),
                      Index("idx_webauthn_defis_utilisateur", "utilisateur_id"))


class LienConnexion(Base):
    """
    Lien de connexion envoyé par mail, ou code qui confirme une adresse. Le secret n'existe en clair que dans le mail.
    Une demande pour une adresse inconnue laisse une ligne sans personne : elle compte dans les limites, rien ne part.
    """
    __tablename__ = "liens_connexion"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    empreinte: Mapped[str] = mapped_column(Text, unique=True, nullable=False, comment="SHA-256 (hex) du secret")
    usage: Mapped[str] = mapped_column(Text, nullable=False, comment="connexion | confirmation")
    utilisateur_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"))
    adresse: Mapped[str | None] = mapped_column(Text, comment="confirmation : l'adresse à confirmer")
    retour: Mapped[str] = mapped_column(Text, nullable=False, default="/", comment="chemin relatif après connexion")
    ip: Mapped[str] = mapped_column(Text, nullable=False, default="")
    creee: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
    consomme: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("idx_liens_connexion_creee", "creee"),
                      Index("idx_liens_connexion_utilisateur", "utilisateur_id"))


class OidcTentative(Base):
    __tablename__ = "oidc_tentatives"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    state: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    nonce: Mapped[str] = mapped_column(Text, nullable=False)
    code_verifier: Mapped[str] = mapped_column(Text, nullable=False, comment="PKCE")
    retour: Mapped[str] = mapped_column(Text, nullable=False, default="/", comment="chemin relatif après connexion")
    navigateur: Mapped[str] = mapped_column(
        Text, nullable=False, default="", comment="SHA-256 du cookie `matotheque_oidc` (lie le state au navigateur)")
    ip: Mapped[str] = mapped_column(
        Text, nullable=False, default="", comment="adresse source de /auth/login (limite par IP, fenêtre glissante)")
    creee: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)

    __table_args__ = (Index("idx_oidc_tentatives_creee", "creee"),
                      Index("idx_oidc_tentatives_ip_creee", "ip", "creee"))


class JetonPerimetre(Base):
    """
    Ce qu'un jeton d'automate peut LIRE de la GED par `/api/rag/*` (plan RAG ouvert aux applis, étape 1, D2).
    Une ligne par élément coché dans Paramètres : une source (`valeur` = id de la source), un partage d'une
    source SMB (`valeur` = « <id source>:<partage> ») ou une catégorie GED (`valeur` = son nom). Sans ligne,
    le jeton ne voit RIEN (refus par défaut). Les lignes partent avec le jeton.
    """
    __tablename__ = "jetons_perimetre"
    __table_args__ = (UniqueConstraint("jeton_id", "type", "valeur", name="uq_jeton_perimetre"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    jeton_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jetons_api.id", ondelete="CASCADE"), nullable=False, index=True)
    type: Mapped[str] = mapped_column(Text, nullable=False, comment="source | partage | categorie")
    valeur: Mapped[str] = mapped_column(Text, nullable=False,
                                        comment="id de source, « <id source>:<partage> » ou nom de catégorie")
    cree_par: Mapped[str | None] = mapped_column(Text, comment="identifiant de l'administrateur")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_maintenant)
