"""
Extraction — versions d'un document (étape 14 bis : découpé de `extraction.py`)
=============================================================================
Archivage du texte des versions remplacées (`storage/versions/`), mise à jour d'une fiche dont le contenu
a changé et résumé des changements. Mixin hérité par `ExtractionService` : `self.ollama` vient de lui.
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from logger import get_logger
from models.document import Document
from models.embedding import Embedding
from models.fait_document import FaitDocument
from models.metadata import MetadonneeIA
from models.version import Version
from services import corrections, prompts
from services.ollama_service import avec_usage

log = get_logger(__name__)
settings = get_settings()


# Plan lots IA, étape 3. Quand une nouvelle version d'un fichier arrive, sa fiche IA obsolète est
# supprimée (`_update_version`) alors que l'ancien résumé sert encore à décrire les changements —
# or ce résumé est maintenant produit plus tard, par le job `ia_enrich` (un autre modèle, un autre
# moment). On le met donc à l'abri DANS LA LIGNE DE VERSION (colonne `diff_resume`, qui recevra de
# toute façon le résumé des changements), précédé de cette marque : ni extrait de contenu dans les
# paramètres du job, ni nouvelle colonne. `ia_enrich` le lit puis l'écrase ; si l'étape n'a jamais
# lieu, l'API des versions masque la marque (jamais montrée comme un « résumé des changements »).
MARQUE_ANCIEN_RESUME = "\u2063ancien-resume\u2063"


ARCHIVES_GARDEES = 5   # textes de versions remplacées conservés par document (les plus récents)


def _dossier_archives(doc_id: str) -> Path:
    return Path(settings.storage_versions) / doc_id


def _archiver_texte(doc_id: str, numero: int, texte: str | None) -> str | None:
    """Écrit le texte de la version remplacée sous `storage/versions/<doc>/v<n>.txt` (None si rien à
    garder ou si l'écriture échoue : l'archive est un plus, jamais une raison d'arrêter l'import)."""
    if not texte:
        return None
    try:
        dossier = _dossier_archives(doc_id)
        dossier.mkdir(parents=True, exist_ok=True)
        chemin = dossier / f"v{int(numero)}.txt"
        chemin.write_text(texte, encoding="utf-8")
        return str(chemin)
    except OSError as e:
        log.warning("Archive de version non écrite", doc_id=doc_id, numero=numero, erreur=str(e))
        return None


async def _purger_archives(db: AsyncSession, doc_id) -> int:
    """Ne garde que les `ARCHIVES_GARDEES` archives les plus récentes du document ; rend le nombre purgé.
    La ligne `versions` reste (historique, empreinte, résumé des changements) : seul le texte part."""
    anciennes = (await db.execute(
        select(Version).where(Version.document_id == doc_id, Version.chemin_archive.is_not(None))
        .order_by(Version.numero_version.desc()).offset(ARCHIVES_GARDEES)
    )).scalars().all()
    for v in anciennes:
        try:
            Path(v.chemin_archive).unlink(missing_ok=True)
        except OSError as e:
            log.warning("Archive de version non supprimée", version_id=str(v.id), erreur=str(e))
        v.chemin_archive = None
    if anciennes:
        await db.flush()
    return len(anciennes)


def lire_archive(chemin_archive: str | None) -> str | None:
    """Texte d'une version archivée, uniquement s'il est bien SOUS le dossier des archives."""
    if not chemin_archive:
        return None
    racine = Path(settings.storage_versions).resolve()
    chemin = Path(chemin_archive).resolve()
    if racine not in chemin.parents or not chemin.is_file():
        return None
    return chemin.read_text(encoding="utf-8", errors="replace")


class VersionsMixin:
    """Nouvelle version d'un fichier déjà indexé."""

    async def _update_version(
        self,
        doc: Document,
        nouveau_hash: str,
        file_path: Path,
        db: AsyncSession,
        *,
        mtime_fichier: datetime | None = None,
    ) -> tuple["Document", "Version"]:
        """
        Archive la version actuelle d'un document et prépare la mise à jour.
        Supprime les embeddings et métadonnées IA obsolètes.
        Retourne (document mis à jour, objet Version archivé).
        """
        # Déterminer le prochain numéro de version
        result = await db.execute(
            select(func.count()).select_from(Version).where(Version.document_id == doc.id)
        )
        nb_versions = result.scalar_one() or 0
        numero_version = nb_versions + 1

        # Créer l'entrée Version (archive l'état actuel avant mise à jour). Le libellé est la
        # `version` de l'en-tête Markdown de l'ANCIEN contenu (ex. « 1.5.17 »), s'il y en avait un.
        en_tete = (doc.tika_metadata or {}).get("front_matter") or {}
        version = Version(
            document_id=doc.id,
            numero_version=numero_version,
            hash_sha256=doc.hash_sha256,
            taille_octets=doc.taille_octets,
            libelle=en_tete.get("version") if isinstance(en_tete, dict) else None,
        )
        db.add(version)
        # Garder le TEXTE de la version remplacée (relisible depuis l'historique), 5 au plus.
        version.chemin_archive = await asyncio.to_thread(
            _archiver_texte, str(doc.id), numero_version, doc.texte_extrait)
        await db.flush()
        await _purger_archives(db, doc.id)

        # Supprimer embeddings et métadonnées obsolètes (seront régénérés) — SAUF les corrections faites
        # à la main (B7) : la fiche est reposée réduite à elles, l'IA remplira le reste.
        ancienne_meta = (await db.execute(
            select(MetadonneeIA).where(MetadonneeIA.document_id == doc.id))).scalar_one_or_none()
        garde = corrections.instantane(ancienne_meta)
        await db.execute(delete(Embedding).where(Embedding.document_id == doc.id))
        await db.execute(delete(MetadonneeIA).where(MetadonneeIA.document_id == doc.id))
        if ancienne_meta is not None:
            db.expunge(ancienne_meta)   # supprimée en SQL : la session ne doit plus la suivre
        if garde is not None:
            db.add(corrections.reposer(doc.id, garde))
        # Faits lus par l'IA en mode Question (B6) : périmés avec l'ancien contenu (l'empreinte du
        # texte suffirait à les écarter, on ne garde simplement pas de lignes mortes).
        await db.execute(delete(FaitDocument).where(FaitDocument.document_id == doc.id))

        # Mettre à jour le document avec le nouveau hash
        stat = file_path.stat()
        doc.hash_sha256 = nouveau_hash
        doc.taille_octets = stat.st_size
        doc.date_modification_fichier = mtime_fichier or datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
        doc.statut = "pending"
        doc.erreur = None

        await db.flush()
        log.info("Version archivée", doc_id=str(doc.id), numero_version=numero_version)
        return doc, version

    @avec_usage("enrichissement")
    async def _generate_diff_resume(
        self,
        version: "Version",
        ancien_resume: str | None,
        nouveau_texte: str,
        db: AsyncSession,
    ) -> None:
        """
        Génère via Ollama un résumé des changements entre l'ancienne et la nouvelle version.
        Met à jour Version.diff_resume.
        """
        ancien = ancien_resume or "Aucun résumé disponible pour la version précédente."
        nouveau_texte_tronque = nouveau_texte[:8000]

        prompt = prompts.rendre_cadre("version.diff_resume", ancien=ancien,   # registre (prompts A3c)
                                extrait=nouveau_texte_tronque)

        try:
            from services import runtime_config
            diff = await self.ollama.generate(prompt, model=runtime_config.model_for("enrichissement"))
            version.diff_resume = diff.strip()
            await db.flush()
            log.info("Diff résumé généré", version_id=str(version.id), diff=diff[:80])
        except Exception as e:
            log.warning("Génération diff résumé échouée", version_id=str(version.id), erreur=str(e))
