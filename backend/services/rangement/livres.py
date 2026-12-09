"""
Rangement — les livres audio par auteur et titre (plan `docs/plan-livres-audio.md`, décisions validées le 09/12/2026).

Fonctions PURES : à partir des CHEMINS des pistes (aucun fichier relu, aucune base, aucun réseau), dire de quel
livre est chaque dossier de pistes et où il irait :

    Livres Audio/<Auteur>/[<Cycle>/][NN - ]<Titre>/[CD n]

Choix de Thomas (D1 à D5) : l'auteur est le dossier de premier niveau, orthographe corrigée, jamais l'artiste
d'une étiquette seule (D1) ; le titre est le nom du dossier nettoyé, l'IA locale ne vient que pour les cas
douteux (D2) ; les pistes sont numérotées dans l'ordre d'écoute (D3, `numeroter`) ; une copie identique va dans
`_Copies musique`, jamais effacée (D4) ; les recueils (Radio, Conférences…) et les archives restent en place (D5).
"""

from __future__ import annotations

import difflib
import posixpath
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from services.rangement.musique import Piste, cle, joindre, nom_dossier

BASE = "Livres Audio"
#: D5 : des recueils de plusieurs auteurs, laissés en place (comparés par `cle`, sans article).
RECUEILS = frozenset({"radio", "conferences", "conference", "maitres du mystere"})
#: Confiance sous laquelle un livre est confié à l'IA locale, la nuit (étape 3).
DOUTEUX = 0.7

# Disque : « CD1 », « cd 2 », « CD_1 », « Disc 16 », « cd03 », « 4 » (un dossier fait d'un nombre seul).
_DISQUE_SEUL = re.compile(r"^(?:(?:cd|disc|disk|disque)[\s._-]*0*(\d{1,3})|0*(\d{1,2}))$", re.I)
# « Le 5eme Regne - CD1 », « Artemis Fowl (CD1) », « Du côté de chez Swann Disc 3 ».
_DISQUE_FIN = re.compile(r"^(.*?\S)\s*[-–(\[]*\s*\b(?:cd|disc|disk|disque)[\s._-]*0*(\d{1,3})\s*[)\]]*$", re.I)
# « cd2 - juste un regard », « CD 1 - Le livre de la Genèse ».
_DISQUE_DEBUT = re.compile(r"^(?:cd|disc|disk|disque)[\s._-]*0*(\d{1,3})\s*[-–:.]\s*(\S.*)$", re.I)

_CROCHETS = re.compile(r"\[[^\]]*\]|\{[^}]*\}")
_PARENTHESES_TECH = re.compile(r"\([^)]*(?:kbps|kbs|mp3|khz|\bcd|livret|extraits?|\d{1,2}h\d{2}|murp|livre\s*audio|"
                               r"lecture)[^)]*\)", re.I)
_TECH = re.compile(r"(?:\b(?:mp3|flac|m4a|kbps|kbs|\d{2,3}\s?kbps|44[,.]1\s?khz|audiobook|fran[cç]ais|vbr|cbr)\b|"
                   r"\bwww\.\S+|\b\S+\.(?:com|fr|net|org)\b|•|@\d+\S*|\b\d+\s*cds?\b)", re.I)
_PREFIXES = re.compile(r"^(?:\s*(?:livre\s*audio\s*book(?:\s*b\s*qlt)?|livres?\s*audio|audio\s*livres?|"
                       r"conf[ée]rence\s*audio|audiolib|livraphone|audio)\s*(?:[-–:]\s*|\s+|$))+", re.I)
_SUFFIXES = re.compile(r"\s*[-–]?\s*(?:\blu par\b.*|\blu (?=[A-ZÀ-Ý]).*|\bby\s+\S+|\bfr\b|\bvo\b|\bed\.\s*\S.*|\blivraphone\b|\baudiolib\b|\bska\b|\bmurp\b|"
                       r"\banky\b|\blu\b|\bint[ée]grale?\b)\s*$", re.I)
_NUMERO = re.compile(r"^(?:(?:t(?:ome)?|vol(?:ume)?|livre)\s*\.?\s*)?0*(\d{1,4})\s*(?:[.)\-–:]\s*|\s+)(?=\S)", re.I)
_ANNEE = re.compile(r"^(?:19|20)\d{2}$")
_AUTRES = re.compile(r"\bautres?\b|\bdivers\b|\bpack\b|\btitres\b|\btomes?\s*\d+\s*(?:et|&)\s*\d+|\bt\d+\s*&\s*\d+", re.I)
_JUNK = re.compile(r"^(?:mp3|flac|audio|album inconnu.*|unknown album.*|cds?|artiste de l.album.*)$", re.I)
_TOME = re.compile(r"^(.*?\S)\s+t(?:ome)?\s*\.?\s*0*(\d{1,3})$", re.I)
_NUMERO_FIN = re.compile(r"^(.*?\S)\s+0*(\d{1,2})$")
_SIGLE = re.compile(r"^[A-Z]{3,6}$")
_NON_AUTEUR = re.compile(r"\d|\b(?:livres?|audio|classiques?|bible|collection|contes?|histoires?|radio|"
                         r"int[ée]grale?|s[ée]rie|saga|poudlard)\b", re.I)


