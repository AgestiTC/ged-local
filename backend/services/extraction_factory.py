"""
Fabrique du pipeline d'extraction (plan cohérence-structure, étape 11, lot A)
============================================================================
Point UNIQUE qui construit `ExtractionService` (Tika + Ollama + embeddings) et exécute une
extraction en tâche de fond. Avant, trois copies vivaient dans les routeurs (`upload`, `sources`,
`corbeille`) et les services les importaient depuis `routers.*`.

Cible de patch unique pour les tests : `services.extraction_factory.creer_service_extraction`.
Les imports de services lourds restent DANS la fonction (pas de cycle au chargement).
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from logger import get_logger
from models.job import Job

if TYPE_CHECKING:
    from services.extraction import ExtractionService

log = get_logger(__name__)


def creer_service_extraction() -> ExtractionService:
    """Instancie le pipeline d'extraction avec ses dépendances."""
    from services.embedding_service import EmbeddingService
    from services.extraction import ExtractionService
    from services.ollama_service import OllamaService
    from services.tika_service import TikaService
    tika = TikaService()
    ollama = OllamaService()
    embedding = EmbeddingService(ollama)
    return ExtractionService(tika, ollama, embedding)


async def _marquer_job_echoue(job_id: str, message: str) -> None:
    """Passe le job en `failed` (nouvelle session : celle du traitement est annulée). Ne lève jamais."""
    from database import AsyncSessionLocal
    try:
        async with AsyncSessionLocal() as db2:
            from sqlalchemy import select
            from datetime import datetime, timezone
            result = await db2.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
            job = result.scalar_one_or_none()
            if job:
                job.statut = "failed"
                job.erreur = message
                job.completed_at = datetime.now(tz=timezone.utc)
                await db2.commit()
    except Exception:  # noqa: BLE001
        pass


async def executer_extraction_fichier(file_path: Path, source: str, job_id: str, folder_tag: str | None = None) -> None:
    """
    Tâche de fond : extraction complète d'un fichier.
    Utilise une nouvelle session DB (les sessions FastAPI ne survivent pas aux background tasks).
    """
    from database import AsyncSessionLocal
    from services.extraction import ArchiveRefusee

    service = creer_service_extraction()
    async with AsyncSessionLocal() as db:
        try:
            # Mettre le job en running
            from sqlalchemy import select
            result = await db.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
            job = result.scalar_one_or_none()
            if job:
                from datetime import datetime, timezone
                job.statut = "running"
                job.started_at = datetime.now(tz=timezone.utc)
                await db.flush()

            # Traitement selon le type de fichier
            if file_path.suffix.lower() == ".zip":
                doc_ids = await service.process_zip(file_path, source=source, db=db, folder_tag=folder_tag)
                resultat = {"doc_ids": doc_ids, "nb_documents": len(doc_ids)}
            else:
                doc_id = await service.process_file(file_path, source=source, db=db, folder_tag=folder_tag)
                resultat = {"doc_id": doc_id}

            if job:
                from datetime import datetime, timezone
                job.statut = "completed"
                job.completed_at = datetime.now(tz=timezone.utc)
                job.resultat = resultat

            await db.commit()
            log.info("Extraction background terminée", job_id=job_id, resultat=resultat)

        except ArchiveRefusee as e:
            # Refus attendu (antivirus), pas une panne : message propre, pas de trace dans le journal.
            await db.rollback()
            log.warning("Archive ZIP refusée", job_id=job_id, fichier=file_path.name, infecte=e.infecte, raison=str(e))
            if e.infecte:   # on ne garde pas une archive infectée sur le disque ; non examinée : on la garde
                try:
                    file_path.unlink(missing_ok=True)
                except OSError as exc:
                    log.warning("Suppression de l'archive infectée impossible", fichier=file_path.name, erreur=str(exc))
            await _marquer_job_echoue(job_id, str(e))
        except Exception as e:
            await db.rollback()
            log.error("Erreur extraction background", job_id=job_id, erreur=str(e), exc_info=True)
            await _marquer_job_echoue(job_id, str(e))
