"""
Router reMarkable — /api/remarkable (administrateur seulement : ce sont ses carnets)
=====================================================================================
  GET/PUT/DELETE /remarkable/appareil            la tablette (adresse, mot de passe chiffré, rythme)
  POST /remarkable/appareil/tester               se connecter et compter les notes
  POST /remarkable/appareil/oublier-cle          accepter une tablette remplacée ou réinitialisée
  POST /remarkable/synchroniser                  tâche `remarkable_synchro`
  POST /remarkable/deposer                       un `.rmdoc` ou un PDF, sans la tablette
  GET  /remarkable/notes · GET/PATCH/DELETE /remarkable/notes/{id}
  GET  /remarkable/notes/{id}/pages/{n}/image    la page manuscrite
  PUT  /remarkable/notes/{id}/pages/{n}          corriger la transcription (enregistrement automatique)
  POST /remarkable/notes/{id}/pages/{n}/proposer-correction   tâche, rien n'est écrit
  POST /remarkable/notes/{id}/pages/{n}/verifiee  retirer la marque « à vérifier »
  POST /remarkable/notes/{id}/lire               lire maintenant (ou tout relire)
  POST /remarkable/notes/{id}/ranger             l'envoyer dans la boîte à scans (proposition de l'IA)
  POST /remarkable/envoyer/{document_id}         ajouter un PDF ou un EPUB de la GED sur la tablette (tâche)

La synchronisation ne fait que lire. Seul « envoyer » écrit sur la tablette, sur un clic confirmé.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.document import Document
from models.remarkable import RemarkableAppareil, RemarkableNote, RemarkablePage
from models.scan import Scan
from services import crypto
from services.remarkable import envoi, notes, rendu, tablette, taches, xochitl

log = get_logger(__name__)
router = APIRouter(prefix="/remarkable")


class AppareilIn(BaseModel):
    nom: str = Field(default="reMarkable 2", min_length=1, max_length=80)
    adresse: str = Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9.:_-]+$")
    port: int = Field(default=22, ge=1, le=65535)
    # Absent ou vide = inchangé : il n'est jamais renvoyé à l'écran.
    mot_de_passe: str | None = Field(default=None, max_length=200)
    actif: bool = True
    intervalle_minutes: int = Field(default=30, ge=0, le=1440)


class NoteIn(BaseModel):
    suivie: bool


class TexteIn(BaseModel):
    # None = revenir à ce que l'IA a lu.
    texte: str | None = Field(default=None, max_length=100_000)


class LireIn(BaseModel):
    tout: bool = False   # vrai = relire aussi les pages déjà lues (les corrections sont mises de côté)


def _uuid(v: str) -> uuid.UUID:
    try:
        return uuid.UUID(v)
    except ValueError:
        raise HTTPException(404, "Note introuvable") from None


async def _note(db: AsyncSession, note_id: str) -> RemarkableNote:
    n = await db.get(RemarkableNote, _uuid(note_id))
    if n is None:
        raise HTTPException(404, "Note introuvable")
    return n


async def _page(db: AsyncSession, note_id: str, numero: int) -> RemarkablePage:
    p = (await db.execute(select(RemarkablePage).where(
        RemarkablePage.note_id == _uuid(note_id), RemarkablePage.numero == numero).limit(1))).scalars().first()
    if p is None:
        raise HTTPException(404, "Page introuvable")
    return p


async def _appareil(db: AsyncSession) -> RemarkableAppareil | None:
    return (await db.execute(select(RemarkableAppareil).limit(1))).scalars().first()


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def _appareil_dict(a: RemarkableAppareil | None) -> dict:
    if a is None:
        return {"appareil": None}
    return {"appareil": {
        "nom": a.nom, "adresse": a.adresse, "port": a.port, "mot_de_passe_defini": bool(a.secret_chiffre),
        "cle_connue": bool(a.cle_hote), "actif": a.actif, "intervalle_minutes": a.intervalle_minutes,
        "dernier_essai": _iso(a.dernier_essai), "derniere_synchro": _iso(a.derniere_synchro), "dernier_etat": a.dernier_etat}}


# ─── La tablette ─────────────────────────────────────────────────────────────────────────────────────

@router.get("/appareil")
async def lire_appareil(db: AsyncSession = Depends(get_db)) -> dict:
    return _appareil_dict(await _appareil(db))


@router.put("/appareil")
async def regler_appareil(body: AppareilIn, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        await tablette.adresse_locale(body.adresse, body.port)
    except tablette.ErreurTablette as e:
        raise HTTPException(400, str(e)) from e
    a = await _appareil(db)
    nouveau = (body.mot_de_passe or "").strip()
    if a is None:
        if not nouveau:
            raise HTTPException(400, "Saisis le mot de passe SSH affiché sur la tablette.")
        a = RemarkableAppareil(adresse=body.adresse)
        db.add(a)
    elif (a.adresse, a.port) != (body.adresse, body.port) and not a.cle_hote and not nouveau:
        # Adresse changée sans clé connue : ne pas envoyer l'ancien mot de passe à un appareil inconnu.
        raise HTTPException(400, "Nouvelle adresse : ressaisis le mot de passe de la tablette.")
    a.nom, a.adresse, a.port, a.actif = body.nom.strip(), body.adresse, body.port, body.actif
    a.intervalle_minutes = body.intervalle_minutes
    if nouveau:
        a.secret_chiffre = crypto.encrypt(nouveau)
    a.dernier_etat = a.dernier_essai = None
    await db.flush()
    return _appareil_dict(a)


@router.delete("/appareil")
async def retirer_appareil(db: AsyncSession = Depends(get_db)) -> dict:
    """Oublie la tablette et son mot de passe. Les notes déjà copiées restent."""
    a = await _appareil(db)
    if a is not None:
        await db.delete(a)
    return {"supprime": a is not None}


@router.post("/appareil/tester")
async def tester_appareil(db: AsyncSession = Depends(get_db)) -> dict:
    a = await _appareil(db)
    if a is None:
        raise HTTPException(404, "Aucune tablette réglée")
    a.dernier_essai = datetime.now(timezone.utc)
    try:
        async with taches.ouvrir(a) as t:
            liste = xochitl.lire_catalogue(await t.catalogue())
            if a.cle_hote is None:
                a.cle_hote = t.cle_vue
    except tablette.TabletteEnVeille as e:
        a.dernier_etat = "en_veille"
        return {"ok": False, "en_veille": True, "message": str(e), **_appareil_dict(a)}
    except (tablette.ErreurTablette, crypto.ErreurCrypto) as e:
        a.dernier_etat = f"erreur : {e}"[:500]
        return {"ok": False, "en_veille": False, "cle_changee": isinstance(e, tablette.CleHoteChangee),
                "message": str(e), **_appareil_dict(a)}
    a.dernier_etat = "ok"
    n = {g: sum(1 for x in liste if x.type == g) for g in ("notebook", "pdf", "epub")}
    return {"ok": True, "message": f"Connexion réussie : {n['notebook']} carnet(s), {n['pdf']} PDF, {n['epub']} livre(s).",
            **_appareil_dict(a)}


@router.post("/appareil/oublier-cle")
async def oublier_cle(db: AsyncSession = Depends(get_db)) -> dict:
    a = await _appareil(db)
    if a is None:
        raise HTTPException(404, "Aucune tablette réglée")
    a.cle_hote = a.dernier_etat = None
    return _appareil_dict(a)


@router.post("/synchroniser", status_code=202)
async def synchroniser(db: AsyncSession = Depends(get_db)) -> dict:
    from services import job_worker
    a = await _appareil(db)
    if a is None:
        raise HTTPException(409, "Règle d'abord la tablette dans Paramètres › Intégrations › reMarkable.")
    if await taches.en_file(db, ("remarkable_synchro",)):
        raise HTTPException(409, "Une synchronisation est déjà en cours.")
    return {"job_id": await job_worker.enqueue(db, "remarkable_synchro", {"cible": a.nom})}


@router.post("/envoyer/{document_id}", status_code=202)
async def envoyer(document_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Ajoute le document sur la tablette. L'écran a demandé confirmation : la tablette se recharge ensuite."""
    from services import job_worker
    try:
        doc = await db.get(Document, uuid.UUID(document_id))
    except ValueError:
        doc = None
    if doc is None:
        raise HTTPException(404, "Document introuvable")
    if envoi.genre_de(doc) is None:
        raise HTTPException(422, "Seuls les PDF et les EPUB peuvent être envoyés sur la tablette.")
    a = await _appareil(db)
    if a is None or not a.secret_chiffre or not a.cle_hote:
        raise HTTPException(409, "Règle et teste d'abord la tablette dans Paramètres › Intégrations › reMarkable.")
    if await taches.en_file(db, (envoi.TYPE,)):
        raise HTTPException(409, "Un envoi vers la tablette est déjà en cours : attends qu'il se termine.")
    return {"job_id": await job_worker.enqueue(db, envoi.TYPE, {"document_id": str(doc.id), "cible": doc.nom})}


