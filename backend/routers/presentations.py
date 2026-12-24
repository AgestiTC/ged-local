"""
Router Présentations — /api/presentations
=========================================
Génère un diaporama (slides JSON) par IA à partir d'un groupe de documents, le
stocke, et l'expose pour la visionneuse (JSON) et l'export PPTX.

  POST /presentations              → génère + stocke ; retourne {id, titre, slides}
  GET  /presentations/{id}         → structure JSON (pour la visionneuse)
  PUT  /presentations/{id}         → remplace les diapos (ordre, textes, suppressions), titre, thème
  GET  /presentations/{id}/pptx    → fichier PPTX téléchargeable (toujours l'état courant)
"""

import io
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.presentation import Presentation
from services import presentation_service

log = get_logger(__name__)
router = APIRouter()


class PresentationIn(BaseModel):
    document_ids: list[str] = Field(min_length=2, description="≥ 2 documents")
    consigne: str | None = None
    model: str | None = None


class SlideIn(BaseModel):
    titre: str = ""
    points: list[str] = Field(default_factory=list, max_length=50)


class PresentationUpdate(BaseModel):
    """Ce que la visionneuse renvoie après édition : la liste COMPLÈTE des diapos, dans l'ordre voulu."""
    titre: str | None = None
    theme: str | None = None
    slides: list[SlideIn] = Field(min_length=1, max_length=200)


def _to_dict(p: Presentation) -> dict:
    return {
        "id": str(p.id),
        "titre": p.titre,
        "theme": p.theme,
        "slides": p.slides,
        "modele_utilise": p.modele_utilise,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


async def _charger(presentation_id: str, db: AsyncSession) -> Presentation:
    """Une présentation par son id (400 si l'id n'en est pas un, 404 si inconnue ou pas à soi)."""
    try:
        p = await db.get(Presentation, uuid.UUID(presentation_id))
    except ValueError:
        raise HTTPException(status_code=400, detail="ID invalide")
    if not p:
        raise HTTPException(status_code=404, detail="Présentation introuvable")
    return p


@router.post("/presentations", tags=["Présentations"])
async def creer_presentation(body: PresentationIn, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Lance la génération d'un diaporama comme **tâche durable** (worker) : renvoie un
    `job_id` immédiatement. Le résultat (`presentation_id`) est dans `GET /api/jobs/{id}`.
    """
    if len(body.document_ids) < 2:
        raise HTTPException(status_code=422, detail="Sélectionnez au moins 2 documents")

    from services import job_worker, modeles_externes
    resolu = await modeles_externes.resoudre_modele_interactif(body.model, "rapport")
    job_id = await job_worker.enqueue(db, "presentation", {
        "document_ids": body.document_ids, "consigne": body.consigne,
        "model": modeles_externes.modele_a_envoyer(resolu),
        **modeles_externes.marque_origine(resolu),
    })
    await db.commit()
    log.info("Présentation mise en file (job durable)", job_id=job_id, nb_docs=len(body.document_ids))
    return {"job_id": job_id, "statut": "pending"}


@router.get("/presentations/{presentation_id}", tags=["Présentations"])
async def get_presentation(presentation_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    return _to_dict(await _charger(presentation_id, db))


@router.put("/presentations/{presentation_id}", tags=["Présentations"])
async def modifier_presentation(presentation_id: str, body: PresentationUpdate,
                                db: AsyncSession = Depends(get_db)) -> dict:
    """
    Remplace les diapos par celles envoyées (réordonnées, retouchées, supprimées, ajoutées) et,
    s'ils sont donnés, le titre et le thème. Les textes sont nettoyés comme ceux de l'IA ; un
    titre vide devient « Diapositive N ». Le PPTX téléchargé ensuite reflète cet état.
    """
    p = await _charger(presentation_id, db)
    p.slides = presentation_service.normaliser_slides([s.model_dump() for s in body.slides])
    if body.titre is not None and body.titre.strip():
        p.titre = body.titre.strip()
    if "theme" in body.model_fields_set:
        p.theme = (body.theme or "").strip() or None
    await db.commit()
    await db.refresh(p)
    log.info("Présentation modifiée à la main", presentation_id=presentation_id, nb_slides=len(p.slides))
    return _to_dict(p)


@router.get("/presentations/{presentation_id}/pptx", tags=["Présentations"])
async def telecharger_pptx(presentation_id: str, db: AsyncSession = Depends(get_db)):
    p = await _charger(presentation_id, db)
    data = presentation_service.slides_to_pptx(p.titre, p.slides)
    nom = (p.titre or "presentation").replace("/", "-").replace("\\", "-")[:80]
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{nom}.pptx"'},
    )
