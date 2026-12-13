"""
Le marquage « à vérifier » : un SECOND modèle local relit la page, et on compare.

Devant une page qu'il ne sait pas lire, un modèle de vision n'écrit pas toujours `[?]` : il invente un texte
plausible (mesuré le 13/12/2026). Deux modèles n'inventent pas la même chose. Mesuré sur 20 pages : 0,93
d'accord ou plus quand la page est bien lue, 0,48 au plus quand elle l'est mal. D'où le seuil. Les nombres sont
comparés à part : « 71-49483 » pour « 77-41983 » ne change presque rien au pourcentage, mais tout à la note.

La première lecture n'est jamais modifiée : on marque, l'utilisateur tranche.
"""

from __future__ import annotations

import asyncio
import re
import unicodedata
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal
from logger import get_logger
from models.remarkable import RemarkableNote, RemarkablePage
from services.job_worker import JobContext, register
from services.remarkable import lecture, notes

log = get_logger(__name__)

TYPE = "remarkable_relecture"
ACCORD_MIN = 0.8
DELAI_APRES_ECHEC = timedelta(minutes=30)
TEXTE_RELU_MAX = 20_000   # un modèle qui s'emballe ne remplit pas la base
_MILLIERS = re.compile(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))")
_NUMERO_DE_LISTE = re.compile(r"(?m)^\s*\d{1,2}[.)]\s")


def _uni(texte: str) -> str:
    """« 1 376 » et « 1376 » sont le même nombre ; un modèle numérote parfois une liste à tirets."""
    return _MILLIERS.sub("", _NUMERO_DE_LISTE.sub("", texte))


def _mots(texte: str) -> Counter:
    plat = unicodedata.normalize("NFKD", _uni(texte).casefold().replace("œ", "oe"))
    return Counter(re.findall(r"\w+", "".join(c for c in plat if not unicodedata.combining(c))))


def _nombres(texte: str) -> Counter:
    return Counter(re.findall(r"\d+", _uni(texte)))


def accord(a: str, b: str) -> float:
    """Part des mots communs aux deux lectures, de 0 à 1 (casse, accents et mise en forme ignorés)."""
    ma, mb = _mots(a), _mots(b)
    total = sum(ma.values()) + sum(mb.values())
    return 2 * sum((ma & mb).values()) / total if total else 1.0


def comparer(premiere: str, seconde: str) -> str | None:
    """Pourquoi la page est à vérifier, en clair ; None si les deux lectures se confirment."""
    if bool(_mots(premiere)) != bool(_mots(seconde)):
        return "Une des deux lectures ne trouve aucun texte sur cette page."
    part = accord(premiere, seconde)
    if part < ACCORD_MIN:
        return f"Les deux lectures ne s'accordent que sur {int(100 * part)} % des mots."
    na, nb = _nombres(premiere), _nombres(seconde)
    if na != nb:
        def dire(c: Counter) -> str:
            return ", ".join(list(c.elements())[:4]) or "rien"
        return f"Un nombre n'est pas lu pareil : {dire(na - nb)} dans la première lecture, {dire(nb - na)} dans la seconde."
    return None


def _annotations(texte: str, imprime: str) -> str:
    """Ce que l'IA a lu : sans le texte imprimé d'un PDF annoté, repris tel quel devant (`taches.transcrire`)."""
    if not imprime:
        return texte
    return texte.removeprefix(imprime).strip().removeprefix("**Annotations**").strip()


# Une page lue par l'IA, pas encore contrôlée, et que l'utilisateur n'a pas corrigée lui-même.
A_RELIRE = and_(RemarkablePage.texte_brut.is_not(None), RemarkablePage.modele.is_not(None),
                RemarkablePage.relue_le.is_(None), RemarkablePage.texte_corrige.is_(None))


async def relire(note_id: uuid.UUID, lecteur=lecture.relire_page, choisir=lecture.second_lecteur, progres=None,
                 arret=None) -> dict:
    """Fait relire les pages d'une note par un autre modèle et marque celles où les lectures divergent.
    Enregistré page par page. `EchecPassager` remonte : la tâche sera redemandée."""
    async with AsyncSessionLocal() as db:
        a_faire = [(p.id, p.numero, p.empreinte, p.texte_brut, p.modele) for p in (await db.execute(
            select(RemarkablePage).where(RemarkablePage.note_id == note_id, A_RELIRE).order_by(RemarkablePage.numero))).scalars()]
    relues = douteuses = 0
    seconds: dict[str, str | None] = {}
    for i, (page_id, numero, empreinte, brut, modele) in enumerate(a_faire):
        if arret is not None and arret():
            break
        if progres is not None:
            await progres(int(100 * i / len(a_faire)), f"Contrôle de la page {numero}")
        if modele not in seconds:
            seconds[modele] = await choisir(modele)
        second, relu, doute = seconds[modele], None, None
        png, imprime = await asyncio.to_thread(notes.page_a_lire, note_id, numero)
        if second and png is not None:
            relu = (await lecteur(png, second))[:TEXTE_RELU_MAX]
            doute = comparer(_annotations(brut, imprime), relu)
        async with AsyncSessionLocal() as db:
            page = await db.get(RemarkablePage, page_id)
            if page is None or page.empreinte != empreinte or page.texte_brut != brut:
                continue   # relue ou changée entre-temps : la prochaine passe la contrôlera
            page.relue_le = datetime.now(timezone.utc)
            if relu is not None:
                page.modele_relu, page.texte_relu = second, relu
                # Corrigée pendant le contrôle : l'utilisateur a la page sous les yeux, on ne le relance pas.
                page.doute = doute if page.texte_corrige is None else None
                relues, douteuses = relues + 1, douteuses + (page.doute is not None)
            await db.commit()
    if a_faire and not any(seconds.values()):
        log.warning("Notes reMarkable : pas de second modèle de vision local, pages non contrôlées", note=str(note_id))
        return {"relues": 0, "a_verifier": 0, "message": "Pas de second modèle de vision installé : pages non contrôlées."}
    return {"relues": relues, "a_verifier": douteuses, "note_id": str(note_id),
            "message": f"{relues} page(s) contrôlée(s), {douteuses} à vérifier"}


@register(TYPE)
async def handler_relecture(ctx: JobContext) -> dict:
    return await relire(uuid.UUID(ctx.parametres["note_id"]), progres=ctx.report, arret=lambda: ctx.cancelled)


async def planifier(db: AsyncSession, quand: datetime) -> int:
    """Met en file le contrôle des notes lues (y compris celles d'avant ce contrôle). Après un échec, on attend
    une demi-heure. Le commit reste à l'appelant."""
    from models.job import Job
    from services import job_worker
    occupees = {(p or {}).get("note_id") for p in (await db.execute(select(Job.parametres).where(Job.type == TYPE, or_(
        Job.statut.in_(("pending", "running")),
        and_(Job.statut.in_(("failed", "cancelled")), Job.created_at > quand - DELAI_APRES_ECHEC))))).scalars()}
    n = 0
    for note in (await db.execute(select(RemarkableNote).where(RemarkableNote.statut == "transcrite", exists().where(
            RemarkablePage.note_id == RemarkableNote.id, A_RELIRE)).limit(50))).scalars().all():
        if str(note.id) not in occupees:
            await job_worker.enqueue(db, TYPE, {"note_id": str(note.id), "cible": note.nom})
            n += 1
    return n
