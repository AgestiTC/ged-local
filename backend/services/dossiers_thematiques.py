"""
Dossiers thématiques — plan cohérence-structure, étape 11, lot E
================================================================
Résolution d'un dossier par UUID ou par slug, sortie de `routers/dossiers.py` pour que les congés et
l'emploi à domicile ne dépendent plus d'un routeur. HTTPException (404) conservée : dette assumée.
"""
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.dossier import DossierThematique


async def get_dossier(db: AsyncSession, ref: str) -> DossierThematique:
    """Résout un dossier par UUID **ou** par slug. 404 si introuvable."""
    d = None
    try:
        d = await db.get(DossierThematique, uuid.UUID(ref))
    except ValueError:
        d = (await db.execute(
            select(DossierThematique).where(DossierThematique.slug == ref)
        )).scalar_one_or_none()
    if not d:
        raise HTTPException(status_code=404, detail="Dossier introuvable")
    return d
