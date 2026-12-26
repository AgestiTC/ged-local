"""
Runtime config — surcharge à chaud des paramètres (URLs services, modèle défaut)
================================================================================
Les valeurs en base (table `config`) surchargent l'environnement (`settings`).
Un cache mémoire est chargé au démarrage et mis à jour à chaque écriture, pour
que les services (Tika, Ollama) lus par requête prennent l'effet immédiatement.
"""

import asyncio
import json
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from logger import get_logger
from models.config import Config
from services import pertinence  # défauts des seuils (n'importe runtime_config qu'à l'appel)

log = get_logger(__name__)
settings = get_settings()

def _default_extensions() -> str:
    """Liste d'extensions par défaut (la même que le watcher), en chaîne CSV."""
    from services.folder_watcher import EXTENSIONS_ACCEPTEES  # import local : évite le cycle
    return ",".join(sorted(EXTENSIONS_ACCEPTEES))


# Clés gérées + provenance du défaut (variable d'environnement / config)
_DEFAULTS = {
    # ── Authentification SSO (OpenID Connect, NAS Synology) — docs/plan-authentification.md ──
    # Tout en base, jamais en dur ni en variable d'environnement. `auth_active` faux = comportement
    # historique (aucune route protégée). Le secret client est chiffré (SECRET_KEYS).
    "oidc_issuer": lambda: "",
    "oidc_client_id": lambda: "",
    "oidc_client_secret": lambda: "",
    "oidc_redirect_uri": lambda: "https://ged.tclement.fr/api/auth/callback",
    "oidc_groupe_admin": lambda: "matotheque-admin",
    "oidc_groupe_utilisateurs": lambda: "matotheque-utilisateurs",
    "oidc_groupe_enfant": lambda: "matotheque-enfants",
    "auth_session_inactivite_heures": lambda: "12",
    "auth_session_max_jours": lambda: "7",
    "auth_active": lambda: "false",
    # Lien de connexion reçu par mail : éteint par défaut ; `compte` = boîte (id) d'un admin qui envoie.
    "auth_mail_active": lambda: "false",
    "auth_mail_compte": lambda: "",
    # Liste blanche des hôtes du LAN que le serveur a le droit de joindre (iCal, IMAP/SMTP, CalDAV) :
    # hôtes ou IP séparés par des virgules. Vide = tout le réseau local est refusé (anti-SSRF).
    # Pas un secret : visible en clair dans Paramètres.
    "reseau_hotes_autorises": lambda: "",
    # Proxys (adresses ou réseaux CIDR) dont l'en-tête X-Forwarded-For est cru pour la limite de connexion
    # par IP. Vide = on ne croit aucun en-tête : l'IP est celle du pair (le proxy, donc limite commune).
    "proxys_confiance": lambda: "",
    # INTERNE (jamais exposée ni modifiable par l'API) : émetteur auquel le secret client est lié.
    # Un secret n'est envoyé qu'à l'émetteur pour lequel il a été saisi (anti-exfiltration).
    "oidc_secret_emetteur": lambda: "",
    "tika_url": lambda: settings.tika_url,
    # Tika de REPLI, utilisé quand le principal ne répond pas (PC-GAME éteint). Vide = pas de repli.
    "tika_url_repli": lambda: "",
    # ComfyUI de PC-GAME (musique, ACE-Step). Vide = tuile « Créer une musique » non configurée.
    "comfyui_url": lambda: "",
    # Mémoire libre minimale sur la carte (Gio) pour lancer un morceau ; en dessous : « carte occupée ».
    "musique_vram_min_go": lambda: "8",
    # Proxy Voxtral de PC-GAME (dictée du scénario vidéo, mise en sommeil de Voxtral). Vide = sans dictée.
    "voxtral_proxy_url": lambda: "",
    # Identifiant de modèle envoyé au proxy Voxtral (protocole compatible OpenAI : « whisper-1 »).
    # Le proxy l'ignore mais le protocole l'exige ; clé dédiée pour ne plus l'écrire en dur.
    "voxtral_modele": lambda: "whisper-1",
    # Barème de l'emploi à domicile (Paramètres). Vide = contrôles désactivés.
    "bareme_smic_horaire": lambda: "",
    "bareme_minimum_garanti": lambda: "",
    "bareme_verifie_le": lambda: "",
    "ollama_url": lambda: settings.ollama_url,
    # Ollama DIRECT, sans passerelle — uniquement pour le téléchargement de modèles.
    #
    # Depuis la bascule vers AIGUILLEUR (28/09/2026), `ollama_url` désigne la passerelle. Or elle
    # ne relaie PAS `/api/pull` : c'est une décision de sa conception — le téléchargement de
    # modèles appartient à un updater dédié à egress restreint, pas au chemin d'inférence. Un pull
    # envoyé à la passerelle reçoit donc 404.
    #
    # Le défaut est la valeur d'ENVIRONNEMENT (`settings.ollama_url`), c'est-à-dire l'adresse
    # d'Ollama avant toute surcharge en base : sans rien régler, les pulls repartent d'eux-mêmes
    # vers Ollama en direct. Modifiable depuis Paramètres si Ollama déménage.
    "ollama_direct_url": lambda: settings.ollama_url,
    # Passerelle AIGUILLEUR, lue par le SEUL voyant d'état d'Ollama (`/status`). Vide = le voyant
    # sonde Ollama lui-même. Volontairement séparée d'`ollama_url` : les deux ne changent pas
    # ensemble (retour arrière de l'inférence en direct sans perdre le voyant).
    "aiguilleur_url": lambda: "",
    # Liste des modèles GECO (IA externe, LONG-COURRIER), en LECTURE SEULE : adresse d'une route
    # rendant `{"data":[{"id": …}]}`. Sert à AFFICHER ces modèles (non sélectionnables) à côté des
    # modèles locaux — aucun document ni prompt n'y part. Vide = rien n'est lu (aucun appel sortant).
    "modeles_externes_url": lambda: "",
    # Destination GLOBALE de l'IA INTERACTIVE : « local » (défaut) | « geco » (IA externe, par l'AIGUILLEUR).
    # Réservé à l'administrateur (passe par PUT /api/system/config) ; jamais les traitements de fond.
    "ia_destination": lambda: "local",
    # Modèle GECO utilisé par « Auto » quand ia_destination = geco (doit figurer dans la liste GECO).
    "geco_modele": lambda: "",
    # Bascule AUTOMATIQUE sur IA GECO quand PC-GAME est arrêté (19/12/2026, services/bascule_geco.py) :
    # « true » (défaut, demandé par Thomas) | « false ». Demandes interactives de l'administrateur seulement.
    "geco_bascule_auto": lambda: "true",
    # État de la bascule automatique, écrit par le worker (INTERNE) : horodatage ISO de la bascule en
    # cours (vide = pas de bascule), et relevés consécutifs (« down:2 », « up:1 », « refus »).
    "ia_bascule_auto": lambda: "",
    "ia_bascule_releves": lambda: "",
    # Délai de LECTURE (secondes) d'une réponse GECO ; le flux entier a 2× ce délai (borné [10, 3600]).
    "geco_timeout_s": lambda: "300",
    "default_model": lambda: settings.ollama_model_default,
    # Modèle vision (fallback OCR / description d'image quand Tesseract/Tika ne rend rien).
    # Défaut : qwen2.5vl:7b (le modèle vision du parc) ; glm-ocr, l'ancien défaut, est obsolète (catalogue).
    "vision_model": lambda: settings.ollama_model_ocr,
    "extensions": _default_extensions,
    # BookStack (wiki). Le secret est stocké chiffré (enc::…) ; le service le déchiffre.
    "bookstack_url": lambda: settings.bookstack_url,
    "bookstack_token_id": lambda: settings.bookstack_token_id or "",
    "bookstack_token_secret": lambda: settings.bookstack_token_secret or "",
    # HuggingFace (token API et/ou identifiant + mot de passe). Secrets chiffrés en base.
    # Stockage local uniquement — aucune requête réseau HF sans action confirmée par l'utilisateur.
    "huggingface_token": lambda: "",
    "huggingface_user": lambda: "",
    "huggingface_password": lambda: "",
    # Connecteurs cloud (OAuth) — identifiants d'app à créer par l'utilisateur
    # (Google Cloud Console / Dropbox App Console). Secrets chiffrés en base.
    # Le flux OAuth + connecteur seront branchés ensuite (cf. plan connecteurs cloud).
    "gdrive_client_id": lambda: "",
    "gdrive_client_secret": lambda: "",
    # URI de callback OAuth (doit correspondre EXACTEMENT à celle enregistrée dans Google Cloud).
    # Vide = déduite de la requête (dev). À renseigner en prod (derrière un proxy).
    "oauth_redirect_uri": lambda: "",
    "dropbox_app_key": lambda: "",
    "dropbox_app_secret": lambda: "",
    # Transcription audio (parole → texte). Serveur local exposant l'API compatible OpenAI
    # `/v1/audio/transcriptions` (faster-whisper-server, LocalAI…). URL vide = désactivé.
    # La clé d'API (souvent inutile en local) est chiffrée en base.
    "transcription_url": lambda: "",
    "transcription_model": lambda: "Systran/faster-whisper-large-v3",
    # Modèle de transcription d'IA GECO, relayé par l'AIGUILLEUR (demandes faites à l'écran seulement).
    "transcription_geco_modele": lambda: "RedHatAI/Voxtral-Small-24B-2507-FP8-dynamic",
    "transcription_langue": lambda: "fr",
    "transcription_api_key": lambda: "",
    # Seuils du gate de pertinence de la recherche (cosinus absolu) — cf. services/pertinence.py.
    # Calibrés sur le corpus dev ; à re-valider sur le corpus NAS.
    "search_cos_haut": lambda: str(pertinence.SEUIL_HAUT_DEFAUT),
    "search_cos_bas": lambda: str(pertinence.SEUIL_BAS_DEFAUT),
    # Modèle par USAGE (routage dynamique) : JSON {usage: modele}. Ex. {"rapport": "...",
    # "enrichissement": "...", "embeddings": "...", "vision": "...", "resume_modele": "..."}.
    # Home Assistant (LAN) — diffusion d'un média sur une enceinte. Le jeton est un
    # PASSE-PARTOUT côté HA (accès à toute son API) : chiffré en base, jamais en clair.
    # Boîte à scans : dossier (logique) où les scanners déposent leurs PDF — `smb://hote/partage/Scans`
    # ou chemin local sous la racine documents. Vide = seule la capture eSCL alimente la boîte.
    "scan_boite_chemin": lambda: "",
    # Mailjet — mailing, offre gratuite (25/11/2026) : clé API + clé secrète (chiffrée).
    # Application Microsoft (Entra / Azure) pour les boîtes 365 / Exchange / Outlook.com (étape 13 bis) :
    # réglée UNE fois par l'administrateur ; chaque utilisateur connecte ensuite SA boîte par OAuth.
    # `ms_oauth_tenant` : ID d'annuaire, ou « organizations » / « common » (multi-locataire).
    # Relève des boîtes mail (étape 14) : toutes les N minutes ; 0 = coupée (bouton « Relever » seul).
    "mail_releve_minutes": lambda: "5",
    # Traitement automatique des mails (plan mails-traitement-automatique, étape 1) : `eteint` (rien n'est
    # calculé) | `a_blanc` (les suites prévues sont écrites et montrées, rien n'est fait) | `actif` (exécution,
    # étape 2 et suivantes — seulement pour les catégories ouvertes ET les boîtes ouvertes par leur personne).
    "mail_auto_mode": lambda: "eteint",
    "mail_auto_categories": lambda: "",          # catégories ouvertes à l'exécution (A1), séparées par des virgules
    "mail_auto_seuil": lambda: "0.8",            # confiance minimale d'une suite ; en dessous : « à décider »
    # Archivage d'un mail (.eml) dans la GED (plan mails-ecrire-boite, étape 2, B7) : racine sur le NAS
    # (`smb://hote/partage/dossier`) ou dossier local sous la racine documents ; le mail va dans
    # `<racine>/Mails/<Catégorie>/<AAAA>`. Vide = à côté des PJ rangées, sinon choix à la main.
    "mail_archive_racine": lambda: "",
    # Suites qui ÉCRIVENT (plan mails-ecrire-boite, étape 5) — deux interrupteurs À PART du mode : éteints, ces
    # suites n'existent pas. `ecrire_boite` = classer dans les dossiers du serveur (vers un dossier déjà utilisé à la
    # main pour la catégorie, B3) + corbeille (indésirables confirmés 7 j, lettres d'info traitées 90 j, B2) + purge de
    # la corbeille à N jours (0 = jamais) ; `archiver` = `.eml` dans la GED pour les catégories listées (B7).
    "mail_auto_ecrire_boite": lambda: "0",
    "mail_auto_archiver": lambda: "0",
    "mail_auto_classer_categories": lambda: "",
    "mail_auto_archiver_categories": lambda: "factures,banque,sante,administratif",
    "mail_auto_corbeille_jours": lambda: "30",
    "ms_oauth_client_id": lambda: "",
    "ms_oauth_tenant": lambda: "organizations",
    "ms_oauth_client_secret": lambda: "",
    "ms_oauth_redirect_uri": lambda: "",
    "mailjet_api_key": lambda: "",
    "mailjet_api_secret": lambda: "",
    "ha_url": lambda: "",
    "ha_token": lambda: "",
    # Plex (LAN) : titres des épisodes pour le Rangement — lecture seule.
    "plex_url": lambda: "",
    "plex_token": lambda: "",
    # Synology Photos : l'adresse que la famille ouvre dans son navigateur. Un simple lien : Matothèque ne l'appelle jamais.
    "synology_photos_url": lambda: "",
    "usage_models": lambda: "{}",
    # Thèmes des saisons (plan docs/plan-navbar-themes-saisons.md) : apparence par défaut de la maison (JSON
    # PreferencesApparence, fixé par l'admin dans Système › Apparence) et choix de l'IA de la nuit (étape 7,
    # {jour, theme, raison}). Gérés par /api/apparence, pas par l'écran générique des Paramètres.
    "apparence_defaut": lambda: "",
    "theme_ia_choix": lambda: "",
    # Choix nocturne du thème par l'IA locale (services/theme_ia.py) : « false » le coupe (calendrier seul).
    "theme_ia_actif": lambda: "true",
    "theme_ia_heure": lambda: "23:30",
    # Dossiers thematiques — Parents : date du TERME (AAAA-MM-JJ). Ancre du retroplanning
    # du dossier « Devenir parent » : toutes les fenetres de mois se calculent depuis elle.
    # Vide = planning affiche sans dates (rangs de mois seulement), jamais en erreur.
    "parents_date_terme": lambda: "",
    # « Vos coordonnées » (Paramètres) — l'expéditeur des courriers, l'en-tête d'un contrat. ABSENTES
    # d'ici jusqu'au 25/11/2026 : `set_many` ignore toute clé inconnue, l'écran répondait « Enregistré »
    # et rien n'était gardé (vu en branchant la tuile « Courrier / mail »).
    "profil_nom": lambda: "",
    "profil_adresse": lambda: "",
    "profil_code_postal": lambda: "",
    "profil_ville": lambda: "",
    "profil_telephone": lambda: "",
    "profil_email": lambda: "",
    # Sauvegarde AUTOMATIQUE de la base (pg_dump) par le worker. Intervalle en heures (0 = désactivé),
    # et nombre de sauvegardes conservées (purge des plus anciennes ; ~0,6-1,5 Go l'unité).
    "backup_auto_heures": lambda: "3",
    # Cloche : bilan « idées d'évolution » tiré des instructions complémentaires (11/10/2026).
    # mensuel | trimestriel | desactive.
    "notif_idees_frequence": lambda: "mensuel",
    "backup_retention": lambda: "8",
    # Sauvegardes CHIFFRÉES (09/12/2026, services/backup_chiffrement.py) : INTERNES, jamais exposées
    # ni modifiables par /system/config — elles passent par /system/backups/protection, qui vérifie
    # la phrase. La phrase elle-même n'est stockée nulle part.
    "backup_chiffre": lambda: "false",
    "backup_cle_publique": lambda: "",
    "backup_cle_privee": lambda: "",
    # Purge AUTOMATIQUE de l'historique des rapports : supprime ceux de plus de N jours (0 = jamais).
    # Appliquée par le worker (une fois par jour). Réglable dans Paramètres.
    "rapports_purge_jours": lambda: "0",
    # Durée de conservation du journal d'audit (audit_events), en jours. 0 = tout garder : effacer
    # des traces est irréversible, c'est donc un choix de l'utilisateur, jamais un défaut.
    # Mesuré le 29/09/2026 : ~1 400 événements/jour, ~170 Mo/an.
    "audit_retention_jours": lambda: "0",
    # Conservation du journal des questions posées à l'IA sur les documents (plan RAG, B2), en jours.
    # 180 par défaut (décision Q3 du 13/11/2026) ; 0 = tout garder. Purgé par le worker.
    "rag_questions_retention_jours": lambda: "180",
    # Le classement apprend des retours 👍/👎 sur les sources (plan RAG, B4). Éteint par défaut : le
    # plan ne le garde que si la mesure B0 montre un gain. « 1 » = allumé.
    "rag_apprentissage": lambda: "0",
    # Réponses validées (👍 ou corrigées) proposées pour une question proche (plan RAG, B5). « 0 » = coupé.
    "rag_fiches": lambda: "1",
    # Scans (plan phase 5) : confiance à partir de laquelle une proposition de rangement de l'IA est
    # « sûre » et entre dans « Valider les propositions sûres ». 0,8 par défaut (Thomas, 25/11/2026).
    "scan_seuil_sure": lambda: "0.8",
    # Taille MAX d'un fichier rapatrié en temporaire pour extraction (Mo). Au-delà, le fichier est
    # RÉFÉRENCÉ sans être téléchargé : un ZIP de 8,9 Go avait saturé le disque du LXC (incident 21/07).
    "index_taille_max_mo": lambda: "2048",
    # Concurrence du worker de jobs, réglable À CHAUD (Paramètres → aucun redéploiement). Deux
    # budgets : `gpu` = tâches Ollama (LLM/vision/embeddings) — plafond bas car VRAM limitée (RTX
    # 4080 16 Go, Ollama sérialise) ; `io` = réseau/disque (synchro NAS, réorganisation) — slots EN
    # PLUS qui tournent à côté du GPU. Le worker les relit toutes les ~10 s.
    "concurrence_gpu": lambda: "2",
    "concurrence_io": lambda: "3",
    # PAUSE de l'IA : « 1 » = le worker ne réclame plus de tâches GPU (Ollama) — enrichissement,
    # analyse, vision, embeddings… Libère Ollama pour un autre usage (ex. projet FOULEE). Les tâches
    # I/O (synchro, réorganisation) continuent. Réglable à chaud depuis Paramètres › Maintenance.
    "ia_pause": lambda: "0",
    # Délai MAXIMAL (minutes) qu'une étape du traitement des documents (contenu / enrichissement /
    # embeddings) garde la carte quand les autres attendent. Au-delà, le worker change d'étape.
    # Borné [1, 240] par `job_worker.delai_etape` (plan docs/plan-lots-ia-par-modele.md, étape 3).
    "lots_ia_etape_delai_min": lambda: "20",
    # PLAGE HORAIRE des lots IA (plan lots IA, étape 4) : « HH:MM », heure de Paris. Les deux vides =
    # lots autorisés en permanence — c'est le défaut : rien ne change tant que l'administrateur ne
    # choisit pas une plage. Hors plage, le worker applique la logique de la pause IA : « Créer », le
    # chat et la recherche restent servis. Une plage à cheval sur minuit est gérée (22:00 → 06:00).
    # Rattrapage de nuit (remplace n8n « réindexation », 18/11/2026) : « HH:MM » heure de Paris,
    # vide = coupé ; plafond = documents remis en file PAR VOLET et par nuit.
    "rattrapage_nuit_heure": lambda: "02:00",
    "rattrapage_nuit_plafond": lambda: "100",
    # Lecture de la date et de la position des photos (services/rangement/lecture_photos.py) : photos par nuit, 0 = coupé.
    "photos_lecture_heure": lambda: "02:30",
    "photos_lecture_plafond": lambda: "60000",
    # Remplissage de `documents.texte_len` (étape 15) : lent à dessein (réécrit les GIN, beaucoup de WAL).
    "texte_len_lot": lambda: "1000",
    "texte_len_pause_s": lambda: "10",
    "texte_len_remplissage": lambda: "0",   # "0" = arrêté (défaut) ; "1" l'active
    # Réindexation automatique du wiki BookStack (03/12/2026) : chaque nuit à l'heure dite (Paris), si active.
    "wiki_reindex_actif": lambda: "true",
    "wiki_reindex_heure": lambda: "03:30",
    # VEILLE — relevé automatique des flux (plan-veille-thematique, D2/D3) : interrupteur GÉNÉRAL, éteint par
    # défaut (sortie internet sans clic), et intervalle en heures. Écrits par `PUT /api/dossiers/veille/auto`.
    "veille_auto_active": lambda: "false",
    "veille_auto_heures": lambda: "6",
    "lots_ia_plage_debut": lambda: "",
    "lots_ia_plage_fin": lambda: "",
    # INVENTAIRE (module Rangement, étape 4 du plan rangement + mails) — bornes et lecture dans
    # `services/rangement/reglages.py`, écriture par `PUT /api/inventaire/reglages`. Fenêtre de nuit
    # en heures locales (début inclus, fin exclue, peut passer minuit, début = fin : toute la journée).
    "inventaire_intervalle_min": lambda: "60",     # 0 = pas de scan automatique (le manuel reste)
    "inventaire_heure_debut": lambda: "1",
    "inventaire_heure_fin": lambda: "6",
    "inventaire_delai_min_heures": lambda: "20",
    "inventaire_profondeur_instantane": lambda: "3",
    "inventaire_instantanes_gardes": lambda: "90",
    "inventaire_pause_ms": lambda: "0",
    "inventaire_exclusions": lambda: "",            # motifs fnmatch, virgules ou retours à la ligne
    "inventaire_pbs_chemins": lambda: "",           # datastores de sauvegarde, jamais parcourus
    # Seul dossier sous lequel un emplacement peut être déclaré : le montage du NAS dans le worker
    # (lecture seule à l'étape 4 — D4, relevé du 13/11/2026).
    "inventaire_racine_autorisee": lambda: "/mnt/media",
    # Agent de poste (étape 5) : contact toutes les N minutes ; lecture maximale par jour et par PC
    # pour les empreintes (un PC sert aussi à travailler) ; taille minimale d'un fichier pris en
    # compte pour les copies multiples.
    "inventaire_agent_intervalle_min": lambda: "15",
    "inventaire_agent_lecture_max_go_jour": lambda: "20",
    "inventaire_copies_taille_min_mo": lambda: "1",
    # Copies sur disque (étape 6) : volume relu au plus par nuit sur le NAS pour les empreintes ; la
    # recherche reprend la nuit suivante là où elle s'est arrêtée.
    "inventaire_copies_limite_nuit_go": lambda: "200",
    # Règles de nommage (Rangement, 16/11/2026) : JSON {catégorie: {actif, format}} ; vide = défauts
    # (services/rangement/nommage.py). Ne sert qu'aux statistiques des noms : rien n'est renommé.
    "rangement_nommage": lambda: "",
    # PREWARM : le worker garde-t-il le modèle de RAPPORT résident en VRAM ? Défaut = activé
    # (plus de variable d'environnement : la base porte le choix). Réglable à chaud : sur un GPU PARTAGÉ (JARVIS/FOULEE), garder un modèle
    # épinglé prive les autres de VRAM ; si le modèle de rapport est petit (rechargement à froid rapide),
    # mieux vaut souvent le désactiver. Voir la note VRAM PC-GAME.
    "prewarm_enabled": lambda: "0",   # coupé par défaut depuis le 29/09/2026 (évictions nocturnes) ; activable en base
    # Liens de la page Administration : JSON [{section, label, url}]. Gérés dans Paramètres.
    "admin_links": lambda: json.dumps([
        {"section": "Médical", "label": "Doctolib", "url": "https://www.doctolib.fr"},
        {"section": "Médical", "label": "Mon espace santé", "url": "https://www.monespacesante.fr"},
        {"section": "Gouv", "label": "Impôts", "url": "https://www.impots.gouv.fr"},
        {"section": "Gouv", "label": "ANTS", "url": "https://ants.gouv.fr"},
    ], ensure_ascii=False),
    # Catalogue de services publics ACTIVABLES d'un clic dans l'éditeur de liens Administration :
    # JSON [{section, label, url}]. Piloté par la config (rechargeable / extensible sans rebuild du
    # front). Un service déjà présent dans `admin_links` est détecté par hôte et affiché « activé ».
    "admin_catalogue": lambda: json.dumps([
        {"section": "Gouv", "label": "Service-Public.fr", "url": "https://www.service-public.fr"},
        {"section": "Gouv", "label": "Impôts", "url": "https://www.impots.gouv.fr"},
        {"section": "Gouv", "label": "ANTS — carte grise / permis", "url": "https://ants.gouv.fr"},
        {"section": "Gouv", "label": "FranceConnect", "url": "https://franceconnect.gouv.fr"},
        {"section": "Gouv", "label": "Légifrance", "url": "https://www.legifrance.gouv.fr"},
        {"section": "Gouv", "label": "Mon Compte Formation", "url": "https://www.moncompteformation.gouv.fr"},
        {"section": "Gouv", "label": "ANTAI — avis de contravention", "url": "https://www.antai.gouv.fr"},
        {"section": "Gouv", "label": "Amendes", "url": "https://www.amendes.gouv.fr"},
        {"section": "Gouv", "label": "Chèque énergie", "url": "https://chequeenergie.gouv.fr"},
        {"section": "Gouv", "label": "Mes Droits Sociaux", "url": "https://www.mesdroitssociaux.gouv.fr"},
        {"section": "Gouv", "label": "Géoportail", "url": "https://www.geoportail.gouv.fr"},
        {"section": "Gouv", "label": "Cadastre", "url": "https://www.cadastre.gouv.fr"},
        {"section": "Gouv", "label": "Cartes (cadastre / plans)", "url": "https://cartes.gouv.fr/explorer-les-cartes/"},
        {"section": "Gouv", "label": "data.gouv.fr", "url": "https://www.data.gouv.fr"},
        {"section": "Gouv", "label": "Démarches simplifiées", "url": "https://www.demarches-simplifiees.fr"},
        {"section": "Gouv", "label": "Justice.fr", "url": "https://www.justice.fr"},
        {"section": "Gouv", "label": "Éducation nationale", "url": "https://www.education.gouv.fr"},
        {"section": "Médical", "label": "Mon espace santé", "url": "https://www.monespacesante.fr"},
        {"section": "Médical", "label": "Ameli — Assurance Maladie", "url": "https://www.ameli.fr"},
    ], ensure_ascii=False),
    # Dictionnaire d'acronymes : JSON [{sigle, definition}]. Sert à la normalisation de CASSE
    # des tags/catégories (ces sigles sont forcés en MAJUSCULES). Éditable dans Paramètres.
    "acronymes": lambda: json.dumps([
        {"sigle": "IBAN", "definition": "International Bank Account Number — identifiant de compte bancaire"},
        {"sigle": "RIB", "definition": "Relevé d'Identité Bancaire"},
        {"sigle": "CV", "definition": "Curriculum Vitae"},
        {"sigle": "DPGF", "definition": "Décomposition du Prix Global et Forfaitaire (marchés / BTP)"},
        {"sigle": "TVA", "definition": "Taxe sur la Valeur Ajoutée"},
        {"sigle": "HT", "definition": "Hors Taxes"},
        {"sigle": "TTC", "definition": "Toutes Taxes Comprises"},
        {"sigle": "SIRET", "definition": "Système d'Identification du Répertoire des Établissements"},
        {"sigle": "SIREN", "definition": "Système d'Identification du Répertoire des Entreprises"},
        {"sigle": "RCS", "definition": "Registre du Commerce et des Sociétés"},
        {"sigle": "RGPD", "definition": "Règlement Général sur la Protection des Données"},
        {"sigle": "CDD", "definition": "Contrat à Durée Déterminée"},
        {"sigle": "CDI", "definition": "Contrat à Durée Indéterminée"},
        {"sigle": "SARL", "definition": "Société À Responsabilité Limitée"},
        {"sigle": "SAS", "definition": "Société par Actions Simplifiée"},
        {"sigle": "SASU", "definition": "Société par Actions Simplifiée Unipersonnelle"},
        {"sigle": "URSSAF", "definition": "Union de Recouvrement des cotisations de Sécurité Sociale et d'Allocations Familiales"},
        {"sigle": "CAF", "definition": "Caisse d'Allocations Familiales"},
        {"sigle": "CPAM", "definition": "Caisse Primaire d'Assurance Maladie"},
        {"sigle": "EDF", "definition": "Électricité de France"},
        {"sigle": "SNCF", "definition": "Société Nationale des Chemins de fer Français"},
        {"sigle": "HTML", "definition": "HyperText Markup Language"},
        {"sigle": "CSS", "definition": "Cascading Style Sheets"},
        {"sigle": "PHP", "definition": "PHP: Hypertext Preprocessor"},
        {"sigle": "SQL", "definition": "Structured Query Language"},
        {"sigle": "XML", "definition": "eXtensible Markup Language"},
        {"sigle": "JSON", "definition": "JavaScript Object Notation"},
        {"sigle": "API", "definition": "Application Programming Interface"},
        {"sigle": "URL", "definition": "Uniform Resource Locator"},
        {"sigle": "PV", "definition": "Procès-Verbal"},
        {"sigle": "RH", "definition": "Ressources Humaines"},
    ], ensure_ascii=False),
}

