"""
Planificateur de la sauvegarde automatique de la base et des purges périodiques.

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio

from logger import get_logger

from services import purges


log = get_logger(__name__)


async def _backup_scheduler() -> None:
    """
    Sauvegarde AUTOMATIQUE de la base par le worker : `pg_dump` toutes les N heures + purge des
    plus anciennes (config `backup_auto_heures` / `backup_retention`, éditables à chaud).

    Tourne dans le worker (process unique), pas dans l'API (multi-uvicorn). Une sauvegarde ratée
    est journalisée mais **ne tue pas** le planificateur. Délai initial pour ne pas dumper au boot.
    """
    from services import backup, job_worker, runtime_config

    def _heures() -> float:
        try:
            return float(runtime_config.effective("backup_auto_heures") or 0)
        except (TypeError, ValueError):
            return 0.0

    await asyncio.sleep(300)   # laisse le démarrage se stabiliser
    while True:
        # Purge périodique des temporaires orphelins : sur une indexation longue (65k fichiers),
        # /tmp ne doit jamais gonfler même si des traitements ont été interrompus.
        purges.purger_temporaires()
        # Purge de l'historique des rapports (rapports_purge_jours ; 0 = jamais).
        await purges.purger_rapports_anciens()
        # Conservation du journal d'audit (audit_retention_jours ; 0 = tout garder).
        await purges.purger_audit_ancien()
        # Journal des questions posées à l'IA (rag_questions_retention_jours ; 180 j par défaut).
        from services import journal_questions
        await journal_questions.purger_anciens()
        # Vecteurs des questions jugées qui n'en ont pas encore (apprentissage du classement, B4).
        from services import apprentissage_rag
        await apprentissage_rag.completer_vecteurs()
        # Échecs IA : 30 jours suffisent à voir une tendance (ia_echecs.CONSERVATION_JOURS).
        from services import ia_echecs
        await ia_echecs.purger()
        # Annule les jobs pending fantômes (type sans handler resté pending trop longtemps).
        try:
            await job_worker._purger_pending_fantomes()
        except Exception as e:  # noqa: BLE001
            log.warning("Purge des pending fantômes échouée", erreur=str(e))
        heures = _heures()
        if heures <= 0:
            await asyncio.sleep(1800)   # désactivé : on relit la config dans 30 min
            continue
        # La dernière sauvegarde est encore fraîche (le worker vient de redémarrer, p. ex. un
        # déploiement) : on attend son échéance au lieu d'en relancer une (28/11/2026 : six
        # déploiements la veille = six dumps de 20 min, dont trois tués en route).
        reste = backup.secondes_avant_prochaine(heures)
        if reste > 0:
            await asyncio.sleep(reste)
            continue
        try:
            garder = int(runtime_config.effective("backup_retention") or 4)
        except (TypeError, ValueError):
            garder = 4
        try:
            # Purge AVANT le dump : libère la place du plus ancien pour accueillir le nouveau
            # (sur un petit disque, purger après ne servait à rien — le dump échouait avant).
            backup.prune(max(garder - 1, 1))
            info = await backup.dump()
            log.info("Sauvegarde auto effectuée", **info, retention=garder)
        except Exception as e:  # noqa: BLE001 — ne jamais laisser une sauvegarde ratée arrêter le cycle
            log.error("Sauvegarde auto échouée", erreur=str(e), libre=backup.espace_libre())
        finally:
            # Purge même en cas d'ÉCHEC : sinon les tentatives ratées s'accumulaient sans
            # jamais nettoyer (incident 21/07 : 12 fichiers résiduels + disque plein).
            try:
                backup.prune(garder)
            except Exception:  # noqa: BLE001
                pass
        await asyncio.sleep(max(_heures(), 0.1) * 3600)
