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
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, load_only, selectinload
from starlette.background import BackgroundTask

from database import get_db
from utils.sql_like import motif_like as _motif_like
from logger import get_logger
from models.document import Document
from models.job import Job
from models.metadata import MetadonneeIA
from models.source import Source
from models.version import Version
from models.embedding import Embedding
from services import comptage, corrections, sources_partages
from services.extraction import MARQUE_ANCIEN_RESUME
from services.job_handlers import ECHECS_ENRICH_MAX, TYPES_ENRICH

log = get_logger(__name__)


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
router = APIRouter()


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

    # Total : exact dès qu'un filtre est posé ; sans filtre, estimation du planificateur (un COUNT(*) complet
    # parcourt toute la table à chaque page). `total_approx` le dit au frontend, qui l'affiche tel quel.
    filtre_pose = any(v not in (None, "") for v in (statut, extension, source, q, tag, categorie, texte))
    total, total_approx = await comptage.total_documents(db, stmt, filtre=filtre_pose)

    # Pagination
    offset = (page - 1) * page_size
    stmt = stmt.order_by(Document.date_import.desc()).offset(offset).limit(page_size)
    result = await db.execute(stmt)
    docs = result.scalars().all()

    return {
        "total": total,
        "total_approx": total_approx,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
        "documents": [_doc_to_dict(d) for d in docs],
    }


def _racine_chemin(ch: str) -> str:
    """
    Racine d'un chemin de document = premier niveau navigable.
      - `smb://192.168.42.200/home/x.pdf`  → `smb://192.168.42.200`  (les partages en dessous)
      - `synology://<sid>/rest`            → `synology://<sid>`
      - `wiki://<pageid>`                  → `wiki://`  (tous les docs wiki regroupés)
      - `/app/documents/x.pdf` (local)     → `/app/documents` (1er segment absolu)
    """
    if ch.startswith("wiki://"):
        return "wiki://"
    m = re.match(r"^([a-z0-9]+://[^/]+)", ch)
    if m:
        return m.group(1)
    # Chemin local absolu : on garde le 1er segment comme racine.
    reste = ch.lstrip("/").split("/", 1)[0]
    return "/" + reste if reste else "/"


# Nom d'usage des schémas de chemin, pour nommer une racine dont la source a disparu.
SERVICES = {"gdrive": "Google Drive", "synology": "Synology", "webdav": "WebDAV",
            "remarkable": "reMarkable", "smb": "Partage réseau"}

_EST_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def _label_noeud(chemin: str, prefixe: str, libelles: dict[str, str] | None = None) -> str:
    """
    Libellé lisible d'un nœud : dernier segment du chemin.

    **Les racines réseau sont traduites en nom de source** quand on le connaît. Sans ça,
    l'arborescence affichait `a1618c1a-3e14-4953-b3e6-445e428f65c1` — l'identifiant interne
    du connecteur — là où l'utilisateur attend « Google Drive (…) ». Les libellés existent
    en base depuis toujours : c'est seulement la traduction qui manquait.

    Vaut aussi pour SMB : « NAS-MATO » se lit mieux qu'une adresse IP, et c'est le nom que
    l'utilisateur a lui-même donné à sa source.
    """
    if chemin == "wiki://":
        return "Wiki"
    if "://" in chemin and chemin.count("/") == 2:
        schema, hote = chemin.split("://", 1)     # « 192.168.42.200 » ou un UUID de source
        connu = (libelles or {}).get(hote)
        if connu:
            return connu
        # Source disparue : ses documents restent indexés, mais plus aucun libellé ne les
        # nomme. Laisser l'UUID brut serait le pire des deux mondes — illisible ET muet sur
        # la raison. On dit le service et on dit que la source n'existe plus, ce qui rend
        # l'arbitrage possible : réindexer sous une nouvelle source, ou purger.
        if _EST_UUID.match(hote):
            return f"{SERVICES.get(schema, schema)} (source supprimée)"
        return hote
    return chemin.rstrip("/").rsplit("/", 1)[-1] or chemin


async def _libelles_sources(db: AsyncSession) -> dict[str, str]:
    """
    Table de traduction « racine technique → nom donné par l'utilisateur ».

    Indexée à la fois par l'**identifiant** de la source (les connecteurs cloud écrivent
    `gdrive://<uuid>/…`) et par son **hôte** (SMB écrit `smb://<ip>/…`) : les deux formes se
    rencontrent dans `documents.chemin`, et une seule table les couvre.
    """
    lignes = (await db.execute(select(Source.id, Source.libelle, Source.hote))).all()
    table: dict[str, str] = {}
    for ident, libelle, hote in lignes:
        if not libelle:
            continue
        table[str(ident)] = libelle
        if hote:
            table[hote] = libelle
    return table


