"""
Contrôle d'accès de l'API — qui a le droit d'appeler quoi (plan d'authentification, étape 2)
=============================================================================================
UN SEUL endroit décide : ce module. Il est branché comme middleware sur TOUTE l'application
(`main.py`), donc avant la lecture du corps de la requête (un anonyme ne peut pas faire stocker un
envoi de 500 Mo) et sans dépendre de ce que chaque routeur a pensé à déclarer. Les routes ajoutées
demain, les docs OpenAPI, les 404 : tout passe par ici.

Ordre des contrôles quand `auth_active` est vrai :
  1. CSRF — écriture (POST/PUT/PATCH/DELETE) portant le cookie de session : l'origine doit être
     la nôtre (sinon 403) ;
  2. liste blanche stricte (correspondance EXACTE du chemin, jamais par préfixe) ;
  3. identité lue EN BASE (rôle et `bloque` relus au plus toutes les `TTL_SESSION_S` = 5 s, voir
     « Cache de session » plus bas) : la session du cookie, ou — en-tête `Authorization: Bearer` — un jeton d'automate (étape 4 :
     inconnu/révoqué/expiré = 401, `lecture` qui écrit = 403, jamais sur /api/auth/*) ;
  4. rôle : les routes classées « admin » exigent le rôle admin (sinon 403), pour un jeton comme
     pour une personne.
  5. menus fermés à la personne (plan menus par personne, étape 2) : une route d'un module fermé
     répond 403 `module_ferme` ; lus avec la session (même cache de 5 s), jamais pour un
     administrateur ni pour un jeton. Les routes COMMUNES (services/modules_acces.py) ne se ferment pas.
ÉCHEC FERMÉ : toute erreur de lecture (base indisponible…) répond 503, jamais « ouvert ».

Traçabilité (étape 5) : l'identité devient l'**auteur** de tout ce que la requête inscrit au journal
d'audit (`audit.definir_auteur`), et chaque écriture réussie — suppression, réglage, export… — y est
inscrite avec son auteur (`ecriture`), sauf les quelques POST qui ne modifient rien (`NON_TRACEES`).
Trois téléchargements en GET sont des exports et le sont aussi (`EXPORTS_GET`).

`auth_active` faux (défaut) : comportement historique, aucun refus, aucun auteur.

Accès de secours : `python -m outils.auth --suspendre 2h` (sur le LXC, jamais par l'API) écrit une
échéance en base ; tant qu'elle n'est pas dépassée le contrôle laisse passer. Elle est plafonnée à
`SUSPENSION_MAX` : une valeur corrompue ou posée à la main ne peut pas ouvrir l'API pour des années.
"""

import re
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.routing import Match

from config import get_settings
from logger import get_logger
from models.config import Config
from database import get_db
from models.auth import Utilisateur
from services import jetons_api, modules_acces, oidc_service, runtime_config, session_auth
from services.erreurs_metier import Conflit, Interdit, NonAuthentifie

log = get_logger(__name__)

ADMIN = "admin"
UTILISATEUR = "utilisateur"
#: Rôle « enfant » (plan accès par dossier, étape 1, 12/12/2026) : les droits d'un utilisateur, SAUF
#: les modules du foyer (`FERME_AUX_ENFANTS`). Lu d'un groupe DSM (`oidc_groupe_enfant`).
ENFANT = "enfant"
#: Les rôles d'une PERSONNE connectée. Un jeton d'automate n'est jamais « enfant ».
ROLES_PERSONNES = (ADMIN, UTILISATEUR, ENFANT)

# Sans session, et SEULEMENT ceux-là. `/api/passerelle/publish` n'est pas « ouverte » : elle exige
# son propre jeton Bearer (dépendance `projet_authentifie`), et n'est pas soumise au CSRF (pas de cookie).
LISTE_BLANCHE = frozenset({
    "/api/version", "/healthz",
    "/api/auth/login", "/api/auth/callback", "/api/auth/logout", "/api/auth/me",
    # Connexion par clé d'accès (passkey) : défi puis vérification. Le reste (`/api/auth/cles…`) exige une session.
    "/api/auth/cle/options", "/api/auth/cle/connexion",
    # Lien de connexion reçu par mail : demande, puis usage du lien. Le reste (`/api/auth/mail/…`) exige une session.
    "/api/auth/mail/demande", "/api/auth/mail/connexion",
    "/api/passerelle/publish",
    # Briefing lu par Home Assistant (D8) : SON jeton personnel (dépendance `personne_du_jeton`), ni
    # session ni jeton d'automate ; il n'ouvre que le briefing de sa personne — et, pour tous, les
    # échéances communes du foyer (`/foyer`, sans agenda, tâche ni mail).
    "/api/briefing/voix", "/api/briefing/foyer",
    # Rapports de violation de la CSP : le navigateur les envoie hors session. La route ne fait que journaliser
    # (5 champs, corps ≤ 8 Ko, limitée à 60/min) — routers/securite.py.
    "/api/securite/csp-rapport",
})
SANS_CSRF = frozenset({"/api/passerelle/publish", "/api/securite/csp-rapport"})

# Journal des écritures (étape 5). POST qui ne modifient rien : questions à l'IA, propositions,
# tests de connexion. `/api/auth/*` et les actions sur les tâches journalisent déjà elles-mêmes.
NON_TRACEES = frozenset({
    ("POST", "/api/assistant/pieces"), ("POST", "/api/assistant/question"),
    ("POST", "/api/rag/passages"), ("POST", "/api/rag/question"),   # questions des applis (plan RAG ouvert aux applis)
    ("POST", "/api/bookstack/suggest"), ("POST", "/api/generate/chat"),
    ("POST", "/api/prompts/relire"),
    ("POST", "/api/scan/{scan_id}/proposer"), ("POST", "/api/sources/test"),
    ("POST", "/api/connectors/{source_id}/test"), ("POST", "/api/scan/scanners/{scanner_id}/test"),
    ("POST", "/api/system/test/{service}"),
    # Prompts système : l'essai et la relecture n'enregistrent rien (A5).
    ("POST", "/api/system/prompts/{cle}/essayer"), ("POST", "/api/system/prompts/{cle}/relire"),
    ("POST", "/api/jobs/{job_id}/cancel"), ("POST", "/api/jobs/{job_id}/prioriser"),
    # Rendu du prompt final des consignes de référence : n'enregistre rien (A6).
    ("POST", "/api/consignes/{cle}/rendu"),
    # Rapport de violation CSP : journalisé par sa route, rien à tracer en plus.
    ("POST", "/api/securite/csp-rapport"),
})
PREFIXES_NON_TRACES = ("/api/auth/",)
EXPORTS_GET = frozenset({
    "/api/generate/compare/download/{job_id}", "/api/generate/fill-template/download/{job_id}",
    "/api/system/backups/{fichier}",
})


