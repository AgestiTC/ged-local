"""
Documents en erreur — Paramètres › Maintenance (28/11/2026). Logique : `services/documents_erreurs.py`.

Sous `/api/documents/maintenance/*` : réservé aux administrateurs par `services/acces.py`.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from services import documents_erreurs

router = APIRouter()
log = get_logger(__name__)

_CLES = {c.cle for c in documents_erreurs.CAUSES}
_CAUSE = "^(" + "|".join(sorted(_CLES)) + ")$"


@router.get("/documents/maintenance/erreurs/resume")
async def resume_erreurs(db: AsyncSession = Depends(get_db)) -> dict:
    """Erreurs regroupées par cause, puis par dossier (partage + premier dossier)."""
    return await documents_erreurs.resume(db)


@router.get("/documents/maintenance/erreurs")
async def lister_erreurs(
    cause: str | None = Query(default=None, pattern=_CAUSE),
    dossier: str | None = Query(default=None, max_length=1000),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await documents_erreurs.lister(db, cause, dossier, offset, limit)


@router.get("/documents/maintenance/erreurs.csv")
async def exporter_erreurs(
    cause: str | None = Query(default=None, pattern=_CAUSE),
    dossier: str | None = Query(default=None, max_length=1000),
    db: AsyncSession = Depends(get_db),
) -> Response:
    corps = await documents_erreurs.exporter_csv(db, cause, dossier)
    nom = f"documents-en-erreur{'-' + cause if cause else ''}.csv"
    return Response(content=corps.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"'})


class Relance(BaseModel):
    cause: str | None = None
    dossier: str | None = None


@router.post("/documents/maintenance/erreurs/relancer")
async def relancer_erreurs(corps: Relance, db: AsyncSession = Depends(get_db)) -> dict:
    """Relance l'analyse des documents d'un groupe (après restauration des fichiers, retour d'un service…)."""
    if corps.cause is not None and corps.cause not in _CLES:
        raise HTTPException(status_code=422, detail="Cause inconnue")
    bilan = await documents_erreurs.relancer(db, corps.cause, corps.dossier)
    await db.commit()
    log.info("Documents en erreur relancés", cause=corps.cause, dossier=corps.dossier, **bilan)
    return bilan
