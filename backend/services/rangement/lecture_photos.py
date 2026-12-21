"""
Lecture des photos (étape 2) et de l'année des documents (étape 3) — plan docs/plan-metadonnees-en-masse.md.
=======================================================================================================================
Une fois par nuit, à `photos_lecture_heure` (02:30, heure de Paris), pour au plus `photos_lecture_plafond` photos
(0 = coupé) et `DUREE_MAX_S`. Ni Tika, ni IA, ni GPU, et AUCUNE écriture sur le NAS.

- Photo déjà lue par Tika : ses métadonnées sont en base, le NAS n'est pas sollicité. Une copie reçoit ainsi la date
  et la position de son original, dont elle a repris les métadonnées.
- Les autres : quelques Ko du début du fichier (`entete_photo`), avec UNE session SMB par partage.
- Les DOCUMENTS (PDF, Word…) passent avant les photos, et sans le NAS : leur date se lit dans le texte déjà en base.
- Le partage `photo` passe en premier (décision D6). Les partages de pochettes et d'affiches sont ignorés.
- Fichier refusé ou disparu : son nom et son dossier servent quand même ; l'en-tête sera retenté dans `RETENTER_JOURS`.
- Coupure : rien n'est enregistré pour la photo, et au bout de `COUPURES_MAX` de suite le partage est laissé jusqu'à
  la nuit suivante. On ne martèle pas un NAS absent.
- À la fin, le lieu se déduit de ce qui est en base (`lieux_photos`, étape 5).
- Reprise : `entete_empreinte` dit quelle version du fichier a été lue. Un fichier changé ou déplacé est relu.
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from smb.smb_structs import OperationFailure
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects import postgresql, sqlite

from logger import get_logger
from models.document import Document
from models.document_infos import DocumentInfos
from models.job import Job
from services import job_worker, runtime_config, smb_chemins
from services.rangement import entete_photo, infos_documents, lieux_photos, noms_documents
from services.rangement.entete_photo import Entete
from services.rangement.infos_documents import Valeur
from services.rattrapage_nuit import maintenant_local, passage_du
from utils.sql_like import commence_par

log = get_logger(__name__)

JOB = "photos_entetes"
EXTENSIONS = ("jpg", "jpeg", "heic", "heif")
PARTAGE_D_ABORD = "photo"
#: Partages multimédia du NAS : leurs images sont des pochettes et des affiches (« 2005 - Album/cover.jpg »).
PARTAGES_IGNORES = frozenset({"music", "video"})
PLAFOND_DEFAUT = 60_000
PLAFOND_MAX = 200_000
DUREE_MAX_S = 3 * 3600
LOT = 200
LOT_DOCUMENTS = 500
#: Le début d'un document porte sa date ; plus loin, ce sont celles dont il parle.
TEXTE_LU = 3_000
RETENTER_JOURS = 30
COUPURES_MAX = 5


class Refuse(Exception):
    """Le fichier est absent ou refusé : lui seul est en cause."""


class Coupure(Exception):
    """Le partage n'a pas répondu."""


def lire_plafond(valeur: str | None) -> int:
    """Photos par nuit, borné [0, PLAFOND_MAX] ; illisible → défaut. 0 = coupé. PURE."""
    try:
        return max(0, min(int(valeur), PLAFOND_MAX)) if valeur not in (None, "") else PLAFOND_DEFAUT
    except (TypeError, ValueError):
        return PLAFOND_DEFAUT


# --------------------------------------------------------------------------- #
# Quelles photos                                                               #
# --------------------------------------------------------------------------- #
def _partage(chemin: str) -> str:
    c = smb_chemins.decouper(chemin)
    return c.partage.casefold() if c else ""


def est_document():
    """Un document de bureau dont la GED a lu le texte (condition SQL)."""
    return and_(Document.extension.in_(sorted(noms_documents.EXTENSIONS)), Document.statut.in_(("extracted", "enriched")),
                Document.texte_extrait.is_not(None))


async def documents_a_lire(db, prefixe: str | None = None) -> list:
    """Les documents dont le texte n'a pas encore donné de date, ou a changé depuis. Aucun accès au NAS."""
    I = DocumentInfos  # noqa: E741
    q = (select(Document.id, Document.chemin).outerjoin(I, I.document_id == Document.id)
         .where(est_document(), or_(I.document_id.is_(None), I.entete_empreinte.is_(None),
                                    I.entete_empreinte != Document.hash_sha256)).order_by(Document.chemin))
    if prefixe:
        q = q.where(commence_par(Document.chemin, prefixe.rstrip("/") + "/"))
    return [i for i, chemin in (await db.execute(q)).all() if _partage(chemin) not in PARTAGES_IGNORES]


