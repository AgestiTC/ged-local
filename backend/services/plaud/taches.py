"""
Les tâches PLAUD — synchronisation et transcription (docs/plan-connecteur-plaud.md)
====================================================================================
- `plaud_synchro` (io) : liste OpenPlaud, relit ce qui a changé, met le document de la GED à jour ;
- `plaud_transcription` (io, une à la fois : `transcription_service`) : un enregistrement sans transcription est transcrit
  par Voxtral, ou par IA GECO si la demande est faite à l'écran avec le bouton « IA GECO » activé. Le planificateur,
  lui, reste local. Le son passe par un dossier provisoire, effacé même en cas d'échec.

L'état est en base. Le planificateur passe chaque minute ; PC-GAME éteint = « injoignable », sans tâche ni alerte.
"""

from __future__ import annotations

import asyncio
import hashlib
import tempfile
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal
from logger import get_logger
from models.job import Job
from models.plaud import PlaudAction, PlaudConnecteur, PlaudEnregistrement
from services import classement_echecs, crypto, geco_secours, modeles_externes, runtime_config, transcription_service
from services.job_worker import JobContext, register
from services.plaud import client, documents
from services.plaud.documents import propre
from utils.boucles import en_boucle

log = get_logger(__name__)

SYNCHRO, TRANSCRIPTION = "plaud_synchro", "plaud_transcription"
_LOCK, _LOCK_DEMANDE = 724100732, 724100733
# OpenPlaud transcrit souvent lui-même dans les minutes qui suivent : on lui laisse la main.
DELAI_TRANSCRIPTION = timedelta(minutes=30)
TENTATIVES_MAX = 5
ACTIONS_MAX, POINTS_MAX, LIGNE_MAX = 60, 100, 1000


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


async def connecteur(db: AsyncSession) -> PlaudConnecteur | None:
    return (await db.execute(select(PlaudConnecteur).order_by(PlaudConnecteur.created_at).limit(1))).scalars().first()


def ouvrir(c: PlaudConnecteur) -> client.ClientPlaud:
    return client.ClientPlaud(c.url, crypto.decrypt(c.cle_chiffree) if c.cle_chiffree else "")


async def en_file(db: AsyncSession, type_: str, enregistrement: str | None = None) -> bool:
    params = (await db.execute(select(Job.parametres).where(
        Job.type == type_, Job.statut.in_(("pending", "running"))))).scalars()
    return any(enregistrement is None or (p or {}).get("enregistrement_id") == enregistrement for p in params)


async def _seul(db: AsyncSession) -> None:
    """Deux processus qui demandent la même tâche se suivent (verrou jusqu'à la fin de la transaction)."""
    if db.get_bind().dialect.name.startswith("postgres"):
        await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_DEMANDE})


async def demander_synchro(db: AsyncSession) -> str | None:
    """Met la synchronisation en file ; None si elle y est déjà."""
    from services import job_worker
    await _seul(db)
    if await en_file(db, SYNCHRO):
        return None
    return await job_worker.enqueue(db, SYNCHRO, {"cible": "OpenPlaud"})


async def demander_transcription(db: AsyncSession, e: PlaudEnregistrement, *, geco: bool = False,
                                 secours: bool = False) -> str | None:
    """`geco` : tout part chez GECO. `secours` : en local, mais GECO prend la suite si PC-GAME n'y arrive pas."""
    from services import job_worker
    await _seul(db)
    if await en_file(db, TRANSCRIPTION, str(e.id)):
        return None
    marque = {"model": modeles_externes.MODELE_TRANSCRIPTION_GECO, "origine": modeles_externes.ORIGINE_GECO} if geco else {}
    if secours and not geco:
        marque = {"secours_geco": True}
    return await job_worker.enqueue(db, TRANSCRIPTION, {"enregistrement_id": str(e.id), "cible": e.titre, **marque})


# ─── Lire ce que dit la source ──────────────────────────────────────────────────────────────────────

def _date(v: object) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _entier(v: object) -> int:
    return min(int(v), 2**31 - 1) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else 0


def _liste(v: object, maxi: int) -> list[str]:
    """Textes non vides, sans doublon, dans l'ordre."""
    lus = (propre(x, LIGNE_MAX) for x in v) if isinstance(v, list) else ()
    return list(dict.fromkeys(x for x in lus if x))[:maxi]


def empreinte(f: dict) -> str:
    return f"{f.get('updated_at')}|{bool(f.get('has_transcription'))}|{bool(f.get('has_summary'))}"


