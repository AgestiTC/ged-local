"""
Rangement — la musique par artiste et album (plan `docs/plan-rangement-musique.md`, 06/12/2026).

Fonctions PURES : à partir des étiquettes déjà en base (artiste, album, année lus par Tika), dire où irait
chaque DOSSIER d'album (`Artiste/Album (Année)`, ou `Compilations/Album (Année)`), et quels dossiers ne sont
que des copies identiques. Rien n'est lu sur le disque ni écrit ici (la base : `musique_plan.py`).

Choix de Thomas (06/12/2026) : les dossiers personnels (`[1- Favoris]`, `[1- Nostalgie]`…) ne sont pas
touchés (D2) ; les pistes ne sont pas renommées (D4) ; une copie va dans `_Copies musique`, jamais effacée (D3).
"""

from __future__ import annotations

import json
import posixpath
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

AUDIO = frozenset({"mp3", "flac", "m4a", "wma", "ogg", "wav", "aac", "opus", "aiff", "alac", "ape"})
#: Ce qui accompagne un album sans être un document à garder : n'empêche pas de mettre de côté un dossier de copies.
ACCOMPAGNE = frozenset({"jpg", "jpeg", "png", "gif", "bmp", "nfo", "m3u", "m3u8", "pls", "cue", "log", "txt",
                        "ini", "db", "url", "sfv", "md5", "lrc", "ds_store"})
BASE = "Musiques"
COMPILATIONS = "Compilations"
QUARANTAINE = "_Copies musique"
#: Pistes d'un même album dans un dossier mélangé en dessous desquelles on ne le sort pas.
PISTES_MIN_MELANGE = 3
ARTISTES_COMPILATION = 3
NOM_MAX = 110

_PARTAGES = frozenset({"music", "musique", "musiques"})
_DISQUE = re.compile(r"^(?:cd|disc|disk|disque)[\s._-]*(?:\d+|[ivx]{1,4})\b", re.IGNORECASE)
_DISQUE_FIN = re.compile(r"\s*[\[(\-–,:]*\s*\b(?:cd|disc|disk|disque)[\s._-]*(\d+)(?:\s*(?:/|of|sur)\s*\d+)?\s*[\])]*\s*$", re.I)
_FEAT = re.compile(r"\s*[\[(]?\s*\b(?:feat\.?|ft\.|featuring)\s.*$", re.IGNORECASE)
_DIVERS = frozenset({"various artists", "various", "varios artistas", "artistes divers", "divers", "va", "v a", "multi interpretes",
                     "compilation", "compilations"})
_VIDES = frozenset({"", "unknown", "unknown artist", "artiste inconnu", "inconnu", "unknown album", "album inconnu",
                    "untitled", "sans titre", "no artist", "no title", "n a", "none", "null", "other", "track",
                    "artist", "artiste", "album", "titre inconnu"})
_ANNEE = re.compile(r"\b(19[0-9]{2}|20[0-9]{2})\b")


@dataclass(frozen=True)
class Piste:
    chemin: str                     # relatif à l'emplacement
    taille: int = 0
    hash: str = ""
    artiste: str = ""
    artiste_album: str = ""
    album: str = ""
    annee: int | None = None
    plex: bool = False              # identité donnée par Plex (`musique_plex.completer`)

    @property
    def dossier(self) -> str:
        return posixpath.dirname(self.chemin)

    @property
    def etiquetee(self) -> bool:
        return bool(self.album and (self.artiste_album or self.artiste))


@dataclass
class Proposee:
    type: str                       # album | copie
    chemin: str                     # le dossier d'origine
    fichiers: list[str] | None      # None = tout le dossier ; sinon seulement ces fichiers
    artiste: str = ""
    album: str = ""
    annee: int | None = None
    compilation: bool = False
    source: str = "etiquettes"      # plex | etiquettes | noms | ia
    confiance: float = 1.0
    raison: str = ""
    nb_pistes: int = 0
    taille: int = 0
    disque: str = ""                # « CD 2 » : sous-dossier de l'album

    @property
    def cle(self) -> str:
        if self.fichiers is None:
            return f"{self.type}|{self.chemin}"
        detail = f"|{cle(self.artiste)}|{cle(self.album)}|{self.disque.casefold()}" if self.type == "album" else "|fichiers"
        return f"{self.type}|{self.chemin}{detail}"


