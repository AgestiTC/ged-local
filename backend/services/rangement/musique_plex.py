"""
Rangement — ce que Plex sait de la musique (demande de Thomas du 06/12/2026 : « même que media, avec Plex »).

Plex (réseau local, lecture seule) a identifié la plupart des albums : son artiste, son album et son année passent
AVANT les étiquettes des pistes. Une fois un album rangé, il donne aussi le nom de chaque morceau :
`01 - Titre.mp3`, ou `01 - Artiste - Titre.mp3` dans une compilation. Ce ne sont que des PROPOSITIONS de renommage
(`plan_propositions.nouveau_nom`, comme les titres d'épisodes) : rien n'est renommé ici.
"""

from __future__ import annotations

import posixpath
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.plan_classement import PlanAlbum, PlanProposition
from services.rangement import musique
from services.rangement.depot import Depot, Emplacement
from services.rangement.musique import Piste
from services.rangement.plex import BibliothequeMusique, PistePlex
from services.rangement.titres_episodes import cle_chemin, extension

PAR = "plex"
Index = dict[str, PistePlex]


def index(bibliotheques: Iterable[BibliothequeMusique], base: str) -> Index:
    """Les pistes de Plex par chemin relatif à l'emplacement (`/volume1/music/Musiques/x` → `Musiques/x`)."""
    sortie: Index = {}
    for b in bibliotheques:
        for racine in (d.rstrip("/") for d in b.dossiers):
            if posixpath.basename(racine).casefold() != musique.BASE.casefold():
                continue
            for p in b.pistes:
                if p.fichier.startswith(racine + "/"):
                    sortie[cle_chemin(musique.joindre(base, p.fichier[len(racine) + 1:]))] = p
    return sortie


def completer(pistes: list[Piste], plex: Index) -> list[Piste]:
    """Les pistes, avec l'artiste, l'album et l'année de Plex quand il a identifié l'album."""
    disques: dict[str, set[int]] = defaultdict(set)
    for x in plex.values():
        disques[x.album_id].add(x.disque)
    sortie = []
    for p in pistes:
        x = plex.get(cle_chemin(p.chemin))
        if x is None or not x.identifiee or not x.artiste or not x.album:
            sortie.append(p)
            continue
        # Un album en plusieurs disques : « (CD 2) », que `album_sans_disque` sait lire.
        album = f"{x.album} (CD {x.disque})" if len(disques[x.album_id]) > 1 and x.disque else x.album
        sortie.append(replace(p, artiste=x.artiste_piste or x.artiste, artiste_album=x.artiste, album=album,
                              annee=x.annee or p.annee, plex=True))
    return sortie


def nom_piste(x: PistePlex, ext: str, plusieurs_disques: bool = False) -> str | None:
    """« 01 - Airbag.mp3 » ; None si Plex ne connaît pas vraiment ce morceau."""
    titre = musique.nom_dossier(x.titre)
    if not x.morceau_identifie or not x.numero or not titre:
        return None
    numero = f"{x.disque}-{x.numero:02d}" if plusieurs_disques and x.disque else f"{x.numero:02d}"
    artiste = musique.nom_dossier(x.artiste_piste) if musique.est_divers(x.artiste) else ""
    return " - ".join(m for m in (numero, artiste, titre) if m) + (f".{ext}" if ext else "")