def choisir_transcription(detail: dict) -> tuple[str, str, str | None] | None:
    """(texte, origine, langue) : celle faite par OpenPlaud, sinon celle de Plaud (décision C2). Un texte en boucle ne
    compte pas : l'enregistrement est alors transcrit ici, à partir du son."""
    lues = detail.get("transcripts")
    lues = [t for t in lues if isinstance(t, dict)] if isinstance(lues, list) else []
    if isinstance(detail.get("transcript"), dict):
        lues.append(detail["transcript"])
    valables = [(propre(t.get("text")), "plaud" if t.get("source") == "plaud" else "openplaud",
                 propre(t.get("language"), 20) or None) for t in lues]
    return next(iter(sorted((v for v in valables if v[0] and not en_boucle(v[0])), key=lambda v: v[1] != "openplaud")), None)


def cle_action(texte: str) -> str:
    plat = "".join(c for c in unicodedata.normalize("NFKD", texte.casefold()) if c.isalnum())
    return hashlib.sha256((plat or texte).encode()).hexdigest()


async def poser_actions(db: AsyncSession, eid, textes: list[str]) -> None:
    """Une action déjà traitée garde son état ; une proposition disparue de la source s'en va."""
    connues = {a.cle: a for a in await documents.actions_de(db, eid)}
    vues = set()
    for rang, t in enumerate(textes):
        cle = cle_action(t)
        if cle in vues:
            continue
        vues.add(cle)
        a = connues.get(cle)
        if a is None:
            db.add(PlaudAction(enregistrement_id=eid, cle=cle, texte=t, rang=rang))
        else:
            a.rang = rang
            if a.etat == "proposee":
                a.texte = t
    for cle, a in connues.items():
        if cle not in vues and a.etat == "proposee":
            await db.delete(a)
    await db.flush()


def _poser_fiche(e: PlaudEnregistrement, f: dict) -> None:
    e.titre = " ".join(propre(f.get("title"), 300).split()) or "Enregistrement sans titre"
    e.enregistre_le = _date(f.get("recorded_at")) or e.enregistre_le or _date(f.get("created_at"))
    e.duree_ms = _entier(f.get("duration_ms"))
    d = f.get("device")
    e.appareil = (propre(d.get("name"), 100) or propre(d.get("model"), 100) or None) if isinstance(d, dict) else None


async def recenser(db: AsyncSession, fiches: list[dict]) -> list[uuid.UUID]:
    """Met la liste à jour ; rend les enregistrements à relire. Ce qui a disparu d'OpenPlaud reste ici (décision C7)."""
    connus = {e.identifiant: e for e in (await db.execute(select(PlaudEnregistrement))).scalars()}
    a_lire, vus = [], set()
    for f in fiches:
        ident = str(f["id"])
        vus.add(ident)
        e = connus.get(ident)
        if e is None:
            e = PlaudEnregistrement(id=uuid.uuid4(), identifiant=ident, titre="", points_cles=[])
            db.add(e)
        e.presente = True
        if e.empreinte != empreinte(f):
            _poser_fiche(e, f)
            a_lire.append(e.id)
    for ident, e in connus.items():
        if ident not in vus:
            e.presente = False
    await db.flush()
    return a_lire


async def integrer(db: AsyncSession, eid: uuid.UUID, detail: dict) -> None:
    """Range une fiche complète, puis met le document à jour. Le commit reste à l'appelant."""
    e = await documents.verrouiller(db, eid)
    if e is None:
        return
    _poser_fiche(e, detail)
    resume = detail.get("summary") if isinstance(detail.get("summary"), dict) else {}
    e.resume = propre(resume.get("text")) or None
    e.points_cles = _liste(resume.get("key_points"), POINTS_MAX)
    await poser_actions(db, e.id, _liste(resume.get("action_items"), ACTIONS_MAX))
    choix = choisir_transcription(detail)
    if choix is not None:
        if e.transcription and choix[0] != e.transcription:
            e.locuteurs = {}   # refaite à la source : « Participant 1 » n'est peut-être plus la même personne
        e.transcription, e.origine_texte, e.langue = choix
    e.erreur, e.presente = None, True
    if e.transcription:
        e.statut, e.tentatives, e.prochain_essai = "transcrit", 0, None
    elif e.statut in ("nouveau", "erreur"):
        e.statut, e.tentatives, e.prochain_essai = "a_transcrire", 0, maintenant() + DELAI_TRANSCRIPTION
    e.empreinte = empreinte(detail)
    if e.transcription or e.resume:
        await documents.publier(db, e.id)