async def a_lire(db, maintenant: datetime, prefixe: str | None = None) -> list:
    """Les identifiants des photos jamais lues, changées depuis, ou refusées il y a longtemps. Dans l'ordre :
    celles que Tika a lues (rien à demander au NAS), le partage `photo`, puis dossier par dossier."""
    I = DocumentInfos  # noqa: E741
    q = (
        select(Document.id, Document.chemin, Document.date_derniere_extraction)
        .outerjoin(I, I.document_id == Document.id)
        .where(Document.extension.in_(EXTENSIONS), Document.statut != "absent",
               or_(I.document_id.is_(None),
                   and_(I.entete_empreinte.is_(None),
                        or_(I.entete_lu_le.is_(None), I.entete_lu_le < maintenant - timedelta(days=RETENTER_JOURS))),
                   I.entete_empreinte != Document.hash_sha256)))
    if prefixe:
        q = q.where(commence_par(Document.chemin, prefixe.rstrip("/") + "/"))
    lignes = (await db.execute(q)).all()
    gardees = [(extrait is None, _partage(chemin) != PARTAGE_D_ABORD, chemin, i) for i, chemin, extrait in lignes
               if _partage(chemin) not in PARTAGES_IGNORES]
    return [x[-1] for x in sorted(gardees, key=lambda x: x[:3])]


# --------------------------------------------------------------------------- #
# Lire les fichiers                                                            #
# --------------------------------------------------------------------------- #
async def _ouvrir_smb(hote: str, partage: str) -> Any:
    """La session du partage, avec le compte de la source GED qui le lit."""
    from database import AsyncSessionLocal
    from services import crypto
    from services.smb_session import SessionSmb
    from services.sources_partages import source_lectrice
    async with AsyncSessionLocal() as db:
        src = await source_lectrice(db, hote, partage)
        if src is None:
            raise Coupure("aucune source ne lit ce partage")
        secret = crypto.decrypt(src.secret_chiffre) if src.secret_chiffre else None
        return SessionSmb(hote, partage, src.identifiant, secret, src.domaine)


class Lecteurs:
    """Une session par partage pour toute la passe, ouverte à la première photo à y lire."""

    def __init__(self, ouvrir: Callable[[str, str], Awaitable[Any]] | None = None) -> None:
        self._ouvrir = ouvrir or _ouvrir_smb
        self._sessions: dict[tuple[str, str], Any] = {}
        self._coupures: Counter = Counter()
        self.octets = 0

    @property
    def abandonnes(self) -> list[str]:
        return sorted(p for (_, p), n in self._coupures.items() if n >= COUPURES_MAX)

    async def entete(self, chemin: str) -> Entete:
        c = smb_chemins.decouper(chemin)
        if c is None:
            return await self._local(chemin)
        cle = (c.hote, c.partage)
        if self._coupures[cle] >= COUPURES_MAX:
            raise Coupure(c.partage)
        try:
            session = self._sessions.get(cle)
            if session is None:
                session = await self._ouvrir(*cle)
                await session.__aenter__()
                self._sessions[cle] = session
            entete, octets = await entete_photo.lire_entete(lambda d, n: session.lire(c.rel, d, n))
        except (OperationFailure, ValueError) as exc:      # refus du NAS sur CE fichier, chemin impossible
            self._coupures[cle] = 0
            raise Refuse(type(exc).__name__) from exc
        except Exception as exc:  # noqa: BLE001 — réseau : la session a déjà retenté une fois
            self._coupures[cle] += 1
            if self._coupures[cle] >= COUPURES_MAX:
                log.warning("Lecture des photos : partage laissé jusqu'à la nuit prochaine", partage=c.partage,
                            erreur=type(exc).__name__)
            raise Coupure(c.partage) from exc
        self._coupures[cle] = 0
        self.octets += octets
        return entete

    async def _local(self, chemin: str) -> Entete:
        def morceau(depuis: int, longueur: int) -> bytes:
            with Path(chemin).open("rb") as f:
                f.seek(depuis)
                return f.read(longueur)
        try:
            entete, octets = await entete_photo.lire_entete(lambda d, n: asyncio.to_thread(morceau, d, n))
        except (OSError, ValueError) as exc:
            raise Refuse(type(exc).__name__) from exc
        self.octets += octets
        return entete

    async def fermer(self) -> None:
        for session in self._sessions.values():
            try:
                await session.__aexit__(None, None, None)
            except Exception:  # noqa: BLE001 — fermer une connexion morte ne doit rien casser
                pass
        self._sessions.clear()


