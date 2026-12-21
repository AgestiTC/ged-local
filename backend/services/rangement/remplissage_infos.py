"""
Rangement › Plan — « Remplir en masse… » (plan docs/plan-metadonnees-en-masse.md, étape 4, 21/12/2026).
=======================================================================================================
Une personne donne une date, un lieu, un évènement, des étiquettes ou des personnes à tout un dossier, ou aux
fichiers qu'elle garde cochés. L'aperçu et l'écriture passent par le MÊME calcul (`_calculer`).

- Date, lieu, évènement (`documents_infos`) : trois niveaux, du plus prudent au plus fort (`NIVEAUX`). Une valeur
  déjà saisie à la main ne cède que si la personne le demande en plus.
- Étiquettes et personnes (fiche IA) : AJOUTÉES à ce qui existe, jamais retirées, puis marquées comme corrigées à la
  main (`services/corrections.py`) : l'IA ne les réécrira plus. Une photo sans fiche en reçoit une, comme lorsqu'on
  l'annote depuis sa page ; son statut ne change pas.
- Un remplissage = un lot, annulé par `cartouche_infos.annuler`. Rien n'est écrit sur le NAS (décision D1).
"""

from __future__ import annotations

import posixpath
import uuid
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from models.document_infos import DocumentInfos, DocumentInfosChangement, DocumentInfosLot
from models.metadata import MetadonneeIA
from services import corrections
from services.rangement import cartouche_infos as ci
from services.rangement.depot import Emplacement
from services.rangement.infos_documents import DateLue, Valeur, peut_ecrire
from services.rangement.lecture_photos import EXTENSIONS, assurer_lignes

NIVEAUX = ("vides", "propositions", "tout")
CHAMPS_INFOS = ("date", "lieu", "evenement")
#: Champ du cartouche → champ de la fiche IA que la saisie protège.
CHAMPS_FICHE = {"tags": "tags", "personnes": "entites"}
#: Une propriété propre à certains champs, à côté de la valeur.
EN_PLUS = {"date": "precision", "lieu": "pays"}
APERCU_MAX = 200


@dataclass(frozen=True)
class Saisie:
    date: DateLue | None = None
    lieu: str | None = None
    pays: str | None = None
    evenement: str | None = None
    tags: tuple[str, ...] = ()
    personnes: tuple[str, ...] = ()
    niveau: str = "vides"
    saisies_aussi: bool = False       # remplacer aussi ce qui a été saisi à la main (niveau « tout »)

    @property
    def champs(self) -> list[str]:
        return [c for c in (*CHAMPS_INFOS, *CHAMPS_FICHE) if getattr(self, c)]

    def resume(self) -> dict[str, Any]:
        """Ce qui a été demandé, gardé avec le lot."""
        r: dict[str, Any] = {"champs": self.champs, "niveau": self.niveau, "saisies_aussi": self.saisies_aussi}
        if self.date:
            r["date"], r["precision"] = self.date.jour.isoformat(), self.date.precision
        for c in ("lieu", "pays", "evenement"):
            if getattr(self, c):
                r[c] = getattr(self, c)
        for c in CHAMPS_FICHE:
            if getattr(self, c):
                r[c] = list(getattr(self, c))
        return r


@dataclass(frozen=True)
class Portee:
    """Où : un dossier (et ses sous-dossiers), ou un groupe de « Voir », moins ce qui est décoché."""
    sous: str | None = None
    nature: str = "tout"                                        # tout | photos | documents
    groupe: tuple[str, str, str, str | None, str | None] | None = None      # champ, état, dossier, source, valeur
    seulement: frozenset[uuid.UUID] | None = None
    exclure: frozenset[uuid.UUID] = field(default_factory=frozenset)


# --------------------------------------------------------------------------- #
# Règles (PURES)                                                               #
# --------------------------------------------------------------------------- #
def permis(actuelle: Valeur | None, nouvelle: Valeur, niveau: str, saisies_aussi: bool) -> bool:
    """Ce niveau laisse-t-il la saisie prendre la place de l'actuelle ? Une valeur refusée compte comme vide."""
    if actuelle is None or actuelle.etat == "refusee":
        return True
    if niveau == "vides":
        return False
    return peut_ecrire(actuelle, nouvelle, remplacer=niveau == "tout", remplacer_main=saisies_aussi)


def a_ajouter(existants: list[str], voulus: tuple[str, ...]) -> list[str]:
    """Les voulus absents des existants, sans tenir compte des majuscules."""
    deja = {str(x).strip().casefold() for x in existants}
    return [v for v in voulus if v.casefold() not in deja]


