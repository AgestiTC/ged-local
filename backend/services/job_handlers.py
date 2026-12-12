"""
Handlers de jobs — tâches réelles exécutées par le worker durable
=================================================================
Chaque handler est enregistré par type via `@job_worker.register(...)`. Ce module est
importé au démarrage (main.py) pour peupler le registre avant le lancement du worker.

Les imports lourds (extraction, ollama…) sont faits **à l'intérieur** des handlers pour
éviter tout cycle d'import au chargement.
"""

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select

from database import AsyncSessionLocal
from logger import get_logger
from models.document import Document
from models.embedding import Embedding
from models.job import Job
from models.metadata import MetadonneeIA
from models.version import Version
from services.job_worker import JobContext, register

log = get_logger(__name__)

# Au-delà de ce nombre d'échecs `enrich`, un document n'est plus relancé par le lot « Relancer
# l'IA » : il échoue pour une raison qui ne passera pas d'un clic à l'autre (texte illisible,
# modèle inadapté…). Partagé avec `routers/documents.py`.
ECHECS_ENRICH_MAX = 3

# Types de job de l'étape « enrichissement » : le nouveau et l'ancien nom (les deux comptent dans les
# échecs répétés, les gardes anti-doublon et les compteurs, le temps que la file d'avant se vide).
TYPES_ENRICH = ("ia_enrich", "enrich")


def _iso_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


async def _journaliser_si_echec_repete(db, doc: Document) -> None:
    """
    Journalise nom + chemin d'un document qui atteint `ECHECS_ENRICH_MAX` échecs `enrich` — sans
    eux, retrouver le fichier en cause imposait de croiser l'id à la main dans la base. Le job
    courant n'est pas encore marqué « failed » (le worker le fera après le raise) : d'où le +1.
    Best effort : un comptage en erreur ne doit pas masquer le vrai motif d'échec du job.
    """
    try:
        precedents = (await db.execute(
            select(func.count()).select_from(Job).where(
                Job.type.in_(TYPES_ENRICH), Job.statut == "failed", Job.document_id == doc.id)
        )).scalar() or 0
    except Exception as exc:  # noqa: BLE001
        log.debug("Comptage des échecs enrich impossible", document_id=str(doc.id), erreur=str(exc))
        return
    if precedents + 1 >= ECHECS_ENRICH_MAX:
        log.warning("Document en échec répété — plus relancé par « Relancer l'IA »",
                    document_id=str(doc.id), nom=doc.nom, chemin=doc.chemin,
                    nb_echecs=precedents + 1, longueur_texte=len(doc.texte_extrait or ""))


def _document_id(ctx: JobContext) -> str:
    doc_id = ctx.parametres.get("document_id") or (str(ctx.document_id) if ctx.document_id else None)
    if not doc_id:
        raise ValueError("document_id manquant")
    return doc_id


def _params_suite(ctx: JobContext, doc: Document, **extra) -> dict:
    """Paramètres du job suivant : même document, même fil d'audit (`correlation_id`), même
    propriétaire, et le nom du document pour l'écran « Tâches » — jamais de contenu."""
    params = {"document_id": str(doc.id), "cible": doc.nom}
    for cle in ("correlation_id", "proprietaire"):
        if ctx.parametres.get(cle):
            params[cle] = ctx.parametres[cle]
    params.update(extra)
    return params


def _verrou_document(doc_uuid):
    """Verrou de la ligne du document : FOR NO KEY UPDATE (sérialise sans bloquer les clés étrangères)."""
    return select(Document.id).where(Document.id == doc_uuid).with_for_update(key_share=True)