# Clés dont la valeur est un secret : à chiffrer en écriture, à masquer en lecture.
SECRET_KEYS = {"bookstack_token_secret", "huggingface_token", "huggingface_password",
               "gdrive_client_secret", "dropbox_app_secret", "transcription_api_key",
               "ha_token", "oidc_client_secret", "plex_token", "mailjet_api_secret", "ms_oauth_client_secret"}


def est_actif(valeur: str | None) -> bool:
    """Lecture d'un drapeau texte de la config (« 1 », « true », « on », « yes »)."""
    return (valeur or "").strip().lower() in ("1", "true", "on", "yes")


def ia_en_pause() -> bool:
    """Vrai si l'IA est en pause (le worker ne doit plus réclamer de tâches Ollama/GPU)."""
    return est_actif(effective("ia_pause"))


# ─── Plage horaire des lots IA (plan lots IA par modèle, étape 4) ─────────────

FUSEAU_LOTS = "Europe/Paris"


def lire_heure(valeur: str | None) -> int | None:
    """« HH:MM » → minutes depuis minuit (0 à 1439) ; None si vide ou illisible. Fonction PURE."""
    texte = (valeur or "").strip()
    morceaux = texte.split(":")
    if len(morceaux) != 2 or not all(m.isdigit() and len(m) == 2 for m in morceaux):
        return None
    heures, minutes = int(morceaux[0]), int(morceaux[1])
    if heures > 23 or minutes > 59:
        return None
    return heures * 60 + minutes