@router.post("/deposer", status_code=201)
async def deposer(fichier: UploadFile = File(...), db: AsyncSession = Depends(get_db)) -> dict:
    contenu = await fichier.read(taches.DEPOT_MAX + 1)
    if len(contenu) > taches.DEPOT_MAX:
        raise HTTPException(413, f"Fichier trop gros : {taches.DEPOT_MAX // 1024 // 1024} Mo au plus.")
    try:
        note = await taches.deposer(db, fichier.filename or "Note", contenu)
    except taches.DepotRefuse as e:
        raise HTTPException(422, str(e)) from e
    return {"id": str(note.id), "statut": note.statut, "erreur": note.erreur}


# ─── Les notes ───────────────────────────────────────────────────────────────────────────────────────

async def _compteurs(db: AsyncSession, ids: list | None = None) -> dict:
    """{note_id: (pages lues, pages corrigées, pages à revoir, pages à vérifier)}."""
    q = select(RemarkablePage.note_id,
               func.sum(case((RemarkablePage.texte_brut.is_not(None), 1), else_=0)),
               func.sum(case((RemarkablePage.texte_corrige.is_not(None), 1), else_=0)),
               func.sum(case((RemarkablePage.texte_precedent.is_not(None), 1), else_=0)),
               func.sum(case((RemarkablePage.doute.is_not(None), 1), else_=0))).group_by(RemarkablePage.note_id)
    if ids is not None:
        q = q.where(RemarkablePage.note_id.in_(ids))
    return {n: tuple(int(x or 0) for x in c) for n, *c in (await db.execute(q)).all()}