@dataclass(frozen=True)
class Lu:
    """Ce qu'un dossier de pistes dit de son livre."""
    auteur: str
    titre: str
    cycle: str = ""
    numero: int | None = None
    disque: int | None = None
    confiance: float = 0.9
    raison: str = ""


@dataclass
class Livre:
    """Un livre proposé : un ou plusieurs dossiers de pistes (ses CD) qui vont sous le même titre."""
    auteur: str
    titre: str
    cycle: str = ""
    numero: int | None = None
    #: [{"chemin": dossier, "fichiers": None | [noms], "disque": "CD 2" | ""}]
    disques: list[dict] = field(default_factory=list)
    confiance: float = 0.9
    raison: str = ""
    nb_pistes: int = 0
    taille: int = 0
    source: str = "noms"            # noms | ia

    @property
    def chemin(self) -> str:
        """Le dossier d'origine montré : l'ancêtre commun de ses dossiers de pistes."""
        chemins = [d["chemin"] for d in self.disques]
        return posixpath.commonpath(chemins) if len(chemins) > 1 else chemins[0]

    @property
    def cle(self) -> str:
        """Stable quand Thomas corrige l'auteur ou le titre : le premier dossier de pistes."""
        d = min(self.disques, key=lambda d: d["chemin"])
        return f"livre|{d['chemin']}" + ("|fichiers" if d["fichiers"] is not None else "")


@dataclass
class Analyse:
    livres: list[Livre] = field(default_factory=list)
    en_place: int = 0
    dossiers_en_place: list[str] = field(default_factory=list)
    recueils: int = 0               # pistes des recueils (D5), laissées
    vrac: int = 0                   # pistes sans dossier de livre reconnaissable


# --------------------------------------------------------------------------- #
# Textes                                                                        #
# --------------------------------------------------------------------------- #
def _espaces(texte: str) -> str:
    t = texte.replace("_", " ")
    if " " not in t.strip() and t.count(".") >= 2:        # « Proust.La.Recherche » : des points pour des espaces
        t = t.replace(".", " ")
    return re.sub(r"\s+", " ", t).strip(" -–,")


def _majuscules(texte: str) -> str:
    """« Mary HIGGINS CLARK » → « Mary Higgins Clark » ; « JL », « III » et « P.D. » restent."""
    def mot(m: re.Match) -> str:
        w = m.group(0)
        return w if len(w) <= 2 or re.fullmatch(r"[IVXLC]+", w) else w.capitalize()
    return re.sub(r"\b[A-ZÀ-Ý]{2,}\b", mot, texte)


def nettoyer(nom: str) -> str:
    """Un nom de dossier sans ses étiquettes de téléchargement : « [Audio Livre] Pancol Katherine-Les Yeux… [mp3] »."""
    t = _CROCHETS.sub(" ", nom)
    t = _PARENTHESES_TECH.sub(" ", t)
    t = _TECH.sub(" ", _espaces(t))
    t = _PREFIXES.sub("", _espaces(t))
    for _ in range(3):
        t = _SUFFIXES.sub("", _espaces(t))
    t = re.sub(r"\(\s*[,.]?\s*\)", " ", t)
    t = re.sub(r"\s*[(\[]\s*$", "", t)   # « Nana (lu par X) » : la parenthèse ouverte reste seule
    return _espaces(t).rstrip(".")


def _mots(texte: str) -> set[str]:
    return {m for m in cle(texte).split() if len(m) > 1}


def meme_auteur(a: str, b: str) -> bool:
    """« Werber Bernard » = « Bernard Werber » ; « H. COBEN » ≈ « Harlan Coben » ; « Agatha Chritie » ≈ « Agatha Christie ».
    Un morceau de plus de 4 mots n'est jamais un nom d'auteur."""
    brut_a, brut_b = cle(a).split(), cle(b).split()
    ma, mb = _mots(a), _mots(b)
    if not ma or not mb or len(brut_a) > 4 or len(brut_b) > 4:
        return False
    if ma == mb:
        return True
    initiales = any(len(m) == 1 for m in brut_a + brut_b)
    noms_a, noms_b = {m for m in ma if len(m) > 2}, {m for m in mb if len(m) > 2}
    proches = any(difflib.SequenceMatcher(None, x, y).ratio() >= 0.85 for x in noms_a for y in noms_b)
    if initiales and proches and (len(noms_a) == 1 or len(noms_b) == 1):
        return True   # « H. COBEN » / « Harlan Coben », « P.D. James » / « Phillis Dorothy Jame »
    trie = lambda x: " ".join(sorted(cle(x).split()))  # noqa: E731
    return max(difflib.SequenceMatcher(None, cle(a), cle(b)).ratio(),
               difflib.SequenceMatcher(None, trie(a), trie(b)).ratio()) >= 0.85


