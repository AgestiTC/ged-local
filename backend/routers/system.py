"""
Router Système — /api/version, configuration éditable (/api/system/config), rattrapage de nuit
====================================================================================================
Endpoints d'exploitation imposés par le modèle docker AgestiTC :

  GET /api/version      → version embarquée (source de vérité : fichier VERSION)
  GET /api/system/nouveautes → le CHANGELOG version par version (écran « Nouveautés »)

Le reste de /api/system/* vit dans routers/system_{ia,modeles,services,internet,logs}.py (plan
cohérence-structure, étape 14, lot C). Le liveness probe /healthz (sans préfixe) est défini dans main.py.
"""

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from logger import get_logger
from models.auth import Utilisateur
from services import intentions, modeles_externes, oidc_service, runtime_config
from services.ollama_service import est_geco
from services.reglages_systeme import ConfigUpdate, lien_http, masquer_secrets as _mask_secrets

log = get_logger(__name__)
settings = get_settings()
router = APIRouter()


@router.get("/version", tags=["Système"])
async def get_version() -> dict:
    """Retourne la version de l'application (lue depuis le fichier VERSION racine)."""
    return {"name": settings.app_name, "version": settings.app_version}


@router.get("/system/nouveautes", tags=["Système"])
async def get_nouveautes(depart: int = 0, limite: int = 10) -> dict:
    """Écran « Nouveautés » : le CHANGELOG, version par version, du plus récent au plus ancien."""
    from services import nouveautes
    return nouveautes.page(depart, limite)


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


CLES_IA_GECO = ("ia_destination", "geco_modele")


def _sans_reglages_ia_inchanges(envoye: dict[str, str]) -> dict[str, str]:
    """
    Retire `ia_destination` / `geco_modele` quand la valeur envoyée est CELLE DÉJÀ EN PLACE : ce n'est
    pas une écriture, il n'y a rien à valider. Sans ça, le bouton « Enregistrer » des Paramètres (qui
    renvoie toute la config) échouait dès que le modèle GECO enregistré avait disparu de la liste GECO
    (09/12/2026 : « geco/qwen3.8-27b-… n'est pas dans la liste »), et pour tout non-administrateur
    dès qu'un modèle GECO était réglé. Une VRAIE modification reste contrôlée comme avant.
    """
    garde = dict(envoye)
    for cle in CLES_IA_GECO:
        if cle in garde and (garde[cle] or "").strip() == runtime_config.effective(cle).strip():
            del garde[cle]
    return garde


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


def _valider_mail_auto(envoye: dict) -> None:
    """Traitement automatique des mails : un mode de la liste, un seuil entre 0 et 1, des catégories connues."""
    from services.mail import traitement
    mode = envoye.get("mail_auto_mode")
    if mode is not None and mode.strip() not in traitement.MODES:
        raise HTTPException(status_code=422, detail="mail_auto_mode : « eteint », « a_blanc » ou « actif »")
    seuil = envoye.get("mail_auto_seuil")
    if seuil is not None and seuil.strip():
        try:
            v = float(seuil.strip().replace(",", "."))
        except ValueError:
            v = -1.0
        if not 0.0 <= v <= 1.0:
            raise HTTPException(status_code=422, detail="mail_auto_seuil : un nombre entre 0 et 1 (ex. 0.8)")
        envoye["mail_auto_seuil"] = f"{v:g}"
    for cle in ("mail_auto_categories", "mail_auto_classer_categories", "mail_auto_archiver_categories"):
        cats = envoye.get(cle)
        if cats is not None:
            inconnues = traitement.categories_inconnues(cats)
            if inconnues:
                raise HTTPException(status_code=422, detail=f"{cle} : catégorie inconnue « {inconnues[0]} »")
    # Plan mails-ecrire-boite, étape 5 : interrupteurs « 0 » / « 1 », purge de la corbeille en jours (0 = jamais).
    for cle in ("mail_auto_ecrire_boite", "mail_auto_archiver"):
        v = envoye.get(cle)
        if v is not None and v.strip() and v.strip() not in ("0", "1"):
            raise HTTPException(status_code=422, detail=f"{cle} : « 0 » ou « 1 »")
    jours = envoye.get("mail_auto_corbeille_jours")
    if jours is not None and jours.strip():
        from services.mail import suites_boite
        if not jours.strip().isdigit() or int(jours.strip()) > suites_boite.CORBEILLE_JOURS_MAX:
            raise HTTPException(status_code=422,
                                detail=f"mail_auto_corbeille_jours : un nombre de jours entre 0 (jamais) et {suites_boite.CORBEILLE_JOURS_MAX}")
        envoye["mail_auto_corbeille_jours"] = str(int(jours.strip()))
    racine = envoye.get("mail_archive_racine")
    if racine is not None:
        from services.mail import archive
        motif = archive.racine_valide(racine)
        if motif:
            raise HTTPException(status_code=422, detail=f"mail_archive_racine : {motif}")
        envoye["mail_archive_racine"] = racine.strip().replace("\\", "/").rstrip("/")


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
    from services.rangement import lecture_photos
    if (envoye.get("synology_photos_url") or "").strip() and lien_http(envoye["synology_photos_url"]) is None:
        raise HTTPException(status_code=422, detail="Adresse de Synology Photos : un lien http:// ou https:// complet, "
                                                    "sans identifiant ni mot de passe.")
    heure_photos = (envoye.get("photos_lecture_heure") or "").strip()
    if heure_photos and runtime_config.lire_heure(heure_photos) is None:
        raise HTTPException(status_code=422, detail="photos_lecture_heure : heure attendue au format HH:MM (ex. 02:30)")
    photos = (envoye.get("photos_lecture_plafond") or "").strip()
    if photos and not (photos.isdecimal() and int(photos) <= lecture_photos.PLAFOND_MAX):
        raise HTTPException(status_code=422, detail="photos_lecture_plafond : nombre entier de 0 (coupé) à "
                                                    f"{lecture_photos.PLAFOND_MAX}")