# --------------------------------------------------------------------------- #
# Enregistrer                                                                  #
# --------------------------------------------------------------------------- #
def _poser(infos: DocumentInfos, champ: str, nouvelle: Valeur | None) -> None:
    """Écrit la valeur si les règles le permettent ; retire une proposition que plus rien n'appuie (fichier déplacé)."""
    etat = getattr(infos, f"{champ}_etat")
    actuelle = Valeur(getattr(infos, f"{champ}_valeur"), getattr(infos, f"{champ}_source"), etat,
                      infos.date_precision if champ == "date" else None) if etat else None
    if nouvelle is None:
        if not infos_documents.peut_retirer(actuelle):
            return
    elif not infos_documents.peut_ecrire(actuelle, nouvelle):
        return
    for attribut in ("valeur", "source", "etat", "note"):
        setattr(infos, f"{champ}_{attribut}", getattr(nouvelle, attribut, None))
    if champ == "date":
        infos.date_precision = nouvelle.precision if nouvelle else None


def appliquer(infos: DocumentInfos, nom: str, chemin: str, empreinte: str, entete: Entete | None,
              maintenant: datetime) -> None:
    """`entete` None = fichier refusé : on garde ce que l'appareil avait dit, et on retentera."""
    if entete is not None:
        infos.latitude, infos.longitude, infos.prise_le = entete.latitude, entete.longitude, entete.prise
    _poser(infos, "date", infos_documents.decider_date(entete.prise if entete else None, nom, chemin, maintenant))
    _poser(infos, "evenement", infos_documents.decider_evenement(chemin, maintenant))
    infos.entete_lu_le = datetime.now(timezone.utc)
    infos.entete_empreinte = empreinte if entete is not None else None


async def assurer_lignes(db, modele, ids) -> set:
    """Crée les lignes manquantes de `modele` (une par document), sans se heurter à qui en crée au même moment : la
    lecture de nuit et une saisie en masse passent toutes deux ici. Rend les documents dont la ligne vient de naître."""
    creer = (postgresql if db.get_bind().dialect.name == "postgresql" else sqlite).insert
    voulus, nees = sorted(ids), set()          # toujours le même ordre : deux passes ne se bloquent pas l'une l'autre
    for n in range(0, len(voulus), LOT_DOCUMENTS):
        nees.update((await db.execute(
            creer(modele).values([{"document_id": i} for i in voulus[n:n + LOT_DOCUMENTS]])
            .on_conflict_do_nothing(index_elements=["document_id"]).returning(modele.document_id))).scalars())
    return nees


async def _lot(fabrique, ids: list, lecteurs: Lecteurs, maintenant: datetime, bilan: Counter, arret) -> None:
    async with fabrique() as db:
        docs = (await db.execute(select(Document.id, Document.nom, Document.chemin, Document.hash_sha256,
                                        Document.tika_metadata).where(Document.id.in_(ids)))).all()
    par_id = {d.id: d for d in docs}
    lues: dict = {}
    for i in ids:                                   # dans l'ordre demandé : dossier par dossier
        d = par_id.get(i)
        if d is None or arret():
            continue
        if isinstance(d.tika_metadata, dict) and d.tika_metadata:
            lues[i] = entete_photo.entete_de_tika(d.tika_metadata)
            bilan["deja_en_base"] += 1
            continue
        try:
            lues[i] = await lecteurs.entete(d.chemin)
            bilan["lues_sur_le_nas"] += 1
        except Refuse:
            lues[i] = None
            bilan["refusees"] += 1
        except Coupure:
            bilan["coupures"] += 1
    if not lues:
        return
    # Le NAS est lu hors transaction. Ici, court : la fiche a pu disparaître, une personne a pu saisir entre-temps.
    async with fabrique() as db:
        vivantes = set((await db.execute(select(Document.id).where(Document.id.in_(list(lues))))).scalars())
        await assurer_lignes(db, DocumentInfos, vivantes)
        connues = {x.document_id: x for x in (await db.execute(
            select(DocumentInfos).where(DocumentInfos.document_id.in_(list(lues))).order_by(DocumentInfos.document_id)
            .with_for_update())).scalars()}
        for i, entete in lues.items():
            infos = connues.get(i)
            if infos is None:           # la fiche a disparu entre-temps
                continue
            d = par_id[i]
            appliquer(infos, d.nom, d.chemin, d.hash_sha256, entete, maintenant)
            bilan["traitees"] += 1
            bilan[f"date_{infos.date_etat or 'inconnue'}"] += 1
            bilan["avec_position"] += infos.latitude is not None
            bilan["evenement_propose"] += infos.evenement_etat == "proposee"
            if entete is not None and entete.prise is not None:
                bilan["avec_prise_de_vue"] += 1
        await db.commit()