def sans_doublon(textes: list[str]) -> tuple[str, ...]:
    """Les textes non vides, une fois chacun."""
    vus: dict[str, str] = {}
    for t in textes:
        if t:
            vus.setdefault(t.casefold(), t)
    return tuple(vus.values())


def _famille(actuelle: Valeur | None) -> str:
    if actuelle is None or actuelle.etat == "refusee":
        return "vides"
    if actuelle.etat != "posee":
        return "propositions"
    return "saisies" if actuelle.source == "main" else "connues"


def _voulu(saisie: Saisie, champ: str) -> tuple[Any, str | None]:
    """La valeur demandée et ce qui l'accompagne (précision ou pays)."""
    if champ == "date":
        return saisie.date.jour, saisie.date.precision
    return getattr(saisie, champ), saisie.pays if champ == "lieu" else None


def _changement_infos(ligne: Any, champ: str, saisie: Saisie, compte: Counter) -> dict[str, Any] | None:
    plus = EN_PLUS.get(champ)
    valeur, supplement = _voulu(saisie, champ)
    etat = getattr(ligne, f"{champ}_etat", None)               # `ligne` None : rien n'est connu de ce fichier
    avant = actuelle = None
    if etat:
        avant = {k: ci.en_texte(getattr(ligne, f"{champ}_{k}"))
                 for k in ("valeur", "source", "etat", "note", *((plus,) if plus else ()))}
        actuelle = Valeur(getattr(ligne, f"{champ}_valeur"), avant["source"], etat)
        if etat == "posee" and (actuelle.valeur, avant.get(plus)) == (valeur, supplement):
            compte["identiques"] += 1
            return None
    if not permis(actuelle, Valeur(valeur, "main", "posee"), saisie.niveau, saisie.saisies_aussi):
        compte["gardees"] += 1
        return None
    compte[_famille(actuelle)] += 1
    apres = {"valeur": ci.en_texte(valeur), "source": "main", "etat": "posee", "note": None}
    return {"avant": avant, "apres": {**apres, plus: supplement} if plus else apres}


def _liste(fiche: Any, champ: str) -> list[str] | None:
    """Les étiquettes ou les personnes d'une fiche ; None = rien n'y était écrit."""
    if fiche is None:
        return None
    if champ == "tags":
        v = fiche.tags
    else:
        v = fiche.entites.get("personnes") if isinstance(fiche.entites, dict) else None
    return list(v) if isinstance(v, (list, tuple)) else None


def _changement_fiche(fiche: Any, champ: str, voulus: tuple[str, ...], compte: Counter) -> dict[str, Any] | None:
    actuels = _liste(fiche, champ)
    ajout = a_ajouter(actuels or [], voulus)
    if not ajout:
        compte["identiques"] += 1
        return None
    compte["ajouts"] += 1
    return {"avant": {"valeur": actuels, "fiche": fiche is not None,
                      "manuel": CHAMPS_FICHE[champ] in corrections.manuels(fiche)},
            "apres": {"valeur": [*(actuels or []), *ajout]}}


# --------------------------------------------------------------------------- #
# Calculer                                                                     #
# --------------------------------------------------------------------------- #
async def _fichiers(db: AsyncSession, emp: Emplacement, p: Portee) -> list:
    """Les fichiers de la portée : (id, chemin, extension, à lire ?, position GPS ?)."""
    q = (select(Document.id, Document.chemin, Document.extension, ci.a_lire_sql().label("a_lire"),
                DocumentInfos.latitude.is_not(None).label("position")).select_from(Document)
         .outerjoin(DocumentInfos, DocumentInfos.document_id == Document.id)
         .where(*ci.concernes(ci.perimetre(emp, p.sous))).order_by(Document.chemin))
    if p.nature != "tout":
        photo = Document.extension.in_(EXTENSIONS)
        q = q.where(photo if p.nature == "photos" else ~photo)
    lignes = (await db.execute(q)).all()
    if p.groupe is not None:
        champ, etat, *cle = p.groupe
        voulus = await ci.ids_du_groupe(db, emp, p.sous, champ, etat, tuple(cle))
        lignes = [x for x in lignes if x.id in voulus]
    return [x for x in lignes if x.id not in p.exclure and (p.seulement is None or x.id in p.seulement)]


