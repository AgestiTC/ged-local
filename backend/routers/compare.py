"""
Router Compare — /api/generate/compare
========================================
Génération de tableaux comparatifs multi-groupes (candidats / sociétés / contrats…).

**Le template Excel est FACULTATIF.** Les critères de comparaison (les colonnes) peuvent venir,
par ordre de priorité :
  1. des **en-têtes de la ligne 1 d'un template .xlsx** fourni (sa mise en forme est conservée) ;
  2. d'une **saisie libre** (un critère par ligne dans l'UI) ;
  3. à défaut, d'une **déduction par l'IA** à partir des documents eux-mêmes.

**Le format de sortie se choisit APRÈS la génération**, sans relancer l'IA : les valeurs
extraites sont conservées et rendues à la demande en `xlsx` · `pdf` · `docx` · `md`.

⚠️ Orientation du tableau volontairement différente selon le format :
  • `xlsx` = convention tableur → **1 ligne par groupe**, 1 colonne par critère (triable/filtrable) ;
  • `md` / `pdf` / `docx` = lecture comparative → **1 ligne par critère**, 1 colonne par groupe
    (les critères sont nombreux, les groupes peu : c'est ce sens qui se lit en portrait).

Endpoints :
  POST /generate/compare                 → lance la comparaison
  POST /generate/compare/criteres        → propose des critères à partir de documents
  GET  /generate/compare/stream/{id}     → flux SSE de progression
  GET  /generate/compare/resultat/{id}   → tableau extrait (JSON + Markdown)
  GET  /generate/compare/download/{id}   → télécharge (?format=xlsx|pdf|docx|md)
"""

import asyncio
import json
import uuid
from collections import OrderedDict
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from logger import get_logger
from models.config import Config
from models.job import Job
from models.template import Template
from services import compare_service, modeles_externes, runtime_config
from services.classement import calculer as calculer_classement
from services.compare_service import (
    FORMATS, MAX_COLONNES, _construire_markdown, _generer_docx, _generer_pdf, _generer_xlsx,
    _lire_colonnes_template, _nettoyer_colonnes, _nettoyer_colonnes_sans_plafond, _valid_uuid,
    _xlsx_avec_recommandation, message_attente,
)
from services.ollama_service import OllamaService
from utils.reponses_http import fichier_reponse
from utils.fuseau import maintenant_local

log = get_logger(__name__)
settings = get_settings()
router = APIRouter()

# L'état d'une comparaison vit EN BASE (table `jobs`), plus en mémoire. Le calcul tourne dans le
# worker durable (job `comparatif`, services/compare_jobs.py) et écrit sa progression dans
# `jobs.resultat["events"]`. Avant (18/09/2026) : un dict par process uvicorn — avec `--workers 2`,
# le suivi ou le téléchargement tombait une fois sur deux sur l'autre process (« Job introuvable »),
# et ce dict n'était jamais purgé.
#   jobs.parametres = {groupes: [{nom, document_ids}], template_id, colonnes, model, instructions, synthese}
#   jobs.resultat   = {events: [...], colonnes, groupes: [{nom, valeurs, echec_ia?}], synthese,
#                      criteres_par_defaut, groupes_en_echec}

# Rendus déjà produits (xlsx/pdf/docx/md) : purement dérivés de `jobs.resultat`, donc un simple
# cache LRU borné par process suffit — un process qui ne l'a pas le recalcule sans relancer l'IA.
_RENDUS_MAX = 32
_rendus: "OrderedDict[tuple[str, str, int], bytes]" = OrderedDict()


class GroupeRequest(BaseModel):
    nom: str = Field(..., min_length=1, description="Nom du candidat / société / contrat")
    document_ids: list[str] = Field(..., min_items=1)


