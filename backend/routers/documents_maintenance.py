"""
Router Documents — maintenance : relances IA (enrichissement, vectorisation, analyse), texte dormant,
compteurs, purge des doublons.

Découpé de routers/documents.py (plan cohérence-structure, étape 14, lot D) : chemins inchangés.
⚠️ Enregistré AVANT routers/documents.py dans main.py.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from database import get_db
from utils.sql_like import motif_like as _motif_like
from logger import get_logger
from models.document import Document
from models.job import Job
from services.documents_maintenance import (
    AVEC_TEXTE as _AVEC_TEXTE, SANS_TEXTE as _SANS_TEXTE,
    a_reenrichir as _a_reenrichir, a_vectoriser as _a_vectoriser, compte as _compte,
    en_echec_repete as _en_echec_repete, scope_filter as _scope_filter, select_leger as _select_leger,
    texte_dormant as _texte_dormant,
)
from services.job_handlers import ECHECS_ENRICH_MAX, TYPES_ENRICH


log = get_logger(__name__)
router = APIRouter()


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


# Nombre maximal de documents écartés détaillés dans UNE ligne de journal (le total reste exact).
_ECARTES_DETAILLES = 50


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
