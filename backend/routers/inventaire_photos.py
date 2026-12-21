"""
API de *Rangement › Photos* (plan docs/plan-photos-synology.md, étape 2) : les photos qui ne sont pas dans Synology
Photos, dossier par dossier. Lecture seule. Administrateur seulement (middleware, comme tout `/api/inventaire`).
"""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.rangement import photos_a_ranger

router = APIRouter(prefix="/inventaire/photos")


@router.get("")
async def lister(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await photos_a_ranger.lister(db)
