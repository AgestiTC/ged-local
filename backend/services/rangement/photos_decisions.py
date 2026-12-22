"""
Rangement › Photos — à qui sont les photos, et les préparer au rangement (plan docs/plan-photos-synology.md, étape 3).
=====================================================================================================================
Thomas décide par dossier : *Thomas*, *Marie-Laure*, *Commun* ou *Laisser ici*. La décision vaut pour les sous-dossiers
qui n'ont pas la leur. « Préparer » en tire, pour UN emplacement, des propositions VALIDÉES du plan (`par = "photos"`) :
le lot (aperçu à cocher, rangement, annulation) est celui de tout le Rangement. Rien n'est déplacé ici.

- On ne déplace que des PHOTOS (date de l'appareil, décision P3), fichier par fichier : les documents, logos et scans
  du dossier restent où ils sont.
- Le dossier garde son nom dans `Photos/` (P5), sous-dossiers compris ; en mode « mois », ou pour des photos posées à la
  racine du compte : `Photos/AAAA/AAAA-MM`.
- Une photo PROBABLEMENT déjà dans Synology Photos (même taille, même seconde de prise de vue) n'est pas proposée (P6) :
  elle reste où elle est, comptée à part. Rien n'est jamais écarté ni supprimé à cette étape.
- Dans un même emplacement (`homes/Tom/…` → `homes/Tom/Photos`), le lot DÉPLACE. Vers un autre emplacement déclaré
  (`photo`, un autre compte — étape 4), la proposition porte l'URI d'arrivée et le lot COPIE, contrôle l'empreinte,
  puis met l'original en quarantaine (`transferts_smb`). Sans emplacement déclaré au départ ou à l'arrivée, la
  décision est gardée et l'écran dit lequel déclarer.
- Les sauvegardes de téléphone et ce qui est déjà en place ne sont jamais touchés (`photos_a_ranger.situer`).
"""

from __future__ import annotations

import asyncio
import posixpath
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from models.document_infos import DocumentInfos
from models.photo_decision import CHOIX, MODES, PhotoDecision
from models.plan_classement import PlanProposition
from services import smb_chemins
from services.rangement.depot import Depot, Emplacement
from services.rangement.lecture_photos import EXTENSIONS
from services.rangement.photos_a_ranger import situer
from utils.sql_like import commence_par

PAR = "photos"
#: Le compte (`homes/<compte>`) de chaque personne. Thomas a aussi `tclement` (administrateur) : ses photos vont dans
#: `homes/Tom/Photos`, d'un compte à l'autre, donc à l'étape 4.
COMPTES = {"thomas": "Tom", "marie_laure": "MLB"}
LIBELLES = {"thomas": "Thomas", "marie_laure": "Marie-Laure", "commun": "Photos communes", "laisser": "Laisser ici"}
DOSSIER_PHOTOS = "Photos"
RESULTATS = ("preparees", "doublons", "sans_arrivee", "laissees", "introuvables", "deja_decidees", "retirees")


class PhotosRefus(ValueError):
    """Une demande impossible, avec un message montrable."""


# --------------------------------------------------------------------------- #
# Règles (PURES)                                                                #
# --------------------------------------------------------------------------- #
def sous(chemin: str, racine: str) -> bool:
    """`chemin` est `racine` ou dedans. Sans casse : SMB ne la distingue pas."""
    c, r = chemin.casefold().rstrip("/"), racine.casefold().rstrip("/")
    return c == r or c.startswith(r + "/")


def relatif(chemin: str, racine: str) -> str:
    """Le chemin dans `racine` (« » pour la racine elle-même). Suppose `sous(chemin, racine)`."""
    return chemin.rstrip("/")[len(racine.rstrip("/")):].strip("/")


def decision_de(dossier: str, decisions: dict[str, tuple[str, str]]) -> tuple[str, str, str] | None:
    """(dossier décidé, choix, mode) qui vaut pour `dossier` : la sienne, sinon celle du plus proche parent décidé."""
    meilleur = None
    for chemin, (choix, mode) in decisions.items():
        if sous(dossier, chemin) and (meilleur is None or len(chemin) > len(meilleur[0])):
            meilleur = (chemin, choix, mode)
    return meilleur


def cible(chemin: str, choix: str) -> str | None:
    """Le dossier de destination (absolu) pour ce choix, sur le même NAS ; None pour « laisser »."""
    c = smb_chemins.decouper(chemin)
    if c is None or choix == "laisser":
        return None
    if choix == "commun":
        return smb_chemins.composer(c.hote, "photo", "/")
    return smb_chemins.composer(c.hote, "homes", f"/{COMPTES[choix]}/{DOSSIER_PHOTOS}")


def destination(photo: str, decide: str, mode: str, prise: datetime, vers: str, endroit: str | None) -> str:
    """Le dossier (absolu) où ira la photo. Le dossier décidé garde son nom, sous-dossiers compris ; en mode « mois », ou
    pour un dossier décidé qui est la racine du compte (son nom serait celui du compte) : `AAAA/AAAA-MM`."""
    if mode == "mois" or (endroit is not None and sous(endroit, decide)):
        return f"{vers}/{prise:%Y}/{prise:%Y-%m}"
    reste = relatif(posixpath.dirname(photo), decide)
    return "/".join(x for x in (vers, posixpath.basename(decide.rstrip("/")), reste) if x)


