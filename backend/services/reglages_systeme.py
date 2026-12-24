"""
Réglages éditables de Paramètres › Système : modèle des surcharges (`ConfigUpdate`) et masquage des secrets.

Extrait de routers/system.py (plan cohérence-structure, étape 14, lot C) : un service ne dépend pas d'un routeur.
"""
from urllib.parse import urlsplit

from pydantic import BaseModel

from services import runtime_config


class ConfigUpdate(BaseModel):
    """Surcharges de configuration éditables (toutes optionnelles)."""
    tika_url: str | None = None
    # Authentification SSO (OpenID Connect) — le secret est chiffré à l'écriture, masqué en lecture
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: str | None = None
    oidc_redirect_uri: str | None = None
    oidc_groupe_admin: str | None = None
    oidc_groupe_utilisateurs: str | None = None
    oidc_groupe_enfant: str | None = None
    auth_session_inactivite_heures: str | None = None
    auth_session_max_jours: str | None = None
    auth_active: str | None = None
    # Tika de repli (le LXC) quand le principal (PC-GAME) ne répond pas. Vide = pas de repli.
    tika_url_repli: str | None = None
    comfyui_url: str | None = None          # ComfyUI de PC-GAME (musique)
    musique_vram_min_go: str | None = None  # Gio libres requis pour lancer un morceau
    voxtral_proxy_url: str | None = None    # proxy Voxtral de PC-GAME (dictée, sommeil)
    voxtral_modele: str | None = None       # identifiant de modèle envoyé au proxy Voxtral (« whisper-1 »)
    ollama_url: str | None = None
    # Ollama en direct, pour le SEUL téléchargement de modèles : la passerelle ne relaie pas
    # `/api/pull`. Vide = on retombe sur l'adresse d'environnement d'Ollama.
    ollama_direct_url: str | None = None
    # Passerelle AIGUILLEUR, pour le SEUL voyant d'état d'Ollama (lit son `/status`). Distinct de
    # `ollama_url` : on peut rebasculer l'inférence en direct sans dégrader le voyant, et
    # inversement. Vide = le voyant sonde Ollama lui-même, comme avant.
    aiguilleur_url: str | None = None
    # Liste des modèles GECO (lecture seule, forme OpenAI /v1/models). Vide = non configurée.
    modeles_externes_url: str | None = None
    # Destination GLOBALE de l'IA interactive (« local » | « geco ») et modèle GECO utilisé par « Auto ».
    ia_destination: str | None = None
    geco_modele: str | None = None
    geco_bascule_auto: str | None = None   # « true » | « false » : IA GECO automatique quand PC-GAME est arrêté
    geco_timeout_s: str | None = None   # délai de lecture GECO (s)
    default_model: str | None = None
    vision_model: str | None = None   # modèle vision (fallback OCR / description image)
    extensions: str | None = None   # liste CSV des extensions indexées (perso)
    # BookStack (wiki externe)
    bookstack_url: str | None = None
    bookstack_token_id: str | None = None
    bookstack_token_secret: str | None = None
    # HuggingFace (identifiants chiffrés — stockage local)
    huggingface_token: str | None = None
    huggingface_user: str | None = None
    huggingface_password: str | None = None
    # Connecteurs cloud (OAuth) — identifiants d'app (client_id/secret). Secrets chiffrés.
    gdrive_client_id: str | None = None
    gdrive_client_secret: str | None = None
    oauth_redirect_uri: str | None = None
    dropbox_app_key: str | None = None
    dropbox_app_secret: str | None = None
    # Transcription audio (serveur compatible OpenAI /v1/audio/transcriptions). URL vide = off.
    transcription_url: str | None = None
    transcription_model: str | None = None
    transcription_geco_modele: str | None = None   # modèle de transcription d'IA GECO
    transcription_langue: str | None = None
    transcription_api_key: str | None = None   # secret chiffré (souvent inutile en local)
    usage_models: str | None = None   # JSON {usage: modele} — routage dynamique par usage
    admin_links: str | None = None    # JSON [{section, label, url}] — page Administration
    admin_catalogue: str | None = None  # JSON [{section, label, url}] — services activables (rechargeable)
    acronymes: str | None = None      # JSON [{sigle, definition}] — normalisation de casse
    # Dossiers thematiques > Parents : date du terme (AAAA-MM-JJ), ancre du retroplanning.
    parents_date_terme: str | None = None
    scan_boite_chemin: str | None = None   # boîte à scans : dossier surveillé des scanners
    # Fiche de l'utilisateur : ses propres coordonnees. Volontairement au NIVEAU DE
    # L'APPLICATION et non d'un module : une adresse sert a calculer une distance, a
    # pre-remplir un contrat, a poser un point sur une carte. La ranger dans « Nounou »
    # obligerait a la ressaisir au premier autre besoin.
    profil_nom: str | None = None
    profil_adresse: str | None = None
    profil_code_postal: str | None = None
    profil_ville: str | None = None
    profil_email: str | None = None
    profil_telephone: str | None = None
    # Bareme emploi a domicile — saisi et DATE par l'utilisateur depuis la source officielle.
    # Rien n'est livre en dur : ces montants changent chaque annee, et un chiffre perime
    # aurait l'air juste. Sans eux les calculs fonctionnent ; seuls les CONTROLES de
    # plancher legal sont desactives, et l'ecran le dit.
    bareme_smic_horaire: str | None = None
    bareme_minimum_garanti: str | None = None
    bareme_verifie_le: str | None = None
    # Home Assistant : URL du LAN + jeton de longue duree (chiffre en base).
    ha_url: str | None = None
    ha_token: str | None = None
    mailjet_api_key: str | None = None
    ms_oauth_client_id: str | None = None
    mail_releve_minutes: str | None = None
    mail_auto_mode: str | None = None          # traitement automatique des mails : eteint | a_blanc | actif
    mail_auto_categories: str | None = None    # catégories ouvertes à l'exécution, séparées par des virgules
    mail_auto_seuil: str | None = None         # confiance minimale (0 à 1)
    mail_archive_racine: str | None = None     # racine d'archivage des mails (.eml) dans la GED : smb://… ou local
    # Plan mails-ecrire-boite, étape 5 : les suites qui ÉCRIVENT (interrupteurs à part du mode)
    mail_auto_ecrire_boite: str | None = None        # « 1 » : classer dans les dossiers du serveur, corbeille, purge
    mail_auto_archiver: str | None = None            # « 1 » : archiver le mail (.eml) dans la GED
    mail_auto_classer_categories: str | None = None  # catégories classées vers un dossier appris (B3)
    mail_auto_archiver_categories: str | None = None # catégories archivées (B7)
    mail_auto_corbeille_jours: str | None = None     # purge de la corbeille au-delà de N jours (0 = jamais)
    proxys_confiance: str | None = None   # proxys dont X-Forwarded-For est cru (limite de connexion par IP)
    reseau_hotes_autorises: str | None = None   # liste blanche LAN du garde anti-SSRF (admin)
    ms_oauth_tenant: str | None = None
    ms_oauth_client_secret: str | None = None
    ms_oauth_redirect_uri: str | None = None
    mailjet_api_secret: str | None = None
    # Plex : URL du LAN + jeton X-Plex-Token (chiffré en base) — titres des épisodes du Rangement.
    plex_url: str | None = None
    plex_token: str | None = None
    synology_photos_url: str | None = None   # simple lien montré près des photos
    # Seuils de pertinence de la recherche (cosinus 0-1) — curseur « souple ↔ stricte ».
    search_cos_haut: str | None = None
    search_cos_bas: str | None = None
    # Sauvegarde auto de la base : intervalle en heures (0 = off) + nb de sauvegardes conservées.
    backup_auto_heures: str | None = None
    notif_idees_frequence: str | None = None   # mensuel | trimestriel | desactive
    backup_retention: str | None = None
    rapports_purge_jours: str | None = None
    audit_retention_jours: str | None = None   # conservation du journal d'audit (0 = tout garder)
    rag_questions_retention_jours: str | None = None   # journal des questions à l'IA (B2 ; 180 j, 0 = tout garder)
    rag_apprentissage: str | None = None   # « 1 » : le classement apprend des retours 👍/👎 (B4 ; éteint par défaut)
    rag_fiches: str | None = None   # « 0 » : ne plus proposer les réponses validées (B5 ; allumé par défaut)
    # Concurrence du worker (réglable à chaud) : budgets GPU (Ollama) et I/O (réseau/disque).
    concurrence_gpu: str | None = None
    concurrence_io: str | None = None
    # Délai maximal (minutes) avant qu'une étape de la file IA cède la carte à une autre (défaut 20).
    lots_ia_etape_delai_min: str | None = None
    # Plage horaire des lots IA, « HH:MM » heure de Paris (les deux vides = toujours). Étape 4 du plan.
    lots_ia_plage_debut: str | None = None
    lots_ia_plage_fin: str | None = None
    # Rattrapage de nuit (remplace n8n « réindexation ») : heure « HH:MM » et plafond par volet (0 = coupé).
    rattrapage_nuit_heure: str | None = None
    rattrapage_nuit_plafond: str | None = None
    # Lecture des photos (date, position) : heure « HH:MM » et photos par nuit (0 = coupé).
    photos_lecture_heure: str | None = None
    photos_lecture_plafond: str | None = None
    # Réindexation automatique du wiki (03/12/2026) : « true »/« false » et heure « HH:MM » (Paris).
    wiki_reindex_actif: str | None = None
    wiki_reindex_heure: str | None = None
    # Prewarm : garder le modèle de rapport chaud en VRAM ("1"/"0"). Sur GPU partagé, on peut couper.
    prewarm_enabled: str | None = None


# ─── Configuration éditable (URLs services + modèle par défaut) ───────────────

def lien_http(url: str | None) -> str | None:
    """L'adresse, si c'est un lien http(s) sans identifiants intégrés (montrable à tout le foyer), sinon None."""
    url = (url or "").strip()
    try:
        p = urlsplit(url)
    except ValueError:
        return None
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        return None
    return url


def masquer_secrets(config: dict) -> dict:
    """Remplace la valeur des clés secrètes par un masque (ne jamais exposer le secret)."""
    for cle in runtime_config.SECRET_KEYS:
        entry = config.get(cle)
        if entry and entry.get("valeur"):
            entry["valeur"] = "••••••••"        # défini mais masqué
            entry["defini"] = True
        elif entry:
            entry["defini"] = False
    return config
