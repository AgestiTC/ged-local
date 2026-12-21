"""
Rangement › Plan — cartouche « Métadonnées » (plan docs/plan-metadonnees-en-masse.md, étapes 3 et 4).
================================================================================================
Ce que la GED sait de la date, du lieu et de l'évènement des fichiers d'un emplacement (ou d'un de ses dossiers),
et la validation en masse de ce qu'elle propose. Rien n'est écrit sur le NAS (décision D1).

- Deux natures : les PHOTOS (JPEG, HEIC) et les DOCUMENTS dont la GED a lu le texte.
- Une décision porte sur tout le périmètre ou sur un groupe (un dossier et une source, et la valeur pour un
  lieu ou un évènement). Elle ne touche QUE les valeurs encore dans l'état affiché : une saisie n'est jamais écrasée.
- Chaque décision est un lot (`documents_infos_lots`), avec avant et après : elle s'annule d'un clic. Une valeur
  changée depuis garde son changement, et le lot est dit « annulé en partie ».
"""

from __future__ import annotations

import posixpath
import uuid
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import and_, case, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from models.document_infos import DocumentInfos, DocumentInfosChangement, DocumentInfosLot
from services.rangement.depot import Emplacement
from services.rangement.lecture_photos import EXTENSIONS, est_document
from utils.sql_like import commence_par

CHAMPS = ("date", "lieu", "evenement")
A_DECIDER = ("proposee", "a_verifier")
DECISIONS = ("posee", "refusee")
GROUPES_MAX = 300
LOT_SQL = 5_000
ANNULABLES = 20


def perimetre(emp: Emplacement, sous: str | None) -> str:
    racine = emp.racine.rstrip("/")
    return f"{racine}/{sous}" if sous else racine


def concernes(prefixe: str) -> tuple:
    """Les conditions communes : sous ce dossier, encore présents, photos ou documents."""
    return (commence_par(Document.chemin, prefixe + "/"), Document.statut != "absent",
            or_(Document.extension.in_(EXTENSIONS), est_document()))


def a_lire_sql():
    """1 si le fichier est encore à lire. Refusé par le NAS (`entete_lu_le` sans empreinte) : lu autant que possible."""
    I = DocumentInfos  # noqa: E741
    return case((or_(I.document_id.is_(None), I.entete_lu_le.is_(None),
                     and_(I.entete_empreinte.is_not(None), I.entete_empreinte != Document.hash_sha256)), 1), else_=0)


def _nature():
    return case((Document.extension.in_(EXTENSIONS), "photos"), else_="documents")


# --------------------------------------------------------------------------- #
# Compter et montrer                                                           #
# --------------------------------------------------------------------------- #
async def comptes(db: AsyncSession, emp: Emplacement, sous: str | None) -> dict[str, Any]:
    """Par nature : total, encore à lire, positions GPS, et pour chaque champ le nombre dans chaque état."""
    I = DocumentInfos  # noqa: E741
    place = case((I.latitude.is_not(None), 1), else_=0)
    colonnes = (_nature(), a_lire_sql(), place, I.date_etat, I.lieu_etat, I.evenement_etat)
    lignes = (await db.execute(select(*colonnes, func.count()).select_from(Document)
                               .outerjoin(I, I.document_id == Document.id)
                               .where(*concernes(perimetre(emp, sous))).group_by(*colonnes))).all()
    r: dict[str, Any] = {}
    for nature in ("photos", "documents"):
        miennes = [x[1:] for x in lignes if x[0] == nature]
        champs = {}
        for rang, champ in ((2, "date"), (3, "lieu"), (4, "evenement")):
            c: Counter = Counter()
            for x in miennes:
                c[x[rang] or "inconnue"] += x[-1]
            champs[champ] = {e: c[e] for e in ("posee", "proposee", "a_verifier", "refusee", "inconnue")}
        r[nature] = {"total": sum(x[-1] for x in miennes), "a_lire": sum(x[-1] for x in miennes if x[0]),
                     "avec_position": sum(x[-1] for x in miennes if x[1]), **champs}
    return r


def _colonnes(champ: str):
    I = DocumentInfos  # noqa: E741
    return (getattr(I, f"{champ}_valeur"), getattr(I, f"{champ}_source"), getattr(I, f"{champ}_note"),
            I.date_precision if champ == "date" else None)


