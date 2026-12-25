"""
Service Présentations — génère un diaporama (slides JSON) par IA + export PPTX
=============================================================================
À partir d'un groupe de documents (résumés / extraits), l'IA locale structure une
présentation en diapositives. La même structure « slides » alimente la visionneuse
(reveal.js) et l'export **PPTX** (python-pptx).

Illustrations (25/12/2026) : chaque diapo peut porter `document_id`, un des documents
sources ; son image = 1re page du PDF (PyMuPDF) ou la photo elle-même (Pillow), rendue en
PNG et mise en cache sous `storage_presentations/<présentation>/<document>.png`.
"""

from services.ollama_service import avec_usage  # usage IA déclaré (prompts A3b)
import asyncio
import io
import json
import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from logger import get_logger
from models.document import Document
from models.metadata import MetadonneeIA
from services.ollama_service import OllamaService
from utils.json_ia import lire_objet

log = get_logger(__name__)
settings = get_settings()

EXTENSIONS_IMAGES = {"jpg", "jpeg", "png", "gif", "bmp", "tif", "tiff", "webp"}
ILLUSTRATION_LARGEUR_MAX = 1600   # px : net sur un écran, léger dans le PPTX

# Prompt : registre `services/prompts.py`, clé « presentation.slides » (prompts A3c).


def illustrable(extension: str | None) -> bool:
    """Un document dont on sait tirer une image : PDF (1re page) ou photo."""
    ext = (extension or "").lower().lstrip(".")
    return ext == "pdf" or ext in EXTENSIONS_IMAGES


@avec_usage("rapport")
async def generer_slides(document_ids: list[str], db: AsyncSession, consigne: str | None = None,
                         model: str | None = None) -> dict:
    """Construit la structure de présentation via l'IA. Retourne {titre, theme, slides}."""
    import uuid as _uuid
    ids = [_uuid.UUID(i) for i in document_ids]
    rows = (await db.execute(
        select(Document, MetadonneeIA)
        .outerjoin(MetadonneeIA, MetadonneeIA.document_id == Document.id)
        .where(Document.id.in_(ids))
    )).all()

    if not rows:
        raise ValueError("Aucun document trouvé pour la présentation")

    # Contexte : titre + résumé (ou extrait tronqué) de chaque document, NUMÉROTÉ : l'IA désigne
    # par ce numéro (« source ») le document qui illustre chaque diapo.
    blocs, ordre = [], []
    for i, (doc, meta) in enumerate(rows, 1):
        resume = (meta.resume if meta and meta.resume else (doc.texte_extrait or ""))[:1500]
        blocs.append(f"--- Document {i} : {doc.nom} ---\n{resume}")
        ordre.append(str(doc.id))
    contexte = "\n\n".join(blocs)[:14000]

    consigne_txt = f"\n\nConsigne de l'utilisateur : {consigne}" if consigne else ""
    from services import prompts
    prompt = prompts.rendre_cadre("presentation.slides", consigne=consigne_txt, contexte=contexte)   # registre (A3c)

    ollama = OllamaService()
    from services import runtime_config
    used = model or runtime_config.model_for("rapport")
    reponse = await ollama.generate(prompt, model=used, format="json")
    data = lire_objet(reponse)
    if data is None:
        raise json.JSONDecodeError("Aucun objet JSON dans la réponse", reponse, 0)

    slides = normaliser_slides(data.get("slides") or [], documents=ordre)
    if not slides:
        raise ValueError("L'IA n'a pas produit de diapositives")

    return {
        "titre": str(data.get("titre", "Présentation")).strip() or "Présentation",
        "theme": (str(data.get("theme")).strip() if data.get("theme") else None),
        "slides": slides,
        "modele_utilise": used,
    }


def _document_illustrant(s: dict, documents: list[str] | None) -> str | None:
    """
    Le document qui illustre une diapo : `document_id` explicite (éditeur), ou « source » = numéro
    du document à partir de 1 (IA). Avec une liste `documents`, tout ce qui n'en fait pas partie
    est ignoré : jamais d'image d'un document étranger à la présentation.
    """
    ident = s.get("document_id")
    if isinstance(ident, str) and ident and (documents is None or ident in documents):
        return ident
    if not documents:
        return None
    try:
        numero = int(str(s.get("source")).strip())
    except (TypeError, ValueError):
        return None
    return documents[numero - 1] if 1 <= numero <= len(documents) else None


