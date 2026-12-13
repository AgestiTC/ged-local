"""
API de l'inventaire — plan de classement, sagas de films, propositions (étape 14 bis : découpé de
`inventaire.py`, plafond de 800 lignes). Même préfixe `/api/inventaire`, mêmes routes, même ordre
d'enregistrement (`main.py` l'inclut juste après `inventaire`). Administrateur seulement (middleware).
"""

from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select as _select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.plan_classement import PlanNoeud, PlanProposition, PlanRegle, PlanSaga
from services import audit, job_worker, runtime_config
from services.rangement import corbeille, musique_plan
from services.rangement import plan as plan_classement
from services.rangement import sagas as sagas_films
from services.rangement.depot import Depot
from services.rangement.erreurs import InventaireRefus
from services.rangement.noms_documents import nom_corrige
from services.rangement.service import depot_de_requete as obtenir_depot

log = get_logger(__name__)
router = APIRouter(prefix="/inventaire")


def _refus(exc: InventaireRefus) -> HTTPException:
    return HTTPException(exc.statut, {"code": exc.code, "message": exc.message})


def _date(valeur: Any) -> Any:
    return valeur.isoformat() if isinstance(valeur, datetime) else valeur


# --------------------------------------------------------------------------- #
# Plan de classement (étape 9) — conception : docs/conception-plan-classement.md #
# --------------------------------------------------------------------------- #


def _noeud_json(n: PlanNoeud) -> dict[str, Any]:
    return {"id": n.id, "partage": n.partage, "parent_id": n.parent_id, "nom": n.nom, "chemin": n.chemin,
            "gabarit": n.gabarit, "verrouille": n.verrouille, "origine": n.origine, "description": n.description}


def _regle_json(r: PlanRegle) -> dict[str, Any]:
    return {"id": r.id, "priorite": r.priorite, "type": r.type, "valeur": r.valeur, "noeud_id": r.noeud_id,
            "active": r.active, "origine": r.origine, "description": r.description,
            "valide_par": r.valide_par, "valide_le": _date(r.valide_le)}


def _proposition_json(p: PlanProposition) -> dict[str, Any]:
    return {"id": p.id, "emplacement_id": p.emplacement_id, "chemin": p.chemin, "est_dossier": p.est_dossier,
            "taille": p.taille, "destination": p.destination, "noeud_id": p.noeud_id, "regle_id": p.regle_id,
            "par": p.par, "raison": p.raison, "confiance": p.confiance, "statut": p.statut,
            "contenu": bool(p.contenu), "nouveau_nom": p.nouveau_nom, "noms_prevus": p.noms_prevus,
            "valide_par": p.valide_par, "valide_le": _date(p.valide_le), "calcule_le": _date(p.calcule_le)}


def _nom_valide(nom: str) -> str:
    nom = (nom or "").strip()
    if not nom or len(nom) > 100 or nom in (".", "..") or any(ch in nom for ch in '/\\\x00'):
        raise HTTPException(400, "Nom de dossier invalide (ni « / », ni « \\ », 100 caractères au plus).")
    return nom


