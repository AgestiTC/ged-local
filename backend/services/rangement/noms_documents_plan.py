"""
Noms de documents : le calcul (Rangement, plan `docs/plan-noms-documents.md`, 13/12/2026).

Lit les documents DÉJÀ dans la GED (leur texte est en base : ni le NAS ni Tika ne sont relus), demande à
l'IA locale la date, l'émetteur et l'objet, et pose des PROPOSITIONS de renommage sur place
(`par = "document"`). Rien n'est renommé avant validation et « Ranger ce lot ».

Au plus `PAR_PASSAGE` documents à la fois, enregistrés un par un : un arrêt ne perd rien, relancer
continue. Un document où l'IA n'a rien trouvé de sûr garde une ligne « sans place » (à nommer à la main) :
il n'est pas redemandé à l'IA à chaque passage.
"""

from __future__ import annotations

import os
import posixpath
from datetime import datetime, timezone
from typing import Awaitable, Callable

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from services.ollama_service import avec_usage
from services.rangement import noms_documents as nd
from services.rangement.depot import Connu, Depot, Emplacement
from utils.sql_like import commence_par

log = get_logger(__name__)

PAR = "document"
PAR_PASSAGE = 200
TEXTE_PLAFOND = 6_000     # le début d'un document porte la date, l'émetteur et l'objet
CLE_PROMPT = "rangement.nom_document"

#: (dossier, nom actuel, résumé, texte) → réponse JSON de l'IA. Injectable (tests sans Ollama).
Nommeur = Callable[[str, str, str, str], Awaitable[dict]]


@avec_usage("analyse")
async def nommer_par_ia(dossier: str, nom: str, resume: str, texte: str) -> dict:
    from services import prompts, runtime_config
    from services.ollama_service import OllamaService
    from utils.json_ia import lire_objet

    demande = prompts.rendre_cadre(CLE_PROMPT, dossier=dossier or "/", nom=nom, resume=resume or "(aucun)",
                                   texte=prompts.encadrer_donnee(texte, "document"))
    brut = await OllamaService().generate(demande, model=runtime_config.model_for("classement_plan"),
                                          format="json", num_predict=300)
    return lire_objet(brut, strict=False) or {}


async def _documents(db: AsyncSession, emp: Emplacement, sous: str | None) -> list[tuple]:
    """(id, chemin relatif) des documents de la GED avec du texte sous l'emplacement (ou `sous`)."""
    from models.document import Document
    racine = emp.racine.rstrip("/")
    prefixe = f"{racine}/{sous}/" if sous else f"{racine}/"
    lignes = (await db.execute(select(Document.id, Document.chemin).where(
        commence_par(Document.chemin, prefixe),
        func.lower(Document.extension).in_(sorted(nd.EXTENSIONS | {f".{e}" for e in nd.EXTENSIONS})),
        Document.statut.in_(("extracted", "enriched")), Document.texte_extrait.is_not(None))
        .order_by(Document.chemin))).all()
    return [(i, c[len(racine) + 1:]) for i, c in lignes]


def _deplace(chemin: str, en_mouvement: set[str]) -> bool:
    """Un dossier au-dessus attend-il un déplacement ou un renommage ? (le chemin changerait sous nos pieds)"""
    parent = posixpath.dirname(chemin)
    while parent:
        if parent in en_mouvement:
            return True
        parent = posixpath.dirname(parent)
    return False


