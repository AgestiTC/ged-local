"""
Router Système — /api/version, /api/logs/tail
==============================================
Endpoints d'exploitation imposés par le modèle docker AgestiTC :

  GET /api/version      → version embarquée (source de vérité : fichier VERSION)
  GET /api/logs/tail    → N dernières lignes du fichier de log applicatif

Le liveness probe /healthz (sans préfixe) est défini dans main.py.
"""

from services.ollama_service import avec_usage  # usage IA déclaré (prompts A3b)
import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from logger import get_logger
from models.auth import Utilisateur
from services import modeles_externes, oidc_service, runtime_config
from services.ollama_service import OllamaService, entetes_projet, est_geco
from services.tika_service import TikaService
from utils.erreurs import motif

log = get_logger(__name__)
settings = get_settings()
router = APIRouter()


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
    proxys_confiance: str | None = None   # proxys dont X-Forwarded-For est cru (limite de connexion par IP)
    reseau_hotes_autorises: str | None = None   # liste blanche LAN du garde anti-SSRF (admin)
    ms_oauth_tenant: str | None = None
    ms_oauth_client_secret: str | None = None
    ms_oauth_redirect_uri: str | None = None
    mailjet_api_secret: str | None = None
    # Plex : URL du LAN + jeton X-Plex-Token (chiffré en base) — titres des épisodes du Rangement.
    plex_url: str | None = None
    plex_token: str | None = None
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
    # Réindexation automatique du wiki (03/12/2026) : « true »/« false » et heure « HH:MM » (Paris).
    wiki_reindex_actif: str | None = None
    wiki_reindex_heure: str | None = None
    # Prewarm : garder le modèle de rapport chaud en VRAM ("1"/"0"). Sur GPU partagé, on peut couper.
    prewarm_enabled: str | None = None


@router.get("/version", tags=["Système"])
async def get_version() -> dict:
    """Retourne la version de l'application (lue depuis le fichier VERSION racine)."""
    return {"name": settings.app_name, "version": settings.app_version}


# ─── Configuration éditable (URLs services + modèle par défaut) ───────────────

def _mask_secrets(config: dict) -> dict:
    """Remplace la valeur des clés secrètes par un masque (ne jamais exposer le secret)."""
    for cle in runtime_config.SECRET_KEYS:
        entry = config.get(cle)
        if entry and entry.get("valeur"):
            entry["valeur"] = "••••••••"        # défini mais masqué
            entry["defini"] = True
        elif entry:
            entry["defini"] = False
    return config


CLES_AUTH = ("oidc_", "auth_")   # réglages d'authentification : contrôlés et journalisés


def _norm_emetteur() -> str:
    return runtime_config.effective("oidc_issuer").strip().rstrip("/")


def _empreinte_oidc() -> tuple[str, str, str]:
    """Ce à quoi le secret client est lié : émetteur, identifiant client, adresse de retour."""
    return (_norm_emetteur(), runtime_config.effective("oidc_client_id").strip(),
            runtime_config.effective("oidc_redirect_uri").strip())


@router.get("/system/config", tags=["Système"])
async def get_config() -> dict:
    """Configuration effective (surcharges base + défauts env, avec la source). Secrets masqués."""
    return {"config": _mask_secrets(runtime_config.all_effective())}


def _vrai(valeur: str) -> bool:
    return (valeur or "").strip().lower() in ("1", "true", "on", "yes")


def _ecriture_geco_autorisee(request: Request) -> bool:
    """
    Activer « IA GECO » (ou choisir `geco_modele`) exige l'authentification ACTIVE et une SESSION
    d'administrateur (jamais un jeton d'automate, jamais l'API ouverte). Revenir sur LOCAL (arrêt
    d'urgence) n'exige que le droit d'écrire la config, déjà contrôlé par `acces.py`.
    Pendant une suspension de secours le contrôle d'accès n'est plus en vigueur : refus, même avec le
    cookie d'un administrateur — sinon le bouton resterait sur GECO à la reprise.
    """
    acteur = getattr(request.state, "utilisateur", None)
    suspendue = getattr(request.state, "suspension", None) is not None
    return bool(oidc_service.auth_active() and not suspendue and acteur is not None and acteur.role == "admin")


def _valider_plage_lots(envoye: dict) -> None:
    """
    Plage horaire des lots IA : chaque heure écrite est « HH:MM » (ou vide), et la plage est complète
    ou absente — une seule borne ne veut rien dire, et le worker l'ignorerait en silence.
    """
    cles = ("lots_ia_plage_debut", "lots_ia_plage_fin")
    if not any(c in envoye for c in cles):
        return
    apres = {c: ((envoye[c] or "").strip() if c in envoye else runtime_config.effective(c).strip()) for c in cles}
    for c in cles:
        if c in envoye and apres[c] and runtime_config.lire_heure(apres[c]) is None:
            raise HTTPException(status_code=422, detail=f"{c} : heure attendue au format HH:MM (ex. 22:00)")
    if bool(apres[cles[0]]) != bool(apres[cles[1]]):
        raise HTTPException(status_code=422, detail="Plage des lots IA : indiquer l'heure de début ET l'heure "
                                                    "de fin, ou laisser les deux vides (lots autorisés en permanence)")


def _valider_rattrapage(envoye: dict) -> None:
    """Rattrapage de nuit : heure « HH:MM », plafond entier entre 0 (coupé) et PLAFOND_MAX."""
    from services.rattrapage_nuit import PLAFOND_MAX
    heure = (envoye.get("rattrapage_nuit_heure") or "").strip()
    if heure and runtime_config.lire_heure(heure) is None:
        raise HTTPException(status_code=422, detail="rattrapage_nuit_heure : heure attendue au format HH:MM (ex. 02:00)")
    heure_wiki = (envoye.get("wiki_reindex_heure") or "").strip()
    if heure_wiki and runtime_config.lire_heure(heure_wiki) is None:
        raise HTTPException(status_code=422, detail="wiki_reindex_heure : heure attendue au format HH:MM (ex. 03:30)")
    actif_wiki = (envoye.get("wiki_reindex_actif") or "").strip().lower()
    if actif_wiki and actif_wiki not in ("true", "false"):
        raise HTTPException(status_code=422, detail="wiki_reindex_actif : « true » ou « false »")
    plafond = (envoye.get("rattrapage_nuit_plafond") or "").strip()
    if plafond and not (plafond.isdigit() and int(plafond) <= PLAFOND_MAX):
        raise HTTPException(status_code=422,
                            detail=f"rattrapage_nuit_plafond : nombre entier de 0 (coupé) à {PLAFOND_MAX}")


def _nom_chaine(cle: str, valeur) -> str:
    if not isinstance(valeur, str):
        raise HTTPException(status_code=422, detail=f"{cle} : les valeurs doivent être des noms de modèle (texte)")
    return valeur.strip()