def a_tracer(methode: str, modele: str | None) -> bool:
    """Cette requête (réussie) doit-elle laisser une ligne « ecriture » au journal ?"""
    if modele is None or modele.startswith(PREFIXES_NON_TRACES):
        return False
    if methode == "GET":
        return modele in EXPORTS_GET
    return methode in METHODES_ECRITURE and (methode, modele) not in NON_TRACEES

# Jetons d'automates (étape 4) — PLAFOND, en plus du rôle et de la portée :
#  - un jeton `admin` n'atteint QUE ces routes admin (ex-« surveillance des dossiers » de n8n, retiré le 18/11/2026) : jamais la
#    config (qui redirigerait Ollama ou BookStack vers un tiers), les sauvegardes (dump complet), les
#    journaux, les sources ni la passerelle (qui fabrique d'autres jetons) ;
#  - aucun jeton n'atteint l'authentification ni les données personnelles du foyer.
ADMIN_POUR_JETON = ("/api/folders", "/api/folders/*")
# POST qui ne font que LIRE (une question à la GED) : ouverts aux jetons `lecture` — plan RAG ouvert aux
# applis (docs/plan-rag-applis.md, D4). Le périmètre de ce que le jeton voit est vérifié par la route.
LECTURE_PAR_POST = ("/api/rag/*",)
INTERDIT_AUX_JETONS = ("/api/auth/*", "/api/fiscalite/*", "/api/emploi-domicile/*", "/api/conges/*", "/api/maison/*",
                       # Mails (boîtes personnelles) et rangement (déplace des fichiers) : jamais par un
                       # automate — plan rangement + mails, décision d'architecture n° 1 (10/11/2026).
                       "/api/mail/*", "/api/inventaire/*", "/api/rangement/*",
                       # Comptes CalDAV/CardDAV (identifiants personnels, plan mails/agenda D1, 25/11/2026).
                       "/api/dav/*",
                       # Contacts (base commune du foyer, plan mails/agenda D4) : données personnelles.
                       "/api/contacts", "/api/contacts/*",
                       # Agenda unique (D5) : rendez-vous personnels, adresses iCal secrètes.
                       "/api/agenda/*",
                       # Tâches (D6) : listes personnelles (Home Assistant passe par CalDAV, pas par ici).
                       "/api/taches", "/api/taches/*",
                       # Rappels vocaux (D7) : réglages personnels + annonce sur les enceintes.
                       "/api/rappels/*",
                       # Briefing (D8) : le résumé personnel du jour (Home Assistant a son propre jeton).
                       "/api/assistant/briefing", "/api/assistant/briefing/*",
                       # PLAUD : réunions enregistrées (son et transcription).
                       "/api/plaud/*",
                       # NetSight : la clé de lecture d'une autre appli, et les comptes du NAS.
                       "/api/netsight/*",
                       # Téléchargements : le mot de passe de SeedMover, une autre appli.
                       "/api/telechargements/*",
                       # Recherche de médias : la clé d'API de lycostorrent, une autre appli.
                       "/api/medias/*")

# Jetons de POSTE (agent Go du rangement) — décision d'architecture n° 2 : un jeton de portée `agent`
# n'atteint QUE ce préfixe, et ce préfixe n'accepte QUE ces jetons (ni session, ni autre jeton).
# Le routeur de l'agent exige en plus `jetons_api.poste_authentifie`, car ce middleware laisse tout
# passer quand l'authentification est éteinte.
PREFIXE_AGENT = "/api/agent/*"

METHODES_ECRITURE = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Clé de la suspension de secours dans la table `config`. VOLONTAIREMENT absente de
# `runtime_config._DEFAULTS` : ni lue, ni écrite, ni listée par /api/system/config.
CLE_SUSPENSION = "auth_suspendue_jusqua"
SUSPENSION_MAX = timedelta(hours=24)

