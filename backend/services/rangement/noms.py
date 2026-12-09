"""
Noms de « release » (Rangement) — une seule liste d'étiquettes techniques, et le titre lisible d'un nom.

Plan `docs/plan-renommage-noms-parlants.md`, étape 1 (09/12/2026). Avant : deux listes divergentes
(`series._MARQUEURS`, `nommage._ETIQUETTES`), aucune ne connaissait `FullBlu-Ray`, `DTS-HD`, `TrueHD`…
Les deux modules lisent désormais celle-ci.

`Zootopie.2016.MULTI.TRUEFRENCH.FullBlu-Ray.x264.DTS-HD` → (« Zootopie », 2016).
`22.11.63`, `1917`, `Blade Runner 2049` restent eux-mêmes. Fonctions PURES.
"""

from __future__ import annotations

import re
from datetime import date

#: Les étiquettes d'un nom de release, en minuscules et sans ponctuation. Un mot qui peut aussi être un
#: mot de titre (« full », « ma », « hd », « extended », « fr ») n'y est PAS : « Full Metal Jacket » doit
#: rester entier. Les mots composés (« Blu-Ray », « DTS-HD », « H.264 ») sont reconnus par paire.
ETIQUETTES = frozenset({
    # langue
    "multi", "french", "truefrench", "vff", "vfq", "vfi", "vf", "vf2", "vostfr", "vost", "subfrench",
    # source
    "web", "webrip", "webdl", "hdtv", "bluray", "fullbluray", "bdrip", "brrip", "bdremux", "dvdrip", "hdrip",
    "remux", "hdlight", "mhd", "dvdr", "custom", "iso",
    # image
    "x264", "x265", "h264", "h265", "hevc", "avc", "xvid", "divx", "hdr", "hdr10", "10bit", "uhd", "4k",
    # son
    "aac", "ac3", "eac3", "dts", "dtshd", "truehd", "atmos", "dd5", "ddp5", "dd51", "ddp51",
    # intégrales et éditions de release
    "integrale", "integral", "complete", "repack", "proper", "unrated", "remastered",
})
_DEFINITION = re.compile(r"^\d{3,4}[pi]$", re.IGNORECASE)
_MOT = re.compile(r"[^ ._\-\[\](){}]+")
_ANNEE = re.compile(r"^(?:19|20)\d{2}$")
ANNEE_MIN = 1900


def _seul(mot: str) -> bool:
    return mot.casefold() in ETIQUETTES or bool(_DEFINITION.match(mot))


def _marqueur(mots: list[str], i: int) -> bool:
    """Le mot `i` est-il une étiquette, seul ou collé au suivant (« Blu » + « Ray », « DTS » + « HD ») ?"""
    if _seul(mots[i]):
        return True
    return i + 1 < len(mots) and (mots[i] + mots[i + 1]).casefold() in ETIQUETTES


def est_etiquette(mot: str) -> bool:
    """Un mot seul (pour `series.nom_propre_serie`)."""
    return _seul(mot)


def a_des_etiquettes(nom: str) -> bool:
    """Le nom porte-t-il au moins une étiquette technique (statistiques de `nommage.py`) ?
    Un nom d'UN seul mot n'est jamais visé : « Web.mp3 », « Complete.flac » sont des titres."""
    mots = [m.group() for m in _MOT.finditer(nom)]
    return len(mots) > 1 and any(_marqueur(mots, i) for i in range(len(mots)))


def premiere_etiquette(nom: str) -> int | None:
    """Position (en caractères) de la première étiquette du nom ; None s'il n'en porte aucune."""
    trouves = list(_MOT.finditer(nom))
    mots = [m.group() for m in trouves]
    return next((trouves[i].start() for i in range(len(mots)) if _marqueur(mots, i)), None)


def nettoyer(brut: str) -> str:
    """« Young.Sherlock » → « Young Sherlock ». Un point ENTRE DEUX CHIFFRES est gardé (« 22.11.63 »)."""
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", brut)
    t = t.replace("_", " ")
    return re.sub(r"\s+", " ", t).strip(" -")


def annee_plausible(texte: str, aujourd_hui: date | None = None) -> int | None:
    if not _ANNEE.match(texte):
        return None
    n = int(texte)
    return n if ANNEE_MIN <= n <= (aujourd_hui or date.today()).year + 1 else None


def titre_parlant(nom: str, aujourd_hui: date | None = None) -> tuple[str, int | None] | None:
    """(titre, année) lisibles d'un nom SANS son extension ; None s'il ne reste pas de titre.

    - le titre s'arrête à la première étiquette (« MULTI », « 1080p »…) ;
    - l'année est le dernier nombre plausible AVANT cette étiquette, jamais le premier mot (« 1917 ») ;
      sans étiquette, seulement en dernier mot (« Zootopie.2016 ») ;
    - une année impossible reste dans le titre (« Blade Runner 2049 »)."""
    trouves = list(_MOT.finditer(nom))
    mots = [m.group() for m in trouves]
    if not mots:
        return None
    coupe = next((i for i in range(len(mots)) if _marqueur(mots, i)), None)
    if coupe == 0:
        return None
    fin = len(mots) if coupe is None else coupe
    fin_titre = len(nom) if coupe is None else trouves[coupe].start()
    annee = None
    candidats = range(fin - 1, 0, -1) if coupe is not None else ([fin - 1] if fin > 1 else [])
    for j in candidats:
        a = annee_plausible(mots[j], aujourd_hui)
        if a is not None:
            annee, fin_titre = a, trouves[j].start()
            break
    titre = nettoyer(nom[:fin_titre].rstrip(" ._-[({"))
    if not titre:
        return None
    return titre, annee


def nom_permis(texte: str) -> str:
    """Un nom permis sur le NAS : « Star Wars: Episode IV » → « Star Wars - Episode IV »."""
    t = re.sub(r"\s*:\s*", " - ", texte or "")
    t = re.sub(r'[<>"/\\|?*\x00-\x1f]', "-", t)
    return re.sub(r"\s+", " ", t).strip(" .-")


def nom_film(titre: str, annee: int | None, avec_annee: bool = True) -> str:
    """`Titre (Année)` — le format de Plex ; `Titre` seul si l'année n'est pas voulue ou pas connue."""
    t = nom_permis(titre)
    return f"{t} ({annee})" if t and annee and avec_annee else t