def dans_plage(debut: int | None, fin: int | None, minute: int) -> bool:
    """
    `minute` (depuis minuit) est-elle dans la plage [debut, fin[ ? Fonction PURE.
    Plage absente ou incomplète = toujours ; début = fin = toute la journée ; début > fin = plage à
    cheval sur minuit (22:00 → 06:00 : dedans à 23:00 et à 05:59, dehors à 06:00 et à 21:59).
    """
    if debut is None or fin is None or debut == fin:
        return True
    if debut < fin:
        return debut <= minute < fin
    return minute >= debut or minute < fin


def plage_lots_ia() -> tuple[str, str] | None:
    """La plage réglée, (« HH:MM », « HH:MM »), ou None si aucune (ou réglage illisible : pas de plage)."""
    debut, fin = effective("lots_ia_plage_debut").strip(), effective("lots_ia_plage_fin").strip()
    if lire_heure(debut) is None or lire_heure(fin) is None:
        return None
    return debut, fin


def _minute_locale(maintenant) -> int | None:
    """Minutes depuis minuit à Paris ; None si la base de fuseaux manque dans l'image (on ne devine pas)."""
    from datetime import datetime, timezone
    try:
        from zoneinfo import ZoneInfo
        quand = maintenant or datetime.now(timezone.utc)
        if quand.tzinfo is None:
            quand = quand.replace(tzinfo=timezone.utc)
        local = quand.astimezone(ZoneInfo(FUSEAU_LOTS))
    except Exception:  # noqa: BLE001 — pas de fuseau : on ne retient pas les lots sur une heure fausse
        return None
    return local.hour * 60 + local.minute