# ─── Classification des routes ────────────────────────────────────────────────
#
# (méthode ou "*", modèle de chemin, rôle requis). Le modèle est celui de la ROUTE (`/api/x/{id}`),
# pas le chemin reçu : la route est retrouvée par le routeur lui-même, donc aucun écart possible
# entre ce que le contrôle voit et ce que FastAPI exécute. « /* » à la fin = tout ce qui est
# dessous. PREMIÈRE règle qui correspond gagne : le spécifique AVANT le général.
#
# Une route qu'aucune règle ne couvre est traitée comme ADMIN (en cas de doute, fermé) ET fait
# échouer tests/test_auth_protection.py : on ne livre pas une route sans avoir décidé.
#
# Principe : « utilisateur » = ce que la décision n° 1 du plan accorde (GED, recherche, Créer,
# Dossiers, wiki). Tout ce qui configure, supprime pour de bon, lit des journaux, touche aux
# identifiants, aux sources, à la maintenance ou à des données personnelles sensibles est ADMIN.
# Les marques « prudence » signalent un classement admin par DOUTE (à assouplir si l'usage le demande).
REGLES: list[tuple[str, str, str]] = [
    # — Documentation de l'API : elle liste toute la surface d'attaque —
    ("*", "/api/docs", ADMIN), ("*", "/api/redoc", ADMIN), ("*", "/api/openapi.json", ADMIN),
    ("*", "/docs/oauth2-redirect", ADMIN),
    # /health expose les adresses internes des services (Tika, Ollama) — prudence.
    ("*", "/health", ADMIN),

    # — Système : quelques lectures/actions d'usage courant, tout le reste admin —
    ("GET", "/api/system/ia/status", UTILISATEUR),      # voyant « IA en pause » de l'en-tête
    ("GET", "/api/system/model-status", UTILISATEUR),   # modèle de rapport chargé ?
    ("GET", "/api/system/ia/destination", UTILISATEUR),  # bandeau « IA GECO » : destination de l'IA (lecture seule)
    ("POST", "/api/system/warm-model", UTILISATEUR),    # « Préparer le modèle » avant un rapport
    ("GET", "/api/system/nouveautes", UTILISATEUR),     # écran « Nouveautés » (clic sur le n° de version)
    # Prompts système (Paramètres › Prompts, A4-A5) : ils pilotent TOUTES les analyses suivantes →
    # administrateur seul. Explicite ici, même si la règle « /api/system/* » ci-dessous les couvre.
    ("*", "/api/system/prompts", ADMIN), ("*", "/api/system/prompts/*", ADMIN),
    ("*", "/api/system/*", ADMIN),   # config (GET aussi : réglages sensibles), sauvegardes, modèles
                                     # IA (pull/MAJ), diagnostic, antivirus, services (URLs) — prudence
    ("*", "/api/logs/*", ADMIN),     # journaux techniques
    ("*", "/api/audit", ADMIN), ("*", "/api/audit/*", ADMIN),   # journal d'activité

    # — Sources, connecteurs, doublons, réorganisation, passerelle : tout admin —
    ("*", "/api/sources", ADMIN), ("*", "/api/sources/*", ADMIN),         # identifiants SMB, indexation
    ("*", "/api/connectors", ADMIN), ("*", "/api/connectors/*", ADMIN),   # comptes cloud, OAuth
    ("*", "/api/folders", ADMIN), ("*", "/api/folders/*", ADMIN),         # dossiers surveillés + navigation disque
    ("*", "/api/duplicates", ADMIN), ("*", "/api/duplicates/*", ADMIN),   # quarantaine, suppression
    ("*", "/api/passerelle/projets", ADMIN), ("*", "/api/passerelle/projets/*", ADMIN),  # jetons des projets
    ("POST", "/api/passerelle/docs-cockpit/relever", ADMIN),   # relevé des dépôts du cockpit (BookStack)
    ("*", "/api/huggingface/*", ADMIN),                                    # catalogue de modèles (sortie internet)
    ("*", "/api/auth/utilisateurs", ADMIN), ("*", "/api/auth/utilisateurs/*", ADMIN),   # personnes : voir, déconnecter, bloquer
    ("*", "/api/auth/jetons", ADMIN), ("*", "/api/auth/jetons/*", ADMIN),               # jetons d'automates (scripts)
    ("*", "/api/auth/perimetre-ged/*", ADMIN),   # ce que l'écran « Périmètre GED » peut cocher (plan RAG ouvert aux applis)

    # Connexion par un lien reçu par mail : l'option = admin ; l'adresse = chacun la SIENNE.
    ("*", "/api/auth/mail/reglages", ADMIN), ("*", "/api/auth/mail/reglages/*", ADMIN),
    ("*", "/api/auth/mail/adresse", UTILISATEUR), ("*", "/api/auth/mail/adresse/*", UTILISATEUR),

    # Clés d'accès : chacun les SIENNES (la route exige une session et répond 404 sur celles d'un autre).
    ("*", "/api/auth/cles", UTILISATEUR), ("*", "/api/auth/cles/*", UTILISATEUR),

    # — Vie du foyer (intervenants à domicile, impôts, diffusion audio, congés) : ouverts au rôle
    #   utilisateur par décision du 31/10/2026 — c'est la vie commune du foyer. Les RÉGLAGES qui les
    #   font marcher (jeton Home Assistant, clé de chiffrement) restent sous /api/system → admin.
    ("*", "/api/emploi-domicile/*", UTILISATEUR),
    ("*", "/api/fiscalite/*", UTILISATEUR),
    ("*", "/api/maison/*", UTILISATEUR),
    ("*", "/api/conges/*", UTILISATEUR),

    # — Mails : réservés au foyer en v1 (décision D1 du 11/11/2026) — chacun ses boîtes, contrôlé par
    #   le module (`exiger_utilisateur`, 409 si l'auth est éteinte). Rangement : administrateur seul (D5).
    ("*", "/api/mail/*", UTILISATEUR),
    ("*", "/api/inventaire/*", ADMIN),
    # Doc des applications (plan-reception-doc-applications) : règles = réglage d'admin ; la page
    # « Documentation des applications » = consultation.
    ("*", "/api/regles-classement", ADMIN), ("*", "/api/regles-classement/*", ADMIN),
    ("*", "/api/tiers", ADMIN), ("*", "/api/tiers/*", ADMIN),   # factures des tiers (étape 1 : registre)
    ("GET", "/api/doc-applications", UTILISATEUR),
    ("*", "/api/rangement/*", ADMIN),
    # Agent de poste : classé admin pour le cas où le contrôle dédié (jeton `agent`) serait contourné.
    ("*", PREFIXE_AGENT, ADMIN),

    # — Documents : consultation et fiche = utilisateur ; maintenance, lots, suppression de l'index = admin —
    ("DELETE", "/api/documents/{document_id}", ADMIN),    # retire de l'index (embeddings perdus) — l'utilisateur passe par la corbeille
    ("POST", "/api/documents/analyze-batch", ADMIN),
    ("POST", "/api/documents/reenrich-batch", ADMIN),
    ("POST", "/api/documents/embed-batch", ADMIN),
    ("POST", "/api/documents/purge-duplicates", ADMIN),
    ("*", "/api/documents/maintenance/*", ADMIN),
    ("*", "/api/documents", UTILISATEUR), ("*", "/api/documents/*", UTILISATEUR),
    ("*", "/api/corbeille", UTILISATEUR), ("*", "/api/corbeille/*", UTILISATEUR),   # mise à la corbeille = réversible
    ("*", "/api/extract/*", UTILISATEUR),
    ("*", "/api/upload", UTILISATEUR), ("*", "/api/upload/*", UTILISATEUR),
    ("*", "/api/search", UTILISATEUR), ("*", "/api/search/*", UTILISATEUR),

    # — Tâches : lecture = utilisateur ; purge, démo, annulation = admin (prudence) —
    ("GET", "/api/jobs", UTILISATEUR), ("GET", "/api/jobs/stats", UTILISATEUR),
    ("GET", "/api/jobs/summary", UTILISATEUR),
    ("GET", "/api/jobs/{job_id}", UTILISATEUR),
    # File IA (02/11/2026) : voir pourquoi sa tâche attend, la faire passer devant, l'annuler. Les
    # deux actions ne visent que les tâches de « Créer » : la route le vérifie (lots = admin).
    ("GET", "/api/jobs/{job_id}/file", UTILISATEUR),
    ("POST", "/api/jobs/{job_id}/prioriser", UTILISATEUR),
    ("POST", "/api/jobs/{job_id}/cancel", UTILISATEUR),
    ("*", "/api/jobs/*", ADMIN),

    # — Rapports, prompts, templates, consignes : lecture = utilisateur ; modification = admin —
    ("GET", "/api/rapports", UTILISATEUR), ("GET", "/api/rapports/{rapport_id}", UTILISATEUR),
    ("*", "/api/rapports/*", ADMIN),                       # suppression de l'historique — prudence
    ("GET", "/api/prompts", UTILISATEUR), ("POST", "/api/prompts/relire", UTILISATEUR),
    ("*", "/api/prompts", ADMIN), ("*", "/api/prompts/*", ADMIN),   # gestion des presets (Paramètres) — prudence
    ("GET", "/api/templates", UTILISATEUR), ("GET", "/api/templates/*", UTILISATEUR),
    ("*", "/api/templates", ADMIN), ("*", "/api/templates/*", ADMIN),   # upload / suppression — prudence
    ("GET", "/api/consignes/{cle}", UTILISATEUR),
    ("POST", "/api/consignes/{cle}/rendu", UTILISATEUR),   # prompt final de la page Créer (A6) : n'enregistre rien
    ("*", "/api/consignes/*", ADMIN),                      # modifier les consignes des IA

    # — Scanner : usage courant = utilisateur ; réglages, profils, scanners = admin —
    ("*", "/api/scan/config", ADMIN),
    ("GET", "/api/scan/profils", UTILISATEUR), ("*", "/api/scan/profils", ADMIN), ("*", "/api/scan/profils/*", ADMIN),
    ("GET", "/api/scan/scanners", UTILISATEUR), ("*", "/api/scan/scanners", ADMIN), ("*", "/api/scan/scanners/*", ADMIN),
    ("*", "/api/scan/*", UTILISATEUR),

    # — Notes reMarkable : les carnets personnels de l'administrateur, et le mot de passe de sa tablette —
    ("*", "/api/remarkable/*", ADMIN),
    # — PLAUD : des réunions enregistrées, et la clé d'OpenPlaud —
    ("*", "/api/plaud/*", ADMIN),
    # — NetSight : les comptes et droits du NAS, et la clé de lecture d'une autre appli —
    ("*", "/api/netsight/*", ADMIN),
    # — Téléchargements : SeedMover piloté par Matothèque, avec son mot de passe —
    ("*", "/api/telechargements/*", ADMIN),
    # — Recherche de médias : lycostorrent piloté par Matothèque, avec sa clé d'API —
    ("*", "/api/medias/*", ADMIN),

    # — Notifications : la génération d'idées d'évolution est un réglage de fonctionnement — prudence —
    ("POST", "/api/notifications/idees/generer", ADMIN),
    ("*", "/api/notifications", UTILISATEUR), ("*", "/api/notifications/*", UTILISATEUR),

    # — Dossiers, wiki, liens : « Dossiers » et « wiki » de la décision n° 1 —
    ("POST", "/api/dossiers/seed/{cle}", ADMIN),           # réinstalle des données d'exemple — prudence
    # Relevé automatique de la veille : une sortie internet SANS CLIC, autorisée par un administrateur (D2).
    ("*", "/api/dossiers/veille/auto", ADMIN),
    ("PUT", "/api/dossiers/{ref}/veille/releve-auto", ADMIN),
    ("*", "/api/dossiers", UTILISATEUR), ("*", "/api/dossiers/*", UTILISATEUR),
    ("POST", "/api/wiki/index", ADMIN),                    # indexation du wiki
    ("*", "/api/wiki/propositions", ADMIN), ("*", "/api/wiki/propositions/*", ADMIN),  # valider les propositions
    ("*", "/api/wiki/*", UTILISATEUR),
    ("POST", "/api/links/scan", ADMIN),
    ("*", "/api/links", UTILISATEUR), ("*", "/api/links/*", UTILISATEUR),
    ("*", "/api/bookstack/*", UTILISATEUR),

    # — « Créer » : génération, export, présentations, projets, regroupements, médias, assistant —
    ("*", "/api/generate/*", UTILISATEUR),
    # Journal des questions à l'IA (plan RAG, B2) : chacun lit et efface LES SIENNES — la route filtre
    # par auteur ; l'administrateur voit et purge celles de tous.
    ("*", "/api/journal-questions", UTILISATEUR), ("*", "/api/journal-questions/*", UTILISATEUR),
    # Comptes CalDAV/CardDAV (plan mails/agenda, D1) : chacun ne voit que LES SIENS — la route filtre
    # par propriétaire et répond 404 sur le compte d'un autre.
    ("*", "/api/dav/comptes", UTILISATEUR), ("*", "/api/dav/comptes/*", UTILISATEUR),
    # Contacts (D4) : chacun ne voit que ceux de SES comptes DAV — 404 sur la fiche d'un autre.
    ("*", "/api/contacts", UTILISATEUR), ("*", "/api/contacts/*", UTILISATEUR),
    # Agenda unique (D5) : chacun ne voit que SES agendas — 404 sur ceux d'un autre.
    ("*", "/api/agenda/*", UTILISATEUR),
    # Tâches (D6) : chacun ne voit que SES listes — 404 sur celles d'un autre.
    ("*", "/api/taches", UTILISATEUR), ("*", "/api/taches/*", UTILISATEUR),
    # Rappels vocaux (D7) : chacun ses réglages (clé = la personne connectée).
    ("*", "/api/rappels/*", UTILISATEUR),
    ("*", "/api/export/*", UTILISATEUR),
    ("*", "/api/presentations", UTILISATEUR), ("*", "/api/presentations/*", UTILISATEUR),
    ("*", "/api/projets", UTILISATEUR), ("*", "/api/projets/*", UTILISATEUR),
    ("*", "/api/regroupements", UTILISATEUR), ("*", "/api/regroupements/*", UTILISATEUR),
    ("*", "/api/musique", UTILISATEUR), ("*", "/api/musique/*", UTILISATEUR),
    ("*", "/api/video", UTILISATEUR), ("*", "/api/video/*", UTILISATEUR),
    ("*", "/api/assistant/*", UTILISATEUR),
    # Questions des autres applis locales (jeton par appli, périmètre vérifié par la route) — plan RAG ouvert aux applis.
    ("*", "/api/rag/*", UTILISATEUR),
    # Apparence (thèmes des saisons) : chacun la sienne ; le défaut de la maison est vérifié par la route
    # elle-même (admin, ou poste local quand l'authentification est éteinte).
    ("*", "/api/apparence", UTILISATEUR), ("*", "/api/apparence/*", UTILISATEUR),
]