def renommages_du_dossier(dossier: str, noms: Iterable[str], plex: Index) -> tuple[dict[str, str], int]:
    """({nom actuel: nom voulu}, conflits) d'un dossier rangé. Un nom déjà pris, ou voulu deux fois, n'est jamais
    donné ; les paroles (`.lrc`) du même nom suivent leur morceau."""
    noms = list(noms)
    connus = {n: x for n in noms if (x := plex.get(cle_chemin(f"{dossier}/{n}"))) is not None
              and extension(n) in musique.AUDIO and x.identifiee}
    plusieurs = len({x.disque for x in connus.values()}) > 1
    voulus: dict[str, str] = {}
    for n, x in connus.items():
        nouveau = nom_piste(x, extension(n), plusieurs)
        if nouveau is None:
            continue
        voulus[n] = nouveau
        for c in noms:
            if c.casefold() == posixpath.splitext(n)[0].casefold() + ".lrc":
                voulus[c] = posixpath.splitext(nouveau)[0] + ".lrc"
    pris = {n.casefold(): n for n in noms}
    combien = Counter(v.casefold() for v in voulus.values())
    sortie: dict[str, str] = {}
    conflits = 0
    for n, v in sorted(voulus.items()):
        if n == v:
            continue
        if combien[v.casefold()] > 1 or pris.get(v.casefold(), n) != n:
            conflits += 1
            continue
        sortie[n] = v
    return sortie, conflits


async def proposer_titres(db: AsyncSession, depot: Depot, emp: Emplacement, plex: Index) -> dict:
    """Les renommages des morceaux des albums DÉJÀ rangés. Une décision prise est gardée tant que le nom proposé
    ne change pas ; une proposition ouverte qui n'a plus d'objet est retirée."""
    from services.rangement import musique_plan

    base = musique_plan.base_de(emp)
    if base is None:
        return {"statut": "ignore", "message": "cet emplacement n'est pas de la musique"}
    try:
        _, analyse = await musique_plan.analyser_emplacement(db, depot, emp, plex)
    except musique_plan.MusiqueRefus as exc:
        return {"statut": "ignore", "message": str(exc)}
    ranges = {d.casefold() for d in analyse.dossiers_en_place}
    for x in (await db.execute(select(PlanAlbum).where(
            PlanAlbum.emplacement_id == emp.id, PlanAlbum.type == "album", PlanAlbum.statut == "acceptee"))).scalars():
        ranges.add(musique_plan.destination_de(emp, x).casefold())
    par_dossier: dict[str, dict[str, int]] = defaultdict(dict)
    for chemin, taille in await depot.fichiers(emp.id, base):
        dossier, nom = posixpath.split(chemin)
        if dossier and {dossier.casefold(), musique.unite_de(dossier, base).casefold()} & ranges:
            par_dossier[dossier][nom] = taille

    toutes = {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id, PlanProposition.est_dossier.is_(False)))).scalars()}
    compte = {"proposees": 0, "gardees": 0, "conflits": 0, "retirees": 0}
    vus: set[str] = set()
    for dossier, fichiers in sorted(par_dossier.items()):
        voulus, conflits = renommages_du_dossier(dossier, fichiers, plex)
        compte["conflits"] += conflits
        for nom, nouveau in voulus.items():
            chemin = f"{dossier}/{nom}"
            p = toutes.get(chemin)
            if p is not None and p.nouveau_nom is None and p.statut == "validee":
                continue   # un déplacement accepté attend son lot : on renommera ensuite
            vus.add(chemin)
            if p is not None and p.nouveau_nom == nouveau and p.statut in ("validee", "refusee", "rangee"):
                compte["gardees"] += 1
                continue
            if p is None:
                p = PlanProposition(emplacement_id=emp.id, chemin=chemin)
                db.add(p)
            p.est_dossier, p.taille, p.destination, p.nouveau_nom = False, fichiers[nom], dossier, nouveau
            p.contenu, p.noeud_id, p.regle_id, p.noms_prevus = False, None, None, None
            p.par, p.raison, p.confiance, p.statut = PAR, "Titre Plex", 1.0, "proposee"
            p.valide_par = p.valide_le = None
            compte["proposees"] += 1
    for chemin, p in toutes.items():
        if chemin not in vus and p.nouveau_nom and p.par == PAR and p.statut == "proposee":
            await db.delete(p)
            compte["retirees"] += 1
    await db.commit()
    message = (f"{compte['proposees']} renommage(s) proposé(s)" if par_dossier
               else "aucun album rangé pour l'instant : accepte des albums et range-les d'abord")
    return {"statut": "termine", "dossiers": len(par_dossier), **compte, "message": message}