def lots_ia_hors_plage(maintenant=None) -> bool:
    """
    Vrai si une plage est réglée ET qu'on est en dehors : les lots IA attendent (comme en pause),
    l'interactif part. Sans plage, ou si l'heure locale est indéterminable : False (lots autorisés).
    `maintenant` : datetime (UTC si naïf) ; défaut = maintenant.
    """
    plage = plage_lots_ia()
    if plage is None:
        return False
    minute = _minute_locale(maintenant)
    if minute is None:
        return False
    return not dans_plage(lire_heure(plage[0]), lire_heure(plage[1]), minute)


def lots_ia_suspendus() -> bool:
    """Le worker retient-il les LOTS GPU ? Pause IA, ou hors de la plage horaire. « Créer » part toujours."""
    return ia_en_pause() or lots_ia_hors_plage()


def prewarm_actif() -> bool:
    """Vrai si le worker doit garder le modèle de rapport chaud (prewarm). Réglable à chaud."""
    return effective("prewarm_enabled").strip().lower() in ("1", "true", "on", "yes")


def modele_embeddings() -> str:
    """Modèle d'embeddings : usage « embeddings » (base) > défaut d'environnement."""
    return usage_model("embeddings") or settings.ollama_model_embedding


# Accesseurs des réglages d'environnement d'Ollama. Chacun lit `settings` À L'APPEL (jamais capturé
# à l'import) : un test ou un changement de config est vu tout de suite. Un SEUL point d'entrée.
def modele_embeddings_repli() -> str:
    """Modèle d'embeddings de repli."""
    return settings.ollama_model_embedding_fallback


