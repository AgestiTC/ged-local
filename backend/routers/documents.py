"""
Router Documents — GET/DELETE/PATCH /api/documents
====================================================
CRUD sur les documents indexés.

Endpoints :
  GET    /documents                    → liste paginée avec filtres
  GET    /documents/stats              → statistiques globales (totaux, statuts, catégories)
  GET    /documents/{id}               → détail complet
  GET    /documents/{id}/text          → texte extrait brut
  GET    /documents/{id}/metadata      → métadonnées IA
  PATCH  /documents/{id}/metadata      → mettre à jour tags/catégorie
  GET    /documents/{id}/versions      → historique des versions
  GET    /documents/{id}/jobs          → jobs associés
  DELETE /documents/{id}               → supprimer de l'index
  POST   /documents/purge-duplicates   → supprimer les doublons (même hash ou même chemin)
"""

import asyncio
import os
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, selectinload
from starlette.background import BackgroundTask

from database import get_db
from logger import get_logger
from models.document import Document
from models.document_infos import DocumentInfos
from models.job import Job
from models.metadata import MetadonneeIA
from models.version import Version
from services import comptage, corrections, infos_ged
from services.infos_ged import FiltreInfos
from services.extraction import MARQUE_ANCIEN_RESUME
from services.documents_maintenance import (
    AVEC_TEXTE as _AVEC_TEXTE,
)


log = get_logger(__name__)
router = APIRouter()


class MetadataUpdate(BaseModel):
    """Champs éditables des métadonnées IA."""
    tags: list[str] | None = None
    categorie: str | None = None
    sous_categorie: str | None = None
    resume: str | None = None
    niveau_confidentialite: str | None = None
    mots_cles: list[str] | None = None
    entites: dict | None = None   # {personnes:[], organisations:[], lieux:[], dates:[]} — éditable
    # Rend des champs corrigés à la main à l'IA (B7) : leur valeur reste, le prochain enrichissement
    # pourra la remplacer.
    rendre_a_ia: list[Literal["categorie", "sous_categorie", "tags", "resume", "mots_cles", "entites",
                              "niveau_confidentialite"]] | None = None


# ─── Contenu d'archive (ZIP/RAR/…) : liste best-effort des fichiers internes ───
_ARCHIVE_EXTS = {"zip", "rar", "7z", "tar", "gz", "tgz", "bz2"}


# Une entrée = un chemin « dossier/…/fichier.ext » (réduit le bruit du contenu texte extrait).
_ENTREE_ARCHIVE_RE = re.compile(r"^[\w .\-()@#\[\]]+(?:/[\w .\-()@#\[\]]+)+\.[A-Za-z0-9]{1,8}$")


def _contenu_archive(doc: Document, maxi: int = 2000) -> list[str] | None:
    """
    Liste **best-effort** des fichiers internes d'une archive, parsée depuis le texte extrait
    par Tika (les ZIP indexés n'exposent pas de liste propre). Heuristique = lignes ressemblant
    à un chemin `dossier/fichier.ext`. `None` si le document n'est pas une archive.
    """
    if (doc.extension or "").lower() not in _ARCHIVE_EXTS:
        return None
    seen: set[str] = set()
    out: list[str] = []
    for ligne in (doc.texte_extrait or "").splitlines():
        entree = ligne.strip()
        if not entree or entree in seen or not _ENTREE_ARCHIVE_RE.match(entree):
            continue
        seen.add(entree)
        out.append(entree)
        if len(out) >= maxi:
            break
    return out or None


def _doc_to_dict(doc: Document) -> dict:
    """Sérialise un Document en dict JSON-compatible."""
    from services.file_access import chemin_affichage
    from utils.file_utils import creation_date_from_tika
    return {
        "id": str(doc.id),
        "nom": doc.nom,
        "chemin": doc.chemin,
        "chemin_copie": chemin_affichage(doc.chemin or ""),  # forme UNC pour l'explorateur
        "extension": doc.extension,
        "type_mime": doc.type_mime,
        "taille_octets": doc.taille_octets,
        "statut": doc.statut,
        "source": doc.source,
        "hash_sha256": doc.hash_sha256,
        "date_import": doc.date_import.isoformat() if doc.date_import else None,
        "date_creation": creation_date_from_tika(doc.tika_metadata),
        "date_modification_fichier": doc.date_modification_fichier.isoformat() if doc.date_modification_fichier else None,
        "date_derniere_extraction": doc.date_derniere_extraction.isoformat() if doc.date_derniere_extraction else None,
        "erreur": doc.erreur,
        # Copie d'un contenu déjà indexé ailleurs : identifiant de l'original (sinon null).
        "doublon_de": str(doc.doublon_de) if doc.doublon_de else None,
        "tags": (doc.metadonnees_ia.tags or []) if doc.metadonnees_ia else [],
    }


