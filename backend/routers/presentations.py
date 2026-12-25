"""
Router Présentations — /api/presentations
=========================================
Génère un diaporama (slides JSON) par IA à partir d'un groupe de documents, le
stocke, et l'expose pour la visionneuse (JSON) et l'export PPTX.

  POST /presentations                                → génère + stocke ; retourne {id, titre, slides}
  GET  /presentations/{id}                           → structure JSON + documents sources (visionneuse)
  PUT  /presentations/{id}                           → remplace les diapos (ordre, textes, illustrations), titre, thème
  GET  /presentations/{id}/illustrations/{doc_id}    → PNG d'un document source (1re page PDF ou photo)
  GET  /presentations/{id}/pptx                      → fichier PPTX téléchargeable (toujours l'état courant)
"""

import io
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.document import Document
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
    document_id: str | None = Field(default=None, description="Document source qui illustre la diapo")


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


def _ids_sources(p: Presentation) -> list[str]:
    return [str(d) for d in (p.document_ids or [])]


async def _documents_de(p: Presentation, db: AsyncSession) -> list[dict]:
    """Les documents sources encore visibles, dans l'ordre de la sélection, avec « illustrable »."""
    ids = []
    for ident in _ids_sources(p):
        try:
            ids.append(uuid.UUID(ident))
        except ValueError:
            continue
    if not ids:
        return []
    docs = (await db.execute(select(Document).where(Document.id.in_(ids)))).scalars().all()
    par_id = {str(d.id): d for d in docs}
    return [{"id": i, "nom": par_id[i].nom, "extension": par_id[i].extension,
             "illustrable": presentation_service.illustrable(par_id[i].extension)}
            for i in map(str, ids) if i in par_id]


async def _reponse(p: Presentation, db: AsyncSession) -> dict:
    return {**_to_dict(p), "documents": await _documents_de(p, db)}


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
    return await _reponse(await _charger(presentation_id, db), db)


@router.put("/presentations/{presentation_id}", tags=["Présentations"])
async def modifier_presentation(presentation_id: str, body: PresentationUpdate,
                                db: AsyncSession = Depends(get_db)) -> dict:
    """
    Remplace les diapos par celles envoyées (réordonnées, retouchées, supprimées, ajoutées,
    illustrées) et, s'ils sont donnés, le titre et le thème. Les textes sont nettoyés comme ceux de
    l'IA ; un titre vide devient « Diapositive N » ; une illustration qui n'est pas un document
    source de la présentation est ignorée. Le PPTX téléchargé ensuite reflète cet état.
    """
    p = await _charger(presentation_id, db)
    p.slides = presentation_service.normaliser_slides([s.model_dump() for s in body.slides],
                                                      documents=_ids_sources(p))
    if body.titre is not None and body.titre.strip():
        p.titre = body.titre.strip()
    if "theme" in body.model_fields_set:
        p.theme = (body.theme or "").strip() or None
    await db.commit()
    await db.refresh(p)
    log.info("Présentation modifiée à la main", presentation_id=presentation_id, nb_slides=len(p.slides))
    return await _reponse(p, db)


@router.get("/presentations/{presentation_id}/illustrations/{document_id}", tags=["Présentations"])
async def illustration(presentation_id: str, document_id: str, db: AsyncSession = Depends(get_db)) -> Response:
    """
    PNG d'un document source (1re page d'un PDF, ou la photo), rendu au 1er appel puis mis en cache.
    Seuls les documents de la présentation sont servis ; 415 si le format ne donne pas d'image.
    """
    p = await _charger(presentation_id, db)
    if document_id not in _ids_sources(p):
        raise HTTPException(status_code=404, detail="Ce document ne fait pas partie de la présentation")
    doc = await db.get(Document, uuid.UUID(document_id))
    if not doc:
        raise HTTPException(status_code=404, detail="Document introuvable")
    if not presentation_service.illustrable(doc.extension):
        raise HTTPException(status_code=415, detail="Ce format ne donne pas d'image (PDF ou photo seulement)")
    try:
        png = await presentation_service.illustration(p.id, doc, db)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Fichier introuvable : {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


async def _images_pour_pptx(p: Presentation, db: AsyncSession) -> dict[str, bytes]:
    """Les PNG des diapos illustrées ; un document illisible est simplement laissé sans image."""
    images: dict[str, bytes] = {}
    sources = set(_ids_sources(p))
    for ident in {s.get("document_id") for s in (p.slides or []) if s.get("document_id")}:
        if ident not in sources:
            continue
        try:
            doc = await db.get(Document, uuid.UUID(ident))
            if doc and presentation_service.illustrable(doc.extension):
                images[ident] = await presentation_service.illustration(p.id, doc, db)
        except (ValueError, FileNotFoundError, OSError) as exc:
            log.warning("Illustration laissée de côté dans le PPTX", document_id=ident, motif=str(exc))
    return images


@router.get("/presentations/{presentation_id}/pptx", tags=["Présentations"])
async def telecharger_pptx(presentation_id: str, db: AsyncSession = Depends(get_db)):
    p = await _charger(presentation_id, db)
    data = presentation_service.slides_to_pptx(p.titre, p.slides, await _images_pour_pptx(p, db))
    nom = (p.titre or "presentation").replace("/", "-").replace("\\", "-")[:80]
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{nom}.pptx"'},
    )