async def enfiler_suivant(db, type_job: str, doc_id, params: dict | None = None) -> str | None:
    """
    Met en file l'étape SUIVANTE d'un document (plan lots IA, étape 3). À appeler dans la session
    et la transaction qui écrivent le résultat de l'étape courante, AVANT le commit : le résultat et
    sa suite sont validés ensemble, ou pas du tout.

    Rejouable sans doublon : la ligne du document est verrouillée (`FOR UPDATE`, ce qui sérialise
    deux process qui chaîneraient en même temps) et aucun job n'est créé s'il en existe déjà un
    `pending` de la même ÉTAPE (le nouveau nom comme l'ancien : `enrich` vaut `ia_enrich`). Un job
    `running` n'empêche rien : il travaille sur l'état d'avant, et une nouvelle version arrivée
    pendant son exécution doit être retraitée. Un job encore `pending` reçoit `embed` / `version_id`
    demandés après coup, pour qu'une nouvelle version n'y perde pas son résumé des changements.
    Renvoie l'id du job créé, ou None (déjà en file, ou document disparu).
    """
    from services import job_worker

    params = dict(params or {})
    doc_uuid = uuid.UUID(str(doc_id))
    if not (await db.execute(_verrou_document(doc_uuid))).first():
        log.info("Étape suivante ignorée — document disparu", document_id=str(doc_uuid), type=type_job)
        return None
    etape = job_worker.etape_de(type_job)
    memes_types = sorted(job_worker.TYPES_ETAPE[etape]) if etape else [type_job]
    actif = (await db.execute(
        select(Job).where(Job.document_id == doc_uuid, Job.type.in_(memes_types),
                          Job.statut == "pending").order_by(Job.created_at).limit(1)
    )).scalars().first()
    if actif is not None:
        fusion = dict(actif.parametres or {})
        if params.get("embed") and not fusion.get("embed"):
            fusion["embed"] = True
        if params.get("version_id") and not fusion.get("version_id"):
            fusion["version_id"] = params["version_id"]
        if fusion != (actif.parametres or {}):
            actif.parametres = fusion
        return None
    params["document_id"] = str(doc_uuid)
    return await job_worker.enqueue(db, type_job, params, document_id=doc_uuid)


async def _a_des_embeddings(db, doc_id) -> bool:
    return bool((await db.execute(select(Embedding.id).where(Embedding.document_id == doc_id).limit(1))).first())


async def _propager_aux_copies(db, doc: Document) -> int:
    """
    Donne la fiche IA de l'original aux copies (`doublon_de == doc.id`) qui n'en ont PAS encore :
    elles partagent son contenu, une seule analyse suffit. Une copie qui possède déjà une fiche n'est
    JAMAIS touchée — ni son niveau de confidentialité (pas de déclassement silencieux), ni ses
    corrections manuelles, ni ses tags de dossier. Les copies servies passent `enriched`.
    Renvoie le nombre de copies remplies.
    """
    meta = (await db.execute(select(MetadonneeIA).where(MetadonneeIA.document_id == doc.id))).scalar_one_or_none()
    if meta is None:
        return 0
    copies = (await db.execute(
        select(Document).where(Document.doublon_de == doc.id)
        .where(~select(MetadonneeIA.id).where(MetadonneeIA.document_id == Document.id).exists())
    )).scalars().all()
    for copie in copies:
        champs = dict(categorie=meta.categorie, sous_categorie=meta.sous_categorie,
                      tags=list(meta.tags or []), resume=meta.resume, langue=meta.langue,
                      mots_cles=meta.mots_cles, niveau_confidentialite=meta.niveau_confidentialite or "normal",
                      modele_utilise=meta.modele_utilise)
        # ⚠️ Jamais `entites=None` : SQLAlchemy l'écrirait en JSON `null`, que le déclencheur de
        # recherche refuse (visible seulement sur PostgreSQL). Absent = NULL SQL.
        if meta.entites is not None:
            champs["entites"] = meta.entites
        db.add(MetadonneeIA(document_id=copie.id, **champs))
        if copie.statut != "catalogued":
            copie.statut = "enriched"
    if copies:
        await db.flush()
    return len(copies)


async def _resume_des_changements(service, db, version_id: str, texte: str) -> None:
    """Résumé des changements d'une nouvelle version, calculé ICI (même modèle que l'enrichissement).
    L'ancien résumé attend dans la ligne de version, sous `MARQUE_ANCIEN_RESUME` (cf. extraction.py)."""
    from services.extraction import MARQUE_ANCIEN_RESUME
    try:
        version = await db.get(Version, uuid.UUID(version_id))
    except ValueError:
        version = None
    if version is None:
        return
    brut = version.diff_resume or ""
    if brut.strip() and not brut.startswith(MARQUE_ANCIEN_RESUME):
        return      # résumé déjà produit (rejeu après plantage) : on ne l'écrase pas
    ancien = brut[len(MARQUE_ANCIEN_RESUME):] if brut.startswith(MARQUE_ANCIEN_RESUME) else None
    await service._generate_diff_resume(version, ancien, texte, db)
    if (version.diff_resume or "").startswith(MARQUE_ANCIEN_RESUME):
        version.diff_resume = None     # le résumé n'a pas pu être produit : ne pas laisser la marque


