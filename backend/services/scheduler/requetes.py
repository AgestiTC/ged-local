"""
Étape 15 (requêtes) : index lourds et remplissage de texte_len, après le bloc Matryoshka.

Extrait de services/job_worker.py (plan cohérence-structure, étape 14, lot B) : corps, délais et journaux inchangés.
"""
import asyncio

from sqlalchemy import text

from database import AsyncSessionLocal, engine
from logger import get_logger


log = get_logger(__name__)


_REQUETES_LOCK = 771039    # idem (771038 était aussi celui de la migration tsv : collision, d'où le changement) pour les index lourds et le remplissage de texte_len (étape 15)


async def _preparer_requetes() -> None:
    """
    Étape 15 (requêtes), en tâche de fond APRÈS le démarrage — jamais dans `init_db`, qui en serait retardé :
      1. index lourds (`database.INDEX_LOURDS`, CONCURRENTLY) ;
      2. remplissage lent de `documents.texte_len` (réglable, cf. `database.remplir_texte_len`) ; les écritures
         neuves la renseignent d'elles-mêmes (événement ORM).
    Un verrou d'avis (`_REQUETES_LOCK`) tenu pendant tout le travail : un second worker qui ne l'obtient pas
    s'abstient. Idempotent, non bloquant : une erreur est journalisée, jamais propagée.
    """
    import database
    if not engine.dialect.name.startswith("postgres"):
        return
    try:
        async with AsyncSessionLocal() as db:
            got = (await db.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _REQUETES_LOCK})).scalar()
            if not got:
                log.info("Préparation des requêtes (index, texte_len) déléguée à un autre worker (verrou pris)")
                return
            try:
                crees = await database.creer_index_lourds()
                remplies = await database.remplir_texte_len()
                if crees or remplies:
                    log.info("Requêtes préparées", index_crees=crees, texte_len_remplis=remplies)
            finally:
                await db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _REQUETES_LOCK})
                await db.commit()
    except Exception as e:  # noqa: BLE001 — ne jamais laisser ce préparatif tuer le worker
        log.warning("Préparation des requêtes (index, texte_len) — échec non bloquant",
                    erreur=str(e) or type(e).__name__)


async def _requetes_scheduler(apres: "asyncio.Task | None" = None) -> None:
    """Lance `_preparer_requetes` une fois le bloc Matryoshka/HNSW (tâche `apres`) terminé (on ne le retarde pas)."""
    await asyncio.sleep(20)
    if apres is not None:
        await asyncio.wait({apres})
    await _preparer_requetes()
    # Boîte à scans : les documents arrivés sous la boîte par le watcher ou un dépôt direct (hors synchro et
    # capture) sont rattachés une fois au démarrage du worker, puis à chaque synchro de source.
    from services import scan_service
    await scan_service.rattacher_boite_en_tache_de_fond()