# Modules du foyer fermés au rôle « enfant » (décision D5 du plan accès par dossier) : impôts, emploi à
# domicile, maison, congés, mails, agenda, contacts, tâches, rappels, comptes DAV, Dossiers du foyer,
# corbeille (elle retire un document pour TOUT le monde), page Administration (aide à la déclaration).
# Tout le reste suit la règle « utilisateur » ; ce qu'un enfant VOIT des documents est réglé par la base.
# DÉDUIT du catalogue des modules (plan menus par personne, étape 1) : modules `adulte` + FOYER.
FERME_AUX_ENFANTS: tuple[str, ...] = modules_acces.ferme_aux_enfants()


def ferme_aux_enfants(modele: str) -> bool:
    return any(_correspond(m, modele) for m in FERME_AUX_ENFANTS)


_correspond = modules_acces.correspond


def classer(methode: str, modele: str) -> str | None:
    """Rôle requis pour une route (méthode + modèle de chemin), ou None si aucune règle ne la couvre."""
    methode = methode.upper()
    for m, motif, role in REGLES:
        if (m == "*" or m == methode) and _correspond(motif, modele):
            return role
    return None


def _modele_de_route(request: Request) -> str | None:
    """Modèle de chemin de la route que le routeur exécutera pour cette requête (None = aucune)."""
    scope = request.scope
    for route in request.app.router.routes:
        match, _ = route.matches(scope)
        if match == Match.FULL:
            return getattr(route, "path", None)
    return None