@register("ia_enrich")
async def handler_ia_enrich(ctx: JobContext) -> dict:
    """
    Étape « enrichissement » (modèle d'enrichissement) : résumé, catégorie, tags, entités d'un
    document à partir de son texte déjà extrait. Paramètres : `document_id`, `embed` (vrai = le
    texte vient de changer, les vecteurs sont à refaire), `version_id` (résumé des changements).

    Suite : `ia_embed` si `embed` OU si le document n'a aucun embedding, et seulement pour un
    original (une copie n'est jamais vectorisée). Une réponse inexploitable met quand même la
    suite en file (le texte est là, la recherche sémantique n'a pas à attendre l'IA) puis lève ;
    une exception technique ne met rien en file. Sert aussi l'ancien type `enrich`.
    """
    from services.extraction import ExtractionService
    from services.ollama_service import OllamaService

    doc_id = _document_id(ctx)
    embed = bool(ctx.parametres.get("embed"))
    version_id = ctx.parametres.get("version_id")

    await ctx.report(15, "Chargement du document…")
    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, uuid.UUID(doc_id))
        if not doc:
            raise ValueError("Document introuvable")
        if not (doc.texte_extrait or "").strip():
            raise ValueError("Aucun texte à analyser (média ou extraction vide)")

        await ctx.report(30, "Analyse IA en cours…")
        texte = doc.texte_extrait
        service = ExtractionService(None, OllamaService(), None)  # _enrich n'utilise que l'IA
        # Incident passager (délai dépassé, 504…) : `EchecPassager`, le worker reporte le job (étape 5).
        ok = await service._enrich(doc, texte, db, lever_passager=True)
        # Le texte a-t-il changé pendant l'appel IA (nouvelle version) ? La fiche calculée porte sur
        # l'ancien texte : pas de « enriched », pas de suite ; l'`ia_enrich` mis en file par la nouvelle
        # version (un job `running` n'empêche plus d'en créer un) refera le travail.
        await db.refresh(doc, ["texte_extrait"])
        if doc.texte_extrait != texte:
            doc.statut = "extracted"
            await db.commit()
            log.info("Job ia_enrich — texte modifié pendant l'analyse, fiche non validée", document_id=doc_id)
            return {"ok": True, "statut": "extracted", "document_id": doc_id, "texte_modifie": True,
                    "job_suivant": None}
        if ok and version_id:
            await _resume_des_changements(service, db, version_id, texte)
        doc.statut = "enriched" if ok else "extracted"
        if ok:
            await _propager_aux_copies(db, doc)

        suivant = None
        if doc.doublon_de is None and (embed or not await _a_des_embeddings(db, doc.id)):
            suivant = await enfiler_suivant(db, "ia_embed", doc.id, _params_suite(ctx, doc))
        # Scan arrivé dans la boîte : l'IA locale le reconnaît et le nomme dès maintenant (phase 5.2).
        # Dans un point de reprise : un incident ici ne doit pas faire perdre la fiche qu'on vient de calculer.
        try:
            async with db.begin_nested():
                await proposer_si_scan_de_la_boite(db, doc)
        except Exception as e:  # noqa: BLE001
            log.warning("Proposition de rangement du scan non demandée", document_id=doc_id, erreur=str(e))
        await db.commit()
        statut = doc.statut

        if not ok:
            await _journaliser_si_echec_repete(db, doc)

    # Échec VISIBLE dans « Tâches » : avant, un enrichissement vide finissait « completed »
    # (`ok: false` enfoui dans le résultat) et le compteur « Restant » restait figé sans explication.
    if not ok:
        raise RuntimeError("L'IA n'a produit aucune catégorie exploitable (modèle indisponible, "
                           "réponse vide ou document trop long pour le contexte d'Ollama)")
    log.info("Job ia_enrich terminé", document_id=doc_id, ok=ok, job_suivant=suivant)
    return {"ok": ok, "statut": statut, "document_id": doc_id, "job_suivant": suivant}


def _service_embeddings():
    """Service d'embeddings (point d'extension des tests : aucun appel réseau n'y est fait)."""
    from services.embedding_service import EmbeddingService
    from services.ollama_service import OllamaService
    return EmbeddingService(OllamaService())


@register("ia_embed")
async def handler_ia_embed(ctx: JobContext) -> dict:
    """
    Étape « embeddings » (modèle d'embedding) : vectorise le texte d'un document. Ne vectorise ni
    une copie (elle suit son original) ni un document sans texte. N'écrit aucun statut.

    Le calcul (appels Ollama, parfois longs) se fait SANS session ouverte ni verrou ; le
    remplacement des vecteurs tient ensuite dans une transaction courte (verrou du document,
    suppression des anciens vecteurs, insertion). Un calcul en échec laisse les anciens vecteurs.
    """
    doc_id = _document_id(ctx)
    await ctx.report(15, "Chargement du document…")
    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, uuid.UUID(doc_id))
        if not doc:
            raise ValueError("Document introuvable")
        if doc.doublon_de is not None:
            return {"ok": True, "document_id": doc_id, "ignore": "copie"}
        texte = doc.texte_extrait or ""
    if not texte.strip():
        return {"ok": True, "document_id": doc_id, "ignore": "sans_texte"}

    await ctx.report(30, "Calcul des vecteurs…")
    service = _service_embeddings()
    lignes = await service.calculer(texte)

    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, uuid.UUID(doc_id))
        if not doc or doc.doublon_de is not None:
            return {"ok": True, "document_id": doc_id, "ignore": "copie" if doc else "disparu"}
        if (doc.texte_extrait or "") != texte:
            raise RuntimeError("Le texte du document a changé pendant le calcul des vecteurs — à relancer")
        n = await service.remplacer(doc_id, lignes, db)
        await db.commit()
    log.info("Job ia_embed terminé", document_id=doc_id, nb_chunks=n)
    return {"ok": True, "document_id": doc_id, "nb_chunks": n}


