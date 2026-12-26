"""
Point d'entrée FastAPI — DocFlow AI
=====================================
Initialise l'application, configure le logging, monte les routers.
"""

import json
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from config import get_settings
from database import AsyncSessionLocal, close_db, init_db
from logger import configure_logging, get_logger
from routers import acces_ouvertures as acces_ouvertures_router
from routers import agenda as agenda_router
from routers import agent as agent_poste
from routers import (
    apparence,
    assistant,
    audit,
    auth,
    auth_mail,
    auth_modules,
    bookstack,
    briefing,
    compare,
    conges,
    connectors,
    consignes,
    corbeille,
    doc_applications,
    documents,
    documents_explorateur,
    documents_maintenance,
    dossiers,
    dossiers_indexation,
    dossiers_planning,
    dossiers_veille,
    duplicates,
    emploi_domicile,
    emploi_domicile_contrats,
    emploi_domicile_journal,
    emploi_domicile_visites,
    export,
    extract,
    fiscalite,
    folders,
    generate,
    huggingface,
    inventaire,
    inventaire_infos,
    inventaire_photos,
    inventaire_livres,
    inventaire_musique,
    inventaire_plan,
    inventaire_rangement,
    jobs,
    journal_questions,
    links,
    lecture_voix,
    maison,
    musique,
    netsight,
    notifications,
    partages_cible,
    passerelle,
    plaud,
    presentations,
    projets,
    prompts,
    prompts_systeme,
    rag,
    rapports,
    regles_classement,
    tiers,
    regroupements,
    remarkable,
    scan,
    search,
    securite,
    sources,
    system,
    system_ia,
    system_internet,
    system_logs,
    system_modeles,
    system_services,
    telechargements,
    medias_catalogue,
    medias_recherche,
    templates,
    upload,
    video,
    wiki,
)
from routers import contacts as contacts_router
from routers import dav as dav_router
from routers import documents_erreurs as documents_erreurs_router
from routers import mail as mail_router
from routers import mail_depuis as mail_depuis_router
from routers import mail_modeles as mail_modeles_router
from routers import mail_pieces as mail_pieces_router
from routers import mail_actions as mail_actions_router
from routers import mail_archives as mail_archives_router
from routers import mail_corbeille as mail_corbeille_router
from routers import mail_dossiers as mail_dossiers_router
from routers import mail_membres as mail_membres_router
from routers import mail_reponse as mail_reponse_router
from routers import rappels as rappels_router
from routers import taches as taches_router
from services.crypto import DETAIL_CLE_CHANGEE, CleChangee
from services.erreurs_metier import ErreurMetier
from services.ollama_service import ErreurGeco, OllamaService
from services.tika_service import TikaService

settings = get_settings()

# Configurer le logging en premier (avant tout import qui loguerait)
configure_logging(
    level=settings.log_level,
    log_format=settings.log_format,
    log_file=settings.log_file,
)

log = get_logger(__name__)