def _segments(nom: str) -> list[str]:
    """« Michael Connelly - Lumière Morte - Harry Bosh » → 3 morceaux ; « Françoise Bourdin-L'inconnue » → 1."""
    return [p.strip() for p in re.split(r"\s+[-–]\s+|\s+[-–](?=\S)|(?<=\S)[-–]\s+", nom) if p.strip(" -–")] or [nom]


def _sans_auteur(nom: str, auteur: str) -> tuple[str, str]:
    """(nom sans l'auteur répété, l'auteur tel qu'il y était écrit ou « »).
    Coupe aussi « Thilliez Franck-Gataca » (tiret sans espaces) quand un côté est l'auteur."""
    for m in re.finditer(r"[-–]", nom):
        avant, apres = nom[:m.start()].strip(" -–"), nom[m.end():].strip(" -–")
        if avant and apres and meme_auteur(avant, auteur) and not re.search(r"\s[-–]\s", avant):
            return _espaces(apres), avant
        if avant and apres and meme_auteur(apres, auteur) and not re.search(r"\s[-–]\s", apres):
            return _espaces(avant), apres
    # « Michael Byrnes Le mystere de l'arche » / « une forme de vie NOTHOMB » : l'auteur collé au début ou à la fin,
    # fait de SES mots seulement (jamais « Annie Degroote L'étrangère »).
    mots, noms = nom.split(), _mots(auteur)
    for n in (3, 2, 1):
        if len(mots) <= n:
            continue
        for morceau, reste in ((" ".join(mots[:n]), " ".join(mots[n:])), (" ".join(mots[-n:]), " ".join(mots[:-n]))):
            m = _mots(morceau)
            nom_de_famille = len(noms) >= 2 and len(cle(morceau)) > 4 and cle(morceau).split()[-1] == cle(auteur).split()[-1]
            if m and m <= noms and (len(m) >= 2 or nom_de_famille):
                # « La faiseuse d'anges de Camilla Lackberg » : le « de » part avec l'auteur.
                return re.sub(r"\s+(?:de|d'|par|by)$", "", reste, flags=re.I), morceau
    return nom, ""


def _retirer_auteur(nom: str, auteur: str) -> tuple[str, str]:
    """`_sans_auteur` jusqu'à ce que plus rien ne parte (« Camilla Läckberg la princesse-C Lackberg ») ; un nom
    réduit à rien garde son texte (« La bible » sous « La bible »)."""
    ecrit, t = "", nom
    for _ in range(3):
        t2, e = _sans_auteur(t, auteur)
        t2 = nettoyer(t2)
        if not e or not cle(t2):
            break
        t, ecrit = t2, ecrit or e
    return t, ecrit


def numero_et_titre(nom: str) -> tuple[int | None, str]:
    """« 14 Michael… » → 14 ; « T1 - Le fils de la lumière » → 1 ; « 2.Henning… » → 2. « 1917 », « 2 petites filles
    en bleu » (sans séparateur fort) et une année restent dans le titre."""
    m = _NUMERO.match(nom)
    if not m or _ANNEE.match(m.group(1)) or int(m.group(1)) > 199:
        return None, nom
    reste = nom[m.end():].strip(" -–.")
    separe = bool(re.search(r"[.)\-–:]", nom[m.start(1) + len(m.group(1)):m.end()])) or bool(
        re.match(r"^(?:t(?:ome)?|vol(?:ume)?|livre)", nom, re.I)) or m.group(1).startswith("0")
    if not reste or re.fullmatch(r"\d+", reste) or not separe and not re.match(r"^\d{2}", nom):
        return None, nom
    return int(m.group(1)), reste


def disque_de(nom: str) -> tuple[int | None, str]:
    """(numéro du CD, ce qui reste du nom) : « CD 2 » → (2, « ») ; « Sans feu ni lieu CD4 » → (4, « Sans feu ni lieu »)."""
    n = _espaces(nom)
    m = _DISQUE_SEUL.match(n)
    if m:
        return int(m.group(1) or m.group(2)), ""
    m = _DISQUE_DEBUT.match(n)
    if m:
        return int(m.group(1)), m.group(2)
    m = _DISQUE_FIN.match(n)
    if m:
        return int(m.group(2)), m.group(1).strip(" -–([")
    return None, n


