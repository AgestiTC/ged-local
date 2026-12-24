"""
Service Folder Watcher — Surveillance de dossiers
==================================================
Détecte les nouveaux fichiers et les modifications dans les dossiers
configurés, puis déclenche le pipeline d'extraction.

Note : en production, l'indexation continue passe par les Sources (synchro auto du worker).
n8n et son workflow folder-watcher.json ont été retirés le 18/11/2026.

Il est lancé en tâche de fond au démarrage via lifespan() si des dossiers
sont configurés.
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from logger import get_logger

log = get_logger(__name__)

# Extensions acceptées pour l'indexation automatique
EXTENSIONS_ACCEPTEES = {
    # Bureautique / documents
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "ppsx",
    "odt", "ods", "odp", "rtf", "txt", "md", "csv",
    "eml",   # mails archivés dans la GED (plan mails-ecrire-boite, étape 2) : Tika lit le message/rfc822
    # Images
    "jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif", "webp", "svg", "ico",
    "heic", "heif", "avif", "raw", "cr2", "nef", "arw", "psd", "ai", "xcf",
    "dng", "orf", "rw2",
    # Audio
    "mp3", "wav", "flac", "aac", "ogg", "wma", "m4a", "opus", "aiff", "ape",
    "mid", "midi", "alac", "ac3", "dts",
    # Vidéo
    "mp4", "avi", "mkv", "mov", "wmv", "flv", "webm", "m4v", "mpg", "mpeg",
    "3gp", "mts", "vob", "ogv", "divx",
    # Archives
    "zip", "rar", "7z", "tar", "gz",
}

# Médias (images / audio / vidéo) : catalogués par métadonnées (nom/taille) SANS
# téléchargement ni Tika/IA/embeddings — « indexation média raisonnée ». Évite
# d'avaler des Go de photos/vidéos via SMB juste pour cataloguer.
MEDIA_EXTENSIONS = {
    # Images
    "jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif", "webp", "svg", "ico",
    "heic", "heif", "avif", "raw", "cr2", "nef", "arw", "psd", "ai", "xcf",
    "dng", "orf", "rw2",
    # Audio
    "mp3", "wav", "flac", "aac", "ogg", "wma", "m4a", "opus", "aiff", "ape",
    "mid", "midi", "alac", "ac3", "dts",
    # Vidéo
    "mp4", "avi", "mkv", "mov", "wmv", "flv", "webm", "m4v", "mpg", "mpeg",
    "3gp", "mts", "vob", "ogv", "divx",
}


def media_a_cataloguer(ext: str) -> bool:
    """
    True si un fichier de cette extension doit être **seulement catalogué** (métadonnées,
    sans extraction de texte). Les fichiers **audio** sont routés vers l'extraction (pour
    être **transcrits** en texte) dès qu'un serveur de transcription est configuré ; sinon
    ils restent catalogués comme les autres médias. Centralise la décision média pour tous
    les points d'indexation (watch local, synchro SMB, connecteurs, restauration corbeille).
    """
    ext = (ext or "").lstrip(".").lower()
    if ext not in MEDIA_EXTENSIONS:
        return False
    from services import transcription_service
    if ext in transcription_service.AUDIO_EXTENSIONS and transcription_service.is_enabled():
        return False
    return True


class FolderWatcher:
    """
    Surveille des dossiers périodiquement et déclenche l'extraction
    des fichiers nouveaux ou modifiés.
    """

    def __init__(self, extraction_service):
        self.extraction = extraction_service
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        """Démarre la surveillance en tâche de fond."""
        if self._running:
            log.warning("FolderWatcher déjà en cours")
            return

        self._running = True
        self._task = asyncio.create_task(self._boucle_principale())
        log.info("FolderWatcher démarré")

    async def stop(self) -> None:
        """Arrête la surveillance proprement."""
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        log.info("FolderWatcher arrêté")

    async def _boucle_principale(self) -> None:
        """Boucle principale de surveillance — tourne jusqu'à stop()."""
        while self._running:
            try:
                await self._scanner_tous_dossiers()
            except Exception as e:
                log.error("Erreur boucle FolderWatcher", erreur=str(e))

            # Attendre avant le prochain scan (intervalle minimal : 60 secondes)
            await asyncio.sleep(60)

    async def _scanner_tous_dossiers(self) -> None:
        """Récupère les dossiers configurés et les scanne."""
        from database import AsyncSessionLocal
        from models.folder import DossierSurveille

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(DossierSurveille).where(DossierSurveille.actif == True)  # noqa: E712
            )
            dossiers = result.scalars().all()

        if not dossiers:
            return

        log.debug("Scan périodique", nb_dossiers=len(dossiers))

        for dossier in dossiers:
            try:
                await self._scanner_dossier(dossier)
            except Exception as e:
                log.error("Erreur scan dossier", chemin=dossier.chemin, erreur=str(e))

    async def _scanner_dossier(self, dossier) -> None:
        """
        Scanne un dossier et indexe les fichiers nouveaux ou modifiés.

        Args:
            dossier: Objet DossierSurveille depuis la DB
        """
        from database import AsyncSessionLocal
        from models.document import Document
        from models.folder import DossierSurveille

        async def noter_erreur(erreur: str | None) -> None:
            """La raison d'un scan manqué, VISIBLE dans Paramètres — ou son effacement (audit
            du 28/09/2026 : un dossier démonté n'était signalé que dans le journal serveur)."""
            async with AsyncSessionLocal() as db:
                obj = await db.get(DossierSurveille, dossier.id)
                if obj and obj.dernier_scan_erreur != erreur:
                    obj.dernier_scan_erreur = erreur
                    await db.commit()

        chemin = Path(dossier.chemin)
        if not chemin.exists() or not chemin.is_dir():
            log.warning("Dossier inaccessible", chemin=str(chemin))
            # Le dernier scan réussi reste daté tel quel : on n'efface rien, on dit POURQUOI.
            await noter_erreur(f"Dossier inaccessible (démonté ou droits perdus ?) — constaté le "
                               f"{datetime.now(tz=timezone.utc):%d/%m/%Y à %H:%M} UTC")
            return

        # Collecter les fichiers du dossier
        from services import runtime_config
        extensions_filtrees = set(dossier.extensions_filtrees or []) or runtime_config.effective_extensions()
        fichiers = _lister_fichiers(chemin, recursive=dossier.recursive, extensions=extensions_filtrees)

        if not fichiers:
            await noter_erreur(None)      # accessible, simplement vide
            return

        # Comparer avec la DB pour trouver les nouveaux/modifiés
        async with AsyncSessionLocal() as db:
            # Récupérer les chemins déjà indexés
            result = await db.execute(
                select(Document.chemin, Document.date_modification_fichier)
            )
            indexes: dict[str, datetime | None] = {row.chemin: row.date_modification_fichier for row in result}

        nouveaux = []
        for fichier in fichiers:
            chemin_str = str(fichier)
            mtime = datetime.fromtimestamp(fichier.stat().st_mtime, tz=timezone.utc)

            if chemin_str not in indexes:
                # Nouveau fichier
                nouveaux.append(fichier)
            else:
                # Vérifier si modifié
                indexed_mtime = indexes[chemin_str]
                if indexed_mtime and mtime > indexed_mtime:
                    nouveaux.append(fichier)

        if not nouveaux:
            log.debug("Aucun nouveau fichier", dossier=str(chemin))
        else:
            log.info("Nouveaux fichiers détectés", dossier=str(chemin), nb=len(nouveaux))

        # Indexer les nouveaux fichiers (séquentiellement pour éviter les surcharges)
        for fichier in nouveaux:
            try:
                async with AsyncSessionLocal() as db:
                    await self.extraction.process_file(
                        file_path=fichier,
                        source="watch",
                        db=db,
                    )
                log.info("Fichier indexé par watcher", fichier=fichier.name)
            except Exception as e:
                log.error("Erreur indexation watcher", fichier=str(fichier), erreur=str(e))

        # Mettre à jour la date de dernier scan
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(DossierSurveille).where(DossierSurveille.id == dossier.id)
            )
            obj = result.scalar_one_or_none()
            if obj:
                obj.dernier_scan = datetime.now(tz=timezone.utc)
                obj.dernier_scan_erreur = None
                await db.commit()

    async def scanner_dossier_maintenant(self, dossier_id: str) -> int:
        """
        Scan immédiat d'un dossier (déclenché via API).

        Returns:
            Nombre de fichiers indexés
        """
        from database import AsyncSessionLocal
        from models.folder import DossierSurveille

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(DossierSurveille).where(DossierSurveille.id == dossier_id)
            )
            dossier = result.scalar_one_or_none()

        if not dossier:
            raise ValueError(f"Dossier {dossier_id} non trouvé")

        await self._scanner_dossier(dossier)
        return 0  # Le compte précis nécessiterait un suivi plus fin