# ─── CSRF ─────────────────────────────────────────────────────────────────────

def origines_cors() -> list[str]:
    """Origines autorisées (CORS_ORIGINS, sinon valeurs de développement) — partagée avec le CORS de main.py."""
    env = get_settings().cors_origins
    if env:
        return [o.strip() for o in env.split(",") if o.strip()]
    return ["http://localhost:3001", "http://localhost:3003", "http://localhost:5173"]


def _origine(url: str) -> str:
    """`scheme://hôte[:port]` en minuscules, sans chemin ni « / » final."""
    p = urlsplit(url.strip())
    return f"{p.scheme}://{p.netloc}".lower() if p.scheme and p.netloc else ""


def origine_http(url: str) -> str | None:
    """Origine `http(s)://hôte[:port]` d'une URL, ou None (vide, relative, autre schéma)."""
    try:
        o = _origine(url or "")
    except ValueError:
        return None
    return o if o.startswith(("http://", "https://")) else None


def _origines_autorisees(request: Request) -> set[str]:
    """
    Origines acceptées pour une écriture authentifiée par cookie :
      - CORS_ORIGINS : en PROD, y mettre au minimum `https://ged.tclement.fr` et, tant que la route LAN
        existe, `http://192.168.42.83:3003` (schéma + hôte + PORT, sans « / » final) ;
      - l'origine de la requête elle-même, déduite de l'en-tête `Host` (port compris : nginx doit le
        transmettre, cf. `proxy_set_header Host $http_host`) et de `X-Forwarded-Proto` ;
      - l'origine de `oidc_redirect_uri` (adresse de référence TLS).
    Les deux dernières suffisent en pratique ; CORS_ORIGINS reste la liste explicite de secours.
    """
    ok = {_origine(o) for o in origines_cors()}
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if proto not in ("http", "https"):
        proto = request.url.scheme
    hote = request.headers.get("host")
    if hote:
        ok.add(f"{proto}://{hote}".lower())          # l'application elle-même
    ok.add(_origine(runtime_config.effective("oidc_redirect_uri")))   # adresse de référence (TLS)
    ok.discard("")
    return ok


def origine_ok(request: Request) -> bool:
    """
    La requête d'écriture vient-elle de l'application ? `Origin` décide s'il est présent ; sinon
    `Referer` ; sinon seul `Sec-Fetch-Site: same-origin` (envoyé par les navigateurs) suffit.
    `SameSite=Lax` seul ne protège pas des sites frères de tclement.fr.
    """
    autorisees = _origines_autorisees(request)
    origin = request.headers.get("origin")
    if origin is not None:
        return origin.strip().lower() in autorisees      # « null » n'y est jamais
    referer = request.headers.get("referer")
    if referer:
        return _origine(referer) in autorisees
    return request.headers.get("sec-fetch-site", "").strip().lower() == "same-origin"


