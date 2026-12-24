"""
Routeur Système — modèles IA : état, préchauffage, liste, diagnostic, réévaluation, téléchargement.

Découpé de routers/system.py (plan cohérence-structure, étape 14, lot C) : chemins inchangés.
"""

import asyncio
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from services import intentions, modeles_externes, runtime_config
from services.ollama_service import OllamaService, avec_usage  # usage IA déclaré (prompts A3b)
from utils.erreurs import motif


log = get_logger(__name__)
router = APIRouter()


# ─── Modèles IA disponibles (dynamique depuis Ollama) ─────────────────────────

_UNCENSORED_RE = re.compile(r"uncensored|uncensured|abliterat|dolphin|mythos", re.IGNORECASE)


def _classe_nom(name: str) -> str:
    """Classe déduite du NOM (fallback local, sans réseau)."""
    n = name.lower()
    return "uncensored" if (_UNCENSORED_RE.search(n) or "hf.co/" in n) else "officiel"


@router.get("/system/model-status", tags=["Système"])
async def model_status(usage: str = Query(default="rapport")) -> dict:
    """
    Le modèle d'un usage (défaut `rapport`) est-il **chargé en mémoire** (génération instantanée)
    ou à froid (il faudra le charger — potentiellement long pour un gros modèle) ?
    """
    from services import runtime_config
    from services.ollama_service import OllamaService
    modele = runtime_config.model_for(usage)
    ollama = OllamaService()
    charge = await ollama.is_loaded(modele) if modele else False
    return {"usage": usage, "modele": modele, "charge": charge}


@router.post("/system/warm-model", tags=["Système"])
async def warm_model(usage: str = Query(default="rapport")) -> dict:
    """
    Pré-charge le modèle d'un usage en mémoire (« Préparer le modèle ») pour que la prochaine
    génération démarre sans attente. Best effort ; renvoie l'état après tentative.
    """
    import time as _time
    from services import runtime_config
    from services.ollama_service import OllamaService
    modele = runtime_config.model_for(usage)
    if not modele:
        raise HTTPException(status_code=400, detail="Aucun modèle configuré pour cet usage")
    ollama = OllamaService()
    t0 = _time.monotonic()
    ok = await ollama.warm(modele)
    return {"usage": usage, "modele": modele, "ok": ok, "charge": ok,
            "duree_ms": int((_time.monotonic() - t0) * 1000)}