async def _valider_reglages_ia(envoye: dict[str, str], request: Request) -> None:
    """
    Validation À L'ÉCRITURE des réglages liés à GECO (plan liste-modeles, étape 5a) — 422/403 sinon :
      - `default_model`, `usage_models` (JSON, valeurs = chaînes), `vision_model` refusent un nom GECO
        (préfixe `geco/`, comparé normalisé, ou nom présent dans la liste GECO) ;
      - `geco_modele` doit figurer dans la liste GECO (disponible), en `geco/…`, hors embeddings ;
      - `ia_destination` ∈ {local, geco} ; `geco` exige `geco_modele`, une liste disponible, une
        `modeles_externes_url` non vidée, et REVALIDE les réglages déjà en base (+ le défaut d'environnement) ;
      - passer sur GECO / écrire `geco_modele` : authentification active + session administrateur (403).
    Une valeur vide retire le réglage (retour au défaut) : jamais refusée, sauf vider `geco_modele` alors
    que la destination reste sur GECO.
    """
    destination = (envoye.get("ia_destination") or "").strip().lower() if "ia_destination" in envoye else None
    if destination is not None and destination not in ("", modeles_externes.DESTINATION_LOCAL,
                                                       modeles_externes.DESTINATION_GECO):
        raise HTTPException(status_code=422, detail="ia_destination doit valoir « local » ou « geco »")
    modele_geco = (envoye.get("geco_modele") or "").strip() if "geco_modele" in envoye else None

    if (destination == modeles_externes.DESTINATION_GECO or modele_geco) and not _ecriture_geco_autorisee(request):
        log.warning("Activation de l'IA GECO refusée : authentification inactive ou acteur non administrateur")
        raise HTTPException(status_code=403, detail="Activer « IA GECO » exige l'authentification active et un "
                                                    "compte administrateur")

    destination_apres = (destination if destination is not None
                         else runtime_config.effective("ia_destination").strip().lower())
    vers_geco = destination_apres == modeles_externes.DESTINATION_GECO
    geco_apres = modele_geco if modele_geco is not None else runtime_config.effective("geco_modele").strip()

    def apres(cle: str) -> str:
        if cle in envoye:
            return (envoye[cle] or "").strip() or runtime_config.default_value(cle)
        return runtime_config.effective(cle)

    # Noms à contrôler : ce qui est écrit ; et, si la destination est/devient GECO, TOUT ce qui est déjà en base.
    cles = [c for c in ("default_model", "vision_model", "usage_models") if c in envoye or vers_geco]
    noms_a_controler: dict[str, list[str]] = {}
    for cle in cles:
        if cle == "usage_models":
            brut = (envoye.get(cle) if cle in envoye else None) or runtime_config.effective(cle) or "{}"
            try:
                tableau = json.loads(brut)
            except ValueError:
                tableau = None
            if isinstance(tableau, dict):
                noms_a_controler[cle] = [n for n in (_nom_chaine(cle, v) for v in tableau.values()) if n]
        elif apres(cle):
            noms_a_controler[cle] = [apres(cle)]
    if vers_geco:
        noms_a_controler["default_model (défaut d'environnement)"] = [runtime_config.default_value("default_model") or ""]

    if "modeles_externes_url" in envoye and not (envoye["modeles_externes_url"] or "").strip() and vers_geco:
        raise HTTPException(status_code=422, detail="modeles_externes_url ne peut pas être vidée tant que l'IA "
                                                    "est sur GECO : repassez d'abord sur LOCAL")

    besoin_liste = bool(modele_geco) or destination == modeles_externes.DESTINATION_GECO or any(
        n for noms in noms_a_controler.values() for n in noms)
    etat, externes = (await modeles_externes.lire_externes()) if besoin_liste else (None, [])
    noms_geco = {m["name"] for m in externes}

    for cle, noms in noms_a_controler.items():
        for nom in noms:
            if nom and (est_geco(nom) or nom in noms_geco):
                raise HTTPException(
                    status_code=422,
                    detail=f"{cle} : « {nom} » est un modèle GECO (IA externe). Ce réglage pilote « Auto » et "
                           "les traitements de fond, qui restent sur un modèle MATO (Ollama local). Le modèle "
                           "GECO se choisit dans « geco_modele ».")
    if modele_geco:
        if etat != modeles_externes.ETAT_DISPONIBLE:
            raise HTTPException(status_code=422, detail="geco_modele : la liste des modèles GECO n'est pas "
                                                        "disponible, impossible de vérifier le modèle")
        if modeles_externes.est_embedding(modele_geco):
            raise HTTPException(status_code=422, detail=f"geco_modele : « {modele_geco} » est un modèle "
                                                        "d'embeddings, il ne génère pas de texte")
        if modele_geco not in noms_geco or not est_geco(modele_geco):
            raise HTTPException(status_code=422, detail=f"geco_modele : « {modele_geco} » n'est pas dans la "
                                                        "liste des modèles GECO (nom en « geco/… »)")
    if vers_geco:
        if not geco_apres:
            raise HTTPException(status_code=422, detail="ia_destination = geco exige un modèle GECO "
                                                        "(geco_modele)")
        if destination == modeles_externes.DESTINATION_GECO and (
                etat != modeles_externes.ETAT_DISPONIBLE or geco_apres not in noms_geco):
            raise HTTPException(status_code=422, detail="ia_destination = geco exige une liste GECO "
                                                        "disponible contenant geco_modele")


@router.get("/system/rattrapage-nuit", tags=["Système"])
async def rattrapage_nuit_etat(db: AsyncSession = Depends(get_db)) -> dict:
    """Réglages et dernier passage du rattrapage de nuit (Paramètres › Maintenance)."""
    from services import rattrapage_nuit
    return {
        "heure": runtime_config.effective("rattrapage_nuit_heure"),
        "plafond": rattrapage_nuit.lire_plafond(runtime_config.effective("rattrapage_nuit_plafond")),
        "dernier": await rattrapage_nuit.dernier_bilan(db),
    }