# ─── Suspension de secours ────────────────────────────────────────────────────

def lire_echeance(valeur: str | None, maintenant: datetime | None = None) -> datetime | None:
    """Échéance valide (future, plafonnée) ou None. Toute valeur illisible = pas de suspension."""
    if not valeur:
        return None
    try:
        fin = datetime.fromisoformat(valeur.strip())
    except ValueError:
        return None
    if fin.tzinfo is None:
        fin = fin.replace(tzinfo=timezone.utc)
    now = maintenant or datetime.now(timezone.utc)
    if fin <= now or fin > now + SUSPENSION_MAX + timedelta(minutes=1):
        return None
    return fin


async def suspension_jusqua(db) -> datetime | None:
    """Fin de la suspension de secours si elle est active, sinon None (lue EN BASE, jamais en cache)."""
    valeur = (await db.execute(select(Config.valeur).where(Config.cle == CLE_SUSPENSION))).scalar_one_or_none()
    return lire_echeance(valeur)


# ─── Authentification éteinte : jamais en silence ─────────────────────────────

ALERTE_AUTH_ETEINTE = "authentification éteinte"


async def signaler_auth_eteinte(db) -> bool:
    """
    Au démarrage : si `auth_active` est faux, journalise un AVERTISSEMENT et notifie les administrateurs
    (une notification non lue par clé : deux workers qui démarrent n'en font qu'une). Rend vrai si
    l'authentification est éteinte. N'écrit rien et ne modifie rien d'autre : le défaut reste inchangé.
    """
    if oidc_service.auth_active():
        return False
    log.warning("Authentification ÉTEINTE (auth_active faux) : toute l'API est ouverte à qui joint le serveur")
    from services.notifier import Evenement, notifier
    await notifier(db, Evenement(
        type="auth_eteinte", cle="auth-eteinte", titre="Authentification éteinte",
        contenu=("L'authentification est éteinte : toute l'API est ouverte à quiconque joint le serveur. "
                 "Activez-la dans Paramètres › Authentification."),
        lien="/settings?section=set-authentification"))
    await db.commit()
    return True


# ─── Cache de session ─────────────────────────────────────────────────────────
#
# Amortisseur de LECTURE, pas une source de vérité : sans lui, chaque requête de l'API refaisait la
# jointure sessions_auth + utilisateurs (un écran en lance des dizaines). L'état reste EN BASE ; ce cache
# ne garde, PAR PROCESSUS, que le résultat d'une session reconnue valide, `TTL_SESSION_S` secondes.
#   - clé = empreinte SHA-256 du cookie (jamais le cookie lui-même) ; seules les sessions VALIDES sont
#     gardées (un refus est toujours relu, il ne coûte rien de plus) ;
#   - déconnexion et blocage invalident le process qui les traite (`invalider_session`,
#     `invalider_utilisateur`, appelés par routes/auth.py) : effet immédiat sur CE process ;
#   - l'AUTRE process API (uvicorn --workers 2) ne le sait pas : il peut servir la session jusqu'à
#     `TTL_SESSION_S` secondes de plus (5 s) — délai accepté, la base redevient la vérité ensuite. Le
#     rôle, relu « à chaque requête » à l'étape 2, l'est donc « au plus toutes les 5 s ».
# `TTL_SESSION_S = 0` désactive le cache (les tests de la suite le coupent par défaut, conftest).
TTL_SESSION_S = 5.0
CACHE_SESSIONS_MAX = 512


@dataclass(frozen=True)
class SessionEnCache:
    """Ce que le contrôle d'accès lit d'un utilisateur (`role`, `identifiant`…), sans lien à une session SQL."""
    id: UUID
    identifiant: str | None
    nom: str | None
    email: str | None
    role: str
    bloque: bool
    groupes: list[str] | None
    #: Menus fermés à la personne (plan menus par personne) ; toujours vide pour un administrateur.
    modules_fermes: frozenset[str] = frozenset()


_cache_sessions: dict[str, tuple[float, object]] = {}   # empreinte → (échéance, utilisateur)


def _horloge() -> float:
    return time.monotonic()


def vider_cache_sessions() -> None:
    _cache_sessions.clear()


def _lire_session_cache(empreinte: str):
    """L'utilisateur gardé pour cette empreinte, ou None (absent, périmé, cache coupé)."""
    if TTL_SESSION_S <= 0:
        return None
    gardee = _cache_sessions.get(empreinte)
    if gardee is None:
        return None
    if _horloge() >= gardee[0]:
        _cache_sessions.pop(empreinte, None)
        return None
    return gardee[1]


def _memoriser_session(empreinte: str, user) -> None:
    if TTL_SESSION_S <= 0:
        return
    maintenant = _horloge()
    if len(_cache_sessions) >= CACHE_SESSIONS_MAX:
        for cle in [k for k, (fin, _) in _cache_sessions.items() if fin <= maintenant]:
            _cache_sessions.pop(cle, None)
        while len(_cache_sessions) >= CACHE_SESSIONS_MAX:   # toujours plein : on retire la moins récemment posée
            _cache_sessions.pop(next(iter(_cache_sessions)))
    _cache_sessions.pop(empreinte, None)   # LRU : une clé reposée repasse en fin de dict (la plus récente)
    _cache_sessions[empreinte] = (maintenant + TTL_SESSION_S, user)


def invalider_session(empreinte: str) -> None:
    """Déconnexion : la requête suivante, sur ce process, relit la base (donc refuse)."""
    _cache_sessions.pop(empreinte, None)


def invalider_utilisateur(utilisateur_id) -> None:
    """Blocage, sessions coupées : toutes les sessions gardées de cette personne."""
    cible = str(utilisateur_id)
    for cle in [k for k, (_, u) in _cache_sessions.items() if str(getattr(u, "id", None)) == cible]:
        _cache_sessions.pop(cle, None)


