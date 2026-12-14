"""
Les tâches reMarkable — synchronisation, transcription, correction (docs/plan-remarkable.md)
=============================================================================================
- `remarkable_synchro` (io) : liste la tablette, copie ce qui a changé, dessine, met la lecture en file ;
- `remarkable_transcription` (gpu, lot) : lit les pages à lire, enregistrées UNE PAR UNE ;
  `remarkable_lecture_directe` : la même, demandée à l'écran pour une note ;
- `remarkable_relecture` (gpu, lot ; `relecture.py`) : un second modèle contrôle les pages lues ;
- `remarkable_correction` (gpu) : propose une correction d'une page, sans rien écrire dans la note.

Le planificateur passe chaque minute : synchro due et tablette RÉVEILLÉE (une tablette en veille ne crée
pas de tâche), fiche GED mise à jour deux minutes après la dernière correction, lectures à reprendre, notes à contrôler.
"""

from __future__ import annotations

import asyncio
import io
import re
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal
from logger import get_logger
from models.remarkable import RemarkableAppareil, RemarkableNote, RemarkablePage
from services import classement_echecs, crypto
from services.job_worker import JobContext, register
from services.remarkable import lecture, notes, relecture, rendu, tablette, traits, xochitl

log = get_logger(__name__)

DELAI_PUBLICATION = timedelta(minutes=2)
DELAI_REPRISE = timedelta(minutes=30)
DEPOT_MAX = 100 * 1024 * 1024
DEPOT_DEBALLE_MAX = 400 * 1024 * 1024
_LOCK = 724100731
_ETAT_SSH_FERME = f"erreur : {tablette.SshFerme.MESSAGE}"
TYPES_LECTURE = ("remarkable_transcription", "remarkable_lecture_directe")


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


async def en_file(db: AsyncSession, types: tuple[str, ...], cle: str | None = None, valeur: str | None = None) -> bool:
    from models.job import Job
    params = (await db.execute(select(Job.parametres).where(
        Job.type.in_(types), Job.statut.in_(("pending", "running"))))).scalars()
    return any(cle is None or (p or {}).get(cle) == valeur for p in params)


async def demander_lecture(db: AsyncSession, note: RemarkableNote, *, direct: bool = False) -> str | None:
    """Met la lecture de la note en file, sauf si elle y est déjà."""
    from services import job_worker
    if await en_file(db, TYPES_LECTURE, "note_id", str(note.id)):
        return None
    return await job_worker.enqueue(db, TYPES_LECTURE[direct], {"note_id": str(note.id), "cible": note.nom})


def ouvrir(app: RemarkableAppareil) -> tablette.TabletteSSH:
    if not app.secret_chiffre:
        raise tablette.ErreurTablette("Saisis le mot de passe SSH de la tablette dans Paramètres › Intégrations.")
    return tablette.TabletteSSH(app.adresse, app.port, crypto.decrypt(app.secret_chiffre), app.cle_hote)


async def copier_notes(db: AsyncSession, t: tablette.Tablette, progres=None) -> dict:
    """Le cœur de la synchronisation, sur une `Tablette` déjà ouverte. Chaque note est validée à part :
    une note illisible ou une tablette qui s'endort ne fait pas perdre les autres."""
    catalogue = xochitl.lire_catalogue(await t.catalogue())
    a_copier = [n.id for n in await notes.recenser(db, catalogue)]
    await db.commit()
    par_uuid = {c.uuid: c for c in catalogue}
    bilan = {"notes": len(catalogue), "copiees": 0, "a_lire": 0, "erreurs": 0}
    for i, note_id in enumerate(a_copier):
        note = await db.get(RemarkableNote, note_id)   # relue : un échec précédent a pu annuler la transaction
        if progres is not None:
            await progres(int(100 * i / len(a_copier)), f"{i + 1} / {len(a_copier)} — {note.nom}")
        c = par_uuid[note.uuid_tablette]
        await t.copier(c.uuid, notes.dossier_note(note.id))   # `TabletteEnVeille` remonte : le reste au prochain essai
        bilan["a_lire"] += await _integrer(db, note, c, bilan)
    return bilan


