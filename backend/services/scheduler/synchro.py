"""
Planification des synchros automatiques des sources (verrou d'avis, un seul process planifie).

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio
from datetime import datetime, timedelta

from sqlalchemy import select, text

from database import AsyncSessionLocal
from logger import get_logger
from services import job_worker


log = get_logger(__name__)


# Clé de verrou d'avis Postgres pour la planification des synchros (un seul process planifie).
_SYNC_LOCK = 918273646


# Périodicité du tick de planification. Ce n'est PAS l'intervalle des synchros (réglé par source) :
# c'est la fréquence à laquelle on regarde si l'une d'elles est due.
TICK_SYNC_S = 300


def synchro_due(dernier_sync: datetime | None, intervalle_minutes: int | None,
                maintenant: datetime | None = None) -> bool:
    """
    Une synchro est-elle due ? Fonction PURE (testable sans base).

    - intervalle absent/nul/négatif → synchro auto désactivée ;
    - jamais synchronisée → due immédiatement ;
    - sinon due une fois l'intervalle écoulé depuis le dernier passage.
    """
    if not intervalle_minutes or intervalle_minutes <= 0:
        return False
    if dernier_sync is None:
        return True
    return dernier_sync + timedelta(minutes=intervalle_minutes) <= (maintenant or job_worker._now())


def cle_dossier(partage: str | None, chemin: str | None) -> str:
    """Clé d'un périmètre de synchro dans `sources.sync_dossiers` : « partage/dossier »."""
    return f"{partage or ''}{chemin or '/'}"


def intervalle_dossier(cle: str, defaut: int | None, reglages: dict | None) -> int:
    """Minutes entre deux synchros de CE dossier : son réglage, sinon celui de la source."""
    propre = (reglages or {}).get(cle)
    try:
        return max(0, int(propre if propre is not None else (defaut or 0)))
    except (TypeError, ValueError):
        return max(0, int(defaut or 0))


def dossiers_dus(scopes: list[dict], defaut: int | None, reglages: dict | None,
                 etats: dict[str, tuple[datetime | None, bool]],
                 maintenant: datetime | None = None) -> list[dict]:
    """
    Périmètres à synchroniser MAINTENANT. Fonction PURE (testable sans base).

    `etats` : par clé, (date de la dernière synchro mise en file, une synchro est-elle déjà en
    file ou en cours ?). Un dossier déjà occupé passe son tour — sinon une synchro plus longue
    que son intervalle s'empilerait sur elle-même.
    """
    dus = []
    for sc in scopes:
        cle = cle_dossier(sc.get("partage"), sc.get("chemin"))
        dernier, occupe = etats.get(cle, (None, False))
        # Un partage peut porter son propre intervalle (`source_partages.intervalle_minutes`) : il remplace
        # celui de la source ; le réglage d'un dossier reste prioritaire.
        propre = sc.get("intervalle") or defaut
        if not occupe and synchro_due(dernier, intervalle_dossier(cle, propre, reglages), maintenant):
            dus.append(sc)
    return dus


async def etats_synchro(db, source_id: str) -> dict[str, tuple[datetime | None, bool]]:
    """Par dossier d'une source : (dernière synchro mise en file, une synchro est-elle active ?)."""
    lignes = (await db.execute(text(
        "SELECT parametres->>'partage', parametres->>'chemin', max(created_at), "
        "       bool_or(statut IN ('pending','running')) "
        "FROM jobs WHERE type = 'sync_source' AND parametres->>'source_id' = :sid GROUP BY 1, 2"
    ), {"sid": source_id})).all()
    return {cle_dossier(partage, chemin): (dernier, bool(actif)) for partage, chemin, dernier, actif in lignes}


