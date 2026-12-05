"""
Entrypoint du WORKER de tâches durables — process/conteneur DÉDIÉ.
==================================================================
Isole l'exécution des jobs (indexation, analyse, enrichissement, réorganisation…)
HORS du process de l'API. Ainsi une opération lourde ou synchrone d'un handler ne
peut plus geler les routes FastAPI (l'API et le worker ne partagent plus d'event-loop).

En déploiement : l'API tourne avec **RUN_WORKER=false** (elle ne fait qu'ENFILER des
jobs) et CE process est le SEUL à exécuter le worker → une seule reprise des jobs
orphelins au démarrage (plus de double avec `uvicorn --workers`).

Lancement : `python worker.py` (voir le service `worker` des docker-compose).
"""
import asyncio

from config import get_settings
from logger import configure_logging, get_logger

settings = get_settings()
configure_logging(level=settings.log_level, log_format=settings.log_format, log_file=settings.log_file)
log = get_logger(__name__)


async def main() -> None:
    log.info("Worker dédié — démarrage", version=settings.app_version)

    # Schéma idempotent (le worker peut démarrer avant/sans l'API).
    from database import init_db
    await init_db()

    # Config runtime (URLs/modèles surchargés en base).
    try:
        from database import AsyncSessionLocal
        from services import runtime_config
        async with AsyncSessionLocal() as db:
            await runtime_config.load(db)
        runtime_config.journaliser_effectif(log)
    except Exception as e:  # noqa: BLE001 — non bloquant
        log.warning("Config runtime non chargée (worker)", erreur=str(e))

    # Enregistrer les handlers réels (@register) PUIS démarrer la boucle.
    from services import job_handlers  # noqa: F401
    from services import connector_jobs  # noqa: F401 — handler index_connector
    from services import regroupement_jobs  # noqa: F401 — handler analyse_regroupement
    from services import compare_jobs  # noqa: F401 — handler comparatif
    from services import rapport_jobs  # noqa: F401 — handler rapport
    from services import wiki_jobs  # noqa: F401 — handler index_wiki
    from services import musique_jobs  # noqa: F401 — handler musique
    from services import video_jobs  # noqa: F401 — handler video
    from services import idees_evolution  # noqa: F401 — handler idees_evolution (cloche)
    from services.rangement import jobs as _inventaire_jobs  # noqa: F401 — inventaire_scan/nuit/import
    from services import docs_cockpit  # noqa: F401 — docs du cockpit → BookStack
    from services import rattrapage_nuit  # noqa: F401 — rattrapage de nuit (erreurs, IA, vecteurs)
    from services.mail import releve as _mail_releve  # noqa: F401 — relève des boîtes mail (étape 14)
    from services.mail import indesirables as _mail_indesirables  # noqa: F401 — mails douteux, IA locale (M2)
    from services.mail import tri as _mail_tri  # noqa: F401 — catégorie et statut proposés, IA locale (M4)
    from services.mail import pieces as _mail_pieces  # noqa: F401 — pièces jointes rangées, IA locale (M5)
    from services.contacts import synchro as _contacts_synchro  # noqa: F401 — synchro des carnets (D4)
    from services.agenda import synchro as _agenda_synchro  # noqa: F401 — synchro des agendas (D5)
    from services.taches import synchro as _taches_synchro  # noqa: F401 — synchro des listes de tâches (D6)
    from services import briefing as _briefing  # noqa: F401 — briefing « tasse de café », IA locale (D8)
    from services import job_worker
    await job_worker.start()
    log.info("Worker dédié prêt — en attente de jobs",
             concurrence_gpu=job_worker.CONCURRENCE_GPU, concurrence_io=job_worker.CONCURRENCE_IO)

    try:
        await asyncio.Event().wait()  # tourne indéfiniment
    finally:
        await job_worker.stop()
        from services import http_partage
        await http_partage.fermer_tout()   # pools de connexions httpx partagés (étape 16)


if __name__ == "__main__":
    asyncio.run(main())
