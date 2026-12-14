"""
Envoyer un document de la GED sur la tablette (docs/plan-remarkable.md, étape 8)
================================================================================
Tâche `remarkable_envoi`, créée seulement par un clic CONFIRMÉ sur une fiche : jamais par un planificateur.

- On AJOUTE un document neuf (PDF ou EPUB) ; rien n'est remplacé ni supprimé sur la tablette.
- L'identifiant est tiré du contenu : le même fichier envoyé deux fois (ou une tâche rejouée) est reconnu et
  laissé tel quel, avec les annotations qu'il porte peut-être déjà.
- La clé de la tablette doit être connue : un document ne part pas vers un appareil jamais vu.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from database import AsyncSessionLocal
from logger import get_logger
from models.document import Document
from models.remarkable import RemarkableAppareil
from services import classement_echecs, crypto, file_access
from services.job_worker import JobContext, register
from services.remarkable import tablette, taches

log = get_logger(__name__)

TYPE = "remarkable_envoi"
GENRES = ("pdf", "epub")
ENVOI_MAX = 100 * 1024 * 1024   # la limite de reMarkable pour ses propres imports
COPIES_MAX = 20


class EnvoiRefuse(ValueError):
    """Document qu'on ne peut pas envoyer : cause lisible."""


def genre_de(doc: Document) -> str | None:
    ext = (doc.extension or "").lower().lstrip(".")
    return ext if ext in GENRES else None


def identifiant(sha256: str, essai: int = 0) -> str:
    """L'identifiant du document sur la tablette, toujours le même pour un même contenu."""
    return str(uuid.UUID(bytes=hashlib.sha256(f"matotheque:{sha256}:{essai}".encode()).digest()[:16], version=4))


def nom_visible(nom: str) -> str:
    propre = re.sub(r"[\x00-\x1f\x7f]+", " ", nom or "")
    return (re.sub(r"\.(?:pdf|epub)$", "", propre, flags=re.IGNORECASE).strip() or "Document")[:200]


def fiche_tablette(nom: str, genre: str, quand: datetime) -> tuple[bytes, bytes]:
    """(`.metadata`, `.content`) d'un document neuf, à la racine de la tablette. La tablette complète le reste
    (pages, mise en page) à la première ouverture."""
    ms = str(int(quand.timestamp() * 1000))
    meta = {"createdTime": ms, "deleted": False, "lastModified": ms, "lastOpened": "0", "lastOpenedPage": 0,
            "metadatamodified": False, "modified": False, "new": True, "parent": "", "pinned": False,
            "synced": False, "type": "DocumentType", "version": 0, "visibleName": nom_visible(nom)}
    return json.dumps(meta, ensure_ascii=False).encode(), json.dumps({"fileType": genre}).encode()


def controler(fichier: Path, genre: str) -> str:
    """Bloquant : lève `EnvoiRefuse` si la tablette ne saurait pas l'ouvrir ; rend le SHA256."""
    if fichier.stat().st_size > ENVOI_MAX:
        raise EnvoiRefuse(f"Document trop gros pour la tablette ({ENVOI_MAX // 1024 // 1024} Mo au plus).")
    if genre == "pdf":
        import fitz
        try:
            with fitz.open(fichier, filetype="pdf") as pdf:
                protege, pages = pdf.needs_pass, pdf.page_count
        except Exception as e:  # noqa: BLE001
            raise EnvoiRefuse("PDF illisible.") from e
        if protege:
            raise EnvoiRefuse("Ce PDF est protégé par un mot de passe : la tablette ne pourrait pas l'ouvrir.")
        if not pages:
            raise EnvoiRefuse("Ce PDF n'a aucune page.")
    else:
        try:
            with zipfile.ZipFile(fichier) as z:
                z.getinfo("META-INF/container.xml")
        except (zipfile.BadZipFile, KeyError, OSError) as e:
            raise EnvoiRefuse("EPUB illisible.") from e
    with fichier.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


async def envoyer(t: tablette.TabletteSSH, fichier: Path, nom: str, genre: str, progres=None) -> dict:
    """Ajoute le document sur une tablette déjà ouverte, sauf s'il y est déjà."""
    sha256 = await asyncio.to_thread(controler, fichier, genre)
    for essai in range(COPIES_MAX):
        uid = identifiant(sha256, essai)
        pris, meta = await t.etat_document(uid)
        if not pris:
            break
        if meta and not meta.get("deleted") and meta.get("parent") != "trash":
            # Jamais ouvert : la liaison a pu se couper juste avant le rechargement, il serait resté invisible.
            if str(meta.get("lastOpened") or "0") == "0":
                await t.recharger()
            return {"statut": "deja", "message": f"Déjà sur la tablette, sous le nom « {meta.get('visibleName') or nom} »."}
        # Effacé ou mis à la corbeille là-bas : on n'y touche pas, on envoie une nouvelle copie.
    else:
        raise tablette.ErreurTablette("Ce document a déjà été envoyé puis effacé trop de fois.")
    if progres is not None:
        await progres(40, "Copie sur la tablette…")
    await t.ajouter(uid, genre, fichier, *fiche_tablette(nom, genre, datetime.now(timezone.utc)))
    if progres is not None:
        await progres(90, "L'écran de la tablette se recharge…")
    if not await t.recharger():
        return {"statut": "ok", "recharge": False, "message": "Document copié, mais l'écran ne s'est pas rechargé : "
                "éteins puis rallume la tablette pour le voir."}
    return {"statut": "ok", "recharge": True, "message": "Document envoyé : il est dans « Mes fichiers » sur la tablette."}


@register(TYPE)
async def handler_envoi(ctx: JobContext) -> dict:
    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, uuid.UUID(ctx.parametres["document_id"]))
        app = (await db.execute(select(RemarkableAppareil).limit(1))).scalars().first()
        if doc is None or app is None:
            raise classement_echecs.EchecAttendu("Document ou tablette introuvable.")
        genre = genre_de(doc)
        if genre is None:
            raise classement_echecs.EchecAttendu("Seuls les PDF et les EPUB peuvent être envoyés.")
        if not app.cle_hote:
            raise classement_echecs.EchecAttendu("Teste d'abord la tablette dans Paramètres › Intégrations › reMarkable.")
        nom = doc.nom
        await ctx.report(5, "Lecture du document…")
        try:
            chemin, temporaire = await file_access.resolve_to_local(doc, db)
        except (FileNotFoundError, ValueError) as e:
            raise classement_echecs.EchecAttendu(str(e)) from e
    # La session est rendue : la copie peut durer une minute.
    try:
        await ctx.report(20, "Connexion à la tablette…")
        async with taches.ouvrir(app) as t:
            bilan = await envoyer(t, Path(chemin), nom, genre, ctx.report)
    except (tablette.ErreurTablette, EnvoiRefuse, crypto.ErreurCrypto) as e:
        raise classement_echecs.EchecAttendu(str(e)) from e
    finally:
        if temporaire:
            await asyncio.to_thread(os.unlink, chemin)
    log.info("Envoi vers la reMarkable", document=ctx.parametres["document_id"], statut=bilan["statut"])
    return bilan
