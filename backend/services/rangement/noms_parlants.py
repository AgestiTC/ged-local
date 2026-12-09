"""
Noms parlants des films (Rangement) — `Zootopie.2016.MULTI.FullBlu-Ray.x264` devient `Zootopie (2016)`.

Plan `docs/plan-renommage-noms-parlants.md`, étapes 2 et 3 (09/12/2026). Rubriques visées : Films, Dessins
animés, Spectacles, Film neveux… (`RUBRIQUES`). Plex d'abord (titre et année exacts), le nom lui-même sinon.

Ne fait que des PROPOSITIONS de renommage sur place (`plan_propositions.par = "parlant"`, `nouveau_nom`,
destination = le dossier parent) : rien n'est renommé avant que Thomas valide et range le lot.

Règles :
- une vidéo posée seule dans la rubrique → `Titre (Année).ext` (ses sous-titres et sa fiche `.nfo` suivent) ;
- un dossier au nom de téléchargement qui ne contient qu'UNE œuvre → `Titre (Année)` ;
- un dossier déjà propre → sa vidéo prend le nom du dossier. Un dossier et sa vidéo se renomment donc en
  DEUX temps : le dossier d'abord, la vidéo au calcul suivant (un lot qui renommerait les deux casserait
  le chemin de la vidéo) ;
- un nom déjà propre n'est touché que pour la casse, les accents ou l'année que Plex connaît ;
- un nom déjà pris à côté, un nom dont on ne tire pas de titre sûr : rien, compté dans le message.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.rangement.depot import Connu, Depot, Emplacement
from services.rangement.noms import a_des_etiquettes, nom_film, nom_permis, titre_parlant
from services.rangement.sagas import cle
from services.rangement.titres_episodes import VIDEOS, cle_chemin, compagnons, extension

PAR = "parlant"
#: Rubriques visées (forme `cle`, « _ » lu comme une espace). « spetacle » : orthographe du NAS.
RUBRIQUES = frozenset({"films", "film", "movies", "dessins animes", "dessin anime", "animation",
                       "spectacle", "spectacles", "spetacle", "film neveux", "films neveux"})
#: Sous-dossiers qui n'empêchent pas un dossier d'être celui d'UNE œuvre.
BONUS = frozenset({"extras", "bonus", "featurettes", "trailers", "behind the scenes", "samples", "sample",
                   "subs", "sous-titres", "sous titres", "subtitles"})
_ECHANTILLON = re.compile(r"\b(sample|trailer|bande[ -]annonce)\b", re.IGNORECASE)
# Une lettre, puis « . » ou « _ », puis une lettre ou un chiffre (comme `nommage._SEPARATEUR`).
_SEPARATEUR = re.compile(r"[^\W\d_][._](?=[^\W_])")


def cle_rubrique(nom: str) -> str:
    return cle(nom.replace("_", " "))


def sale(tige: str) -> bool:
    """Un nom de téléchargement : étiquettes techniques, ou mots séparés par des points ou des « _ »."""
    return a_des_etiquettes(tige) or "_" in tige or (" " not in tige.strip() and len(_SEPARATEUR.findall(tige)) >= 2)


def video_principale(nom: str) -> bool:
    return extension(nom) in VIDEOS and not _ECHANTILLON.search(nom)


def nom_voulu(tige: str, plex: tuple[str, int | None] | None, avec_annee: bool) -> tuple[str, bool] | None:
    """Le nom parlant (sans extension) d'un nom actuel, et s'il vient de Plex ; None si on ne sait pas. PURE.

    Un nom SALE prend le titre de Plex s'il le connaît, sinon son propre titre nettoyé. Un nom PROPRE n'est
    corrigé que par Plex, et seulement si c'est le même titre (casse, accents, année ajoutée)."""
    lu = titre_parlant(tige)
    if plex is not None:
        voulu = nom_film(plex[0], plex[1], avec_annee)
        if voulu and (sale(tige) or (lu is not None and cle(plex[0]) == cle(lu[0]))):
            return voulu, True
    if not sale(tige) or lu is None:
        return None
    voulu = nom_film(lu[0], lu[1], avec_annee)
    return (voulu, False) if voulu else None