@register("dossier_indexer")
async def handler_dossier_indexer(ctx: JobContext) -> dict:
    """
    « Indexer ce dossier » (plan GED-dossiers, lot 1) : vecteurs des ressources du dossier et de ses
    sous-dossiers, par l'IA LOCALE (modèle d'embedding). Aucune sortie réseau : tout le texte est en
    base. Une ressource déjà indexée avec son texte actuel n'est pas recalculée. Classe GPU, mais
    INTERACTIVE : quelques dizaines de textes courts qu'on attend devant l'écran (ni la plage de nuit
    des lots ni la Pause IA ne la retiennent). Les ~12 000 épisodes du lot 2 seront, eux, un lot.
    """
    from services import ressources_ged
    dossier_id = uuid.UUID(str(ctx.parametres["dossier_id"]))
    await ctx.report(5, "Lecture des ressources…")
    return await ressources_ged.indexer_dossier(
        dossier_id, _service_embeddings(), AsyncSessionLocal,
        report=lambda p, m: ctx.report(p, m), annule=lambda: ctx.cancelled)


@register("dossier_episodes")
async def handler_dossier_episodes(ctx: JobContext) -> dict:
    """
    « Lire les flux et indexer les épisodes » (plan GED-dossiers, lot 2) : lit le flux de chaque podcast
    du dossier (sortie réseau CONFIRMÉE à l'écran : seule l'URL du flux sort), garde les épisodes sans
    doublon, puis met en file l'indexation de leurs titres — un lot, qui attend la Pause IA et la nuit.
    """
    from services import episodes_ged, job_worker
    dossier_id = uuid.UUID(str(ctx.parametres["dossier_id"]))
    await ctx.report(2, "Lecture des flux…")
    res = await episodes_ged.lire_flux_dossier(dossier_id, AsyncSessionLocal,
                                               report=lambda p, m: ctx.report(p, m), annule=lambda: ctx.cancelled)
    if ctx.cancelled:   # lecture annulée : on ne lance pas de travail GPU derrière
        return res
    async with AsyncSessionLocal() as db:
        res["indexation_job_id"] = await episodes_ged.indexation_en_attente(db, dossier_id) or await job_worker.enqueue(
            db, "dossier_episodes_indexer", {k: v for k, v in ctx.parametres.items() if k in ("dossier_id", "cible")})
        await db.commit()
    return res


@register("dossier_episodes_indexer")
async def handler_dossier_episodes_indexer(ctx: JobContext) -> dict:
    """
    Vecteurs des titres d'épisodes d'un dossier (plan GED-dossiers, lot 2), par paquets. Un LOT (classe
    GPU, non interactif) : le worker ne le démarre ni en Pause IA ni hors de la plage de nuit, et s'il
    est retenu EN COURS de route, il s'arrête proprement et se remet en file — la suite partira seule.
    """
    from services import episodes_ged, job_worker, runtime_config
    dossier_id = uuid.UUID(str(ctx.parametres["dossier_id"]))

    def retenu() -> bool:
        return runtime_config.ia_en_pause() or runtime_config.lots_ia_hors_plage()

    res = await episodes_ged.indexer_episodes(
        dossier_id, _service_embeddings(), AsyncSessionLocal, report=lambda p, m: ctx.report(p, m),
        annule=lambda: ctx.cancelled, retenu=retenu)
    if res["arret"] == "pause" and res["reste"]:
        async with AsyncSessionLocal() as db:
            res["suite_job_id"] = await episodes_ged.indexation_en_attente(db, dossier_id) or await job_worker.enqueue(
                db, "dossier_episodes_indexer", dict(ctx.parametres))
            await db.commit()
    return res