@dataclass
class Analyse:
    proposees: list[Proposee] = field(default_factory=list)
    en_place: int = 0
    dossiers_en_place: list[str] = field(default_factory=list)
    personnelles: int = 0           # pistes des dossiers personnels, laissées
    vrac: int = 0                   # pistes isolées dans un dossier mélangé
    #: Dossiers sans étiquettes suffisantes : (dossier, ses pistes) — pour les noms, puis l'IA.
    a_identifier: list[tuple[str, list[Piste]]] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Textes                                                                        #
# --------------------------------------------------------------------------- #
def cle(texte: str) -> str:
    """Forme de comparaison : « The Beatles » = « Beatles », « AC/DC » = « ac dc », « Simon & Garfunkel » = « … and … »."""
    t = unicodedata.normalize("NFKD", texte or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).casefold().replace("&", " and ")
    t = re.sub(r"[^\w]+|_", " ", t).strip()
    t = re.sub(r"\bet\b", "and", t)
    return re.sub(r"^(the|les|le|la) (?=\S)", "", t) or t


def texte_etiquette(brut: object) -> str:
    """Une étiquette Tika en texte propre ; vide si absente, illisible ou sans valeur (« Unknown artist »)."""
    if isinstance(brut, str) and brut.startswith("["):
        try:
            lu = json.loads(brut)
            brut = lu if isinstance(lu, list) else brut
        except ValueError:
            pass
    if isinstance(brut, list):
        brut = next((x for x in brut if x), "")
    # U+FEFF sépare parfois plusieurs artistes : le premier compte.
    t = next((x for x in str(brut or "").split("\ufeff") if x.strip()), "")
    t = re.sub(r"[\x00-\x1f]+", " ", unicodedata.normalize("NFC", t))
    t = re.sub(r"\s+", " ", t).strip()
    k = cle(t)
    if k in _VIDES or "�" in t or "Ã" in t or re.search(r"www\.|https?:", t, re.I):
        return ""
    if re.match(r"^(artiste inconnu|unknown artist|album inconnu|unknown album|(piste|track) \d+$)", k):
        return ""
    return t[:200]


def annee_de(brut: object) -> int | None:
    m = _ANNEE.search(str(brut or ""))
    return int(m.group(1)) if m else None


def nom_dossier(texte: str) -> str:
    """Un nom de dossier permis sur le NAS : « AC/DC » → « AC-DC », pas de point final."""
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", texte or "")
    t = re.sub(r"\s+", " ", t).strip(" .-")
    return t[:NOM_MAX].rstrip(" .-")


def sans_annee(album: str) -> tuple[str, int | None]:
    """« 2007 - Echoes » → (« Echoes », 2007)."""
    m = re.match(r"^[\[(]?((?:19|20)\d{2})[\])]?\s*[-–]\s*(\S.*)$", album)
    return (m.group(2), int(m.group(1))) if m else (album, None)


def album_sans_disque(album: str) -> tuple[str, str]:
    """« Alchemy (CD 2) » → (« Alchemy », « CD 2 »)."""
    m = _DISQUE_FIN.search(album)
    if m is None or not album[:m.start()].strip(" -–([:"):
        return album, ""
    return album[:m.start()].strip(" -–([:"), f"CD {int(m.group(1))}"


def base_de(partage: str | None, sous_dossier: str | None) -> str | None:
    """Où vit la musique dans cet emplacement : `Musiques` (partage entier), `""` (emplacement déclaré sur
    `Musiques`), None si ce n'est pas un emplacement de musique."""
    if (partage or "").casefold() not in _PARTAGES:
        return None
    sous = (sous_dossier or "").strip("/")
    if not sous:
        return BASE
    return "" if sous.casefold() == BASE.casefold() else None


def sous(chemin: str, base: str) -> bool:
    return not base or chemin == base or chemin.startswith(base + "/")


def joindre(*morceaux: str) -> str:
    return "/".join(m for m in morceaux if m)


def personnel(chemin: str, base: str) -> bool:
    """D2 : dans un dossier personnel (`[1- Favoris]`…), ou mis de côté (`_…`). `[3- A ranger]` n'en est pas un."""
    relatif = chemin[len(base):].strip("/") if base else chemin
    premier = relatif.split("/", 1)[0]
    if premier.startswith(("[", "_", "#", "@")):
        return "a ranger" not in cle(premier)
    return False


