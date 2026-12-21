"""
Un enregistrement PLAUD = UN document de la GED.

Le document est un PDF lisible (résumé, points clés, actions, transcription), avec le même texte dans la fiche : la recherche
et les questions à l'IA marchent comme pour tout document. Le son n'est jamais copié, il reste dans OpenPlaud.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import io
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from models.document import Document
from models.embedding import Embedding
from models.plaud import SOURCE, PlaudAction, PlaudEnregistrement
from services.plaud import locuteurs

PARAGRAPHE_MAX = 900
FUSEAU = "Europe/Paris"
ORIGINES = {"openplaud": "OpenPlaud", "plaud": "Plaud", "voxtral": "Voxtral (IA locale)", "geco": "IA GECO"}
_TRANSCRIPTION = "\n\n## Transcription\n\n"
_STYLE = ("body{font-family:sans-serif;font-size:10.5pt;line-height:1.45}h1{font-size:17pt}h2{font-size:13pt;margin-top:14pt}"
          "p{margin:0 0 7pt 0}")


def propre(v: object, maxi: int | None = None) -> str:
    """Texte venu de la source : sans octet nul ni caractère de commande (PostgreSQL refuse le premier)."""
    t = v.replace("\r\n", "\n") if isinstance(v, str) else ""
    t = "".join(c for c in t if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cs")).strip()
    return t[:maxi] if maxi else t


def dossier(eid) -> Path:
    return Path(get_settings().storage_uploads) / "plaud" / str(uuid.UUID(str(eid)))


def a_paris(quand: datetime | None) -> datetime | None:
    """La date à Paris : une réunion de 0 h 30 n'est pas celle de la veille."""
    if quand is None:
        return None
    return (quand if quand.tzinfo else quand.replace(tzinfo=timezone.utc)).astimezone(ZoneInfo(FUSEAU))