@router.get("/plan")
async def lire_plan(partage: str | None = None, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    q = _select(PlanNoeud).order_by(PlanNoeud.partage, PlanNoeud.chemin)
    if partage:
        q = q.where(PlanNoeud.partage == partage)
    noeuds = (await db.execute(q)).scalars().all()
    ids = {n.id for n in noeuds}
    regles = [r for r in (await db.execute(_select(PlanRegle).order_by(PlanRegle.priorite, PlanRegle.id)))
              .scalars().all() if not partage or r.noeud_id in ids]
    return {"noeuds": [_noeud_json(n) for n in noeuds], "regles": [_regle_json(r) for r in regles],
            "types_regle": list(plan_classement.TYPES_REGLE)}


@router.post("/plan/modele/{emplacement_id}")
async def charger_modele(emplacement_id: int, depot: Depot = Depends(obtenir_depot),
                         db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Charge le modèle de départ du partage de cet emplacement : `media` (C5/C6), sinon ses dossiers
    actuels comme rubriques verrouillées (option A, 12/12/2026)."""
    emp = await depot.emplacement(emplacement_id)
    if emp is None:
        raise HTTPException(404, "Emplacement inconnu.")
    try:
        return await plan_classement.charger_modele(db, depot, emp)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class NoeudEntrant(BaseModel):
    partage: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    nom: str
    parent_id: int | None = None
    description: str | None = None
    gabarit: str | None = None


class NoeudModifie(BaseModel):
    nom: str | None = None
    description: str | None = None
    gabarit: str | None = None


@router.post("/plan/noeuds", status_code=201)
async def creer_noeud(corps: NoeudEntrant, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    nom = _nom_valide(corps.nom)
    chemin = nom
    if corps.parent_id is not None:
        parent = await db.get(PlanNoeud, corps.parent_id)
        if parent is None or parent.partage != corps.partage:
            raise HTTPException(404, "Dossier parent inconnu dans ce partage.")
        chemin = f"{parent.chemin}/{nom}"
    if (await db.execute(_select(PlanNoeud).where(PlanNoeud.partage == corps.partage,
                                                   PlanNoeud.chemin == chemin))).scalars().first():
        raise HTTPException(409, "Ce dossier existe déjà dans le plan.")
    n = PlanNoeud(partage=corps.partage, parent_id=corps.parent_id, nom=nom, chemin=chemin,
                  description=(corps.description or None), gabarit=(corps.gabarit or None), origine="humain")
    db.add(n)
    await db.commit()
    return _noeud_json(n)


@router.patch("/plan/noeuds/{noeud_id}")
async def modifier_noeud(noeud_id: int, corps: NoeudModifie, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    n = await db.get(PlanNoeud, noeud_id)
    if n is None:
        raise HTTPException(404, "Dossier du plan inconnu.")
    if corps.nom is not None and corps.nom.strip() != n.nom:
        if n.verrouille:
            raise HTTPException(409, "Ce dossier est verrouillé : un autre logiciel dépend de son nom (Plex).")
        nom = _nom_valide(corps.nom)
        ancien = n.chemin
        n.nom = nom
        n.chemin = f"{ancien.rsplit('/', 1)[0]}/{nom}" if "/" in ancien else nom
        for d in (await db.execute(_select(PlanNoeud).where(PlanNoeud.partage == n.partage,
                                                             PlanNoeud.chemin.like(ancien + "/%")))).scalars().all():
            d.chemin = n.chemin + d.chemin[len(ancien):]
    if corps.description is not None:
        n.description = corps.description.strip() or None
    if corps.gabarit is not None:
        n.gabarit = corps.gabarit.strip() or None
    await db.commit()
    return _noeud_json(n)


@router.delete("/plan/noeuds/{noeud_id}")
async def supprimer_noeud(noeud_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    n = await db.get(PlanNoeud, noeud_id)
    if n is None:
        raise HTTPException(404, "Dossier du plan inconnu.")
    if n.verrouille:
        raise HTTPException(409, "Ce dossier est verrouillé : il ne se supprime pas du plan.")
    if (await db.execute(_select(PlanRegle.id).where(PlanRegle.noeud_id == n.id))).first():
        raise HTTPException(409, "Des règles visent ce dossier : retire-les d'abord.")
    await db.delete(n)
    await db.commit()
    return {"id": noeud_id, "supprime": True}


class RegleEntrante(BaseModel):
    type: str
    valeur: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    noeud_id: int
    priorite: int = 100
    description: str | None = None
    active: bool = True


class RegleModifiee(BaseModel):
    active: bool | None = None
    priorite: int | None = None


@router.post("/plan/regles", status_code=201)
async def creer_regle(corps: RegleEntrante, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    if corps.type not in plan_classement.TYPES_REGLE:
        raise HTTPException(400, f"Type de règle inconnu : {corps.type}")
    if await db.get(PlanNoeud, corps.noeud_id) is None:
        raise HTTPException(404, "Dossier cible inconnu.")
    qui = audit.auteur_courant()
    r = PlanRegle(type=corps.type, valeur=corps.valeur, noeud_id=corps.noeud_id, priorite=corps.priorite,
                  description=(corps.description or None), active=corps.active, origine="humain",
                  valide_par=qui if corps.active else None,
                  valide_le=datetime.now(timezone.utc) if corps.active else None)
    db.add(r)
    await db.commit()
    return _regle_json(r)


@router.patch("/plan/regles/{regle_id}")
async def modifier_regle(regle_id: int, corps: RegleModifiee, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    r = await db.get(PlanRegle, regle_id)
    if r is None:
        raise HTTPException(404, "Règle inconnue.")
    if corps.active is not None and corps.active != r.active:
        r.active = corps.active
        if corps.active:   # activer une règle = la valider : qui, quand
            r.valide_par, r.valide_le = audit.auteur_courant(), datetime.now(timezone.utc)
    if corps.priorite is not None:
        r.priorite = corps.priorite
    await db.commit()
    return _regle_json(r)


@router.delete("/plan/regles/{regle_id}")
async def supprimer_regle(regle_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    r = await db.get(PlanRegle, regle_id)
    if r is None:
        raise HTTPException(404, "Règle inconnue.")
    await db.delete(r)
    await db.commit()
    return {"id": regle_id, "supprime": True}


@router.post("/plan/calcul/{emplacement_id}", status_code=202)
async def calculer_propositions(emplacement_id: int, ia: bool = True, sous: str | None = None,
                                depot: Depot = Depends(obtenir_depot),
                                db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Recalcule les propositions (tâche du worker : l'IA locale peut prendre du temps). Sans IA
    (« Règles seules »), un autre type de tâche, hors GPU : il n'attend ni la plage horaire des lots ni
    la pause IA. `sous` : seulement ce dossier de l'emplacement (« commencer petit »)."""
    if await depot.emplacement(emplacement_id) is None:
        raise HTTPException(404, "Emplacement inconnu.")
    try:
        sous = plan_classement.normaliser_sous(sous)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    type_job = "plan_propositions" if ia else "plan_regles"
    # Anti-empilement (18/11/2026) : le 16/11, quatre « Recalculer » dans la journée ont attendu la plage
    # IA puis sont partis ensemble à 22 h — quatre fois les ~600 appels IA de la Médiathèque. Un calcul
    # du même type qui ATTEND encore pour cet emplacement fera le travail : on le rend. Un calcul déjà
    # EN COURS n'est pas réutilisé (les règles ont pu changer depuis son départ) : le nouveau attendra
    # son tour (`verrou_plan`).
    from models.job import Job
    en_attente = (await db.execute(_select(Job.id, Job.parametres).where(
        Job.type == type_job, Job.statut == "pending"))).all()
    for jid, params in en_attente:
        params = params or {}
        # Le calcul qui attend couvre-t-il celui demandé ? Tout l'emplacement couvre un dossier ; un
        # dossier ne couvre que lui-même et ce qu'il contient.
        if int(params.get("emplacement_id", -1)) == emplacement_id and (
                params.get("sous") is None or (sous is not None and plan_classement.dans_le_dossier(sous, params["sous"]))):
            return {"job_id": str(jid), "statut": "deja_en_file"}
    parametres = {"emplacement_id": emplacement_id, "ia": ia, "cible": f"emplacement:{emplacement_id}"}
    if sous is not None:
        parametres["sous"] = sous
    job_id = await job_worker.enqueue(db, type_job, parametres)
    await db.commit()
    return {"job_id": job_id, "statut": "demarre"}


@router.post("/plan/titres/{emplacement_id}", status_code=202)
async def calculer_titres(emplacement_id: int, depot: Depot = Depends(obtenir_depot),
                          db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Propose de renommer, d'après Plex, les épisodes rangés (« Série - S01E01 - Titre ») ou, sur un emplacement
    de musique, les morceaux des albums rangés (« 01 - Titre »). Tâche du worker."""
    emp = await depot.emplacement(emplacement_id)
    if emp is None:
        raise HTTPException(404, "Emplacement inconnu.")
    if not (runtime_config.effective("plex_url") or "").strip():
        raise HTTPException(400, "Plex n'est pas configuré (Paramètres › Plex).")
    job_id = await job_worker.enqueue(
        db, "plan_titres_episodes" if musique_plan.base_de(emp) is None else "plan_musique_titres",
        {"emplacement_id": emplacement_id, "cible": f"emplacement:{emplacement_id}"})
    await db.commit()
    return {"job_id": job_id, "statut": "demarre"}


# --------------------------------------------------------------------------- #
# Sagas de films (plan docs/plan-sagas-films.md, étape 2 — 28/11/2026)          #
# --------------------------------------------------------------------------- #

TYPES_SAGAS = ("plan_sagas", "plan_sagas_ia")


def _saga_json(s: PlanSaga) -> dict[str, Any]:
    membres = list(s.membres or [])
    return {"id": s.id, "emplacement_id": s.emplacement_id, "rubrique": s.rubrique, "nom": s.nom,
            "dossier": f"{s.rubrique}/{s.nom}", "collection": s.collection, "source": s.source,
            "confiance": s.confiance, "raison": s.raison, "statut": s.statut, "membres": membres,
            "nb_films": len(membres), "nb_ranges": sum(1 for m in membres if m.get("range")),
            "calcule_le": _date(s.calcule_le), "decide_par": s.decide_par, "decide_le": _date(s.decide_le)}


async def _saga(db: AsyncSession, saga_id: int) -> PlanSaga:
    s = await db.get(PlanSaga, saga_id)
    if s is None:
        raise HTTPException(404, "Saga inconnue.")
    return s


@router.get("/plan/sagas")
async def lister_sagas(emplacement_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Les sagas d'un emplacement, et l'issue des dernières recherches (bandeau « Plex indisponible »)."""
    from models.job import Job
    rangs = {"proposee": 0, "acceptee": 1, "ignoree": 2}
    lignes = (await db.execute(_select(PlanSaga).where(PlanSaga.emplacement_id == emplacement_id))).scalars().all()
    lignes = sorted(lignes, key=lambda s: (rangs.get(s.statut, 3), sagas_films.cle(s.rubrique), sagas_films.cle(s.nom)))
    derniers: dict[str, Any] = {}
    for j in (await db.execute(_select(Job).where(Job.type.in_(TYPES_SAGAS)).order_by(Job.created_at.desc())
                               .limit(50))).scalars().all():
        if j.type in derniers or int((j.parametres or {}).get("emplacement_id", -1)) != emplacement_id:
            continue
        r = j.resultat or {}
        derniers[j.type] = {"statut": j.statut, "message": r.get("message"), "cree_le": _date(j.created_at)}
    return {"sagas": [_saga_json(s) for s in lignes], "derniers": derniers,
            "plex_configure": bool((runtime_config.effective("plex_url") or "").strip())}


class ChercherSagas(BaseModel):
    ia: bool = True


@router.post("/plan/sagas/{emplacement_id}/chercher", status_code=202)
async def chercher_sagas(emplacement_id: int, corps: ChercherSagas | None = None,
                         depot: Depot = Depends(obtenir_depot), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Cherche les sagas : Plex tout de suite, puis l'IA dans la plage de nuit (si `ia`)."""
    from models.job import Job
    if await depot.emplacement(emplacement_id) is None:
        raise HTTPException(404, "Emplacement inconnu.")
    # Anti-empilement (comme le plan, 18/11/2026) : une recherche qui attend pour cet emplacement suffit.
    for jid, params in (await db.execute(_select(Job.id, Job.parametres).where(
            Job.type == "plan_sagas", Job.statut == "pending"))).all():
        if int((params or {}).get("emplacement_id", -1)) == emplacement_id:
            return {"job_id": str(jid), "statut": "deja_en_file"}
    job_id = await job_worker.enqueue(db, "plan_sagas", {"emplacement_id": emplacement_id,
                                                         "ia": (corps or ChercherSagas()).ia,
                                                         "cible": f"emplacement:{emplacement_id}"})
    await db.commit()
    return {"job_id": job_id, "statut": "demarre"}


@router.post("/plan/sagas/{saga_id}/accepter")
async def accepter_saga(saga_id: int, depot: Depot = Depends(obtenir_depot),
                        db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """« Créer le dossier » : le dossier de la saga entre dans le plan, ses films y sont PROPOSÉS (colonne
    « Ranger dans » de la Carte) ; un lot les rangera. Rien n'est déplacé ici."""
    from models.job import Job
    s = await _saga(db, saga_id)
    emp = await depot.emplacement(s.emplacement_id)
    if emp is None:
        raise HTTPException(404, "Emplacement inconnu.")
    # Un calcul du plan EN COURS écrit les mêmes propositions (il les a chargées au départ) : on ne l'attend
    # pas — un calcul IA dure des heures —, on le dit (le verrou `verrou_plan` est fait pour les tâches).
    for (params,) in (await db.execute(_select(Job.parametres).where(
            Job.type.in_(("plan_propositions", "plan_regles")), Job.statut == "running"))).all():
        if int((params or {}).get("emplacement_id", -1)) == emp.id:
            raise HTTPException(409, "Un calcul du plan est en cours pour cet emplacement : réessaie quand il sera fini.")
    try:
        bilan = await sagas_films.accepter(db, depot, emp, s, audit.auteur_courant())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"saga": _saga_json(s), **bilan}


@router.post("/plan/sagas/{saga_id}/ignorer")
async def ignorer_saga(saga_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """« Ignorer » : la saga n'est plus jamais reproposée (sauf « Reprendre »)."""
    s = await _saga(db, saga_id)
    if s.statut == "acceptee":
        raise HTTPException(400, "Saga déjà acceptée : son dossier existe dans le plan.")
    s.statut, s.decide_par, s.decide_le = "ignoree", audit.auteur_courant(), datetime.now(timezone.utc)
    await db.commit()
    return _saga_json(s)


@router.post("/plan/sagas/{saga_id}/reprendre")
async def reprendre_saga(saga_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    s = await _saga(db, saga_id)
    if s.statut != "ignoree":
        raise HTTPException(400, "Seule une saga ignorée se reprend.")
    s.statut, s.decide_par, s.decide_le = "proposee", None, None
    await db.commit()
    return _saga_json(s)


class RenommerSaga(BaseModel):
    nom: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


@router.patch("/plan/sagas/{saga_id}")
async def renommer_saga(saga_id: int, corps: RenommerSaga, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """D1 : le nom du dossier se change AVANT sa création (la clé de la saga, elle, ne bouge pas)."""
    s = await _saga(db, saga_id)
    if s.statut == "acceptee":
        raise HTTPException(400, "Saga déjà acceptée : renommer son dossier se fait dans le plan.")
    nom = sagas_films.nom_court(corps.nom)
    if not nom or nom in (".", ".."):
        raise HTTPException(400, "Nom de dossier invalide.")
    s.nom = nom
    await db.commit()
    return _saga_json(s)


@router.get("/plan/propositions")
async def lister_propositions(emplacement_id: int, statut: str | None = None,
                              db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    q = _select(PlanProposition).where(PlanProposition.emplacement_id == emplacement_id)
    if statut:
        q = q.where(PlanProposition.statut == statut)
    props = (await db.execute(q.order_by(PlanProposition.taille.desc()))).scalars().all()
    compte: dict[str, int] = {}
    for p in props:
        compte[p.statut] = compte.get(p.statut, 0) + 1
    return {"propositions": [_proposition_json(p) for p in props], "compte": compte}


class Decision(BaseModel):
    statut: str
    destination: str | None = None
    nouveau_nom: str | None = Field(default=None, max_length=300)   # le nom d'un document, corrigé à la main


@router.post("/plan/propositions/{proposition_id}/decision")
async def decider_proposition(proposition_id: int, corps: Decision, db: AsyncSession = Depends(get_db),
                              depot: Depot = Depends(obtenir_depot)) -> dict[str, Any]:
    p = await db.get(PlanProposition, proposition_id)
    if p is None:
        raise HTTPException(404, "Proposition inconnue.")
    emp = await depot.emplacement(p.emplacement_id)
    partage = plan_classement.partage_de(emp) if emp is not None else None
    try:
        if corps.nouveau_nom is not None and emp is not None:
            dossier, _, actuel = p.chemin.rpartition("/")
            voulu = nom_corrige(corps.nouveau_nom, actuel).casefold()
            if voulu != actuel.casefold() and voulu in {n.casefold() for n in await depot.enfants(emp.id, dossier)}:
                raise ValueError("Ce nom est déjà pris dans le même dossier.")
        await plan_classement.decider(db, p, corps.statut, audit.auteur_courant(), corps.destination, partage,
                                      corbeille.corbeille_refusee(emp), corps.nouveau_nom)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _proposition_json(p)


@router.post("/plan/regles/{regle_id}/valider-propositions")
async def valider_par_regle(regle_id: int, emplacement_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Valide d'un coup les propositions encore ouvertes d'une même règle (pour cet emplacement)."""
    props = (await db.execute(_select(PlanProposition).where(
        PlanProposition.emplacement_id == emplacement_id, PlanProposition.regle_id == regle_id,
        PlanProposition.statut == "proposee"))).scalars().all()
    qui, maintenant = audit.auteur_courant(), datetime.now(timezone.utc)
    for p in props:
        p.statut, p.valide_par, p.valide_le = "validee", qui, maintenant
    await db.commit()
    return {"validees": len(props)}


class ValiderTout(BaseModel):
    emplacement_id: int
    #: Les propositions affichées dans « À décider » (le filtre « Limiter au dossier » appliqué).
    ids: list[int] = Field(default_factory=list, max_length=20_000)


@router.post("/plan/propositions/valider")
async def valider_tout(corps: ValiderTout, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """« Valider tout » (24/11/2026) : valide d'un coup les propositions AFFICHÉES. Le serveur ne garde que
    celles de cet emplacement encore ouvertes (`proposee`) et qui ont une destination — une proposition
    sans destination se décide une à une (« Plutôt vers »). Rien ne bouge avant « Ranger ce lot »."""
    if not corps.ids:
        return {"validees": 0, "ignorees": 0}
    props = (await db.execute(_select(PlanProposition).where(
        PlanProposition.emplacement_id == corps.emplacement_id, PlanProposition.id.in_(corps.ids),
        PlanProposition.statut == "proposee", PlanProposition.destination.is_not(None)))).scalars().all()
    qui, maintenant = audit.auteur_courant(), datetime.now(timezone.utc)
    for p in props:
        p.statut, p.valide_par, p.valide_le = "validee", qui, maintenant
    await db.commit()
    return {"validees": len(props), "ignorees": len(set(corps.ids)) - len(props)}


@router.post("/plan/noms-parlants/{emplacement_id}", status_code=202)
async def calculer_noms_parlants(emplacement_id: int, depot: Depot = Depends(obtenir_depot),
                                 db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Propose des noms parlants pour les films et dessins animés (« Zootopie (2016) »), d'après Plex s'il
    est configuré, sinon d'après le nom du fichier. Tâche du worker ; rien n'est renommé sans validation."""
    if await depot.emplacement(emplacement_id) is None:
        raise HTTPException(404, "Emplacement inconnu.")
    job_id = await job_worker.enqueue(db, "plan_noms_parlants",
                                      {"emplacement_id": emplacement_id, "cible": f"emplacement:{emplacement_id}"})
    await db.commit()
    return {"job_id": job_id, "statut": "demarre"}


@router.post("/plan/noms-documents/{emplacement_id}", status_code=202)
async def calculer_noms_documents(emplacement_id: int, sous: str | None = None, depot: Depot = Depends(obtenir_depot),
                                  db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Propose un nom (« 2026-11-12_EDF_facture-electricite.pdf ») aux documents dont le nom ne dit rien, lus par
    l'IA locale. `sous` : seulement ce dossier. Tâche du worker ; rien n'est renommé sans validation."""
    if await depot.emplacement(emplacement_id) is None:
        raise HTTPException(404, "Emplacement inconnu.")
    try:
        sous = plan_classement.normaliser_sous(sous)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    from models.job import Job
    for jid, params in (await db.execute(_select(Job.id, Job.parametres).where(
            Job.type == "plan_noms_documents", Job.statut == "pending"))).all():
        params = params or {}
        if params.get("emplacement_id") == emplacement_id and params.get("sous") == sous:
            return {"job_id": str(jid), "statut": "deja_en_file"}
    job_id = await job_worker.enqueue(db, "plan_noms_documents", {
        "emplacement_id": emplacement_id, "sous": sous, "cible": f"emplacement:{emplacement_id}"})
    await db.commit()
    return {"job_id": job_id, "statut": "demarre"}


@router.post("/plan/renommages/valider")
async def valider_renommages(emplacement_id: int, serie: str | None = None, rubrique: str | None = None,
                             dossier: str | None = None, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Valide d'un coup les RENOMMAGES d'épisodes encore ouverts — ceux d'une série
    (`<rubrique>/<série>/…`, casse ignorée) ou tous. Ils n'ont pas de règle : sans ça, un clic par fichier.
    `rubrique` (09/12/2026) : les NOMS PARLANTS d'une rubrique de films (dossiers et fichiers) ; sans elle,
    ils ne sont jamais validés par ce bouton, qui reste celui des épisodes. `dossier` (13/12/2026) : les NOMS DE DOCUMENTS posés dans ce dossier."""
    q = _select(PlanProposition).where(
        PlanProposition.emplacement_id == emplacement_id, PlanProposition.nouveau_nom.is_not(None),
        PlanProposition.statut == "proposee")
    if dossier is not None:
        props = [p for p in (await db.execute(q.where(PlanProposition.par == "document"))).scalars().all()
                 if p.chemin.rpartition("/")[0] == dossier]
        serie = None
    elif rubrique is not None:
        props = [p for p in (await db.execute(q.where(PlanProposition.par == "parlant"))).scalars().all()
                 if p.chemin.split("/", 1)[0].casefold() == rubrique.casefold()]
        serie = None
    else:
        props = [p for p in (await db.execute(q.where(PlanProposition.est_dossier.is_(False)))).scalars().all()
                 if p.par not in plan_classement.PAR_NOMS]
    if serie is not None:
        cible = serie.casefold()
        props = [p for p in props if len(p.chemin.split("/")) > 2 and p.chemin.split("/")[1].casefold() == cible]
    qui, maintenant = audit.auteur_courant(), datetime.now(timezone.utc)
    for p in props:
        p.statut, p.valide_par, p.valide_le = "validee", qui, maintenant
    await db.commit()
    return {"validees": len(props)}
