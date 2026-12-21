"""
Le plan de classement (module Rangement, étape 9) — « où devrait aller ce dossier ? ».

Conception validée : docs/conception-plan-classement.md (C1 à C10). Ce module ne déplace RIEN.

- **Les partages restent le 1er niveau** : un emplacement du serveur correspond au partage nommé par
  le dernier élément de sa racine (`/mnt/media` → `media`). Un emplacement sans nœuds n'a pas de plan.
- **L'unité placée est le grand dossier** : les éléments à la racine du partage qui ne sont pas des
  nœuds du plan, et ce que contient chaque nœud de 1er niveau. Un dossier part entier.
- **Règles explicites d'abord**, dans l'ordre de priorité ; **l'IA locale propose le reste** (usage
  `classement_plan`), choisie parmi les nœuds existants. Elle ne reçoit que des métadonnées.
- **Une décision humaine est gardée** tant que l'élément n'a pas changé de taille ; s'il a changé,
  la proposition est recalculée (la décision ne valait que pour ce qu'il était).
"""

from services.ollama_service import avec_usage  # usage IA déclaré (prompts A3b)
import fnmatch
import html
import posixpath
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.plan_classement import PlanNoeud, PlanProposition, PlanRegle
from services.rangement import corbeille
from services.rangement import plan_categories, series, titres_episodes
from services.rangement.carte import famille
from services.rangement.depot import Connu, Depot, Emplacement, chemin_enfant
from services.rangement.scan import contient

log = get_logger(__name__)

A_TRIER = "00-A-TRIER"
TYPES_REGLE = ("famille", "extension", "motif_nom", "motif_chemin", plan_categories.TYPE)
STATUTS = ("proposee", "validee", "refusee", "en_place", "sans_place")
#: C6 (Thomas, 13/11/2026) : dans `media`, ces dossiers se rangent comme le reste — ce ne sont pas
#: des rubriques du plan.
A_RANGER_MEDIA = ("01.tmp-torrent", "01_Liste")
#: Descriptions de départ des rubriques connues de `media` : l'IA ne choisit bien que si elle sait ce
#: que contient chaque dossier (essai du 13/11/2026 : sans elles, toute vidéo partait dans « Films »).
#: Modifiables ensuite dans l'écran du plan.
DESCRIPTIONS_MEDIA = {
    "films": "Films de cinéma (longs métrages), un dossier par film.",
    "series": "Séries télévisées : un dossier par série, avec ses saisons et épisodes.",
    "dessins animes": "Dessins animés et films d'animation, y compris les longs métrages Disney ou Pixar.",
    "documentaires": "Documentaires (nature, histoire, science), films ou séries.",
    "spetacle": "Spectacles : humoristes, one-man-shows, concerts, théâtre.",
    "film_neveux": "Films choisis pour les enfants de la famille (les neveux).",
    "dvd": "Copies de DVD (images disque, dossiers VIDEO_TS).",
    "ebook": "Livres électroniques (epub, mobi, pdf de livres).",
}
APERCU_MAX = 8
#: Rubriques de `media` rangées par la règle des séries (`<Titre>/S01`), décision du 15/11/2026.
RUBRIQUES_SERIES = frozenset({"series"})


def est_a_trier(chemin: str | None) -> bool:
    """Une rubrique « à trier » est une FILE D'ATTENTE, pas une place : `00-A-TRIER` dans `media`,
    `@@@-trier URGENT` dans `homes/Tom` (option A, 12/12/2026). Reconnue à son nom de 1er niveau."""
    return "trier" in (chemin or "").split("/")[0].casefold()


def a_trier_du_plan(noeuds) -> str:
    """La rubrique « à trier » du plan, à proposer quand rien ne convient : `00-A-TRIER` s'il existe,
    sinon le premier dossier à trier de 1er niveau, sinon `00-A-TRIER` (proposé, créé au rangement)."""
    racines = sorted(n.chemin for n in noeuds if "/" not in n.chemin and est_a_trier(n.chemin))
    return A_TRIER if A_TRIER in racines or not racines else racines[0]


def partage_de(emp: Emplacement) -> str | None:
    """Le partage d'un emplacement du serveur : le dernier élément de sa racine (montage). Emplacement
    SMB : son champ `partage` — le vrai nom du partage, quel que soit le dossier déclaré. Postes : aucun."""
    if emp.est_smb:
        return emp.partage or None
    if not emp.sur_serveur:
        return None
    return posixpath.basename(emp.racine.rstrip("/")) or None


@dataclass
class Candidat:
    chemin: str
    nom: str
    est_dossier: bool
    taille: int
    parent: str
    famille: str | None = None
    extension: str | None = None
    annee: int | None = None
    categorie: str | None = None   # catégorie GED, cherchée seulement si une règle active s'en sert
    apercu: list[str] = field(default_factory=list)
    #: Règle des séries : la destination est déjà connue (`Series/<Titre>/S01`), sans règle ni IA.
    serie_dest: str | None = None
    #: Déplacer le CONTENU du dossier (un pack d'épisodes vidé dans `S01`), pas le dossier lui-même.
    contenu: bool = False
    #: Raison propre à un cas de la règle des séries (séries imbriquées, 24/11/2026) ; sinon la raison type.
    serie_raison: str | None = None

    @property
    def lieu(self) -> str:
        """Là où l'élément « est » au sens du plan : son dossier, ou lui-même s'il est vidé."""
        return self.chemin if self.contenu else self.parent