def _lister_fichiers(
    dossier: Path,
    recursive: bool = True,
    extensions: set[str] | None = None,
) -> list[Path]:
    """
    Liste les fichiers d'un dossier selon les filtres.

    Args:
        dossier: Dossier à parcourir
        recursive: Inclure les sous-dossiers
        extensions: Extensions acceptées (sans le point)

    Returns:
        Liste de chemins de fichiers
    """
    if not extensions:
        from services import runtime_config
        extensions = runtime_config.effective_extensions()
    fichiers = []

    try:
        if recursive:
            for entry in dossier.rglob("*"):
                if entry.is_file() and not _est_cache(entry):
                    ext = entry.suffix.lstrip(".").lower()
                    if ext in extensions:
                        fichiers.append(entry)
        else:
            for entry in dossier.iterdir():
                if entry.is_file() and not _est_cache(entry):
                    ext = entry.suffix.lstrip(".").lower()
                    if ext in extensions:
                        fichiers.append(entry)
    except PermissionError:
        log.warning("Permission refusée", dossier=str(dossier))

    return fichiers


def _est_cache(path: Path) -> bool:
    """Vérifie si un fichier doit être ignoré (temporaire, caché, ou quarantaine doublons)."""
    from config import get_settings  # import local : évite tout cycle d'import

    nom = path.name
    dup_dir = get_settings().duplicates_dirname
    return (
        nom.startswith(".")
        or nom.startswith("~$")  # Fichiers temporaires Office
        or nom.endswith(".tmp")
        or nom.endswith(".bak")
        or "/.git/" in str(path)
        or "__pycache__" in str(path)
        or dup_dir in path.parts  # ne jamais ré-indexer les doublons mis en quarantaine
    )