def emplacement_pour(emps: Iterable[Emplacement], *chemins: str) -> Emplacement | None:
    """L'emplacement SMB actif qui contient tous ces chemins (le plus profond) : un lot ne déplace que dedans."""
    bons = [e for e in emps if e.est_smb and e.actif and all(sous(c, e.racine) for c in chemins)]
    return max(bons, key=lambda e: len(e.racine), default=None)


@dataclass(frozen=True)
class Candidate:
    chemin: str          # absolu
    taille: int
    vers: str            # dossier de destination, absolu
    choix: str


def choisir(lignes: Iterable[tuple], decisions: dict[str, tuple[str, str]], racine: str,
            arrivees: Iterable[str] = ()) -> tuple[list[Candidate], Counter]:
    """`lignes` : (chemin, taille, prise de vue) de TOUTES les photos datées. Rend les photos de `racine` à ranger, dans
    `racine` ou dans l'un des emplacements `arrivees` (leurs racines), et les comptes de celles qui ne le sont pas
    (doublons probables, sans emplacement d'arrivée déclaré, laissées)."""
    arrivees = tuple(arrivees)
    en_place: set[tuple] = set()
    retenues: list[tuple[Candidate, tuple]] = []
    compte: Counter = Counter()
    for chemin, taille, prise in lignes:
        ou, endroit = situer(chemin)
        if ou == "en_place":
            en_place.add((taille, prise))
        if ou != "ailleurs" or not sous(chemin, racine):
            continue
        d = decision_de(posixpath.dirname(chemin), decisions)
        if d is None:
            continue
        decide, choix, mode = d
        vers = cible(chemin, choix)
        if vers is None:
            compte["laissees"] += 1
        elif not sous(vers, racine) and not any(sous(vers, r) for r in arrivees):
            compte["sans_arrivee"] += 1
        else:
            retenues.append((Candidate(chemin, int(taille or 0), destination(chemin, decide, mode, prise, vers, endroit),
                                       choix), (taille, prise)))
    sortie = []
    for c, cle in retenues:
        if cle in en_place:
            compte["doublons"] += 1
        else:
            sortie.append(c)
    return sortie, compte


def attente(chemin: str, choix: str, emps: Iterable[Emplacement]) -> tuple[int | None, str | None]:
    """(emplacement qui rangera — celui du DÉPART —, ou ce qu'on attend : « emplacement » à déclarer au départ,
    « arrivee » à déclarer à l'arrivée). PURE."""
    vers = cible(chemin, choix)
    if vers is None:
        return None, None
    emps = list(emps)
    depart = emplacement_pour(emps, chemin)
    if depart is None:
        return None, "emplacement"
    if emplacement_pour(emps, vers) is None:
        return None, "arrivee"
    return depart.id, None


# --------------------------------------------------------------------------- #
# Base                                                                          #
# --------------------------------------------------------------------------- #
async def _decisions(db: AsyncSession) -> list[PhotoDecision]:
    return list((await db.execute(select(PhotoDecision).order_by(PhotoDecision.chemin))).scalars().all())


async def decider(db: AsyncSession, depot: Depot, chemins: list[str], choix: str | None, mode: str,
                  par: str | None) -> dict[str, int]:
    """Pose (ou retire, `choix` None) la décision de ces dossiers. Les propositions préparées et pas encore rangées
    qu'elle touche sont retirées : « Préparer » les recalcule."""
    if choix is not None and choix not in CHOIX:
        raise PhotosRefus(f"Choix inconnu : {choix}")
    if mode not in MODES:
        raise PhotosRefus(f"Mode inconnu : {mode}")
    propres = sorted({c.rstrip("/") for c in chemins if c})
    if not propres:
        raise PhotosRefus("Aucun dossier choisi.")
    for chemin in propres:
        if situer(chemin + "/x.jpg")[0] != "ailleurs":
            raise PhotosRefus("Ce dossier n'est pas à ranger : il est déjà dans Synology Photos, ou c'est une sauvegarde "
                              "de téléphone.")
    existantes = {d.chemin: d for d in await _decisions(db)}
    maintenant = datetime.now(timezone.utc)
    for chemin in propres:
        d = existantes.get(chemin)
        if choix is None:
            if d is not None:
                await db.delete(d)
            continue
        if d is None:
            d = PhotoDecision(chemin=chemin)
            db.add(d)
        d.choix, d.mode, d.decide_par, d.decide_le = choix, mode, par, maintenant
    retirees = 0
    for emp in await depot.emplacements(actifs_seulement=True):
        for chemin in propres:
            if sous(emp.racine, chemin):
                cond = []   # tout l'emplacement est sous le dossier décidé
            elif sous(chemin, emp.racine):
                cond = [commence_par(PlanProposition.chemin, relatif(chemin, emp.racine) + "/")]
            else:
                continue
            r = await db.execute(delete(PlanProposition).where(
                PlanProposition.emplacement_id == emp.id, PlanProposition.par == PAR,
                PlanProposition.statut == "validee", *cond))
            retirees += r.rowcount or 0
    await db.commit()
    return {"dossiers": len(propres), "propositions_retirees": retirees}