def destination(base: str, artiste: str, album: str, annee: int | None, compilation: bool, disque: str = "") -> str:
    """`Musiques/Pink Floyd/The Wall (1979)` ; vide si le nom ne donne pas un dossier."""
    a, t = nom_dossier(COMPILATIONS if compilation else artiste), nom_dossier(album)
    if not a or not t:
        return ""
    if annee and str(annee) not in t and not re.search(r"(?:19|20)[0-9]{2}$", t):
        t = f"{t} ({annee})"
    return joindre(base, a, t, nom_dossier(disque))


# --------------------------------------------------------------------------- #
# Albums                                                                        #
# --------------------------------------------------------------------------- #
def _majorite(valeurs: Iterable[str]) -> tuple[str, int]:
    """(l'orthographe la plus fréquente de la valeur la plus fréquente, combien de fois la valeur)."""
    groupes: dict[str, Counter] = defaultdict(Counter)
    for v in valeurs:
        if v:
            groupes[cle(v)][v] += 1
    if not groupes:
        return "", 0
    _, c = max(groupes.items(), key=lambda g: (sum(g[1].values()), g[0]))
    return max(c.items(), key=lambda x: (x[1], x[0]))[0], sum(c.values())


def _sans_invite(artiste: str) -> str:
    a = _FEAT.sub("", artiste).strip() or artiste
    moities = a.split("/")   # « Acdc/Acdc » : la même étiquette écrite deux fois
    return moities[0] if len(moities) == 2 and cle(moities[0]) == cle(moities[1]) else a


def _identite(pistes: list[Piste]) -> tuple[str, str, int | None, bool]:
    """(artiste, album, année, compilation) d'un groupe de pistes du MÊME album."""
    album, annee_titre = sans_annee(_majorite(album_sans_disque(p.album)[0] for p in pistes)[0])
    annees = Counter(p.annee for p in pistes if p.annee)
    annee = annee_titre or (max(annees.items(), key=lambda x: (x[1], -x[0]))[0] if annees else None)
    de_album, n_album = _majorite(p.artiste_album for p in pistes)
    artistes = {cle(_sans_invite(p.artiste)) for p in pistes if p.artiste}
    if cle(de_album) in _DIVERS:
        return "", album, annee, True
    if de_album and n_album * 2 > len(pistes):
        return de_album, album, annee, False
    if len(artistes) > ARTISTES_COMPILATION or any(cle(p.artiste) in _DIVERS for p in pistes):
        # « Electric Callboy, Invité » : le premier nommé compte, s'il revient sur plus de la moitié du disque.
        dominant, n = _majorite(re.split(r"\s*[;,]\s*", _sans_invite(p.artiste))[0] for p in pistes)
        divers = cle(dominant) in _DIVERS or n * 2 <= len(pistes)
        return ("", album, annee, True) if divers else (dominant, album, annee, False)
    return _majorite(_sans_invite(p.artiste) for p in pistes)[0], album, annee, False


def est_divers(artiste: str) -> bool:
    """« Various Artists » : une compilation."""
    return cle(artiste) in _DIVERS


def unite_de(dossier: str, base: str) -> str:
    """Le dossier d'album d'une piste : le parent quand elle est dans « CD1 », « Disc 2 »…"""
    parent = posixpath.dirname(dossier)
    if _DISQUE.match(posixpath.basename(dossier)) and parent and parent != base:
        return parent
    return dossier


def _proposee(dossier: str, fichiers: list[str] | None, pistes: list[Piste], identite, disque: str = "") -> Proposee:
    artiste, album, annee, compilation = identite
    etiquetees = sum(1 for p in pistes if p.etiquetee)
    de_plex = sum(1 for p in pistes if p.plex)
    if de_plex * 2 > len(pistes):
        return Proposee("album", dossier, fichiers, artiste, album, annee, compilation, "plex",
                        round(de_plex / len(pistes), 2), f"{de_plex} piste(s) reconnue(s) par Plex sur {len(pistes)}",
                        len(pistes), sum(p.taille for p in pistes), disque)
    return Proposee("album", dossier, fichiers, artiste, album, annee, compilation, "etiquettes",
                    round(etiquetees / max(1, len(pistes)), 2), f"{etiquetees} piste(s) étiquetée(s) sur {len(pistes)}",
                    len(pistes), sum(p.taille for p in pistes), disque)