async def _planifier_syncs() -> int:
    """
    Enfile une synchro pour chaque DOSSIER dont l'intervalle est écoulé (son réglage propre, ou
    à défaut celui de la source). Renvoie le nombre de sources déclenchées.

    Trois garde-fous :
    - **verrou d'avis Postgres** : en multi-process, un seul planifie (sinon N fois les jobs) ;
    - **jamais deux fois le même dossier**, et rien pendant une `indexation` de la source (une
      synchro pendant une indexation manuelle se marcheraient dessus) ;
    - l'échéance se compte depuis la **mise en file**, pas la fin : un scan long ne provoque pas
      une rafale de re-planifications au tick suivant.
    """
    from models.source import USAGE_GED, Source
    from services.sources_partages import scopes_source as _scopes_indexes
    from services import sources_partages

    declenchees = 0
    async with AsyncSessionLocal() as db:
        # Verrou **transactionnel** (`_xact_`) : libéré automatiquement au COMMIT/ROLLBACK.
        # ⚠️ Ne PAS utiliser `pg_try_advisory_lock` ici : un `commit()` rend la connexion au pool,
        # et l'`unlock` du `finally` s'exécuterait alors sur une AUTRE connexion — il ne libérerait
        # rien et le verrou resterait pris à vie (constaté : tous les ticks suivants renonçaient
        # en silence, `pg_locks` montrait le verrou tenu par une connexion `idle`).
        got = (await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _SYNC_LOCK})).scalar()
        if not got:
            return 0
        # Un partage indexé depuis le dernier démarrage devient suivi ici (insertion seule, idempotente).
        await sources_partages.remplir_depuis_index(db)
        # Une copie dont l'original vient de quitter l'index reprend sa place (sinon : invisible).
        from services.desindexation import promouvoir_copies_orphelines
        await promouvoir_copies_orphelines(db)
        sources = (await db.execute(select(Source).where(Source.actif.is_(True), Source.usage == USAGE_GED))).scalars().all()

        for src in sources:
            reglages = src.sync_dossiers or {}
            # Rien à planifier : ni intervalle de source, ni dossier réglé à part.
            if not (src.sync_intervalle_minutes or 0) > 0 and not any(
                    intervalle_dossier(c, 0, reglages) > 0 for c in reglages):
                continue

            indexation = (await db.execute(text(
                "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'indexation' "
                "AND parametres->>'source_id' = :sid LIMIT 1"
            ), {"sid": str(src.id)})).scalar()
            if indexation:
                log.info("Synchro auto reportée — une indexation de la source est en cours", source=src.libelle)
                continue

            # SMB : les partages SUIVIS de cette source, racine lue sur le NAS (plan partages, étape 4a).
            scopes = (await sources_partages.perimetres_source(db, src) if src.type == "smb"
                      else await _scopes_indexes(db, src))
            if not scopes:
                continue   # rien d'indexé : rien à comparer

            dus = dossiers_dus(scopes, src.sync_intervalle_minutes, reglages,
                               await etats_synchro(db, str(src.id)))
            if not dus:
                continue
            for sc in dus:
                await job_worker.enqueue(db, "sync_source", {"source_id": str(src.id),
                                                  "chemin": sc["chemin"], "partage": sc["partage"],
                                                  "recursif": sc.get("recursive", True), "auto": True})
            src.dernier_sync = job_worker._now()
            declenchees += 1
            log.info("Synchro auto planifiée", source=src.libelle, nb_dossiers=len(dus),
                     sur=len(scopes), intervalle_source_min=src.sync_intervalle_minutes)

        # Un seul commit, en fin de transaction : il valide les jobs enfilés ET libère le verrou.
        await db.commit()
    return declenchees


async def _sync_scheduler() -> None:
    """Tick de planification des synchros automatiques. Une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(120)   # laisse le démarrage se stabiliser
    while True:
        try:
            await _planifier_syncs()
        except Exception as e:  # noqa: BLE001
            log.error("Planification des synchros échouée", erreur=str(e))
        await asyncio.sleep(TICK_SYNC_S)
