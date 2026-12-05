"""
Relevé des docs déposées par le cockpit (vers BookStack), toutes les 15 min.

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio

from logger import get_logger


log = get_logger(__name__)


async def _docs_cockpit_scheduler() -> None:
    """Relève les docs déposées par le cockpit toutes les 15 min. Une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(150)   # laisse le démarrage se stabiliser
    while True:
        try:
            from services import docs_cockpit
            await docs_cockpit.planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification du relevé des docs du cockpit échouée", erreur=str(e))
        from services.docs_cockpit import INTERVALLE_S
        await asyncio.sleep(INTERVALLE_S)