@router.get("/documents/tree")
async def documents_tree(
    prefixe: str = Query(default="", description="Chemin parent à déplier ('' = racines)"),
    texte: bool = Query(default=True, description="true = uniquement les docs porteurs de texte"),
    flat: bool = Query(default=False, description="true = TOUS les fichiers sous le préfixe (récursif)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Arbre de dossiers des documents indexés, **niveau par niveau** (chargement paresseux).

    Sans `prefixe` : renvoie les **racines** (sources / hôtes). Avec `prefixe` : renvoie le
    **contenu direct** de ce dossier — sous-dossiers (avec compteur) et **fichiers-feuilles**
    (avec leur `id`, cochables côté picker). `flat=true` renvoie **tous** les fichiers sous le
    préfixe (récursif) → « cocher tout le dossier ». Alimente le picker « Parcourir » de Créer.
    """
    from collections import defaultdict

    # Mode « cocher tout le dossier » : tous les fichiers sous le préfixe, à plat.
    if flat:
        stmt = select(Document.id, Document.nom).where(Document.chemin.isnot(None))
        if texte:
            stmt = stmt.where(_AVEC_TEXTE)
        if prefixe:
            stmt = stmt.where(Document.chemin.like(_motif_like(prefixe), escape="\\"))
        rows = (await db.execute(stmt)).all()
        return {"prefixe": prefixe, "fichiers": [{"id": str(r[0]), "nom": r[1]} for r in rows]}

    # Chemins concernés (filtre texte + sous l'éventuel préfixe). On ne charge que la colonne
    # `chemin` pour compter les sous-dossiers ; les détails des fichiers de CE niveau sont
    # récupérés ensuite en une requête ciblée (peu de fichiers directs par dossier).
    stmt = select(Document.chemin).where(Document.chemin.isnot(None))
    if texte:
        stmt = stmt.where(_AVEC_TEXTE)
    if prefixe:
        stmt = stmt.where(Document.chemin.like(_motif_like(prefixe), escape="\\"))
    chemins = (await db.execute(stmt)).scalars().all()

    # Traduction des racines techniques : seulement utile au niveau racine, où l'on affiche
    # des identifiants de source. Plus bas dans l'arbre, les segments sont déjà des noms.
    libelles = await _libelles_sources(db) if not prefixe else {}

    dossiers: dict[str, int] = defaultdict(int)
    fichiers_chemins: list[str] = []
    base = prefixe.rstrip("/")

    for ch in chemins:
        if not prefixe:
            # Niveau racine : on regroupe par racine (source/hôte).
            dossiers[_racine_chemin(ch)] += 1
            continue
        if not ch.startswith(prefixe):
            continue
        reste = ch[len(prefixe):].lstrip("/")
        if not reste:
            continue
        if "/" in reste:
            seg = reste.split("/", 1)[0]
            dossiers[f"{base}/{seg}"] += 1
        else:
            fichiers_chemins.append(ch)

    # Détails des fichiers directs de ce niveau (id cochable, nom, ext, statut, taille).
    fichiers = []
    if fichiers_chemins:
        # `texte_longueur` : nombre de caractères extraits, calculé en SQL pour ne PAS rapatrier
        # des mégaoctets de texte. Deux usages : savoir si le document est exploitable (> 0), et
        # estimer le CONTEXTE réellement envoyé au modèle — la taille du fichier ne dit rien
        # là-dessus (un PDF de 3,7 Mo peut ne contenir que quelques milliers de caractères).
        rows = (await db.execute(
            select(Document.id, Document.nom, Document.extension, Document.statut,
                   Document.taille_octets, Document.chemin, Document.doublon_de,
                   _LONGUEUR_TEXTE.label("texte_longueur"))   # NULL = inconnue → repli octet_length, jamais « vide »
            .where(Document.chemin.in_(fichiers_chemins))
        )).all()
        fichiers = [
            {"id": str(r[0]), "nom": r[1], "extension": r[2], "statut": r[3],
             "taille_octets": r[4], "chemin": r[5], "copie": r[6] is not None,
             "texte_longueur": int(r[7] or 0), "exploitable": bool(r[7])}
            for r in rows
        ]
        fichiers.sort(key=lambda f: (f["nom"] or "").lower())

    dossiers_out = sorted(
        ({"chemin": c, "nom": _label_noeud(c, prefixe, libelles), "nb": n} for c, n in dossiers.items()),
        key=lambda d: d["nom"].lower(),
    )
    return {"prefixe": prefixe, "dossiers": dossiers_out, "fichiers": fichiers}


@router.get("/documents/dossiers")
async def documents_dossiers(
    chemin: str = Query(default="", max_length=4000,
                        description="Dossier à ouvrir ('' = les emplacements : sources, wiki, dossiers locaux)"),
    db: AsyncSession = Depends(get_db),
):
    """
    La GED **dossier par dossier**, agrégée en SQL (explorateur de dossiers, maquette A — plan explorateur,
    étape 2). Sans `chemin` : les emplacements et leurs compteurs. Avec `chemin` : ses sous-dossiers comptés
    (documents, sans texte, en cours, en erreur), ses fichiers directs et le fil d'Ariane. Copies exclues.
    Déclarée AVANT `/documents/{document_id}`, qui avalerait sinon « dossiers ».
    """
    from services import dossiers_ged
    if not chemin:
        return await dossiers_ged.emplacements(db)
    return await dossiers_ged.niveau(db, chemin)


@router.get("/documents/groups")
async def document_groups(
    by: str = Query(description="Critère de regroupement : extension | categorie | tag"),
    db: AsyncSession = Depends(get_db),
):
    """
    Compte les documents par groupe (pour la vue groupée de la GED).
    Retourne [{valeur, nb}] trié par effectif décroissant.
    `valeur` peut être null pour la catégorie (= documents non classés).
    """
    if by not in ("extension", "categorie", "tag"):
        raise HTTPException(status_code=422, detail="by doit être extension | categorie | tag")

    if by == "extension":
        rows = (await db.execute(
            select(Document.extension, func.count())
            .group_by(Document.extension)
            .order_by(func.count().desc())
        )).all()
        groupes = [{"valeur": e, "nb": n} for e, n in rows]

    elif by == "categorie":
        rows = (await db.execute(
            select(MetadonneeIA.categorie, func.count())
            .select_from(Document)
            .join(MetadonneeIA, MetadonneeIA.document_id == Document.id, isouter=True)
            .group_by(MetadonneeIA.categorie)
            .order_by(func.count().desc())
        )).all()
        groupes = [{"valeur": c, "nb": n} for c, n in rows]  # c == None → non classé

    else:  # tag — un document peut porter plusieurs tags
        tag_col = func.unnest(MetadonneeIA.tags).label("tag")
        sub = select(tag_col).select_from(MetadonneeIA).subquery()
        rows = (await db.execute(
            select(sub.c.tag, func.count()).group_by(sub.c.tag).order_by(func.count().desc())
        )).all()
        groupes = [{"valeur": t, "nb": n} for t, n in rows]

    return {"by": by, "nb_groupes": len(groupes), "groupes": groupes}


@router.get("/documents/stats")
async def get_documents_stats(db: AsyncSession = Depends(get_db)):
    """
    Retourne des statistiques globales sur les documents indexés :
    - Total par statut
    - Taille totale
    - Top 10 catégories
    """
    from services.ged_service import GEDService
    service = GEDService()
    return await service.get_stats(db)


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
    data["mails"] = await _mails_d_origine(db, doc.id, getattr(request.state, "utilisateur", None))
    return data


async def _mails_d_origine(db: AsyncSession, document_id, qui) -> list[dict]:
    """Les mails dont une pièce jointe a été rangée dans ce document (plan mails-tri-pj, M5). Une boîte est
    personnelle : seule la personne à qui appartient la boîte voit d'où vient la pièce."""
    if qui is None:
        return []
    from models.mail import MailCompte, MailPiece
    lignes = (await db.execute(select(MailPiece.expediteur, MailPiece.objet, MailPiece.date_mail, MailPiece.nom)
                               .join(MailCompte, MailCompte.id == MailPiece.compte_id)
                               .where(MailPiece.document_id == document_id, MailCompte.utilisateur_id == qui.id)
                               .order_by(MailPiece.date_mail.desc().nullslast()).limit(10))).all()
    return [{"expediteur": e, "objet": o, "date": d.isoformat() if d else None, "piece": n} for e, o, d, n in lignes]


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


# Jobs IA actifs d'un document, anciens et nouveaux noms (plan lots IA, étape 3) : la garde
# anti-double-clic doit les voir tous, le temps que l'ancienne file se vide.
TYPES_IA_ACTIFS = ("ia_enrich", "ia_contenu", "enrich", "analyze")


async def _liberer_reportes(db: AsyncSession, types: tuple[str, ...], document_id=None) -> int:
    """
    Remet à NULL le `pas_avant` des jobs IA `pending` REPORTÉS (reprise différée après un incident
    passager, étape 5 du plan lots IA) : l'utilisateur qui clique « Relancer l'IA » veut que ça reparte
    tout de suite, pas qu'un job reporté d'une heure réponde « déjà en cours ». Le compteur `essais`
    n'est PAS remis à zéro (il borne les reports). Commite si quelque chose a changé ; renvoie le nombre
    de jobs libérés. `document_id` : limite à un document.
    """
    cond = [Job.statut == "pending", Job.type.in_(types), Job.pas_avant.isnot(None),
            Job.pas_avant > datetime.now(timezone.utc)]
    if document_id is not None:
        cond.append(Job.document_id == document_id)
    res = await db.execute(update(Job).where(*cond).values(
        pas_avant=None, progress_message="Reprise immédiate demandée"
    ).execution_options(synchronize_session=False))
    if res.rowcount:
        await db.commit()
    return res.rowcount or 0


@router.post("/documents/{document_id}/enrich")
async def relancer_enrichissement(
    document_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Relance l'IA sur un document — **aiguillage automatique selon le contenu** :

    - **texte déjà extrait** → job `ia_enrich` (résumé, catégorie, tags, entités), sans re-télécharger ;
    - **pas de texte mais image/PDF** (ex. JPG scanné) → job `ia_contenu` (fetch + Tika + **OCR vision**,
      qui enchaîne ensuite l'enrichissement puis les embeddings) — plus de rejet 422 trompeur ;
    - le champ `route` de la réponse garde ses valeurs `enrich` / `analyze` (contrat de l'interface) ;
    - **ni texte ni média OCR-able** → 422 avec un message explicite.

    Chaque modèle utilisé suit le **routage par usage** (Paramètres) avec **fallback même famille**
    si le modèle configuré échoue. L'analyse tourne comme **tâche durable** (worker de jobs) :
    l'endpoint renvoie immédiatement un `job_id` à suivre via `GET /api/jobs/{id}`.
    """
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")

    doc = (await db.execute(select(Document).where(Document.id == doc_uuid))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document non trouvé")

    # Garde anti-double-clic : une analyse déjà en attente/cours pour ce doc → on ne relance pas.
    encours = (await db.execute(
        select(Job).where(
            Job.type.in_(TYPES_IA_ACTIFS),
            Job.document_id == doc.id,
            Job.statut.in_(("pending", "running")),
        )
    )).scalars().first()
    if encours:
        # Un job reporté (reprise différée) ne doit pas bloquer la relance : il repart tout de suite.
        liberes = await _liberer_reportes(db, TYPES_IA_ACTIFS, doc.id)
        reponse = {"job_id": str(encours.id), "statut": encours.statut, "deja": True}
        if liberes:
            reponse["reprise_immediate"] = True
        return reponse

    # Aiguillage : texte présent → ia_enrich (rapide) ; sinon média OCR-able → ia_contenu (Tika + OCR vision).
    # `route` garde les anciens noms : c'est ce que l'interface compare.
    if (doc.texte_extrait or "").strip():
        job_type, route, params = "ia_enrich", "enrich", {"document_id": document_id, "embed": False}
    else:
        from services.extraction import _OCR_EXTS
        if (doc.extension or "").lower() in _OCR_EXTS:
            job_type, route, params = "ia_contenu", "analyze", {"document_id": document_id}
        else:
            raise HTTPException(
                status_code=422,
                detail="Aucun contenu exploitable : ni texte extrait, ni image/PDF à analyser.",
            )

    from services import job_worker
    job_id = await job_worker.enqueue(db, job_type, params, document_id=doc.id)
    await db.commit()
    log.info("Relance IA mise en file (job durable)", doc_id=document_id, job_id=job_id, route=route,
             type=job_type)
    return {"job_id": job_id, "statut": "pending", "deja": False, "route": route}


# `ECHECS_ENRICH_MAX` (importé de job_handlers) : seuil d'échecs au-delà duquel le lot ne relance
# plus un document — le relancer à chaque clic mobilisait le GPU pour rien et masquait les vrais
# nouveaux cas. Défini avec le handler `enrich`, qui journalise le document quand il l'atteint.

# Nombre maximal de documents écartés détaillés dans UNE ligne de journal (le total reste exact).
_ECARTES_DETAILLES = 50


# Texte présent / absent d'après `texte_len` (taille tenue à jour à l'écriture), SANS décompression de
# `texte_extrait` (étape 15). Quand `texte_len` est inconnu (NULL : fiche d'avant la colonne, le remplissage de
# masse est facultatif), `octet_length(texte_extrait)` lit la taille dans l'en-tête TOAST sans décompresser :
# les compteurs restent justes sans que le remplissage soit nécessaire.
_LONGUEUR_TEXTE = func.coalesce(Document.texte_len, func.octet_length(Document.texte_extrait), 0)
_AVEC_TEXTE = _LONGUEUR_TEXTE > 0
_SANS_TEXTE = _LONGUEUR_TEXTE == 0


def _select_leger():
    """`select(Document)` sans le texte ni les métadonnées Tika : les lots n'utilisent que id, nom, chemin et
    updated_at, et chaque ligne pèse sinon jusqu'à 800 Ko. Lire un autre attribut lèverait (chargement différé
    interdit en asynchrone) : charger explicitement ce qu'il faut."""
    return select(Document).options(
        load_only(Document.id, Document.nom, Document.chemin, Document.updated_at, Document.statut))


def _compte(stmt):
    """`SELECT count(*)` d'un sélecteur de lot, avec les mêmes jointures et filtres mais SANS la liste de colonnes
    de `Document` (un `.subquery()` la porterait, texte compris)."""
    return stmt.with_only_columns(func.count(Document.id), maintain_column_froms=True).order_by(None)


def _en_echec_repete():
    """Sous-requête : ids des documents dont l'enrichissement a échoué au moins ECHECS_ENRICH_MAX fois."""
    return (
        select(Job.document_id)
        .where(Job.type.in_(TYPES_ENRICH), Job.statut == "failed", Job.document_id.isnot(None))
        .group_by(Job.document_id)
        .having(func.count() >= ECHECS_ENRICH_MAX)
    )


def _a_reenrichir():
    """Docs avec texte, non catalogués, SANS catégorie (jamais enrichis ou enrichis à vide)."""
    return (
        _select_leger()
        .outerjoin(MetadonneeIA, MetadonneeIA.document_id == Document.id)
        .where(_AVEC_TEXTE)
        .where(Document.statut != "catalogued")
        .where(Document.doublon_de.is_(None))      # une copie suit son original : pas de 2ᵉ analyse
        .where(MetadonneeIA.categorie.is_(None))   # pas de méta OU méta vide (sans catégorie)
        .where(~sources_partages.ia_coupee(Document.chemin))  # partage « sans IA » / « catalogue »
    )


@router.post("/documents/reenrich-batch")
async def relancer_enrichissement_lot(
    limit: int = Query(default=2000, ge=1, le=10000, description="Plafond de documents traités"),
    inclure_echecs: bool = Query(default=False, description="Relancer AUSSI les docs en échec répété"),
    db: AsyncSession = Depends(get_db),
):
    """
    Relance l'enrichissement IA (résumé, catégorie, tags) en **lot** sur tous les documents
    **avec texte mais sans métadonnées exploitables** — c.-à-d. **sans catégorie** (jamais enrichis,
    OU enrichis à vide, ex. par un modèle supprimé comme mistral). Un job `ia_enrich` durable par doc.
    Exclut les médias catalogués (pas de texte), les docs déjà en file d'attente et — sauf
    `inclure_echecs` — ceux déjà en échec `ECHECS_ENRICH_MAX` fois.
    """
    from services import job_worker

    reportes_liberes = await _liberer_reportes(db, TYPES_IA_ACTIFS)
    deja_en_file = select(Job.document_id).where(
        Job.type.in_(TYPES_IA_ACTIFS),
        Job.statut.in_(("pending", "running")),
        Job.document_id.isnot(None),
    )
    stmt = _a_reenrichir().where(~Document.id.in_(deja_en_file))
    if not inclure_echecs:
        stmt = stmt.where(~Document.id.in_(_en_echec_repete()))
        # Journalise ceux qu'on écarte, avec nom + chemin : l'utilisateur voit « dont N en échec
        # répété » dans l'UI, le journal lui dit LESQUELS, sans croiser des ids dans la base.
        ecartes = (await db.execute(
            _a_reenrichir().where(Document.id.in_(_en_echec_repete()))
            .order_by(Document.chemin).limit(_ECARTES_DETAILLES + 1)
        )).scalars().all()
        if ecartes:
            total = len(ecartes) if len(ecartes) <= _ECARTES_DETAILLES else (await db.execute(
                _compte(_a_reenrichir().where(Document.id.in_(_en_echec_repete())))
            )).scalar()
            log.warning("Documents en échec répété écartés de « Relancer l'IA »",
                        nb=total, seuil=ECHECS_ENRICH_MAX,
                        documents=[{"nom": d.nom, "chemin": d.chemin, "id": str(d.id)}
                                   for d in ecartes[:_ECARTES_DETAILLES]],
                        tronque=total > _ECARTES_DETAILLES)
    docs = (await db.execute(stmt.limit(limit))).scalars().all()
    for doc in docs:
        await job_worker.enqueue(db, "ia_enrich", {"document_id": str(doc.id), "embed": False},
                                 document_id=doc.id)
    await db.commit()
    enqueued = len(docs)
    log.info("Ré-enrichissement en lot mis en file", enqueued=enqueued, inclure_echecs=inclure_echecs)
    return {"enqueued": enqueued, "reportes_liberes": reportes_liberes,
            "message": f"{enqueued} document(s) remis en analyse IA (tâches durables)"}


def _a_vectoriser():
    """Originaux AVEC texte, SANS aucun embedding et sans `ia_embed` actif. Un `ia_embed` en échec
    laisse un document `enriched` sans vecteurs (invisible à la recherche sémantique) : rien d'autre
    ne le rattrape. Une copie suit son original ; un média catalogué n'a pas de texte."""
    sans_vecteurs = ~select(Embedding.id).where(Embedding.document_id == Document.id).exists()
    en_file = select(Job.document_id).where(
        Job.type == "ia_embed", Job.statut.in_(("pending", "running")), Job.document_id.isnot(None))
    return (
        _select_leger()
        .where(_AVEC_TEXTE)
        .where(Document.statut != "catalogued")
        .where(Document.doublon_de.is_(None))
        .where(sans_vecteurs)
        .where(~Document.id.in_(en_file))
        .where(~sources_partages.ia_coupee(Document.chemin))  # partage « sans IA » / « catalogue »
    )


@router.post("/documents/embed-batch")
async def relancer_embeddings_lot(
    limit: int = Query(default=2000, ge=1, le=10000, description="Plafond de documents traités"),
    db: AsyncSession = Depends(get_db),
):
    """
    Remet en file l'étape « embeddings » (`ia_embed`) des originaux qui ont du texte mais aucun
    vecteur — typiquement après un `ia_embed` en échec. Un job durable par document ; exclut les
    documents déjà en file et les copies.
    """
    from services import job_worker

    reportes_liberes = await _liberer_reportes(db, ("ia_embed",))
    docs = (await db.execute(_a_vectoriser().order_by(Document.chemin).limit(limit))).scalars().all()
    for doc in docs:
        await job_worker.enqueue(db, "ia_embed", {"document_id": str(doc.id), "cible": doc.nom},
                                 document_id=doc.id)
    await db.commit()
    log.info("Embeddings manquants mis en file", enqueued=len(docs))
    return {"enqueued": len(docs), "reportes_liberes": reportes_liberes,
            "message": f"{len(docs)} document(s) remis en indexation sémantique (tâches durables)"}


def _texte_dormant():
    """Documents SANS texte dont les métadonnées Tika contiennent pourtant le contenu extrait."""
    from services.extraction import CLES_CONTENU_TIKA
    return _select_leger().where(
        _SANS_TEXTE,
        or_(*(Document.tika_metadata[cle].as_string().isnot(None) for cle in CLES_CONTENU_TIKA)),
    )


@router.get("/documents/maintenance/texte-dormant")
async def compter_texte_dormant(db: AsyncSession = Depends(get_db)):
    """Combien de documents ont du texte extrait par Tika mais jamais repris par le pipeline."""
    total = (await db.execute(_compte(_texte_dormant()))).scalar()
    return {"a_reprendre": int(total or 0)}


@router.post("/documents/maintenance/reprise-texte")
async def reprendre_texte_dormant(
    limit: int = Query(default=2000, ge=1, le=10000, description="Plafond de documents traités"),
    db: AsyncSession = Depends(get_db),
):
    """
    Rattrapage Tika 4 : remet en traitement les documents restés sans texte alors que Tika
    l'avait extrait (rangé sous une clé non lue). Un job `reprise_texte` durable par document :
    texte repris des métadonnées, puis IA et embeddings — ni NAS ni Tika sollicités.
    """
    from services import job_worker

    deja_en_file = select(Job.document_id).where(
        Job.type == "reprise_texte",
        Job.statut.in_(("pending", "running")),
        Job.document_id.isnot(None),
    )
    docs = (await db.execute(
        _texte_dormant().where(~Document.id.in_(deja_en_file)).order_by(Document.chemin).limit(limit)
    )).scalars().all()
    for doc in docs:
        await job_worker.enqueue(db, "reprise_texte", {"document_id": str(doc.id), "cible": doc.nom},
                                 document_id=doc.id)
    await db.commit()
    log.info("Reprise du texte dormant mise en file", enqueued=len(docs))
    return {"enqueued": len(docs),
            "message": f"{len(docs)} document(s) repris : texte récupéré, puis analyse IA (tâches durables)"}


@router.post("/documents/{document_id}/analyze")
async def analyser_contenu(document_id: str, db: AsyncSession = Depends(get_db)):
    """
    Analyse le **contenu** d'un document (média catalogué ou doc au texte vide), **local ou
    SMB**, en **tâche durable** : fetch temporaire si distant, **mise à jour du doc existant**
    (zéro doublon), tmp supprimé. Renvoie un `job_id` à suivre via `GET /api/jobs/{id}`.
    """
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de document invalide")
    doc = (await db.execute(select(Document).where(Document.id == doc_uuid))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document non trouvé")

    # Garde anti-double-clic : analyse déjà en attente/cours pour ce doc → pas de relance.
    encours = (await db.execute(
        select(Job).where(
            Job.type.in_(TYPES_IA_ACTIFS),
            Job.document_id == doc.id,
            Job.statut.in_(("pending", "running")),
        )
    )).scalars().first()
    if encours:
        # Un job reporté (reprise différée) ne doit pas bloquer la relance : il repart tout de suite.
        liberes = await _liberer_reportes(db, TYPES_IA_ACTIFS, doc.id)
        reponse = {"job_id": str(encours.id), "statut": encours.statut, "deja": True}
        if liberes:
            reponse["reprise_immediate"] = True
        return reponse

    from services import job_worker
    job_id = await job_worker.enqueue(db, "ia_contenu", {"document_id": document_id}, document_id=doc.id)
    await db.commit()
    log.info("Analyse contenu mise en file (job durable)", doc_id=document_id, job_id=job_id)
    return {"job_id": job_id, "statut": "pending", "deja": False}


def _scope_filter(scope: str):
    """Filtre SQL des candidats à l'analyse de contenu selon le scope."""
    from services.extraction import _IMAGE_EXTS
    vide = _SANS_TEXTE
    if scope == "images":
        # IMAGES cataloguées uniquement (décrites par l'IA vision) — évite de rapatrier vidéos/audio
        # (téléchargés pour rien, risque disque) que `media` inclurait.
        return (Document.statut == "catalogued") & Document.extension.in_(sorted(_IMAGE_EXTS))
    if scope == "media":
        return Document.statut == "catalogued"
    if scope == "erreurs":
        # Uniquement ce qui a ÉCHOUÉ (Tika muet, fichier illisible…) — pour rejouer une panne
        # corrigée sans rapatrier les milliers de documents légitimement sans texte.
        return (Document.statut == "error") & vide
    if scope == "empty":
        return (Document.statut.in_(("extracted", "error"))) & vide
    if scope == "enriched_empty":
        # Docs marqués « enriched » mais au texte VIDE (ex. scans jamais OCR-isés, enrichis à
        # vide avant l'OCR) — jamais repris par les autres scopes. À re-analyser.
        return (Document.statut == "enriched") & vide
    # all : médias catalogués + tout doc SANS texte (extracted / error / enriched-à-vide)
    return (Document.statut == "catalogued") | (Document.statut.in_(("extracted", "error", "enriched")) & vide)


@router.post("/documents/analyze-batch")
async def analyser_contenu_lot(
    scope: str = Query(default="empty", pattern="^(media|images|empty|erreurs|enriched_empty|all)$"),
    limit: int = Query(default=1000, ge=1, le=10000),
    prefixe: str | None = Query(default=None, description="Limiter à un dossier (préfixe de chemin)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Met en file un job `ia_contenu` durable par document **sans contenu exploitable**, selon
    `scope` : `empty` (extraits/erreur au texte vide), `erreurs` (seulement ceux en erreur),
    `media` (médias catalogués), `images`
    (photos → vision), `all`. `prefixe` restreint à un **dossier** (ex. décrire les photos d'un
    seul dossier plutôt que tout le NAS).
    """
    from services import job_worker

    # Garde anti-empilement : ne pas ré-enfiler un doc qui a déjà un job `ia_contenu`/`analyze` en attente/cours
    # (sinon cliquer plusieurs fois lance des centaines de fetch NAS redondants).
    reportes_liberes = await _liberer_reportes(db, ("ia_contenu", "analyze"))
    deja_en_file = select(Job.document_id).where(
        Job.type.in_(("ia_contenu", "analyze")),
        Job.statut.in_(("pending", "running")),
        Job.document_id.isnot(None),
    )
    stmt = (
        _select_leger()
        .where(_scope_filter(scope))
        .where(~Document.id.in_(deja_en_file))
    )
    if prefixe and prefixe.strip():
        stmt = stmt.where(Document.chemin.like(_motif_like(prefixe.strip().rstrip("/") + "/"), escape="\\"))
    stmt = stmt.limit(limit)
    try:
        docs = (await db.execute(stmt)).scalars().all()
        for doc in docs:
            await job_worker.enqueue(db, "ia_contenu", {"document_id": str(doc.id)}, document_id=doc.id)
        await db.commit()
    except Exception as e:  # noqa: BLE001
        # Avant, l'endpoint ne loguait QU'en cas de succès → « erreur affichée mais rien dans les
        # logs ». On trace désormais la cause exacte (type + message) avec le contexte.
        log.error("Analyse en lot échouée", scope=scope, type_err=type(e).__name__, erreur=str(e))
        raise HTTPException(status_code=500, detail=f"Analyse en lot impossible : {type(e).__name__}: {e}")
    enqueued = len(docs)
    log.info("Analyse contenu en lot mise en file", scope=scope, enqueued=enqueued)
    msg = (f"{enqueued} document(s) mis en analyse de contenu" if enqueued
           else "Aucun nouveau document à analyser (déjà en file d'attente)")
    return {"enqueued": enqueued, "reportes_liberes": reportes_liberes, "message": msg}


@router.get("/documents/images/count")
async def compter_images_dossier(
    prefixe: str | None = Query(default=None, description="Préfixe de chemin (dossier)"),
    db: AsyncSession = Depends(get_db),
):
    """Nombre d'**images cataloguées** (à décrire) sous un dossier — pour cibler la vision par dossier."""
    from services.extraction import _IMAGE_EXTS
    cond = (Document.statut == "catalogued") & Document.extension.in_(sorted(_IMAGE_EXTS))
    if prefixe and prefixe.strip():
        cond = cond & Document.chemin.like(_motif_like(prefixe.strip().rstrip("/") + "/"), escape="\\")
    n = (await db.execute(select(func.count()).select_from(Document).where(cond))).scalar() or 0
    return {"images": n, "prefixe": prefixe}


@router.get("/documents/maintenance/counts")
async def compteurs_maintenance(db: AsyncSession = Depends(get_db)):
    """Compteurs réels pour les actions de maintenance (boutons Paramètres)."""
    avec_texte = _AVEC_TEXTE
    sans_texte = _SANS_TEXTE

    async def _count(cond):
        return (await db.execute(select(func.count()).select_from(Document).where(cond))).scalar() or 0

    # reenrich = docs avec texte, non catalogués, SANS catégorie (jamais enrichis ou enrichis à vide).
    # reenrich_echecs = la part de ceux-ci en échec répété, que le lot ne relance plus d'office.
    reenrich = (await db.execute(_compte(_a_reenrichir()))).scalar() or 0
    reenrich_echecs = (await db.execute(
        _compte(_a_reenrichir().where(Document.id.in_(_en_echec_repete()))))).scalar() or 0

    sans_embeddings = (await db.execute(_compte(_a_vectoriser()))).scalar() or 0

    from services.extraction import _IMAGE_EXTS

    # Jobs ACTIFS (en file + en cours) par type → indicateur d'avancement en direct côté UI.
    actifs = Job.statut.in_(("pending", "running"))

    async def _count_jobs(cond):
        return (await db.execute(select(func.count()).select_from(Job).where(actifs, cond))).scalar() or 0

    imgs = Document.extension.in_(sorted(_IMAGE_EXTS))
    return {
        "reenrich": reenrich,
        "reenrich_echecs": reenrich_echecs,
        "sans_embeddings": sans_embeddings,   # originaux avec texte mais sans vecteurs (cf. embed-batch)
        "sans_texte": await _count((Document.statut.in_(("extracted", "error", "enriched"))) & sans_texte),
        "medias": await _count(Document.statut == "catalogued"),
        "images": await _count((Document.statut == "catalogued") & imgs),
        # Univers TOTAL de chaque action → l'UI affiche « Total · Traité · Restant » (traité = total − restant).
        "docs_total": await _count(Document.id.isnot(None)),
        "enrich_total": await _count(avec_texte & (Document.statut != "catalogued")),  # docs enrichissables
        "images_total": await _count(imgs),                                            # toutes les images
        # Files d'attente réelles (bornées par COUNT, pas par la pagination /jobs).
        "jobs_enrich": await _count_jobs(Job.type.in_(TYPES_ENRICH)),
        "jobs_analyze": await _count_jobs(Job.type.in_(("ia_contenu", "analyze"))),
    }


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


# Priorité de conservation par statut (plus grand = meilleur)
_STATUT_PRIO = {"enriched": 3, "extracted": 2, "pending": 1, "error": 0}


def _meilleur(docs: list[Document]) -> Document:
    """Retourne le document à conserver parmi un groupe de doublons."""
    return max(
        docs,
        key=lambda d: (_STATUT_PRIO.get(d.statut, 0), d.created_at or 0),
    )


async def _calcul_purge(db: AsyncSession) -> tuple[dict, list[dict]]:
    """
    Calcule (SANS rien supprimer) les doublons de l'index et le document à conserver par
    groupe : même hash SHA256 (contenu identique) ou même chemin absolu (re-scan). Retourne
    (`a_supprimer` = {id: Document}, `groupes` = détail par groupe). Base commune au dry-run
    (« Tester la présence ») et à la purge réelle → les deux voient exactement le même plan.
    """
    a_supprimer: dict = {}
    groupes: list[dict] = []

    async def _traiter(cle_type: str, valeurs: list, colonne):
        # Une requête PAR LOT de valeurs, sans le texte extrait ni les métadonnées Tika (seuls
        # nom, chemin, statut servent). Avant (audit du 28/09/2026, M7) : une requête par groupe
        # de doublons, chacune rapatriant le texte intégral — des centaines d'allers-retours
        # lourds après un gros import.
        from collections import defaultdict
        from sqlalchemy.orm import defer

        par_valeur: dict = defaultdict(list)
        for i in range(0, len(valeurs), 1000):
            lot = valeurs[i:i + 1000]
            for d in (await db.execute(
                select(Document).options(defer(Document.texte_extrait), defer(Document.tika_metadata))
                .where(colonne.in_(lot))
            )).scalars().all():
                par_valeur[getattr(d, colonne.key)].append(d)

        for v in valeurs:
            docs = par_valeur.get(v, [])
            if len(docs) < 2:
                continue
            garder = _meilleur(docs)
            supprimer = [d for d in docs if d.id != garder.id]
            for d in supprimer:
                a_supprimer[d.id] = d
            groupes.append({
                "type": cle_type,
                "garder": {"nom": garder.nom, "chemin": garder.chemin, "statut": garder.statut},
                "supprimer": [{"nom": d.nom, "chemin": d.chemin} for d in supprimer],
            })

    hashes_dup = (await db.execute(
        select(Document.hash_sha256).group_by(Document.hash_sha256).having(func.count() > 1)
    )).scalars().all()
    await _traiter("hash", [h for h in hashes_dup if h], Document.hash_sha256)

    chemins_dup = (await db.execute(
        select(Document.chemin).group_by(Document.chemin).having(func.count() > 1)
    )).scalars().all()
    await _traiter("chemin", [c for c in chemins_dup if c], Document.chemin)

    return a_supprimer, groupes


@router.post("/documents/purge-duplicates")
async def purge_duplicates(
    dry_run: bool = Query(default=False, description="true = simule (ne supprime rien)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Supprime les doublons de l'index (même hash SHA256 ou même chemin absolu). Conserve le
    document le mieux enrichi (enriched > extracted > pending > error), puis le plus récent.
    `dry_run=true` → **simule** et renvoie le récap (groupes, nb, volume) SANS rien supprimer.
    """
    a_supprimer, groupes = await _calcul_purge(db)
    nb = len(a_supprimer)
    octets = sum((d.taille_octets or 0) for d in a_supprimer.values())

    if dry_run:
        return {
            "dry_run": True,
            "nb_groupes": len(groupes),
            "nb_a_supprimer": nb,
            "octets_recuperables": octets,
            "apercu": groupes[:25],
            "message": f"{nb} doublon(s) dans {len(groupes)} groupe(s) seraient supprimé(s)"
                       if nb else "Aucun doublon détecté",
        }

    for d in a_supprimer.values():
        await db.delete(d)
    await db.flush()
    log.info("Purge doublons terminée", nb_supprimes=nb)
    return {"dry_run": False, "supprimes": nb, "message": f"{nb} doublon(s) supprimé(s)"}