def correspond(regle: PlanRegle, c: Candidat) -> bool:
    """La règle s'applique-t-elle à ce candidat ? Fonction PURE."""
    v = (regle.valeur or "").strip()
    if not v:
        return False
    if regle.type == "famille":
        return (c.famille or "").casefold() == v.casefold()
    if regle.type == "extension":
        extensions = {e.strip().lower().lstrip(".") for e in v.split(",") if e.strip()}
        return not c.est_dossier and (c.extension or "") in extensions
    if regle.type == "motif_nom":
        return fnmatch.fnmatchcase(c.nom.casefold(), v.casefold())
    if regle.type == "motif_chemin":
        return fnmatch.fnmatchcase(c.chemin.casefold(), v.casefold())
    if regle.type == plan_categories.TYPE:
        return (c.categorie or "").casefold() == v.casefold()
    return False


def destination(noeud: PlanNoeud, c: Candidat, titres: dict[str, str] | None = None) -> str:
    """Le dossier cible : le nœud, plus son gabarit éventuel (`{annee}`, ou la règle des séries
    `{serie}` → `<nœud>/<Titre>/S01`, le titre rattaché à un dossier de série existant)."""
    if noeud.gabarit == series.GABARIT:
        ep = series.lire(c.nom)
        if ep is not None:
            return f"{noeud.chemin}/{series.dossier_serie(ep.titre, titres or {})}/{series.dossier_saison(ep.saison)}"
        return noeud.chemin
    if noeud.gabarit and "{annee}" in noeud.gabarit and c.annee:
        return f"{noeud.chemin}/{noeud.gabarit.replace('{annee}', str(c.annee))}"
    return noeud.chemin


# --------------------------------------------------------------------------- #
# Les candidats : les grands dossiers de la carte                              #
# --------------------------------------------------------------------------- #
async def _candidat(depot: Depot, emp: Emplacement, chemin: str, connu: Connu, parent: str) -> Candidat:
    c = Candidat(chemin=chemin, nom=connu.nom, est_dossier=connu.est_dossier, parent=parent,
                 taille=(connu.totaux[0] if connu.totaux else 0) if connu.est_dossier else connu.taille)
    if connu.mtime:
        c.annee = datetime.fromtimestamp(connu.mtime, tz=timezone.utc).year
    if connu.est_dossier:
        par_famille: dict[str, int] = {}
        for ext, _nb, octets in await depot.repartition_types(emp.id, chemin):
            par_famille[famille(ext)] = par_famille.get(famille(ext), 0) + octets
        if par_famille:
            c.famille = max(par_famille.items(), key=lambda x: x[1])[0]
        enfants, _total = await depot.enfants_tries(emp.id, chemin, APERCU_MAX)
        c.apercu = [e.nom for e in enfants]
    else:
        c.extension = posixpath.splitext(connu.nom)[1].lower().lstrip(".") or None
        c.famille = famille(c.extension)
    return c


async def _racines_imbriquees(depot: Depot, emp: Emplacement) -> set[str]:
    """Noms, à la racine de `emp`, qui sont eux-mêmes un autre emplacement (ex. `nas-media`)."""
    noms = set()
    for e in await depot.emplacements():
        meme_mode = (e.sur_serveur and emp.sur_serveur) or (e.est_smb and emp.est_smb)
        if e.id == emp.id or not meme_mode or e.racine == emp.racine:
            continue
        if emp.est_smb:  # URI : `contient` (commonpath) réduirait « smb:// » à « smb:/ »
            prefixe = emp.racine.rstrip("/") + "/"
            if not e.racine.casefold().startswith(prefixe.casefold()):
                continue
            relatif = e.racine[len(prefixe):]
        elif contient(emp.racine, e.racine):
            relatif = posixpath.relpath(e.racine, emp.racine)
        else:
            continue
        noms.add(relatif.split("/")[0])
    return noms


@dataclass
class UniteSerie:
    chemin: str
    connu: Connu
    parent: str
    dest: str | None       # None : pas d'épisode reconnu, l'élément suit les règles et l'IA
    contenu: bool
    raison: str | None = None


def _vide(connu: Connu) -> bool:
    return connu.est_dossier and connu.totaux is not None and connu.totaux[1] == 0 and connu.totaux[2] == 0


def _saison_de(nom: str, connu: Connu) -> int | None:
    """La saison que porte un élément d'un dossier de série : un dossier de saison (`S01`, `Saison 2`), un
    pack ou un épisode (`Arcane.S02…`) ; None sinon (ambigu)."""
    n = series.saison_de_dossier(nom) if connu.est_dossier else None
    if n is None:
        ep = series.lire(nom)
        n = ep.saison if ep is not None else None
    return n


async def _sous_serie(depot: Depot, emp: Emplacement, racine: str, chemin_serie: str, nom: str, connu: Connu,
                      pris: set[str]) -> list[UniteSerie]:
    """Un dossier rangé DANS un dossier de série, qui n'est ni une saison ni un pack (24/11/2026, cas de
    `Series/NCIS/{NCIS, NCIS Origins, Tony&Ziva}/NCIS.S17…` : rien n'y était proposé, ni renommé) :

    - il RÉPÈTE la série (`NCIS/NCIS`) : ses saisons, packs et épisodes remontent dans la série
      (`Series/NCIS/S17`), le dossier répété reste derrière, vide ;
    - sinon c'est une AUTRE série rangée là (`NCIS Origins`) : elle remonte entière dans la rubrique
      (`Series/NCIS Origins`), ses saisons seront proposées au calcul qui suit le rangement. Un nom déjà
      pris dans la rubrique n'est jamais proposé (ce serait une fusion).

    Sans saison reconnue dedans (`22.11.63/1`, `Bonus`), rien n'est proposé : ambigu."""
    chemin = chemin_enfant(chemin_serie, nom)
    serie = posixpath.basename(chemin_serie)
    saisons = [(nom2, c2, n) for nom2, c2 in sorted((await depot.enfants(emp.id, chemin)).items())
               if not _vide(c2) and (n := _saison_de(nom2, c2)) is not None]
    if not saisons:
        return []
    if series.cle(nom) == series.cle(serie):
        return [UniteSerie(chemin_enfant(chemin, nom2), c2, chemin,
                           f"{chemin_serie}/{series.dossier_saison(n)}", c2.est_dossier,
                           f"Règle des séries : « {serie}/{nom} » répète la série, ses saisons remontent dans "
                           f"{serie}/{series.dossier_saison(n)}"
                           + (" (le dossier est vidé dans la saison)" if c2.est_dossier else ""))
                for nom2, c2, n in saisons]
    if series.cle(nom) in pris:
        return []
    return [UniteSerie(chemin, connu, chemin_serie, racine, False,
                       f"Règle des séries : « {nom} » est une autre série rangée dans « {serie} » : elle remonte "
                       f"dans {racine}. Ses saisons seront proposées au calcul qui suit le rangement.")]