def _analyser_dossier(a: Analyse, dossier: str, pistes: list[Piste], entier: bool, base: str) -> None:
    """Un dossier d'album : d'un seul album (il part entier), mélangé (ses gros groupes), ou sans étiquettes."""
    etiquetees = [p for p in pistes if p.etiquetee]
    if len(etiquetees) * 2 < len(pistes) and dossier != base:
        if entier:
            a.a_identifier.append((dossier, pistes))
        else:
            a.vrac += len(pistes)   # des albums sont rangés dessous : ce dossier ne peut pas partir entier
        return
    album, n = _majorite(album_sans_disque(p.album)[0] for p in etiquetees)
    if dossier != base and n * 10 >= len(etiquetees) * 6 and album:
        du = [p for p in etiquetees if cle(album_sans_disque(p.album)[0]) == cle(album)]
        disque = ""
        if not any(_DISQUE.match(posixpath.basename(p.dossier)) for p in pistes):
            disques = {album_sans_disque(p.album)[1] for p in du}
            disque = disques.pop() if len(disques) == 1 else ""
        directs = [p for p in pistes if p.dossier == dossier]
        if entier:
            a.proposees.append(_proposee(dossier, None, pistes, _identite(du), disque))
        elif directs:
            a.proposees.append(_proposee(dossier, sorted(posixpath.basename(p.chemin) for p in directs), directs,
                                         _identite(du), disque))
        return
    groupes: dict[tuple[str, str], list[Piste]] = defaultdict(list)
    for p in etiquetees:
        groupes[(p.dossier, cle(p.album))].append(p)
    pris = 0
    for (lieu, _), g in sorted(groupes.items()):
        if len(g) < PISTES_MIN_MELANGE:
            continue
        pris += len(g)
        a.proposees.append(_proposee(lieu, sorted(posixpath.basename(p.chemin) for p in g), g, _identite(g),
                                     album_sans_disque(g[0].album)[1]))
    a.vrac += len(pistes) - pris


def unifier_artistes(proposees: list[Proposee], dossiers_existants: Iterable[str]) -> None:
    """Une seule orthographe par artiste : celle d'un dossier déjà là, sinon la plus fréquente (en pistes)."""
    existants = {cle(d): d for d in dossiers_existants}
    votes: dict[str, Counter] = defaultdict(Counter)
    for p in proposees:
        if p.type == "album" and p.artiste:
            votes[cle(p.artiste)][p.artiste] += max(1, p.nb_pistes)
    for p in proposees:
        if p.type == "album" and p.artiste:
            k = cle(p.artiste)
            p.artiste = existants.get(k) or max(votes[k].items(), key=lambda x: (x[1], x[0]))[0]


def separer_exemplaires(proposees: list[Proposee], base: str, dossiers: Iterable[str]) -> None:
    """Deux dossiers du MÊME album (deux encodages…) ne se mélangent pas : le plus gros garde le nom, l'autre
    devient « Album (version 2) ». Vaut aussi quand le premier est déjà rangé."""
    occupes = {d.casefold() for d in dossiers}
    pris: set[str] = set()
    for p in sorted((p for p in proposees if p.type == "album" and p.fichiers is None), key=lambda p: (-p.taille, p.chemin)):
        album, ici = p.album, p.chemin.casefold()
        for n in range(1, 10):
            p.album = album if n == 1 else f"{album} (version {n})"
            dest = destination(base, p.artiste, p.album, p.annee, p.compilation, p.disque).casefold()
            if dest == ici or (dest not in pris and dest not in occupes):
                pris.add(dest)
                break


def _deja_en_place(p: Proposee, base: str) -> bool:
    dest = destination(base, p.artiste, p.album, p.annee, p.compilation, p.disque)
    ici = p.chemin.casefold()
    return bool(dest) and ici == dest.casefold()


def analyser(pistes: list[Piste], base: str, dossiers_existants: Iterable[str] = (),
             a_part: Iterable[str] = ()) -> Analyse:
    """Les albums à proposer. `dossiers_existants` : dossiers de 1er niveau de la base ; `a_part` : dossiers
    ou fichiers déjà proposés comme copies (laissés à cette proposition-là)."""
    a = Analyse()
    ecartes = set(a_part)
    groupes: dict[str, list[Piste]] = defaultdict(list)
    for p in pistes:
        if not sous(p.chemin, base) or _dans(p.chemin, ecartes):
            continue
        if personnel(p.chemin, base):
            a.personnelles += 1
            continue
        groupes[unite_de(p.dossier, base)].append(p)
    # Un dossier ne part ENTIER que si aucun autre dossier d'album n'est rangé dedans.
    ancetres: set[str] = set()
    for d in groupes:
        parent = posixpath.dirname(d)
        while parent:
            ancetres.add(parent)
            parent = posixpath.dirname(parent)
    for dossier, ps in sorted(groupes.items()):
        _analyser_dossier(a, dossier, ps, dossier not in ancetres and dossier != base, base)
    unifier_artistes(a.proposees, dossiers_existants)
    separer_exemplaires(a.proposees, base, groupes)
    gardees = []
    for p in a.proposees:
        if _deja_en_place(p, base):
            a.en_place += 1
            a.dossiers_en_place.append(p.chemin)
        elif destination(base, p.artiste, p.album, p.annee, p.compilation, p.disque):
            gardees.append(p)
        else:
            a.vrac += p.nb_pistes
    a.proposees = gardees
    return a