def num_ctx() -> int:
    """Contexte (num_ctx) envoyé à chaque génération ; 0 = défaut du serveur."""
    return settings.ollama_num_ctx


def keep_alive_defaut() -> str:
    """keep_alive Ollama par défaut (ex. « 30m »)."""
    return str(settings.ollama_keep_alive or "")


def modele_epingle() -> str:
    """Modèle épinglé partagé (keep_alive = -1) ; vide = aucun."""
    return settings.ollama_pinned_model or ""


def delai_ollama_s() -> float:
    """Délai de silence maximal d'Ollama, en secondes."""
    return settings.ollama_timeout


def prewarm_minutes() -> float:
    """Période du pré-chargement en minutes (jamais sous 1)."""
    return max(settings.ollama_prewarm_minutes, 1.0)


def effective_extensions() -> set[str]:
    """Ensemble des extensions indexées (config base > défaut), normalisées."""
    raw = effective("extensions")
    return {e.strip().lstrip(".").lower() for e in raw.replace("\n", ",").split(",") if e.strip()}

# Cache mémoire des surcharges (clé → valeur)
_overrides: dict[str, str] = {}


def effective(cle: str) -> str:
    """Valeur effective : surcharge base si présente, sinon défaut env."""
    if cle in _overrides and _overrides[cle]:
        return _overrides[cle]
    default = _DEFAULTS.get(cle)
    return default() if default else ""


