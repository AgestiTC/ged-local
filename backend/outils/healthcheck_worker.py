"""
Healthcheck du worker — `python -m outils.healthcheck_worker` (plan cohérence-structure, étape 16)
================================================================================================
Code 0 : le worker a battu il y a moins de 120 s. Code 1 : battement absent, illisible, trop vieux, ou
base injoignable. Appelé par le `healthcheck:` du service `worker` des deux compose. Le message va sur
la sortie standard (visible dans `docker inspect --format '{{json .State.Health}}'`).
"""
import asyncio
import sys
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal, engine
from services import battement_worker


async def verifier(db: AsyncSession, maintenant: datetime | None = None) -> tuple[int, str]:
    """`(code, message)` d'après le dernier battement lu en base."""
    maintenant = maintenant or datetime.now(timezone.utc)
    dernier = await battement_worker.lire(db)
    if dernier is None:
        return 1, "aucun battement du worker en base"
    age = (maintenant - dernier).total_seconds()
    if age > battement_worker.SEUIL_S:
        return 1, f"dernier battement il y a {age:.0f} s (seuil {battement_worker.SEUIL_S:.0f} s)"
    return 0, f"worker vivant (battement il y a {max(age, 0):.0f} s)"


async def executer() -> int:
    try:
        async with AsyncSessionLocal() as db:
            code, message = await asyncio.wait_for(verifier(db), 10)   # jamais plus long que le timeout Docker
    except asyncio.TimeoutError:
        print("lecture du battement trop lente (> 10 s)")
        return 1
    except Exception as e:  # noqa: BLE001 — base injoignable = non sain
        print(f"base injoignable : {type(e).__name__}")
        return 1
    finally:
        await engine.dispose()   # ferme proprement le pool avant la fin de la boucle asyncio
    print(message)
    return code


def main() -> None:
    sys.exit(asyncio.run(executer()))


if __name__ == "__main__":
    main()
