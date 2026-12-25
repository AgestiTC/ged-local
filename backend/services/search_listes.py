"""
Listes de la GED : tags et catégories avec leur fréquence (`GET /search/tags`, `GET /search/categories`).
Sorties de `search_service.py` le 25/12/2026 (plafond de 800 lignes) ; `search_service` les réexporte.
"""
from __future__ import annotations

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from models.metadata import MetadonneeIA


async def lister_tags(db: AsyncSession) -> dict:
    """Retourne tous les tags existants avec leur fréquence."""
    stmt = text("""
        SELECT unnest(tags) AS tag, count(*) AS nb
        FROM metadonnees_ia
        WHERE tags IS NOT NULL AND array_length(tags, 1) > 0
        GROUP BY tag
        ORDER BY nb DESC, tag
        LIMIT 2000
    """)
    result = await db.execute(stmt)
    rows = result.fetchall()

    return {
        "total": len(rows),
        "tags": [{"tag": row[0], "nb_documents": row[1]} for row in rows],
    }


async def lister_categories(db: AsyncSession) -> dict:
    """Retourne toutes les catégories existantes avec leur fréquence."""
    stmt = (
        select(MetadonneeIA.categorie, func.count().label("nb"))
        .where(MetadonneeIA.categorie.isnot(None))
        .group_by(MetadonneeIA.categorie)
        .order_by(func.count().desc())
    )
    result = await db.execute(stmt)
    rows = result.all()

    from services import categories as liste_fermee
    return {
        "total": len(rows),
        "categories": [{"categorie": row[0], "nb_documents": row[1]} for row in rows],
        # Liste fermée (A3) + catégories imposées par les règles : ce que propose la correction (B7).
        "liste": [*liste_fermee.LISTE[:-1], *sorted(await liste_fermee.valides_en_plus(db) - set(liste_fermee.LISTE)),
                  liste_fermee.AUTRE],
    }