def _cle(champ: str, dossier: str, source: str | None, valeur: Any) -> tuple:
    """Ce qui se décide d'un clic : un dossier et une source ; pour un lieu ou un évènement, sa valeur aussi."""
    return (dossier, source, valeur if champ != "date" else None)


async def _lignes(db: AsyncSession, emp: Emplacement, sous: str | None, champ: str, etat: str, *, verrou: bool = False):
    valeur, source, note, precision = _colonnes(champ)
    q = (select(Document.id, Document.chemin, valeur, source, note, *(() if precision is None else (precision,)))
         .join(DocumentInfos, DocumentInfos.document_id == Document.id)
         .where(*concernes(perimetre(emp, sous)), getattr(DocumentInfos, f"{champ}_etat") == etat)
         .order_by(Document.chemin))
    return (await db.execute(q.with_for_update(of=DocumentInfos) if verrou else q)).all()


def dossier_de(emp: Emplacement, chemin: str) -> str:
    return posixpath.dirname(chemin)[len(emp.racine.rstrip("/")) + 1:]


def en_texte(valeur: Any) -> str | None:
    return valeur.isoformat() if isinstance(valeur, date) else valeur


async def groupes(db: AsyncSession, emp: Emplacement, sous: str | None, champ: str, etat: str) -> dict[str, Any]:
    """Ce qui est à décider, dossier par dossier, les plus gros d'abord."""
    par_cle: dict[tuple, dict[str, Any]] = {}
    lignes = await _lignes(db, emp, sous, champ, etat)
    for _, chemin, valeur, source, note, *precision in lignes:
        dossier = dossier_de(emp, chemin)
        g = par_cle.setdefault(_cle(champ, dossier, source, valeur), {
            "dossier": dossier, "source": source, "nb": 0, "de": valeur, "a": valeur, "precisions": set(), "note": note,
            "exemple": posixpath.basename(chemin)})
        g["nb"] += 1
        g["precisions"].update(precision)
        if champ == "date":
            g["de"], g["a"] = min(g["de"], valeur), max(g["a"], valeur)
        if g["note"] != note:
            g["note"] = "plusieurs raisons"
    ordonnes = sorted(par_cle.values(), key=lambda g: (-g["nb"], g["dossier"]))
    return {"total": len(lignes), "nb_groupes": len(ordonnes), "groupes": [
        {**g, "de": en_texte(g["de"]), "a": en_texte(g["a"]),
         "precision": next(iter(g["precisions"])) if len(g["precisions"]) == 1 else None, "precisions": None}
        for g in ordonnes[:GROUPES_MAX]]}


async def ids_du_groupe(db: AsyncSession, emp: Emplacement, sous: str | None, champ: str, etat: str,
                        groupe: tuple[str, str | None, str | None]) -> set[uuid.UUID]:
    """Les fichiers d'une ligne de « Voir »."""
    voulu = _cle(champ, *groupe)
    return {x[0] for x in await _lignes(db, emp, sous, champ, etat)
            if _cle(champ, dossier_de(emp, x[1]), x[3], x[2]) == voulu}


# --------------------------------------------------------------------------- #
# Décider, annuler                                                             #
# --------------------------------------------------------------------------- #
async def decider(db: AsyncSession, emp: Emplacement, sous: str | None, champ: str, etat: str, decision: str,
                  qui: str | None, *, groupe: tuple[str, str | None, str | None] | None = None) -> dict[str, Any]:
    """Valide (`posee`) ou refuse (`refusee`) ce qui est dans l'état `etat`. `groupe` : (dossier, source, valeur),
    seulement ceux-là. Un lot est créé, sauf s'il n'y a rien à faire."""
    lignes = await _lignes(db, emp, sous, champ, etat, verrou=True)
    if groupe is not None:
        voulu = _cle(champ, *groupe)
        lignes = [x for x in lignes if _cle(champ, dossier_de(emp, x[1]), x[3], x[2]) == voulu]
    if not lignes:
        return {"lot_id": None, "nb": 0}
    portee = perimetre(emp, sous)
    if groupe is not None:
        portee = f"{perimetre(emp, None)}/{groupe[0]}".rstrip("/")
    lot = DocumentInfosLot(portee=portee, valeurs={"champ": champ, "de": etat, "vers": decision}, nb=len(lignes),
                           cree_par=qui)
    db.add(lot)
    await db.flush()
    changements = []
    for i, _, valeur, source, note, *precision in lignes:
        avant = {"valeur": en_texte(valeur), "source": source, "etat": etat, "note": note}
        if champ == "date":
            avant["precision"] = precision[0]
        changements.append({"lot_id": lot.id, "document_id": i, "champ": champ, "avant": avant,
                            "apres": {**avant, "etat": decision}})
    for n in range(0, len(changements), LOT_SQL):
        morceau = changements[n:n + LOT_SQL]
        await db.execute(insert(DocumentInfosChangement), morceau)
        await db.execute(update(DocumentInfos).where(DocumentInfos.document_id.in_([c["document_id"] for c in morceau]))
                         .values({f"{champ}_etat": decision}).execution_options(synchronize_session=False))
    await db.commit()
    return {"lot_id": str(lot.id), "nb": len(lignes)}