async def titres_existants(depot: Depot, emp: Emplacement, racine: str) -> dict[str, str]:
    """Clé → nom des dossiers de série déjà présents sous `racine` (ceux qui ne sont pas des packs)."""
    return {series.cle(n): n for n, c in (await depot.enfants(emp.id, racine)).items()
            if c.est_dossier and series.lire(n) is None}


async def unites_series(depot: Depot, emp: Emplacement, racine: str) -> list[UniteSerie]:
    """Ce que la règle des séries range sous le nœud `racine` (ex. `Series`) :

    - à sa racine, un pack ou un épisode (`Arcane.S01…`) → `racine/<Titre>/S01` (un pack est vidé) ;
    - dans un dossier de série (`Arcane/`), un pack (`Arcane.S02…`), un épisode isolé ou une saison mal
      nommée (`Saison 2`) → `Arcane/S02` ; un `S01` déjà là est en place ;
    - dans un dossier de série, un dossier qui contient des saisons (`NCIS/NCIS`, `NCIS/NCIS Origins`) :
      voir `_sous_serie` (24/11/2026) ;
    - le reste (`22.11.63/1`, `Livre 1`, une intégrale) n'est pas touché ; un fichier isolé sans épisode
      reconnu suit les règles et l'IA (`dest` None). Un dossier vide n'est jamais proposé.
    """
    sortie: list[UniteSerie] = []
    enfants = await depot.enfants(emp.id, racine)
    titres = {series.cle(n): n for n, c in enfants.items() if c.est_dossier and series.lire(n) is None}
    pris = {series.cle(n) for n in enfants}
    for nom, connu in sorted(enfants.items()):
        chemin = chemin_enfant(racine, nom)
        ep = series.lire(nom)
        if ep is not None:
            if not _vide(connu):
                dest = f"{racine}/{series.dossier_serie(ep.titre, titres)}/{series.dossier_saison(ep.saison)}"
                sortie.append(UniteSerie(chemin, connu, racine, dest, connu.est_dossier))
            continue
        if not connu.est_dossier:
            sortie.append(UniteSerie(chemin, connu, racine, None, False))
            continue
        for nom2, c2 in sorted((await depot.enfants(emp.id, chemin)).items()):
            if _vide(c2):
                continue
            n = _saison_de(nom2, c2)
            if n is None:
                if c2.est_dossier:   # une série dans la série ? sinon ambigu : pas touché
                    sortie += await _sous_serie(depot, emp, racine, chemin, nom2, c2, pris)
                continue
            sortie.append(UniteSerie(chemin_enfant(chemin, nom2), c2, chemin,
                                     f"{chemin}/{series.dossier_saison(n)}", c2.est_dossier))
    return sortie


@dataclass
class RenommageSerie:
    chemin: str        # `Series/Quantum.Leap.1989.iNTEGRALE…`
    rubrique: str      # `Series`
    nouveau: str       # `Quantum Leap 1989`
    taille: int


async def dossiers_series_a_renommer(depot: Depot, emp: Emplacement,
                                     racines_series: set[str] | frozenset[str]) -> list[RenommageSerie]:
    """Les dossiers de série au nom « technique » (16/11/2026) : `Series/Quantum.Leap.1989.iNTEGRALE…`
    → `Quantum Leap 1989`. Un nom propre déjà pris par un voisin (casse, accents et ponctuation ignorés)
    n'est jamais proposé : ce serait une fusion, pas un renommage."""
    sortie: list[RenommageSerie] = []
    for rubrique in sorted(racines_series):
        enfants = await depot.enfants(emp.id, rubrique)
        for nom, connu in sorted(enfants.items()):
            if not connu.est_dossier or _vide(connu) or series.lire(nom) is not None:
                continue
            propre = series.nom_propre_serie(nom)
            if propre is None or any(series.cle(n) == series.cle(propre) for n in enfants if n != nom):
                continue
            sortie.append(RenommageSerie(chemin_enfant(rubrique, nom), rubrique, propre,
                                         connu.totaux[0] if connu.totaux else 0))
    return sortie


#: Renommages qui ont leur propre calcul : films (`noms_parlants`) et documents (`noms_documents_plan`).
PAR_NOMS = ("parlant", "document")


def _pas_parlant():
    """Filtre SQL : hors des noms parlants des films (09/12/2026) et des noms de documents (13/12/2026)."""
    return or_(PlanProposition.par.is_(None), PlanProposition.par.not_in(PAR_NOMS))