async def _lot_documents(fabrique, ids: list, maintenant: datetime, bilan: Counter) -> None:
    async with fabrique() as db:
        docs = (await db.execute(select(Document.id, Document.nom, Document.chemin, Document.hash_sha256,
                                        func.substr(Document.texte_extrait, 1, TEXTE_LU).label("texte"))
                                 .where(Document.id.in_(ids)))).all()
        await assurer_lignes(db, DocumentInfos, [d.id for d in docs])
        connues = {x.document_id: x for x in (await db.execute(
            select(DocumentInfos).where(DocumentInfos.document_id.in_(ids)).order_by(DocumentInfos.document_id)
            .with_for_update())).scalars()}
        for d in docs:
            infos = connues[d.id]
            _poser(infos, "date", infos_documents.decider_date_document(d.texte, d.nom, d.chemin, maintenant))
            infos.entete_lu_le, infos.entete_empreinte = datetime.now(timezone.utc), d.hash_sha256
            bilan["documents"] += 1
            bilan["documents_dates"] += infos.date_etat is not None
        await db.commit()


async def lire(fabrique, plafond: int, *, prefixe: str | None = None, ouvrir=None,
               arret: Callable[[], bool] = lambda: False,
               avancer: Callable[[int, int], Awaitable[None]] | None = None, duree_max: float = DUREE_MAX_S) -> dict:
    """Une passe, sur tout ou sous `prefixe`. Rend le bilan chiffré.
    `fabrique` : sessions de base ; `arret` : la tâche est-elle annulée ?"""
    debut, maintenant = time.monotonic(), maintenant_local()

    def fini() -> bool:
        return arret() or time.monotonic() - debut > duree_max

    async with fabrique() as db:
        documents = await documents_a_lire(db, prefixe)
        toutes = await a_lire(db, maintenant, prefixe)
    ids, bilan, lecteurs = toutes[:max(0, plafond)], Counter(), Lecteurs(ouvrir)
    for n in range(0, len(documents), LOT_DOCUMENTS):
        if fini():
            break
        await _lot_documents(fabrique, documents[n:n + LOT_DOCUMENTS], maintenant, bilan)
    try:
        for n in range(0, len(ids), LOT):
            if fini():
                break
            await _lot(fabrique, ids[n:n + LOT], lecteurs, maintenant, bilan, fini)
            if avancer is not None:
                await avancer(min(n + LOT, len(ids)), len(ids))
    finally:
        await lecteurs.fermer()
    # Quelques secondes, même si la nuit a été trop courte pour tout lire.
    bilan += await lieux_photos.completer(fabrique, EXTENSIONS, lambda c: _partage(c) in PARTAGES_IGNORES, maintenant,
                                          prefixe, arret)
    return {**bilan, "restantes": len(toutes) - bilan["traitees"], "octets_lus": lecteurs.octets,
            "partages_laisses": lecteurs.abandonnes, "duree_s": round(time.monotonic() - debut)}


@job_worker.register(JOB)
async def _handler(ctx: job_worker.JobContext) -> dict:
    from database import AsyncSessionLocal

    plafond = lire_plafond(ctx.parametres.get("plafond") or runtime_config.effective("photos_lecture_plafond"))
    await ctx.report(1, "Date des documents, puis des photos…")

    async def avancer(fait: int, total: int) -> None:
        await ctx.report(1 + 98 * fait // max(1, total), f"{fait} photos sur {total}")

    bilan = await lire(AsyncSessionLocal, plafond, prefixe=ctx.parametres.get("prefixe"),
                       arret=lambda: ctx.cancelled, avancer=avancer)
    log.info("Lecture des photos terminée", **bilan)
    return {"ok": True, **bilan}


async def planifier() -> str | None:
    """Enfile la lecture si elle est due. Rend l'identifiant du job créé, ou None."""
    from sqlalchemy import text

    from database import AsyncSessionLocal, engine

    heure = runtime_config.lire_heure(runtime_config.effective("photos_lecture_heure"))
    if heure is None or lire_plafond(runtime_config.effective("photos_lecture_plafond")) == 0:
        return None
    async with AsyncSessionLocal() as db:
        # Un seul enfilement même si plusieurs process font tourner le planificateur.
        if engine.dialect.name.startswith("postgres") and not (await db.execute(
                text("SELECT pg_try_advisory_xact_lock(hashtext('photos_entetes'))"))).scalar():
            return None
        # « Lire maintenant » sur un dossier (`prefixe`) ne tient pas lieu de passage de la nuit.
        dernier = next((quand for quand, p in await db.execute(
            select(Job.created_at, Job.parametres).where(Job.type == JOB).order_by(Job.created_at.desc()).limit(50))
            if not (p or {}).get("prefixe")), None)
        if dernier is not None and dernier.tzinfo is None:
            dernier = dernier.replace(tzinfo=timezone.utc)   # SQLite (tests) : dates naïves = UTC
        if not passage_du(maintenant_local(), heure, dernier):
            await db.rollback()
            return None
        job_id = await job_worker.enqueue(db, JOB, {"cible": "date et lieu des photos"})
        await db.commit()
    log.info("Lecture des photos planifiée", job_id=job_id)
    return job_id