@register("extraction")
async def handler_extraction(ctx: JobContext) -> dict:
    """
    Extraction d'un fichier déposé (upload, ZIP) ou relancée (« Relancer l'extraction »), étape 12 du
    plan cohérence-structure. Remplace la BackgroundTask de l'API : le job survit au redémarrage (repris
    par `reprendre_orphelins`) et le worker en porte le statut. Tika + ClamAV + catalogage ; l'IA suit
    en jobs d'étape (`differer_ia`). Paramètres : `fichier`, `source`, `folder_tag` (facultatif).
    """
    from pathlib import Path

    from services import extraction_factory

    p = ctx.parametres
    chemin = p.get("fichier")
    if not chemin:
        raise ValueError("fichier manquant")
    fichier = Path(chemin)
    if not fichier.exists():
        raise FileNotFoundError(f"Fichier introuvable : {fichier.name}")
    if ctx.cancelled:
        return {"annule": True}
    await ctx.report(progress=5, message=f"Extraction de « {fichier.name} »…")
    resultat = await extraction_factory.extraire_fichier(
        fichier, p.get("source") or "upload", p.get("folder_tag"),
        **({"relance": True} if ctx.document_id is not None else {}))   # job lié à un document = « Relancer »
    if ctx.proprietaire_id and ctx.document_id is None:     # un dépôt (pas « Relancer ») : on voit ce qu'on dépose
        from services import acces_base
        async with AsyncSessionLocal() as db:
            await acces_base.ouvrir_a_l_auteur(db, resultat.get("doc_id"), *(resultat.get("doc_ids") or []))
            await db.commit()
    # Annulation demandée pendant l'extraction : la fiche existe déjà (commit fait), on le dit au worker
    # (statut `cancelled`) en gardant le résultat ; l'extraction elle-même n'est pas interruptible.
    return {"annule": True, **resultat} if ctx.cancelled else resultat


@register("reprise_texte")
async def handler_reprise_texte(ctx: JobContext) -> dict:
    """
    Reprend le texte qu'un document possède déjà dans ses métadonnées Tika (clé non lue par le
    pipeline — Tika 4). Aucun accès au fichier ni à Tika, et AUCUNE IA ici : l'enrichissement puis
    les embeddings suivent comme jobs d'étape (`ia_enrich` avec `embed`). Paramètre : `document_id`.
    """
    from services.extraction_factory import (
        creer_service_extraction as _get_extraction_service,
    )

    doc_id = _document_id(ctx)
    await ctx.report(20, "Reprise du texte…")
    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, uuid.UUID(doc_id))
        if not doc:
            raise ValueError("Document introuvable")
        repris = await _get_extraction_service().reprendre_contenu_stocke(doc, db)
        if repris is None:
            return {"ok": True, "statut": doc.statut, "document_id": doc_id, "rien_a_reprendre": True}
        doc.statut = "extracted"
        suivant = await enfiler_suivant(db, "ia_enrich", doc.id, _params_suite(ctx, doc, embed=True))
        await db.commit()
    return {"ok": True, "statut": "extracted", "document_id": doc_id, "job_suivant": suivant}


# Ancien type de l'enrichissement : même travail, même chaîne.
# Alias gardé (05/12/2026) : des jobs enrich/analyze créés avant le renommage en ia_enrich/ia_contenu
# peuvent subsister en base ; plus aucun code n'en crée ; à retirer avec job_worker.py, documents.py,
# rattrapage_nuit.py, file_ia.py, documents_erreurs.py quand plus aucun job de ces types n'est en file en prod.
register("enrich")(handler_ia_enrich)
handler_enrich = handler_ia_enrich


@register("presentation")
async def handler_presentation(ctx: JobContext) -> dict:
    """Génère un diaporama (slides IA) à partir de documents et le stocke. Résultat : presentation_id."""
    from models.presentation import Presentation
    from services import presentation_service

    doc_ids = ctx.parametres.get("document_ids") or []
    if len(doc_ids) < 2:
        raise ValueError("Sélectionnez au moins 2 documents")

    await ctx.report(20, "Génération des diapositives (IA)…")
    async with AsyncSessionLocal() as db:
        data = await presentation_service.generer_slides(
            doc_ids, db, ctx.parametres.get("consigne"), ctx.parametres.get("model")
        )
        p = Presentation(
            titre=data["titre"], theme=data.get("theme"), slides=data["slides"],
            document_ids=doc_ids, modele_utilise=data.get("modele_utilise"),
        )
        db.add(p)
        await db.flush()
        result = {"presentation_id": str(p.id), "titre": p.titre, "nb_slides": len(data["slides"])}
        await db.commit()

    log.info("Job présentation terminé", presentation_id=result["presentation_id"], nb_slides=result["nb_slides"])
    return result


