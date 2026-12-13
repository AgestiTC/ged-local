"""
Les notes en base et leur fiche dans la GED.

Une note lue devient UN document PDF (`source = 'remarkable'`), avec la transcription comme texte : la
recherche, l'enrichissement et les questions à l'IA marchent comme pour tout document. « Ranger » passe
par la boîte à scans (nom, dossier et tags proposés, validés par l'utilisateur), seul exécutant.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from logger import get_logger
from models.document import Document
from models.embedding import Embedding
from models.remarkable import RemarkableNote, RemarkablePage
from models.scan import Scan
from services.remarkable import rendu, traits
from services.remarkable.xochitl import NoteCatalogue

log = get_logger(__name__)
SOURCE = "remarkable"
TRAITS_SEULS, IMPRIME = "traits.pdf", "imprime.json"   # PDF annoté : les annotations, et le texte d'origine
TEXTE_IMPRIME_MIN = 20   # en dessous, la page d'un PDF est une image : c'est la vision qui la lit


def dossier_note(note_id) -> Path:
    return Path(get_settings().storage_uploads) / "remarkable" / str(uuid.UUID(str(note_id)))


def chemin_rendu(note_id) -> Path:
    return dossier_note(note_id) / "rendu.pdf"


async def pages_de(db: AsyncSession, note_id) -> list[RemarkablePage]:
    return list((await db.execute(select(RemarkablePage).where(RemarkablePage.note_id == note_id)
                                  .order_by(RemarkablePage.numero))).scalars())


async def recenser(db: AsyncSession, catalogue: list[NoteCatalogue], origine: str = "tablette") -> list[RemarkableNote]:
    """Met la liste des notes à jour ; rend celles à copier (nouvelles ou changées, et suivies). Une note
    disparue de la tablette reste ici : on ne perd jamais une note parce qu'elle a été effacée là-bas."""
    connues = {n.uuid_tablette: n for n in (await db.execute(select(RemarkableNote))).scalars()}
    a_copier, vues = [], set()
    for c in catalogue:
        vues.add(c.uuid)
        note = connues.get(c.uuid)
        if c.type == "epub" and note is None:
            continue   # un livre : sa mise en page n'est pas dans les fichiers, rien à transcrire
        if note is None:
            # Un PDF de la tablette est souvent un livre ou une notice : on attend qu'on le demande.
            note = RemarkableNote(uuid_tablette=c.uuid, origine=origine, statut="nouvelle", type=c.type,
                                  nom=c.nom, dossier=c.dossier, suivie=c.type == "notebook" or origine == "depot")
            db.add(note)
        note.nom, note.presente = c.nom, True
        if origine == "tablette":   # un dépôt à la main ne connaît pas le dossier
            note.dossier = c.dossier
        note.modifie_tablette, note.nb_pages = c.modifie, len(c.pages)
        if note.suivie and note.empreinte != c.empreinte:
            a_copier.append(note)
    if origine == "tablette":
        for uid, note in connues.items():
            if note.origine == "tablette" and uid not in vues:
                note.presente = False
    await db.flush()
    return a_copier


def _lire_et_dessiner(note_id, c: NoteCatalogue) -> list[tuple[traits.PageLue, str, str | None]]:
    """Bloquant : lit chaque page copiée et écrit `rendu.pdf`. Rend, dans l'ordre, (page lue, empreinte, texte
    connu sans IA) — None quand il y a de l'écriture à déchiffrer (ou un PDF fait d'images)."""
    base, pages = dossier_note(note_id), []
    source = base / "source.pdf"
    for p in c.pages:
        f = base / "pages" / f"{p.id}.rm"
        brut = f.read_bytes() if f.exists() else b""
        pages.append((traits.lire(brut), hashlib.sha256(brut).hexdigest()))
    fond = source if c.type == "pdf" else None
    rendu.ecrire_rendu([(lue, p.page_pdf) for (lue, _), p in zip(pages, c.pages)], chemin_rendu(note_id), fond)
    imprimes = rendu.textes_imprimes(fond, [p.page_pdf for p in c.pages]) if fond else [""] * len(pages)
    if fond:
        # L'IA confond l'imprimé et ce qu'on a écrit dessus : elle ne reçoit que les traits (`page_a_lire`).
        rendu.ecrire_rendu([(lue, None) for lue, _ in pages], base / TRAITS_SEULS)
        (base / IMPRIME).write_text(json.dumps(imprimes), encoding="utf-8")
    return [(lue, empreinte, None if lue.traits or (imprime is not None and fond and len(imprime) < TEXTE_IMPRIME_MIN)
             else (imprime or lue.texte)) for (lue, empreinte), imprime in zip(pages, imprimes)]


def page_a_lire(note_id, numero: int) -> tuple[bytes | None, str]:
    """Bloquant : (image à donner à l'IA, texte imprimé de la page). Sur un PDF annoté qui porte déjà son texte,
    l'image ne montre que les annotations ; sur un PDF scanné, toute la page."""
    base, imprime = dossier_note(note_id), ""
    if (base / IMPRIME).exists():
        textes = json.loads((base / IMPRIME).read_text(encoding="utf-8"))
        imprime = (textes[numero - 1] or "") if numero <= len(textes) else ""
    if len(imprime) >= TEXTE_IMPRIME_MIN:
        return rendu.image_page(base / TRAITS_SEULS, numero), imprime
    return rendu.image_page(chemin_rendu(note_id), numero), ""