def _nom_chaine(cle: str, valeur) -> str:
    if not isinstance(valeur, str):
        raise HTTPException(status_code=422, detail=f"{cle} : les valeurs doivent être des noms de modèle (texte)")
    return valeur.strip()


async def _valider_intentions(envoye: dict[str, str]) -> None:
    """
    Un usage peut être CONFIÉ à l'AIGUILLEUR (`usage_models[usage] = "usage:<intention>"`,
    services/intentions.py) : contrôlé à l'écriture — 422 si l'usage exige un modèle nommé (embeddings,
    vision), si l'IA n'est pas appelée par la passerelle, ou si celle-ci ne publie pas l'intention.
    `default_model` et `vision_model` restent des noms de modèle : ils servent de repli sans passerelle.
    """
    for cle in ("default_model", "vision_model"):
        if intentions.est_intention(envoye.get(cle)):
            raise HTTPException(status_code=422, detail=f"{cle} : un nom de modèle est attendu, pas une "
                                                        "intention confiée à l'AIGUILLEUR")
    if not (envoye.get("usage_models") or "").strip():
        return
    try:
        tableau = json.loads(envoye["usage_models"])
    except ValueError:
        return
    confies = {u: v for u, v in tableau.items() if intentions.est_intention(v)} if isinstance(tableau, dict) else {}
    if not confies:
        return
    connues = await intentions.publiees()
    for usage, modele in confies.items():
        if refus := intentions.refus_reglage(usage, modele, connues):
            raise HTTPException(status_code=422, detail=refus)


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

    await _valider_intentions(envoye)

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

    # Clic « IA LOCAL » pendant une bascule AUTOMATIQUE (PC-GAME arrêté) : `ia_destination` vaut déjà
    # « local » en base, l'écriture serait ignorée — c'est la bascule automatique qu'il faut lever.
    from services import bascule_geco
    retour_manuel = ((body.ia_destination or "").strip().lower() == modeles_externes.DESTINATION_LOCAL
                     and bascule_geco.en_cours())
    envoye = _sans_reglages_ia_inchanges({k: v for k, v in body.model_dump().items() if v is not None})
    actif_auto = (envoye.get(bascule_geco.CLE_ACTIVE) or "").strip().lower()
    if actif_auto and actif_auto not in ("true", "false"):
        raise HTTPException(status_code=422, detail=f"{bascule_geco.CLE_ACTIVE} : « true » ou « false »")
    _valider_plage_lots(envoye)
    _valider_rattrapage(envoye)
    _valider_mail_auto(envoye)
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
    if retour_manuel:
        await bascule_geco.annuler_par_choix(db)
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
