"""
Rattrapage de nuit (erreurs, analyse IA, vecteurs) et réindexation automatique du wiki.

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio

from logger import get_logger


log = get_logger(__name__)


# Rythme du planificateur du rattrapage de nuit : il regarde si le passage est dû (l'heure réelle est
# le réglage `rattrapage_nuit_heure`), le passage lui-même n'a lieu qu'une fois par nuit.
TICK_RATTRAPAGE_S = 300


async def _rattrapage_scheduler() -> None:
    """Enfile le rattrapage de nuit quand il est dû. Une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(200)   # laisse le démarrage se stabiliser
    while True:
        try:
            from services import rattrapage_nuit
            await rattrapage_nuit.planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification du rattrapage de nuit échouée", erreur=str(e))
        try:
            # Réindexation automatique du wiki (03/12/2026) : même rythme, même règle « une fois par nuit ».
            from services import wiki_auto
            await wiki_auto.planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification de la réindexation du wiki échouée", erreur=str(e))
        try:
            # Thème des saisons du lendemain (plan thèmes, étape 7) : même rythme, une fois par nuit.
            from services import theme_ia
            await theme_ia.planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification du thème du jour échouée", erreur=str(e))
        try:
            # Date et position des photos (plan métadonnées en masse, étape 2) : même rythme, une fois par nuit.
            from services.rangement import lecture_photos
            await lecture_photos.planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification de la lecture des photos échouée", erreur=str(e))
        await asyncio.sleep(TICK_RATTRAPAGE_S)