def _meta_to_dict(meta: MetadonneeIA) -> dict:
    """Sérialise MetadonneeIA en dict."""
    return {
        "id": str(meta.id),
        "categorie": meta.categorie,
        "sous_categorie": meta.sous_categorie,
        "tags": meta.tags or [],
        "resume": meta.resume,
        "langue": meta.langue,
        "entites": meta.entites or {},
        "mots_cles": meta.mots_cles or [],
        "niveau_confidentialite": meta.niveau_confidentialite,
        "modele_utilise": meta.modele_utilise,
        "created_at": meta.created_at.isoformat() if meta.created_at else None,
        # Champs corrigés à la main, que l'IA ne réécrit plus (B7).
        "corrige_main": sorted(corrections.manuels(meta), key=corrections.CHAMPS.index),
        "corrige_le": meta.corrige_le.isoformat() if meta.corrige_le else None,
    }


@router.get("/documents")
async def list_documents(
    page: int = Query(default=1, ge=1, description="Numéro de page"),
    page_size: int = Query(default=20, ge=1, le=100, description="Documents par page"),
    statut: str | None = Query(default=None, description="Filtrer par statut (pending|extracted|enriched|error)"),
    extension: str | None = Query(default=None, description="Filtrer par extension (pdf, docx...)"),
    source: str | None = Query(default=None, description="Filtrer par source (watch|upload|drag_drop)"),
    q: str | None = Query(default=None, description="Recherche par nom de fichier"),
    tag: str | None = Query(default=None, description="Filtrer par tag(s) — plusieurs séparés par des virgules = ET (docs ayant TOUS les tags)"),
    categorie: str | None = Query(default=None, description="Filtrer par catégorie IA ('__sans__' = non classé)"),
    texte: bool | None = Query(default=None, description="true = uniquement les docs avec texte extrait (exclut les médias catalogués)"),
    annee: int | None = Query(default=None, ge=1800, le=2200, description="Filtrer par année connue"),
    lieu: str | None = Query(default=None, max_length=200, description="Filtrer par commune connue"),
    pays: str | None = Query(default=None, max_length=200, description="Pays de la commune"),
    db: AsyncSession = Depends(get_db),
):
    """
    Liste les documents indexés avec pagination et filtres optionnels.
    """
    # `texte_extrait` n'est jamais lu par `_doc_to_dict` : le différer évite de rapatrier jusqu'à
    # plusieurs centaines de Ko de texte par ligne à chaque page (audit du 18/09/2026).
    # ⚠️ Ne pas différer `tika_metadata` : il sert à la date de création.
    stmt = select(Document).options(selectinload(Document.metadonnees_ia), defer(Document.texte_extrait))

    if statut:
        stmt = stmt.where(Document.statut == statut)
    if extension:
        stmt = stmt.where(Document.extension == extension.lstrip(".").lower())
    if source:
        stmt = stmt.where(Document.source == source)
    if q:
        stmt = stmt.where(Document.nom.ilike(f"%{q}%"))
    if tag:
        # Plusieurs tags séparés par des virgules → ET logique (l'array contient TOUS les tags).
        tags_list = [t.strip() for t in tag.split(",") if t.strip()]
        if tags_list:
            stmt = stmt.join(MetadonneeIA).where(MetadonneeIA.tags.contains(tags_list))
    if categorie is not None:
        if categorie == "__sans__":
            stmt = stmt.outerjoin(MetadonneeIA).where(MetadonneeIA.categorie.is_(None))
        else:
            stmt = stmt.join(MetadonneeIA).where(MetadonneeIA.categorie == categorie)
    if texte:
        # Uniquement les documents porteurs de texte (exclut les médias catalogués)
        stmt = stmt.where(_AVEC_TEXTE)
    infos = FiltreInfos(annee, lieu, pays)
    if infos:
        stmt = stmt.join(DocumentInfos, DocumentInfos.document_id == Document.id).where(*infos.conditions())

    # Total : exact dès qu'un filtre est posé ; sans filtre, estimation du planificateur (un COUNT(*) complet
    # parcourt toute la table à chaque page). `total_approx` le dit au frontend, qui l'affiche tel quel.
    filtre_pose = any(v not in (None, "") for v in (statut, extension, source, q, tag, categorie, texte)) or bool(infos)
    total, total_approx = await comptage.total_documents(db, stmt, filtre=filtre_pose)

    # Pagination
    offset = (page - 1) * page_size
    # Une année ou un lieu : dans l'ordre de prise de vue, pas dans celui de l'indexation.
    ordre = ((DocumentInfos.date_valeur.desc().nullslast(), DocumentInfos.prise_le.desc().nullslast(), Document.id)
             if infos else (Document.date_import.desc(),))
    stmt = stmt.order_by(*ordre).offset(offset).limit(page_size)
    result = await db.execute(stmt)
    docs = result.scalars().all()
    connues = await infos_ged.connues_pour(db, [d.id for d in docs])

    return {
        "total": total,
        "total_approx": total_approx,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
        "documents": [{**_doc_to_dict(d), "infos": connues.get(str(d.id))} for d in docs],
    }