def _dans(chemin: str, ecartes: set[str]) -> bool:
    while chemin:
        if chemin in ecartes:
            return True
        chemin = posixpath.dirname(chemin)
    return False


# --------------------------------------------------------------------------- #
# Le reste : d'après le nom du dossier, puis l'IA                               #
# --------------------------------------------------------------------------- #
_PROPRE = re.compile(r"[\[{(][^\])}]*(?:kbps|flac|mp3|bit|khz|web|www|songfox|rip)[^\])}]*[\])}]", re.I)
_QUALITE = re.compile(r"\s*-?\s*\b(?:VBR\s?\d*|CBR\s?\d*|\d{3}\s?kbps)\b", re.I)
_INTEGRALE = re.compile(r"\s*[-–]?\s*(?:discograph\w*|l[’']int[ée]grale|int[ée]grale|(?:19|20)\d{2}\s*-\s*(?:19|20)\d{2}).*$", re.I)
_GENRE = re.compile(r"^\d{1,2}\.\s")


def identite_du_nom(dossier: str, base: str) -> tuple[str, str, int | None] | None:
    """(artiste, album, année) lus dans le nom : « TOTO - The Best Of », « Blues/Dan Patlansky/2016 - Introvertigo ».
    None si le nom ne suit aucune de ces deux formes sûres."""
    nom = re.sub(r"\s+", " ", _QUALITE.sub("", _PROPRE.sub("", posixpath.basename(dossier)))).strip()
    parent_chemin = posixpath.dirname(dossier)
    parent = posixpath.basename(parent_chemin)
    annee = annee_de(nom)
    m = re.match(r"^(?:19|20)\d{2}\s*-\s*(\S.*)$", nom)
    if m:
        if not parent or parent_chemin == base or _GENRE.match(parent) or parent.startswith("[") or sans_annee(parent)[1]:
            return None
        artiste, album = _INTEGRALE.sub("", parent).strip(), m.group(1).strip()
        if " - " in album:                         # « 1977 - Andy Gibb - Flowing Rivers »
            artiste, album = (x.strip() for x in album.split(" - ", 1))
        return (artiste, album, annee) if artiste and album else None
    m = re.match(r"^(\S.*?)\s+-\s+(\S.*)$", nom)
    if not m or re.match(r"^\d+$", m.group(1)):
        return None
    album = re.sub(r"\s*[-(\[]*\s*(?:19|20)\d{2}\s*[-)\]]*\s*$", "", m.group(2)).strip(" -")
    album = re.sub(r"^(?:19|20)\d{2}\s*-\s*", "", album).strip()
    return (m.group(1).strip(), album, annee) if album else None


def proposee_d_identite(dossier: str, pistes: list[Piste], artiste: str, album: str, annee: int | None, source: str,
                        confiance: float, raison: str, compilation: bool = False) -> Proposee:
    return Proposee("album", dossier, None, artiste, album, annee, compilation, source, confiance, raison,
                    len(pistes), sum(p.taille for p in pistes))


def lire_reponse_ia(reponse: dict, nb: int) -> dict[int, dict]:
    """La réponse de l'IA, VÉRIFIÉE : numéro existant → {artiste, album, annee, compilation, confiance, raison}."""
    sortie: dict[int, dict] = {}
    for brut in (reponse or {}).get("dossiers") or []:
        if not isinstance(brut, dict):
            continue
        try:
            i = int(brut.get("numero"))
            confiance = max(0.0, min(1.0, float(brut.get("confiance") or 0)))
        except (TypeError, ValueError):
            continue
        artiste, album = texte_etiquette(brut.get("artiste")), texte_etiquette(brut.get("album"))
        compilation = brut.get("compilation") is True or cle(artiste) in _DIVERS
        if not 1 <= i <= nb or i in sortie or not album or not (artiste or compilation):
            continue
        sortie[i] = {"artiste": "" if compilation else artiste, "album": album, "annee": annee_de(brut.get("annee")),
                     "compilation": compilation, "confiance": confiance,
                     "raison": str(brut.get("raison") or "")[:300] or "proposé par l'IA"}
    return sortie