async def _photos_datees(db: AsyncSession) -> list[tuple]:
    i = DocumentInfos
    return list((await db.execute(
        select(Document.chemin, Document.taille_octets, i.prise_le).join(i, i.document_id == Document.id)
        .where(Document.extension.in_(EXTENSIONS), Document.statut != "absent", i.prise_le.is_not(None)))).all())


async def preparer(db: AsyncSession, depot: Depot, emp: Emplacement, par: str | None) -> dict[str, int]:
    """Les photos décidées de cet emplacement deviennent des propositions VALIDÉES (l'accord vient d'être donné) qui
    attendent le lot. Recalculé à chaque fois : une proposition « photos » qui ne vaut plus est retirée."""
    if not emp.est_smb:
        raise PhotosRefus("Seul un emplacement du NAS lu par SMB se range ici.")
    decisions = {d.chemin: (d.choix, d.mode) for d in await _decisions(db)}
    lignes = await _photos_datees(db)
    # Plus de 100 000 photos à parcourir : le calcul ne doit pas bloquer les autres requêtes.
    arrivees = [e.racine for e in await depot.emplacements(actifs_seulement=True)
                if e.est_smb and e.id != emp.id and e.actif]
    candidates, compte = await asyncio.to_thread(choisir, lignes, decisions, emp.racine, arrivees)
    # Ce que le dernier scan a vu : la taille du lot, et une photo disparue depuis n'est pas proposée.
    presents: dict[str, int] = {}
    for dossier in {posixpath.dirname(c.chemin) for c in candidates}:
        for chemin, taille in await depot.fichiers(emp.id, relatif(dossier, emp.racine)):
            presents[chemin.casefold()] = taille
    existantes = {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id))).scalars().all()}
    maintenant = datetime.now(timezone.utc)
    voulues: set[str] = set()
    for c in candidates:
        rel = relatif(c.chemin, emp.racine)
        taille = presents.get(rel.casefold())
        if taille is None:
            compte["introuvables"] += 1   # pas vue au dernier scan : relancer un scan
            continue
        p = existantes.get(rel)
        if p is not None and p.par != PAR and p.statut in ("validee", "refusee", "rangee"):
            compte["deja_decidees"] += 1   # une décision prise ailleurs (Plan de classement) est gardée
            continue
        if p is not None and p.statut == "rangee":
            continue
        if p is None:
            p = existantes[rel] = PlanProposition(emplacement_id=emp.id, chemin=rel)
            db.add(p)
        voulues.add(rel)
        # Dans l'emplacement : un chemin relatif (le lot déplace). Ailleurs : l'URI d'arrivée (le lot copie, contrôle,
        # puis met l'original en quarantaine — étape 4).
        dest = relatif(c.vers, emp.racine) if sous(c.vers, emp.racine) else c.vers
        p.est_dossier, p.taille, p.destination, p.contenu = False, taille, dest, False
        p.noeud_id = p.regle_id = p.nouveau_nom = p.noms_prevus = None
        p.par, p.confiance, p.statut = PAR, 1.0, "validee"
        p.raison = f"Photos de {LIBELLES[c.choix]} → {dest}"
        p.valide_par, p.valide_le, p.calcule_le = par, maintenant, maintenant
        compte["preparees"] += 1
    for rel, p in existantes.items():
        if p.par == PAR and p.statut == "validee" and rel not in voulues:
            await db.delete(p)
            compte["retirees"] += 1
    await db.commit()
    return {k: compte[k] for k in RESULTATS}


async def etat(db: AsyncSession, depot: Depot) -> dict[str, Any]:
    """Les décisions et ce qui les rangera ; les emplacements SMB avec leurs photos préparées et pas encore rangées."""
    emps = await depot.emplacements(actifs_seulement=True)
    decisions = []
    for d in await _decisions(db):
        emp_id, attendu = attente(d.chemin, d.choix, emps)
        decisions.append({"chemin": d.chemin, "choix": d.choix, "mode": d.mode, "decide_par": d.decide_par,
                          "decide_le": d.decide_le.isoformat() if d.decide_le else None,
                          "emplacement_id": emp_id, "attente": attendu})
    preparees = dict((await db.execute(
        select(PlanProposition.emplacement_id, func.count())
        .where(PlanProposition.par == PAR, PlanProposition.statut == "validee")
        .group_by(PlanProposition.emplacement_id))).all())
    return {"decisions": decisions,
            "emplacements": [{"id": e.id, "libelle": e.libelle, "racine": e.racine, "preparees": preparees.get(e.id, 0)}
                             for e in emps if e.est_smb]}
