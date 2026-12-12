"""
Fabrique du pipeline d'extraction (plan cohérence-structure, étapes 11 et 12)
============================================================================
Point UNIQUE qui construit `ExtractionService` (Tika + Ollama + embeddings) et exécute l'extraction
d'un fichier. Étape 12 : plus de BackgroundTask — `extraire_fichier` est appelée par le handler du job
durable `extraction` (`job_handlers.handler_extraction`), exécuté par le worker ; le statut du job, les
reprises après crash et les échecs sont gérés par `job_worker`, pas ici.

Coût connu : la session `AsyncSessionLocal` de `extraire_fichier` reste ouverte pendant l'attente du
verrou Tika et l'appel Tika (`process_file` / `process_zip` exigent la session dès le départ pour
dédoublonner par hash), en plus de la connexion tenue par le verrou : 2 connexions par job d'extraction,
bornées par `CONCURRENCE_DEPOT` (2) → au plus 4 connexions pour la classe dépôt.

Cible de patch unique pour les tests : `services.extraction_factory.creer_service_extraction`.
Les imports de services lourds restent DANS la fonction (pas de cycle au chargement).
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from logger import get_logger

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


async def extraire_fichier(file_path: Path, source: str, folder_tag: str | None = None, *, relance: bool = False) -> dict:
    """
    Extraction complète d'un fichier (ou d'un ZIP) dans une session PROPRE ; renvoie le résultat du job :
    `{"doc_id": ...}` ou `{"doc_ids": [...], "nb_documents": n}`.

    - refus attendu (antivirus) : rollback, archive infectée supprimée, `EchecAttendu` (le worker marque
      le job `failed` avec ce message, sans trace d'erreur) ;
    - toute autre exception : rollback puis elle remonte telle quelle (le worker la journalise et échoue).
    """
    from database import AsyncSessionLocal
    from services.classement_echecs import EchecAttendu
    from services.extraction import ArchiveRefusee

    service = creer_service_extraction()
    async with AsyncSessionLocal() as db:
        try:
            if file_path.suffix.lower() == ".zip":
                doc_ids = await service.process_zip(file_path, source=source, db=db, folder_tag=folder_tag)
                resultat = {"doc_ids": doc_ids, "nb_documents": len(doc_ids)}
            else:
                doc_id = await service.process_file(file_path, source=source, db=db, folder_tag=folder_tag,
                                                    **({"relance": True} if relance else {}))
                resultat = {"doc_id": doc_id}
            await db.commit()
            log.info("Extraction terminée", fichier=file_path.name, resultat=resultat)
            return resultat
        except ArchiveRefusee as e:
            await db.rollback()
            log.warning("Archive ZIP refusée", fichier=file_path.name, infecte=e.infecte, raison=str(e))
            if e.infecte:   # on ne garde pas une archive infectée sur le disque ; non examinée : on la garde
                try:
                    file_path.unlink(missing_ok=True)
                except OSError as exc:
                    log.warning("Suppression de l'archive infectée impossible", fichier=file_path.name, erreur=str(exc))
            raise EchecAttendu(str(e)) from e
        except Exception:
            await db.rollback()
            raise