async def _seed_prompts() -> None:
    """
    Insère les prompts par défaut (scripts/seed-prompts.json) si la table est vide.
    Idempotent : n'insère rien si des prompts existent déjà.
    """
    from sqlalchemy import func, select

    from models.prompt import PromptPreset

    seed_file = Path(__file__).parent.parent / "scripts" / "seed-prompts.json"
    if not seed_file.exists():
        return

    async with AsyncSessionLocal() as db:
        count = (await db.execute(select(func.count()).select_from(PromptPreset))).scalar_one()
        if count > 0:
            return  # Déjà peuplé

        try:
            presets = json.loads(seed_file.read_text(encoding="utf-8"))
        except Exception:
            return

        for data in presets:
            db.add(PromptPreset(
                nom=data["nom"],
                description=data.get("description"),
                prompt_text=data["prompt_text"],
                categorie=data.get("categorie"),
                modele_prefere=data.get("modele_prefere"),
            ))

        await db.commit()
        log.info("Prompts par défaut insérés", nb=len(presets))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Cycle de vie de l'application : startup → yield → shutdown."""
    log.info(
        "DocFlow AI démarrage",
        version=settings.app_version,
        debug=settings.debug,
    )

    # Initialiser la base de données (crée les tables si besoin en dev)
    try:
        await init_db()
        log.info("Base de données initialisée")
    except Exception as e:
        log.error("Erreur initialisation DB", erreur=str(e))
        raise

    # Insérer les prompts par défaut (si la table est vide)
    try:
        await _seed_prompts()
        log.info("Prompts par défaut vérifiés")
    except Exception as e:
        log.warning("Impossible de seeder les prompts", erreur=str(e))

    # Charger la config runtime (surcharges URLs/modèle depuis la base)
    try:
        from services import runtime_config
        async with AsyncSessionLocal() as db:
            await runtime_config.load(db)
        # Ce que l'application utilisera VRAIMENT (base > environnement), une fois chargée.
        runtime_config.journaliser_effectif(log)
    except Exception as e:
        log.warning("Impossible de charger la config runtime", erreur=str(e))

    # Authentification éteinte : jamais en silence (journal + notification aux administrateurs).
    try:
        from services import acces
        async with AsyncSessionLocal() as db:
            await acces.signaler_auth_eteinte(db)
    except Exception as e:
        log.warning("Impossible de signaler l'état de l'authentification", erreur=str(e))

    # Contributeurs fiscaux (onglet Administration → Aide à la déclaration).
    # Enregistrement EXPLICITE plutôt que par effet de bord d'un import : l'ordre des
    # imports ne doit pas décider de ce qui s'affiche dans un écran fiscal.
    try:
        from services.fiscalite.contributeurs import installer_tous
        installer_tous()
    except Exception as e:
        log.warning("Impossible d'installer les contributeurs fiscaux", erreur=str(e))

    # Vérifier la connectivité des services externes (non bloquant)
    tika = TikaService()
    ollama = OllamaService()

    tika_ok = await tika.check_health()
    ollama_ok = await ollama.check_health()

    if tika_ok:
        log.info("Tika disponible", url=runtime_config.sans_identifiants(tika.base_url), repli=runtime_config.sans_identifiants(tika.repli) if tika.repli else None)
    else:
        log.warning("Tika NON disponible — extraction documentaire indisponible", url=runtime_config.sans_identifiants(tika.base_url))

    if ollama_ok:
        try:
            modeles = await ollama.list_models()
            log.info("Ollama disponible", url=runtime_config.sans_identifiants(ollama.base_url), nb_modeles=len(modeles))
        except Exception:
            log.info("Ollama disponible", url=runtime_config.sans_identifiants(ollama.base_url))
    else:
        log.warning("Ollama NON disponible — génération et embeddings indisponibles", url=runtime_config.sans_identifiants(ollama.base_url))

    # Worker de tâches durables : par défaut dans l'API (mono-conteneur / tests). En déploiement,
    # RUN_WORKER=false → un conteneur `worker` DÉDIÉ l'exécute, ce qui isole l'API des traitements
    # lourds (une indexation ne peut plus geler les routes) et évite le double worker avec `--workers`.
    if settings.run_worker:
        try:
            from services import job_worker
            await job_worker.start()
        except Exception as e:
            log.error("Impossible de démarrer le worker de jobs", erreur=str(e))
    else:
        log.info("Worker de jobs non démarré dans l'API (RUN_WORKER=false) — conteneur worker dédié")

    # Vigie : journalise les gels de la boucle et, au-delà de 10 s, la pile des threads
    # (incident du 01/10/2026 — deux process figés, aucune trace exploitable).
    from services import vigie_boucle
    if settings.vigie_boucle_enabled:
        vigie_boucle.start()

    yield

    # Shutdown
    log.info("DocFlow AI arrêt")
    await vigie_boucle.stop()
    if settings.run_worker:
        try:
            from services import job_worker
            await job_worker.stop()
        except Exception:
            pass
    try:
        from services import http_partage
        await http_partage.fermer_tout()   # pools de connexions httpx partagés (étape 16)
    except Exception as e:  # noqa: BLE001 — l'arrêt ne doit pas échouer ici
        log.warning("Fermeture des clients HTTP impossible", erreur=str(e))
    await close_db()