@register("fill_template")
async def handler_fill_template(ctx: JobContext) -> dict:
    """Remplit un template DOCX avec les infos extraites des documents. Résultat : chemin du fichier."""
    from services.ollama_service import OllamaService
    from services.template_filler import TemplateFiller

    params = ctx.parametres
    if not params.get("template_id"):
        raise ValueError("template_id manquant")

    await ctx.report(25, "Remplissage du modèle (IA)…")
    async with AsyncSessionLocal() as db:
        filler = TemplateFiller(ollama_service=OllamaService())
        chemin = await filler.fill(
            template_id=params["template_id"],
            document_ids=params.get("document_ids") or [],
            instructions=params.get("instructions"),
            model=params.get("model"),
            db=db,
        )

    log.info("Job fill_template terminé", fichier=chemin.name)
    return {"path": str(chemin), "filename": chemin.name}


@register("indexation")
async def handler_indexation(ctx: JobContext) -> dict:
    """
    Indexe un dossier d'une source (local ou SMB) comme tâche durable. Le secret SMB est
    **déchiffré depuis la source** (jamais stocké dans le job). Réutilise la logique
    `index_local`/`index_smb` (barre de progression mémoire UI inchangée) et **miroir** cette
    progression dans le job (progress + message), pour la visibilité/durabilité côté jobs.
    """
    import asyncio

    from models.source import Source
    from services import crypto
    from services import indexation_sources as srcmod

    p = ctx.parametres
    sid = p.get("source_id")
    if not sid:
        raise ValueError("source_id manquant")

    async with AsyncSessionLocal() as db:
        src = await db.get(Source, uuid.UUID(sid))
        if not src:
            raise ValueError("Source introuvable")
        stype = src.type
        chemin_base, hote, identifiant, domaine = src.chemin_base, src.hote, src.identifiant, src.domaine
        try:
            secret = crypto.decrypt(src.secret_chiffre) if src.secret_chiffre else None
        except crypto.CleChangee as e:
            # Clé Fernet changée : on n'indexe pas avec un mot de passe vide, le job échoue clairement.
            raise ValueError("Mot de passe de la source illisible (clé de chiffrement changée) — "
                             "modifie la source et re-saisis le mot de passe.") from e

    # Compteurs de CE job (canal interne au worker, clé = job) — recopiés en base plus bas.
    cle = ctx.job_id
    srcmod.demarrer_progression(cle)

    # Drapeau d'annulation transmis à l'ÉNUMÉRATION SMB (thread non interruptible par task.cancel()).
    import threading
    cancel_event = threading.Event()

    if stype == "local":
        task = asyncio.create_task(
            srcmod.index_local(chemin_base, p.get("chemin", "/"), p.get("recursive", True), cle)
        )
    elif stype == "smb":
        if not p.get("partage"):
            raise ValueError("partage requis pour une source SMB")
        task = asyncio.create_task(
            srcmod.index_smb(hote, p["partage"], p.get("chemin", "/"), identifiant, secret, domaine,
                              cle, cancel_event=cancel_event)
        )
    else:
        raise ValueError(f"type de source inconnu : {stype}")

    # Miroir compteurs → base (throttlé à ~1 s tant que l'indexation tourne) : `details` range
    # {phase, total, fait} dans `jobs.resultat`, que la route de progression lit depuis N'IMPORTE
    # quel process API. On surveille aussi l'annulation : `_index_*` rend la main entre chaque
    # fichier (`await asyncio.sleep(0)`) → le cancel s'y propage ; et `cancel_event` arrête aussi
    # l'ÉNUMÉRATION initiale (walk SMB), qui sinon continuait jusqu'au bout (thread).
    annule = False
    while not task.done():
        if ctx.cancelled:
            cancel_event.set()   # arrête le walk SMB en cours (énumération)
            task.cancel()
            annule = True
            break
        prg = srcmod.lire_progression(cle)
        total, fait, phase = prg.get("total") or 0, prg.get("fait") or 0, prg.get("phase", "enumeration")
        if phase == "enumeration":
            # SMB au fil du parcours : on indexe déjà, sans connaître le total.
            trouves = prg.get("trouves") or 0
            message = (f"Parcours en cours — {fait} traité(s) sur {trouves} trouvé(s)"
                       if trouves else "Énumération des fichiers…")
            await ctx.report(progress=0, message=message,
                             details={"phase": "enumeration", "total": 0, "fait": fait,
                                      "trouves": trouves})
        else:
            await ctx.report(progress=round(fait / total * 100) if total else 0,
                             message=f"{fait}/{total} fichiers",
                             details={"phase": "indexation", "total": total, "fait": fait})
        await asyncio.sleep(1.0)

    try:
        await task  # propage une éventuelle exception (ex. échec d'auth SMB à la racine)
    except asyncio.CancelledError:
        annule = True
    finally:
        # Le compteur de ce job ne sert plus à personne : on le retire (sinon il s'accumule).
        prg = srcmod.lire_progression(cle, retirer=True)
    illisibles = prg.get("illisibles") or []
    log.info("Job indexation terminé", source_id=sid, annule=annule,
             total=prg.get("total"), fait=prg.get("fait"), nb_dossiers_illisibles=len(illisibles))
    resultat = {"total": prg.get("total"), "indexes": prg.get("fait"), "annule": annule}
    if illisibles:
        from services.smb_service import MAX_ILLISIBLES_NOMMES
        resultat.update(nb_dossiers_illisibles=len(illisibles), dossiers_illisibles=illisibles[:MAX_ILLISIBLES_NOMMES])
    return resultat