@router.put("/system/config", tags=["Système"])
async def update_config(body: ConfigUpdate, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """Met à jour les surcharges de configuration (persistées en base, effet immédiat)."""
    from services import audit
    from services.crypto import encrypt, is_encrypted

    envoye = {k: v for k, v in body.model_dump().items() if v is not None}
    _valider_plage_lots(envoye)
    _valider_rattrapage(envoye)
    # SSO : l'émetteur et l'adresse de retour doivent être en https (pas de requête aveugle vers
    # l'interne, ni de secret en clair).
    for cle in ("oidc_issuer", "oidc_redirect_uri"):
        v = (envoye.get(cle) or "").strip()
        if v and not v.lower().startswith("https://"):
            raise HTTPException(status_code=422, detail=f"{cle} doit commencer par https://")
    # Liste GECO : adresse http(s) seulement (jamais file://, ftp://…), sans identifiants ni
    # paramètres — un jeton dans l'adresse ressortirait en clair dans les journaux et la config.
    url_externes = (envoye.get("modeles_externes_url") or "").strip()
    if url_externes and not modeles_externes.url_acceptable(url_externes):
        raise HTTPException(
            status_code=422,
            detail="modeles_externes_url doit être une adresse http:// ou https://, "
                   "sans identifiants ni paramètres (« ? »)")
    await _valider_reglages_ia(envoye, request)
    destination_avant = modeles_externes.destination_ia()
    avant_oidc = _empreinte_oidc()
    data = {k: v for k, v in envoye.items() if v.strip()}
    # Chaîne VIDE : deux sens selon le champ.
    #  - secret → « conserver l'existant » (l'UI ne connaît que le masque, elle renvoie vide) ;
    #  - autre  → « vider » = retirer la surcharge (retour au défaut). Avant, c'était ignoré en
    #    silence : « URL vide = désactivé » ne désactivait rien.
    a_vider = [k for k, v in envoye.items() if not v.strip() and k not in runtime_config.SECRET_KEYS]

    # ── Réglages d'authentification : contrôles AVANT toute écriture ──
    cles_auth = sorted(k for k in [*data, *a_vider] if k.startswith(CLES_AUTH))
    acteur = getattr(request.state, "utilisateur", None)   # posé par le contrôle d'accès (None = anonyme)
    if cles_auth:
        def apres(cle: str) -> str:
            if cle in data:
                return data[cle]
            return runtime_config.default_value(cle) if cle in a_vider else runtime_config.effective(cle)

        auth_apres = _vrai(apres("auth_active"))
        if oidc_service.auth_active() and (acteur is None or acteur.role != "admin"):
            # Authentification active : seule une SESSION admin touche aux réglages d'authentification
            # (émetteur, secret, groupes, extinction…). Même pendant une suspension de secours (appelant
            # anonyme) : sinon un anonyme se déclarerait admin via son propre émetteur SSO.
            raise HTTPException(status_code=403, detail="Réservé aux administrateurs")
        if auth_apres:
            # Ne jamais verrouiller (ni laisser « actif sans moyen d'entrer ») : le SSO doit être complet.
            empreinte_apres = (apres("oidc_issuer").strip().rstrip("/"), apres("oidc_client_id").strip(),
                               apres("oidc_redirect_uri").strip())
            secret_present = "oidc_client_secret" in data or bool(
                runtime_config.effective("oidc_client_secret") and empreinte_apres == avant_oidc)
            if not (empreinte_apres[0] and empreinte_apres[1] and secret_present):
                raise HTTPException(
                    status_code=400,
                    detail="Impossible d'activer l'authentification : le SSO (OpenID Connect) n'est pas "
                           "complètement configuré (émetteur, identifiant client et secret client).")
            if not oidc_service.auth_active() and (acteur is None or acteur.role != "admin"):
                # Passage à VRAI : au moins un admin de CET émetteur doit déjà s'être connecté (la connexion
                # fonctionne tant que auth_active est faux et crée la fiche), sinon on s'enfermerait dehors.
                admin_connu = (await db.execute(select(func.count()).select_from(Utilisateur).where(
                    Utilisateur.role == "admin", Utilisateur.bloque.is_(False),
                    Utilisateur.emetteur == empreinte_apres[0]))).scalar_one()
                if not admin_connu:
                    raise HTTPException(
                        status_code=400,
                        detail="Impossible d'activer l'authentification : aucun administrateur ne s'est encore "
                               "connecté. Connectez-vous d'abord une fois avec un compte du groupe "
                               "matotheque-admin (la connexion fonctionne tant que l'authentification est éteinte).")
    # Chiffrer les valeurs secrètes avant persistance (jamais en clair en base).
    for cle in runtime_config.SECRET_KEYS:
        if cle in data and not is_encrypted(data[cle]):
            data[cle] = encrypt(data[cle])
    if data:
        await runtime_config.set_many(db, data)
    reinitialises = await runtime_config.unset_many(db, a_vider) if a_vider else []
    # Secret client SSO lié à l'émetteur : s'il change sans nouveau secret, l'ancien est effacé ;
    # sinon (nouveau secret) on mémorise l'émetteur associé.
    if "oidc_client_secret" in data:
        await runtime_config.set_many(db, {"oidc_secret_emetteur": _norm_emetteur()})
    elif _empreinte_oidc() != avant_oidc and runtime_config.effective("oidc_client_secret"):
        await runtime_config.unset_many(db, ["oidc_client_secret", "oidc_secret_emetteur"])
        log.warning("Réglages SSO modifiés sans nouveau secret : secret client effacé")
        reinitialises = [*reinitialises, "oidc_client_secret"]
    destination_apres = modeles_externes.destination_ia()
    if destination_apres != destination_avant:
        await modeles_externes.journaliser_bascule(destination_avant, destination_apres,
                                                   runtime_config.effective("geco_modele"))
    if cles_auth:
        # Qui, quand (horodatage du journal), quelles clés — JAMAIS une valeur de secret.
        qui = (acteur.identifiant or acteur.nom or "utilisateur") if acteur is not None else "anonyme"
        detail: dict = {"cles": cles_auth}
        if "auth_active" in cles_auth:
            detail["auth_active"] = "true" if oidc_service.auth_active() else "false"
        log.warning("Réglages d'authentification modifiés", acteur=qui, **detail)
        await audit.emit("config_authentification", "info", acteur=qui, cible="authentification",
                         message="Réglages d'authentification modifiés : " + ", ".join(cles_auth), detail=detail)
    return {"config": _mask_secrets(runtime_config.all_effective()),
            "mis_a_jour": list(data.keys()), "reinitialises": reinitialises}


class IAPauseIn(BaseModel):
    pause: bool
    annuler: bool = False   # aussi annuler les tâches IA en cours (libération immédiate d'Ollama)


@router.get("/system/ia/echecs", tags=["Système"])
async def ia_echecs_par_modele(heures: int = Query(default=24, ge=1, le=24 * 30),
                               db: AsyncSession = Depends(get_db)) -> dict:
    """
    Appels IA en échec des N dernières heures, par modèle (HTTP, délai, connexion, réponse vide
    ou inexploitable). Ce que le repli « même famille » absorbait en silence.
    """
    from services import ia_echecs
    return await ia_echecs.resume(db, heures)


@router.get("/system/ia/status", tags=["Système"])
async def ia_status(db: AsyncSession = Depends(get_db)) -> dict:
    """État de l'IA : en pause ? nombre de tâches Ollama en cours."""
    from sqlalchemy import func
    from models.job import Job
    from services.job_worker import GPU_TYPES
    en_cours = (await db.execute(
        select(func.count()).select_from(Job)
        .where(Job.statut == "running", Job.type.in_(GPU_TYPES))
    )).scalar() or 0
    plage = runtime_config.plage_lots_ia()
    return {"pause": runtime_config.ia_en_pause(), "en_cours": int(en_cours),
            # Plage horaire des lots (étape 4) : hors plage, les lots attendent comme en pause.
            "hors_plage": runtime_config.lots_ia_hors_plage(),
            "plage": {"debut": plage[0], "fin": plage[1]} if plage else None}


@router.get("/system/ia/destination", tags=["Système"])
async def ia_destination() -> dict:
    """
    Destination de l'IA interactive, lisible par TOUT utilisateur connecté (bandeau « IA GECO »).
    `destination` : « local » | « geco » ; `geco_modele` : modèle GECO de « Auto » (vide si aucun).
    L'IA GECO est RÉSERVÉE aux sessions administrateur : pour tout autre acteur la réponse est TOUJOURS
    `{"destination": "local", "geco_modele": ""}` — c'est la vérité pour lui (ses demandes restent
    locales) et il n'a pas à connaître le réglage.
    """
    if not modeles_externes.acteur_administrateur():
        return {"destination": "local", "geco_modele": ""}
    return {"destination": modeles_externes.destination_ia(),
            "geco_modele": runtime_config.effective("geco_modele").strip()}


@router.post("/system/ia/pause", tags=["Système"])
async def ia_pause(body: IAPauseIn, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Met l'IA en pause (ou la reprend). En pause, le worker cesse de réclamer les tâches Ollama
    (enrichissement, analyse, vision…) → Ollama se libère ; l'I/O (synchro, réorg) continue.

    `annuler=true` (« Arrêter maintenant ») demande EN PLUS l'annulation des tâches IA déjà en
    cours pour libérer Ollama sans attendre qu'elles se terminent (elles repasseront plus tard).
    Le worker relit ce drapeau en base toutes les ~10 s (processus séparé).
    """
    await runtime_config.set_many(db, {"ia_pause": "1" if body.pause else "0"})
    annulees = 0
    if body.pause and body.annuler:
        from sqlalchemy import update
        from models.job import Job
        from services.job_worker import GPU_TYPES, INTERACTIF_TYPES
        # Les tâches de « Créer » ne sont pas des lots : la pause ne les retient pas (02/11/2026),
        # « Arrêter » ne les coupe pas non plus — chacune s'annule de son côté (✕ du panneau Tâches).
        res = await db.execute(
            update(Job).where(Job.statut == "running", Job.type.in_(sorted(GPU_TYPES - INTERACTIF_TYPES)))
            .values(annulation_demandee=True)
        )
        annulees = res.rowcount or 0
    await db.commit()   # commit EXPLICITE : le worker (autre process) doit voir le drapeau en base
    log.info("IA pause", pause=body.pause, annuler=body.annuler, annulees=annulees)
    return {"pause": body.pause, "annulees": annulees}


@router.post("/system/normaliser-metadata", tags=["Système"])
async def normaliser_metadata(db: AsyncSession = Depends(get_db)) -> dict:
    """
    Normalise la CASSE et les ACCENTS des tags et catégories (fusionne les variantes :
    « présentation »/« presentation », « iban »→« IBAN »…). Sauvegarde préalable
    (`storage/backup-normalisation.json`) → réversible. Utilise le dictionnaire d'acronymes
    (config `acronymes`, éditable dans Paramètres) pour forcer les sigles en majuscules.
    """
    from services.normalisation import normaliser_metadonnees
    resume = await normaliser_metadonnees(db)
    return {"ok": True, "resume": resume}


# ─── Liste fermée des catégories (prompts A3, 18/11/2026) ──────────────────────

@router.get("/system/categories/simulation", tags=["Système"])
async def categories_simulation(db: AsyncSession = Depends(get_db)) -> dict:
    """Ce que ferait le regroupement des fiches sur la liste fermée — rien n'est écrit."""
    from services import categories
    return {"liste": list(categories.LISTE), **(await categories.simuler(db))}


@router.post("/system/categories/regrouper", tags=["Système"])
async def categories_regrouper(db: AsyncSession = Depends(get_db)) -> dict:
    """Ramène chaque fiche à une catégorie de la liste ; l'ancienne est gardée (annulable)."""
    from services import categories
    return {"ok": True, **(await categories.regrouper(db))}


@router.post("/system/categories/annuler", tags=["Système"])
async def categories_annuler(db: AsyncSession = Depends(get_db)) -> dict:
    """Rend à chaque fiche regroupée sa catégorie d'avant."""
    from services import categories
    return {"ok": True, **(await categories.annuler(db))}


@router.post("/system/backup-db", tags=["Système"])
async def backup_db() -> dict:
    """Crée une **sauvegarde** de la base (pg_dump, format restaurable) dans `storage/backups/`."""
    from services import backup
    try:
        return {"ok": True, **(await backup.dump())}
    except backup.SauvegardeEnCours as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Sauvegarde échouée : {exc}")


@router.get("/system/backups", tags=["Système"])
async def list_backups() -> dict:
    """Liste les sauvegardes disponibles."""
    from services import backup
    return {"backups": backup.liste()}


@router.get("/system/backups/{fichier}", tags=["Système"])
async def download_backup(fichier: str):
    """Télécharge un fichier de sauvegarde. Garde-fou anti-traversée : nom simple `*.dump` dans BACKUP_DIR."""
    from fastapi.responses import FileResponse
    from services import backup
    # Sécurité : refuse tout séparateur de chemin / remontée, n'autorise qu'un .dump du dossier de backups.
    if "/" in fichier or "\\" in fichier or ".." in fichier or not fichier.endswith(".dump"):
        raise HTTPException(status_code=400, detail="Nom de fichier invalide")
    chemin = backup.BACKUP_DIR / fichier
    if not chemin.is_file():
        raise HTTPException(status_code=404, detail="Sauvegarde introuvable")
    return FileResponse(str(chemin), filename=fichier, media_type="application/octet-stream")


# ─── Catalogue de services publics + vérification des liens Administration ─────

class VerifierLiensRequest(BaseModel):
    """Liste d'URLs à sonder. Rien d'autre n'est transmis au réseau."""
    urls: list[str]


def _hote_url(url: str) -> str:
    """Hôte normalisé (minuscule, sans « www. ») pour comparer une URL avant/après redirection."""
    try:
        h = httpx.URL(url if "://" in url else f"https://{url}").host or ""
    except Exception:  # noqa: BLE001
        h = ""
    return h.lower().removeprefix("www.")


@router.get("/system/admin-catalogue", tags=["Système"])
async def get_admin_catalogue() -> dict:
    """
    Catalogue de services publics activables dans l'éditeur de liens Administration.
    Piloté par la config `admin_catalogue` (rechargeable / extensible sans rebuild). 100 % local.
    """
    try:
        cat = json.loads(runtime_config.effective("admin_catalogue") or "[]")
    except ValueError:
        cat = []
    return {"catalogue": cat if isinstance(cat, list) else []}


def _cible_interdite(url: str) -> str | None:
    """
    Raison de refuser de sonder `url`, ou None. La route sonde des URL fournies par l'écran :
    sans garde-fou, n'importe quel poste du réseau pouvait lui faire interroger les services
    INTERNES du serveur (audit du 28/09/2026, M9). On garde le cas d'usage — des services du
    LAN, 192.168… compris — et on refuse ce qui n'est jamais un lien d'administration :
    autre schéma que http(s), boucle locale, adresse de métadonnées (169.254…), et nom d'hôte
    sans domaine (`postgres`, `backend`, `tika` : des conteneurs voisins).
    """
    import ipaddress
    try:
        u = httpx.URL(url)
    except Exception:  # noqa: BLE001
        return "adresse illisible"
    if u.scheme not in ("http", "https"):
        return "seuls http et https sont vérifiés"
    hote = (u.host or "").lower()
    if not hote or hote == "localhost" or hote.endswith(".localhost"):
        return "adresse locale du serveur"
    try:
        ip = ipaddress.ip_address(hote)
    except ValueError:
        return None if "." in hote else "nom interne (conteneur voisin ?)"
    if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast:
        return "adresse réservée"
    return None


@router.post("/system/admin-links/verifier", tags=["Système"])
async def verifier_admin_links(body: VerifierLiensRequest) -> dict:
    """
    Vérifie l'état des liens Administration — **SORTIE RÉSEAU**, sur action confirmée de l'utilisateur
    (bouton « Vérifier les liens », passant par la confirmation « Demandes Mise à jour internet »).
    N'envoie QUE les URLs à tester : jamais un document, un tag, un résumé, un chemin ni un nom de fichier.

    Par URL :
      - `ok`          : le site répond (2xx/3xx sur le même hôte) ;
      - `deplace`     : redirigé vers un AUTRE hôte → `url_finale` proposée (service déplacé) ;
      - `mort`        : 404 / 410 (page supprimée) ;
      - `injoignable` : DNS / timeout / erreur réseau / code ≥ 400.
    """
    async def sonde(client: httpx.AsyncClient, method: str, url: str) -> tuple[int, str]:
        if method == "HEAD":
            r = await client.head(url)
            return r.status_code, str(r.url)
        # GET en streaming : suit les redirections sans télécharger le corps de la page.
        async with client.stream("GET", url) as r:
            return r.status_code, str(r.url)

    async def tester(client: httpx.AsyncClient, url: str) -> dict:
        raison = _cible_interdite(url)
        if raison:
            return {"url": url, "statut": "injoignable", "code": None, "raison": raison}
        try:
            code, finale = await sonde(client, "HEAD", url)
            if code in (403, 405, 501):        # HEAD refusé → on retente en GET
                code, finale = await sonde(client, "GET", url)
        except Exception:  # noqa: BLE001
            try:
                code, finale = await sonde(client, "GET", url)
            except Exception:  # noqa: BLE001
                return {"url": url, "statut": "injoignable", "code": None}
        if code in (404, 410):
            return {"url": url, "statut": "mort", "code": code}
        if 200 <= code < 400:
            deplace = _hote_url(finale) != _hote_url(url)
            res = {"url": url, "statut": "deplace" if deplace else "ok", "code": code}
            if deplace:
                res["url_finale"] = finale
            return res
        return {"url": url, "statut": "injoignable", "code": code}

    urls = [u for u in dict.fromkeys(body.urls) if u and u.strip()]
    if not urls:
        return {"resultats": []}
    timeout = httpx.Timeout(connect=5.0, read=8.0, write=5.0, pool=5.0)
    async with httpx.AsyncClient(
        timeout=timeout, follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (Matotheque LinkCheck)"},
    ) as client:
        resultats = await asyncio.gather(*[tester(client, u) for u in urls])
    return {"resultats": list(resultats)}


# ─── Statut des services (sous /api → fiable derrière le proxy) ───────────────

async def _etat_service(url: str, path: str = "", headers: dict[str, str] | None = None) -> str:
    """3 états : 'ok' (répond <400) · 'busy' (joignable mais lent = occupé) · 'down' (injoignable)."""
    import httpx
    if not url:
        return "down"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=2.0, read=3.0, write=3.0, pool=3.0),
                                     headers=headers) as c:
            r = await c.get(url.rstrip("/") + path)
            return "ok" if r.status_code < 400 else "busy"
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return "down"        # injoignable = PC éteint / pare-feu / DNS
    except httpx.TimeoutException:
        return "busy"        # connecté mais lent = occupé (ex. Ollama charge un modèle)
    except Exception:  # noqa: BLE001
        return "down"