async def _calculer(db: AsyncSession, ids: list[uuid.UUID], saisie: Saisie, *, verrou: bool
                    ) -> tuple[dict[uuid.UUID, dict[str, dict]], dict[str, Counter], dict[uuid.UUID, Any]]:
    """Pour chaque fichier, ce qui changerait ; les comptes par champ ; les fiches IA lues.
    `verrou` : les lignes restent tenues jusqu'à l'écriture."""
    champs_infos = [c for c in saisie.champs if c in CHAMPS_INFOS]
    champs_fiche = [c for c in saisie.champs if c in CHAMPS_FICHE]
    comptes: dict[str, Counter] = {c: Counter() for c in saisie.champs}
    changes: dict[uuid.UUID, dict[str, dict]] = {}
    fiches: dict[uuid.UUID, Any] = {}
    I, M = DocumentInfos, MetadonneeIA  # noqa: E741

    async def lire(q, modele, lot) -> dict:
        q = q.where(modele.document_id.in_(lot)).order_by(modele.document_id)
        return {x.document_id: x for x in (await db.execute(q.with_for_update() if verrou else q)).all()}

    for n in range(0, len(ids), ci.LOT_SQL):
        lot = ids[n:n + ci.LOT_SQL]
        infos = await lire(select(*I.__table__.columns), I, lot) if champs_infos else {}
        if champs_fiche:
            fiches |= await lire(select(M.id, M.document_id, M.tags, M.entites, M.champs_manuels, M.categorie_manuelle),
                                 M, lot)
        for i in lot:
            siens = {c: _changement_infos(infos.get(i), c, saisie, comptes[c]) for c in champs_infos}
            siens |= {c: _changement_fiche(fiches.get(i), c, getattr(saisie, c), comptes[c]) for c in champs_fiche}
            if siens := {c: v for c, v in siens.items() if v is not None}:
                changes[i] = siens
    return changes, comptes, fiches


async def apercu(db: AsyncSession, emp: Emplacement, portee: Portee, saisie: Saisie) -> dict[str, Any]:
    """Ce que ferait le remplissage. N'écrit rien."""
    fichiers = await _fichiers(db, emp, portee)
    changes, comptes, _ = await _calculer(db, [x.id for x in fichiers], saisie, verrou=False)
    touches = [x for x in fichiers if x.id in changes]
    return {
        "fichiers": len(fichiers), "changes": len(touches), "champs": {c: dict(n) for c, n in comptes.items()},
        # Une date saisie avant la lecture empêchera celle de l'appareil d'être retenue : à dire avant.
        "photos_non_lues": sum(1 for x in touches if x.a_lire and x.extension in EXTENSIONS and "date" in changes[x.id]),
        # De même, un lieu saisi passera devant la commune tirée de la position (étape 5).
        "photos_avec_position": sum(1 for x in touches if x.position and "lieu" in changes[x.id]),
        "lignes": [{"id": str(x.id), "nom": posixpath.basename(x.chemin), "dossier": ci.dossier_de(emp, x.chemin),
                    "changements": changes[x.id]} for x in touches[:APERCU_MAX]]}


# --------------------------------------------------------------------------- #
# Écrire                                                                       #
# --------------------------------------------------------------------------- #
async def remplir(db: AsyncSession, emp: Emplacement, portee: Portee, saisie: Saisie, qui: str | None) -> dict[str, Any]:
    rien = {"lot_id": None, "nb": 0, "fichiers": 0}
    ids = [x.id for x in await _fichiers(db, emp, portee)]
    prevus, _, fiches = await _calculer(db, ids, saisie, verrou=False)
    if not prevus:
        return rien
    # Les lignes manquantes d'abord, puis tout est relu sous verrou : la lecture de nuit ou l'IA ont pu passer.
    await assurer_lignes(db, DocumentInfos, [i for i, x in prevus.items() if any(c in CHAMPS_INFOS for c in x)])
    nees = await assurer_lignes(db, MetadonneeIA, [
        i for i, x in prevus.items() if i not in fiches and any(c in CHAMPS_FICHE for c in x)])
    changes, _, fiches = await _calculer(db, list(prevus), saisie, verrou=True)
    nb = sum(len(x) for x in changes.values())
    if not nb:
        await db.rollback()
        return rien
    for i in nees:
        for c in CHAMPS_FICHE:
            if c in changes.get(i, {}):
                changes[i][c]["avant"]["fiche"] = False
    dossier = portee.groupe[2] if portee.groupe else portee.sous
    lot = DocumentInfosLot(portee=ci.perimetre(emp, dossier or None), valeurs=saisie.resume(), nb=nb, cree_par=qui)
    db.add(lot)
    await db.flush()
    lignes = [{"lot_id": lot.id, "document_id": i, "champ": c, **x} for i, siens in changes.items() for c, x in siens.items()]
    for n in range(0, len(lignes), ci.LOT_SQL):
        await db.execute(insert(DocumentInfosChangement), lignes[n:n + ci.LOT_SQL])
    await _ecrire_infos(db, changes, saisie)
    await _ecrire_fiches(db, changes, fiches)
    lot_id = str(lot.id)
    await db.commit()
    return {"lot_id": lot_id, "nb": nb, "fichiers": len(changes)}