class CompareRequest(BaseModel):
    groupes: list[GroupeRequest] = Field(..., min_items=2, description="Au moins 2 groupes")
    template_id: str | None = Field(default=None, description="Template Excel — FACULTATIF")
    colonnes: list[str] | None = Field(default=None, description="Critères saisis à la main")
    model: str | None = Field(default=None)
    instructions: str | None = Field(default=None, description="Instructions supplémentaires pour le LLM")
    synthese: bool = Field(default=True, description="Ajouter un commentaire IA des écarts")
    fiches: bool = Field(default=True, description="Fiche points forts / faibles par candidat")
    documents_marche: list[str] = Field(
        default_factory=list, description="Documents du marché (CCTP, règlement) : exigences confrontées aux offres")
    grille_correction: "GrilleCorrection | None" = Field(
        default=None, description="Grille d'analyse corrigée avant lancement (critères, pondérations, barème)")


class CritereCorrige(BaseModel):
    ligne: int
    nom: str | None = None
    points: float | None = None
    actif: bool = True


class NiveauBareme(BaseModel):
    note: float
    libelle: str


class GrilleCorrection(BaseModel):
    """Ce que l'utilisateur a corrigé dans la grille détectée — appliqué par `appliquer_correction`."""
    criteres: list[CritereCorrige] | None = None
    bareme: list[NiveauBareme] | None = Field(default=None, description="[] = retirer le barème lu")
    note_max: float | None = Field(default=None, gt=0, le=1000)


CompareRequest.model_rebuild()


class CriteresRequest(BaseModel):
    """Demande de proposition de critères de comparaison à partir de documents."""
    document_ids: list[str] = Field(..., min_items=1)
    instructions: str | None = Field(default=None)
    model: str | None = Field(default=None)


# ─── Utilitaires ─────────────────────────────────────────────────────────────




@router.post("/generate/compare/criteres")
async def proposer_criteres(request: CriteresRequest):
    """
    Propose des critères de comparaison à partir d'un échantillon de documents.
    Sert l'option « l'IA propose » de l'étape « Critères de comparaison » : la liste
    renvoyée est **éditable** côté UI avant lancement.
    """
    # Résolution unique : « Auto » = usage rapport (ou modèle GECO en mode GECO), explicite = installé ou GECO confirmé.
    resolu = await modeles_externes.resoudre_modele_interactif(request.model, "rapport")
    docs = await compare_service._charger_documents(request.document_ids[:6])
    if not docs:
        raise HTTPException(status_code=404, detail="Aucun document exploitable")

    model = resolu.nom
    with resolu.sortie("/api/generate/compare/criteres"):   # ouvre l'envoi GECO (liste blanche) si modèle GECO
        colonnes, par_defaut = await compare_service._deduire_colonnes(docs, request.instructions, model, OllamaService())
    log.info("Critères proposés", nb_docs=len(docs), colonnes=colonnes, par_defaut=par_defaut)
    return {"colonnes": colonnes, "model": model, "par_defaut": par_defaut}