# ─── Voyant d'Ollama lu chez la passerelle AIGUILLEUR ────────────────────────
#
# `GET {aiguilleur_url}/status` répond en ~10 ms depuis la sonde INTERNE de la passerelle (toutes
# les 20 s) : il n'appelle pas Ollama, et reste juste quand PC-GAME est éteint — au lieu d'attendre
# nos 3 s de délai. Contrat fourni par l'AIGUILLEUR le 29/09/2026 ; ses quatre règles, chacune née
# d'une erreur réelle chez un client :
#   1. lire `etat`, JAMAIS `disponible` (null se lit « absent » autant qu'« inconnu ») ;
#   2. un mot d'`etat` inconnu ne fait pas basculer au rouge (une version future peut en ajouter) ;
#   3. `perime: true` vaut « inconnu », quel que soit le reste ;
#   4. si l'appel échoue, c'est la passerelle ou le réseau qui manque, pas l'IA → gris, pas rouge.

AIGUILLEUR_CACHE_S = 10.0          # sa sonde ne tourne que toutes les 20 s : rien à perdre
_cache_aiguilleur: dict[str, tuple[float, str, str | None]] = {}
_ETATS_AIGUILLEUR = {"disponible": "ok", "indisponible": "down"}


async def _lire_status_aiguilleur(url: str) -> dict | None:
    """Corps de `/status`, ou None si la passerelle ne répond pas (proprement)."""
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(2.0), headers=entetes_projet()) as c:
            r = await c.get(url.rstrip("/") + "/status")
        corps = r.json() if r.status_code == 200 else None
        return corps if isinstance(corps, dict) else None
    except Exception:  # noqa: BLE001 — réseau, JSON invalide : même verdict, « inconnu »
        return None


async def _etat_aiguilleur(url: str) -> tuple[str, str | None]:
    """(état 'ok' | 'down' | 'inconnu', libellé affichable) — mis en cache 10 s par processus."""
    maintenant = asyncio.get_running_loop().time()
    en_cache = _cache_aiguilleur.get(url)
    if en_cache and maintenant - en_cache[0] < AIGUILLEUR_CACHE_S:
        return en_cache[1], en_cache[2]
    corps = await _lire_status_aiguilleur(url)
    if corps is None:
        etat, libelle = "inconnu", "Passerelle IA injoignable — état de l'IA inconnu"
    elif corps.get("perime") is True:
        etat, libelle = "inconnu", "Mesure de la passerelle trop ancienne — état de l'IA inconnu"
    else:
        etat = _ETATS_AIGUILLEUR.get(corps.get("etat"), "inconnu")
        libelle = corps.get("libelle") if isinstance(corps.get("libelle"), str) else None
    _cache_aiguilleur[url] = (maintenant, etat, libelle)
    return etat, libelle