async def calculer(db: AsyncSession, depot: Depot, emp: Emplacement, nommeur: Nommeur = nommer_par_ia, *,
                   sous: str | None = None, fmt: str = "scan", arret: Callable[[], bool] | None = None,
                   progres: Callable[[int, str], Awaitable[None]] | None = None, limite: int = PAR_PASSAGE) -> dict:
    """Propose un nom aux documents mal nommés de l'emplacement (ou du dossier `sous`)."""
    from models.document import Document
    from models.metadata import MetadonneeIA
    from models.plan_classement import PlanProposition
    from services.rangement import plan

    sous = plan.normaliser_sous(sous)
    documents = await _documents(db, emp, sous)
    if not documents:
        return {"statut": "ignore", "message": f"Aucun document de la GED avec du texte sous « {emp.racine}"
                f"{'/' + sous if sous else ''} » : le dossier n'est pas indexé, ou sa Source désigne le NAS autrement."}
    vagues = [(i, c) for i, c in documents if nd.vise(posixpath.basename(c))]
    lignes = {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id))).scalars().all()}
    en_mouvement = {c for c, p in lignes.items() if p.est_dossier and p.statut in ("proposee", "validee")}
    compte = {"vagues": len(vagues), "proposees": 0, "a_la_main": 0, "gardees": 0, "occupees": 0, "retirees": 0, "restent": 0}

    dossiers: dict[str, dict[str, Connu]] = {}
    pris: dict[str, set[str]] = {}
    a_faire: list[tuple] = []
    for doc_id, chemin in vagues:
        dossier, nom = posixpath.split(chemin)
        if dossier not in dossiers:
            dossiers[dossier] = await depot.enfants(emp.id, dossier)
            pris[dossier] = {n.casefold() for n in dossiers[dossier]} | {
                p.nouveau_nom.casefold() for c, p in lignes.items()
                if p.nouveau_nom and p.statut in ("proposee", "validee") and posixpath.dirname(c) == dossier}
        connu = dossiers[dossier].get(nom)
        if connu is None or connu.est_dossier:
            continue   # l'inventaire ne le voit pas (plus) : le prochain scan tranchera
        p = lignes.get(chemin)
        if p is not None and p.par == PAR and p.statut != "rangee" and p.taille == connu.taille:
            compte["gardees"] += 1
            continue
        if _deplace(chemin, en_mouvement) or (
                p is not None and p.par != PAR and (p.statut in ("proposee", "validee") or p.nouveau_nom)):
            compte["occupees"] += 1   # un déplacement à décider passe d'abord
            continue
        a_faire.append((doc_id, chemin, connu.taille))

    message_ia = None
    faits = a_faire[:max(1, limite)]
    traites = 0
    for doc_id, chemin, taille in faits:
        if arret is not None and arret():
            break
        ligne = (await db.execute(select(func.substr(Document.texte_extrait, 1, TEXTE_PLAFOND), MetadonneeIA.resume)
                                  .outerjoin(MetadonneeIA, MetadonneeIA.document_id == Document.id)
                                  .where(Document.id == doc_id))).first()
        texte = (ligne[0] or "").strip() if ligne else ""
        dossier, nom = posixpath.split(chemin)
        reconnu = nd.Reconnu(None, None, None, 0.0)
        if len(texte) >= 20:
            await db.commit()   # jamais de transaction ouverte pendant que l'IA réfléchit
            try:
                reconnu = nd.lire_reponse(await nommeur(dossier, nom, (ligne[1] or "")[:400], texte), texte)
            except Exception as exc:  # noqa: BLE001 — IA indisponible : ce qui est fait reste, on reprendra
                log.warning("Noms de documents : IA indisponible", emplacement_id=emp.id, erreur=str(exc))
                message_ia = f"IA indisponible ({type(exc).__name__}) : relance plus tard, ce qui est fait est gardé"
                break
        traites += 1
        voulu = nd.nom_voulu(reconnu, nom, fmt)
        if voulu is not None and voulu.casefold() != nom.casefold():
            voulu = nd.nom_libre(voulu, pris[dossier])
            pris[dossier].add(voulu.casefold())
        else:
            voulu = None
        p = lignes.get(chemin) or await plan.proposition_pour(db, emp.id, chemin)
        lignes[chemin] = p
        p.est_dossier, p.taille, p.destination, p.nouveau_nom, p.contenu = False, taille, dossier, voulu, False
        p.noeud_id = p.regle_id = p.noms_prevus = None
        p.par, p.raison, p.confiance = PAR, _raison(reconnu, voulu), reconnu.confiance
        p.statut = "proposee" if voulu else "sans_place"
        p.destination = dossier if voulu else None
        p.valide_par = p.valide_le = None
        p.calcule_le = datetime.now(timezone.utc)
        compte["proposees" if voulu else "a_la_main"] += 1
        await db.commit()
        if progres is not None and traites % 5 == 0:
            await progres(int(100 * traites / len(faits)), f"{traites} / {len(faits)} documents lus")

    # Une proposition ouverte dont le fichier n'est plus là (ou a été renommé à la main) n'a plus d'objet.
    for chemin, p in lignes.items():
        if p.par == PAR and p.statut in ("proposee", "sans_place") and plan.dans_le_dossier(chemin, sous):
            dossier, nom = posixpath.split(chemin)
            if dossier not in dossiers:
                dossiers[dossier] = await depot.enfants(emp.id, dossier)
            if nom not in dossiers[dossier]:
                await db.delete(p)
                compte["retirees"] += 1
    await db.commit()
    compte["restent"] = len(a_faire) - traites
    return {"statut": "termine", **compte, "message": _message(compte, message_ia)}


