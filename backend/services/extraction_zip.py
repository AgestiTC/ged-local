"""
Extraction — archives ZIP (étape 14 bis : découpé de `extraction.py`)
====================================================================
Antivirus puis Tika `/rmeta` : un document par fichier de l'archive. Mixin hérité par `ExtractionService` :
`self.tika` et les méthodes d'IA viennent de lui.
"""

import hashlib
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.document import Document
from services import clamav_service
from services.extraction_texte import _contenu_tika

log = get_logger(__name__)


class ArchiveRefusee(Exception):
    """Archive (ZIP) refusée avant toute lecture : infectée, ou non examinée par l'antivirus."""

    def __init__(self, message: str, infecte: bool = False):
        super().__init__(message)
        self.infecte = infecte


class ZipMixin:
    """Traitement d'une archive ZIP."""

    async def process_zip(self, zip_path: Path, source: str = "upload", db: AsyncSession = None,
                          folder_tag: str | None = None, differer_ia: bool = True) -> list[str]:
        """
        Traite un fichier ZIP via Tika /rmeta qui retourne un document par fichier.
        Chaque sous-document est inséré comme document indépendant.

        Returns:
            Liste des IDs de documents créés
        """
        log.info("Traitement ZIP", fichier=zip_path.name)

        # Antivirus AVANT Tika, comme `process_file` et `ia_contenu`. Plus strict qu'eux : une archive
        # est un conteneur (un seul fichier piégé suffit) et aucune fiche n'existe pour porter un
        # statut `error` — un verdict infecté OU « non examiné » refuse l'archive, rien n'est indexé.
        # Antivirus éteint dans la configuration (`desactive`) : choix de l'administrateur, accepté.
        clean, signature, etat_av = await clamav_service.scan_file(str(zip_path))
        if not clean:
            log.warning("ZIP INFECTÉ — refusé", fichier=zip_path.name, signature=signature)
            raise ArchiveRefusee(f"Menace détectée par l'antivirus : {signature}", infecte=True)
        if etat_av == clamav_service.NON_SCANNE:
            log.warning("ZIP non examiné par l'antivirus — refusé", fichier=zip_path.name)
            raise ArchiveRefusee("Archive non examinée par l'antivirus (trop grosse ou antivirus injoignable) : "
                                 "refusée, rien n'est indexé")
        if etat_av == clamav_service.DESACTIVE:
            log.warning("Antivirus désactivé par la configuration : archive ZIP non examinée", fichier=zip_path.name)

        # Tika /rmeta retourne une liste : un dict par fichier dans le ZIP
        metadata_list = await self.tika.extract_metadata(zip_path)
        log.info("ZIP extrait par Tika", nb_fichiers=len(metadata_list))

        doc_ids = []
        for i, metadata in enumerate(metadata_list):
            texte = _contenu_tika(metadata)
            nom_fichier = (
                metadata.get("resourceName")
                or metadata.get("dc:title")
                or f"{zip_path.stem}_fichier_{i + 1}"
            )
            type_mime = (metadata.get("Content-Type") or "").split(";")[0].strip()
            extension = Path(nom_fichier).suffix.lstrip(".").lower() if "." in nom_fichier else "bin"

            # Pas de hash SHA256 fiable pour les sous-fichiers sans les extraire physiquement
            # On hash le contenu texte pour la déduplication
            hash_contenu = hashlib.sha256(texte.encode("utf-8", errors="replace")).hexdigest()

            result = await db.execute(select(Document.id).where(Document.hash_sha256 == hash_contenu).limit(1))
            if result.first():
                log.info("Sous-document ZIP déjà indexé", nom=nom_fichier)
                continue

            doc = Document(
                chemin=f"{zip_path.resolve()}::{nom_fichier}",
                nom=nom_fichier,
                extension=extension,
                type_mime=type_mime or None,
                hash_sha256=hash_contenu,
                taille_octets=len(texte.encode("utf-8")),
                texte_extrait=texte,
                tika_metadata=metadata,
                statut="extracted",
                source=source,
                date_derniere_extraction=datetime.now(tz=timezone.utc),
            )
            db.add(doc)
            await db.flush()
            doc_id = str(doc.id)

            try:
                if texte.strip() and differer_ia:
                    doc.statut = "extracted"   # l'IA suit, par étapes (jobs `ia_enrich` puis `ia_embed`)
                    await self._mettre_ia_en_file(
                        db, doc_id, {"document_id": doc_id, "embed": True, "cible": nom_fichier})
                elif texte.strip():
                    # `enriched` seulement si l'IA a produit des métadonnées (comme le pipeline
                    # principal) ; sinon `extracted` (re-enrichissable, non trompeur). Avant, on
                    # marquait `enriched` inconditionnellement → des docs `enriched` sans
                    # `metadonnees_ia`.
                    await self._ia_immediate(doc, texte, db, doc_id, None, None, cible=nom_fichier)
                else:
                    doc.statut = "extracted"
            except Exception as e:
                doc.statut = "error"
                doc.erreur = str(e)
                log.error("Erreur sous-document ZIP", nom=nom_fichier, erreur=str(e))

            await db.flush()
            doc_ids.append(doc_id)

        log.info("Traitement ZIP terminé", nb_documents=len(doc_ids))
        return doc_ids