async def _sonde_ollama(ollama_url: str) -> dict:
    """Voyant d'Ollama : chez la passerelle si `aiguilleur_url` est réglé, sinon Ollama lui-même."""
    aiguilleur = (runtime_config.effective("aiguilleur_url") or "").strip()
    if aiguilleur:
        etat, libelle = await _etat_aiguilleur(aiguilleur)
        return {"etat": etat, "source": "aiguilleur", "libelle": libelle}
    return {"etat": await _etat_service(ollama_url, "/api/tags", headers=entetes_projet()),
            "source": "ollama"}


@router.get("/system/antivirus", tags=["Système"])
async def antivirus_tableau_de_bord(db: AsyncSession = Depends(get_db)) -> dict:
    """
    Ce que l'antivirus a réellement examiné — et surtout ce qu'il n'a PAS examiné.

    Un tableau de bord antivirus qui n'affiche que « service : OK » ne dit rien d'utile : ce
    qui compte n'est pas que `clamd` réponde, c'est **combien de documents sont passés sans
    être regardés**. Trois populations, à ne jamais confondre :

    - **`sain`** — examiné, rien trouvé. Le seul état qui affirme quelque chose.
    - **`non_scanne`** — trop gros pour la limite `INSTREAM` de `clamd`, ou `clamd` muet au
      moment de l'indexation. Le document est indexé, **il n'a pas été examiné**.
    - **`inconnu` (NULL)** — indexé avant que Matothèque ne sache distinguer les deux cas
      (< v1.79.0). On ignore ce qui a été fait ; ce n'est ni un constat, ni une garantie.

    Les plus gros non examinés sont listés parce que c'est exactement là qu'était le défaut :
    la protection décroissait avec la taille du fichier.
    """
    from sqlalchemy import func

    from models.document import Document
    from services import clamav_service

    lignes = (await db.execute(
        select(Document.antivirus, func.count(), func.coalesce(func.sum(Document.taille_octets), 0))
        .group_by(Document.antivirus)
    )).all()

    repartition = {(etat or "inconnu"): {"documents": n, "octets": int(o)} for etat, n, o in lignes}
    total = sum(v["documents"] for v in repartition.values())

    # Aperçu NOMINATIF des états sur lesquels on peut agir. « sain » n'y figure pas : lister
    # 60 000 documents corrects n'apprend rien. Triés par taille décroissante — la limite de
    # ClamAV se franchit par le haut, donc les premiers sont les plus significatifs.
    apercus: dict[str, list[dict]] = {}
    for etat in (clamav_service.INFECTE, clamav_service.NON_SCANNE, clamav_service.DESACTIVE):
        lignes_etat = (await db.execute(
            select(Document.id, Document.nom, Document.chemin,
                   Document.taille_octets, Document.erreur)
            .where(Document.antivirus == etat)
            .order_by(Document.taille_octets.desc().nullslast())
            .limit(20)
        )).all()
        if lignes_etat:
            apercus[etat] = [
                {"id": str(i), "nom": nom, "chemin": chemin,
                 "taille_octets": t or 0, "detail": err}
                for i, nom, chemin, t, err in lignes_etat
            ]

    # Population qui ne PEUT PAS être scannée, quelle que soit sa fiche : au-delà de la
    # limite INSTREAM, clamd refuse. On la calcule sur la TAILLE, donc sans rien relire du
    # disque — c'est la seule réponse instantanée à « qu'est-ce qui m'échappe ? ».
    limite = settings.clamav_stream_max_mo * 1024 * 1024
    trop_gros, trop_gros_octets = (await db.execute(
        select(func.count(), func.coalesce(func.sum(Document.taille_octets), 0))
        .where(Document.taille_octets > limite)
    )).one()

    joignable = await clamav_service.check_health()
    return {
        "limite": {
            "octets": limite,
            "mo": settings.clamav_stream_max_mo,
            "documents_au_dessus": int(trop_gros),
            "octets_au_dessus": int(trop_gros_octets),
        },
        "service": {
            "actif": bool(settings.clamav_enabled and settings.clamav_host),
            "joignable": joignable,
            "adresse": f"{settings.clamav_host}:{settings.clamav_port}" if settings.clamav_host else None,
        },
        "total_documents": total,
        "repartition": repartition,
        "a_examiner": (repartition.get("non_scanne", {}).get("documents", 0)
                       + repartition.get("inconnu", {}).get("documents", 0)),
        # Par état : le nom des fichiers concernés. Pour un fichier infecté, `detail` porte
        # la signature relevée par ClamAV — c'est ce qui permet de décider quoi en faire.
        "apercus": apercus,
    }


SONDE_DELAI_MAX_S = 6.0            # plafond par sonde — loin sous les 30 s du client web


@router.get("/system/services", tags=["Système"])
async def services_status() -> dict:
    """
    Statut live des services externes (voyant 3 états : ok / busy / down).

    Les sondes partent EN MÊME TEMPS : la réponse attend la plus lente, pas leur somme.
    Enchaînées, elles coûtaient ~2,6 s en prod (Tika 36 ms, Ollama 441, ClamAV 111,
    BookStack 805, transcription 482 — mesures du 29/09/2026).
    """
    tika = TikaService()
    ollama = OllamaService()
    from services import clamav_service
    from services.bookstack_service import BookStackService
    from services import transcription_service
    clamav_url = f"{settings.clamav_host}:{settings.clamav_port}" if settings.clamav_host else "désactivé"
    bookstack = BookStackService()
    transcription_url = runtime_config.effective("transcription_url") or ""
    transcription_configure = transcription_service.is_enabled()

    async def _faux() -> bool:
        return False

    async def _borne(sonde, defaut):
        # Une sonde qui traîne ne doit condamner QU'ELLE : la réponse attend la plus lente, et
        # au-delà du délai du navigateur (30 s) l'interface affiche tous les voyants en rouge.
        try:
            return await asyncio.wait_for(sonde, SONDE_DELAI_MAX_S)
        except asyncio.TimeoutError:
            return defaut

    tika_ok, ollama_sonde, clamav_ok, bookstack_ok, transcription_ok = await asyncio.gather(
        _borne(tika.check_health(), False),
        _borne(_sonde_ollama(ollama.base_url), {"etat": "busy", "source": "delai"}),
        _borne(clamav_service.check_health(), False),
        _borne(bookstack.check_health() if bookstack.configured else _faux(), False),
        _borne(transcription_service.check_health() if transcription_configure else _faux(), False),
    )
    return {
        "tika":      {"url": tika.base_url,     "ok": tika_ok},
        "ollama":    {"url": ollama.base_url,   "ok": ollama_sonde["etat"] == "ok", **ollama_sonde},
        "clamav":    {"url": clamav_url,         "ok": clamav_ok},
        "bookstack": {"url": bookstack.base_url, "ok": bookstack_ok, "configure": bookstack.configured},
        "transcription": {"url": transcription_url, "configure": transcription_configure,
                          "ok": transcription_ok},
    }


# ─── Modèles IA disponibles (dynamique depuis Ollama) ─────────────────────────

_UNCENSORED_RE = re.compile(r"uncensored|uncensured|abliterat|dolphin|mythos", re.IGNORECASE)


def _classe_nom(name: str) -> str:
    """Classe déduite du NOM (fallback local, sans réseau)."""
    n = name.lower()
    return "uncensored" if (_UNCENSORED_RE.search(n) or "hf.co/" in n) else "officiel"


@router.get("/system/model-status", tags=["Système"])
async def model_status(usage: str = Query(default="rapport")) -> dict:
    """
    Le modèle d'un usage (défaut `rapport`) est-il **chargé en mémoire** (génération instantanée)
    ou à froid (il faudra le charger — potentiellement long pour un gros modèle) ?
    """
    from services import runtime_config
    from services.ollama_service import OllamaService
    modele = runtime_config.model_for(usage)
    ollama = OllamaService()
    charge = await ollama.is_loaded(modele) if modele else False
    return {"usage": usage, "modele": modele, "charge": charge}


@router.post("/system/warm-model", tags=["Système"])
async def warm_model(usage: str = Query(default="rapport")) -> dict:
    """
    Pré-charge le modèle d'un usage en mémoire (« Préparer le modèle ») pour que la prochaine
    génération démarre sans attente. Best effort ; renvoie l'état après tentative.
    """
    import time as _time
    from services import runtime_config
    from services.ollama_service import OllamaService
    modele = runtime_config.model_for(usage)
    if not modele:
        raise HTTPException(status_code=400, detail="Aucun modèle configuré pour cet usage")
    ollama = OllamaService()
    t0 = _time.monotonic()
    ok = await ollama.warm(modele)
    return {"usage": usage, "modele": modele, "ok": ok, "charge": ok,
            "duree_ms": int((_time.monotonic() - t0) * 1000)}