async def _en_attente_de_renommage(db: AsyncSession, depot: Depot, emp: Emplacement) -> set[str]:
    """Les dossiers de série dont le renommage n'est pas refusé : leurs packs attendent le nouveau nom
    (sinon ils seraient vidés dans l'ancien, puis le renommage échouerait sur un chemin disparu).

    Un renommage déjà RANGÉ ne fait plus rien attendre dès que l'inventaire montre le nouveau nom (le
    scan qui suit le rangement est passé) : un dossier qui porte alors l'ancien nom est un NOUVEAU
    téléchargement (ex. `Quantum.Leap.1989.iNTEGRALE…` recréé à côté de `Quantum Leap 1989`), et ses
    packs restaient écartés pour toujours. Avant ce scan, l'inventaire montre encore l'ancien dossier :
    ses packs attendent, comme avant."""
    lignes = (await db.execute(select(PlanProposition.chemin, PlanProposition.statut, PlanProposition.nouveau_nom)
                               .where(PlanProposition.emplacement_id == emp.id, PlanProposition.est_dossier.is_(True),
                                      PlanProposition.nouveau_nom.is_not(None),
                                      _pas_parlant(),   # un nom parlant de film ne fait rien attendre
                                      PlanProposition.statut != "refusee"))).all()
    attente: set[str] = set()
    voisins: dict[str, set[str]] = {}
    for chemin, statut, nouveau in lignes:
        if statut == "rangee":
            parent = posixpath.dirname(chemin)
            if parent not in voisins:
                voisins[parent] = {n.casefold() for n in await depot.enfants(emp.id, parent)}
            if nouveau.casefold() in voisins[parent]:
                continue   # renommage fait et vu par le scan : terminé
        attente.add(chemin)
    return attente


async def candidats(depot: Depot, emp: Emplacement, noeuds_racine: set[str],
                    racines_series: set[str] | frozenset[str] = frozenset()) -> list[Candidat]:
    """Les éléments à placer : ce qui est à la racine sans être un nœud, et le contenu des nœuds de
    1er niveau. Les autres emplacements imbriqués (un autre NAS) ne sont jamais candidats. Sous un nœud
    rangé par la règle des séries (`racines_series`), ce sont les packs et épisodes (`unites_series`)."""
    ailleurs = await _racines_imbriquees(depot, emp)
    sortie: list[Candidat] = []
    for nom, connu in sorted((await depot.enfants(emp.id, "")).items()):
        if nom in ailleurs:
            continue
        if connu.est_dossier and nom in racines_series:
            for u in await unites_series(depot, emp, nom):
                c = await _candidat(depot, emp, u.chemin, u.connu, u.parent)
                c.serie_dest, c.contenu, c.serie_raison = u.dest, u.contenu, u.raison
                sortie.append(c)
        elif connu.est_dossier and nom in noeuds_racine:
            for nom2, c2 in sorted((await depot.enfants(emp.id, nom)).items()):
                sortie.append(await _candidat(depot, emp, chemin_enfant(nom, nom2), c2, nom))
        else:
            sortie.append(await _candidat(depot, emp, nom, connu, ""))
    return sortie


async def chemins_candidats(depot: Depot, emp: Emplacement, noeuds_racine: set[str],
                            racines_series: set[str] | frozenset[str] = frozenset()) -> set[str]:
    """Les chemins de `candidats()`, sans rien calculer d'autre (ni aperçu, ni famille) : de quoi
    savoir vite, après un scan, si un élément nouveau attend une proposition (étape 11)."""
    ailleurs = await _racines_imbriquees(depot, emp)
    sortie: set[str] = set()
    for nom, connu in (await depot.enfants(emp.id, "")).items():
        if nom in ailleurs:
            continue
        if connu.est_dossier and nom in racines_series:
            sortie.update(u.chemin for u in await unites_series(depot, emp, nom))
        elif connu.est_dossier and nom in noeuds_racine:
            sortie.update(chemin_enfant(nom, nom2) for nom2 in (await depot.enfants(emp.id, nom)))
        else:
            sortie.add(nom)
    return sortie


async def nouveaux_elements(db: AsyncSession, depot: Depot, emp: Emplacement) -> list[str]:
    """Éléments à placer qui n'ont encore AUCUNE proposition (arrivés depuis le dernier calcul).
    Emplacement sans plan : aucun."""
    partage = partage_de(emp)
    if not partage:
        return []
    noeuds = (await db.execute(select(PlanNoeud).where(PlanNoeud.partage == partage))).scalars().all()
    if not noeuds:
        return []
    connus = set((await db.execute(select(PlanProposition.chemin).where(
        PlanProposition.emplacement_id == emp.id))).scalars().all())
    racine, racines_series = _racines(noeuds)
    attente = await _en_attente_de_renommage(db, depot, emp)
    return sorted(c for c in await chemins_candidats(depot, emp, racine, racines_series) - connus
                  if posixpath.dirname(c) not in attente)


def normaliser_sous(sous: str | None) -> str | None:
    """Le dossier auquel on limite un calcul ou un lot (« Choisir ce qu'on range », 14/11/2026), relatif à
    l'emplacement : `Tom/Factures`. Vide, « / » ou absent = tout l'emplacement. Un `..` est refusé."""
    s = (sous or "").replace("\\", "/").strip().strip("/")
    if not s:
        return None
    if ".." in s.split("/"):
        raise ValueError("Le dossier ne peut pas remonter (« .. »).")
    return s


def dans_le_dossier(chemin: str, sous: str | None) -> bool:
    """`chemin` est-il `sous` ou en dessous ? Sans `sous`, tout l'emplacement en est."""
    return sous is None or chemin == sous or chemin.startswith(sous + "/")


def _racines(noeuds) -> tuple[set[str], set[str]]:
    """(nœuds de 1er niveau, ceux d'entre eux rangés par la règle des séries)."""
    racine = {n.chemin for n in noeuds if "/" not in n.chemin}
    return racine, {n.chemin for n in noeuds if "/" not in n.chemin and n.gabarit == series.GABARIT}


