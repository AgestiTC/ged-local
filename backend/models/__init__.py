"""Modèles SQLAlchemy — DocFlow AI"""

from models.document import Base, Document
from models.embedding import Embedding
from models.job import Job
from models.metadata import MetadonneeIA
from models.template import Template
from models.version import Version
from models.prompt import PromptPreset
from models.prompt_preset_version import PromptPresetVersion
from models.folder import DossierSurveille
from models.config import Config
from models.source import Source, SourcePartage
from models.rapport import Rapport
from models.projet import Projet, ProjetResultat
from models.audit import AuditEvent
from models.ia_echec import IAEchec
from models.file_ia_etat import FileIAEtat
from models.notification import Notification, NotificationPreference
from models.consigne import ConsigneVersion
from models.prompt_version import PromptVersion
from models.corbeille import Corbeille
from models.presentation import Presentation
from models.model_meta import ModelMeta
from models.reorg import ReorgMove, ReorgPlan
from models.document_link import DocumentLink
from models.publieur import ProjetPublieur
from models.publication import DepotDocEtat, Publication
from models.proposition_wiki import PropositionWiki
from models.publication_wiki import PublicationWiki  # noqa: E402 — page du wiki d'un document publié (25/12/2026)
from models.tiers import Tiers  # noqa: E402 — émetteurs de factures (plan factures-tiers, 26/12/2026)
from models.dossier import DossierThematique, Ressource
from models.vecteur_dossier import VecteurDossier  # noqa: E402 — ressources cherchables par le sens (plan GED-dossiers, lot 1)
from models.episode_podcast import EpisodePodcast, VecteurEpisode  # noqa: E402 — épisodes conservés et cherchables (plan GED-dossiers, lot 2)
from models.flux_rss import FluxRss, VeilleAbonnement, VeilleItem, VeilleLecture
from models.jalon import Jalon
from models.emploi_domicile import Contrat, Entretien, Intervenant, MoisTravaille
from models.scan import Scan, Scanner, ScanProfil
from models.regle_classement import RegleClassement
from models.auth import CleAcces, DefiWebauthn, JetonApi, JetonPerimetre, LienConnexion, OidcTentative, SessionAuth, Utilisateur
from models.acces import AccesModuleFerme, AccesOuverture  # noqa: E402 — ouvertures par personne (plan accès par dossier, étape 2), menus fermés (plan menus par personne)
from models.dav import DavCompte  # noqa: E402 — comptes CalDAV/CardDAV (plan mails/agenda, D1)
from models.contacts import ContactCache  # noqa: E402 — copie locale des carnets (plan mails/agenda, D4)
from models.agenda import AgendaEvenement, AgendaPublication, AgendaSource  # noqa: E402 — agenda unique (plan mails/agenda, D5)
from models.taches import Tache, TacheListe  # noqa: E402 — listes de tâches (plan mails/agenda, D6)
from models.rappels import RappelVocal  # noqa: E402 — rappels vocaux par HA (plan mails/agenda, D7)
from models.lecture_voix import LectureVoix  # noqa: E402 — lecture à voix haute des réponses de l'IA
from models.apparence import ApparenceUtilisateur  # noqa: E402 — barre ou menu, thème des saisons (par personne)
from models.briefing import Briefing, BriefingAcces  # noqa: E402 — briefing « tasse de café » (D8)
from models.mail import MailAction, MailArchive, MailCompte, MailCompteAcces, MailDesabonnement, MailDossier, MailLien, MailListeExpediteur, MailMessage, MailModele, MailPiece, MailTriExemple  # noqa: E402 — boîtes mail (plan mails, étapes 13-14 ; PJ M5 ; modèles étape 16 ; suites prévues)

