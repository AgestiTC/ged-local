"""
Planificateur des échéances (planning, tâches), des alertes GED, de leur résumé par mail et des briefings du matin : un contrôle par heure.

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio

from database import AsyncSessionLocal
from logger import get_logger


log = get_logger(__name__)


async def _jalons_scheduler() -> None:
    """
    Échéances du planning (« Devenir parent »…) → cloche : un contrôle par heure. Chaque palier n'est
    signalé qu'une fois (services/alertes_jalons.py) ; une erreur n'arrête jamais le cycle.
    """
    from services import alertes_jalons

    await asyncio.sleep(300)   # laisse le démarrage se stabiliser
    while True:
        try:
            async with AsyncSessionLocal() as db:
                await alertes_jalons.signaler_echeances(db)
        except Exception as e:  # noqa: BLE001
            log.warning("Contrôle des échéances du planning échoué", erreur=str(e))
        try:
            from services.taches import alertes as alertes_taches
            async with AsyncSessionLocal() as db:
                await alertes_taches.signaler(db)
        except Exception as e:  # noqa: BLE001
            log.warning("Contrôle des échéances des tâches échoué", erreur=str(e))
        try:
            from services import alertes_ged
            async with AsyncSessionLocal() as db:
                await alertes_ged.signaler(db)
        except Exception as e:  # noqa: BLE001
            log.warning("Alertes GED (nouveaux documents, échecs) échouées", erreur=str(e))
        try:
            from services.fiscalite import rappel as rappel_impots
            async with AsyncSessionLocal() as db:
                await rappel_impots.signaler(db)
        except Exception as e:  # noqa: BLE001
            log.warning("Rappel de la déclaration d'impôts échoué", erreur=str(e))
        try:   # après les autres alertes : le mail compte aussi celles de cette passe
            from services import alertes_mail
            async with AsyncSessionLocal() as db:
                await alertes_mail.envoyer_resumes(db)
        except Exception as e:  # noqa: BLE001
            log.warning("Résumé des alertes par mail échoué", erreur=str(e))
        try:
            from services import briefing
            async with AsyncSessionLocal() as db:
                await briefing.preparer_matin(db)
        except Exception as e:  # noqa: BLE001
            log.warning("Préparation des briefings du matin échouée", erreur=str(e))
        await asyncio.sleep(3600)
