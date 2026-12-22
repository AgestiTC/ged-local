"""
Rangement › Photos — les photos qui ne sont pas dans Synology Photos (plan docs/plan-photos-synology.md, étape 2).
=================================================================================================================
Lecture seule : tout vient de la base, ni le NAS ni Synology Photos ne sont sollicités.

- Une PHOTO : une image JPEG ou HEIC où un appareil a écrit la date de prise de vue (décision P3). Les autres images
  (logos, scans, images de sites) sont seulement comptées à côté.
- EN PLACE : le partage `photo`, ou `homes/<compte>/Photos` (même règle que `frontend/src/utils/synologyPhotos.ts`).
- Doublons PROBABLES : même taille et même seconde de prise de vue. L'empreinte en base ne peut pas servir : celle d'une
  image cataloguée est calculée sur son chemin, pas sur son contenu. Le contenu sera comparé avant tout déplacement.
- Les sauvegardes de téléphone et les partages de pochettes ne sont pas proposés.
"""

from __future__ import annotations

import asyncio
import posixpath
from collections import Counter
from collections.abc import Iterable
from typing import Any

from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from models.document_infos import DocumentInfos
from services import smb_chemins
from services.rangement.cartouche_infos import a_lire_sql
from services.rangement.lecture_photos import EXTENSIONS, PARTAGES_IGNORES

SAUVEGARDE_TELEPHONE = "mobilebackup"
#: La quarantaine (originaux déjà copiés, étape 4) et la corbeille DSM : jamais à ranger.
_MIS_DE_COTE = frozenset({"doublon-matoteque", "#recycle"})


def situer(chemin: str) -> tuple[str, str | None]:
    """(« en_place » | « telephone » | « ignoree » | « ailleurs », endroit). L'endroit est l'espace d'un compte
    (`smb://nas/homes/Tom`) ou un partage. PURE."""
    c = smb_chemins.decouper(chemin)
    if c is None:
        return "ignoree", None
    partage = c.partage.casefold()
    dossiers = [m for m in c.rel.split("/") if m][:-1]
    replies = [m.casefold() for m in dossiers]
    if partage in PARTAGES_IGNORES or any(m in _MIS_DE_COTE for m in replies):
        return "ignoree", None
    if partage == "photo" or (partage == "homes" and replies[1:2] == ["photos"]):
        return "en_place", None
    if SAUVEGARDE_TELEPHONE in replies:
        return "telephone", None
    return "ailleurs", smb_chemins.composer(c.hote, c.partage, f"/{dossiers[0]}" if partage == "homes" and dossiers else "/")


def regrouper(lignes: Iterable[tuple]) -> dict[str, Any]:
    """`lignes` : (chemin, taille, prise de vue, commune retenue, encore à lire). Par dossier direct ; l'écran
    additionne les sous-dossiers. PURE."""
    en_place: set[tuple] = set()
    telephone = 0
    endroits: dict[str, Counter] = {}
    dossiers: dict[str, dict[str, Any]] = {}
    photos: list[tuple[str, tuple | None]] = []
    for chemin, taille, prise, lieu, a_lire in lignes:
        ou, endroit = situer(chemin)
        cle = (taille, prise) if taille and prise else None
        if ou == "en_place":
            en_place.add(cle)
        telephone += ou == "telephone"
        if endroit is None:
            continue
        e = endroits.setdefault(endroit, Counter())
        e["images"] += 1
        e["a_lire"] += bool(a_lire)
        dossier = posixpath.dirname(chemin)
        d = dossiers.setdefault(dossier, {"chemin": dossier, "endroit": endroit, "photos": 0, "autres": 0, "a_lire": 0, "octets": 0,
                                          "de": None, "a": None, "lieux": Counter(), "deja": 0, "doubles": 0})
        if prise is None:
            d["a_lire" if a_lire else "autres"] += 1
            continue
        e["photos"] += 1
        d["photos"] += 1
        d["octets"] += taille or 0
        d["de"], d["a"] = min(d["de"] or prise, prise), max(d["a"] or prise, prise)
        if lieu:
            d["lieux"][lieu] += 1
        photos.append((dossier, cle))
    exemplaires = Counter(cle for _, cle in photos if cle)
    for dossier, cle in photos:
        if cle is None:
            continue
        if cle in en_place:
            dossiers[dossier]["deja"] += 1
        elif exemplaires[cle] > 1:
            dossiers[dossier]["doubles"] += 1
    return {
        "telephone": telephone,
        "endroits": [{"chemin": k, "images": e["images"], "photos": e["photos"], "a_lire": e["a_lire"]}
                     for k, e in sorted(endroits.items(), key=lambda x: (-x[1]["photos"], -x[1]["images"], x[0]))],
        "dossiers": [{**d, "de": d["de"].date().isoformat(), "a": d["a"].date().isoformat(), "lieux": dict(d["lieux"])}
                     for _, d in sorted(dossiers.items()) if d["photos"]],
    }


async def lister(db: AsyncSession) -> dict[str, Any]:
    I = DocumentInfos  # noqa: E741
    lignes = (await db.execute(
        select(Document.chemin, Document.taille_octets, I.prise_le, case((I.lieu_etat == "posee", I.lieu_valeur)), a_lire_sql())
        .select_from(Document).outerjoin(I, I.document_id == Document.id)
        .where(Document.extension.in_(EXTENSIONS), Document.statut != "absent"))).all()
    # Plus de 100 000 images : le calcul ne doit pas bloquer les autres requêtes.
    return await asyncio.to_thread(regrouper, lignes)
