"""
Battement du worker — base du healthcheck Docker (plan cohérence-structure, étape 16)
=====================================================================================
Le worker n'a pas de HTTP : Docker ne peut pas le sonder comme le backend. Sa boucle écrit donc, au
plus toutes les `INTERVALLE_S` secondes, l'heure courante sous la clé `worker_battement` de la table
`config` ; `python -m outils.healthcheck_worker` (le `healthcheck:` du service `worker`) la relit et
sort en erreur si elle date de plus de `SEUIL_S`.

Pourquoi ÇA prouve quelque chose : le battement est écrit PAR la boucle principale (`_worker_loop`). Un
handler qui bloque l'event-loop (appel synchrone, boucle infinie) l'empêche de battre → « unhealthy »,
alors qu'un simple `ps` verrait un process vivant. L'état est en base, jamais en mémoire : seule
l'heure du dernier essai (`_dernier`) l'est, pour ne pas écrire à chaque tick de 0,3 s.

La clé n'est volontairement PAS dans `runtime_config._DEFAULTS` : ni chargée dans le cache des
réglages, ni listée par /api/system/config. Elle ne passe que par ce module et le script de contrôle.
"""
import asyncio
import time
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.config import Config

log = get_logger(__name__)

CLE = "worker_battement"
INTERVALLE_S = 30.0    # fréquence d'écriture
SEUIL_S = 120.0        # au-delà, le worker est jugé bloqué (4 battements manqués)

DELAI_ECRITURE_S = 10.0   # une écriture qui pend ne retient jamais la boucle au-delà

_dernier = -INTERVALLE_S  # horloge monotone du dernier essai (par process) ; premier battement immédiat


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


async def ecrire(db: AsyncSession, maintenant: datetime | None = None) -> None:
    """
    Upsert du battement en UNE requête (`INSERT … ON CONFLICT`) puis commit. Sous PostgreSQL,
    `lock_timeout` 3 s : une ligne verrouillée par une autre transaction ne bloque pas la boucle.
    """
    valeur = (maintenant or _maintenant()).isoformat()
    if db.get_bind().dialect.name.startswith("postgres"):
        await db.execute(text("SET LOCAL lock_timeout = '3s'"))
    await db.execute(
        text("INSERT INTO config (cle, valeur) VALUES (:c, :v) "
             "ON CONFLICT (cle) DO UPDATE SET valeur = excluded.valeur, updated_at = CURRENT_TIMESTAMP"),
        {"c": CLE, "v": valeur})
    await db.commit()


async def lire(db: AsyncSession) -> datetime | None:
    """Date du dernier battement ; None si absent ou illisible."""
    ligne = await db.get(Config, CLE)
    if ligne is None:
        return None
    try:
        dt = datetime.fromisoformat(ligne.valeur)
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def _ecrire_en_base() -> None:
    from database import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        await ecrire(db)


async def tick() -> None:
    """
    À appeler à chaque tour de la boucle du worker : n'écrit que si `INTERVALLE_S` est écoulé. Ne lève
    JAMAIS, et ne retient jamais la boucle plus de `DELAI_ECRITURE_S` (un battement raté ne doit pas arrêter le worker : le healthcheck le dira s'il persiste).
    """
    global _dernier
    maintenant = time.monotonic()
    if maintenant - _dernier < INTERVALLE_S:
        return
    _dernier = maintenant   # même en cas d'échec : on ne martèle pas une base en difficulté
    try:
        await asyncio.wait_for(_ecrire_en_base(), DELAI_ECRITURE_S)
    except asyncio.TimeoutError:
        log.warning("Battement du worker : écriture trop lente, abandonnée", delai_s=DELAI_ECRITURE_S)
    except Exception as e:  # noqa: BLE001
        log.warning("Battement du worker non écrit", erreur=type(e).__name__)
