"""
Planificateur du bilan « idées d'évolution » (cloche de l'en-tête).

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio

from logger import get_logger


log = get_logger(__name__)


async def _notifications_scheduler() -> None:
    """
    Bilan périodique « idées d'évolution » (cloche de l'en-tête, 11/10/2026) : toutes les 6 h, met
    la tâche en file quand elle est due (`notif_idees_frequence` : mensuel | trimestriel |
    desactive). Une erreur est journalisée mais n'arrête jamais le planificateur.
    """
    from services import idees_evolution

    await asyncio.sleep(600)   # laisse le démarrage se stabiliser
    while True:
        try:
            await idees_evolution.planifier_si_du()
        except Exception as e:  # noqa: BLE001
            log.warning("Planification du bilan d'idées d'évolution échouée", erreur=str(e))
        await asyncio.sleep(6 * 3600)