# --- Application FastAPI ---
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Plateforme locale de gestion documentaire intelligente",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# --- Gestionnaires d'erreurs globaux ---

@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """Retourne un message lisible pour les erreurs de validation Pydantic (422)."""
    errors = exc.errors()
    detail = "; ".join(
        f"{' → '.join(str(l) for l in e['loc'])}: {e['msg']}"
        for e in errors
    )
    log.warning("Erreur de validation", path=str(request.url.path), detail=detail)
    return JSONResponse(status_code=422, content={"detail": detail})


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    """
    Journalise les erreurs HTTP **volontaires** (4xx) — elles ne passaient PAS par le handler
    `Exception` ci-dessous et n'étaient donc **jamais tracées**. Or ce sont justement les erreurs
    « métier » utiles au diagnostic (mot de passe illisible, source introuvable, fichier invalide…).
    Les 404 de navigation restent en `debug` pour ne pas noyer le journal.
    """
    niveau = log.debug if exc.status_code == 404 else log.warning
    niveau("Erreur HTTP", path=str(request.url.path), methode=request.method,
           status=exc.status_code, detail=str(exc.detail)[:300])
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(ErreurMetier)
async def erreur_metier_handler(request: Request, exc: ErreurMetier):
    """Une règle métier refusée par un service (404, 403, 409…) : même réponse et même journal qu'une
    `HTTPException`, sans que le service connaisse HTTP (voir services/erreurs_metier.py)."""
    niveau = log.debug if exc.statut == 404 else log.warning
    niveau("Erreur HTTP", path=str(request.url.path), methode=request.method,
           status=exc.statut, detail=str(exc.detail)[:300])
    return JSONResponse(status_code=exc.statut, content={"detail": exc.detail}, headers=exc.headers)


@app.exception_handler(ErreurGeco)
async def erreur_geco_handler(request: Request, exc: ErreurGeco):
    """Un envoi vers GECO refusé ou en échec (403, 400, 5xx de l'AIGUILLEUR, plafond) : message français, code propre."""
    log.warning("Erreur GECO", path=str(request.url.path), status=exc.status_code)
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.exception_handler(CleChangee)
async def cle_changee_handler(request: Request, exc: CleChangee):
    """Clé Fernet changée : un message qui dit quoi faire, au lieu d'un 500 muet."""
    log.error("Clé de chiffrement changée", path=str(request.url.path), aide=DETAIL_CLE_CHANGEE)
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    """Capture toute exception non gérée — évite les stack traces en prod."""
    log.error(
        "Erreur interne non gérée",
        path=str(request.url.path),
        erreur=str(exc),
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Erreur interne du serveur. Consultez les logs pour le détail."},
    )


# --- Contrôle d'accès (plan d'authentification, étape 2) ---
# Déclaré AVANT le CORS : le CORS l'enveloppe, donc une préflight OPTIONS est traitée sans session
# et les refus 401/403 portent les en-têtes CORS. `reglages_frais` (déclaré plus bas) l'enveloppe à
# son tour : `auth_active` est relu à jour avant toute décision. Toute la politique est dans
# services/acces.py (liste blanche, rôles, CSRF, échec fermé, suspension de secours).
from starlette.middleware.base import BaseHTTPMiddleware  # noqa: E402

from services import acces  # noqa: E402

app.add_middleware(BaseHTTPMiddleware, dispatch=acces.controle_acces)

# --- CORS ---
# Origines autorisées : depuis CORS_ORIGINS (CSV) ou les valeurs par défaut. Liste EXPLICITE
# (jamais « * » avec les cookies) ; la même liste sert au contrôle CSRF.
_cors_origins = acces.origines_cors()

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Ged-Utilise", "X-Ged-Sources", "X-Rag-Question", "X-Rag-Fiche"],  # chat : sources GED + ligne du journal (B3)
)