@router.get("/system/models", tags=["Système"])
async def list_models(
    check_updates: bool = Query(default=False),
    vram_go: float = Query(default=16, gt=0, le=512, description="VRAM du GPU, pour les recommandations"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Liste les modèles Ollama installés (nom + taille). Si `check_updates=true`,
    ajoute `update: true|false|null` (registre Ollama) ET **persiste la classe**
    (officiel/uncensored) en base. Sans vérif, on **relit la classe persistée** (ou déduite
    du nom si jamais vérifiée) — pas de re-devinette.
    """

    from models.model_meta import ModelMeta

    try:
        ollama = OllamaService()
        modeles = await ollama.list_models_detailed()
        if check_updates and modeles:
            verdicts = await asyncio.gather(
                *(ollama.check_update(m["name"], m.get("digest", "")) for m in modeles),
                return_exceptions=True,
            )
            for m, v in zip(modeles, verdicts):
                # `update` (bool|None) = compat UI existante ; `update_statut` = libellé clair.
                #   True→maj_dispo · False→a_jour · "absent"→hors registre (import perso) · "injoignable"→réseau.
                if isinstance(v, BaseException):
                    m["update"], m["update_statut"] = None, "injoignable"
                elif v is True:
                    m["update"], m["update_statut"] = True, "maj_dispo"
                elif v is False:
                    m["update"], m["update_statut"] = False, "a_jour"
                elif v == "absent":
                    m["update"], m["update_statut"] = None, "absent"
                else:  # "injoignable" ou inattendu
                    m["update"], m["update_statut"] = None, "injoignable"
            # Persister la classe seulement si le registre a bien répondu (au moins un verdict
            # ferme) — sinon un souci réseau classerait tout en « uncensored » à tort.
            if any(m.get("update") in (True, False) for m in modeles):
                for m in modeles:
                    # Hors registre (absent = import perso) → uncensored ; sinon nom/registre.
                    # Un modèle « injoignable » n'est PAS reclassé uncensored (souci réseau ≠ import perso).
                    classe = "uncensored" if m.get("update_statut") == "absent" else _classe_nom(m["name"])
                    existing = await db.get(ModelMeta, m["name"])
                    if existing:
                        existing.classe = classe
                    else:
                        db.add(ModelMeta(name=m["name"], classe=classe))
                await db.commit()

        # Attacher la classe PERSISTÉE (ou fallback nom si jamais vérifiée).
        rows = (await db.execute(select(ModelMeta))).scalars().all()
        metamap = {r.name: r for r in rows}
        from services import model_catalog
        evaluee_le = None
        for m in modeles:
            meta = metamap.get(m["name"])
            m["classe"] = (meta.classe if meta else None) or _classe_nom(m["name"])
            # Descriptif + évaluation (icône « i » + tableau comparatif). L'évaluation
            # PERSISTÉE (« Mettre à jour le tableau ») prime : elle vient des faits mesurés.
            # Sinon on retombe sur la base écrite à la main, puis sur une dérivation.
            if meta and meta.evaluation:
                m["info"] = meta.evaluation
                if meta.evaluee_le and (evaluee_le is None or meta.evaluee_le > evaluee_le):
                    evaluee_le = meta.evaluee_le
            else:
                m["info"] = model_catalog.decrire(m["name"], m.get("size", 0), m.get("parametres"))

        # `defaut` = `default_model` (compat). ⚠️ Ce N'EST PAS forcément le modèle appliqué :
        # la génération route par USAGE (`model_for("rapport")`). L'interface affichait
        # « Auto : llama3.1 » alors qu'un rapport partait sur Qwen3.6-35B (43 Go) — l'utilisateur
        # croyait lancer un modèle rapide et se heurtait à un délai d'attente. On expose donc
        # le modèle réellement retenu POUR CHAQUE USAGE.
        # Recommandations par usage : calculées depuis les évaluations PERSISTÉES (capacités
        # réelles, taille, MoE). Tant que « Mettre à jour le tableau » n'a pas tourné, il n'y a
        # rien de fiable à proposer → null, et l'interface garde son heuristique de secours.
        evaluees = {m["name"]: m["info"] for m in modeles if m.get("info", {}).get("capacites")}
        recommandations = model_catalog.recommander(evaluees, vram_go) if evaluees else None
        # Origine d'affichage (plan liste-modeles) : tout ce qu'Ollama installe est MATO. Les modèles
        # GECO restent dans un champ À PART (`externes`) : le code qui lit `models` (réparation,
        # recommandations, tableau) ne doit jamais prendre un modèle GECO pour un modèle installé.
        for m in modeles:
            m["origine"] = "MATO"
            m["selectionnable"] = True
        # Les modèles GECO ne sont sélectionnables que si le bouton « IA GECO » est activé ET la liste
        # disponible (`lire_externes`) ; `embedding: true` = à masquer (pas de génération de texte).
        externes_etat, externes = await modeles_externes.lire_externes()
        return {
            "ia_destination": modeles_externes.destination_ia(),
            "geco_modele": runtime_config.effective("geco_modele").strip(),
            "models": modeles,
            "externes": externes,
            "externes_etat": externes_etat,
            "evaluee_le": evaluee_le.isoformat() if evaluee_le else None,
            "recommandations": recommandations,
            "defaut": runtime_config.effective("default_model"),
            "par_usage": {u: runtime_config.model_for(u)
                          for u in ("rapport", "chat", "enrichissement", "vision", "embeddings")},
            # Intentions que l'AIGUILLEUR sait router : un usage peut lui être confié (Paramètres).
            "intentions": (await intentions.publiees() or []) if intentions.vers_passerelle() else [],
        }
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("Liste des modèles indisponible", erreur=str(exc))
        raise HTTPException(status_code=503, detail=f"Ollama injoignable : {motif(exc)}")


def _usages_effectifs() -> dict[str, str]:
    """
    Modèle RÉELLEMENT appelé pour chaque usage. Les embeddings et la vision ne passent pas par
    `model_for` (qui retombe sur `default_model`) : les analyser par `model_for` signalerait
    llama3.1 comme « modèle d'embeddings inadapté » alors que la recherche n'y touche jamais.
    """
    usages = {u: runtime_config.model_for(u) for u in ("rapport", "chat", "enrichissement", "resume_modele")}
    usages["embeddings"] = runtime_config.modele_embeddings()
    # Repli des embeddings : DORMANT depuis l'étape 5 du plan lots IA — l'indexation ne bascule plus
    # dessus (768 dimensions contre les 4096 stockées, vecteurs incomparables à ceux de la recherche).
    # On le garde pourtant déclaré ici : sans cette ligne, nomic-embed-text passerait pour « non
    # utilisé » et deviendrait candidat à la suppression (protection inchangée).
    usages["embeddings_repli"] = runtime_config.modele_embeddings_repli()
    usages["vision"] = runtime_config.usage_model("vision") or runtime_config.effective("vision_model")
    return usages


@router.get("/system/diagnostic-ia", tags=["Système"])
async def diagnostic_ia(
    vram_go: float = Query(default=16, gt=0, le=512, description="VRAM du GPU (Ollama ne l'expose pas)"),
    ram_go: float | None = Query(default=None, gt=0, le=4096),
    gpu: str = Query(default="", max_length=80),
) -> dict:
    """
    Analyse de l'installation IA (modèles, quantisations, templates, VRAM, usages) — **100 % local** :
    seule l'API d'Ollama est interrogée. Rend les constats, et deux prompts : l'un pour une
    synthèse par l'IA locale, l'autre à copier dans une IA web (rien n'est envoyé par l'app).
    """
    from services import diagnostic_ia as diag

    try:
        faits = await diag.collecter(OllamaService().base_url)
    except Exception as exc:  # noqa: BLE001
        log.warning("Diagnostic IA impossible", erreur=str(exc))
        raise HTTPException(status_code=503, detail=f"Ollama injoignable : {motif(exc)}")

    usages = _usages_effectifs()
    constats = diag.analyser(faits, usages, vram_go, runtime_config.modele_epingle(),
                             num_ctx=runtime_config.num_ctx())
    systeme, utilisateur = diag.prompt_synthese_locale(faits, usages, constats, vram_go, ram_go, gpu)
    return {
        **faits,
        "vram_go": vram_go,
        "ram_go": ram_go,
        "usages": usages,
        "constats": diag.constats_dict(constats),
        "prompt_internet": diag.prompt_internet(faits, usages, constats, vram_go, ram_go, gpu),
        "prompt_local": {"systeme": systeme, "utilisateur": utilisateur},
    }


@avec_usage("resume")
async def _resume_ia(nom: str, m: dict) -> str:
    """
    Fait rédiger par l'IA LOCALE une phrase décrivant un modèle qu'aucune base ne connaît. On ne
    lui donne que des faits (taille, paramètres, quantisation, capacités) et on lui interdit
    d'évaluer la qualité : un modèle qui juge un autre modèle qu'il ne connaît pas invente.
    Best effort : en cas d'échec, l'évaluation dérivée des faits suffit.
    """
    from services import prompts
    prompt = prompts.rendre(   # registre (prompts A3c)
        "modeles.resume_local", nom=nom, parametres=m.get("parametres") or "paramètres inconnus",
        taille_go=m.get("taille_go"), quantisation=m.get("quantisation") or "quantisation inconnue",
        architecture="MoE" if m.get("moe") else "dense",
        capacites=", ".join(m.get("capacites") or []) or "inconnues")
    try:
        texte = await OllamaService().generate(prompt, model=runtime_config.model_for("resume_modele"))
        return " ".join((texte or "").strip().split())[:300]
    except Exception as exc:  # noqa: BLE001
        log.warning("Résumé de modèle par l'IA impossible", modele=nom, erreur=str(exc))
        return ""


@router.post("/system/models/reevaluer", tags=["Système"])
async def reevaluer_modeles(
    vram_go: float = Query(default=16, gt=0, le=512),
    avec_ia: bool = Query(default=False, description="Faire résumer par l'IA locale les modèles non répertoriés"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Recalcule le **tableau comparatif des modèles** depuis les faits de l'installation (diagnostic),
    et le persiste. Sans ça, le tableau retombait sur une base écrite à la main : elle vieillit
    (elle a longtemps cité un modèle supprimé) et n'a rien à dire des modèles importés.

    **100 % local** : Ollama seul est interrogé, et l'IA locale n'intervient que sur demande
    (`avec_ia`) pour résumer les modèles non répertoriés.
    """
    from models.model_meta import ModelMeta
    from services import diagnostic_ia as diag
    from services import model_catalog

    try:
        faits = await diag.collecter(OllamaService().base_url)
    except Exception as exc:  # noqa: BLE001
        log.warning("Ré-évaluation impossible", erreur=str(exc))
        raise HTTPException(status_code=503, detail=f"Ollama injoignable : {motif(exc)}")

    usages = _usages_effectifs()
    constats = diag.constats_dict(diag.analyser(faits, usages, vram_go, runtime_config.modele_epingle(),
                                                num_ctx=runtime_config.num_ctx()))
    charges = {c["nom"]: c for c in faits["charges"]}
    maintenant = datetime.now(timezone.utc)
    evaluations = {}

    for m in faits["modeles"]:
        nom = m["nom"]
        connu = any(cle in nom.lower() for cle, _ in model_catalog._KB)
        resume = await _resume_ia(nom, m) if (avec_ia and not connu) else ""
        evaluation = model_catalog.evaluer(
            m, vram_go, [c for c in constats if c["modele"] == nom], charges.get(nom), usages, resume)
        evaluations[nom] = evaluation
        ligne = await db.get(ModelMeta, nom)
        if ligne is None:
            ligne = ModelMeta(name=nom, classe=_classe_nom(nom))
            db.add(ligne)
        ligne.evaluation = evaluation
        ligne.evaluee_le = maintenant
    await db.commit()
    return {
        "evaluations": evaluations,
        "recommandations": model_catalog.recommander(evaluations, vram_go),
        "par_usage": usages,
        "evaluee_le": maintenant.isoformat(),
        "vram_go": vram_go,
    }


class PullRequest(BaseModel):
    """Modèle à télécharger / mettre à jour."""
    name: str


@router.post("/system/models/pull", tags=["Système"])
async def pull_model(body: PullRequest):
    """
    Met à jour (ou télécharge) un modèle via `ollama pull`, en streaming NDJSON
    (chaque ligne = progression). Le front lit le flux pour afficher l'avancement.
    """
    from fastapi.responses import StreamingResponse

    async def _stream():
        try:
            async for line in OllamaService().pull_stream(body.name):
                yield line + "\n"
        except Exception as exc:
            import json as _json
            yield _json.dumps({"error": str(exc)}) + "\n"

    return StreamingResponse(_stream(), media_type="application/x-ndjson")


class SuppressionModeleRequest(BaseModel):
    """Modèle à supprimer d'Ollama ; `confirmation` = son nom recopié par l'utilisateur."""
    name: str
    confirmation: str = ""


@router.post("/system/models/supprimer", tags=["Système"])
async def supprimer_modele(body: SuppressionModeleRequest) -> dict:
    """
    Supprime un modèle d'Ollama (`ollama rm`), en direct comme le téléchargement. Trois refus avant
    d'agir : nom recopié différent (400), modèle encore désigné par un réglage (409 : le changer
    d'abord — un usage qui pointe vers un modèle absent échoue en silence), modèle inconnu
    d'Ollama (404). Ollama est partagé (JARVIS, Foulée) : chaque suppression est journalisée.
    Administrateur seul (règle `/api/system/*`).
    """
    from services import audit
    from services import modeles_reglages
    from services.ollama_erreurs import est_geco

    nom = body.name.strip()
    if not nom or body.confirmation.strip() != nom:
        raise HTTPException(status_code=400,
                            detail="Recopie exactement le nom du modèle pour confirmer sa suppression")
    if est_geco(nom):
        raise HTTPException(status_code=400, detail="Un modèle GECO n'est pas installé ici : rien à supprimer")
    references = modeles_reglages.references_modele(nom)
    if references:
        raise HTTPException(status_code=409, detail=(
            f"« {nom} » est encore désigné par : {', '.join(references)}. "
            "Change ces réglages (puis Enregistrer) avant de le supprimer."))
    ollama = OllamaService()
    try:
        installes = {m["name"] for m in await ollama.list_models_detailed()}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Ollama injoignable : {motif(exc)}")
    if nom not in installes:
        raise HTTPException(status_code=404, detail=f"« {nom} » n'est pas installé")
    try:
        await ollama.delete_model(nom)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"« {nom} » n'est pas installé")
    except Exception as exc:
        await audit.emit("modele_supprime", "erreur", cible=nom, message=motif(exc))
        raise HTTPException(status_code=502, detail=f"Ollama a refusé la suppression : {motif(exc)}")
    await audit.emit("modele_supprime", "ok", cible=nom,
                     message="Supprimé depuis Paramètres › Services & modèles IA")
    log.info("Modèle Ollama supprimé", modele=nom)
    return {"supprime": nom}