async def _ranges(db: AsyncSession, docs: list) -> dict:
    """{document_id: « range » | « boite »} des notes passées par la boîte à scans."""
    if not docs:
        return {}
    etats: dict = {}
    for doc_id, statut in (await db.execute(select(Scan.document_id, Scan.statut).where(Scan.document_id.in_(docs)))).all():
        if statut != "range":
            etats[doc_id] = "boite"
        else:
            etats.setdefault(doc_id, "range")
    return etats


def _note_dict(n: RemarkableNote, compte: tuple, rangement: str | None) -> dict:
    return {"id": str(n.id), "nom": n.nom, "dossier": n.dossier, "type": n.type, "origine": n.origine, "nb_pages": n.nb_pages,
            "modifie_tablette": _iso(n.modifie_tablette), "statut": n.statut, "erreur": n.erreur, "suivie": n.suivie,
            "presente": n.presente, "document_id": str(n.document_id) if n.document_id else None,
            "pages_lues": compte[0], "pages_corrigees": compte[1], "pages_a_revoir": compte[2],
            "pages_a_verifier": compte[3], "rangement": rangement}


@router.get("/notes")
async def lister(db: AsyncSession = Depends(get_db)) -> dict:
    liste = (await db.execute(select(RemarkableNote).order_by(
        RemarkableNote.dossier, RemarkableNote.modifie_tablette.desc().nullslast(), RemarkableNote.nom))).scalars().all()
    comptes = await _compteurs(db)
    ranges = await _ranges(db, [n.document_id for n in liste if n.document_id])
    return {"notes": [_note_dict(n, comptes.get(n.id, (0, 0, 0, 0)), ranges.get(n.document_id)) for n in liste],
            **_appareil_dict(await _appareil(db)), "synchro_en_cours": await taches.en_file(db, ("remarkable_synchro",))}


