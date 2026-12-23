"""
Router Partages & droits — /api/rangement/partages (administrateur, jamais un jeton : règle /api/rangement/*)
=============================================================================================================
  GET   /rangement/partages                          la cible entière (partages + dossiers, groupes, droits, lecteurs)
                                                     et le résumé du dernier relevé NetSight (l'actuel)
  POST  /rangement/partages/gabarit                  charger ou recharger le plan du 13/11 (D7), idempotent
  PUT   /rangement/partages/{volet}/{id}/decision    {statut: validee | refusee | proposee, raison?} — horodatée, signée
  PATCH /rangement/partages/{volet}/{id}             corriger une ligne : elle devient `par=humain` et `validee`
  POST  /rangement/partages/{volet}/valider-tout     {ids?: [...]} valide d'un coup les propositions ouvertes du volet
                                                     (toutes, ou seulement celles des ids donnés) — « Tout valider ce volet »
  POST  /rangement/partages/{volet}/remise-a-zero    {tout: false} efface les propositions ouvertes du volet ;
                                                     {tout: true} efface aussi les lignes décidées
  GET   /rangement/partages/arborescence?format=md|pdf  l'arbre cible (partages par domaine, dossiers) : la fenêtre « Voir l'arbre » et son PDF
  GET   /rangement/partages/sorties                  étape 6 : la feuille de route par phases, la référence, les lecteurs (résumé)
  GET   /rangement/partages/sorties/feuille-de-route?format=md|pdf   la feuille de route DSM ordonnée, à télécharger
  GET   /rangement/partages/sorties/reference-netsight               la cible validée au format `acces_nas_reference` (D5)
  GET   /rangement/partages/sorties/lecteurs/{personne}              le script `net use` d'une personne (.cmd), jamais exécuté ici

Rien n'est appliqué au NAS : la cible sert aux étapes 4 (règles + IA), 5 (écran) et 6 (sorties, lignes validées seules).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.partages_cible import (
    ACTIONS_LECTEUR, ACTIONS_PARTAGE, DOMAINES, DROITS, GENRES_GROUPE, STATUTS,
    DroitCible, GroupeCible, LecteurCible, PartageCible, PartageCibleDossier,
)
from models.job import Job
from services import audit, job_worker
from services.netsight import releves
from services.netsight import reglages as netsight_reglages
from services.partages import arbre, gabarit, sorties, taches
from utils.reponses_http import fichier_reponse
from utils.fuseau import maintenant_local

log = get_logger(__name__)
router = APIRouter(prefix="/rangement/partages")

VOLETS: dict[str, type] = {"partages": PartageCible, "dossiers": PartageCibleDossier, "groupes": GroupeCible,
                           "droits": DroitCible, "lecteurs": LecteurCible}
# Ce qu'une correction humaine peut changer, volet par volet (jamais les clés techniques ni la décision).
CORRIGIBLES: dict[str, dict[str, tuple | None]] = {
    "partages": {"nom": None, "domaine": DOMAINES, "description": None, "proprietaire": None, "action": ACTIONS_PARTAGE,
                 "reprend": None, "dependances": None, "ordre": None},
    "dossiers": {"nom": None, "description": None, "reprend": None},
    "groupes": {"nom": None, "genre": GENRES_GROUPE, "description": None, "membres": None, "remplace": None, "dans_acl": None},
    "droits": {"droit": DROITS, "portee": None, "compte": None},
    "lecteurs": {"lettre": None, "chemin": None, "action": ACTIONS_LECTEUR, "poste": None, "personne": None},
}


class DecisionIn(BaseModel):
    statut: str
    raison: str | None = Field(default=None, max_length=1000)


class RemiseAZeroIn(BaseModel):
    tout: bool = False


class ValiderToutIn(BaseModel):
    """Sans `ids` : toutes les propositions ouvertes du volet ; avec : seulement celles-là (ce que l'écran affiche)."""
    ids: list[int] | None = None


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def _commun(l) -> dict[str, Any]:
    return {"id": l.id, "statut": l.statut, "par": l.par, "raison": l.raison, "confiance": l.confiance,
            "decide_par": l.decide_par, "decide_le": _iso(l.decide_le), "calcule_le": _iso(l.calcule_le)}


def _dossier(d: PartageCibleDossier) -> dict:
    return {**_commun(d), "partage_id": d.partage_id, "nom": d.nom, "description": d.description, "reprend": d.reprend or []}


def _partage(p: PartageCible, dossiers: list[PartageCibleDossier]) -> dict:
    return {**_commun(p), "nom": p.nom, "domaine": p.domaine, "description": p.description, "proprietaire": p.proprietaire,
            "action": p.action, "reprend": p.reprend or [], "dependances": p.dependances, "ordre": p.ordre,
            "dossiers": [_dossier(d) for d in dossiers]}


def _groupe(g: GroupeCible) -> dict:
    return {**_commun(g), "nom": g.nom, "genre": g.genre, "description": g.description, "membres": g.membres or [],
            "remplace": g.remplace, "dans_acl": g.dans_acl}


def _droit(d: DroitCible, partages: dict[int, PartageCible] | None = None, groupes: dict[int, GroupeCible] | None = None) -> dict:
    return {**_commun(d), "partage_id": d.partage_id,
            "partage": partages[d.partage_id].nom if partages and d.partage_id in partages else None,
            "groupe_id": d.groupe_id, "groupe": groupes[d.groupe_id].nom if groupes and d.groupe_id in groupes else None,
            "compte": d.compte, "droit": d.droit, "portee": d.portee}


def _lecteur(l: LecteurCible) -> dict:
    return {**_commun(l), "personne": l.personne, "lettre": l.lettre, "chemin": l.chemin, "action": l.action, "poste": l.poste}


async def _tout(db: AsyncSession) -> dict:
    partages = list((await db.execute(select(PartageCible).order_by(PartageCible.ordre, PartageCible.nom))).scalars())
    dossiers = list((await db.execute(select(PartageCibleDossier).order_by(PartageCibleDossier.nom))).scalars())
    groupes = list((await db.execute(select(GroupeCible).order_by(GroupeCible.genre, GroupeCible.nom))).scalars())
    droits = list((await db.execute(select(DroitCible).order_by(DroitCible.id))).scalars())
    lecteurs = list((await db.execute(select(LecteurCible).order_by(LecteurCible.personne, LecteurCible.lettre))).scalars())
    par_partage: dict[int, list] = {}
    for d in dossiers:
        par_partage.setdefault(d.partage_id, []).append(d)
    ip, ig = {p.id: p for p in partages}, {g.id: g for g in groupes}
    dernier = await releves.dernier(db)
    lignes = partages + dossiers + groupes + droits + lecteurs
    return {"partages": [_partage(p, par_partage.get(p.id, [])) for p in partages],
            "groupes": [_groupe(g) for g in groupes],
            "droits": [_droit(d, ip, ig) for d in droits],
            "lecteurs": [_lecteur(l) for l in lecteurs],
            "releve": releves.resume(dernier) if dernier else None,
            "compte": {s: sum(1 for l in lignes if l.statut == s) for s in STATUTS},
            "proposition": await _proposition(db),
            "netsight": await _lien_netsight(db)}


#: Où NetSight donne ses conseils d'autorisations : la fiche du site, onglet NAS ; le panneau « Comptes et droits »
#: (critères D1 à D10, message rédigé pour l'administrateur) s'ouvre par l'icône à côté de « NAS Synology ».
CHEMIN_CONSEILS_NETSIGHT = "NAS › icône à côté de « NAS Synology » › Comptes et droits"


async def _lien_netsight(db: AsyncSession) -> dict | None:
    """Le lien vers les conseils d'autorisations de NetSight pour ce NAS ; None tant qu'aucun connecteur n'est réglé.
    L'onglet se demande par l'URL (`?onglet=nas`), le panneau ne se lie pas : le chemin restant est dit en clair."""
    c = await netsight_reglages.connecteur(db)
    if c is None:
        return None
    return {"url": f"{c.url}/sites/{c.site_id}?onglet=nas", "chemin": CHEMIN_CONSEILS_NETSIGHT}


def _tache(j: Job) -> dict:
    return {"id": str(j.id), "type": j.type, "statut": j.statut, "progress": j.progress, "message": j.progress_message,
            "ia": j.type == taches.TYPE_IA, "resultat": j.resultat, "erreur": j.erreur, "completed_at": _iso(j.completed_at)}


async def _proposition(db: AsyncSession) -> dict:
    """La tâche « Proposer » en cours (ou en attente), et la dernière terminée : ce que l'écran affiche."""
    en_cours = (await db.execute(select(Job).where(Job.type.in_(taches.TYPES), Job.statut.in_(("pending", "running")))
                                 .order_by(Job.created_at.desc()).limit(1))).scalar_one_or_none()
    derniere = (await db.execute(select(Job).where(Job.type.in_(taches.TYPES), Job.statut.in_(("completed", "failed")))
                                 .order_by(Job.completed_at.desc().nulls_last(), Job.created_at.desc()).limit(1))).scalar_one_or_none()
    return {"en_cours": _tache(en_cours) if en_cours else None, "derniere": _tache(derniere) if derniere else None}


def _volet(volet: str) -> type:
    if volet not in VOLETS:
        raise HTTPException(404, f"Volet inconnu : {volet}")
    return VOLETS[volet]


async def _ligne(db: AsyncSession, volet: str, ligne_id: int):
    l = await db.get(_volet(volet), ligne_id)
    if l is None:
        raise HTTPException(404, "Ligne introuvable")
    return l


def _rendre(volet: str, l) -> dict:
    if volet == "partages":
        return _partage(l, [])
    if volet == "dossiers":
        return _dossier(l)
    if volet == "groupes":
        return _groupe(l)
    if volet == "droits":
        return _droit(l)
    return _lecteur(l)


# ─── Routes ──────────────────────────────────────────────────────────────────────────────────────────

@router.get("")
async def lire(db: AsyncSession = Depends(get_db)) -> dict:
    return await _tout(db)


@router.post("/gabarit")
async def charger_gabarit(db: AsyncSession = Depends(get_db)) -> dict:
    """Charge le plan du 13/11 comme propositions. Rejouable : les lignes décidées ou corrigées restent intactes."""
    bilan = await gabarit.charger(db)
    await db.commit()
    log.info("partages_cible_gabarit", **{k: v["ajoutes"] for k, v in bilan.items()})
    return {"bilan": bilan, **await _tout(db)}


@router.post("/proposer", status_code=202)
async def proposer(ia: bool = True, db: AsyncSession = Depends(get_db)) -> dict:
    """« Proposer » : les règles sur le dernier relevé NetSight, puis l'IA locale (`ia=false` : règles seules, sans
    GPU, tout de suite). Tâche du worker ; une demande du même type encore en attente fait le travail (pas d'empilement).
    Jamais lancée sans ce clic. `409` sans relevé."""
    if await releves.dernier(db) is None:
        raise HTTPException(409, "Aucun relevé NetSight : relever d'abord (Paramètres › Intégrations › NetSight), "
                                 "ou déposer un relevé JSON.")
    type_job = taches.TYPE_IA if ia else taches.TYPE_REGLES
    en_attente = (await db.execute(select(Job.id).where(Job.type == type_job, Job.statut == "pending"))).scalar()
    if en_attente:
        return {"job_id": str(en_attente), "statut": "deja_en_file"}
    job_id = await job_worker.enqueue(db, type_job, {"ia": ia, "cible": "partages"})
    await db.commit()
    log.info("partages_cible_proposer", ia=ia, job_id=job_id)
    return {"job_id": job_id, "statut": "demarre"}


@router.put("/{volet}/{ligne_id}/decision")
async def decider(volet: str, ligne_id: int, corps: DecisionIn, db: AsyncSession = Depends(get_db)) -> dict:
    if corps.statut not in STATUTS:
        raise HTTPException(400, f"Statut inconnu : {corps.statut}")
    l = await _ligne(db, volet, ligne_id)
    l.statut = corps.statut
    if corps.statut == "proposee":
        l.decide_par = l.decide_le = None          # remise en question : la ligne redevient une proposition
    else:
        l.decide_par, l.decide_le = audit.auteur_courant(), datetime.now(timezone.utc)
    if corps.raison is not None and corps.raison.strip():
        l.raison = corps.raison.strip()
    await db.commit()
    return _rendre(volet, l)


@router.patch("/{volet}/{ligne_id}")
async def corriger(volet: str, ligne_id: int, corps: dict[str, Any], db: AsyncSession = Depends(get_db)) -> dict:
    """Une correction humaine : les champs donnés changent, la ligne devient `par=humain` et `validee`."""
    l = await _ligne(db, volet, ligne_id)
    champs = CORRIGIBLES[volet]
    inconnus = [k for k in corps if k not in champs]
    if inconnus:
        raise HTTPException(400, f"Champ non corrigible : {', '.join(inconnus)}")
    if not corps:
        raise HTTPException(400, "Rien à corriger.")
    for k, v in corps.items():
        valeurs = champs[k]
        if valeurs is not None and v not in valeurs:
            raise HTTPException(400, f"Valeur refusée pour {k} : {v!r} (attendu : {', '.join(valeurs)})")
        if k in ("nom", "lettre", "personne") and (not isinstance(v, str) or not v.strip()):
            raise HTTPException(400, f"{k} ne peut pas être vide.")
        if k in ("reprend", "membres") and not isinstance(v, list):
            raise HTTPException(400, f"{k} doit être une liste.")
        setattr(l, k, v.strip() if isinstance(v, str) else v)
    l.par, l.statut = "humain", "validee"
    l.decide_par, l.decide_le = audit.auteur_courant(), datetime.now(timezone.utc)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Une autre ligne porte déjà cette valeur (nom ou clé en double).")
    return _rendre(volet, l)


@router.post("/{volet}/valider-tout")
async def valider_tout(volet: str, corps: ValiderToutIn, db: AsyncSession = Depends(get_db)) -> dict:
    """« Tout valider ce volet » : les propositions ouvertes passent `validee`, signées comme une décision une à une.
    Les lignes déjà décidées ou refusées ne bougent pas, même citées dans `ids`."""
    modele = _volet(volet)
    filtre = [modele.statut == "proposee"]
    if corps.ids is not None:
        filtre.append(modele.id.in_(corps.ids))
    lignes = list((await db.execute(select(modele).where(*filtre))).scalars())
    auteur, quand = audit.auteur_courant(), datetime.now(timezone.utc)
    for l in lignes:
        l.statut, l.decide_par, l.decide_le = "validee", auteur, quand
    await db.commit()
    log.info("partages_cible_valider_tout", volet=volet, lignes=len(lignes))
    return {"validees": len(lignes), **await _tout(db)}


@router.post("/{volet}/remise-a-zero")
async def remise_a_zero(volet: str, corps: RemiseAZeroIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Efface les propositions ouvertes du volet (ou tout, si demandé). Les partages entraînent leurs dossiers et droits."""
    modele = _volet(volet)
    filtre = [] if corps.tout else [modele.statut == "proposee"]
    ids = list((await db.execute(select(modele.id).where(*filtre))).scalars())
    # Les dépendants sont effacés explicitement : SQLite (tests) n'applique pas ON DELETE CASCADE sans pragma.
    if modele is PartageCible and ids:
        await db.execute(delete(DroitCible).where(DroitCible.partage_id.in_(ids)))
        await db.execute(delete(PartageCibleDossier).where(PartageCibleDossier.partage_id.in_(ids)))
    if modele is GroupeCible and ids:
        await db.execute(delete(DroitCible).where(DroitCible.groupe_id.in_(ids)))
    res = await db.execute(delete(modele).where(modele.id.in_(ids))) if ids else None
    await db.commit()
    log.info("partages_cible_remise_a_zero", volet=volet, tout=corps.tout, lignes=len(ids))
    return {"effacees": len(ids), **await _tout(db)}


# ─── Sorties (étape 6) : la cible VALIDÉE, et elle seule, téléchargeable — rien n'est exécuté ────────────

def _nom_sortie(base: str, extension: str) -> str:
    return f"{base}-{maintenant_local().strftime('%Y%m%d-%H%M')}.{extension}"


@router.get("/arborescence")
async def arborescence_cible(format: str = "pdf", db: AsyncSession = Depends(get_db)) -> Response:
    """L'arbre cible seul (partages par domaine, dossiers de premier niveau ; validé et à décider), en PDF ou en Markdown.
    C'est le bouton « Générer le PDF » de la fenêtre « Voir l'arbre » (23/12)."""
    if format not in ("md", "pdf"):
        raise HTTPException(400, "format : md ou pdf")
    md = arbre.markdown(await sorties.charger(db), audit.auteur_courant())
    log.info("partages_arborescence", format=format)
    if format == "md":
        return fichier_reponse(md.encode("utf-8"), _nom_sortie("arborescence-cible-nas-mato", "md"), "text/markdown; charset=utf-8")
    try:
        from services.export_service import rendre_pdf
        pdf = rendre_pdf(md, "Arborescence cible — NAS-MATO")
    except ImportError:
        raise HTTPException(500, "weasyprint non installé")
    return fichier_reponse(pdf, _nom_sortie("arborescence-cible-nas-mato", "pdf"), "application/pdf")


@router.get("/sorties")
async def sorties_resume(db: AsyncSession = Depends(get_db)) -> dict:
    """Ce que l'écran « Sorties » montre : la feuille de route par phases, la taille de la référence, les lecteurs par personne."""
    return sorties.resume(await sorties.charger(db))


@router.get("/sorties/feuille-de-route")
async def sorties_feuille(format: str = "md", db: AsyncSession = Depends(get_db)) -> Response:
    """La feuille de route DSM ordonnée (§ 10 du plan NAS), en Markdown (`format=md`) ou en PDF (`format=pdf`)."""
    if format not in ("md", "pdf"):
        raise HTTPException(400, "format : md ou pdf")
    c = await sorties.charger(db)
    md = sorties.feuille_markdown(c, sorties.feuille_de_route(c), audit.auteur_courant())
    log.info("partages_sorties_feuille", format=format)
    if format == "md":
        return fichier_reponse(md.encode("utf-8"), _nom_sortie("feuille-de-route-nas-mato", "md"), "text/markdown; charset=utf-8")
    try:
        from services.export_service import rendre_pdf
        pdf = rendre_pdf(md, "Feuille de route DSM — NAS-MATO", paysage=True)
    except ImportError:
        raise HTTPException(500, "weasyprint non installé")
    return fichier_reponse(pdf, _nom_sortie("feuille-de-route-nas-mato", "pdf"), "application/pdf")


@router.get("/sorties/reference-netsight")
async def sorties_reference(db: AsyncSession = Depends(get_db)) -> Response:
    """La cible validée au format `acces_nas_reference` de NetSight (D5), avec la date et l'auteur."""
    c = await sorties.charger(db)
    ref = sorties.reference_netsight(c, audit.auteur_courant())
    log.info("partages_sorties_reference", partages=len(ref["reference"]["droits"]))
    return fichier_reponse(sorties.reference_json(ref), _nom_sortie("reference-netsight-nas-mato", "json"), "application/json; charset=utf-8")


@router.get("/sorties/lecteurs/{personne}")
async def sorties_lecteurs(personne: str, db: AsyncSession = Depends(get_db)) -> Response:
    """Le script `net use` d'une personne (lignes validées seulement) ; `404` si rien n'est validé pour elle. Jamais exécuté ici."""
    c = await sorties.charger(db)
    if not any(l.personne == personne for l in c.lecteurs_valides):
        raise HTTPException(404, f"Aucun lecteur validé pour {personne}")
    script = sorties.script_lecteurs(personne, c.lecteurs)
    log.info("partages_sorties_lecteurs", personne=personne)
    nom = "".join(ch for ch in personne if ch.isalnum() or ch in "-_") or "lecteurs"
    return fichier_reponse(script.encode("ascii"), f"lecteurs-reseau-{nom}.cmd", "text/plain; charset=us-ascii")