async def _integrer(db: AsyncSession, note: RemarkableNote, c: xochitl.NoteCatalogue, bilan: dict, *,
                    direct: bool = False) -> int:
    """Dessine une note copiée puis demande sa lecture (ou publie tout de suite si l'IA n'a rien à lire)."""
    note_id, nom = note.id, note.nom
    try:
        a_lire = await notes.enregistrer_pages(db, note, c)
        if a_lire:
            await demander_lecture(db, note, direct=direct)
        else:
            await notes.publier(db, note)
        await db.commit()
        bilan["copiees"] += 1
        return a_lire
    except Exception as e:  # noqa: BLE001 — la cause va sur la note, les autres continuent
        await db.rollback()
        note = await db.get(RemarkableNote, note_id)
        note.statut = "erreur"
        note.erreur = (str(e) if isinstance(e, traits.FormatInconnu) else f"Rendu impossible ({type(e).__name__})")[:500]
        note.empreinte = c.empreinte   # pas réessayée à chaque passage : « Relire » ou une modification la relance
        await db.commit()
        bilan["erreurs"] += 1
        log.warning("Note reMarkable illisible", note=str(note_id), nom=nom, erreur=str(e) or type(e).__name__)
        return 0


@register("remarkable_synchro")
async def handler_synchro(ctx: JobContext) -> dict:
    async with AsyncSessionLocal() as db:
        app = (await db.execute(select(RemarkableAppareil).limit(1))).scalars().first()
        if app is None:
            raise classement_echecs.EchecAttendu("Aucune tablette réglée (Paramètres › Intégrations › reMarkable).")
        app_id = app.id
        await ctx.report(2, "Connexion à la tablette…")
        bilan: dict | None = None
        erreur: str | None = None
        try:
            async with ouvrir(app) as t:
                if app.cle_hote is None:
                    app.cle_hote = t.cle_vue
                    await db.commit()
                bilan = await copier_notes(db, t, ctx.report)
            etat = "ok"
        except tablette.TabletteEnVeille as e:
            etat, erreur = "en_veille", str(e)
        except (tablette.ErreurTablette, crypto.ErreurCrypto) as e:
            etat, erreur = f"erreur : {e}"[:500], str(e)
        await db.rollback()
        app = await db.get(RemarkableAppareil, app_id)
        if app is not None:
            app.dernier_essai, app.dernier_etat = maintenant(), etat
            if etat == "ok":
                app.derniere_synchro = app.dernier_essai
            await db.commit()
    if etat == "en_veille":
        return {"statut": "en_veille", "message": erreur}
    if erreur:
        raise classement_echecs.EchecAttendu(erreur)
    return {"statut": "ok", **(bilan or {}), "message": f"{bilan['notes']} note(s) sur la tablette, {bilan['copiees']} copiée(s), "
            f"{bilan['a_lire']} page(s) à lire" + (f", {bilan['erreurs']} en erreur" if bilan["erreurs"] else "") + "."}


async def _noter_echec(note_id: uuid.UUID, cause: str) -> None:
    async with AsyncSessionLocal() as db:
        note = await db.get(RemarkableNote, note_id)
        if note is not None:
            note.statut, note.erreur = "erreur", cause[:500]
            await db.commit()


async def transcrire(note_id: uuid.UUID, lecteur=lecture.lire_page, progres=None, arret=None) -> dict:
    """Lit les pages pas encore lues d'une note, puis met sa fiche GED à jour."""
    async with AsyncSessionLocal() as db:
        note = await db.get(RemarkableNote, note_id)
        if note is None:
            return {"lues": 0, "message": "Note absente"}
        a_lire = [(p.id, p.numero, p.empreinte) for p in await notes.pages_de(db, note_id) if p.texte_brut is None]
    lues = 0
    try:
        for i, (page_id, numero, empreinte) in enumerate(a_lire):
            if arret is not None and arret():
                break
            if progres is not None:
                await progres(int(100 * i / len(a_lire)), f"Page {numero}")
            png, imprime = await asyncio.to_thread(notes.page_a_lire, note_id, numero)
            if png is None:
                continue
            texte, modele = await lecteur(png)
            if imprime:
                texte = f"{imprime}\n\n**Annotations**\n\n{texte}" if texte else imprime
            async with AsyncSessionLocal() as db:
                page = await db.get(RemarkablePage, page_id)
                if page is None or page.empreinte != empreinte:
                    continue   # la page a changé pendant la lecture : la prochaine passe la relira
                page.texte_brut, page.modele = texte, modele
                await db.commit()
                lues += 1
    except classement_echecs.EchecPassager:
        raise   # l'IA est occupée : la note reste « à lire », le planificateur la redemandera
    except Exception as e:  # noqa: BLE001 — la cause se lit sur la note
        await _noter_echec(note_id, str(e) if isinstance(e, lecture.LectureImpossible) else f"Lecture impossible ({type(e).__name__})")
        raise
    try:
        async with AsyncSessionLocal() as db:
            note = await db.get(RemarkableNote, note_id)
            if note is None:
                return {"lues": lues}
            reste = any(p.texte_brut is None for p in await notes.pages_de(db, note_id))
            if not reste:
                note.statut, note.erreur = "transcrite", None
                await notes.publier(db, note)
            await db.commit()
    except Exception as e:  # noqa: BLE001 — sinon la note resterait « en cours de lecture » pour toujours
        await _noter_echec(note_id, f"Pages lues, mais la fiche GED n'a pas pu être créée ({type(e).__name__}).")
        raise
    return {"lues": lues, "note_id": str(note_id), "message": f"{lues} page(s) lue(s)"}