async def _ecrire_infos(db: AsyncSession, changes: dict, saisie: Saisie) -> None:
    # Les fichiers qui changent des mêmes champs s'écrivent ensemble : une seule réécriture par ligne.
    ensemble: dict[tuple[str, ...], list[uuid.UUID]] = {}
    for i, siens in changes.items():
        ensemble.setdefault(tuple(c for c in CHAMPS_INFOS if c in siens), []).append(i)
    for champs, ids in ensemble.items():
        valeurs: dict[str, Any] = {}
        for champ in champs:
            valeur, supplement = _voulu(saisie, champ)
            valeurs |= {f"{champ}_valeur": valeur, f"{champ}_source": "main", f"{champ}_etat": "posee", f"{champ}_note": None}
            if champ in EN_PLUS:
                valeurs[f"{champ}_{EN_PLUS[champ]}"] = supplement
        for n in range(0, len(ids) if champs else 0, ci.LOT_SQL):
            await db.execute(update(DocumentInfos).where(DocumentInfos.document_id.in_(ids[n:n + ci.LOT_SQL]))
                             .values(**valeurs).execution_options(synchronize_session=False))


async def _ecrire_fiches(db: AsyncSession, changes: dict, fiches: dict) -> None:
    lignes = []
    for i, siens in changes.items():
        poses = {c: x["apres"]["valeur"] for c, x in siens.items() if c in CHAMPS_FICHE}
        if not poses:
            continue
        f = fiches[i]
        marque = MetadonneeIA(champs_manuels=f.champs_manuels, categorie_manuelle=f.categorie_manuelle)
        corrections.marquer(marque, [CHAMPS_FICHE[c] for c in poses])
        ligne = {"id": f.id, "champs_manuels": marque.champs_manuels, "corrige_le": marque.corrige_le}
        if "tags" in poses:
            ligne["tags"] = poses["tags"]
        if "personnes" in poses:
            ligne["entites"] = {**(f.entites if isinstance(f.entites, dict) else {}), "personnes": poses["personnes"]}
        lignes.append(ligne)
    for n in range(0, len(lignes), ci.LOT_SQL):
        await db.execute(update(MetadonneeIA), lignes[n:n + ci.LOT_SQL])


# --------------------------------------------------------------------------- #
# Annuler (appelé par `cartouche_infos.annuler`)                               #
# --------------------------------------------------------------------------- #
async def remettre_fiches(db: AsyncSession, changements: list[DocumentInfosChangement]) -> int:
    """Remet étiquettes et personnes comme avant, sauf si la liste a changé depuis. Rend le nombre remis."""
    if not changements:
        return 0
    fiches = {x.document_id: x for x in (await db.execute(select(MetadonneeIA).where(
        MetadonneeIA.document_id.in_({c.document_id for c in changements}))
        .order_by(MetadonneeIA.document_id).with_for_update())).scalars()}
    remis, nees = 0, set()
    for c in changements:
        fiche, avant = fiches.get(c.document_id), c.avant or {}
        if fiche is None or _liste(fiche, c.champ) != c.apres["valeur"]:
            continue
        if c.champ == "tags":
            fiche.tags = avant.get("valeur")
        else:
            entites = {k: v for k, v in fiche.entites.items() if k != "personnes"}
            if avant.get("valeur") is not None:
                entites["personnes"] = avant["valeur"]
            fiche.entites = entites
        if not avant.get("manuel"):
            corrections.rendre_a_ia(fiche, {CHAMPS_FICHE[c.champ]})
        if not avant.get("fiche"):
            nees.add(c.document_id)
        remis += 1
    for i in nees:            # créée par ce lot et restée vide depuis : elle repart avec lui
        f = fiches[i]
        if not (f.tags or f.entites or f.categorie or f.resume or f.mots_cles or f.modele_utilise or corrections.manuels(f)):
            await db.delete(f)
    return remis