@router.get("/system/models", tags=["Système"])
async def list_models(
    check_updates: bool = Query(default=False),
    vram_go: float = Query(default=16, gt=0, le=512, description="VRAM du GPU, pour les recommandations"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Liste les modèles Ollama installés (nom + taille). Si `check_updates=true`,
    ajoute `update: true|false|null` (registre Ollama) ET **persiste la classe**
    (officiel/uncensored) en base. Sans vérif, on **relit la classe persistée** (ou déduite
    du nom si jamais vérifiée) — pas de re-devinette.
    """
    import asyncio

    from models.model_meta import ModelMeta

    try:
        ollama = OllamaService()
        modeles = await ollama.list_models_detailed()
        if check_updates and modeles:
            verdicts = await asyncio.gather(
                *(ollama.check_update(m["name"], m.get("digest", "")) for m in modeles),
                return_exceptions=True,
            )
            for m, v in zip(modeles, verdicts):
                # `update` (bool|None) = compat UI existante ; `update_statut` = libellé clair.
                #   True→maj_dispo · False→a_jour · "absent"→hors registre (import perso) · "injoignable"→réseau.
                if isinstance(v, BaseException):
                    m["update"], m["update_statut"] = None, "injoignable"
                elif v is True:
                    m["update"], m["update_statut"] = True, "maj_dispo"
                elif v is False:
                    m["update"], m["update_statut"] = False, "a_jour"
                elif v == "absent":
                    m["update"], m["update_statut"] = None, "absent"
                else:  # "injoignable" ou inattendu
                    m["update"], m["update_statut"] = None, "injoignable"
            # Persister la classe seulement si le registre a bien répondu (au moins un verdict
            # ferme) — sinon un souci réseau classerait tout en « uncensored » à tort.
            if any(m.get("update") in (True, False) for m in modeles):
                for m in modeles:
                    # Hors registre (absent = import perso) → uncensored ; sinon nom/registre.
                    # Un modèle « injoignable » n'est PAS reclassé uncensored (souci réseau ≠ import perso).
                    classe = "uncensored" if m.get("update_statut") == "absent" else _classe_nom(m["name"])
                    existing = await db.get(ModelMeta, m["name"])
                    if existing:
                        existing.classe = classe
                    else:
                        db.add(ModelMeta(name=m["name"], classe=classe))
                await db.commit()

        # Attacher la classe PERSISTÉE (ou fallback nom si jamais vérifiée).
        rows = (await db.execute(select(ModelMeta))).scalars().all()
        metamap = {r.name: r for r in rows}
        from services import model_catalog
        evaluee_le = None
        for m in modeles:
            meta = metamap.get(m["name"])
            m["classe"] = (meta.classe if meta else None) or _classe_nom(m["name"])
            # Descriptif + évaluation (icône « i » + tableau comparatif). L'évaluation
            # PERSISTÉE (« Mettre à jour le tableau ») prime : elle vient des faits mesurés.
            # Sinon on retombe sur la base écrite à la main, puis sur une dérivation.
            if meta and meta.evaluation:
                m["info"] = meta.evaluation
                if meta.evaluee_le and (evaluee_le is None or meta.evaluee_le > evaluee_le):
                    evaluee_le = meta.evaluee_le
            else:
                m["info"] = model_catalog.decrire(m["name"], m.get("size", 0), m.get("parametres"))

        # `defaut` = `default_model` (compat). ⚠️ Ce N'EST PAS forcément le modèle appliqué :
        # la génération route par USAGE (`model_for("rapport")`). L'interface affichait
        # « Auto : llama3.1 » alors qu'un rapport partait sur Qwen3.6-35B (43 Go) — l'utilisateur
        # croyait lancer un modèle rapide et se heurtait à un délai d'attente. On expose donc
        # le modèle réellement retenu POUR CHAQUE USAGE.
        # Recommandations par usage : calculées depuis les évaluations PERSISTÉES (capacités
        # réelles, taille, MoE). Tant que « Mettre à jour le tableau » n'a pas tourné, il n'y a
        # rien de fiable à proposer → null, et l'interface garde son heuristique de secours.
        evaluees = {m["name"]: m["info"] for m in modeles if m.get("info", {}).get("capacites")}
        recommandations = model_catalog.recommander(evaluees, vram_go) if evaluees else None
        # Origine d'affichage (plan liste-modeles) : tout ce qu'Ollama installe est MATO. Les modèles
        # GECO restent dans un champ À PART (`externes`) : le code qui lit `models` (réparation,
        # recommandations, tableau) ne doit jamais prendre un modèle GECO pour un modèle installé.
        for m in modeles:
            m["origine"] = "MATO"
            m["selectionnable"] = True
        # Les modèles GECO ne sont sélectionnables que si le bouton « IA GECO » est activé ET la liste
        # disponible (`lire_externes`) ; `embedding: true` = à masquer (pas de génération de texte).
        externes_etat, externes = await modeles_externes.lire_externes()
        return {
            "ia_destination": modeles_externes.destination_ia(),
            "geco_modele": runtime_config.effective("geco_modele").strip(),
            "models": modeles,
            "externes": externes,
            "externes_etat": externes_etat,
            "evaluee_le": evaluee_le.isoformat() if evaluee_le else None,
            "recommandations": recommandations,
            "defaut": runtime_config.effective("default_model"),
            "par_usage": {u: runtime_config.model_for(u)
                          for u in ("rapport", "chat", "enrichissement", "vision", "embeddings")},
        }
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("Liste des modèles indisponible", erreur=str(exc))
        raise HTTPException(status_code=503, detail=f"Ollama injoignable : {motif(exc)}")


def _usages_effectifs() -> dict[str, str]:
    """
    Modèle RÉELLEMENT appelé pour chaque usage. Les embeddings et la vision ne passent pas par
    `model_for` (qui retombe sur `default_model`) : les analyser par `model_for` signalerait
    llama3.1 comme « modèle d'embeddings inadapté » alors que la recherche n'y touche jamais.
    """
    usages = {u: runtime_config.model_for(u) for u in ("rapport", "chat", "enrichissement", "resume_modele")}
    usages["embeddings"] = runtime_config.modele_embeddings()
    # Repli des embeddings : DORMANT depuis l'étape 5 du plan lots IA — l'indexation ne bascule plus
    # dessus (768 dimensions contre les 4096 stockées, vecteurs incomparables à ceux de la recherche).
    # On le garde pourtant déclaré ici : sans cette ligne, nomic-embed-text passerait pour « non
    # utilisé » et deviendrait candidat à la suppression (protection inchangée).
    usages["embeddings_repli"] = runtime_config.modele_embeddings_repli()
    usages["vision"] = runtime_config.usage_model("vision") or runtime_config.effective("vision_model")
    return usages


@router.get("/system/diagnostic-ia", tags=["Système"])
async def diagnostic_ia(
    vram_go: float = Query(default=16, gt=0, le=512, description="VRAM du GPU (Ollama ne l'expose pas)"),
    ram_go: float | None = Query(default=None, gt=0, le=4096),
    gpu: str = Query(default="", max_length=80),
) -> dict:
    """
    Analyse de l'installation IA (modèles, quantisations, templates, VRAM, usages) — **100 % local** :
    seule l'API d'Ollama est interrogée. Rend les constats, et deux prompts : l'un pour une
    synthèse par l'IA locale, l'autre à copier dans une IA web (rien n'est envoyé par l'app).
    """
    from services import diagnostic_ia as diag

    try:
        faits = await diag.collecter(OllamaService().base_url)
    except Exception as exc:  # noqa: BLE001
        log.warning("Diagnostic IA impossible", erreur=str(exc))
        raise HTTPException(status_code=503, detail=f"Ollama injoignable : {motif(exc)}")

    usages = _usages_effectifs()
    constats = diag.analyser(faits, usages, vram_go, runtime_config.modele_epingle(),
                             num_ctx=runtime_config.num_ctx())
    systeme, utilisateur = diag.prompt_synthese_locale(faits, usages, constats, vram_go, ram_go, gpu)
    return {
        **faits,
        "vram_go": vram_go,
        "ram_go": ram_go,
        "usages": usages,
        "constats": diag.constats_dict(constats),
        "prompt_internet": diag.prompt_internet(faits, usages, constats, vram_go, ram_go, gpu),
        "prompt_local": {"systeme": systeme, "utilisateur": utilisateur},
    }


@avec_usage("resume")
async def _resume_ia(nom: str, m: dict) -> str:
    """
    Fait rédiger par l'IA LOCALE une phrase décrivant un modèle qu'aucune base ne connaît. On ne
    lui donne que des faits (taille, paramètres, quantisation, capacités) et on lui interdit
    d'évaluer la qualité : un modèle qui juge un autre modèle qu'il ne connaît pas invente.
    Best effort : en cas d'échec, l'évaluation dérivée des faits suffit.
    """
    from services import prompts
    prompt = prompts.rendre(   # registre (prompts A3c)
        "modeles.resume_local", nom=nom, parametres=m.get("parametres") or "paramètres inconnus",
        taille_go=m.get("taille_go"), quantisation=m.get("quantisation") or "quantisation inconnue",
        architecture="MoE" if m.get("moe") else "dense",
        capacites=", ".join(m.get("capacites") or []) or "inconnues")
    try:
        texte = await OllamaService().generate(prompt, model=runtime_config.model_for("resume_modele"))
        return " ".join((texte or "").strip().split())[:300]
    except Exception as exc:  # noqa: BLE001
        log.warning("Résumé de modèle par l'IA impossible", modele=nom, erreur=str(exc))
        return ""


@router.post("/system/models/reevaluer", tags=["Système"])
async def reevaluer_modeles(
    vram_go: float = Query(default=16, gt=0, le=512),
    avec_ia: bool = Query(default=False, description="Faire résumer par l'IA locale les modèles non répertoriés"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Recalcule le **tableau comparatif des modèles** depuis les faits de l'installation (diagnostic),
    et le persiste. Sans ça, le tableau retombait sur une base écrite à la main : elle vieillit
    (elle a longtemps cité un modèle supprimé) et n'a rien à dire des modèles importés.

    **100 % local** : Ollama seul est interrogé, et l'IA locale n'intervient que sur demande
    (`avec_ia`) pour résumer les modèles non répertoriés.
    """
    from models.model_meta import ModelMeta
    from services import diagnostic_ia as diag
    from services import model_catalog

    try:
        faits = await diag.collecter(OllamaService().base_url)
    except Exception as exc:  # noqa: BLE001
        log.warning("Ré-évaluation impossible", erreur=str(exc))
        raise HTTPException(status_code=503, detail=f"Ollama injoignable : {motif(exc)}")

    usages = _usages_effectifs()
    constats = diag.constats_dict(diag.analyser(faits, usages, vram_go, runtime_config.modele_epingle(),
                                                num_ctx=runtime_config.num_ctx()))
    charges = {c["nom"]: c for c in faits["charges"]}
    maintenant = datetime.now(timezone.utc)
    evaluations = {}

    for m in faits["modeles"]:
        nom = m["nom"]
        connu = any(cle in nom.lower() for cle, _ in model_catalog._KB)
        resume = await _resume_ia(nom, m) if (avec_ia and not connu) else ""
        evaluation = model_catalog.evaluer(
            m, vram_go, [c for c in constats if c["modele"] == nom], charges.get(nom), usages, resume)
        evaluations[nom] = evaluation
        ligne = await db.get(ModelMeta, nom)
        if ligne is None:
            ligne = ModelMeta(name=nom, classe=_classe_nom(nom))
            db.add(ligne)
        ligne.evaluation = evaluation
        ligne.evaluee_le = maintenant
    await db.commit()
    return {
        "evaluations": evaluations,
        "recommandations": model_catalog.recommander(evaluations, vram_go),
        "par_usage": usages,
        "evaluee_le": maintenant.isoformat(),
        "vram_go": vram_go,
    }


class PullRequest(BaseModel):
    """Modèle à télécharger / mettre à jour."""
    name: str


@router.post("/system/models/pull", tags=["Système"])
async def pull_model(body: PullRequest):
    """
    Met à jour (ou télécharge) un modèle via `ollama pull`, en streaming NDJSON
    (chaque ligne = progression). Le front lit le flux pour afficher l'avancement.
    """
    from fastapi.responses import StreamingResponse

    async def _stream():
        try:
            async for line in OllamaService().pull_stream(body.name):
                yield line + "\n"
        except Exception as exc:
            import json as _json
            yield _json.dumps({"error": str(exc)}) + "\n"

    return StreamingResponse(_stream(), media_type="application/x-ndjson")


# ─── Test de connexion par service ────────────────────────────────────────────

@router.post("/system/test/{service}", tags=["Système"])
async def test_service(service: str, body: ConfigUpdate | None = None) -> dict:
    """
    Teste la connexion à un service (tika | ollama | bookstack…).
    Si une URL est fournie dans le body, teste CELLE-CI (avant de sauvegarder) ;
    sinon teste l'URL effective courante.
    """
    overrides = body.model_dump() if body else {}
    if service == "tika":
        url = overrides.get("tika_url") or runtime_config.effective("tika_url")
        ok = await TikaService(base_url=url).check_health()
        return {"service": "tika", "url": url, "ok": ok}
    if service == "ollama":
        url = overrides.get("ollama_url") or runtime_config.effective("ollama_url")
        ok = await OllamaService(base_url=url).check_health()
        return {"service": "ollama", "url": url, "ok": ok}
    if service == "ollama_direct":
        # Testé avec `/api/tags` comme l'autre : ce qu'on veut savoir, c'est qu'un Ollama répond
        # à cette adresse. Un vrai pull ne se teste pas — il téléchargerait plusieurs gigaoctets.
        url = overrides.get("ollama_direct_url") or runtime_config.effective("ollama_direct_url")
        ok = await OllamaService(base_url=url).check_health()
        return {"service": "ollama_direct", "url": url, "ok": ok}
    if service == "aiguilleur":
        # « La passerelle répond-elle à /status ? » — pas « l'IA est-elle disponible ? » : une
        # passerelle joignable qui annonce Ollama éteint est un réglage CORRECT.
        url = (overrides.get("aiguilleur_url") or runtime_config.effective("aiguilleur_url") or "").strip()
        if not url:
            return {"service": "aiguilleur", "url": "", "ok": False,
                    "erreur": "aucune adresse — le voyant sonde Ollama directement"}
        corps = await _lire_status_aiguilleur(url)
        if corps is None:
            return {"service": "aiguilleur", "url": url, "ok": False,
                    "erreur": f"pas de réponse valide de {url.rstrip('/')}/status"}
        return {"service": "aiguilleur", "url": url, "ok": True, "etat": corps.get("etat"),
                "libelle": corps.get("libelle")}
    if service == "modeles_externes":
        # Liste des modèles GECO : on lit l'adresse SAISIE (sinon celle en base) et on dit combien de
        # modèles elle rend. Aucun document ni prompt n'y part : c'est une lecture de liste.
        url = (overrides.get("modeles_externes_url") or runtime_config.effective("modeles_externes_url") or "").strip()
        return {"service": "modeles_externes", "url": url, **(await modeles_externes.tester_liste(url))}
    if service == "ha":
        # Home Assistant : le test doit partir du BACKEND, pas du navigateur. C'est le LXC qui
        # appellera HA au moment de diffuser — lui seul peut dire si l'adresse se résout et si
        # le jeton est accepté. Un « ça marche depuis mon poste » ne prouve rien ici.
        from services.crypto import decrypt, is_encrypted

        url = (overrides.get("ha_url") or runtime_config.effective("ha_url") or "").strip().rstrip("/")
        jeton = overrides.get("ha_token") or ""
        if not jeton:
            # Rien de saisi → on teste le jeton déjà enregistré (chiffré en base).
            jeton = decrypt(runtime_config.effective("ha_token") or "")
        elif is_encrypted(jeton):
            jeton = decrypt(jeton)
        if not url or not jeton:
            manque = "URL" if not url else "jeton"
            log.warning("Test Home Assistant impossible", cause=f"{manque} manquant")
            return {"service": "ha", "url": url, "ok": False,
                    "erreur": f"{manque} manquant"}
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"{url}/api/", headers={"Authorization": f"Bearer {jeton}"})
            if resp.status_code == 401:
                # Distinguer « adresse joignable mais jeton refusé » de « adresse injoignable » :
                # ce ne sont pas les mêmes réglages à corriger.
                erreur = "jeton refusé (401) — vérifie qu'il vient bien du bon utilisateur"
                log.warning("Test Home Assistant ÉCHOUÉ", url=url, statut=401, cause=erreur)
                return {"service": "ha", "url": url, "ok": False, "erreur": erreur}
            ok = resp.status_code == 200
            if ok:
                log.info("Test Home Assistant OK", url=url)
            else:
                log.warning("Test Home Assistant ÉCHOUÉ", url=url, statut=resp.status_code)
            return {"service": "ha", "url": url, "ok": ok,
                    "erreur": None if ok else f"HTTP {resp.status_code}"}
        except Exception as e:  # noqa: BLE001
            # `str(e)` ne porte que l'adresse et la cause réseau — jamais le jeton, qui vit
            # dans l'en-tête et non dans l'exception.
            log.warning("Test Home Assistant INJOIGNABLE", url=url, erreur=str(e))
            return {"service": "ha", "url": url, "ok": False, "erreur": f"injoignable : {e}"}

    if service == "plex":
        # Comme pour Home Assistant : le test part du SERVEUR, celui qui interrogera Plex.
        from services.crypto import decrypt, is_encrypted

        url = (overrides.get("plex_url") or runtime_config.effective("plex_url") or "").strip().rstrip("/")
        jeton = overrides.get("plex_token") or ""
        if not jeton:
            jeton = decrypt(runtime_config.effective("plex_token") or "")
        elif is_encrypted(jeton):
            jeton = decrypt(jeton)
        jeton = jeton.strip()   # collé avec un espace : httpx refuserait l'en-tête (LocalProtocolError)
        if not url or not jeton:
            return {"service": "plex", "url": url, "ok": False, "erreur": f"{'URL' if not url else 'jeton'} manquant"}
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"{url}/library/sections",
                                        headers={"X-Plex-Token": jeton, "Accept": "application/json"})
            if resp.status_code == 401:
                return {"service": "plex", "url": url, "ok": False, "erreur": "jeton refusé (401)"}
            ok = resp.status_code == 200
            series = 0
            if ok:
                series = sum(1 for d in (resp.json().get("MediaContainer") or {}).get("Directory") or []
                             if d.get("type") == "show")
            return {"service": "plex", "url": url, "ok": ok,
                    "erreur": None if ok else f"HTTP {resp.status_code}",
                    "detail": f"{series} bibliothèque(s) de séries" if ok else None}
        except Exception as e:  # noqa: BLE001 — l'exception ne porte jamais le jeton (il est dans l'en-tête)
            return {"service": "plex", "url": url, "ok": False, "erreur": f"injoignable : {type(e).__name__}"}

    if service == "transcription":
        # Serveur de transcription (compatible OpenAI). Teste l'URL fournie (avant sauvegarde)
        # ou l'URL effective. Un simple GET /v1/models ou /health suffit à valider la joignabilité.
        url = (overrides.get("transcription_url") or runtime_config.effective("transcription_url") or "").strip().rstrip("/")
        if not url:
            return {"service": "transcription", "url": "", "ok": False, "erreur": "URL non configurée"}
        ok = False
        for chemin in ("/v1/models", "/health", "/"):
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(f"{url}{chemin}")
                if resp.status_code < 500:
                    ok = True
                    break
            except Exception:  # noqa: BLE001
                continue
        return {"service": "transcription", "url": url, "ok": ok}
    if service == "bookstack":
        from services.bookstack_service import BookStackService
        url = overrides.get("bookstack_url") or runtime_config.effective("bookstack_url")
        token_id = overrides.get("bookstack_token_id") or runtime_config.effective("bookstack_token_id")
        # Secret : si fourni dans le formulaire (et pas le masque), on teste celui-ci ;
        # sinon on retombe sur le secret stocké (déchiffré par le service).
        secret_override = overrides.get("bookstack_token_secret")
        if not secret_override or secret_override.strip() in ("", "••••••••"):
            secret_override = None
        bookstack = BookStackService(base_url=url, token_id=token_id, token_secret=secret_override)
        ok = await bookstack.check_health()
        return {"service": "bookstack", "url": url, "ok": ok, "configure": bookstack.configured}
    if service == "huggingface":
        # ⚠️ Appel réseau vers huggingface.co (confirmé côté UI). N'envoie QUE le token.
        from services.crypto import decrypt, is_encrypted
        raw = overrides.get("huggingface_token")
        # Champ vide OU masqué (uniquement des puces •) → utiliser le token STOCKÉ (inchangé côté UI).
        r = (raw or "").strip()
        if not r or set(r) <= {"•", "●", "*"}:
            raw = runtime_config.effective("huggingface_token")
        if not raw:
            return {"service": "huggingface", "ok": False, "erreur": "Aucun token HuggingFace configuré"}
        # .strip() final : un token collé avec une espace / un retour à la ligne en trop
        # (fréquent au copier-coller) faisait échouer l'appel alors que le token est bon.
        token = (decrypt(raw) if is_encrypted(raw) else raw).strip()
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://huggingface.co/api/whoami-v2",
                    headers={"Authorization": f"Bearer {token}"},
                )
            if resp.status_code == 200:
                d = resp.json()
                return {"service": "huggingface", "ok": True,
                        "user": d.get("name") or d.get("fullname"), "type": d.get("type")}
            return {"service": "huggingface", "ok": False, "erreur": f"HTTP {resp.status_code} (token invalide ?)"}
        except Exception as exc:  # noqa: BLE001
            return {"service": "huggingface", "ok": False, "erreur": str(exc)}
    raise HTTPException(status_code=400, detail="Service inconnu (tika | ollama | bookstack | huggingface)")