@router.post("/generate/compare", status_code=202)
async def start_compare(
    request: CompareRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Lance la génération du tableau comparatif en arrière-plan.

    `template_id` et `colonnes` sont tous deux FACULTATIFS : sans l'un ni l'autre,
    les critères sont déduits des documents par l'IA au début du traitement.
    """
    resolu = await modeles_externes.resoudre_modele_interactif(request.model, "rapport")
    template_path: Path | None = None
    colonnes: list[str] = []
    grille_dict: dict | None = None
    criteres_en_lignes = False
    criteres_ignores = 0

    if request.template_id:
        try:
            template_uuid = uuid.UUID(request.template_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="template_id invalide")

        result = await db.execute(select(Template).where(Template.id == template_uuid))
        template = result.scalar_one_or_none()
        if not template:
            raise HTTPException(status_code=404, detail="Template non trouvé")

        template_path = Path(template.chemin_fichier)
        if not template_path.exists():
            raise HTTPException(status_code=404, detail="Fichier template introuvable sur le disque")

        # Grille d'analyse (critères en LIGNES, un bloc « Avis / Note » par candidat) : les
        # critères sont ses lignes, et le .xlsx rendu sera la grille elle-même, remplie.
        from services.grille_analyse import appliquer_correction, detecter_grille
        grille = detecter_grille(template_path)
        if grille is None:
            # Forme apprise par l'IA locale (aperçu du modèle) : reconnue sans nouvel appel à l'IA.
            from services import grille_apprise
            grille = grille_apprise.reconnaitre(template_path, await grille_apprise.charger(db))
        if grille and request.grille_correction:
            try:
                grille = appliquer_correction(grille, request.grille_correction.model_dump(exclude_unset=True))
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
        if grille:
            if len(request.groupes) > len(grille.blocs):
                raise HTTPException(
                    status_code=400,
                    detail=f"La grille prévoit {len(grille.blocs)} candidat(s), "
                           f"{len(request.groupes)} groupe(s) fourni(s)",
                )
            # Grille aux noms déjà saisis : chaque candidat doit trouver SA colonne, sinon on le dit
            # AVANT l'analyse (renommer le candidat suffit) plutôt que de remplir la grille à moitié.
            from services.grille_analyse import blocs_pour_groupes
            places = blocs_pour_groupes(grille, [{"nom": g.nom} for g in request.groupes])
            sans_colonne = [g.nom for g, b in zip(request.groupes, places) if b is None]
            if sans_colonne:
                noms_grille = ", ".join(f"« {b.nom} »" for b in grille.blocs if b.nom)
                raise HTTPException(
                    status_code=400,
                    detail=f"Candidat(s) introuvable(s) dans la grille : {', '.join(f'« {n} »' for n in sans_colonne)}. "
                           f"Noms de la grille : {noms_grille}. Renommez le candidat comme dans la grille "
                           "(un nom contenu dans l'autre suffit), puis relancez.",
                )
            grille_dict = grille.to_dict()
            colonnes = [c.titre for c in grille.criteres]
            # Copie PROPRE à cette analyse : le modèle peut être supprimé ou renvoyé pendant
            # qu'elle tourne (01/10/2026 — le .xlsx rendu était alors un tableau générique).
            import shutil
            copies = Path(settings.storage_templates) / "_analyses"
            copies.mkdir(parents=True, exist_ok=True)
            copie = copies / f"{uuid.uuid4().hex}.xlsx"
            shutil.copyfile(template_path, copie)
            grille_dict["fichier"] = str(copie)
        else:
            # Liste de critères EN LIGNES sans bloc par candidat (en-tête « Critère », « Libellé »…
            # n'importe où dans les premières lignes) : ce sont eux les critères, et le .xlsx rendu
            # sera un tableau neuf — écrire dans la grille l'abîmerait. Sinon : ligne 1, comme avant.
            from services.grille_analyse import lire_liste_criteres
            liste = lire_liste_criteres(template_path)
            if liste:
                tous = _nettoyer_colonnes_sans_plafond([c.colonne for c in liste])
                colonnes = tous[:MAX_COLONNES]
                criteres_ignores = len(tous) - len(colonnes)
                criteres_en_lignes = True
            else:
                colonnes = _lire_colonnes_template(template_path)
        if not colonnes:
            raise HTTPException(
                status_code=400,
                detail="Grille Excel non reconnue : ni bloc « Avis / Note » par candidat, ni colonne "
                       "« Critère » / « Libellé », ni en-têtes en ligne 1 (un titre seul n'en est pas). "
                       "Choisissez « L'IA propose » ou « Je les saisis » pour les critères.",
            )

    elif request.colonnes:
        colonnes = _nettoyer_colonnes(request.colonnes)
        if not colonnes:
            raise HTTPException(status_code=400, detail="Aucun critère de comparaison valide")

    model = resolu.nom   # « Auto » → usage rapport ; sinon le modèle résolu (MATO installé, ou GECO confirmé)

    # Tâche DURABLE : exécutée par le worker (services/compare_jobs.py), état en base → survit à un
    # redémarrage et reste lisible quel que soit le process uvicorn qui sert le suivi ensuite.
    from services import job_worker
    job_id = await job_worker.enqueue(db, "comparatif", {
        "groupes": [{"nom": g.nom, "document_ids": g.document_ids} for g in request.groupes],
        "template_id": request.template_id,
        "model": model,
        "colonnes": colonnes,
        "criteres_auto": not colonnes,
        "instructions": request.instructions,
        "synthese": request.synthese,
        "fiches": request.fiches,
        "documents_marche": [d for d in request.documents_marche if _valid_uuid(d)],
        "grille": grille_dict,
        "criteres_en_lignes": criteres_en_lignes,
        "criteres_ignores": criteres_ignores,
        **modeles_externes.marque_origine(resolu),   # recontrôlée par le worker avant l'envoi
    })
    await db.commit()

    log.info(
        "Comparaison lancée",
        job_id=job_id, nb_groupes=len(request.groupes),
        colonnes=colonnes, criteres_auto=not colonnes,
    )
    return {
        "job_id": job_id,
        "statut": "en_attente",
        "nb_groupes": len(request.groupes),
        "colonnes": colonnes,
        "criteres_auto": not colonnes,
        "stream_url": f"/api/generate/compare/stream/{job_id}",
    }


@router.get("/generate/compare/stream/{job_id}")
async def stream_compare(job_id: str):
    """
    Flux SSE de progression de la comparaison.

    Événements émis :
      {"statut": "criteres", "message": "…"} puis {"statut": "criteres", "colonnes": [...]}
      {"groupe": "Société A", "statut": "running", "index": 1, "total": 3}
      {"groupe": "Société A", "statut": "done",    "index": 1, "total": 3}
      {"statut": "synthese", "message": "…"}
      {"statut": "complete", "colonnes": [...], "resultat_url": "…", "download_url": "…"}
      {"statut": "failed",   "erreur": "..."}
    """
    if not _valid_uuid(job_id):
        raise HTTPException(status_code=400, detail="ID invalide")

    def _sse(evt: dict) -> str:
        return f"data: {json.dumps(evt)}\n\n"

    async def event_generator():
        """
        Relit l'état EN BASE à chaque tour : n'importe quel process uvicorn peut servir ce flux.
        Un commentaire SSE part toutes les ~15 s pendant l'attente : sans lui, le proxy nginx
        coupe un flux muet au bout de 60 s alors que la tâche attend son tour dans la file GPU.
        """
        from database import AsyncSessionLocal

        position = 0
        attente, max_attente = 0.0, 3600.0   # la file GPU peut être longue (lots d'analyse d'images)
        depuis_signal = 0.0
        attente_annoncee: str | None = None

        while attente < max_attente:
            async with AsyncSessionLocal() as db:
                job = await db.get(Job, uuid.UUID(job_id))
                if job is None or job.type != "comparatif":
                    yield _sse({"statut": "failed", "erreur": "Job introuvable"})
                    return
                statut, erreur = job.statut, job.erreur
                resultat = dict(job.resultat or {})
                drapeau = await db.get(Config, "ia_pause") if statut == "pending" else None
                pause = runtime_config.est_actif(drapeau.valeur if drapeau else None)

            # Le motif de l'attente est relu EN BASE à chaque tour (pas le cache du process, figé
            # pendant un long flux) : on l'annonce, et on le réannonce s'il change (pause levée).
            if statut == "pending":
                message = message_attente(pause)
                if message != attente_annoncee:
                    yield _sse({"statut": "criteres", "message": message})
                    attente_annoncee = message

            events = resultat.get("events") or []
            while position < len(events):
                yield _sse(events[position])
                position += 1
                depuis_signal = 0.0

            if statut == "completed":
                yield _sse({
                    "statut": "complete",
                    "colonnes": resultat.get("colonnes") or [],
                    "resultat_url": f"/api/generate/compare/resultat/{job_id}",
                    "download_url": f"/api/generate/compare/download/{job_id}",
                })
                return
            if statut in ("failed", "cancelled"):
                yield _sse({"statut": "failed",
                            "erreur": erreur or ("Comparaison annulée" if statut == "cancelled" else "Comparaison en échec")})
                return

            await asyncio.sleep(1.0)
            attente += 1.0
            depuis_signal += 1.0
            if depuis_signal >= 15:
                yield ": attente\n\n"   # commentaire SSE : garde la connexion ouverte, ignoré par EventSource
                depuis_signal = 0.0

        yield _sse({"statut": "failed", "erreur": "Délai dépassé — la comparaison continue, rouvrez-la plus tard"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _charger_etat(job_id: str, db: AsyncSession) -> dict:
    """État d'une comparaison terminée, lu en base (`jobs.resultat`) — identique sur tout process."""
    if not _valid_uuid(job_id):
        raise HTTPException(status_code=400, detail="ID invalide")

    result = await db.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job introuvable")
    if job.statut == "failed":
        raise HTTPException(status_code=400, detail=job.erreur or "Comparaison en échec")
    if job.statut != "completed" or not job.resultat:
        raise HTTPException(status_code=400, detail="La comparaison n'est pas encore terminée")

    return {
        "colonnes": job.resultat.get("colonnes", []),
        "groupes": job.resultat.get("groupes", []),
        "synthese": job.resultat.get("synthese"),
        "criteres_par_defaut": job.resultat.get("criteres_par_defaut", False),
        "groupes_en_echec": job.resultat.get("groupes_en_echec", []),
        "template_id": (job.parametres or {}).get("template_id"),
        "grille": (job.parametres or {}).get("grille"),
        "criteres_en_lignes": (job.parametres or {}).get("criteres_en_lignes", False),
        "recommandation": job.resultat.get("recommandation"),
        "rev": int(job.resultat.get("rev") or 0),   # +1 à chaque réparation : invalide le cache des exports
    }


@router.get("/generate/compare/resultat/{job_id}")
async def resultat_compare(job_id: str, db: AsyncSession = Depends(get_db)):
    """Tableau extrait : colonnes, valeurs par groupe, synthèse et rendu Markdown prêt à afficher."""
    etat = await _charger_etat(job_id, db)
    colonnes = etat.get("colonnes") or []
    groupes = etat.get("groupes") or []
    # Total pondéré + classement : calculés ici, par le code (services/classement.py).
    classement = calculer_classement(groupes, colonnes, etat.get("grille"))
    return {
        "job_id": job_id,
        "colonnes": colonnes,
        "groupes": groupes,
        "synthese": etat.get("synthese"),
        "markdown": _construire_markdown(colonnes, groupes, etat.get("synthese"), classement=classement,
                                         recommandation=etat.get("recommandation")),
        "classement": classement,
        "recommandation": etat.get("recommandation"),
        "formats": list(FORMATS),
        "criteres_par_defaut": etat.get("criteres_par_defaut", False),
        "groupes_en_echec": etat.get("groupes_en_echec", []),
    }


async def _template_path_pour(etat: dict, db: AsyncSession) -> Path | None:
    """Retrouve le fichier template d'un job (s'il en avait un) pour régénérer le .xlsx."""
    template_id = etat.get("template_id")
    if not template_id or not _valid_uuid(template_id):
        return None
    result = await db.execute(select(Template).where(Template.id == uuid.UUID(template_id)))
    template = result.scalar_one_or_none()
    if not template:
        return None
    chemin = Path(template.chemin_fichier)
    return chemin if chemin.exists() else None


@router.post("/generate/compare/reparer/{job_id}", status_code=202)
async def reparer_compare(job_id: str, db: AsyncSession = Depends(get_db)):
    """
    Répare une comparaison terminée SANS tout relancer : notes récupérées, critères en échec
    réévalués, fiches manquantes rédigées (services/compare_jobs.handler_comparatif_reparer).
    """
    await _charger_etat(job_id, db)   # 400/404 explicites si pas terminée / introuvable
    from services import job_worker
    reparation = await job_worker.enqueue(db, "comparatif_reparer", {"job_id": job_id})
    await db.commit()
    log.info("Réparation du comparatif demandée", job_id=job_id, reparation=reparation)
    return {"job_id": reparation}


@router.get("/generate/compare/download/{job_id}")
async def download_compare(
    job_id: str,
    format: str = Query(default="xlsx", description="xlsx | pdf | docx | md"),
    db: AsyncSession = Depends(get_db),
):
    """
    Télécharge le tableau comparatif dans le format demandé.
    Les valeurs sont déjà extraites : changer de format ne relance JAMAIS l'IA.
    """
    fmt = (format or "xlsx").lower().strip()
    if fmt not in FORMATS:
        raise HTTPException(status_code=400, detail=f"Format inconnu : {fmt} (attendu : {', '.join(FORMATS)})")

    etat = await _charger_etat(job_id, db)
    colonnes = etat.get("colonnes") or []
    groupes = etat.get("groupes") or []
    if not colonnes or not groupes:
        raise HTTPException(status_code=500, detail="Tableau vide — rien à exporter")

    synthese = etat.get("synthese")
    reco = etat.get("recommandation")
    classement = calculer_classement(groupes, colonnes, etat.get("grille"))
    horodatage = maintenant_local().strftime("%Y%m%d_%H%M%S")
    titre = "Tableau comparatif"

    cle = (job_id, fmt, etat.get("rev", 0))
    if cle in _rendus:
        _rendus.move_to_end(cle)
    else:
        try:
            if fmt == "md":
                contenu = _construire_markdown(colonnes, groupes, synthese, titre, classement=classement,
                                               recommandation=reco).encode("utf-8")
            elif fmt == "xlsx":
                # Critères lus EN LIGNES dans une grille sans bloc candidat : tableau neuf (écrire
                # un candidat par ligne dans cette grille en écraserait les critères).
                template_path = None if etat.get("criteres_en_lignes") else await _template_path_pour(etat, db)
                grille_fichier = Path((etat.get("grille") or {}).get("fichier") or "")
                if etat.get("grille") and grille_fichier.is_file():
                    template_path = grille_fichier
                if etat.get("grille") and template_path:
                    # Grille d'analyse : on rend LE classeur fourni, rempli bloc par bloc.
                    from services.grille_analyse import Grille, remplir_grille
                    contenu = remplir_grille(template_path, Grille.from_dict(etat["grille"]), groupes, classement)
                else:
                    contenu = _generer_xlsx(template_path, groupes, colonnes, synthese, classement=classement)
                contenu = _xlsx_avec_recommandation(contenu, reco)   # 1re feuille, grille comprise
            elif fmt == "docx":
                contenu = _generer_docx(colonnes, groupes, synthese, titre, classement=classement,
                                        recommandation=reco)
            else:  # pdf
                contenu_md = _construire_markdown(colonnes, groupes, synthese, titre=None, classement=classement,
                                                  recommandation=reco, saut_de_page=True)
                contenu = _generer_pdf(contenu_md, titre)
            _rendus[cle] = contenu
            while len(_rendus) > _RENDUS_MAX:   # borné : l'ancien cache grossissait sans fin
                _rendus.popitem(last=False)
        except ImportError as e:
            log.error("Dépendance manquante pour l'export", format=fmt, erreur=str(e))
            raise HTTPException(status_code=500, detail=f"Dépendance manquante pour l'export {fmt} : {e}")
        except Exception as e:
            log.error("Erreur export comparatif", format=fmt, erreur=str(e), type_err=type(e).__name__)
            raise HTTPException(status_code=500, detail=f"Erreur export {fmt} : {e}")

    media_types = {
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pdf": "application/pdf",
        "md": "text/markdown; charset=utf-8",
    }

    return fichier_reponse(_rendus[cle], f"comparatif_{horodatage}.{fmt}", media_types[fmt])