# --------------------------------------------------------------------------- #
# L'IA locale : propose parmi les nœuds existants                              #
# --------------------------------------------------------------------------- #
ProposeurIA = Callable[[Candidat, list[PlanNoeud]], Awaitable[tuple[str | None, str, float]]]


def _taille_lisible(octets: int) -> str:
    v, u = float(octets), 0
    unites = ("o", "Ko", "Mo", "Go", "To")
    while v >= 1024 and u < len(unites) - 1:
        v /= 1024
        u += 1
    return f"{v:.1f} {unites[u]}"


def _placement(c: Candidat) -> str:
    """La ligne du prompt qui dit où est l'élément. Dans un dossier « à trier », il n'est rangé nulle part :
    sans cette nuance, l'IA « gardait ce dossier » pour tout le contenu de `@@@-trier URGENT`."""
    if not c.parent:
        return "- il traîne à la racine du partage : il n'est rangé nulle part.\n"
    if est_a_trier(c.parent):
        return (f"- il attend dans « {c.parent} », le dossier des choses À TRIER : il n'est pas encore rangé, "
                "choisis-lui sa vraie place.\n")
    # Sans cette ligne, l'IA déplaçait « Le Roi Lion » de Dessins Animes vers Films (essai du 13/11).
    return f"- il est DÉJÀ rangé dans « {c.parent} » : garde ce dossier, sauf s'il y est clairement mal placé.\n"


@avec_usage("analyse")
async def proposer_par_ia(c: Candidat, noeuds: list[PlanNoeud]) -> tuple[str | None, str, float]:
    """(chemin du nœud, raison, confiance). L'IA ne reçoit que des métadonnées, jamais le contenu."""
    from services import prompts, runtime_config
    from services.ollama_service import OllamaService
    from utils.json_ia import lire_objet

    liste = "\n".join(f"- {n.chemin}" + (f" : {n.description}" if n.description else "") for n in noeuds)
    prompt = prompts.rendre(   # registre (prompts A3c)
        "rangement.plan", liste=liste, nom=c.nom, chemin=c.chemin,
        nature="dossier" if c.est_dossier else "fichier", taille=_taille_lisible(c.taille),
        famille=c.famille or "inconnu",
        exemples=f"- exemples de contenu : {', '.join(c.apercu)}\n" if c.apercu else "",
        # Sans cette ligne, l'IA déplaçait « Le Roi Lion » de Dessins Animes vers Films (essai du 13/11).
        placement=_placement(c), a_trier=a_trier_du_plan(noeuds))
    texte = await OllamaService().generate(prompt, model=runtime_config.model_for("classement_plan"), format="json")
    donnees = lire_objet(texte, strict=False) or {}
    dest = str(donnees.get("destination") or "").strip()
    # Le modèle recopie parfois toute la ligne de la liste (« Films : Films de cinéma… ») : le chemin seul.
    dest = dest.lstrip("-• ").split(" : ")[0].strip().strip("/")
    if c.parent and (dest == c.chemin or dest.startswith(c.parent + "/")):
        dest = c.parent   # l'IA a désigné l'élément lui-même ou un chemin sous son dossier : il y reste
    if dest not in {n.chemin for n in noeuds}:
        return None, f"réponse de l'IA hors du plan : « {dest[:80]} »", 0.0
    try:
        confiance = max(0.0, min(1.0, float(donnees.get("confiance") or 0)))
    except (TypeError, ValueError):
        confiance = 0.0
    return dest, html.unescape(str(donnees.get("raison") or ""))[:300], confiance   # « L&#39;élément » vu à l'essai


# --------------------------------------------------------------------------- #
# Aperçu du futur nom des épisodes (24/11/2026)                                #
# --------------------------------------------------------------------------- #
async def noms_prevus_de(depot: Depot, emp: Emplacement, chemin: str, est_dossier: bool, contenu: bool,
                         destination: str | None, taille: int,
                         plex: dict[str, list[tuple[str, int, int, str]]]) -> dict | None:
    """Le nom que chaque épisode d'une proposition recevra de « Titres des épisodes (Plex) » une fois rangé
    dans sa saison : `{"par": "regle"|"plex", "noms": [[nom actuel, nom prévu], …]}`. Même calcul que ces
    titres (`titres_episodes.renommages_du_dossier`), mais sur l'emplacement ACTUEL des fichiers — Plex les
    y connaît déjà. `plex` vide : nom sans titre (`NCIS - S09E18.mkv`).

    Seulement pour une destination de saison (`<rubrique>/<Série>/S09`) : un pack vidé dedans, ou un épisode
    seul. None sinon (dossier déplacé entier, film…) ou si aucun nom ne changerait. Un APERÇU : rien n'est
    renommé à partir d'ici."""
    morceaux = (destination or "").split("/")
    if len(morceaux) != 3 or series.saison_de_dossier(morceaux[2]) is None:
        return None
    if est_dossier and not contenu:
        return None
    if est_dossier:
        dossier = chemin
        fichiers = {n: k.taille for n, k in (await depot.enfants(emp.id, chemin)).items() if not k.est_dossier}
    else:
        dossier, nom = posixpath.split(chemin)
        fichiers = {nom: taille}
    renommages, _conflits = titres_episodes.renommages_du_dossier(dossier, fichiers, morceaux[1], plex)
    if not renommages:
        return None
    return {"par": "plex" if any(r.par == "plex" for r in renommages) else "regle",
            "noms": [[posixpath.basename(r.chemin), r.nouveau] for r in renommages]}