@router.get("/notes/{note_id}")
async def detail(note_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    n = await _note(db, note_id)
    pages = await notes.pages_de(db, n.id)
    comptes = await _compteurs(db, [n.id])
    ranges = await _ranges(db, [n.document_id] if n.document_id else [])
    return {**_note_dict(n, comptes.get(n.id, (0, 0, 0, 0)), ranges.get(n.document_id)),
            "pages": [{"numero": p.numero, "vide": p.vide, "lue": p.texte_brut is not None, "texte": p.texte,
                       "texte_brut": p.texte_brut, "corrigee": p.texte_corrige is not None,
                       "texte_precedent": p.texte_precedent, "modele": p.modele,
                       "doute": p.doute, "texte_relu": p.texte_relu, "modele_relu": p.modele_relu, "empreinte": (p.empreinte or "")[:12]}
                      for p in pages]}


@router.patch("/notes/{note_id}")
async def suivre(note_id: str, body: NoteIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Suivre ou non une note. Une note qu'on ne suit plus n'est ni copiée ni lue ; sa fiche GED reste."""
    n = await _note(db, note_id)
    n.suivie = body.suivie
    if body.suivie and n.statut == "nouvelle":
        n.empreinte = None   # copiée à la prochaine synchronisation
    return {"suivie": n.suivie}


@router.delete("/notes/{note_id}")
async def retirer(note_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Retire de la liste une note qui n'est plus sur la tablette (ou déposée à la main) et jamais publiée dans la
    GED. Sinon : « ne plus suivre », ou supprimer le document depuis la GED."""
    n = await _note(db, note_id)
    if n.origine == "tablette" and n.presente:
        raise HTTPException(409, "Cette note est encore sur la tablette : elle reviendrait. Choisis « Ne plus suivre ».")
    if n.document_id:
        raise HTTPException(409, "Cette note a un document dans la GED : supprime-le d'abord depuis la GED.")
    await db.delete(n)
    await db.commit()
    await asyncio.to_thread(notes.effacer_copie, n.id)
    return {"supprime": True}


@router.get("/notes/{note_id}/pages/{numero}/image")
async def image(note_id: str, numero: int) -> Response:
    chemin = notes.chemin_rendu(_uuid(note_id))
    png = await asyncio.to_thread(rendu.image_page, chemin, numero) if chemin.exists() else None
    if png is None:
        raise HTTPException(404, "Page introuvable")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.put("/notes/{note_id}/pages/{numero}")
async def corriger(note_id: str, numero: int, body: TexteIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Enregistre la correction d'une page ; la fiche GED (texte, recherche) suit deux minutes plus tard."""
    n, p = await _note(db, note_id), await _page(db, note_id, numero)
    if p.texte_brut is None:
        raise HTTPException(409, "Cette page n'a pas encore été lue.")
    p.texte_corrige = None if body.texte is None or body.texte == p.texte_brut else body.texte.replace("\x00", "")
    p.texte_precedent = None   # vu et tranché
    n.corrigee_le = datetime.now(timezone.utc)
    await db.flush()
    return {"texte": p.texte, "corrigee": p.texte_corrige is not None}


@router.post("/notes/{note_id}/pages/{numero}/verifiee")
async def verifiee(note_id: str, numero: int, db: AsyncSession = Depends(get_db)) -> dict:
    """L'utilisateur a relu la page : la marque « à vérifier » s'en va. Le texte n'est pas touché."""
    (await _page(db, note_id, numero)).doute = None
    await db.flush()
    return {"doute": None}


@router.post("/notes/{note_id}/pages/{numero}/proposer-correction", status_code=202)
async def proposer_correction(note_id: str, numero: int, db: AsyncSession = Depends(get_db)) -> dict:
    from services import job_worker
    n, p = await _note(db, note_id), await _page(db, note_id, numero)
    if not p.texte.strip():
        raise HTTPException(409, "Cette page n'a pas de texte à corriger.")
    return {"job_id": await job_worker.enqueue(db, "remarkable_correction", {
        "page_id": str(p.id), "cible": f"{n.nom} — page {numero}"})}


@router.post("/notes/{note_id}/lire", status_code=202)
async def lire(note_id: str, body: LireIn, db: AsyncSession = Depends(get_db)) -> dict:
    n = await _note(db, note_id)
    if not notes.chemin_rendu(n.id).exists():
        n.suivie, n.empreinte = True, None
        return {"job_id": None, "message": "Cette note sera copiée puis lue à la prochaine synchronisation."}
    a_lire = 0
    for p in await notes.pages_de(db, n.id):
        if body.tout and p.modele:   # seulement ce que l'IA a lu : un texte tapé est déjà exact
            if p.texte_corrige is not None:
                p.texte_precedent = p.texte_corrige
            p.texte_brut = p.texte_corrige = p.modele = None
            p.oublier_relecture()
        a_lire += p.texte_brut is None
    if not a_lire and n.statut == "transcrite":
        return {"job_id": None, "message": "Toutes les pages sont déjà lues."}
    n.statut, n.erreur, n.suivie = "rendue", None, True
    await db.flush()
    job_id = await taches.demander_lecture(db, n, direct=True)
    return {"job_id": job_id, "message": "La lecture est déjà en file." if not job_id
            else f"Lecture de {a_lire} page(s) demandée." if a_lire else "Pages déjà lues : la fiche GED est refaite."}


@router.post("/notes/{note_id}/ranger", status_code=202)
async def ranger(note_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """Met la note dans la boîte à scans, où l'IA propose nom, dossier et tags. Rien n'est déplacé ici."""
    from services import scan_proposition
    n = await _note(db, note_id)
    if n.statut != "transcrite":
        raise HTTPException(409, "Attends la fin de la lecture : l'IA range d'après le texte de la note.")
    scan = await notes.preparer_rangement(db, n, getattr(getattr(request.state, "utilisateur", None), "id", None))
    await scan_proposition.demander(db, scan, direct=True)
    return {"scan_id": str(scan.id), "document_id": str(n.document_id)}