# --------------------------------------------------------------------------- #
# Un chemin → un livre                                                          #
# --------------------------------------------------------------------------- #
def recueil(premier: str) -> bool:
    return re.sub(r"^(?:les|le|la) ", "", cle(premier)) in RECUEILS


def _auteur_premier(premier: str) -> tuple[str, str]:
    """(auteur, cycle) du dossier de premier niveau : « Eoin Colfer - Artemis Fowl » donne les deux."""
    p = nettoyer(premier)
    segs = _segments(p)
    if len(segs) == 2 and not _NON_AUTEUR.search(segs[0]) and len(segs[0].split()) in (2, 3):
        return segs[0], segs[1]
    return p, ""


def _transparent(nom: str, suivant: str | None) -> bool:
    """Un dossier qui n'apporte rien : « MP3 », « Album inconnu (…) », un sigle « WBLMC », ou le même nom deux fois."""
    n = _espaces(nom)
    if _JUNK.match(n) or (_SIGLE.match(n) and suivant is not None):
        return True
    return suivant is not None and cle(nettoyer(n)) == cle(nettoyer(suivant))


def lire(dossier: str, base: str = BASE, forces: dict[str, int] | None = None) -> Lu | None:
    """Le livre d'un dossier de pistes (chemin relatif à l'emplacement). None : hors de la base, à sa racine, ou un
    recueil (D5). `forces` : dossiers reconnus comme les CD d'un même livre par leurs voisins (`_freres_numerotes`)."""
    if base and not dossier.startswith(base + "/"):
        return None
    parts = dossier[len(base):].strip("/").split("/") if base else dossier.split("/")
    premier, reste = parts[0], parts[1:]
    if not premier or recueil(premier):
        return None
    auteur, cycle = _auteur_premier(premier)
    reste = [nom for nom in reste if not _JUNK.match(_espaces(nom))]
    # Le dernier dossier dit le CD ; « Titre Disc 3 » donne aussi le titre.
    disque = forces.get(dossier) if forces else None
    if disque is not None:
        reste = reste[:-1]
    elif reste:
        disque, titre_disque = disque_de(reste[-1])
        if disque is not None:
            debut = _DISQUE_DEBUT.match(_espaces(reste[-1])) is not None
            garde = titre_disque and not (debut and len(reste) >= 2)   # « La bible/CD 1 - La Genèse » : le livre est au-dessus
            reste = reste[:-1] + ([titre_disque] if garde else [])
    # Les dossiers sans apport tombent : « X/X », un sigle « WBLMC », le nom de l'auteur seul.
    propres = [nom for i, nom in enumerate(reste)
               if not _transparent(nom, reste[i + 1] if i + 1 < len(reste) else None)
               and not (i == len(reste) - 1 and i > 0 and meme_auteur(nettoyer(nom), auteur))]
    if not propres and reste:
        propres = [reste[-1]]          # « La bible/La Bible (10Cd)/La bible/CD 1 » : le livre porte le nom du premier niveau
    if not propres:
        if disque is not None:
            return None   # « Albert Camus/CD3 » : un CD sans livre
        # Les pistes sont directement dans le premier niveau : son nom EST sans doute le titre — douteux.
        return Lu(_majuscules(auteur), _majuscules(nettoyer(premier)), confiance=0.4,
                  raison="pistes posées dans le dossier de l'auteur")
    # Le livre : le dossier le plus profond ; un parent plus riche qui CONTIENT ce titre le remplace
    # (« 05. Harlan Coben - No second chance - Une chance de trop/Une chance de trop »).
    suspect = bool(_NON_AUTEUR.search(auteur))
    sans = (lambda x: nettoyer(x)) if suspect else (lambda x: _retirer_auteur(nettoyer(x), auteur)[0])
    livre_nom, intermediaires = propres[-1], propres[:-1]
    while intermediaires:
        parent = intermediaires[-1]
        enfant = cle(sans(livre_nom))
        if enfant and f" {enfant} " in f" {cle(sans(parent))} " and not _AUTRES.search(parent):
            livre_nom, intermediaires = parent, intermediaires[:-1]
        else:
            break
    numero, texte = numero_et_titre(nettoyer(livre_nom))
    texte, ecrit = (texte, "") if suspect else _retirer_auteur(texte, auteur)
    n2, texte = numero_et_titre(nettoyer(texte))
    numero = numero if numero is not None else n2
    segs = [s for s in _segments(texte) if not _ANNEE.match(s.strip())] or [texte]
    if len(segs) >= 2:
        n3, premier_seg = numero_et_titre(segs[0])
        if n3 is not None and numero is None:
            numero, segs[0] = n3, premier_seg
    # « Frank Herbert - Dune T1 » rangé sous « Dune » : le vrai auteur est dans le nom, le premier niveau est le cycle.
    if len(segs) >= 2 and not ecrit and not _NON_AUTEUR.search(segs[0]) and len(segs[0].split()) in (2, 3) \
            and cle(premier) and cle(premier) in cle(" ".join(segs[1:])) and not meme_auteur(segs[0], auteur):
        cycle, auteur, segs = nettoyer(premier), segs[0], segs[1:]
    elif ecrit:
        auteur = _choisir_orthographe(auteur, ecrit)
    # « La Trilogie des jumeaux T2 - La Preuve », « Dune T5 - Les Hérétiques » : le cycle et son tome.
    for i, seg in enumerate(segs):
        m = _TOME.match(seg) or (_NUMERO_FIN.match(seg) if len(segs) >= 2 and not cycle else None)
        if m and (len(segs) >= 2 or not cycle or cle(m.group(1)) == cle(cycle)):
            if not cycle or cle(m.group(1)) == cle(cycle):
                cycle = cycle or m.group(1)
                numero = numero if numero is not None else int(m.group(2))
                segs = segs[:i] + segs[i + 1:] or [m.group(1)]
            break
    titre = " - ".join(segs)
    if not cycle and intermediaires:
        cycle = _cycle(intermediaires[-1], auteur)
    if cycle and cle(cycle) == cle(titre) and len(segs) > 0 and not _TOME.match(texte):
        cycle = ""
    if not cle(titre):
        return None
    confiance, raisons = 0.9, []
    if " - " in titre or "(" in titre:
        confiance, raisons = 0.6, ["titre en plusieurs morceaux"]
    if _NON_AUTEUR.search(auteur) or len(auteur.split()) > 4:
        confiance, raisons = min(confiance, 0.5), [*raisons, "auteur douteux"]
    raison = "d'après le nom des dossiers" + (f" ({', '.join(raisons)})" if raisons else "")
    return Lu(_majuscules(auteur), _majuscules(titre), _majuscules(cycle), numero, disque, confiance, raison)