def default_value(cle: str) -> str:
    """Valeur par défaut d'une clé (celle qu'on retrouve quand la surcharge est retirée)."""
    default = _DEFAULTS.get(cle)
    return default() if default else ""


# Clés résumées au démarrage (liste BLANCHE : jamais de secret, jamais de réglage sensible).
_CLES_JOURNAL = ("tika_url", "tika_url_repli", "ollama_url", "ollama_direct_url", "aiguilleur_url",
                 "default_model", "vision_model")


def sans_identifiants(valeur: str) -> str:
    """Retire le « utilisateur:mot-de-passe@ » d'une URL, pour qu'elle puisse être journalisée."""
    if "@" not in valeur or "://" not in valeur:
        return valeur
    from urllib.parse import urlsplit, urlunsplit
    try:
        p = urlsplit(valeur)
        hote = p.hostname or ""
        if p.port:
            hote = f"{hote}:{p.port}"
        return urlunsplit((p.scheme, hote, p.path, "", ""))   # ni query (jeton ?token=) ni fragment
    except ValueError:
        return "(url illisible)"


def resume_effectif() -> dict[str, dict[str, str]]:
    """Valeurs EFFECTIVES des réglages d'infrastructure et leur origine (« base » ou « défaut »).

    Liste blanche : aucune clé de `SECRET_KEYS`, et les URL sont débarrassées de leurs identifiants.
    """
    resume: dict[str, dict[str, str]] = {}
    for cle in _CLES_JOURNAL:
        if cle in SECRET_KEYS:
            continue
        valeur = effective(cle)
        resume[cle] = {"valeur": sans_identifiants(valeur) if valeur.startswith(("http://", "https://")) else valeur,
                       "source": "base" if _overrides.get(cle) else "défaut"}
    resume["modele_embeddings"] = {"valeur": modele_embeddings(),
                                   "source": "base" if usage_model("embeddings") else "défaut"}
    return resume