# --------------------------------------------------------------------------- #
# Calcul des propositions                                                      #
# --------------------------------------------------------------------------- #
async def proposition_pour(db: AsyncSession, emplacement_id: int, chemin: str) -> PlanProposition:
    """La proposition de `chemin`, créée si elle n'existe pas — SANS jamais en insérer une seconde.

    Un calcul charge les propositions au début et n'écrivait qu'au commit final, des heures plus tard
    pour un calcul IA : une ligne apparue entre-temps pour le même chemin (autre calcul du même
    emplacement, ou ligne d'un autre type — renommage — que sa requête ne charge pas) faisait échouer
    TOUT le calcul sur `uq_plan_proposition` (prod, 20/11/2026 : `(2, Media-Antho) already exists`).
    L'insertion se fait donc tout de suite, dans un SAVEPOINT ; si elle bute sur la contrainte, la
    ligne existante est reprise et l'appelant la met à jour."""
    p = PlanProposition(emplacement_id=emplacement_id, chemin=chemin)
    try:
        async with db.begin_nested():
            db.add(p)
    except IntegrityError:
        existante = (await db.execute(select(PlanProposition).where(
            PlanProposition.emplacement_id == emplacement_id, PlanProposition.chemin == chemin))).scalar_one()
        log.warning("Plan de classement : proposition déjà en base, reprise", emplacement_id=emplacement_id,
                    chemin=chemin, statut=existante.statut, nouveau_nom=existante.nouveau_nom)
        return existante
    return p