@register("remarkable_transcription")
async def handler_transcription(ctx: JobContext) -> dict:
    return await transcrire(uuid.UUID(ctx.parametres["note_id"]), progres=ctx.report, arret=lambda: ctx.cancelled)


@register("remarkable_lecture_directe")
async def handler_transcription_direct(ctx: JobContext) -> dict:
    return await handler_transcription(ctx)


@register("remarkable_correction")
async def handler_correction(ctx: JobContext) -> dict:
    """Propose une correction de la page ; le résultat est dans la tâche, la note n'est pas touchée."""
    async with AsyncSessionLocal() as db:
        page = await db.get(RemarkablePage, uuid.UUID(ctx.parametres["page_id"]))
        texte = page.texte if page else ""
    await ctx.report(20, "L'IA relit la page…")
    try:
        propose, modele = await lecture.proposer_correction(texte)
    except lecture.LectureImpossible as e:
        raise classement_echecs.EchecAttendu(str(e)) from e
    return {"avant": texte, "propose": propose, "modele": modele}


# ─── Dépôt à la main : un fichier exporté de la tablette (.rmdoc) ou un PDF ────────────────────────────

class DepotRefuse(ValueError):
    """Fichier déposé inutilisable : cause lisible."""


def lire_depot(nom: str, contenu: bytes) -> tuple[xochitl.NoteCatalogue, dict[str, bytes]]:
    """(note, {fichier à écrire: contenu}) d'un `.rmdoc` (ou zip) ou d'un PDF."""
    titre = re.sub(r"\.(?:rmdoc|zip|pdf)$", "", Path(nom.replace("\\", "/")).name, flags=re.IGNORECASE).strip() or "Note"
    if contenu.startswith(b"%PDF"):
        import fitz
        try:
            with fitz.open(stream=contenu, filetype="pdf") as pdf:
                if pdf.needs_pass:
                    raise DepotRefuse("Ce PDF est protégé par un mot de passe.")
                n = pdf.page_count
        except DepotRefuse:
            raise
        except Exception as e:  # noqa: BLE001
            raise DepotRefuse("PDF illisible.") from e
        uid = str(uuid.uuid5(uuid.NAMESPACE_URL, "remarkable-depot:" + titre.casefold()))
        import hashlib
        marque = hashlib.sha256(contenu).hexdigest()[:12]   # même nom, autre contenu : les pages sont à relire
        return (xochitl.NoteCatalogue(uid, titre[:200], "", "pdf", maintenant(),
                                      tuple(xochitl.PageCatalogue(f"p{i + 1}-{marque}", i) for i in range(n))),
                {"source.pdf": contenu})
    if not zipfile.is_zipfile(io.BytesIO(contenu)):
        raise DepotRefuse("Dépose un fichier .rmdoc exporté de la tablette, ou un PDF.")
    fichiers: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(contenu)) as z:
        if sum(i.file_size for i in z.infolist()) > DEPOT_DEBALLE_MAX:
            raise DepotRefuse("Archive trop grosse une fois déballée.")
        try:
            for i in z.infolist():
                if not i.is_dir():
                    fichiers[i.filename.removeprefix("./")] = z.read(i)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as e:
            raise DepotRefuse("Archive illisible.") from e
    uid = next((f[:-8] for f in fichiers if f.endswith(".content") and xochitl.UUID_TABLETTE.match(f[:-8])), None)
    if uid is None:
        raise DepotRefuse("Cette archive ne contient pas de note reMarkable.")
    import json
    meta = xochitl._json(fichiers.get(f"{uid}.metadata"))
    meta = {"visibleName": titre, "lastModified": str(int(maintenant().timestamp() * 1000)), **meta,
            "type": "DocumentType", "parent": "", "deleted": False}
    notes_ = xochitl.lire_catalogue({f"{uid}.metadata": json.dumps(meta).encode(), f"{uid}.content": fichiers[f"{uid}.content"]})
    if not notes_ or notes_[0].type == "epub":
        raise DepotRefuse("Note vide, illisible, ou livre EPUB.")
    garder = {}
    for p in notes_[0].pages:
        if f"{uid}/{p.id}.rm" in fichiers:
            garder[f"pages/{p.id}.rm"] = fichiers[f"{uid}/{p.id}.rm"]
    if f"{uid}.pdf" in fichiers:
        garder["source.pdf"] = fichiers[f"{uid}.pdf"]
    return notes_[0], garder


