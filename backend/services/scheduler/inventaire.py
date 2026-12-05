"""
Tournée de nuit de l'inventaire (Rangement).

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio

from logger import get_logger


log = get_logger(__name__)


# Rythme de l'ordonnanceur de l'inventaire. L'intervalle RÉEL entre deux tournées est le réglage
# `inventaire_intervalle_min` ; ce tick sert seulement à le voir changer sans redémarrage.
TICK_INVENTAIRE_S = 60


async def _inventaire_scheduler() -> None:
    """Enfile la tournée de nuit de l'inventaire quand elle est due. Une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(90)   # laisse le démarrage se stabiliser
    while True:
        try:
            from services.rangement import jobs as inventaire_jobs
            await inventaire_jobs.planifier_nuit()
        except Exception as e:  # noqa: BLE001
            log.error("Planification de l'inventaire échouée", erreur=str(e))
        await asyncio.sleep(TICK_INVENTAIRE_S)
