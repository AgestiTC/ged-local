"""
Planificateur du préchargement du modèle de rapport (le garde chaud).

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio

from logger import get_logger


log = get_logger(__name__)


async def _prewarm_scheduler() -> None:
    """
    Maintient le GROS modèle de rapport **résident** en mémoire, pour éviter qu'un premier rapport
    après inactivité doive le recharger à froid (43 Go → plusieurs minutes, risque de 502 via le
    proxy). Modèle **lu dans les Paramètres** (`model_for("rapport")`), jamais en dur → suit un
    changement de modèle sans redéploiement. Période < `keep_alive` pour ne jamais se décharger.

    Best effort : Ollama injoignable ou modèle absent ⇒ on log et on réessaie au tour suivant,
    jamais d'arrêt du planificateur. Cf. mémoire cold-load — approche à améliorer plus tard.
    """
    from services import runtime_config
    from services.ollama_service import OllamaService

    ollama = OllamaService()
    await asyncio.sleep(30)   # laisse le démarrage se stabiliser avant de charger un gros modèle
    while True:
        # Réglable À CHAUD (Paramètres) : sur un GPU PARTAGÉ (JARVIS/FOULEE), on peut couper le prewarm
        # pour rendre la VRAM. Relu à chaque cycle → activer/désactiver depuis l'UI prend effet sans
        # redémarrage. (Le défaut est « activé » ; la base porte le choix.)
        if runtime_config.prewarm_actif():
            modele = runtime_config.model_for("rapport")
            try:
                if modele and not await ollama.is_loaded(modele):
                    ok = await ollama.warm(modele)
                    if ok:
                        log.info("Modèle de rapport pré-chargé (maintenu chaud)", modele=modele)
            except Exception as e:  # noqa: BLE001 — ne jamais laisser le prewarm tuer le worker
                log.warning("Pré-chargement — cycle en erreur", erreur=str(e) or type(e).__name__)
        minutes = runtime_config.prewarm_minutes()
        await asyncio.sleep(minutes * 60)