async def relire(db: AsyncSession, p: client.ClientPlaud, eid: uuid.UUID) -> bool:
    """Relit un enregistrement et le valide à part : une fiche illisible ne fait pas perdre les autres."""
    e = await db.get(PlaudEnregistrement, eid)
    if e is None:
        return False
    try:
        await integrer(db, eid, await p.detail(e.identifiant))
        await db.commit()
        return True
    except (client.PlaudInjoignable, client.CleRefusee):
        await db.rollback()
        raise   # le reste attendra la prochaine synchronisation
    except Exception as err:  # noqa: BLE001 — la cause se lit sur l'enregistrement
        await db.rollback()
        e = await db.get(PlaudEnregistrement, eid, populate_existing=True)
        if isinstance(err, client.EnregistrementAbsent):
            e.presente = False
        else:
            e.erreur = (str(err) if isinstance(err, client.ErreurPlaud) else f"Lecture impossible ({type(err).__name__})")[:500]
            if not e.transcription:
                e.statut = "erreur"
            log.warning("Enregistrement PLAUD illisible", enregistrement=str(eid), erreur=type(err).__name__)
        await db.commit()
        return False


async def synchroniser(db: AsyncSession, p: client.ClientPlaud, progres=None) -> dict:
    """La liste est relue EN ENTIER à chaque fois (100 fiches par requête) : c'est ce qui montre les suppressions."""
    fiches = await p.lister()
    a_lire = await recenser(db, fiches)
    await db.commit()
    bilan = {"enregistrements": len(fiches), "lus": 0, "erreurs": 0}
    for i, eid in enumerate(a_lire):
        if progres is not None:
            await progres(int(100 * i / len(a_lire)), f"{i + 1} / {len(a_lire)}")
        bilan["lus" if await relire(db, p, eid) else "erreurs"] += 1
    return bilan


def etat_de(e: Exception) -> str:
    return ("injoignable" if isinstance(e, client.PlaudInjoignable) else "cle_refusee" if isinstance(e, client.CleRefusee)
            else f"erreur : {e}"[:500])


@register(SYNCHRO)
async def handler_synchro(ctx: JobContext) -> dict:
    async with AsyncSessionLocal() as db:
        c = await connecteur(db)
        if c is None:
            raise classement_echecs.EchecAttendu("OpenPlaud n'est pas réglé (Paramètres › Intégrations › PLAUD).")
        cid, bilan, echec = c.id, {}, None
        await ctx.report(2, "Connexion à OpenPlaud…")
        try:
            async with ouvrir(c) as p:
                bilan = await synchroniser(db, p, ctx.report)
        except (client.ErreurPlaud, crypto.ErreurCrypto) as e:
            echec = e
        await db.rollback()
        c = await db.get(PlaudConnecteur, cid)
        if c is not None:
            c.dernier_essai, c.dernier_etat = maintenant(), "ok" if echec is None else etat_de(echec)
            if echec is None:
                c.derniere_synchro = c.dernier_essai
            await db.commit()
    if isinstance(echec, client.PlaudInjoignable):
        return {"statut": "injoignable", "message": str(echec)}
    if echec is not None:
        raise classement_echecs.EchecAttendu(str(echec)) from echec
    return {"statut": "ok", **bilan, "message": f"{bilan['enregistrements']} enregistrement(s) dans OpenPlaud, "
            f"{bilan['lus']} mis à jour" + (f", {bilan['erreurs']} en erreur" if bilan["erreurs"] else "") + "."}


# ─── Sans transcription à la source : Voxtral, ou IA GECO ───────────────────────────────────────────────────────

def a_refaire(e: PlaudEnregistrement) -> bool:
    """Transcription en boucle (enregistrée avant le contrôle du 21/12/2026, même venue de la source), ou faite ici avec
    des passages manquants : elle peut être refaite. Une transcription lisible de la source n'est jamais remplacée."""
    return en_boucle(e.transcription) or transcription_service.a_trous(e.transcription)