# --- Réglages frais entre process ---
# `uvicorn --workers 2` : un réglage enregistré n'était vu que du process qui avait reçu le
# PUT (audit du 28/09/2026, H4). Chaque process relit la table `config` au plus toutes les 2 s,
# ici, pour TOUTES les requêtes — y compris les routes qui n'ouvrent pas de session (la page
# Paramètres elle-même). Ne lève jamais : un échec garde le cache.
@app.middleware("http")
async def reglages_frais(request: Request, call_next):
    from services import prompts as registre_prompts
    from services import runtime_config
    from services.ollama_service import priorite_ia
    await runtime_config.rafraichir_si_perime()
    # Prompts système modifiés depuis Paramètres › Prompts (A5) : même règle, au plus toutes les 2 s.
    await registre_prompts.rafraichir_si_perime()
    # Un appel IA fait PENDANT une requête (relecture de prompt, chat, recherche) est attendu à
    # l'écran : priorité « interactif » déclarée à la passerelle (les lots passent par le worker).
    priorite_ia("interactif")
    return await call_next(request)


# --- Chronométrage côté serveur (en-tête Server-Timing) ---
# Le navigateur l'affiche dans l'onglet Réseau › Timing : on y lit la part SERVEUR d'une requête,
# donc la part réseau par différence, sans SSH. Né du plan de performance du 29/09/2026 : ~500 ms
# ressenties depuis PC-GAME pour 3 ms côté serveur — il avait fallu des mesures depuis le LXC pour
# le prouver. Déclaré APRÈS `reglages_frais`, il l'englobe (le dernier middleware déclaré est le
# plus externe). Pour un flux (SSE, streaming), la durée s'arrête à l'envoi des en-têtes.
@app.middleware("http")
async def chronometre(request: Request, call_next):
    debut = time.perf_counter()
    response = await call_next(request)
    response.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - debut) * 1000:.1f}"
    return response

# --- Routers ---
API_PREFIX = "/api"