def journaliser_effectif(logger) -> None:
    """Journalise une fois (démarrage de l'API ou du worker) ce que l'application utilisera VRAIMENT."""
    logger.info("Configuration effective", **{c: f"{v['valeur']} ({v['source']})" for c, v in resume_effectif().items()})


def usage_model(usage: str) -> str | None:
    """Modèle configuré pour un USAGE précis (routage dynamique), ou None si non défini."""
    try:
        m = json.loads(effective("usage_models") or "{}")
        return (m.get(usage) or None) if isinstance(m, dict) else None
    except (ValueError, TypeError):
        return None


def model_for(usage: str) -> str:
    """
    Modèle à utiliser pour un usage : **override par usage** > **défaut runtime**
    (`default_model`). Remplace `settings.ollama_model_default` (env) — évite d'appeler un
    modèle supprimé et permet à l'utilisateur de router chaque tâche.
    """
    return usage_model(usage) or effective("default_model")


# ─── Fallback « même famille » (routage dynamique multi-modèles) ──────────────
# Le champ details.family d'Ollama ne distingue pas fiablement vision/texte : on
# classe par MOTIF DE NOM. Un modèle ni embedding ni vision est réputé « texte ».
_VISION_HINTS = ("vl", "llava", "vision", "ocr", "minicpm-v", "moondream", "bakllava")
_EMBED_HINTS = ("embed", "nomic")
_USAGE_FAMILLE = {
    "vision": "vision",
    "relecture_manuscrit": "vision",       # second modèle qui contrôle la lecture ; sans réglage, celui des rapports
    "transcription_manuscrit": "vision",   # notes reMarkable ; sans réglage propre, le modèle « vision »
    "embeddings": "embeddings",
    "enrichissement": "texte",
    "rapport": "texte",
    "resume_modele": "texte",
    "classement_plan": "texte",   # plan de classement du Rangement (étape 9)
    "theme_saison": "texte",      # thème du lendemain (plan thèmes des saisons, étape 7)
    "rag_applis": "texte",        # questions des autres applis locales (/api/rag/question), local seulement
}


def _famille_modele(nom: str) -> str:
    """Famille d'un modèle d'après son nom : 'embeddings' | 'vision' | 'texte'."""
    n = (nom or "").lower()
    if any(h in n for h in _EMBED_HINTS):
        return "embeddings"
    if any(h in n for h in _VISION_HINTS):
        return "vision"
    return "texte"


async def model_candidates(usage: str) -> list[str]:
    """
    Ordre de modèles à ESSAYER pour un usage (fallback « même famille ») :
      1) le(s) modèle(s) configuré(s) pour l'usage (intention explicite de l'utilisateur) ;
      2) les autres modèles INSTALLÉS de la même famille (les plus petits d'abord = rapides).
    Ne renvoie que des modèles réellement présents dans Ollama → **jamais** d'appel à un
    modèle supprimé (mixtral/mistral legacy, etc.). Retombe sur les modèles configurés seuls
    si Ollama est injoignable.
    """
    from services.ollama_service import OllamaService

    fam = _USAGE_FAMILLE.get(usage, "texte")
    if fam == "vision":
        primaires = [usage_model(usage), usage_model("vision"), effective("vision_model")]
    elif fam == "embeddings":
        primaires = [modele_embeddings()]
    else:
        primaires = [model_for(usage)]
        # Usage confié à l'AIGUILLEUR (`usage:<x>`) : lui seul choisit. Pas de repli « même famille » —
        # charger d'ici un autre modèle évincerait celui que la passerelle garde en mémoire pour tous
        # (constaté le 23/12/2026 : un repli sur llama3.1 a délogé ministral-3:14b, puis bloqué sa file).
        from services.intentions import est_intention
        if est_intention(primaires[0]):
            return primaires

    try:
        installes = await OllamaService().list_models_detailed()
    except Exception as e:  # noqa: BLE001 — Ollama injoignable : on tente au moins le modèle configuré
        log.warning("Liste modèles Ollama indisponible — fallback limité", usage=usage, erreur=str(e))
        from services.ollama_service import est_geco
        return list(dict.fromkeys(p for p in primaires if p and not est_geco(p)))

    from services.ollama_service import est_geco
    installes = [m for m in installes if not est_geco(m.get("name"))]   # jamais de GECO parmi les candidats
    noms = {m["name"] for m in installes if m.get("name")}
    # Autres modèles de la même famille, du plus petit au plus grand (rapidité en secours).
    autres = [
        m["name"] for m in sorted(installes, key=lambda x: x.get("size") or 0)
        if m.get("name") and _famille_modele(m["name"]) == fam
    ]
    # Primaires d'abord (même si l'heuristique les classe autrement : l'utilisateur les a choisis),
    # puis le reste de la famille. Dédup en gardant l'ordre, filtré aux modèles installés.
    ordre = [p for p in primaires if p] + autres
    return [m for m in dict.fromkeys(ordre) if m in noms]