def _tail(path: Path, n: int) -> tuple[list[str], dict]:
    """
    `n` dernières lignes + DIAGNOSTIC du fichier.

    ⚠️ Avant, cette fonction renvoyait `[]` aussi bien pour un fichier **absent**, **illisible**
    que **vide** → la page Logs était incapable de signaler qu'elle était aveugle (la prod n'a
    produit aucun log pendant des jours sans que rien ne l'indique). On renvoie donc l'état.
    """
    diag: dict = {"existe": False, "taille_octets": 0, "lisible": False, "erreur": None}
    if not path.exists():
        diag["erreur"] = "fichier absent"
        return [], diag
    diag["existe"] = True
    try:
        taille = path.stat().st_size
        diag["taille_octets"] = taille
        # Lecture par la FIN : on ne charge que les derniers Ko. `readlines()` chargeait TOUT le
        # fichier en mémoire (261 Mo constatés) juste pour afficher 100 lignes.
        bloc = min(taille, max(n, 1) * 2048 + 8192)      # ~2 Ko par ligne, large marge
        with path.open("rb") as f:
            f.seek(taille - bloc)
            brut = f.read(bloc)
        texte = brut.decode("utf-8", errors="replace")
        lignes = texte.splitlines()
        if bloc < taille and lignes:
            lignes = lignes[1:]      # 1re ligne probablement tronquée par le seek
        diag["lisible"] = True
        if not lignes:
            diag["erreur"] = "fichier vide"
        return lignes[-n:], diag
    except OSError as exc:
        diag["erreur"] = f"lecture impossible : {exc}"
        return [], diag