app.include_router(auth.router,       prefix=API_PREFIX, tags=["Authentification"])
app.include_router(auth_mail.router,  prefix=API_PREFIX, tags=["Authentification"])
app.include_router(auth_modules.router, prefix=API_PREFIX, tags=["Authentification"])  # menus et outils d'une personne
app.include_router(acces_ouvertures_router.router, prefix=API_PREFIX, tags=["Authentification"])  # ce que voit une personne
app.include_router(securite.router,   prefix=API_PREFIX, tags=["Sécurité"])
app.include_router(compare.router,    prefix=API_PREFIX, tags=["Comparatif"])
app.include_router(upload.router,     prefix=API_PREFIX, tags=["Upload"])
app.include_router(extract.router,    prefix=API_PREFIX, tags=["Extraction"])
# ⚠️ ORDRE : les routes fixes (/documents/tree, /dossiers, /groups, /stats, /purge-duplicates…) AVANT
# `documents`, dont `/documents/{document_id}` les avalerait (garde-fou : tests/test_routes_resolution.py).
app.include_router(documents_explorateur.router, prefix=API_PREFIX, tags=["Documents"])
app.include_router(documents_maintenance.router, prefix=API_PREFIX, tags=["Documents"])
app.include_router(documents.router,  prefix=API_PREFIX, tags=["Documents"])
app.include_router(duplicates.router, prefix=API_PREFIX, tags=["Doublons"])
app.include_router(links.router,      prefix=API_PREFIX, tags=["Liens"])
app.include_router(corbeille.router,  prefix=API_PREFIX, tags=["Corbeille"])
app.include_router(presentations.router, prefix=API_PREFIX, tags=["Présentations"])
app.include_router(assistant.router,  prefix=API_PREFIX, tags=["Assistant"])
app.include_router(rag.router,        prefix=API_PREFIX, tags=["RAG applis"])
app.include_router(briefing.router,   prefix=API_PREFIX, tags=["Briefing"])   # tasse de café (D8)
app.include_router(inventaire.router, prefix=API_PREFIX, tags=["Inventaire"])
app.include_router(inventaire_plan.router, prefix=API_PREFIX, tags=["Inventaire"])
app.include_router(inventaire_infos.router, prefix=API_PREFIX, tags=["Inventaire"])
app.include_router(inventaire_photos.router, prefix=API_PREFIX, tags=["Inventaire"])
app.include_router(inventaire_musique.router, prefix=API_PREFIX, tags=["Inventaire"])
app.include_router(inventaire_livres.router, prefix=API_PREFIX, tags=["Inventaire"])
app.include_router(inventaire_rangement.router, prefix=API_PREFIX, tags=["Inventaire"])
app.include_router(agent_poste.router, prefix=API_PREFIX, tags=["Agent de poste"])
app.include_router(generate.router,   prefix=API_PREFIX, tags=["Génération"])
app.include_router(export.router,     prefix=API_PREFIX, tags=["Export"])
app.include_router(search.router,     prefix=API_PREFIX, tags=["Recherche"])
app.include_router(folders.router,    prefix=API_PREFIX, tags=["Dossiers"])
app.include_router(sources.router,    prefix=API_PREFIX, tags=["Sources"])
app.include_router(connectors.router, prefix=API_PREFIX, tags=["Connecteurs"])
app.include_router(regroupements.router, prefix=API_PREFIX, tags=["Regroupements"])
app.include_router(dossiers.router,    prefix=API_PREFIX, tags=["Dossiers"])
app.include_router(dossiers_veille.router,   prefix=API_PREFIX, tags=["Dossiers"])
app.include_router(dossiers_planning.router, prefix=API_PREFIX, tags=["Dossiers"])
app.include_router(dossiers_indexation.router, prefix=API_PREFIX, tags=["Dossiers"])
app.include_router(maison.router,     prefix=API_PREFIX, tags=["Maison"])
app.include_router(lecture_voix.router, prefix=API_PREFIX, tags=["Maison"])
app.include_router(apparence.router, prefix=API_PREFIX, tags=["Apparence"])
app.include_router(fiscalite.router,  prefix=API_PREFIX, tags=["Fiscalité"])
app.include_router(emploi_domicile.router, prefix=API_PREFIX, tags=["Emploi à domicile"])
app.include_router(emploi_domicile_visites.router, prefix=API_PREFIX, tags=["Emploi à domicile"])
app.include_router(emploi_domicile_contrats.router, prefix=API_PREFIX, tags=["Emploi à domicile"])
app.include_router(emploi_domicile_journal.router, prefix=API_PREFIX, tags=["Emploi à domicile"])
app.include_router(conges.router, prefix=API_PREFIX, tags=["Dossiers"])
app.include_router(templates.router,  prefix=API_PREFIX, tags=["Templates"])
app.include_router(prompts.router,    prefix=API_PREFIX, tags=["Prompts"])
app.include_router(rapports.router,   prefix=API_PREFIX, tags=["Historique"])
app.include_router(audit.router,      prefix=API_PREFIX, tags=["Audit"])
app.include_router(bookstack.router,  prefix=API_PREFIX, tags=["BookStack"])
app.include_router(wiki.router,       prefix=API_PREFIX, tags=["Wiki"])
app.include_router(prompts_systeme.router, prefix=API_PREFIX, tags=["Prompts système"])
app.include_router(system.router,     prefix=API_PREFIX, tags=["Système"])
app.include_router(system_ia.router, prefix=API_PREFIX, tags=["Système"])
app.include_router(system_modeles.router, prefix=API_PREFIX, tags=["Système"])
app.include_router(system_services.router, prefix=API_PREFIX, tags=["Système"])
app.include_router(system_internet.router, prefix=API_PREFIX, tags=["Système"])
app.include_router(system_logs.router, prefix=API_PREFIX, tags=["Système"])
app.include_router(jobs.router,       prefix=API_PREFIX, tags=["Jobs"])
app.include_router(huggingface.router, prefix=API_PREFIX, tags=["HuggingFace"])
app.include_router(passerelle.router, prefix=API_PREFIX, tags=["Passerelle"])
app.include_router(plaud.router,      prefix=API_PREFIX, tags=["PLAUD"])
app.include_router(netsight.router,   prefix=API_PREFIX, tags=["NetSight"])
app.include_router(partages_cible.router, prefix=API_PREFIX, tags=["Rangement"])
app.include_router(telechargements.router, prefix=API_PREFIX, tags=["Téléchargements"])
app.include_router(medias_recherche.router, prefix=API_PREFIX, tags=["Recherche de médias"])
app.include_router(medias_catalogue.router, prefix=API_PREFIX, tags=["Recherche de médias"])
app.include_router(remarkable.router, prefix=API_PREFIX, tags=["reMarkable"])
app.include_router(scan.router,       prefix=API_PREFIX, tags=["Scan"])
app.include_router(musique.router,    prefix=API_PREFIX, tags=["Musique"])
app.include_router(projets.router,    prefix=API_PREFIX, tags=["Projets"])
app.include_router(video.router,      prefix=API_PREFIX, tags=["Vidéo"])
app.include_router(notifications.router, prefix=API_PREFIX, tags=["Notifications"])
app.include_router(consignes.router, prefix=API_PREFIX, tags=["Consignes"])
app.include_router(regles_classement.router, prefix=API_PREFIX, tags=["Règles de classement"])
app.include_router(tiers.router, prefix=API_PREFIX, tags=["Tiers et factures"])
app.include_router(doc_applications.router, prefix=API_PREFIX, tags=["Doc des applications"])
app.include_router(journal_questions.router, prefix=API_PREFIX, tags=["Journal des questions"])
app.include_router(dav_router.router, prefix=API_PREFIX, tags=["Agendas et contacts"])
app.include_router(contacts_router.router, prefix=API_PREFIX, tags=["Contacts"])
app.include_router(agenda_router.router, prefix=API_PREFIX, tags=["Agenda"])
app.include_router(taches_router.router, prefix=API_PREFIX, tags=["Tâches"])
app.include_router(rappels_router.router, prefix=API_PREFIX, tags=["Rappels vocaux"])
app.include_router(mail_router.router, prefix=API_PREFIX, tags=["Mails"])
app.include_router(mail_pieces_router.router, prefix=API_PREFIX, tags=["Mails"])
app.include_router(mail_actions_router.router, prefix=API_PREFIX, tags=["Mails"])  # traitement auto, étape 2
app.include_router(mail_archives_router.router, prefix=API_PREFIX, tags=["Mails"])  # mail archivé dans la GED
app.include_router(mail_dossiers_router.router, prefix=API_PREFIX, tags=["Mails"])  # dossiers IMAP (étape 1)
app.include_router(mail_membres_router.router, prefix=API_PREFIX, tags=["Mails"])   # boîte commune : membres
app.include_router(mail_corbeille_router.router, prefix=API_PREFIX, tags=["Mails"])  # corbeille, suppression définitive (étape 4)
app.include_router(mail_reponse_router.router, prefix=API_PREFIX, tags=["Mails"])
app.include_router(mail_depuis_router.router, prefix=API_PREFIX, tags=["Mails"])  # D5c / D6c
app.include_router(mail_modeles_router.router, prefix=API_PREFIX, tags=["Mails"])
app.include_router(documents_erreurs_router.router, prefix=API_PREFIX, tags=["Maintenance"])


# --- Liveness probe (modèle docker AgestiTC) ---
@app.get("/healthz", tags=["Système"])
async def healthz():
    """
    Liveness probe minimaliste : ne fait aucun appel externe.
    Utilisé par le smoke test CI et l'orchestrateur. Retourne toujours 200
    si le process répond.
    """
    return {"status": "ok"}


# --- Health check ---
@app.get("/health", tags=["Système"])
async def health_check():
    """Vérification rapide de l'état de l'application."""
    tika = TikaService()
    ollama = OllamaService()

    tika_ok = await tika.check_health()
    ollama_ok = await ollama.check_health()

    return {
        "status": "ok",
        "version": settings.app_version,
        "services": {
            "tika": {"url": tika.base_url, "disponible": tika_ok},
            "ollama": {"url": ollama.base_url, "disponible": ollama_ok},
        },
    }