# Clés d'usage interne : stockées comme les autres mais jamais renvoyées par l'API de configuration.
INTERNAL_KEYS = {"oidc_secret_emetteur", "backup_chiffre", "backup_cle_publique", "backup_cle_privee",
                 "auth_mail_active", "auth_mail_compte",   # ces deux-là : /api/auth/mail/reglages
                 "apparence_defaut", "theme_ia_choix",     # ces deux-là : /api/apparence
                 "ia_bascule_auto", "ia_bascule_releves"}  # écrits par le worker (services/bascule_geco.py)


def all_effective() -> dict[str, str]:
    """Toutes les valeurs effectives + indication de la source (base/env)."""
    return {
        cle: {"valeur": effective(cle), "source": "base" if _overrides.get(cle) else "env"}
        for cle in _DEFAULTS if cle not in INTERNAL_KEYS
    }


async def load(db: AsyncSession, *, journal: bool = True) -> None:
    """Charge les surcharges depuis la base dans le cache mémoire."""
    global _charge_le, _charge_reussi
    rows = (await db.execute(select(Config))).scalars().all()
    # Remplacement SANS `await` entre le vidage et le remplissage : aucune autre tâche ne peut
    # lire un cache à moitié vide.
    _overrides.clear()
    for row in rows:
        if row.cle in _DEFAULTS:
            _overrides[row.cle] = row.valeur
    _charge_le = time.monotonic()
    _charge_reussi = True
    if journal:
        log.info("Runtime config chargée", surcharges=list(_overrides.keys()))


# ─── Fraîcheur du cache entre process ──────────────────────────────────────────
#
# Le backend tourne en `uvicorn --workers 2` + un worker : TROIS copies de `_overrides`. Un
# réglage enregistré n'était visible que du process qui avait traité le PUT ; l'autre gardait
# l'ancienne valeur jusqu'au redémarrage (audit du 28/09/2026, H4) — mesuré sur 2 process :
# 19 lectures sur 20 rendaient l'ancienne adresse. Désormais chaque process relit la table
# `config` au plus toutes les `FRAICHEUR_S` secondes, à la première requête qui passe (un
# middleware HTTP, pour couvrir AUSSI les routes sans base — c'est le cas de
# GET /system/config). La table tient en quelques dizaines de lignes : une lecture toutes les
# 2 s ne coûte rien.
FRAICHEUR_S = 2.0
_charge_le = 0.0
# Vrai dès qu'UN chargement des réglages depuis la base a réussi. Tant qu'il est faux, `_overrides`
# est vide et `auth_active` retombe sur son défaut (faux = API ouverte) : le contrôle d'accès refuse
# alors tout (503) plutôt que de supposer « authentification éteinte » (échec fermé au démarrage à froid).
_charge_reussi = False
_verrou_relecture = asyncio.Lock()


async def rafraichir_si_perime(db: AsyncSession | None = None) -> None:
    """
    Relit les surcharges si le cache a plus de `FRAICHEUR_S` secondes. Silencieux.

    Sans `db`, ouvre sa propre session. Un échec de lecture ne remonte JAMAIS : on garde le
    cache, et on n'y revient qu'après le même délai — pas à chaque requête, ce qui martèlerait
    une base déjà en difficulté.
    """
    global _charge_le
    if time.monotonic() - _charge_le < FRAICHEUR_S:
        return
    async with _verrou_relecture:
        # Un afflux de requêtes au même instant : une seule relit, les autres trouvent le frais.
        if time.monotonic() - _charge_le < FRAICHEUR_S:
            return
        try:
            if db is not None:
                await load(db, journal=False)
            else:
                from database import AsyncSessionLocal
                async with AsyncSessionLocal() as session:
                    await load(session, journal=False)
        except Exception as e:  # noqa: BLE001 — la fraîcheur du cache passe après la requête
            _charge_le = time.monotonic()
            log.warning("Relecture des réglages impossible — cache conservé",
                        erreur=str(e) or type(e).__name__)


async def unset_many(db: AsyncSession, cles: list[str]) -> list[str]:
    """
    Retire des surcharges (retour à la valeur par défaut, souvent vide = fonction désactivée).
    Rend les clés effectivement retirées. Sert à « vider un champ » dans les Paramètres : avant
    (18/09/2026), une chaîne vide était ignorée — vider l'URL de transcription ne la désactivait pas.
    """
    retirees = []
    for cle in cles:
        if cle not in _DEFAULTS:
            continue
        existing = await db.get(Config, cle)
        if existing is not None:
            await db.delete(existing)
        if _overrides.pop(cle, None) is not None or existing is not None:
            retirees.append(cle)
    await db.flush()
    if retirees:
        log.info("Runtime config — surcharges retirées", cles=retirees)
    return retirees


async def set_many(db: AsyncSession, data: dict[str, str]) -> None:
    """Upsert des surcharges en base + mise à jour du cache."""
    for cle, valeur in data.items():
        if cle not in _DEFAULTS:
            continue
        existing = await db.get(Config, cle)
        if existing:
            existing.valeur = valeur
        else:
            db.add(Config(cle=cle, valeur=valeur))
        _overrides[cle] = valeur
    await db.flush()
    log.info("Runtime config mise à jour", cles=list(data.keys()))
