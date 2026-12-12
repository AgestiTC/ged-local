"""
Total d'une liste de documents : exact ou approché (plan cohérence-structure, étape 15)
=======================================================================================
`SELECT count(*) FROM documents` parcourt ~550 000 lignes à chaque page de `GET /api/documents`. Sans filtre,
le nombre affiché n'a pas besoin d'être exact : on lit l'estimation du planificateur (`pg_class.reltuples`,
rafraîchie par l'autovacuum). Avec un filtre, ou quand l'estimation est petite / inconnue, le compte reste exact.
"""
from __future__ import annotations

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

# Sous ce seuil, compter pour de bon : c'est instantané, et `reltuples` est trompeur sur une table petite,
# fraîchement remplie ou jamais analysée (-1 / 0).
SEUIL_EXACT = 10_000


async def estimer_documents(db: AsyncSession) -> int | None:
    """Estimation du nombre de lignes de `documents` (PostgreSQL), ou None (autre moteur / jamais analysée)."""
    if not db.get_bind().dialect.name.startswith("postgres"):
        return None
    # Personne filtrée (services/acces_base.py) : l'estimation du planificateur ignore la RLS — elle donnerait
    # le total de TOUTE la GED (faux à l'écran, et une fuite de sa taille). On compte pour de bon.
    from services import acces_base
    if acces_base.perimetre.get() is not None:
        return None
    try:
        v = (await db.execute(text(
            "SELECT reltuples::bigint FROM pg_class WHERE oid = to_regclass('documents')"))).scalar()
    except Exception:  # noqa: BLE001 — l'estimation est un confort : jamais une erreur de liste
        return None
    return int(v) if v is not None and v >= 0 else None


async def total_documents(db: AsyncSession, stmt, *, filtre: bool) -> tuple[int, bool]:
    """(total, approché ?) pour la requête `stmt`. `filtre` = un filtre est posé → toujours exact."""
    if not filtre:
        estime = await estimer_documents(db)
        if estime is not None and estime >= SEUIL_EXACT:
            return estime, True
    exact = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    return int(exact), False