async def calculer(db: AsyncSession, depot: Depot, emp: Emplacement, *, ia: ProposeurIA | None = None,
                   arret: Callable[[], bool] | None = None, nouveaux_seulement: bool = False,
                   sous: str | None = None) -> dict:
    """Recalcule les propositions d'un emplacement. Règles d'abord ; l'IA (si fournie) pour le reste.
    `nouveaux_seulement` (après un scan, étape 11) : ne traite que les éléments sans proposition, et ne
    retire rien — l'IA n'est pas réinterrogée sur ce qu'elle a déjà proposé.
    `sous` (« commencer petit », 14/11/2026) : seuls les éléments de ce dossier sont calculés, et seules
    LEURS propositions disparues sont retirées ; le reste de l'emplacement n'est pas touché."""
    sous = normaliser_sous(sous)
    partage = partage_de(emp)
    noeuds = list((await db.execute(select(PlanNoeud).where(PlanNoeud.partage == partage))).scalars().all()) \
        if partage else []
    if not noeuds:
        return {"statut": "ignore", "message": "aucun plan de classement pour ce partage"}
    par_id = {n.id: n for n in noeuds}
    regles = [r for r in (await db.execute(select(PlanRegle).where(PlanRegle.active.is_(True))
                                           .order_by(PlanRegle.priorite, PlanRegle.id))).scalars().all()
              if r.noeud_id in par_id]
    par_categorie = any(r.type == plan_categories.TYPE for r in regles)
    existantes = {p.chemin: p for p in (await db.execute(
        select(PlanProposition).where(PlanProposition.emplacement_id == emp.id,
                                      PlanProposition.nouveau_nom.is_(None)))).scalars().all()}
    # Noms parlants des films (09/12/2026) : un renommage sur place, calculé à part. Il tient tant que
    # l'élément reste où il est ; un DÉPLACEMENT proposé par le plan l'emporte sur lui.
    parlants = {p.chemin: p for p in (await db.execute(
        select(PlanProposition).where(PlanProposition.emplacement_id == emp.id, PlanProposition.par.in_(PAR_NOMS),
                                      PlanProposition.nouveau_nom.is_not(None)))).scalars().all()}
    racine, racines_series = _racines(noeuds)
    titres: dict[str, dict[str, str]] = {}   # nœud séries → ses dossiers de série existants

    async def titres_de(n: PlanNoeud) -> dict[str, str]:
        if n.chemin not in titres:
            titres[n.chemin] = await titres_existants(depot, emp, n.chemin)
        return titres[n.chemin]

    noeud_series = {n.chemin: n for n in noeuds if n.chemin in racines_series}
    compte = {s: 0 for s in STATUTS} | {"gardees": 0, "ia": 0, "retirees": 0, "renommages_series": 0,
                                        "attente_renommage": 0}
    #: L'IA a lâché une fois (injoignable, délai) : on ne l'attend plus pour les suivants. Sans ça, chaque
    #: élément attendait ~25 s ses nouvelles tentatives — 4 min pour 9 dossiers à l'essai du 13/11/2026.
    ia_hors_service: str | None = None
    attente = await _renommer_dossiers_series(db, depot, emp, noeud_series, compte, nouveaux_seulement, sous)
    vus: set[str] = set()
    for c in await candidats(depot, emp, racine, racines_series):
        if arret is not None and arret():
            break
        if not dans_le_dossier(c.chemin, sous):
            continue
        if c.parent in attente:
            # Son dossier de série va être renommé : le pack attend le nouveau nom (il sera proposé
            # au calcul qui suit le rangement). Une proposition ouverte vers l'ancien nom est retirée.
            compte["attente_renommage"] += 1
            continue
        vus.add(c.chemin)
        p = existantes.get(c.chemin)
        parlant = parlants.get(c.chemin)
        if parlant is not None and (nouveaux_seulement or parlant.statut in ("validee", "rangee")):
            compte["gardees"] += 1   # nom parlant déjà traité, ou accepté par Thomas : on n'y touche pas
            continue
        if nouveaux_seulement and p is not None and not (ia is not None and p.statut == "sans_place" and p.par is None):
            continue   # déjà traité — sauf ce que les règles seules ont laissé sans place : l'IA le reprend
        if p is not None and p.statut in ("validee", "refusee", "rangee") and p.taille == c.taille:
            compte["gardees"] += 1
            continue
        if p is not None and p.par in ("musique", "livres") and p.statut in ("validee", "rangee"):
            compte["gardees"] += 1   # album ou livre audio accepté par Thomas : sa taille change pendant les lots
            continue
        if p is not None and p.par == "saga" and p.statut == "proposee" and p.taille == c.taille:
            # Saga acceptée par Thomas (plan sagas, étape 3) : comme une décision humaine, la proposition
            # tient tant que l'élément ne change pas — sinon le calcul suivant la remettait dans « Films ».
            compte["gardees"] += 1
            continue
        dest = noeud_id = regle_id = None
        par, raison, confiance = None, None, None
        if par_categorie and not c.serie_dest:
            c.categorie = await plan_categories.categorie_de(db, emp, c.chemin, c.est_dossier)
        regle = None if c.serie_dest else next((r for r in regles if correspond(r, c)), None)
        if ia is None and regle is None and not c.serie_dest and p is not None and p.par == "ia"                 and p.taille == c.taille:
            # « Règles seules » : ce qu'aucune règle ne place garde la proposition de l'IA déjà faite
            # (16/11/2026 : un clic en journée avait remis 593 propositions de l'IA « sans place »).
            compte["gardees"] += 1
            continue
        if c.serie_dest:
            n = noeud_series[c.serie_dest.split("/")[0]]
            dest, noeud_id, par, confiance = c.serie_dest, n.id, "regle", 1.0
            raison = c.serie_raison or f"Règle des séries : {c.serie_dest.split('/', 1)[-1]}" + (
                " (le pack est vidé dans la saison)" if c.contenu else "")
        elif regle is not None:
            n = par_id[regle.noeud_id]
            dest, noeud_id, regle_id, par = destination(n, c, await titres_de(n)), n.id, regle.id, "regle"
            raison = regle.description or (f"catégorie GED « {regle.valeur} »" if regle.type == plan_categories.TYPE else f"règle « {regle.type} = {regle.valeur} »")
            confiance = 1.0
        elif ia is not None and ia_hors_service:
            raison = ia_hors_service
        elif ia is not None:
            try:
                chemin_ia, raison, confiance = await ia(c, noeuds)
            except Exception as exc:  # noqa: BLE001 — une IA indisponible laisse l'élément sans place
                log.warning("Plan de classement : IA indisponible, règles seules pour la suite",
                            chemin=c.chemin, erreur=str(exc))
                ia_hors_service = f"IA indisponible pendant le calcul ({type(exc).__name__}) : à relancer"
                chemin_ia, raison, confiance = None, ia_hors_service, None
            if chemin_ia is not None:
                n = next(x for x in noeuds if x.chemin == chemin_ia)
                dest, noeud_id, par = destination(n, c, await titres_de(n)), n.id, "ia"
                compte["ia"] += 1
        # Un pack ou un épisode (dossier) envoyé vers une saison est VIDÉ dedans (ses fichiers gardent leur nom).
        if dest is not None and not c.contenu and c.est_dossier and noeud_id in par_id \
                and par_id[noeud_id].gabarit == series.GABARIT and series.lire(c.nom) is not None:
            c.contenu = True
        if dest is None:
            statut = "sans_place"
        elif dest == c.lieu:
            statut = "sans_place" if est_a_trier(dest) else "en_place"   # rester « à trier » n'est pas une place
        else:
            statut = "proposee"
        # Aperçu du futur nom (sans titre ici : Plex n'est pas interrogé) ; celui que « Titres des épisodes
        # (Plex) » a complété est gardé tant que l'élément et sa destination ne changent pas.
        prevus = await noms_prevus_de(depot, emp, c.chemin, c.est_dossier, c.contenu, dest, c.taille, {})             if statut == "proposee" else None
        if prevus is not None and p is not None and (p.noms_prevus or {}).get("par") == "plex"                 and p.taille == c.taille and p.destination == dest:
            prevus = p.noms_prevus
        if parlant is not None:
            if statut != "proposee":
                compte["gardees"] += 1   # l'élément reste où il est : son nom parlant tient
                continue
            p = parlant              # un déplacement est proposé : il remplace le renommage
        if p is None:
            p = await proposition_pour(db, emp.id, c.chemin)
        p.est_dossier, p.taille, p.destination, p.noeud_id, p.regle_id = c.est_dossier, c.taille, dest, noeud_id, regle_id
        p.par, p.raison, p.confiance, p.statut = par, raison, confiance, statut
        p.contenu, p.nouveau_nom = c.contenu, None   # un déplacement : une ligne de renommage reprise le devient
        p.noms_prevus = prevus
        p.valide_par = p.valide_le = None
        p.calcule_le = datetime.now(timezone.utc)
        compte[statut] += 1
    if not nouveaux_seulement and (arret is None or not arret()):
        for chemin, p in existantes.items():   # disparus de la carte : la proposition n'a plus d'objet
            if chemin not in vus and not p.nouveau_nom and p.par not in ("musique", "livres", "document", "photos") and dans_le_dossier(chemin, sous):
                # (un renommage d'épisode, un album et les photos de *Rangement › Photos* ont leur propre calcul ;
                # hors du dossier choisi, on ne sait rien)
                await db.delete(p)
                compte["retirees"] += 1
    await db.commit()
    log.info("Plan de classement calculé", emplacement_id=emp.id, sous=sous,
             ia_hors_service=bool(ia_hors_service), **compte)
    return {"statut": "termine", **compte, "ia_hors_service": ia_hors_service, "sous": sous}