async def enregistrer_pages(db: AsyncSession, note: RemarkableNote, c: NoteCatalogue) -> int:
    """Dessine la note et met ses pages à jour. Rend le nombre de pages que l'IA doit lire.

    Une page dont les traits n'ont pas bougé garde sa transcription ET sa correction. Une page changée est
    à relire ; sa correction passe dans `texte_precedent`, où l'utilisateur peut la reprendre."""
    lues = await asyncio.to_thread(_lire_et_dessiner, note.id, c)
    anciennes = {p.page_tablette: p for p in await pages_de(db, note.id)}
    a_lire = 0
    for numero, (pc, (lue, empreinte, connu)) in enumerate(zip(c.pages, lues), 1):
        p = anciennes.pop(pc.id, None)
        if p is None:
            p = RemarkablePage(note_id=note.id, page_tablette=pc.id, numero=numero)
            db.add(p)
        p.numero = numero
        if p.empreinte != empreinte:
            if p.texte_corrige is not None:
                p.texte_precedent = p.texte_corrige
            p.texte_corrige = p.modele = None
            p.oublier_relecture()
            p.empreinte, p.texte_tape = empreinte, lue.texte or None
            p.vide = lue.vide and connu == ""
            # Sans trait à déchiffrer, pas d'IA : le texte tapé (ou imprimé) est déjà exact.
            p.texte_brut = connu
        a_lire += p.texte_brut is None
    for p in anciennes.values():
        await db.delete(p)
    note.empreinte, note.nb_pages, note.erreur = c.empreinte, len(c.pages), None
    note.statut = "rendue" if a_lire else "transcrite"
    await db.flush()
    return a_lire


def texte_complet(pages: list[RemarkablePage]) -> str:
    from services.extraction import TEXTE_MAX
    return "\n\n".join(t for p in pages if (t := p.texte.replace("\x00", "").strip()))[:TEXTE_MAX]


async def publier(db: AsyncSession, note: RemarkableNote) -> Document:
    """Crée ou met à jour la fiche GED de la note (PDF + texte). Le commit reste à l'appelant.

    Si le document a déjà été rangé ailleurs, son fichier n'est PAS touché : une correction met à jour le
    texte de la fiche ; une note qui a changé sur la tablette donne un nouveau document."""
    from services.extraction import ExtractionService
    from services.scan_service import nom_sur

    pages = await pages_de(db, note.id)
    texte = texte_complet(pages)
    etat = hashlib.sha256("|".join(p.empreinte or "" for p in pages).encode()).hexdigest()
    doc = await db.get(Document, note.document_id) if note.document_id else None
    ancien_etat = ((doc.tika_metadata or {}).get("remarkable") or {}).get("etat") if doc else None
    range_ailleurs = doc is not None and not doc.chemin.replace("\\", "/").startswith(
        dossier_note(note.id).resolve().as_posix() + "/")
    if range_ailleurs and ancien_etat != etat:
        doc = None   # la version rangée reste telle quelle
        range_ailleurs = False

    service = ExtractionService(None, None, None)
    version = None
    if not range_ailleurs:
        chemin = (Path(doc.chemin) if doc is not None
                  else (dossier_note(note.id) / "document" / f"{nom_sur(note.nom)[:120]}.pdf").resolve())
        await asyncio.to_thread(rendu.ecrire_document, chemin_rendu(note.id), [p.texte for p in pages], chemin, note.nom)
        empreinte = await asyncio.to_thread(lambda: hashlib.sha256(chemin.read_bytes()).hexdigest())
        if doc is None:
            existant = (await db.execute(select(Document).where(Document.chemin == str(chemin)))).scalars().first()
            doc = existant or Document(id=uuid.uuid4(), chemin=str(chemin), nom=chemin.name, extension="pdf",
                                       type_mime="application/pdf", hash_sha256=empreinte, source=SOURCE)
            if existant is None:
                db.add(doc)
                await db.flush()
        elif ancien_etat != etat and (doc.texte_extrait or "").strip():
            doc, version = await service._update_version(doc, empreinte, chemin, db, mtime_fichier=note.modifie_tablette)
        doc.hash_sha256, doc.taille_octets = empreinte, chemin.stat().st_size
    change = (doc.texte_extrait or "") != texte
    doc.texte_extrait = texte
    doc.tika_metadata = {"remarkable": {"note_id": str(note.id), "dossier": note.dossier, "etat": etat}}
    doc.date_modification_fichier = note.modifie_tablette or doc.date_modification_fichier
    doc.date_derniere_extraction = datetime.now(timezone.utc)
    doc.erreur = None
    if change or version is not None:
        doc.statut = "extracted"
        await db.execute(delete(Embedding).where(Embedding.document_id == doc.id))
    note.document_id, note.corrigee_le = doc.id, None
    await db.flush()
    if texte and (change or version is not None):
        params = {"document_id": str(doc.id), "embed": True, "cible": doc.nom}
        if version is not None:
            params["version_id"] = str(version.id)
        await service._mettre_ia_en_file(db, str(doc.id), params)
    return doc


async def preparer_rangement(db: AsyncSession, note: RemarkableNote, utilisateur_id=None) -> Scan:
    """Met la note dans la boîte à scans : c'est là que l'IA propose nom, dossier et tags, et que
    l'utilisateur valide. Rien n'est déplacé ici. Une note déjà rangée peut l'être de nouveau, ailleurs."""
    doc = await publier(db, note)
    scan = (await db.execute(select(Scan).where(Scan.document_id == doc.id, Scan.statut != "range")
                             .limit(1))).scalars().first()
    if scan is None:
        scan = Scan(document_id=doc.id, statut="indexe", origine=SOURCE, nb_pages=note.nb_pages, utilisateur_id=utilisateur_id)
        db.add(scan)
        await db.flush()
    return scan


def effacer_copie(note_id) -> None:
    """Retire les fichiers copiés d'une note (jamais ceux de la tablette)."""
    shutil.rmtree(dossier_note(note_id), ignore_errors=True)
