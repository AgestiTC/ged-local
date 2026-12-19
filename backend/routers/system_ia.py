"""
Routeur Système — état et pause de l'IA, normalisation des métadonnées, regroupement des catégories.

Découpé de routers/system.py (plan cohérence-structure, étape 14, lot C) : chemins inchangés.
"""


from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from services import modeles_externes, runtime_config


log = get_logger(__name__)
router = APIRouter()


class IAPauseIn(BaseModel):
    pause: bool
    annuler: bool = False   # aussi annuler les tâches IA en cours (libération immédiate d'Ollama)


@router.get("/system/ia/echecs", tags=["Système"])
async def ia_echecs_par_modele(heures: int = Query(default=24, ge=1, le=24 * 30),
                               db: AsyncSession = Depends(get_db)) -> dict:
    """
    Appels IA en échec des N dernières heures, par modèle (HTTP, délai, connexion, réponse vide
    ou inexploitable). Ce que le repli « même famille » absorbait en silence.
    """
    from services import ia_echecs
    return await ia_echecs.resume(db, heures)


@router.get("/system/ia/status", tags=["Système"])
async def ia_status(db: AsyncSession = Depends(get_db)) -> dict:
    """État de l'IA : en pause ? nombre de tâches Ollama en cours."""
    from models.job import Job
    from services.job_worker import GPU_TYPES
    en_cours = (await db.execute(
        select(func.count()).select_from(Job)
        .where(Job.statut == "running", Job.type.in_(GPU_TYPES))
    )).scalar() or 0
    plage = runtime_config.plage_lots_ia()
    return {"pause": runtime_config.ia_en_pause(), "en_cours": int(en_cours),
            # Plage horaire des lots (étape 4) : hors plage, les lots attendent comme en pause.
            "hors_plage": runtime_config.lots_ia_hors_plage(),
            "plage": {"debut": plage[0], "fin": plage[1]} if plage else None}


@router.get("/system/ia/destination", tags=["Système"])
async def ia_destination() -> dict:
    """
    Destination de l'IA interactive, lisible par TOUT utilisateur connecté (bandeau « IA GECO »).
    `destination` : « local » | « geco » ; `geco_modele` : modèle GECO de « Auto » (vide si aucun).
    L'IA GECO est RÉSERVÉE aux sessions administrateur : pour tout autre acteur la réponse est TOUJOURS
    `{"destination": "local", "geco_modele": ""}` — c'est la vérité pour lui (ses demandes restent
    locales) et il n'a pas à connaître le réglage.
    """
    if not modeles_externes.acteur_administrateur():
        return {"destination": "local", "geco_modele": ""}
    from services import bascule_geco
    motif = modeles_externes.motif_destination()
    return {"destination": modeles_externes.destination_ia(),
            "geco_modele": runtime_config.effective("geco_modele").strip(),
            # « manuel » (bouton) | « auto » (PC-GAME arrêté, bascule automatique) | None (local)
            "motif": motif, "depuis": bascule_geco.depuis() if motif == "auto" else "",
            "bascule_auto": bascule_geco.active()}


@router.post("/system/ia/pause", tags=["Système"])
async def ia_pause(body: IAPauseIn, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Met l'IA en pause (ou la reprend). En pause, le worker cesse de réclamer les tâches Ollama
    (enrichissement, analyse, vision…) → Ollama se libère ; l'I/O (synchro, réorg) continue.

    `annuler=true` (« Arrêter maintenant ») demande EN PLUS l'annulation des tâches IA déjà en
    cours pour libérer Ollama sans attendre qu'elles se terminent (elles repasseront plus tard).
    Le worker relit ce drapeau en base toutes les ~10 s (processus séparé).
    """
    await runtime_config.set_many(db, {"ia_pause": "1" if body.pause else "0"})
    annulees = 0
    if body.pause and body.annuler:
        from sqlalchemy import update
        from models.job import Job
        from services.job_worker import GPU_TYPES, INTERACTIF_TYPES
        # Les tâches de « Créer » ne sont pas des lots : la pause ne les retient pas (02/11/2026),
        # « Arrêter » ne les coupe pas non plus — chacune s'annule de son côté (✕ du panneau Tâches).
        res = await db.execute(
            update(Job).where(Job.statut == "running", Job.type.in_(sorted(GPU_TYPES - INTERACTIF_TYPES)))
            .values(annulation_demandee=True)
        )
        annulees = res.rowcount or 0
    await db.commit()   # commit EXPLICITE : le worker (autre process) doit voir le drapeau en base
    log.info("IA pause", pause=body.pause, annuler=body.annuler, annulees=annulees)
    return {"pause": body.pause, "annulees": annulees}


@router.post("/system/normaliser-metadata", tags=["Système"])
async def normaliser_metadata(db: AsyncSession = Depends(get_db)) -> dict:
    """
    Normalise la CASSE et les ACCENTS des tags et catégories (fusionne les variantes :
    « présentation »/« presentation », « iban »→« IBAN »…). Sauvegarde préalable
    (`storage/backup-normalisation.json`) → réversible. Utilise le dictionnaire d'acronymes
    (config `acronymes`, éditable dans Paramètres) pour forcer les sigles en majuscules.
    """
    from services.normalisation import normaliser_metadonnees
    resume = await normaliser_metadonnees(db)
    return {"ok": True, "resume": resume}


# ─── Liste fermée des catégories (prompts A3, 18/11/2026) ──────────────────────

@router.get("/system/categories/simulation", tags=["Système"])
async def categories_simulation(db: AsyncSession = Depends(get_db)) -> dict:
    """Ce que ferait le regroupement des fiches sur la liste fermée — rien n'est écrit."""
    from services import categories
    return {"liste": list(categories.LISTE), **(await categories.simuler(db))}


@router.post("/system/categories/regrouper", tags=["Système"])
async def categories_regrouper(db: AsyncSession = Depends(get_db)) -> dict:
    """Ramène chaque fiche à une catégorie de la liste ; l'ancienne est gardée (annulable)."""
    from services import categories
    return {"ok": True, **(await categories.regrouper(db))}


@router.post("/system/categories/annuler", tags=["Système"])
async def categories_annuler(db: AsyncSession = Depends(get_db)) -> dict:
    """Rend à chaque fiche regroupée sa catégorie d'avant."""
    from services import categories
    return {"ok": True, **(await categories.annuler(db))}