@dataclass(frozen=True)
class Renommage:
    chemin: str          # relatif à l'emplacement
    dossier: str         # le parent : la « destination » d'un renommage sur place
    nouveau: str
    taille: int
    est_dossier: bool
    plex: bool

    @property
    def raison(self) -> str:
        return "D'après Plex" if self.plex else "Nom nettoyé (étiquettes de téléchargement retirées)"


@dataclass
class Bilan:
    voulus: list[Renommage] = field(default_factory=list)
    conflits: int = 0
    laisses: int = 0     # nom de téléchargement dont on ne tire pas de titre sûr


def _taille(c: Connu) -> int:
    return (c.totaux[0] if c.totaux else 0) if c.est_dossier else c.taille


def _ajouter(bilan: Bilan, dossier: str, voisins: dict[str, Connu], nom: str, nouveau: str, plex: bool) -> None:
    """Une vidéo (et ses compagnons) ou un dossier → `nouveau`, sauf si un voisin porte déjà ce nom."""
    lot = [(nom, nouveau)]
    if not voisins[nom].est_dossier:
        lot += [(n, posixpath.splitext(nouveau)[0] + suffixe) for n, suffixe in compagnons(nom, list(voisins)).items()]
    partent = {n1.casefold() for n1, _ in lot}
    restent = {n.casefold() for n in voisins} - partent
    if any(n2.casefold() in restent for _, n2 in lot):
        bilan.conflits += 1
        return
    for n1, n2 in lot:
        if n1 != n2:
            bilan.voulus.append(Renommage(f"{dossier}/{n1}", dossier, n2, _taille(voisins[n1]),
                                          voisins[n1].est_dossier, plex))


async def renommages(depot: Depot, emp: Emplacement, rubriques: list[str],
                     plex: dict[str, tuple[str, int | None]], avec_annee: bool) -> Bilan:
    """Les renommages voulus dans les rubriques (chemins relatifs à l'emplacement). `plex` : chemin d'un
    fichier (forme `cle_chemin`) → (titre, année). Un dossier qui ne contient que des dossiers (une saga,
    « Films/Dune/… ») est parcouru comme une rubrique, sur un niveau."""
    bilan = Bilan()

    async def parcourir(dossier: str, profondeur: int) -> None:
        enfants = await depot.enfants(emp.id, dossier)
        for nom, c in sorted(enfants.items()):
            chemin = f"{dossier}/{nom}"
            if not c.est_dossier:
                if not video_principale(nom):
                    continue
                tige = posixpath.splitext(nom)[0]
                voulu = nom_voulu(tige, plex.get(cle_chemin(chemin)), avec_annee)
                if voulu is None:
                    bilan.laisses += sale(tige)
                elif voulu[0] != tige:
                    _ajouter(bilan, dossier, enfants, nom, voulu[0] + posixpath.splitext(nom)[1], voulu[1])
                continue
            dedans = await depot.enfants(emp.id, chemin)
            videos = [n for n, x in dedans.items() if not x.est_dossier and video_principale(n)]
            autres = [n for n, x in dedans.items() if x.est_dossier and cle(n) not in BONUS]
            if not videos and autres and profondeur == 0:
                await parcourir(chemin, 1)   # une saga : ses films, un niveau plus bas
                continue
            if len(videos) != 1 or autres:
                continue   # plusieurs œuvres, ou un dossier qu'on ne comprend pas : on n'y touche pas
            video = videos[0]
            connu = plex.get(cle_chemin(f"{chemin}/{video}"))
            par_plex = nom_voulu(nom, connu, avec_annee) if connu is not None else None
            if sale(nom) or (par_plex is not None and par_plex[0] != nom):
                # 1er temps : le dossier. Sans titre dans son nom, celui de sa vidéo.
                voulu = nom_voulu(nom, connu, avec_annee) or nom_voulu(posixpath.splitext(video)[0], connu, avec_annee)
                if voulu is None:
                    bilan.laisses += 1
                elif voulu[0] != nom:
                    _ajouter(bilan, dossier, enfants, nom, voulu[0], voulu[1])
                continue
            # 2e temps : le dossier est propre, sa vidéo prend son nom (si c'est bien le même film).
            tige = posixpath.splitext(video)[0]
            cible = nom_permis(nom)
            lu, du_dossier = titre_parlant(tige), titre_parlant(nom)
            meme = du_dossier is not None and (sale(tige) or (lu is not None and cle(lu[0]) == cle(du_dossier[0])))
            if meme and cible and cible != tige:
                _ajouter(bilan, chemin, dedans, video, cible + posixpath.splitext(video)[1], connu is not None)

    for rubrique in rubriques:
        await parcourir(rubrique, 0)
    return bilan