def _choisir_orthographe(premier: str, ecrit: str) -> str:
    """D1 : le dossier de premier niveau, sauf s'il est mal orthographié et que le nom du livre l'écrit mieux
    (« Agatha Chritie » / « Agatha Christie », « Camilla Lackberg » / « Camilla Läckberg »). Un auteur écrit à
    l'envers (« Werber Bernard ») ou en initiales (« H. COBEN ») ne remplace pas le premier niveau."""
    if _mots(premier) == _mots(ecrit) or any(len(m) <= 2 for m in re.split(r"[\s.]+", ecrit) if m):
        if cle(premier) == cle(ecrit) and premier != ecrit and re.search(r"[À-ÿ]", ecrit):
            return ecrit          # même nom, mais avec ses accents
        return premier
    if difflib.SequenceMatcher(None, cle(premier), cle(ecrit)).ratio() >= 0.85:
        return ecrit
    return premier


def _cycle(nom: str, auteur: str) -> str:
    """Un dossier entre l'auteur et le livre : un cycle (« Valander », « Cycle Adam Dalgliesh ») — sauf « Autres
    romans », un pack, ou un recueil de tomes."""
    if _AUTRES.search(nom) or re.match(r"^\s*[\[(]?\d", nom):
        return ""   # « Autres romans », un pack, « 1 DucôtédechezSwann » : un regroupement, pas un cycle
    t = _sans_auteur(nettoyer(nom), auteur)[0]
    t = re.sub(r"^(?:cycle|s[ée]rie|saga)\s+", "", t, flags=re.I)
    t = re.sub(r"\s*[-–]?\s*(?:\bt(?:omes?)?\s*\d+.*|\b\d+\s*tomes?)$", "", t, flags=re.I).strip(" -–")
    return "" if re.fullmatch(r"[\d\s]*", t) else t


# --------------------------------------------------------------------------- #
# Destination                                                                   #
# --------------------------------------------------------------------------- #
def dossier_livre(base: str, auteur: str, titre: str, cycle: str = "", numero: int | None = None) -> str:
    """`Livres Audio/Michael Connelly/Harry Bosch/14 - Lumière morte` ; vide si un nom manque."""
    a, t = nom_dossier(auteur), nom_dossier(titre)
    if not a or not t:
        return ""
    if numero is not None:
        t = nom_dossier(f"{numero:02d} - {t}")
    return joindre(base, a, nom_dossier(cycle), t)


def nom_disque(n: int | None) -> str:
    return f"CD {n}" if n is not None else ""


def destination(base: str, livre: Livre, disque: str = "") -> str:
    d = dossier_livre(base, livre.auteur, livre.titre, livre.cycle, livre.numero)
    return joindre(d, disque) if d else ""