from models.plan_classement import PlanAlbum, PlanLot, PlanNoeud, PlanProposition, PlanRegle, PlanSaga  # noqa: E402 — plan de classement (Rangement)
from models.rag_question import RagQuestion  # noqa: E402 — journal des questions (plan RAG, B2)
from models.rag_retour import RagRetour  # noqa: E402 — retours 👍/👎 sur les réponses (plan RAG, B3)
from models.fait_document import FaitDocument  # noqa: E402 — faits extraits par document, persistés (plan RAG, B6)
from models.document_infos import DocumentInfos, DocumentInfosChangement, DocumentInfosLot  # noqa: E402 — date, lieu, évènement (plan métadonnées en masse)
from models.photo_decision import PhotoDecision  # noqa: E402 — à qui sont les photos d'un dossier (plan photos, étape 3)
from models.fusion import FusionFiche  # noqa: E402 — journal de la fusion home → homes (plan partages, étape 5)
from models.regroupement import Regroupement  # noqa: E402 — regroupements de documents (déclare la table `regroupements`)
from models.plaud import PlaudAction, PlaudConnecteur, PlaudEnregistrement  # noqa: E402 — enregistrements PLAUD (OpenPlaud)
from models.netsight import NasReleve, NetsightConnecteur  # noqa: E402 — comptes et droits du NAS lus dans NetSight (plan Partages & droits)
from models.partages_cible import DroitCible, GroupeCible, LecteurCible, PartageCible, PartageCibleDossier  # noqa: E402 — la cible proposée (plan Partages & droits, étape 3)
from models.telechargements import SeedmoverConnecteur  # noqa: E402 — SeedMover piloté par Matothèque
from models.medias_recherche import LycoConnecteur, PlexTitre, PlexTitresReleve  # noqa: E402 — lycostorrent piloté (recherche) + cache Plex
from models.remarkable import RemarkableAppareil, RemarkableNote, RemarkablePage  # noqa: E402 — notes manuscrites (plan reMarkable)
from models.schema_migration import SchemaMigration  # noqa: E402 — registre des migrations de schéma (backend/migrations)

__all__ = [
    "Utilisateur",
    "CleAcces", "DefiWebauthn", "LienConnexion", "SessionAuth",
    "AccesOuverture",
    "AccesModuleFerme",
    "OidcTentative",
    "JetonApi", "JetonPerimetre",
    "Base",
    "Intervenant",
    "Entretien",
    "Contrat",
    "MoisTravaille",
    "Document",
    "Embedding",
    "Job",
    "MetadonneeIA",
    "Template",
    "Version",
    "PromptPreset",
    "PromptPresetVersion",
    "PromptVersion",
    "DossierSurveille",
    "Config",
    "Source",
    "SourcePartage",
    "Rapport",
    "AuditEvent",
    "IAEchec",
    "FileIAEtat",
    "Corbeille",
    "Presentation",
    "ModelMeta",
    "ReorgPlan",
    "ReorgMove",
    "DocumentLink",
    "ProjetPublieur",
    "Publication",
    "DossierThematique",
    "Ressource",
    "VecteurDossier",
    "EpisodePodcast", "VecteurEpisode",
    "FluxRss",
    "VeilleItem",
    "VeilleAbonnement", "VeilleLecture",
    "Jalon",
    "Scanner",
    "ScanProfil",
    "RegleClassement",
    "Scan",
    "PlanNoeud",
    "PlanRegle",
    "PlanProposition",
    "PlanLot",
    "RagQuestion",
    "RagRetour",
    "FaitDocument",
    "DocumentInfos", "DocumentInfosChangement", "DocumentInfosLot",
    "FusionFiche",
    "PhotoDecision",
    "Projet",
    "ProjetResultat",
    "Notification",
    "NotificationPreference",
    "ConsigneVersion",
    "PropositionWiki",
    "PublicationWiki",
    "Tiers",
    "DavCompte",
    "ContactCache",
    "AgendaSource",
    "AgendaPublication",
    "AgendaEvenement",
    "TacheListe",
    "Tache",
    "RappelVocal",
    "LectureVoix",
    "ApparenceUtilisateur",
    "Briefing",
    "BriefingAcces",
    "MailCompte",
    "MailCompteAcces",
    "MailMessage",
    "MailTriExemple",
    "MailAction",
    "MailListeExpediteur",
    "MailPiece",
    "MailModele",
    "MailLien",
    "MailArchive",
    "MailDesabonnement",
    "MailDossier",
    "PlanAlbum",
    "PlanSaga",
    "Regroupement",
    "PlaudAction", "PlaudConnecteur", "PlaudEnregistrement",
    "NasReleve", "NetsightConnecteur",
    "DroitCible", "GroupeCible", "LecteurCible", "PartageCible", "PartageCibleDossier",
    "SeedmoverConnecteur",
    "LycoConnecteur", "PlexTitre", "PlexTitresReleve",
    "RemarkableAppareil", "RemarkableNote", "RemarkablePage",
    "SchemaMigration",
    "DepotDocEtat",
]