@register("sync_source")
async def handler_sync_source(ctx: JobContext) -> dict:
    """
    Synchronisation **incrémentale** d'un périmètre (source + partage + dossier) : compare la
    source à l'index et ne traite que les écarts. Contrairement à `indexation`, une synchro sans
    changement ne télécharge rien et ne réveille ni Tika ni Ollama.

    Paramètres : `source_id`, `chemin` (défaut `/`), `partage` (requis en SMB).
    """
    from models.source import Source
    from services import crypto, sync_service

    p = ctx.parametres
    sid = p.get("source_id")
    if not sid:
        raise ValueError("source_id manquant")

    async with AsyncSessionLocal() as db:
        src = await db.get(Source, uuid.UUID(sid))
        if not src:
            raise ValueError("Source introuvable")
        # Secret illisible (clé Fernet changée) : sinon connexion SMB anonyme → 0 fichier. On le dit clairement.
        try:
            secret = crypto.decrypt(src.secret_chiffre) if src.secret_chiffre else None
        except crypto.CleChangee as e:
            raise ValueError("Mot de passe de la source illisible (clé de chiffrement changée) — "
                             "modifie la source et re-saisis le mot de passe.") from e
        db.expunge(src)

    recap = await sync_service.synchroniser(src, p.get("partage"), p.get("chemin", "/"), secret, ctx,
                                            recursif=p.get("recursif", True))
    # Documents arrivés dans la boîte à scans : rattachés ICI (étape 15), plus à chaque ouverture de la boîte.
    from services import scan_service
    await scan_service.rattacher_boite_en_tache_de_fond()

    # Récap consigné sur la source, **clé par périmètre** : l'UI affiche le dernier état connu
    # même sans avoir suivi les jobs. Écriture en un seul UPDATE (`||` sur le JSONB) car deux
    # périmètres de la même source peuvent se terminer simultanément (CONCURRENCE=2) — un
    # read-modify-write en Python perdrait l'un des deux.
    from sqlalchemy import text as _sql
    async with AsyncSessionLocal() as db:
        await db.execute(_sql(
            "UPDATE sources SET dernier_sync = now(), "
            "dernier_sync_recap = coalesce(dernier_sync_recap, '{}'::jsonb) "
            # ⚠️ Casts EXPLICITES obligatoires : asyncpg n'infère pas le type des paramètres de
            # `jsonb_build_object` (fonction variadique "any") → IndeterminateDatatypeError.
            "                     || jsonb_build_object(cast(:cle AS text), cast(:val AS jsonb)) "
            "WHERE id = cast(:sid AS uuid)"
        ), {"cle": p.get("chemin", "/"), "val": json.dumps({**recap, "date": _iso_now()}), "sid": sid})
        # Plan partages, étape 4a : le même récap rangé PAR PARTAGE (les clés « /dossier » de la source
        # s'écrasaient d'un partage à l'autre : `/Tom` de `home` et de `homes`).
        if p.get("partage"):
            await db.execute(_sql(
                "UPDATE source_partages SET dernier_sync = now(), "
                "dernier_recap = coalesce(dernier_recap, '{}'::jsonb) "
                "                || jsonb_build_object(cast(:cle AS text), cast(:val AS jsonb)) "
                "WHERE source_id = cast(:sid AS uuid) AND partage = :partage"
            ), {"cle": p.get("chemin", "/"), "val": json.dumps({**recap, "date": _iso_now()}), "sid": sid,
                "partage": p["partage"]})
        await db.commit()

    log.info("Job sync_source terminé", source_id=sid, chemin=p.get("chemin"), **recap)
    return recap