# --------------------------------------------------------------------------- #
# Tous les livres d'un emplacement                                             #
# --------------------------------------------------------------------------- #
def _version(titre: str, n: int) -> str:
    return titre if n == 1 else f"{titre} (version {n})"


def analyser(pistes: list[Piste], base: str = BASE, dossiers: Iterable[str] = (), a_part: Iterable[str] = (),
             corrections: dict[str, str] | None = None) -> Analyse:
    """Les livres à proposer. `dossiers` : les dossiers connus de l'emplacement (une destination déjà prise par un
    AUTRE contenu fait passer à « (version 2) ») ; `a_part` : dossiers ou fichiers déjà proposés comme copies ;
    `corrections` : orthographe d'auteur corrigée par l'IA ({nom lu: nom juste})."""
    a = Analyse()
    ecartes = set(a_part)
    par_dossier: dict[str, list[Piste]] = defaultdict(list)
    for p in pistes:
        if (base and not p.chemin.startswith(base + "/")) or _dans(p.chemin, ecartes):
            continue
        par_dossier[p.dossier].append(p)
    ancetres: set[str] = set()
    for d in par_dossier:
        parent = posixpath.dirname(d)
        while parent:
            ancetres.add(parent)
            parent = posixpath.dirname(parent)
    # 1. Chaque dossier de pistes → (identité du livre, CD).
    forces = _freres_numerotes([d for d in par_dossier if d not in ancetres])
    lus: list[tuple[str, list[Piste], Lu]] = []
    for d, ps in sorted(par_dossier.items()):
        lu = lire(d, base, forces)
        if lu is None:
            relatif = d[len(base):].strip("/") if base else d
            a.recueils += len(ps) if relatif and recueil(relatif.split("/", 1)[0]) else 0
            a.vrac += 0 if relatif and recueil(relatif.split("/", 1)[0]) else len(ps)
            continue
        lus.append((d, ps, lu))
    _unifier_auteurs(lus, base, corrections or {})
    _cycles_en_fin(lus)
    # 2. Les dossiers du même livre se réunissent ; deux exemplaires (CD en commun, ou pistes sans CD) se séparent.
    groupes: dict[tuple, list[tuple[str, list[Piste], Lu]]] = defaultdict(list)
    for d, ps, lu in lus:
        groupes[(cle(lu.auteur), cle(lu.cycle), cle(lu.titre), lu.numero)].append((d, ps, lu))
    occupes = {x.casefold() for x in dossiers}
    for membres in groupes.values():
        exemplaires: list[list[tuple[str, list[Piste], Lu]]] = []
        for m in sorted(membres, key=lambda m: (-sum(p.taille for p in m[1]), m[0])):
            for ex in exemplaires:
                pris = {x[2].disque for x in ex}
                meme_edition = _edition(m[0]) == _edition(ex[0][0])   # jamais deux éditions mêlées
                if meme_edition and m[2].disque is not None and None not in pris and m[2].disque not in pris:
                    ex.append(m)
                    break
            else:
                exemplaires.append([m])
        for ex in exemplaires:
            livre = _livre(ex, entier=lambda d: d not in ancetres)
            titre = livre.titre
            for n in range(1, 10):
                livre.titre = _version(titre, n)
                cibles = [destination(base, livre, x["disque"]).casefold() for x in livre.disques]
                if all(c == x["chemin"].casefold() or c not in occupes for c, x in zip(cibles, livre.disques)):
                    occupes |= set(cibles)
                    break
            if not dossier_livre(base, livre.auteur, livre.titre, livre.cycle, livre.numero):
                a.vrac += livre.nb_pistes
            elif all(destination(base, livre, x["disque"]).casefold() == x["chemin"].casefold() for x in livre.disques):
                a.en_place += 1
                a.dossiers_en_place += [x["chemin"] for x in livre.disques]
            else:
                a.livres.append(livre)
    a.livres.sort(key=lambda x: (cle(x.auteur), cle(x.cycle), x.numero or 0, cle(x.titre), x.chemin))
    return a


def _edition(dossier: str) -> str:
    """Le dossier qui réunit les CD d'une même édition : le parent, sans compter « Album inconnu », « MP3 »…"""
    parts = dossier.split("/")
    while len(parts) > 1 and _JUNK.match(_espaces(parts[-1])):
        parts.pop()
    return "/".join(parts[:-1])


def _livre(membres: list[tuple[str, list[Piste], Lu]], entier) -> Livre:
    lu = membres[0][2]
    disques = []
    for d, ps, l in sorted(membres, key=lambda m: (m[2].disque or 0, m[0])):
        fichiers = None if entier(d) else sorted(posixpath.basename(p.chemin) for p in ps)
        disques.append({"chemin": d, "fichiers": fichiers, "disque": nom_disque(l.disque)})
    pistes = [p for _, ps, _ in membres for p in ps]
    return Livre(lu.auteur, lu.titre, lu.cycle, lu.numero, disques, min(m[2].confiance for m in membres), lu.raison,
                 len(pistes), sum(p.taille for p in pistes))