@router.get("/documents/{document_id}")
async def get_document(
    document_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Retourne le détail complet d'un document (avec métadonnées IA si disponibles)."""
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")

    stmt = (
        select(Document)
        .where(Document.id == doc_uuid)
        .options(selectinload(Document.metadonnees_ia))
    )
    result = await db.execute(stmt)
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(status_code=404, detail="Document non trouvé")

    data = _doc_to_dict(doc)
    data["metadonnees_ia"] = _meta_to_dict(doc.metadonnees_ia) if doc.metadonnees_ia else None
    data["contenu_archive"] = _contenu_archive(doc)   # liste des fichiers si ZIP/RAR/…
    # Copie : on dit DE QUOI (l'original peut avoir été retiré de l'index → None, sans erreur).
    data["original"] = None
    if doc.doublon_de:
        ligne = (await db.execute(
            select(Document.id, Document.nom, Document.chemin).where(Document.id == doc.doublon_de)
        )).first()
        if ligne:
            data["original"] = {"id": str(ligne[0]), "nom": ligne[1], "chemin": ligne[2]}
    data["infos_detail"] = await infos_ged.pour_fiche(db, doc.id)
    data["mails"] = await _mails_d_origine(db, doc.id, getattr(request.state, "utilisateur", None))
    return data


async def _mails_d_origine(db: AsyncSession, document_id, qui) -> list[dict]:
    """Les mails dont une pièce jointe a été rangée dans ce document (plan mails-tri-pj, M5). Une boîte est
    personnelle : seule la personne à qui appartient la boîte voit d'où vient la pièce."""
    if qui is None:
        return []
    from models.mail import MailArchive, MailCompte, MailPiece
    lignes = (await db.execute(select(MailPiece.expediteur, MailPiece.objet, MailPiece.date_mail, MailPiece.nom,
                                      MailPiece.mail_id)
                               .join(MailCompte, MailCompte.id == MailPiece.compte_id)
                               .where(MailPiece.document_id == document_id, MailCompte.utilisateur_id == qui.id)
                               .order_by(MailPiece.date_mail.desc().nullslast()).limit(10))).all()
    # Mail archivé (.eml) dans ce document (plan mails-ecrire-boite, étape 2) : `piece` vaut None.
    archives = (await db.execute(select(MailArchive.expediteur, MailArchive.objet, MailArchive.date_mail,
                                        MailArchive.mail_id)
                                 .join(MailCompte, MailCompte.id == MailArchive.compte_id)
                                 .where(MailArchive.document_id == document_id, MailArchive.statut == "archive",
                                        MailCompte.utilisateur_id == qui.id))).all()
    return ([{"expediteur": e, "objet": o, "date": d.isoformat() if d else None, "piece": n,
              "mail_id": str(mid) if mid else None} for e, o, d, n, mid in lignes]
            + [{"expediteur": e, "objet": o, "date": d.isoformat() if d else None, "piece": None,
                "mail_id": str(mid) if mid else None} for e, o, d, mid in archives])


_TYPES_ACTIFS = frozenset({
    "text/html", "application/xhtml+xml", "image/svg+xml", "text/xml", "application/xml",
    "text/javascript", "application/javascript",
})


_EXTENSIONS_ACTIVES = frozenset({".svg", ".svgz", ".html", ".htm", ".xhtml", ".xht", ".xml", ".js", ".mjs"})


@router.get("/documents/{document_id}/file")
async def get_document_file(
    document_id: str,
    download: bool = Query(default=False, description="true = téléchargement, false = aperçu inline"),
    db: AsyncSession = Depends(get_db),
):
    """
    Sert le fichier original d'un document (aperçu inline ou téléchargement).
    Gère les chemins locaux ET SMB (téléchargé à la volée depuis le NAS).
    """
    from services.file_access import resolve_to_local

    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")

    doc = (await db.execute(select(Document).where(Document.id == doc_uuid))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document non trouvé")

    try:
        local, temporaire = await resolve_to_local(doc, db)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    # Mime fiable pour l'aperçu : Tika stocke souvent octet-stream → on devine sur l'extension
    media_type = doc.type_mime
    if not media_type or media_type == "application/octet-stream":
        import mimetypes
        media_type = mimetypes.guess_type(doc.nom or "")[0] or "application/octet-stream"

    # Nettoyage du fichier temporaire (cas SMB) une fois l'envoi terminé
    cleanup = BackgroundTask(os.unlink, local) if temporaire else None
    # Types ACTIFS (le navigateur les exécute s'ils sont servis inline depuis notre origine : XSS stockée) :
    # toujours en pièce jointe, dans un bac à sable sans rien d'autorisé. `nosniff` pour tous : le
    # navigateur ne « devine » pas un type plus dangereux que celui annoncé.
    # Aussi par extension : le type deviné peut être « octet-stream » alors que le navigateur, lui,
    # reconnaît l'extension.
    actif = ((media_type or "").split(";")[0].strip().lower() in _TYPES_ACTIFS
             or os.path.splitext(doc.nom or "")[1].lower() in _EXTENSIONS_ACTIVES)
    disposition = "attachment" if (download or actif) else "inline"
    entetes = {"X-Content-Type-Options": "nosniff"}
    if actif:
        entetes["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return FileResponse(
        local,
        media_type=media_type,
        filename=doc.nom,
        content_disposition_type=disposition,
        background=cleanup,
        headers=entetes,
    )


@router.get("/documents/{document_id}/text")
async def get_document_text(
    document_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Retourne le texte brut extrait d'un document."""
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")

    result = await db.execute(
        select(Document.texte_extrait, Document.nom).where(Document.id == doc_uuid)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Document non trouvé")

    texte, nom = row
    return {
        "document_id": document_id,
        "nom": nom,
        "texte": texte or "",
        "nb_caracteres": len(texte) if texte else 0,
    }


@router.get("/documents/{document_id}/metadata")
async def get_document_metadata(
    document_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Retourne les métadonnées IA d'un document."""
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")

    result = await db.execute(
        select(MetadonneeIA).where(MetadonneeIA.document_id == doc_uuid)
    )
    meta = result.scalar_one_or_none()

    if not meta:
        raise HTTPException(status_code=404, detail="Métadonnées IA non disponibles pour ce document")

    return _meta_to_dict(meta)


@router.patch("/documents/{document_id}/metadata")
async def update_document_metadata(
    document_id: str,
    data: MetadataUpdate,
    db: AsyncSession = Depends(get_db),
):
    """
    Met à jour les métadonnées IA d'un document (tags, catégorie, résumé…).
    Seuls les champs fournis sont modifiés (null = non modifié).
    """
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")

    # Le document existe-t-il ? (garde-fou avant de créer d'éventuelles métadonnées)
    doc = await db.get(Document, doc_uuid)
    if not doc:
        raise HTTPException(status_code=404, detail="Document introuvable")

    result = await db.execute(
        select(MetadonneeIA).where(MetadonneeIA.document_id == doc_uuid)
    )
    meta = result.scalar_one_or_none()

    # Fiche UNIFORME : un média catalogué (photo…) peut n'avoir AUCUNE métadonnée IA. Pour pouvoir
    # l'annoter (tags, entités, résumé) comme n'importe quel document, on CRÉE la ligne à la volée
    # au lieu de renvoyer 404. Le trigger `metadonnees_ia.tsv` la rend aussitôt cherchable.
    if not meta:
        meta = MetadonneeIA(document_id=doc_uuid)
        db.add(meta)

    # Chaque champ fourni est une correction faite à la main (B7) : marquée, l'IA ne la réécrit plus
    # (ni réenrichissement, ni nouvelle version du fichier, ni règle d'emplacement). La catégorie reste
    # aussi hors de portée du regroupement sur la liste fermée (prompts A3).
    corriges: list[str] = []
    if data.tags is not None:
        meta.tags = data.tags
        corriges.append("tags")
    if data.categorie is not None:
        meta.categorie = data.categorie.strip() or None
        corriges.append("categorie")
    if data.sous_categorie is not None:
        meta.sous_categorie = data.sous_categorie.strip() or None
        corriges.append("sous_categorie")
    if data.resume is not None:
        meta.resume = data.resume
        corriges.append("resume")
    if data.niveau_confidentialite is not None:
        meta.niveau_confidentialite = data.niveau_confidentialite
        corriges.append("niveau_confidentialite")
    if data.mots_cles is not None:
        meta.mots_cles = data.mots_cles
        corriges.append("mots_cles")
    if data.entites is not None:
        meta.entites = data.entites
        corriges.append("entites")
    corrections.marquer(meta, corriges)
    if data.rendre_a_ia:
        corrections.rendre_a_ia(meta, data.rendre_a_ia)

    await db.flush()
    log.info("Métadonnées mises à jour", document_id=document_id)
    return _meta_to_dict(meta)


@router.get("/documents/{document_id}/versions")
async def get_document_versions(
    document_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Retourne l'historique des versions d'un document."""
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")

    # Vérifier que le document existe
    doc_exists = await db.execute(select(Document.id).where(Document.id == doc_uuid))
    if not doc_exists.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Document non trouvé")

    result = await db.execute(
        select(Version)
        .where(Version.document_id == doc_uuid)
        .order_by(Version.numero_version.desc())
    )
    versions = result.scalars().all()

    return {
        "document_id": document_id,
        "versions": [
            {
                "id": str(v.id),
                "numero_version": v.numero_version,
                "hash_sha256": v.hash_sha256,
                "taille_octets": v.taille_octets,
                "date_detection": v.date_detection.isoformat() if v.date_detection else None,
                # Le résumé de l'ancienne version, mis de côté en attendant `ia_enrich`, n'est PAS un
                # résumé des changements (cf. extraction.MARQUE_ANCIEN_RESUME).
                "diff_resume": (None if (v.diff_resume or "").startswith(MARQUE_ANCIEN_RESUME)
                                else v.diff_resume),
                "libelle": v.libelle,                         # version annoncée par l'en-tête du fichier
                "archive_disponible": bool(v.chemin_archive),  # texte de cette version relisible
            }
            for v in versions
        ],
    }


@router.get("/documents/{document_id}/versions/{version_id}/contenu")
async def get_document_version_contenu(
    document_id: str,
    version_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Texte d'une version remplacée (les 5 dernières sont conservées, cf. extraction.ARCHIVES_GARDEES)."""
    from services.extraction import lire_archive
    try:
        doc_uuid, ver_uuid = uuid.UUID(document_id), uuid.UUID(version_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Identifiant invalide")
    v = (await db.execute(
        select(Version).where(Version.id == ver_uuid, Version.document_id == doc_uuid)
    )).scalar_one_or_none()
    if v is None:
        raise HTTPException(status_code=404, detail="Version introuvable")
    texte = await asyncio.to_thread(lire_archive, v.chemin_archive)
    if texte is None:
        raise HTTPException(status_code=404, detail="Texte de cette version non conservé")
    return {"numero_version": v.numero_version, "libelle": v.libelle, "texte": texte}


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Supprime un document de l'index (DB uniquement, le fichier source n'est pas supprimé).
    Les embeddings et métadonnées associés sont supprimés en cascade.
    """
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")

    result = await db.execute(select(Document).where(Document.id == doc_uuid))
    doc = result.scalar_one_or_none()

    if not doc:
        raise HTTPException(status_code=404, detail="Document non trouvé")

    nom = doc.nom
    await db.delete(doc)
    await db.flush()

    log.info("Document supprimé de l'index", doc_id=document_id, nom=nom)
    return {"message": f"Document '{nom}' supprimé de l'index", "document_id": document_id}


@router.get("/documents/{document_id}/jobs")
async def get_document_jobs(
    document_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Retourne les jobs associés à un document (utile pour suivre l'avancement)."""
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")

    result = await db.execute(
        select(Job)
        .where(Job.document_id == doc_uuid)
        .order_by(Job.created_at.desc())
    )
    jobs = result.scalars().all()

    return {
        "document_id": document_id,
        "jobs": [
            {
                "id": str(j.id),
                "type": j.type,
                "statut": j.statut,
                "erreur": j.erreur,
                "created_at": j.created_at.isoformat() if j.created_at else None,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in jobs
        ],
    }