async def _utilisateur_de_session(request: Request, db):
    """`(utilisateur, menus fermés)` de la session du cookie (cache puis base), ou `(None, ∅)`."""
    jeton = request.cookies.get(session_auth.COOKIE)
    empreinte = oidc_service.hacher_jeton(jeton) if jeton else None
    if empreinte is not None and (user := _lire_session_cache(empreinte)) is not None:
        return user, user.modules_fermes
    courante = await session_auth.session_valide(request, db)   # par attribut : le test d'échec fermé patche ce nom
    user = courante[1] if courante else None
    if user is None:
        return None, frozenset()
    from services import modules_fermes
    fermes = await modules_fermes.lire(db, user.id, user.role)   # rien n'est lu pour un administrateur
    if empreinte is not None:
        # Copie détachée : l'objet SQLAlchemy appartient à la session de CETTE requête (qui se ferme).
        _memoriser_session(empreinte, SessionEnCache(
            id=user.id, identifiant=user.identifiant, nom=user.nom, email=user.email,
            role=user.role, bloque=user.bloque, groupes=user.groupes, modules_fermes=fermes))
    return user, fermes


# ─── Le contrôle ──────────────────────────────────────────────────────────────

def role_appelant(request: Request) -> tuple[str, str]:
    """
    `(rôle, qui)` de l'appelant, posés par `controle_acces`. Authentification éteinte : rien n'est
    posé et tout le monde a les droits complets → admin.
    """
    user = getattr(request.state, "utilisateur", None)
    jeton = getattr(request.state, "jeton", None)
    if user is not None:
        return user.role, user.identifiant
    if jeton is not None:
        return jeton.role, f"jeton:{jeton.nom}"
    return ADMIN, "api"


def _refus(code: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=code, headers={"Cache-Control": "no-store"})


@asynccontextmanager
async def _session_base(request: Request):
    """Session de base du contrôle ; respecte `dependency_overrides[get_db]` (tests)."""
    from database import get_db
    fabrique = request.app.dependency_overrides.get(get_db, get_db)
    async with asynccontextmanager(fabrique)() as db:
        yield db


async def controle_acces(request: Request, call_next):
    """Middleware HTTP : voir l'en-tête du module."""
    request.state.utilisateur = None
    request.state.jeton = None
    request.state.modules_fermes = frozenset()
    chemin = request.scope["path"]

    # 0. Démarrage à froid : si les réglages n'ont JAMAIS pu être lus en base, on ignore si
    #    l'authentification est active (le défaut « faux » ouvrirait l'API) : refus, sauf sondes de vie.
    #    `reglages_frais` (middleware extérieur) retente la lecture toutes les 2 s.
    if not runtime_config._charge_reussi and chemin not in ("/healthz", "/api/version"):
        return _refus(503, "Réglages indisponibles")

    if not oidc_service.auth_active():
        return await call_next(request)
    methode = request.method.upper()

    # 1. CSRF : seulement pour une écriture authentifiée PAR COOKIE (un appel par jeton n'en porte pas).
    if (methode in METHODES_ECRITURE and chemin not in SANS_CSRF
            and request.cookies.get("matotheque_session") and not origine_ok(request)):
        log.warning("Écriture refusée : origine non autorisée", chemin=chemin, methode=methode)
        return _refus(403, "Origine de la requête non autorisée")

    # 2. Liste blanche : correspondance exacte.
    if chemin in LISTE_BLANCHE:
        return await call_next(request)

    # 3. Identité et suspension, lues en base. ÉCHEC FERMÉ. Un en-tête `Authorization: Bearer` = un
    #    automate (étape 4) : seul le jeton compte alors, le cookie éventuel est ignoré.
    bearer = jetons_api.lire_bearer(request)
    jeton = user = None
    fermes: frozenset[str] = frozenset()
    try:
        async with _session_base(request) as db:
            fin_suspension = await suspension_jusqua(db)
            if bearer is not None:
                jeton = await jetons_api.authentifier(db, bearer)
            else:
                user, fermes = await _utilisateur_de_session(request, db)
    except Exception as e:  # noqa: BLE001 — jamais « ouvert » sur une erreur
        log.error("Contrôle d'accès impossible — requête refusée", chemin=chemin, erreur=type(e).__name__)
        return _refus(503, "Authentification momentanément indisponible")
    request.state.utilisateur = user
    request.state.jeton = jeton
    request.state.modules_fermes = fermes   # lu par la cloche (routers/notifications.py)
    request.state.suspension = fin_suspension   # lu par l'activation de l'IA GECO (routers/system.py)
    from services import audit
    # Avant `call_next` : la tâche qui exécute la route hérite de ce contexte (étape 5).
    audit.definir_auteur(user.identifiant if user is not None
                         else f"jeton:{jeton.nom}" if jeton is not None else None)
    # Rôle de la SESSION (jamais celui d'un jeton : un automate n'est pas « administrateur » pour GECO).
    # Pendant une suspension de secours, AUCUN rôle : le contrôle d'accès est ouvert à tous, donc
    # personne n'est « administrateur » pour GECO — pas même la session d'un vrai administrateur.
    audit.definir_role(None if fin_suspension is not None
                       else user.role if user is not None else "jeton" if jeton is not None else None)

    if fin_suspension is not None:
        rep = await _executer_et_tracer(request, call_next, methode, _modele_de_route(request))
        rep.headers["X-Auth-Suspendue"] = fin_suspension.isoformat()
        return rep

    if bearer is not None:
        if jeton is None or jeton.role not in (ADMIN, UTILISATEUR):
            log.warning("Jeton d'automate refusé (inconnu, révoqué ou expiré)", chemin=chemin, methode=methode)
            return _refus(401, "Jeton invalide, expiré ou révoqué")
        # Jeton de poste : son préfixe, et rien d'autre ; le rôle ne s'applique pas (le routeur de
        # l'agent revérifie le jeton). Un autre jeton n'entre jamais dans ce préfixe.
        if jeton.portee == jetons_api.PORTEE_AGENT:
            if not _correspond(PREFIXE_AGENT, chemin):
                log.warning("Jeton de poste refusé hors de /api/agent", chemin=chemin, jeton=jeton.nom)
                return _refus(403, "Un jeton de poste n'atteint que /api/agent")
            return await _executer_et_tracer(request, call_next, methode, _modele_de_route(request))
        if _correspond(PREFIXE_AGENT, chemin):
            log.warning("Jeton refusé : /api/agent réservé aux jetons de poste", chemin=chemin, jeton=jeton.nom)
            return _refus(403, "Réservé aux jetons de poste")
        if any(_correspond(m, chemin) for m in INTERDIT_AUX_JETONS):
            log.warning("Jeton refusé : route hors de portée des automates", chemin=chemin, jeton=jeton.nom)
            return _refus(403, "Route hors de portée des jetons d'automates")
        if jeton.portee != "ecriture" and methode in METHODES_ECRITURE \
                and not (methode == "POST" and any(_correspond(m, chemin) for m in LECTURE_PAR_POST)):
            log.warning("Écriture refusée : jeton en lecture seule", chemin=chemin, methode=methode, jeton=jeton.nom)
            return _refus(403, "Jeton en lecture seule")
        role_appelant, qui = jeton.role, f"jeton:{jeton.nom}"
    else:
        if user is None or user.role not in ROLES_PERSONNES:
            return _refus(401, "Authentification requise")
        if _correspond(PREFIXE_AGENT, chemin):     # aucune session, même admin : c'est l'API des postes
            return _refus(403, "Réservé aux jetons de poste")
        role_appelant, qui = user.role, user.identifiant

    # 4. Rôle. Route inconnue du routeur (404/405) : l'identité suffit, il n'y a rien à protéger.
    modele = _modele_de_route(request)
    if modele is not None:
        role = classer(methode, modele) or ADMIN       # non classée = admin
        if role == ADMIN and jeton is not None and not any(_correspond(m, modele) for m in ADMIN_POUR_JETON):
            log.warning("Jeton refusé : route admin hors de portée des automates", chemin=modele, jeton=jeton.nom)
            return _refus(403, "Route hors de portée des jetons d'automates")
        if role == ADMIN and role_appelant != ADMIN:
            log.warning("Accès refusé : réservé aux administrateurs", chemin=modele, methode=methode,
                        identifiant=qui)
            return _refus(403, "Réservé aux administrateurs")
        if role_appelant == ENFANT and ferme_aux_enfants(modele):
            log.warning("Accès refusé : module fermé aux enfants", chemin=modele, methode=methode, identifiant=qui)
            return _refus(403, "Réservé aux adultes du foyer")
        # Menus fermés à CETTE personne (plan menus par personne, étape 2). `fermes` est vide pour un
        # administrateur et pour un jeton : rien ne change pour eux.
        if (ferme := modules_acces.module_ferme(modele, fermes)) is not None:
            log.warning("Accès refusé : menu fermé pour cette personne", chemin=modele, methode=methode,
                        identifiant=qui, module=ferme)
            return JSONResponse({"detail": "Ce menu n'est pas ouvert à votre compte", "code": "module_ferme",
                                 "module": ferme}, status_code=403, headers={"Cache-Control": "no-store"})

    # 5. Périmètre (plan accès par dossier, étape 3) : une PERSONNE non administratrice ne voit des documents
    #    que ce qui lui est ouvert — filtré par PostgreSQL (services/acces_base.py). Fermé par défaut : sans
    #    filtre vérifié, refus. Administrateurs et jetons d'automates : inchangés.
    if jeton is None and role_appelant != ADMIN:
        from services import acces_base
        if acces_base.personnes_refusees():
            log.error("Personne refusée : filtre d'accès dans la base non installé", identifiant=qui)
            return _refus(503, "Accès momentanément indisponible")
        marque = acces_base.perimetre.set(str(user.id))
        try:
            return await _executer_et_tracer(request, call_next, methode, modele)
        finally:
            acces_base.perimetre.reset(marque)
    return await _executer_et_tracer(request, call_next, methode, modele)


