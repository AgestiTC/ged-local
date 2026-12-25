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

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, Text, UniqueConstraint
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
    # Signature ajoutée sous chaque réponse envoyée ou mise en brouillon depuis Matothèque (étapes 16/18,
    # décision R-1 : propre à la BOÎTE). Vide = le nom de la personne connectée.
    signature: Mapped[str | None] = mapped_column(Text)
    # Traitement automatique (plan mails-traitement-automatique, A4) : la personne ouvre SA boîte ; tant que
    # c'est éteint, les suites prévues restent « à blanc » pour cette boîte, quel que soit le mode global.
    traitement_auto: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # Mode d'authentification : 'mot_de_passe' (IMAP/SMTP classiques) ou 'oauth_microsoft' (étape 13 bis :
    # Microsoft 365 / Exchange / Outlook.com, jeton de rafraîchissement CHIFFRÉ, aucun mot de passe stocké).
    auth: Mapped[str] = mapped_column(Text, nullable=False, default="mot_de_passe")
    oauth_refresh_chiffre: Mapped[str | None] = mapped_column(Text)
    resume: Mapped[dict | None] = mapped_column(JSONB)
    # Relève incrémentale (étape 14) : UIDVALIDITY du dossier et dernier UID rapatrié.
    derniere_releve: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    uidvalidity: Mapped[int | None] = mapped_column(BigInteger)
    dernier_uid: Mapped[int | None] = mapped_column(Integer)
    # Dossier Spam du fournisseur, relevé en lecture (plan mails-tri-pj, M1b) : son nom sur le serveur
    # (trouvé par SPECIAL-USE \Junk, sinon par un nom connu) et son suivi incrémental.
    spam_dossier: Mapped[str | None] = mapped_column(Text)
    spam_uidvalidity: Mapped[int | None] = mapped_column(BigInteger)
    spam_dernier_uid: Mapped[int | None] = mapped_column(Integer)
    verifie_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erreur: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailCompteAcces(Base):
    """Boîte COMMUNE (plan-boite-commune, C-1) : une personne à qui le propriétaire a ouvert sa boîte, et
    jusqu'où — `lecture` < `traitement` < `envoi`, chaque droit contenant le précédent. Le propriétaire n'a
    pas de ligne ici : il a tous les droits, et lui seul règle la boîte et ses membres."""

    __tablename__ = "mail_compte_acces"
    __table_args__ = (UniqueConstraint("compte_id", "utilisateur_id", name="uq_mail_compte_acces"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    compte_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_comptes.id", ondelete="CASCADE"), nullable=False, index=True)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    droit: Mapped[str] = mapped_column(Text, nullable=False, default="lecture")   # lecture | traitement | envoi
    ajoute_par: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailMessage(Base):
    """En-tête d'un mail relevé (étape 14) : ce qu'il faut pour lister, compter et trier — PAS le corps
    (chargé à la demande, étape 15). Un mail sorti de la fenêtre de relève est retiré du cache."""

    __tablename__ = "mail_messages"
    __table_args__ = (
        UniqueConstraint("compte_id", "dossier", "uidvalidity", "uid", name="uq_mail_message_uid"),
        Index("ix_mail_messages_compte_date", "compte_id", "date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    compte_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_comptes.id", ondelete="CASCADE"), nullable=False)
    dossier: Mapped[str] = mapped_column(Text, nullable=False, default="INBOX")
    uidvalidity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    uid: Mapped[int] = mapped_column(Integer, nullable=False)
    message_id: Mapped[str | None] = mapped_column(Text)
    expediteur: Mapped[str | None] = mapped_column(Text)
    expediteur_nom: Mapped[str | None] = mapped_column(Text)
    destinataires: Mapped[str | None] = mapped_column(Text)
    objet: Mapped[str | None] = mapped_column(Text)
    date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lu: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    taille: Mapped[int | None] = mapped_column(Integer)
    a_pj: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Relève enrichie (plan mails-tri-pj, M1) : en-têtes utiles au tri (liste, spam, authentification),
    # et les VRAIES pièces jointes lues dans la structure IMAP [{partie, type, nom, taille}] —
    # None = structure non relevée (mails d'avant M1) : `a_pj` garde alors l'estimation par Content-Type.
    entetes_tri: Mapped[dict | None] = mapped_column(JSONB)
    pieces: Mapped[list | None] = mapped_column(JSONB)
    # Tri (plan mails-tri-pj, M3+) : catégorie de la liste fermée D-10 (`lettres_info`, `information`…),
    # qui l'a posée (`regle` | `ia` | `utilisateur` — une règle n'écrase jamais l'utilisateur), pourquoi,
    # et, pour une lettre d'info, le moyen de s'en désinscrire {url, mailto, un_clic}.
    categorie: Mapped[str | None] = mapped_column(Text)
    categorie_par: Mapped[str | None] = mapped_column(Text)
    tri_raison: Mapped[str | None] = mapped_column(Text)
    abonnement: Mapped[dict | None] = mapped_column(JSONB)
    # Indésirables (M2) : True / False, ou None tant que rien n'est jugé (ou douteux, en attente de l'IA).
    # `indesirable_par` : regle | douteux | ia | ia_echec | utilisateur — l'utilisateur n'est jamais réécrit.
    indesirable: Mapped[bool | None] = mapped_column(Boolean)
    indesirable_par: Mapped[str | None] = mapped_column(Text)
    indesirable_raison: Mapped[str | None] = mapped_column(Text)
    # Suivi « Mes mails » (D2) : a_traiter | a_repondre | traite | NULL (rien posé), PAR QUI et QUAND —
    # pour qu'une boîte commune montre « traité · Thomas » aux autres.
    statut: Mapped[str | None] = mapped_column(Text)
    statut_par: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    statut_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Tri (M4) : statut PROPOSÉ par une règle ou l'IA locale (a_traiter | a_repondre | NULL), DISTINCT du
    # statut posé à la main : la vue affiche le statut posé, sinon la proposition (« proposé », à confirmer).
    statut_propose: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailTriExemple(Base):
    """Une correction du tri par l'utilisateur (plan mails-tri-pj, M4) : ce que la règle ou l'IA proposait,
    ce que la personne a choisi. Montrée en EXEMPLE à l'IA locale pour les mails suivants — même mécanique
    que les scans (v1.237.0). Gardée à part du cache des mails, qui oublie les mails sortis de la fenêtre."""

    __tablename__ = "mail_tri_exemples"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    expediteur: Mapped[str | None] = mapped_column(Text)
    objet: Mapped[str | None] = mapped_column(Text)
    propose: Mapped[dict | None] = mapped_column(JSONB)     # {categorie, statut, par}
    choisi: Mapped[dict] = mapped_column(JSONB, nullable=False)   # {categorie, statut}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailListeExpediteur(Base):
    """Liste blanche / noire d'un utilisateur (plan mails-tri-pj, M2) : une adresse (`a@b.fr`) ou un
    domaine (`@b.fr`). Posée par les gestes « Ce n'est pas indésirable » / « Toujours indésirable »."""

    __tablename__ = "mail_listes_expediteurs"
    __table_args__ = (UniqueConstraint("utilisateur_id", "motif", name="uq_mail_liste_motif"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    motif: Mapped[str] = mapped_column(Text, nullable=False)
    liste: Mapped[str] = mapped_column(Text, nullable=False)      # blanche | noire
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailPiece(Base):
    """Une pièce jointe UTILE d'un mail relevé (plan mails-tri-pj, M5) : PDF, bureautique, image de
    document — pas les logos ni les signatures. L'IA LOCALE propose où la ranger (même contrat que les
    scans : profil, dossier de la liste fermée, nom, tags) ; rien n'est écrit sans un clic.

    Gardée à part du cache des mails : une PJ RANGÉE garde son lien vers le document et ce qu'il faut
    pour dire d'où elle vient (expéditeur, objet, date) quand le mail sort de la fenêtre de relève —
    `mail_id` devient alors NULL. Une PJ non rangée dont le mail est sorti est oubliée.

    `statut` : a_proposer (l'IA ne l'a pas encore vue) | a_ranger (proposition faite, ou échouée :
    `erreur`) | en_cours (rangement demandé) | range | ignore | refuse (antivirus)."""

    __tablename__ = "mail_pieces"
    __table_args__ = (UniqueConstraint("mail_id", "partie", name="uq_mail_piece_partie"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    compte_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_comptes.id", ondelete="CASCADE"), nullable=False, index=True)
    mail_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_messages.id", ondelete="SET NULL"), index=True)
    partie: Mapped[str] = mapped_column(Text, nullable=False)
    nom: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str | None] = mapped_column(Text)
    taille: Mapped[int | None] = mapped_column(BigInteger)
    # D'où elle vient, recopié du mail : survit à sa sortie du cache.
    expediteur: Mapped[str | None] = mapped_column(Text)
    objet: Mapped[str | None] = mapped_column(Text)
    date_mail: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="a_proposer", index=True)
    sha256: Mapped[str | None] = mapped_column(Text)
    # Proposition de l'IA (contrat de `scan_proposition.valider_proposition`) + `deja` (même contenu déjà
    # dans la GED) et `proche` (texte presque identique, v1.240.0) — des informations, jamais des gestes.
    proposition: Mapped[dict | None] = mapped_column(JSONB)
    correction: Mapped[dict | None] = mapped_column(JSONB)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), index=True)
    chemin: Mapped[str | None] = mapped_column(Text)
    erreur: Mapped[str | None] = mapped_column(Text)
    range_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailModele(Base):
    """Un modèle de mail d'un utilisateur (plan mails, étape 16, 29/11/2026). Deux sortes de lignes :
    un modèle À SOI (`cle_defaut` vide), ou la version RETOUCHÉE d'un modèle par défaut du code
    (`cle_defaut` = sa clé). Supprimer une version retouchée = ↺ revenir au défaut. Texte brut avec
    marqueurs `[[PRENOM]]`… remplis à l'insertion (cf. `services/mail/modeles.py`)."""

    __tablename__ = "mail_modeles"
    __table_args__ = (UniqueConstraint("utilisateur_id", "cle_defaut", name="uq_mail_modele_defaut"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    cle_defaut: Mapped[str | None] = mapped_column(Text)
    nom: Mapped[str] = mapped_column(Text, nullable=False)
    objet: Mapped[str | None] = mapped_column(Text)
    texte: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())


class MailLien(Base):
    """Un rendez-vous ou une tâche créé DEPUIS un mail (plan mails/agenda, D5c / D6c).

    Relié par l'UID iCalendar de l'objet créé, qui survit aux synchronisations (la copie locale de
    l'agenda et des tâches est réécrite à chaque synchro, pas l'UID). L'objet et l'expéditeur du mail
    sont gardés ici : le cache des mails oublie un mail sorti de la fenêtre de relève, le lien reste
    lisible (`mail_id` passe alors à NULL)."""

    __tablename__ = "mail_liens"
    __table_args__ = (UniqueConstraint("utilisateur_id", "quoi", "uid", name="uq_mail_lien"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="CASCADE"), nullable=False, index=True)
    mail_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_messages.id", ondelete="SET NULL"), index=True)
    quoi: Mapped[str] = mapped_column(Text, nullable=False)          # « rdv » | « tache »
    uid: Mapped[str] = mapped_column(Text, nullable=False)           # UID iCalendar du RDV / de la tâche
    objet: Mapped[str | None] = mapped_column(Text)
    expediteur: Mapped[str | None] = mapped_column(Text)
    expediteur_nom: Mapped[str | None] = mapped_column(Text)
    # Étape 3 du traitement automatique : créé par Matothèque seule (pas par un clic), donc « proposé ».
    propose: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailDossier(Base):
    """Un dossier IMAP d'une boîte (plan mails-ecrire-boite, étape 1), relu par `LIST` à chaque relève.
    `nom` = nom serveur (UTF-7 modifié, tel quel) ; `chemin` / `libelle` = lisibles ; `usage` = attribut RFC 6154
    (inbox, trash, junk, archive, sent, drafts, flagged, all, important) ou NULL ; `selectionnable` = faux pour un
    dossier qui ne contient que des sous-dossiers (`\\Noselect`). Décision B5 : seuls les dossiers `suivi` sont
    relevés (la réception et le Spam toujours), chacun avec son suivi incrémental (`uidvalidity`, `dernier_uid`)."""

    __tablename__ = "mail_dossiers"
    __table_args__ = (UniqueConstraint("compte_id", "nom", name="uq_mail_dossier_nom"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    compte_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_comptes.id", ondelete="CASCADE"), nullable=False, index=True)
    nom: Mapped[str] = mapped_column(Text, nullable=False)
    delimiteur: Mapped[str | None] = mapped_column(Text)
    parent_nom: Mapped[str | None] = mapped_column(Text)
    libelle: Mapped[str | None] = mapped_column(Text)
    chemin: Mapped[str | None] = mapped_column(Text)
    usage: Mapped[str | None] = mapped_column(Text)
    selectionnable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    suivi: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rang: Mapped[int | None] = mapped_column(Integer)
    uidvalidity: Mapped[int | None] = mapped_column(BigInteger)
    dernier_uid: Mapped[int | None] = mapped_column(Integer)
    vu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailArchive(Base):
    """Un mail ARCHIVÉ dans la GED (plan mails-ecrire-boite, étape 2) : le `.eml` d'origine écrit sur le NAS,
    indexé comme un document. Une ligne par mail (unique) ; ce qu'il faut pour dire d'où il vient survit à la
    sortie du mail de la fenêtre de relève (`mail_id` passe à NULL). La fiche supprimée délie (`document_id` NULL).

    `statut` : en_cours (tâche en file) | archive | erreur (motif dans `erreur`, à refaire) | annule (quarantaine)."""

    __tablename__ = "mail_archives"
    __table_args__ = (UniqueConstraint("mail_id", name="uq_mail_archive_mail"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    compte_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_comptes.id", ondelete="CASCADE"), nullable=False, index=True)
    mail_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_messages.id", ondelete="SET NULL"), index=True)
    expediteur: Mapped[str | None] = mapped_column(Text)
    expediteur_nom: Mapped[str | None] = mapped_column(Text)
    objet: Mapped[str | None] = mapped_column(Text)
    date_mail: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    categorie: Mapped[str | None] = mapped_column(Text)
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="en_cours", index=True)
    dossier: Mapped[str | None] = mapped_column(Text)
    nom: Mapped[str | None] = mapped_column(Text)
    chemin: Mapped[str | None] = mapped_column(Text)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), index=True)
    sha256: Mapped[str | None] = mapped_column(Text)
    erreur: Mapped[str | None] = mapped_column(Text)
    archive_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MailAction(Base):
    """Une SUITE PRÉVUE pour un mail (plan mails-traitement-automatique, étape 1) : ce que Matothèque ferait
    seule d'après la catégorie et le statut proposé (ranger la pièce jointe sûre, créer la tâche, proposer le
    rendez-vous, préparer le brouillon, marquer traité), pourquoi, et avec quelle confiance.

    `etat` : prevue (sera faite quand le mode le permettra) | a_decider (confiance sous le seuil, ou cas
    nouveau : la personne tranche) | faite | annulee. `mode` au moment du calcul : a_blanc (rien ne sera
    exécuté : mode global à blanc, catégorie fermée ou boîte non ouverte) | actif. `cible` : la pièce jointe
    visée (`ranger_piece`), sinon vide — l'unicité (mail, action, cible) rend le calcul rejouable.
    `objet_lie` : ce qui a été créé (uid de tâche ou de rendez-vous, document) quand l'action est faite.
    La ligne survit au mail sorti de la fenêtre de relève (`mail_id` → NULL) : le journal reste lisible."""

    __tablename__ = "mail_actions"
    __table_args__ = (UniqueConstraint("mail_id", "action", "cible", name="uq_mail_action"),
                      Index("ix_mail_actions_compte_etat", "compte_id", "etat"))

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    compte_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_comptes.id", ondelete="CASCADE"), nullable=False)
    mail_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_messages.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    cible: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    raison: Mapped[str | None] = mapped_column(Text)
    confiance: Mapped[float | None] = mapped_column(Float)
    etat: Mapped[str] = mapped_column(Text, nullable=False, default="prevue", index=True)
    mode: Mapped[str] = mapped_column(Text, nullable=False, default="a_blanc")
    categorie: Mapped[str | None] = mapped_column(Text)
    objet: Mapped[str | None] = mapped_column(Text)            # objet du mail, gardé pour le journal
    expediteur: Mapped[str | None] = mapped_column(Text)
    objet_lie: Mapped[dict | None] = mapped_column(JSONB)
    decide_par: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    faite_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    annulee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MailDesabonnement(Base):
    """« Désabonné le … » (plan mails-ecrire-boite, étape 6) : une désinscription FAITE depuis une boîte, pour un
    expéditeur (adresse en minuscules). Sert à ne plus la reproposer, à l'afficher dans « Mes abonnements », et à
    proposer la liste noire quand une lettre revient `RETOUR_JOURS` jours plus tard.

    `mode` : un_clic (POST RFC 8058 par le serveur) | mailto (mail envoyé depuis la boîte) | lien (page ouverte par
    la personne, qui a dit l'avoir finie)."""

    __tablename__ = "mail_desabonnements"
    __table_args__ = (UniqueConstraint("compte_id", "expediteur", name="uq_mail_desabonnement"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    compte_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mail_comptes.id", ondelete="CASCADE"), nullable=False, index=True)
    utilisateur_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    expediteur: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str | None] = mapped_column(Text)
    desabonne_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