async def _resoudre_fichier(doc: Document, db, ctx: JobContext):
    """
    Retourne `(Path, cleanup)` pour accéder au **contenu** d'un document :
    - **local** → chemin filesystem existant, `cleanup` = no-op ;
    - **`smb://`** → **fetch temporaire** (NAS → /tmp), `cleanup` = `os.unlink(tmp)`.

    Le secret SMB est **déchiffré depuis la Source** (retrouvée par hôte), jamais stocké dans
    les paramètres du job. Aucun fichier n'est conservé : l'appelant appelle `cleanup()`.
    """
    import os
    from pathlib import Path

    from services import crypto, smb_service

    chemin = doc.chemin or ""

    if chemin.startswith("smb://"):
        # Re-parse `smb://{hote}/{partage}{rel}` (rel commence par « / »).
        raw = chemin[len("smb://"):]
        try:
            hote, rest = raw.split("/", 1)
            partage, tail = rest.split("/", 1)
        except ValueError:
            raise ValueError(f"Chemin SMB invalide : {chemin}")
        rel = "/" + tail

        from services.sources_partages import source_lectrice
        src = await source_lectrice(db, hote, partage)   # la source qui suit ce partage (plan partages, 4b)
        if not src:
            raise ValueError(f"Aucune source SMB configurée pour l'hôte {hote}")
        secret = crypto.decrypt(src.secret_chiffre) if src.secret_chiffre else None

        await ctx.report(35, "Téléchargement depuis le NAS…")
        tmp = await smb_service.fetch_to_temp(hote, partage, rel, src.identifiant, secret, src.domaine)

        def cleanup():
            try:
                os.unlink(tmp)
            except OSError:
                pass

        return Path(tmp), cleanup

    # Local : le fichier doit être accessible dans le conteneur.
    p = Path(chemin)
    if not p.exists():
        raise ValueError(f"Fichier introuvable localement : {chemin}")
    return p, (lambda: None)


@register("ia_contenu")
async def handler_ia_contenu(ctx: JobContext) -> dict:
    """
    Étape « contenu » (Tika, puis modèle vision si le texte est vide) d'un document **existant**
    (média catalogué ou doc au texte vide), local ou SMB. Fetch SMB → temporaire éphémère →
    `extraire_contenu` (met à jour le doc EXISTANT, **zéro doublon**) → suppression du tmp.
    Paramètre : `document_id`. Sert aussi l'ancien type `analyze`.

    Suite : `ia_enrich` (avec `embed`) s'il y a du texte, écrite dans la même transaction que le
    texte. Sans texte (photo, vidéo sans parole), rien à enrichir : ce n'est pas un échec.
    """
    from services.extraction_factory import (
        creer_service_extraction as _get_extraction_service,
    )

    doc_id = _document_id(ctx)
    await ctx.report(15, "Résolution du fichier…")
    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, uuid.UUID(doc_id))
        if not doc:
            raise ValueError("Document introuvable")

        file_path, cleanup = await _resoudre_fichier(doc, db, ctx)
        try:
            await ctx.report(55, "Lecture du contenu (Tika, vision si besoin)…")
            a_du_texte = await _get_extraction_service().extraire_contenu(doc, file_path, db)
        finally:
            cleanup()  # ⚠️ suppression du fichier temporaire (aucune copie conservée)

        statut, erreur = doc.statut, doc.erreur
        if statut == "error":
            # Fichier infecté : le statut est écrit, la suite non. Lever rend l'échec VISIBLE dans « Tâches ».
            await db.commit()
            raise RuntimeError(erreur or "Analyse du contenu en erreur")
        suivant = None
        if a_du_texte:
            suivant = await enfiler_suivant(db, "ia_enrich", doc.id, _params_suite(ctx, doc, embed=True))
        await db.commit()

    log.info("Job ia_contenu terminé", document_id=doc_id, statut=statut, sans_texte=not a_du_texte)
    return {"ok": True, "statut": statut, "document_id": doc_id, "sans_texte": not a_du_texte,
            "job_suivant": suivant}


# Ancien type de l'analyse de contenu : même travail, même chaîne.
# Alias gardé (05/12/2026) : des jobs enrich/analyze créés avant le renommage en ia_enrich/ia_contenu
# peuvent subsister en base ; plus aucun code n'en crée ; à retirer avec job_worker.py, documents.py,
# rattrapage_nuit.py, file_ia.py, documents_erreurs.py quand plus aucun job de ces types n'est en file en prod.
register("analyze")(handler_ia_contenu)
handler_analyze = handler_ia_contenu


# `reorg_apply` / `reorg_undo` RETIRÉS (étape 10 du plan rangement) : un seul exécutant des déplacements,
# services/rangement/deplacements.py (tâches `rangement_appliquer` / `rangement_annuler`).


# Handlers du scan : module frère (étape 14 bis), ré-exporté pour les anciens imports.
from services.job_handlers_scan import proposer_si_scan_de_la_boite  # noqa: E402,F401