async def _executer_et_tracer(request: Request, call_next, methode: str, modele: str | None):
    """Exécute la route ; une écriture (ou un export) RÉUSSIE laisse une ligne au journal, avec l'auteur."""
    rep = await call_next(request)
    if rep.status_code < 400 and a_tracer(methode, modele):
        from services import audit
        # Le chemin réel (identifiants compris) dit QUOI ; jamais le corps de la requête (contenu).
        await audit.emit("ecriture", "success", acteur="api", cible=request.scope["path"],
                         message=f"{methode} {modele}", detail={"code": rep.status_code})
    return rep


# ─── Dépendances FastAPI (sorties des routeurs, étape 11 lot C) ───────────────
# Deux objets DISTINCTS : les tests surchargent `exiger_utilisateur` (agendas/contacts) et
# `exiger_utilisateur_mail` (boîtes mail) séparément.

def exiger_utilisateur(request: Request):
    """La personne connectée, ou 409 : un agenda est personnel, il faut savoir à qui il est."""
    qui = getattr(request.state, "utilisateur", None)
    if qui is None:
        raise Conflit((
            "Connectez-vous : les agendas et contacts sont personnels (authentification requise)."))
    return qui


def exiger_utilisateur_mail(request: Request):
    """La personne connectée, ou 409 : une boîte mail appartient à une personne, qui peut l'ouvrir à d'autres."""
    qui = getattr(request.state, "utilisateur", None)
    if qui is None:
        raise Conflit((
            "Connectez-vous : une boîte mail appartient à une personne, qui choisit avec qui la partager "
            "(authentification requise)."))
    return qui


async def admin_identifie(request: Request, db: AsyncSession = Depends(get_db)) -> Utilisateur:
    """
    Acteur de ces routes : un ADMIN identifié par SA session. Le middleware laisse tout passer quand
    l'authentification est éteinte ou suspendue (accès de secours) ; ces routes-ci exigent en plus une
    identité, pour que le journal sache QUI agit et que l'auto-blocage soit détectable.
    """
    user = await session_auth.utilisateur_courant(request, db)
    if user is None:
        raise NonAuthentifie("Authentification requise")
    if user.role != ADMIN:
        raise Interdit("Réservé aux administrateurs")
    return user