def normaliser_slides(brut: list, documents: list[str] | None = None) -> list[dict]:
    """
    Nettoie une liste de diapos, qu'elle vienne de l'IA ou d'une saisie dans la visionneuse :
    titre sans espaces superflus (sinon « Diapositive N »), points vides retirés, entrées qui ne
    sont pas des objets ignorées. Même forme en sortie : [{titre, points[], document_id}].
    """
    slides: list[dict] = []
    for s in brut:
        if not isinstance(s, dict):
            continue
        points = [str(p).strip() for p in (s.get("points") or []) if str(p).strip()]
        slides.append({"titre": str(s.get("titre") or "").strip() or f"Diapositive {len(slides) + 1}",
                       "points": points,
                       "document_id": _document_illustrant(s, documents)})
    return slides


# ─── Illustrations ────────────────────────────────────────────────────────────

def chemin_illustration(presentation_id, document_id) -> Path:
    return Path(settings.storage_presentations) / str(presentation_id) / f"{document_id}.png"


def rendre_illustration(chemin: str, extension: str | None) -> bytes:
    """PNG de la 1re page d'un PDF, ou de la photo réduite (orientation EXIF respectée). ValueError sinon."""
    ext = (extension or "").lower().lstrip(".")
    if ext == "pdf":
        import fitz  # pymupdf — déjà dans les dépendances (OCR)
        with fitz.open(chemin) as pdf:
            if pdf.page_count == 0:
                raise ValueError("PDF sans page")
            page = pdf[0]
            zoom = min(2.0, ILLUSTRATION_LARGEUR_MAX / max(page.rect.width, 1))
            return page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")
    if ext in EXTENSIONS_IMAGES:
        from PIL import Image, ImageOps
        with Image.open(chemin) as img:
            image = ImageOps.exif_transpose(img).convert("RGB")
            image.thumbnail((ILLUSTRATION_LARGEUR_MAX, ILLUSTRATION_LARGEUR_MAX))
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            return buf.getvalue()
    raise ValueError(f"Format non illustrable : {extension or 'inconnu'} (PDF ou photo seulement)")


async def illustration(presentation_id, doc: Document, db: AsyncSession) -> bytes:
    """
    PNG d'un document de la présentation, rendu au 1er appel puis lu dans le cache. Le fichier est
    résolu comme pour l'aperçu (local ou SMB téléchargé à la volée). Lève FileNotFoundError si le
    fichier manque, ValueError si le format ne se rend pas.
    """
    cache = chemin_illustration(presentation_id, doc.id)
    if cache.exists():
        return cache.read_bytes()
    from services.file_access import resolve_to_local
    local, temporaire = await resolve_to_local(doc, db)
    try:
        png = await asyncio.to_thread(rendre_illustration, local, doc.extension)
    finally:
        if temporaire:
            try:
                os.unlink(local)
            except OSError:
                pass
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(png)
    return png


# ─── Export PPTX ──────────────────────────────────────────────────────────────

def _placer_illustration(prs, slide, corps, png: bytes) -> None:
    """Texte sur la moitié gauche, image sur la moitié droite, ajustée dans sa boîte à proportions gardées."""
    from PIL import Image
    marge = prs.slide_width // 40
    corps.width = prs.slide_width // 2 - corps.left
    boite_g, boite_h = prs.slide_width // 2 + marge, corps.top
    boite_l, boite_hauteur = prs.slide_width // 2 - 2 * marge, corps.height
    with Image.open(io.BytesIO(png)) as img:
        largeur, hauteur = img.size
    echelle = min(boite_l / largeur, boite_hauteur / hauteur)
    larg, haut = int(largeur * echelle), int(hauteur * echelle)
    slide.shapes.add_picture(io.BytesIO(png), boite_g + (boite_l - larg) // 2, boite_h + (boite_hauteur - haut) // 2,
                             width=larg, height=haut)


def slides_to_pptx(titre: str, slides: list[dict], images: dict[str, bytes] | None = None) -> bytes:
    """Construit un fichier PPTX à partir de la structure de slides ; `images` = PNG par document_id."""
    from pptx import Presentation as Pptx
    from pptx.util import Pt

    prs = Pptx()

    # Diapo de titre
    titre_layout = prs.slide_layouts[0]
    s0 = prs.slides.add_slide(titre_layout)
    s0.shapes.title.text = titre
    if len(s0.placeholders) > 1:
        s0.placeholders[1].text = "Généré par Matothèque — IA locale"

    # Diapos contenu (titre + puces, image à droite quand la diapo en a une)
    contenu_layout = prs.slide_layouts[1]
    for sl in slides:
        s = prs.slides.add_slide(contenu_layout)
        s.shapes.title.text = sl.get("titre", "")
        corps = s.placeholders[1]
        png = (images or {}).get(sl.get("document_id") or "")
        if png:
            _placer_illustration(prs, s, corps, png)
        body = corps.text_frame
        body.clear()
        points = sl.get("points") or []
        for i, p in enumerate(points):
            para = body.paragraphs[0] if i == 0 else body.add_paragraph()
            para.text = p
            para.font.size = Pt(18)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