def duree_lisible(ms: int) -> str:
    minutes, s = divmod(max(0, ms) // 1000, 60)
    h, m = divmod(minutes, 60)
    return f"{h} h {m:02d}" if h else f"{m} min" if m else f"{s} s"


async def actions_de(db: AsyncSession, eid) -> list[PlaudAction]:
    return list((await db.execute(select(PlaudAction).where(PlaudAction.enregistrement_id == eid)
                                  .order_by(PlaudAction.rang, PlaudAction.created_at))).scalars())


def nom_document(e: PlaudEnregistrement) -> str:
    from services.scan_service import nom_sur
    d, titre = a_paris(e.enregistre_le), nom_sur(re.sub(r"[/\\]", "-", e.titre))[:110].rstrip(" .")
    return f"{d:%Y-%m-%d} {titre}.pdf" if d else f"{titre}.pdf"


def contenu(e: PlaudEnregistrement, actions: list[str]) -> str:
    """Le document en Markdown, plafonné : au-delà, l'index plein texte de PostgreSQL refuse la fiche."""
    from services.extraction import TEXTE_MAX
    from services.plaud import synthese
    noms = e.locuteurs or {}
    d = a_paris(e.enregistre_le)
    infos = [f"Enregistré le {d:%d/%m/%Y à %H:%M}" if d else "", f"Durée : {duree_lisible(e.duree_ms)}",
             f"Appareil : {e.appareil}" if e.appareil else "",
             f"Transcription : {ORIGINES.get(e.origine_texte or '', 'origine inconnue')}" if e.transcription else ""]
    morceaux = [f"# {e.titre}", " · ".join(i for i in infos if i)]
    if synthese.a_jour(e):
        morceaux += synthese.en_markdown(synthese.nommee(e.synthese, noms))
    if e.resume:
        morceaux += ["## Résumé", locuteurs.nommer_prose(e.resume, noms)]
    for titre, liste in (("Points clés", e.points_cles or []), ("Actions", actions)):
        if liste:
            morceaux += [f"## {titre}", "\n".join(f"- {locuteurs.nommer_prose(x, noms)}" for x in liste)]
    return ("\n\n".join(morceaux) + (_TRANSCRIPTION + locuteurs.nommer(e.transcription, noms) if e.transcription else ""))[:TEXTE_MAX]


def paragraphes(texte: str) -> list[str]:
    """Une transcription arrive souvent d'un seul tenant : coupée aux fins de phrase, elle se lit."""
    rendu: list[str] = []
    for ligne in filter(None, (x.strip() for x in texte.split("\n"))):
        courant = ""
        for phrase in re.split(r"(?<=[.!?…])\s+", ligne):
            if courant and len(courant) + len(phrase) > PARAGRAPHE_MAX:
                rendu.append(courant)
                courant = ""
            courant = f"{courant} {phrase}".strip()
        if courant:
            rendu.append(courant)
    return rendu


def ecrire_pdf(texte: str, titre: str, sortie: Path) -> None:
    """Bloquant. La transcription est du texte brut ; seul ce qui la précède est lu comme du Markdown."""
    import fitz
    import markdown

    from services import pdf_securite

    haut, marque, bas = texte.partition(_TRANSCRIPTION)
    corps = pdf_securite.assainir_html(markdown.markdown(haut, extensions=["nl2br", "sane_lists"]))
    if marque:
        corps += "<h2>Transcription</h2>" + "".join(f"<p>{html.escape(p)}</p>" for p in paragraphes(bas))
    tampon = io.BytesIO()
    ecrivain, recit, page = fitz.DocumentWriter(tampon), fitz.Story(corps, user_css=_STYLE), fitz.paper_rect("a4")
    reste = 1
    while reste:
        cadre = ecrivain.begin_page(page)
        reste, _ = recit.place(page + (56, 56, -56, -56))
        recit.draw(cadre)
        ecrivain.end_page()
    ecrivain.close()
    sortie.parent.mkdir(parents=True, exist_ok=True)
    # Écrit à côté puis remplace : un lecteur ne voit jamais un PDF à moitié écrit.
    provisoire = sortie.with_name(sortie.name + ".tmp")
    with fitz.open(stream=tampon.getvalue(), filetype="pdf") as pdf:
        pdf.set_metadata({"title": titre, "producer": "Matothèque"})
        pdf.save(str(provisoire), garbage=3, deflate=True)
    provisoire.replace(sortie)


async def verrouiller(db: AsyncSession, eid) -> PlaudEnregistrement | None:
    """Relit la ligne sous verrou : la synchronisation, la transcription et un clic se suivent au lieu de se croiser."""
    await db.flush()
    return (await db.execute(select(PlaudEnregistrement).where(PlaudEnregistrement.id == eid)
                             .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()


async def publier(db: AsyncSession, eid, *, forcer: bool = False, sans_version: bool = False) -> Document | None:
    """Crée ou met à jour LE document de l'enregistrement. Le commit reste à l'appelant.

    - Supprimé de la GED par l'utilisateur : il ne revient pas, sauf demande explicite (`forcer`).
    - Déplacé ailleurs : son fichier n'est pas touché, seul le texte de la fiche suit.
    - `sans_version` : un nom d'interlocuteur ou une synthèse changent la présentation, pas la réunion — le PDF est
      réécrit sans nouvelle version du document."""
    from services.extraction import ExtractionService

    e = await verrouiller(db, eid)
    if e is None:
        return None
    doc = await db.get(Document, e.document_id, populate_existing=True) if e.document_id else None
    if doc is None and e.publie_le is not None and not forcer:
        return None
    texte, nom = contenu(e, [a.texte for a in await actions_de(db, e.id) if a.etat != "ecartee"]), nom_document(e)
    if doc is not None and doc.texte_extrait == texte:
        return doc
    base = dossier(e.id).resolve()
    ailleurs = doc is not None and not doc.chemin.replace("\\", "/").startswith(base.as_posix() + "/")
    service, version = ExtractionService(None, None, None), None
    if ailleurs:
        await db.execute(delete(Embedding).where(Embedding.document_id == doc.id))
    else:
        chemin = Path(doc.chemin) if doc is not None else base / "document" / nom
        await asyncio.to_thread(ecrire_pdf, texte, e.titre, chemin)
        empreinte = await asyncio.to_thread(lambda: hashlib.sha256(chemin.read_bytes()).hexdigest())
        if doc is None:
            doc = (await db.execute(select(Document).where(Document.chemin == str(chemin)))).scalars().first()
            if doc is None:
                doc = Document(id=uuid.uuid4(), chemin=str(chemin), nom=nom, extension="pdf", type_mime="application/pdf",
                               hash_sha256=empreinte, source=SOURCE)
                db.add(doc)
                await db.flush()
        elif (doc.texte_extrait or "").strip() and not sans_version:
            doc, version = await service._update_version(doc, empreinte, chemin, db, mtime_fichier=e.enregistre_le)
        doc.hash_sha256, doc.taille_octets, doc.nom = empreinte, chemin.stat().st_size, nom
    doc.texte_extrait = texte
    doc.tika_metadata = {"plaud": {"enregistrement_id": str(e.id), "duree_ms": e.duree_ms, "appareil": e.appareil}}
    doc.date_modification_fichier = e.enregistre_le or doc.date_modification_fichier
    doc.date_derniere_extraction = datetime.now(timezone.utc)
    doc.statut, doc.erreur = "extracted", None
    e.document_id, e.publie_le = doc.id, datetime.now(timezone.utc)
    await db.flush()
    params = {"document_id": str(doc.id), "embed": True, "cible": doc.nom}
    if version is not None:
        params["version_id"] = str(version.id)
    await service._mettre_ia_en_file(db, str(doc.id), params)
    return doc
