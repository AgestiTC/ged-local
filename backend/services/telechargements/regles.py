"""
SeedMover — créer et modifier une règle de récupération depuis Matothèque (étape 4, D5).

La destination n'est pas tapée : elle est choisie parmi les dossiers du plan de classement du Rangement
(partage, chemin), puis traduite en chemin RELATIF à la racine de la connexion de SeedMover choisie :
  - racine « / » ou « /volumeN » (la connexion voit les partages) → « /partage/chemin » ;
  - racine qui contient le partage (« /volume1/video », « /volume1/video/Films ») → la suite du chemin ;
  - autre racine → ce dossier n'est pas proposé pour cette connexion (on ne devine pas un montage).
Une règle créée ici part ARRÊTÉE : on la met en marche après un essai à blanc.
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.plan_classement import PlanNoeud
from services.telechargements.client import ClientSeedMover, ErreurSeedMover

SI_EXISTE = ("skip", "overwrite", "newer", "rename")
_VOLUME = re.compile(r"^/volume\d+(?=/|$)")


def _segments(chemin: str) -> list[str]:
    return [s for s in (chemin or "").replace("\\", "/").split("/") if s and s != "."]


def destination_pour(racine: str, partage: str, chemin: str) -> str | None:
    """Le dossier (partage, chemin) vu depuis une connexion de racine `racine`, ou None s'il n'y est pas."""
    if ".." in _segments(racine) or ".." in _segments(chemin):
        return None
    base = _segments(_VOLUME.sub("", (racine or "/").replace("\\", "/")))
    cible = [partage, *_segments(chemin)]
    if not base:
        return "/" + "/".join(cible)
    if base[0] != partage or cible[:len(base)] != base:
        return None
    return "/" + "/".join(cible[len(base):])


async def connexions(sm: ClientSeedMover) -> list[dict]:
    brut = await sm.appeler("GET", "/api/connections")
    if not isinstance(brut, list):
        raise ErreurSeedMover("Réponse de SeedMover inattendue.")
    return [c for c in brut if isinstance(c, dict) and c.get("id")]


async def options(db: AsyncSession, sm: ClientSeedMover) -> dict:
    """De quoi remplir le formulaire : connexions, stratégies de rangement, destinations du plan par connexion."""
    conns = await connexions(sm)
    strategies = await sm.appeler("GET", "/api/auto-download/strategies")
    noeuds = (await db.execute(select(PlanNoeud).order_by(PlanNoeud.partage, PlanNoeud.chemin))).scalars().all()
    destinations: list[dict] = []
    for c in conns:
        if c.get("readonly"):
            continue
        for n in noeuds:
            d = destination_pour(str(c.get("root_path") or "/"), n.partage, n.chemin)
            if d is not None:
                destinations.append({"connexion": str(c["id"]), "noeud_id": n.id, "chemin": d,
                                     "libelle": f"{n.partage} › {n.chemin}" if n.chemin else n.partage,
                                     "description": n.description})
    return {
        "connexions": [{"id": str(c["id"]), "nom": str(c.get("name") or c["id"])[:100], "type": c.get("kind"),
                        "lecture_seule": bool(c.get("readonly"))} for c in conns],
        "strategies": [{"id": str(s.get("name")), "libelle": str(s.get("label") or s.get("name"))}
                       for s in (strategies if isinstance(strategies, list) else []) if isinstance(s, dict)],
        "destinations": destinations,
        "plan_vide": not noeuds,
    }


async def corps_seedmover(db: AsyncSession, sm: ClientSeedMover, r: Any) -> dict:
    """La règle saisie dans Matothèque → le corps attendu par SeedMover. La destination est recalculée ici :
    jamais reprise telle quelle du navigateur."""
    conns = {str(c["id"]): c for c in await connexions(sm)}
    if r.source_conn not in conns:
        raise ValueError("Connexion source inconnue de SeedMover.")
    dest = conns.get(r.dest_conn)
    if dest is None or dest.get("readonly"):
        raise ValueError("Connexion de destination inconnue ou en lecture seule.")
    noeud = await db.get(PlanNoeud, r.noeud_id)
    if noeud is None:
        raise ValueError("Ce dossier n'est plus dans le plan de classement.")
    chemin = destination_pour(str(dest.get("root_path") or "/"), noeud.partage, noeud.chemin)
    if chemin is None:
        raise ValueError(f"« {noeud.partage} › {noeud.chemin} » n'est pas visible depuis cette connexion de SeedMover.")
    filtre = (r.filtre or "").strip() or ".*"
    try:
        re.compile(filtre)
    except re.error as e:
        raise ValueError(f"Filtre de noms invalide : {e}") from e
    return {"name": r.nom.strip(), "source_conn": r.source_conn, "source_subfolder": (r.sous_dossier or "").strip().strip("/"),
            "name_regex": filtre, "dest_conn": r.dest_conn, "dest_root": chemin,
            "strategy": r.strategie, "on_existing": r.si_existe}