def lot_json(lot: DocumentInfosLot, racine: str) -> dict[str, Any]:
    v = lot.valeurs or {}         # une décision (`champ`, `vers`) ou un remplissage (`champs`)
    return {"id": str(lot.id), "dossier": lot.portee[len(racine) + 1:], "nb": lot.nb, "statut": lot.statut,
            "champs": v.get("champs") or [v.get("champ")], "vers": v.get("vers") or "remplie",
            "cree_par": lot.cree_par, "cree_le": lot.cree_le.isoformat() if lot.cree_le else None}


async def derniers_lots(db: AsyncSession, emp: Emplacement) -> list[dict[str, Any]]:
    """Les lots de cet emplacement encore annulables, le plus récent d'abord."""
    racine = perimetre(emp, None)
    lots = (await db.execute(select(DocumentInfosLot).where(
        DocumentInfosLot.statut == "applique",
        or_(DocumentInfosLot.portee == racine, commence_par(DocumentInfosLot.portee, racine + "/")))
        .order_by(DocumentInfosLot.cree_le.desc()).limit(ANNULABLES))).scalars().all()
    return [lot_json(x, racine) for x in lots]


async def annuler(db: AsyncSession, lot_id: uuid.UUID, qui: str | None) -> dict[str, Any] | None:
    """Remet chaque valeur comme avant le lot, sauf celles qui ont changé depuis. None = lot inconnu."""
    from services.rangement.remplissage_infos import CHAMPS_FICHE, remettre_fiches   # il importe ce module
    lot = await db.get(DocumentInfosLot, lot_id, with_for_update=True)
    if lot is None:
        return None
    if lot.statut != "applique":
        return {"statut": lot.statut, "remis": 0, "gardes": 0}
    remis = 0
    nb = lot.nb
    ids = sorted((await db.execute(select(DocumentInfosChangement.document_id).distinct()
                                   .where(DocumentInfosChangement.lot_id == lot_id))).scalars())
    for n in range(0, len(ids), LOT_SQL):
        docs = ids[n:n + LOT_SQL]
        infos = {x.document_id: x for x in (await db.execute(select(DocumentInfos).where(
            DocumentInfos.document_id.in_(docs)).order_by(DocumentInfos.document_id).with_for_update())).scalars()}
        # Tous les champs de ces documents : un remplissage peut en changer plusieurs.
        changements = (await db.execute(select(DocumentInfosChangement).where(
            DocumentInfosChangement.lot_id == lot_id, DocumentInfosChangement.document_id.in_(docs)))).scalars().all()
        remis += await remettre_fiches(db, [c for c in changements if c.champ in CHAMPS_FICHE])
        for c in changements:
            x = infos.get(c.document_id)
            if x is None or c.champ not in CHAMPS or any(
                    en_texte(getattr(x, f"{c.champ}_{k}")) != v for k, v in c.apres.items()):
                continue
            for k in c.apres:
                v = (c.avant or {}).get(k)
                setattr(x, f"{c.champ}_{k}", date.fromisoformat(v) if (c.champ, k) == ("date", "valeur") and v else v)
            remis += 1
        await db.flush()
        db.expunge_all()          # des dizaines de milliers de lignes : rien ne sert de les garder
    gardes = max(0, nb - remis)
    statut = "annule_partiel" if gardes else "annule"
    await db.execute(update(DocumentInfosLot).where(DocumentInfosLot.id == lot_id).values(
        statut=statut, annule_par=qui, annule_le=datetime.now(timezone.utc)))
    await db.commit()
    return {"statut": statut, "remis": remis, "gardes": gardes}