# --------------------------------------------------------------------------- #
# Copies identiques                                                             #
# --------------------------------------------------------------------------- #
def copies(pistes: list[Piste], inventaire: dict[str, int], base: str | None, references: set[str]) -> list[Proposee]:
    """Les copies à mettre de côté, par dossier ENTIER quand tout ce qu'il contient est une copie (pochettes
    admises), sinon fichier par fichier — sauf à l'intérieur de `Musiques`, où l'on ne casse jamais un album.

    `inventaire` : chemin → taille de TOUS les fichiers vus au dernier scan (une piste absente ou changée n'est
    pas une copie). `base` None : emplacement hors musique, tout ce qui est aussi dans la musique est une copie
    (`references` : empreintes présentes dans `Musiques`)."""
    sures = [p for p in pistes if p.hash and inventaire.get(p.chemin) == p.taille
             and p.chemin.split("/", 1)[0] != QUARANTAINE]
    if base is None:
        candidates = {p.chemin: p for p in sures if p.hash in references}
    else:
        candidates = _copies_de_la_musique(sures, base)
    if not candidates:
        return []
    pourries: set[str] = set()       # dossiers contenant autre chose que des copies
    for chemin in inventaire:
        ext = chemin.rsplit(".", 1)[-1].casefold() if "." in posixpath.basename(chemin) else ""
        if chemin in candidates or ext in ACCOMPAGNE:
            continue
        d = posixpath.dirname(chemin)
        while d and d not in pourries:
            pourries.add(d)
            d = posixpath.dirname(d)
    if base:
        pourries.add(base)
    lots: dict[str, list[Piste]] = defaultdict(list)
    seuls: dict[str, list[Piste]] = defaultdict(list)
    for chemin, p in candidates.items():
        haut, d = "", posixpath.dirname(chemin)
        while d and d not in pourries:
            haut, d = d, posixpath.dirname(d)
        if haut:
            lots[haut].append(p)
        elif base is None or not sous(chemin, base) or posixpath.dirname(chemin) == base:
            seuls[posixpath.dirname(chemin)].append(p)
    sortie = [_copie(d, None, ps) for d, ps in lots.items()]
    sortie += [_copie(d, sorted(posixpath.basename(p.chemin) for p in ps), ps) for d, ps in seuls.items()]
    return sorted(sortie, key=lambda c: -c.taille)


def _copie(dossier: str, fichiers: list[str] | None, pistes: list[Piste]) -> Proposee:
    return Proposee("copie", dossier, fichiers, raison="identiques à des pistes gardées dans « Musiques »",
                    nb_pistes=len(pistes), taille=sum(p.taille for p in pistes))


def _copies_de_la_musique(sures: list[Piste], base: str) -> dict[str, Piste]:
    """Dans le partage musique : pour chaque contenu, UN exemplaire gardé — dans `Musiques` d'abord, dans un
    dossier personnel ensuite (jamais touché), puis dans le dossier le plus fourni. Les autres sont des copies."""
    par_hash: dict[str, list[Piste]] = defaultdict(list)
    fourni = Counter(p.dossier for p in sures)
    for p in sures:
        par_hash[p.hash].append(p)
    candidates: dict[str, Piste] = {}
    for groupe in par_hash.values():
        if len(groupe) < 2 or not any(sous(p.chemin, base) for p in groupe):
            continue
        garde = min(groupe, key=lambda p: (not sous(p.chemin, base), not personnel(p.chemin, base),
                                           p.dossier == base, -fourni[p.dossier], p.dossier, p.chemin))
        for p in groupe:
            hors_portee = sous(p.chemin, base) and personnel(p.chemin, base)
            if p.chemin != garde.chemin and not hors_portee and _musical(p.chemin, base):
                candidates[p.chemin] = p
    return candidates


def _musical(chemin: str, base: str) -> bool:
    """Tout le partage musique, sauf les livres audio (hors du plan) et ce qui est déjà mis de côté."""
    return sous(chemin, base) or cle(chemin.split("/", 1)[0]) not in ("livres audio", "livre audio", "audiobooks")