async def _renommer_dossiers_series(db: AsyncSession, depot: Depot, emp: Emplacement,
                                    noeud_series: dict[str, PlanNoeud], compte: dict,
                                    nouveaux_seulement: bool, sous: str | None = None) -> set[str]:
    """Propose le renommage des dossiers de série au nom technique (un renommage SUR PLACE, comme un
    titre d'épisode : `nouveau_nom`, destination = la rubrique). Une décision humaine est gardée tant
    que le nom proposé ne change pas. Rend les dossiers dont le renommage n'est pas refusé."""
    voulus = await dossiers_series_a_renommer(depot, emp, set(noeud_series))
    existantes = {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id, PlanProposition.est_dossier.is_(True),
        PlanProposition.nouveau_nom.is_not(None), _pas_parlant()))).scalars().all()}
    attente: set[str] = set()
    for r in voulus:
        p = existantes.get(r.chemin)
        if not dans_le_dossier(r.chemin, sous):
            # Hors du dossier choisi : on n'y touche pas, mais son contenu attend toujours le renommage.
            if p is None or p.statut != "refusee":
                attente.add(r.chemin)
            continue
        garder = p is not None and (nouveaux_seulement or (
            p.nouveau_nom == r.nouveau and p.statut in ("validee", "refusee", "rangee")))
        if not garder:
            if p is None:
                p = await proposition_pour(db, emp.id, r.chemin)
            p.est_dossier, p.taille, p.destination, p.nouveau_nom, p.contenu = True, r.taille, r.rubrique, r.nouveau, False
            p.noeud_id, p.regle_id = noeud_series[r.rubrique].id, None
            p.par, p.confiance, p.statut = "regle", 1.0, "proposee"
            p.raison = (f"Règle des séries : le dossier porte un nom de téléchargement, il devient « {r.nouveau} ». "
                        "Ses saisons seront proposées après le renommage.")
            p.valide_par = p.valide_le = None
            p.calcule_le = datetime.now(timezone.utc)
            compte["renommages_series"] += 1
        if p.statut != "refusee":
            attente.add(r.chemin)
    if not nouveaux_seulement:
        chemins = {r.chemin for r in voulus}
        for chemin, p in existantes.items():
            if chemin not in chemins and p.statut == "proposee" and dans_le_dossier(chemin, sous):
                await db.delete(p)
                compte["retirees"] += 1
    await db.flush()
    return attente


async def decider(db: AsyncSession, proposition: PlanProposition, statut: str, par: str | None,
                  destination_corrigee: str | None = None, partage: str | None = None,
                  corbeille_refus: str | None = None, nouveau_nom: str | None = None) -> PlanProposition:
    """Valider, refuser ou corriger (= valider vers un autre nœud) une proposition.
    `nouveau_nom` : le nom d'un document, tapé à la main (13/12/2026) — il est validé tel quel.
    `partage` (celui de l'emplacement) borne la correction à SON plan : sans lui, un élément « sans place »
    (aucun nœud) pouvait être corrigé vers le nœud homonyme d'un autre partage (28/11/2026)."""
    if statut not in ("validee", "refusee"):
        raise ValueError("statut attendu : validee ou refusee")
    if nouveau_nom is not None and statut == "validee":
        from services.rangement.noms_documents import nom_corrige
        if proposition.par != "document" or destination_corrigee is not None:
            raise ValueError("Seul le nom d'un document se corrige ici.")
        dossier, actuel = posixpath.split(proposition.chemin)
        corrige = nom_corrige(nouveau_nom, actuel)
        if corrige == actuel:
            raise ValueError("C'est déjà son nom : le laisser tel quel plutôt.")
        proposition.destination, proposition.nouveau_nom, proposition.raison = dossier, corrige, "nom donné à la main"
    if destination_corrigee is not None and statut == "validee" and corbeille.est_suppression(destination_corrigee):
        # « Supprimer » (28/11/2026) : la corbeille du NAS, pas un dossier du plan. `corbeille_refus` : la
        # raison, calculée par l'appelant sur l'emplacement, qui interdit la corbeille (sous-dossier…).
        if corbeille_refus:
            raise ValueError(corbeille_refus)
        if proposition.nouveau_nom:
            raise ValueError("Un renommage ne se supprime pas : le refuser plutôt.")
        q = select(PlanNoeud.id).where(PlanNoeud.chemin == proposition.chemin)
        if partage:
            q = q.where(PlanNoeud.partage == partage)
        if (await db.execute(q)).first() is not None:
            raise ValueError(f"« {proposition.chemin} » est une rubrique du plan : elle ne se supprime pas.")
        proposition.destination, proposition.noeud_id = corbeille.CORBEILLE, None
        proposition.par, proposition.raison = "humain", "à supprimer : corbeille du NAS"
        proposition.contenu = False
    elif destination_corrigee is not None:
        emp_partage = partage or ((await db.execute(select(PlanNoeud.partage).where(
            PlanNoeud.id == proposition.noeud_id))).scalar() if proposition.noeud_id else None)
        q = select(PlanNoeud).where(PlanNoeud.chemin == destination_corrigee)
        if emp_partage:
            q = q.where(PlanNoeud.partage == emp_partage)
        n = (await db.execute(q)).scalars().first()
        if n is None:
            raise ValueError(f"« {destination_corrigee} » n'est pas un dossier du plan.")
        proposition.destination, proposition.noeud_id = n.chemin, n.id
        proposition.par, proposition.raison = "humain", "corrigé à la main"
        proposition.contenu = False   # corrigé vers une rubrique : l'élément part entier
    proposition.statut = statut
    proposition.valide_par = par
    proposition.valide_le = datetime.now(timezone.utc)
    await db.commit()
    return proposition


# Modèles de départ : module à part (plafond de 800 lignes). Servis ici à la demande (PEP 562) pour les
# appelants existants (`plan.charger_modele_media`) : un import en tête serait circulaire.
_MODELES = frozenset({"PARTAGE_MEDIA", "charger_modele", "charger_modele_dossiers", "charger_modele_media"})


def __getattr__(nom: str):
    if nom in _MODELES:
        from services.rangement import plan_modele
        return getattr(plan_modele, nom)
    raise AttributeError(f"module {__name__!r} has no attribute {nom!r}")