def _freres_numerotes(feuilles: list[str]) -> dict[str, int]:
    """« Anges1e », « Anges2e », « Anges3e » ou « Partie 1 », « Partie 2 » sous un même parent : les CD d'un livre."""
    par_parent: dict[str, list[str]] = defaultdict(list)
    for d in feuilles:
        par_parent[posixpath.dirname(d)].append(d)
    sortie: dict[str, int] = {}
    for freres in par_parent.values():
        if len(freres) < 2:
            continue
        noms = [posixpath.basename(d) for d in freres]
        if any(disque_de(n)[0] is not None for n in noms):
            continue   # déjà des CD reconnus un par un
        formes = {re.sub(r"\d+", "#", cle(n)) for n in noms}
        nums = [re.findall(r"\d+", n) for n in noms]
        if len(formes) == 1 and all(len(x) == 1 for x in nums) and len({x[0] for x in nums}) == len(noms):
            sortie |= {d: int(x[0]) for d, x in zip(freres, nums)}
    return sortie


def _cycles_en_fin(lus: list) -> None:
    """« L'envol des anges - Harry Bosh », « Le dernier coyote - Harry Bosh » ; « Nestor Burma - Les rats de
    Montsouris », « Nestor Burma - Fièvre au marais » : un premier ou dernier morceau répété dans au moins deux
    titres DIFFÉRENTS d'un même auteur nomme leur cycle."""
    vus: dict[tuple[str, str, int], set[str]] = defaultdict(set)
    for _, _, lu in lus:
        segs = lu.titre.split(" - ")
        if len(segs) >= 2 and not lu.cycle:
            for pos in (0, -1):
                reste = segs[1:] if pos == 0 else segs[:-1]
                vus[(cle(lu.auteur), cle(segs[pos]), pos)].add(cle(" - ".join(reste)))
    for i, (d, ps, lu) in enumerate(lus):
        segs = lu.titre.split(" - ")
        if len(segs) < 2 or lu.cycle:
            continue
        for pos in (-1, 0):
            if len(vus[(cle(lu.auteur), cle(segs[pos]), pos)]) >= 2:
                titre = " - ".join(segs[1:] if pos == 0 else segs[:-1])
                clair = " - " not in titre and "(" not in titre
                lus[i] = (d, ps, Lu(lu.auteur, titre, segs[pos], lu.numero, lu.disque,
                                    max(lu.confiance, 0.9) if clair else lu.confiance,
                                    lu.raison.split(" (")[0] if clair else lu.raison))
                break


def premier_niveau(dossier: str, base: str) -> str:
    relatif = dossier[len(base):].strip("/") if base else dossier
    return relatif.split("/", 1)[0]


def _unifier_auteurs(lus: list, base: str, corrections: dict[str, str]) -> None:
    """Une seule orthographe par dossier d'auteur : la plus fréquente (en pistes) parmi ses livres, puis la
    correction de l'IA si elle en a donné une."""
    votes: dict[str, Counter] = defaultdict(Counter)
    for d, ps, lu in lus:
        votes[premier_niveau(d, base)][lu.auteur] += len(ps)
    for i, (d, ps, lu) in enumerate(lus):
        # La plus votée ; à nom égal, la forme accentuée (« Amélie » plutôt qu'« Amelie »).
        meilleur = max(votes[premier_niveau(d, base)].items(), key=lambda x: (x[1], x[0]))[0]
        variantes = [v for v in votes[premier_niveau(d, base)] if cle(v) == cle(meilleur)]
        meilleur = max(variantes, key=lambda v: (sum(1 for c in v if ord(c) > 127), votes[premier_niveau(d, base)][v], v))
        auteur = meilleur if meme_auteur(meilleur, lu.auteur) else lu.auteur
        auteur = corrections.get(auteur, auteur)
        if auteur != lu.auteur:
            lus[i] = (d, ps, Lu(auteur, lu.titre, lu.cycle, lu.numero, lu.disque, lu.confiance, lu.raison))
    # D1 : d'un dossier d'auteur à l'autre, « Emile Zola » et « Émile Zola » sont une seule personne, donc un seul
    # dossier — la forme accentuée, puis la plus fournie en pistes.
    formes: dict[str, Counter] = defaultdict(Counter)
    for _, ps, lu in lus:
        formes[cle(lu.auteur)][lu.auteur] += len(ps)
    for i, (d, ps, lu) in enumerate(lus):
        variantes = formes[cle(lu.auteur)]
        juste = max(variantes, key=lambda v: (sum(1 for c in v if ord(c) > 127), variantes[v], v))
        if juste != lu.auteur:
            lus[i] = (d, ps, Lu(juste, lu.titre, lu.cycle, lu.numero, lu.disque, lu.confiance, lu.raison))