async def deposer(db: AsyncSession, nom: str, contenu: bytes) -> RemarkableNote:
    c, fichiers = await asyncio.to_thread(lire_depot, nom, contenu)
    await notes.recenser(db, [c], origine="depot")
    note = (await db.execute(select(RemarkableNote).where(RemarkableNote.uuid_tablette == c.uuid))).scalars().one()
    note.suivie = True
    await db.commit()
    base = notes.dossier_note(note.id)

    def ecrire() -> None:
        for chemin, brut in fichiers.items():
            (base / chemin).parent.mkdir(parents=True, exist_ok=True)
            (base / chemin).write_bytes(brut)

    await asyncio.to_thread(ecrire)
    await _integrer(db, note, c, {"copiees": 0, "erreurs": 0}, direct=True)
    await db.refresh(note)
    return note


# ─── Planificateur ─────────────────────────────────────────────────────────────────────────────────

def a_retenter(etat: str | None) -> bool:
    """Mot de passe refusé, clé changée : on n'insiste pas. SSH coupé : si, l'essai n'envoie aucun mot de passe
    et la liaison reprend seule dès que l'accès est rouvert."""
    return not (etat or "").startswith("erreur") or etat == _ETAT_SSH_FERME


async def sonder(app: RemarkableAppareil) -> bool:
    """La tablette peut-elle être lue maintenant ? Sinon, note pourquoi dans `dernier_etat`."""
    try:
        if await tablette.joignable(app.adresse, app.port):
            return True
        app.dernier_etat = "en_veille"
    except tablette.SshFerme:
        app.dernier_etat = _ETAT_SSH_FERME
    return False


async def planifier() -> None:
    from services import job_worker
    async with AsyncSessionLocal() as db:
        if not (await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK})).scalar():
            return
        quand = maintenant()
        for note in (await db.execute(select(RemarkableNote).where(
                RemarkableNote.corrigee_le < quand - DELAI_PUBLICATION).limit(20))).scalars().all():
            await notes.publier(db, note)
        for note in (await db.execute(select(RemarkableNote).where(
                RemarkableNote.statut == "rendue", RemarkableNote.suivie.is_(True),
                RemarkableNote.updated_at < quand - DELAI_REPRISE).limit(50))).scalars().all():
            if await demander_lecture(db, note):
                note.updated_at = quand   # prochaine reprise dans une demi-heure, pas à chaque minute
        await relecture.planifier(db, quand)
        app = (await db.execute(select(RemarkableAppareil).where(RemarkableAppareil.actif.is_(True)).limit(1))).scalars().first()
        due = (app is not None and app.secret_chiffre and app.intervalle_minutes > 0
               and a_retenter(app.dernier_etat)
               and (app.dernier_essai is None or app.dernier_essai < quand - timedelta(minutes=app.intervalle_minutes)))
        if due and not await en_file(db, ("remarkable_synchro",)):
            if await sonder(app):
                await job_worker.enqueue(db, "remarkable_synchro", {"cible": app.nom})
            app.dernier_essai = quand
        await db.commit()


async def planificateur() -> None:
    """Boucle du worker : une passe par minute ; une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(170)
    while True:
        try:
            await planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification reMarkable échouée", erreur=str(e) or type(e).__name__)
        await asyncio.sleep(60)
