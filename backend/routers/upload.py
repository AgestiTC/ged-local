"""
Router Upload — POST /api/upload
=================================
Gère l'upload de fichiers via multipart/form-data.
Supporte : fichiers individuels, dossiers (webkitdirectory), ZIP.

Flux :
  1. Sauvegarde le fichier dans storage/uploads/
  2. Crée un job en DB
  3. Lance l'extraction en tâche de fond (BackgroundTasks)
"""

import uuid
from pathlib import Path

import aiofiles
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from logger import get_logger
from models.job import Job
from services.extraction_factory import executer_extraction_fichier as _lancer_extraction_background

log = get_logger(__name__)
settings = get_settings()
router = APIRouter()

# Extensions acceptées
EXTENSIONS_ACCEPTEES = {"pdf", "docx", "pptx", "ppsx", "xlsx", "zip", "odt", "ods", "odp"}


async def _sauvegarder_fichier(upload: UploadFile, dest_dir: Path) -> Path:
    """Sauvegarde un UploadFile sur le disque. Retourne le chemin final."""
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Éviter les collisions de noms
    nom_safe = Path(upload.filename).name  # Ignorer les chemins relatifs
    dest = dest_dir / nom_safe
    if dest.exists():
        stem = Path(nom_safe).stem
        suffix = Path(nom_safe).suffix
        dest = dest_dir / f"{stem}_{uuid.uuid4().hex[:8]}{suffix}"

    # Plafond de taille, VÉRIFIÉ PENDANT l'écriture (la taille annoncée par le client ne fait
    # pas foi) : au-delà, on s'arrête et on supprime le partiel. Avant (audit du 28/09/2026, M8)
    # rien ne bornait l'upload direct — un gros fichier pouvait saturer le disque du LXC, comme
    # le ZIP de 8,9 Go de l'incident du 21/07 côté SMB. Même seuil : `index_taille_max_mo`.
    from services import runtime_config
    try:
        max_octets = int(float(runtime_config.effective("index_taille_max_mo") or 2048)) * 1024 * 1024
    except (TypeError, ValueError):
        max_octets = 2048 * 1024 * 1024
    ecrits = 0
    async with aiofiles.open(dest, "wb") as f:
        while chunk := await upload.read(65536):
            ecrits += len(chunk)
            if ecrits > max_octets:
                break
            await f.write(chunk)
    if ecrits > max_octets:
        dest.unlink(missing_ok=True)
        raise ValueError(f"Fichier trop volumineux (plus de {max_octets // (1024 * 1024)} Mo) — "
                         "plafond réglable : index_taille_max_mo")

    return dest


@router.post("/upload")
async def upload_files(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    folder_tag: str | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload un ou plusieurs fichiers (PDF, DOCX, PPTX, PPSX, XLSX, ZIP).
    Déclenche l'extraction en arrière-plan.
    Retourne immédiatement les IDs de jobs pour suivi.
    """
    if not files:
        raise HTTPException(status_code=400, detail="Aucun fichier fourni")

    uploads_dir = Path(settings.storage_uploads)
    jobs_crees = []

    for upload in files:
        # Vérifier l'extension
        ext = Path(upload.filename or "").suffix.lstrip(".").lower()
        if ext not in EXTENSIONS_ACCEPTEES:
            log.warning("Extension refusée", fichier=upload.filename, extension=ext)
            jobs_crees.append({
                "fichier": upload.filename,
                "statut": "rejeté",
                # Dire lesquelles le SONT : un refus sans alternative coûte des allers-retours.
                "raison": f"Extension .{ext} non supportée — acceptées : "
                          + ", ".join(sorted(EXTENSIONS_ACCEPTEES)),
            })
            continue

        # Sauvegarder sur le disque
        try:
            file_path = await _sauvegarder_fichier(upload, uploads_dir)
        except Exception as e:
            log.error("Erreur sauvegarde fichier", fichier=upload.filename, erreur=str(e))
            jobs_crees.append({"fichier": upload.filename, "statut": "erreur", "raison": str(e)})
            continue

        # Créer le job en DB
        job = Job(
            type="extraction",
            statut="pending",
            parametres={"fichier": str(file_path), "source": "upload"},
        )
        db.add(job)
        await db.flush()
        job_id = str(job.id)

        # Lancer l'extraction en arrière-plan
        background_tasks.add_task(
            _lancer_extraction_background,
            file_path,
            "upload",
            job_id,
            folder_tag,
        )

        log.info("Upload accepté", fichier=file_path.name, job_id=job_id)
        jobs_crees.append({
            "fichier": upload.filename,
            "job_id": job_id,
            "statut": "en_attente",
        })

    return {"jobs": jobs_crees}


@router.post("/upload/zip")
async def upload_zip(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload un ZIP → extraction automatique de chaque fichier contenu.
    Alias de /upload pour les ZIP, comportement identique.
    """
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Le fichier doit être un ZIP")

    uploads_dir = Path(settings.storage_uploads)

    try:
        file_path = await _sauvegarder_fichier(file, uploads_dir)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur sauvegarde : {e}")

    job = Job(
        type="extraction",
        statut="pending",
        parametres={"fichier": str(file_path), "source": "upload", "type": "zip"},
    )
    db.add(job)
    await db.flush()
    job_id = str(job.id)

    background_tasks.add_task(
        _lancer_extraction_background,
        file_path,
        "upload",
        job_id,
    )

    log.info("Upload ZIP accepté", fichier=file_path.name, job_id=job_id)
    return {"fichier": file.filename, "job_id": job_id, "statut": "en_attente"}