@router.get("/logs/tail", tags=["Système"])
async def logs_tail(
    lines: int = Query(default=100, ge=1, le=2000, description="Nombre de lignes à retourner"),
) -> dict:
    """
    Retourne les dernières lignes du log applicatif.

    NOTE : le modèle prévoit une protection « admin » sur cet endpoint.
    DocFlow AI n'a pas encore d'authentification ; la protection devra être
    ajoutée en même temps que le module auth (cf. ROADMAP).
    """
    from logger import etat_fichier_log

    etat = etat_fichier_log()      # le handler fichier a-t-il vraiment été branché ?
    log_file = settings.log_file
    if not log_file:
        return {"lines": [], "count": 0, "source": None, "diagnostic": {
            "actif": False, "erreur": "LOG_FILE non configuré",
            "conseil": "Définir LOG_FILE (ex. /app/logs/docflow-backend.log) et monter ./logs.",
        }}

    path = Path(log_file)
    tail, diag = _tail(path, lines)
    # « aveugle » = on ne peut RIEN montrer alors que des logs devraient exister.
    aveugle = not tail and (not etat.get("actif") or not diag.get("existe") or diag.get("taille_octets") == 0)
    conseil = None
    if aveugle:
        if not etat.get("actif"):
            conseil = ("Le handler fichier n'est PAS actif : les logs partent uniquement sur la sortie "
                       "standard (docker logs). Vérifie les droits du montage ./logs (conteneur = uid 10001) "
                       "puis redémarre le service.")
        elif not diag.get("existe"):
            conseil = "Le fichier n'existe pas encore — il sera créé au prochain message journalisé."
        else:
            conseil = "Le fichier existe mais est vide (aucun message écrit depuis le démarrage)."
    return {
        "lines": tail, "count": len(tail), "source": str(path),
        "diagnostic": {**diag, "actif": etat.get("actif"), "erreur_handler": etat.get("erreur"),
                       "aveugle": aveugle, "conseil": conseil},
    }


@router.post("/system/mailjet/tester")
async def tester_mailjet() -> dict:
    """Connecteur Mailjet (mailing, offre gratuite) : vérifie les clés et liste les expéditeurs.
    SORTIE INTERNET — l'écran la fait confirmer. Un échec est une réponse (ok=false + motif)."""
    from services.mail import mailjet
    try:
        r = await mailjet.tester(runtime_config.effective("mailjet_api_key"),
                                 runtime_config.effective("mailjet_api_secret"))
        return {"ok": True, **r}
    except mailjet.ErreurMailjet as e:
        return {"ok": False, "erreur": str(e)}