def _raison(r: nd.Reconnu, voulu: str | None) -> str:
    ecartes = f" (non confirmé par le texte : {', '.join(r.ecartes)})" if r.ecartes else ""
    if voulu is None:
        return "Nom à donner à la main : l'IA n'a rien trouvé d'assez sûr" + ecartes
    return ("Lu dans le document : " + ", ".join(
        f"{t} {v}" for t, v in (("date", r.date), ("émetteur", r.emetteur), ("objet", r.objet)) if v) + ecartes)[:500]


def _message(c: dict, message_ia: str | None) -> str:
    morceaux = [f"{c['proposees']} nom(s) proposé(s) sur {c['vagues']} document(s) au nom qui ne dit rien"]
    for cle, texte in (("a_la_main", "à nommer à la main (onglet « Sans place »)"), ("gardees", "déjà traité(s)"),
                       ("occupees", "attendent une autre décision"), ("restent", "restent à lire : relance pour continuer")):
        if c[cle]:
            morceaux.append(f"{c[cle]} {texte}")
    if message_ia:
        morceaux.append(message_ia)
    return " ; ".join(morceaux) + "."


async def suivre_fiche(db: AsyncSession, ancien: str, nouveau: str) -> bool:
    """La fiche de la GED suit son fichier (renommé ou déplacé par un lot, ou remis par une annulation) :
    même identifiant, donc mêmes étiquettes, corrections et partages. Sans ça, la synchronisation, qui
    reconnaît un fichier à son NOM et sa taille, verrait « un disparu + un nouveau ». Ne valide pas."""
    from models.document import Document
    from models.document_infos import DocumentInfos
    if os.sep != "/":   # poste de développement Windows : la base écrit toujours « / »
        ancien, nouveau = ancien.replace(os.sep, "/"), nouveau.replace(os.sep, "/")
    if ancien == nouveau:
        return False
    if (await db.execute(select(Document.id).where(Document.chemin == nouveau).limit(1))).first() is not None:
        return False   # la synchronisation l'a déjà vu à sa nouvelle place
    fiches = (await db.execute(select(Document).where(Document.chemin == ancien))).scalars().all()
    if len(fiches) != 1:
        return False
    fiches[0].chemin, fiches[0].nom = nouveau, posixpath.basename(nouveau)
    # Date et évènement proposés d'après le nom et le dossier : à refaire à la nouvelle place.
    await db.execute(update(DocumentInfos).where(DocumentInfos.document_id == fiches[0].id)
                     .values(entete_lu_le=None, entete_empreinte=None))
    return True