async def transcrire(eid: uuid.UUID, progres=None, garde_geco: transcription_service.GardeGeco | None = None) -> dict:
    async def avancer(i: int, n: int) -> None:
        if progres is not None:
            qui = "PC-GAME est occupé : IA GECO" if geco_secours.utilise() else "Voxtral" if garde_geco is None else "IA GECO"
            await progres(20 + 75 * i // n, f"{qui} transcrit…" + (f" partie {i + 1} / {n}" if n > 1 else ""))

    async with AsyncSessionLocal() as db:
        e, c = await db.get(PlaudEnregistrement, eid), await connecteur(db)
        if e is None or c is None or (e.transcription and not a_refaire(e)):
            return {"statut": "ok", "message": "Rien à transcrire."}
        ident, p = e.identifiant, ouvrir(c)
    texte, echec, boucle = "", None, False
    try:
        with tempfile.TemporaryDirectory(prefix="plaud-") as tmp:   # effacé quoi qu'il arrive
            if progres is not None:
                await progres(5, "Copie provisoire du son…")
            async with p:
                son = await p.audio_vers(ident, Path(tmp))
            texte = propre(await transcription_service.transcribe(son, garde_geco=garde_geco, progres=avancer))
    except (client.ErreurPlaud, transcription_service.TranscriptionError) as err:
        echec, boucle = str(err)[:500], isinstance(err, transcription_service.TranscriptionEnBoucle)
    async with AsyncSessionLocal() as db:
        e = await documents.verrouiller(db, eid)
        if e is None or (e.transcription and not a_refaire(e)):
            return {"statut": "ok", "message": "La transcription est arrivée d'OpenPlaud entre-temps."}
        if e.transcription and not texte:   # refaite sans succès : l'ancienne reste, son début est peut-être bon
            e.erreur = echec or "Aucune parole reconnue cette fois : l'ancien texte est gardé."
            message = e.erreur
            await db.commit()
            return {"statut": "erreur", "message": message}
        if echec is not None:
            e.tentatives += 1
            e.erreur, e.prochain_essai = echec, maintenant() + DELAI_TRANSCRIPTION
            # En boucle : pas de nouvel essai automatique, il referait la même chose pendant des dizaines de minutes.
            e.statut = "erreur" if boucle or e.tentatives >= TENTATIVES_MAX else "a_transcrire"
            statut = e.statut
            await db.commit()
            return {"statut": statut, "message": echec}
        e.erreur, e.tentatives, e.prochain_essai = None, 0, None
        e.statut = "transcrit" if texte else "sans_parole"
        if texte:
            if e.transcription:
                e.locuteurs = {}   # refaite : « Participant 1 » n'est peut-être plus la même personne
            e.transcription, e.origine_texte = texte, "voxtral" if garde_geco is None and not geco_secours.utilise() else "geco"
            await documents.publier(db, eid)
        await db.commit()
    return {"statut": "ok", "message": "Transcription prête." if texte else "Aucune parole reconnue."}


@register(TRANSCRIPTION)
async def handler_transcription(ctx: JobContext) -> dict:
    p = ctx.parametres
    garde = None
    if p.get("model") == modeles_externes.MODELE_TRANSCRIPTION_GECO:
        async def garde() -> str | None:   # relu avant chaque part : revenir sur IA LOCAL arrête l'envoi
            return await modeles_externes.controle_job(ctx.type, p)
    return await transcrire(uuid.UUID(p["enregistrement_id"]), ctx.report, garde)


# ─── Planificateur ──────────────────────────────────────────────────────────────────────────────────

async def _transcription_suivante(db: AsyncSession, quand: datetime) -> None:
    """UNE à la fois : le premier branchement peut en apporter des centaines. La pause IA et la plage horaire des lots
    valent aussi ici (même carte graphique) ; une transcription demandée à l'écran, elle, part tout de suite."""
    if not transcription_service.is_enabled() or runtime_config.ia_en_pause() or runtime_config.lots_ia_hors_plage():
        return
    if await en_file(db, TRANSCRIPTION):
        return
    e = (await db.execute(select(PlaudEnregistrement).where(
        PlaudEnregistrement.statut == "a_transcrire", PlaudEnregistrement.presente.is_(True),
        PlaudEnregistrement.prochain_essai < quand)
        .order_by(PlaudEnregistrement.enregistre_le.desc()).limit(1))).scalars().first()
    if e is not None and await demander_transcription(db, e):
        e.prochain_essai = quand + DELAI_TRANSCRIPTION   # si la tâche se perd, on la redemandera


async def planifier() -> None:
    async with AsyncSessionLocal() as db:
        if db.get_bind().dialect.name.startswith("postgres") and not (
                await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK})).scalar():
            return
        c, quand = await connecteur(db), maintenant()
        if c is None or not c.actif or not c.cle_chiffree or c.dernier_etat == "cle_refusee":
            return   # clé refusée : on n'insiste pas, il faut en saisir une autre
        essai = c.dernier_essai.replace(tzinfo=c.dernier_essai.tzinfo or timezone.utc) if c.dernier_essai else None
        if c.intervalle_minutes > 0 and (essai is None or essai < quand - timedelta(minutes=c.intervalle_minutes)):
            if await client.joignable(c.url):
                await demander_synchro(db)
            else:
                c.dernier_etat = "injoignable"
            c.dernier_essai = quand
        if c.dernier_etat == "ok":
            await _transcription_suivante(db, quand)
        await db.commit()


async def planificateur() -> None:
    """Boucle du worker : une passe par minute ; une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(190)
    while True:
        try:
            await planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification PLAUD échouée", erreur=str(e) or type(e).__name__)
        await asyncio.sleep(60)