async def calculer(db: AsyncSession, depot: Depot, emp: Emplacement, bibliotheques=None,
                   avec_annee: bool = True) -> dict:
    """Propositions de noms parlants d'un emplacement. `bibliotheques` : films de Plex (None = sans Plex).

    Une décision humaine (validée, refusée, renommée) est gardée tant que le nom proposé ne change pas ; un
    élément qui a déjà une autre proposition (un déplacement à décider, un titre d'épisode) n'est pas
    touché ; une proposition encore ouverte qui n'a plus d'objet est retirée."""
    from models.plan_classement import PlanProposition
    from services.rangement import plan
    from services.rangement.plex import relatif
    from services.rangement.sagas import rubriques_du_plan

    tous = await rubriques_du_plan(db, emp)
    visees = {k: v for k, v in tous.items() if cle_rubrique(v) in RUBRIQUES}
    if not visees:
        return {"statut": "ignore", "message": "aucune rubrique de films ou de dessins animés dans le plan"}
    index: dict[str, tuple[str, int | None]] = {}
    for b in bibliotheques or []:
        for f in b.films:
            rel = relatif(f.fichier, b.dossiers, visees)
            if rel and f.titre:
                index[cle_chemin(rel)] = (f.titre, f.annee)
    bilan = await renommages(depot, emp, sorted(visees.values()), index, avec_annee)

    lignes = {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id))).scalars().all()}
    compte = {"proposees": 0, "gardees": 0, "retirees": 0, "occupees": 0, "avec_plex": 0,
              "conflits": bilan.conflits, "laisses": bilan.laisses}
    vus: set[str] = set()
    for r in bilan.voulus:
        p = lignes.get(r.chemin)
        if p is not None and p.par != PAR and not (p.nouveau_nom is None and p.statut in ("en_place", "sans_place")):
            compte["occupees"] += 1   # un déplacement ou un autre renommage à décider : il passe d'abord
            continue
        vus.add(r.chemin)
        if p is not None and p.par == PAR and p.nouveau_nom == r.nouveau and p.statut in ("validee", "refusee", "rangee"):
            compte["gardees"] += 1
            continue
        if p is None:
            p = await plan.proposition_pour(db, emp.id, r.chemin)
        p.est_dossier, p.taille, p.destination, p.nouveau_nom, p.contenu = r.est_dossier, r.taille, r.dossier, r.nouveau, False
        p.noeud_id = p.regle_id = None
        p.noms_prevus = None
        p.par, p.raison, p.confiance, p.statut = PAR, r.raison, 1.0 if r.plex else 0.8, "proposee"
        p.valide_par = p.valide_le = None
        compte["proposees"] += 1
        compte["avec_plex"] += int(r.plex)
    for chemin, p in lignes.items():
        if p.par == PAR and p.statut == "proposee" and chemin not in vus:
            await db.delete(p)
            compte["retirees"] += 1
    await db.commit()
    morceaux = [f"{compte['proposees']} nom(s) proposé(s), dont {compte['avec_plex']} d'après Plex"]
    if compte["gardees"]:
        morceaux.append(f"{compte['gardees']} décision(s) gardée(s)")
    if compte["laisses"]:
        morceaux.append(f"{compte['laisses']} laissé(s) : nom pas sûr")
    if compte["conflits"]:
        morceaux.append(f"{compte['conflits']} laissé(s) : nom déjà pris à côté")
    if compte["occupees"]:
        morceaux.append(f"{compte['occupees']} attendent une autre décision")
    if bibliotheques is None:
        morceaux.append("sans Plex")
    return {"statut": "termine", **compte, "message": " ; ".join(morceaux) + "."}
