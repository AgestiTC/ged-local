"""
Purges périodiques : temporaires orphelins, historique des rapports, journal d'audit.

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B).
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path

from database import AsyncSessionLocal
from logger import get_logger

log = get_logger(__name__)


def _maintenant() -> datetime:
    return datetime.now(tz=timezone.utc)


def purger_temporaires(age_heures: float = 6.0) -> int:
    """
    Supprime les temporaires ORPHELINS (`/tmp/tmp*`) laissés par les fetch SMB interrompus.

    Les appelants suppriment normalement leur temporaire dans un `finally` — mais celui-ci **ne
    s'exécute pas** si le process est tué (conteneur redémarré, disque plein, job annulé). Résultat
    vécu le 21/07 : **3 740 fichiers / 15 Go** dans le worker (dont un ZIP de 8,9 Go), disque saturé
    et PostgreSQL bloqué. On ne touche qu'aux fichiers plus vieux que `age_heures` : les traitements
    en cours (récents) sont épargnés.
    """
    import tempfile as _tf
    import time as _t

    limite = _t.time() - age_heures * 3600
    nb, octets = 0, 0
    try:
        for f in Path(_tf.gettempdir()).glob("tmp*"):
            try:
                st = f.stat()
                if f.is_file() and st.st_mtime < limite:
                    octets += st.st_size
                    f.unlink()
                    nb += 1
            except OSError:
                pass
    except OSError:
        return 0
    if nb:
        log.warning("Temporaires orphelins purgés", nb=nb, octets=octets, age_heures=age_heures)
    return nb


async def purger_rapports_anciens() -> None:
    """Supprime les rapports de l'historique plus vieux que `rapports_purge_jours` (0 = jamais)."""
    from services import runtime_config
    try:
        jours = int(float(runtime_config.effective("rapports_purge_jours") or 0))
    except (TypeError, ValueError):
        jours = 0
    if jours <= 0:
        return
    from sqlalchemy import delete as _delete
    from models.rapport import Rapport
    limite = _maintenant() - timedelta(days=jours)
    try:
        async with AsyncSessionLocal() as db:
            res = await db.execute(_delete(Rapport).where(Rapport.created_at < limite))
            await db.commit()
            if res.rowcount:
                log.info("Historique des rapports purgé", supprimes=res.rowcount, jours=jours)
    except Exception as e:  # noqa: BLE001
        log.warning("Purge de l'historique échouée", erreur=str(e))


async def purger_audit_ancien() -> int:
    """
    Supprime les événements d'audit plus vieux que `audit_retention_jours` (0 = tout garder).
    Rend le nombre supprimé. Le défaut est 0 : effacer des traces ne se décide pas à la place
    de l'utilisateur.
    """
    from services import runtime_config
    try:
        jours = int(float(runtime_config.effective("audit_retention_jours") or 0))
    except (TypeError, ValueError):
        jours = 0
    if jours <= 0:
        return 0
    from sqlalchemy import delete as _delete
    from models.audit import AuditEvent
    limite = _maintenant() - timedelta(days=jours)
    try:
        async with AsyncSessionLocal() as db:
            res = await db.execute(_delete(AuditEvent).where(AuditEvent.created_at < limite))
            await db.commit()
            if res.rowcount:
                log.info("Journal d'audit purgé", supprimes=res.rowcount, jours=jours)
            return res.rowcount or 0
    except Exception as e:  # noqa: BLE001
        log.warning("Purge du journal d'audit échouée", erreur=str(e))
        return 0