def _dans(chemin: str, ecartes: set[str]) -> bool:
    while chemin:
        if chemin in ecartes:
            return True
        chemin = posixpath.dirname(chemin)
    return False


# --------------------------------------------------------------------------- #
# L'IA locale (étape 3) : réponses vérifiées                                    #
# --------------------------------------------------------------------------- #
def _texte(brut: object) -> str:
    if not isinstance(brut, str):
        return ""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f]+", " ", brut)).strip()[:200]


def lire_reponse_ia(reponse: dict, nb: int) -> dict[int, dict]:
    """La réponse de l'IA sur des livres douteux, VÉRIFIÉE : numéro existant, confiance entre 0 et 1, noms qui
    font un dossier permis."""
    sortie: dict[int, dict] = {}
    for brut in (reponse or {}).get("livres") or []:
        if not isinstance(brut, dict):
            continue
        try:
            i = int(brut.get("numero"))
            confiance = max(0.0, min(1.0, float(brut.get("confiance") or 0)))
        except (TypeError, ValueError):
            continue
        auteur, titre, cycle = _texte(brut.get("auteur")), _texte(brut.get("titre")), _texte(brut.get("cycle"))
        try:
            tome = int(brut["tome"]) if brut.get("tome") not in (None, "") else None
        except (TypeError, ValueError):
            tome = None
        if not 1 <= i <= nb or i in sortie or not nom_dossier(auteur) or not nom_dossier(titre):
            continue
        sortie[i] = {"auteur": auteur, "titre": titre, "cycle": cycle,
                     "numero": tome if tome is not None and 0 < tome < 200 else None, "confiance": confiance,
                     "raison": _texte(brut.get("raison")) or "proposé par l'IA"}
    return sortie


def lire_auteurs_ia(reponse: dict, noms: list[str]) -> dict[str, str]:
    """{nom d'origine: nom corrigé} — seulement une correction de la MÊME personne (orthographe, ordre des mots),
    jamais un autre auteur."""
    sortie: dict[str, str] = {}
    for brut in (reponse or {}).get("auteurs") or []:
        if not isinstance(brut, dict):
            continue
        try:
            i = int(brut.get("numero"))
        except (TypeError, ValueError):
            continue
        corrige = _texte(brut.get("auteur"))
        if not 1 <= i <= len(noms) or not nom_dossier(corrige):
            continue
        origine = noms[i - 1]
        if corrige != origine and meme_auteur(origine, corrige):
            sortie[origine] = corrige
    return sortie


# --------------------------------------------------------------------------- #
# Étape 4 : numéroter les pistes dans l'ordre d'écoute                          #
# --------------------------------------------------------------------------- #
AUDIO_LIVRE = frozenset({"mp3", "m4a", "m4b", "wma", "ogg", "flac", "wav", "aac", "opus"})


def _cle_naturelle(nom: str) -> list:
    return [(0, int(x), "") if x.isdigit() else (1, 0, x.casefold()) for x in re.split(r"(\d+)", nom) if x]


def numeroter(noms: list[str]) -> dict[str, str] | None:
    """{nom actuel: « 001.mp3 »} dans l'ordre naturel (« 2 » avant « 10 »). None quand l'ordre est ambigu (plus
    d'un nom sans chiffre, ou deux pistes de même rang) ou qu'un nouveau nom est déjà pris : on ne devine pas.
    Les noms déjà justes ne sont pas cités."""
    pistes = [n for n in noms if "." in n and n.rsplit(".", 1)[1].casefold() in AUDIO_LIVRE]
    if not pistes:
        return {}
    if sum(1 for n in pistes if not re.search(r"\d", n.rsplit(".", 1)[0])) > 1:
        return None
    rangs = [tuple(int(x) for x in re.findall(r"\d+", n.rsplit(".", 1)[0])) for n in pistes]
    if len(set(rangs)) != len(rangs):
        return None
    largeur = max(3, len(str(len(pistes))))
    sortie: dict[str, str] = {}
    for i, n in enumerate(sorted(pistes, key=lambda n: _cle_naturelle(n.rsplit(".", 1)[0])), 1):
        nouveau = f"{i:0{largeur}d}.{n.rsplit('.', 1)[1].casefold()}"
        if nouveau != n:
            sortie[n] = nouveau
    # Un nouveau nom déjà porté par un AUTRE fichier du dossier : on ne devine pas l'ordre des renommages.
    existants = {n.casefold() for n in noms}
    if any(v.casefold() in existants for v in sortie.values()):
        return None
    return sortie
