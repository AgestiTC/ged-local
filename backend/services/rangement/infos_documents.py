"""
Date, lieu et évènement : les règles (plan docs/plan-metadonnees-en-masse.md, étape 1, 21/12/2026).

Fonctions PURES : ce que disent l'en-tête d'une photo, le nom d'un fichier et ses dossiers, ce qu'on en croit,
et quand une nouvelle valeur a le droit d'en remplacer une autre. Ni base, ni NAS, ni IA.

- La date de prise de vue est posée d'office (décision D2) si rien ne la contredit ; le reste se propose.
- La date du FICHIER ne sert pas : une copie la change.
- Un doute ne se tranche pas en silence : « à vérifier », avec la raison.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime

from services.rangement.noms_documents import dates_du_texte

ANNEE_MIN = 1900
#: Avant, il n'y avait pas d'EXIF : une horloge d'appareil jamais réglée.
ANNEE_EXIF_MIN = 1990


@dataclass(frozen=True)
class Valeur:
    valeur: date | str
    source: str                    # main | exif | nom | dossier | gps | voisines | texte
    etat: str                      # posee | proposee | a_verifier | refusee
    precision: str | None = None   # dates : jour | mois | annee
    note: str | None = None


@dataclass(frozen=True)
class DateLue:
    jour: date
    precision: str


# --------------------------------------------------------------------------- #
# Lire une date                                                                #
# --------------------------------------------------------------------------- #
_A = r"(?P<a>(?:19|20)\d{2})"
_FIN = r"(?!\d)(?![xX]\d)"          # « 1920x1080 » est une taille d'image
#: De la plus précise à la moins précise ; le même séparateur partout (« 2019-07-14 », « 20190714 »).
_AMJ = re.compile(rf"(?<!\d){_A}(?P<s>[-_. ]?)(?P<m>\d{{2}})(?P=s)(?P<j>\d{{2}}){_FIN}")
_JMA = re.compile(rf"(?<!\d)(?P<j>\d{{2}})(?P<s>[-_. ]?)(?P<m>\d{{2}})(?P=s){_A}{_FIN}")
_AM = re.compile(rf"(?<!\d){_A}[-_. ]?(?P<m>\d{{2}}){_FIN}")
_ANNEE = re.compile(rf"(?<!\d)(?<!\d[xX]){_A}{_FIN}")
_SAISON = re.compile(rf"(?<!\d){_A}[-_/](?P<f>\d{{2}})(?!\d)")
_EXIF = re.compile(r"^\s*(\d{4})[:-](\d{2})[:-](\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?")


def lire_exif(brut: object) -> datetime | None:
    """« 2019:07:14 12:30:00 » (EXIF) ou « 2019-07-14T12:30:00 » (Tika), à l'heure de l'appareil."""
    m = _EXIF.match(str(brut[0] if isinstance(brut, list) and brut else brut or ""))
    if not m:
        return None
    try:
        return datetime(*(int(x or 0) for x in m.groups()))
    except ValueError:             # « 0000:00:00 00:00:00 »
        return None


#: Une vieille photo de famille scannée : plus loin que ce qu'on croit d'un nom de fichier.
ANNEE_SAISIE_MIN = 1800


def lire_date_saisie(texte: str, maintenant: datetime) -> DateLue:
    """« 2019 », « 2019-07 » ou « 2019-07-14 », saisi par une personne. ValueError, avec la raison, sinon."""
    m = re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", texte.strip())
    try:
        jour = date(int(m[1]), int(m[2] or 1), int(m[3] or 1)) if m else None
    except ValueError:
        jour = None
    if jour is None:
        raise ValueError("Date illisible : écris 2019, 2019-07 ou 2019-07-14.")
    if jour > maintenant.date():
        raise ValueError("Cette date est dans le futur.")
    if jour.year < ANNEE_SAISIE_MIN:
        raise ValueError(f"Année trop ancienne : {ANNEE_SAISIE_MIN} au plus tôt.")
    return DateLue(jour, "jour" if m[3] else "mois" if m[2] else "annee")


def _jour(m: re.Match, maintenant: datetime) -> date | None:
    try:
        d = date(int(m["a"]), int(m["m"]), int(m["j"]))
    except ValueError:
        return None
    return d if ANNEE_MIN <= d.year and d <= maintenant.date() else None


def date_du_nom(nom: str, maintenant: datetime) -> date | None:
    """Le jour écrit dans un nom de fichier (`IMG_20190714_123000.jpg`). Deux jours différents : aucun."""
    jours = {d for m in _AMJ.finditer(nom) if (d := _jour(m, maintenant))}
    return jours.pop() if len(jours) == 1 else None


def _dates_du_dossier(nom: str, maintenant: datetime) -> tuple[list[DateLue], str]:
    """Les dates d'un nom de dossier, et ce qu'il en reste sans elles."""
    trouvees: list[DateLue] = []

    def prendre(motif: re.Pattern, lire, reste: str) -> str:
        def une(m: re.Match) -> str:
            lue = lire(m)
            if lue is None:
                return m[0]
            trouvees.append(lue)
            return "\x00"
        return motif.sub(une, reste)

    def jour(m):
        d = _jour(m, maintenant)
        return DateLue(d, "jour") if d else None

    def mois(m):
        if not 1 <= int(m["m"]) <= 12:
            return None
        d = date(int(m["a"]), int(m["m"]), 1)
        return DateLue(d, "mois") if d <= maintenant.date() else None

    def annee(m):
        return DateLue(date(int(m["a"]), 1, 1), "annee") if int(m["a"]) <= maintenant.year else None

    def saison(m):
        """« 2018-19 » : à cheval sur deux ans."""
        a, f = int(m["a"]), int(m["f"])
        if f <= 12 or f != (a + 1) % 100:
            return None
        trouvees.append(DateLue(date(a + 1, 1, 1), "annee"))
        return DateLue(date(a, 1, 1), "annee")

    reste = nom
    for motif, lire in ((_AMJ, jour), (_JMA, jour), (_SAISON, saison), (_AM, mois), (_ANNEE, annee)):
        reste = prendre(motif, lire, reste)
    return trouvees, reste


def dossiers(chemin: str) -> list[str]:
    """Les dossiers d'un fichier, du plus proche au plus lointain, sans la machine, le partage ni la personne
    (`smb://nas/homes/Tom/Photos/a.jpg` → `["Photos"]`)."""
    p = chemin.replace("\\", "/")
    if "://" in p:
        parties = [x for x in p.split("://", 1)[1].split("/") if x][1:-1]
        parties = parties[2:] if parties[:1] == ["homes"] else parties[1:]
    else:
        parties = [x for x in p.split("/") if x][:-1]
    return parties[::-1]


def date_du_dossier(chemin: str, maintenant: datetime) -> DateLue | None:
    """La date du dossier daté le plus proche, à la précision que ses dates ont en commun.
    À cheval sur deux années (« 2018-2019 ») : aucune, sans remonter plus haut."""
    for nom in dossiers(chemin):
        lues, _ = _dates_du_dossier(nom, maintenant)
        if not lues:
            continue
        if len({d.jour.year for d in lues}) > 1:
            return None
        if len(set(lues)) == 1:
            return lues[0]
        if all(d.precision != "annee" for d in lues) and len({d.jour.month for d in lues}) == 1:
            return DateLue(lues[0].jour.replace(day=1), "mois")
        return DateLue(date(lues[0].jour.year, 1, 1), "annee")
    return None


# --------------------------------------------------------------------------- #
# L'évènement                                                                  #
# --------------------------------------------------------------------------- #
#: Des mots qui ne disent pas de quel évènement il s'agit (sans accents, en minuscules).
_GENERIQUES = frozenset({
    "photo", "photos", "image", "images", "img", "dcim", "camera", "cameras", "appareil", "pellicule", "galerie",
    "video", "videos", "iphone", "ipad", "android", "samsung", "huawei", "xiaomi", "canon", "nikon", "sony", "apple",
    "telephone", "portable", "mobile", "whatsapp", "messenger", "facebook", "instagram", "snapchat", "screenshots",
    "captures", "ecran", "capture", "download", "downloads", "telechargements", "telechargement", "documents", "import",
    "imports", "export", "exports", "sauvegarde", "sauvegardes", "backup", "backups", "sync", "divers", "trier", "tri",
    "nouveau", "nouvelle", "dossier", "sans", "titre", "copie", "copies", "originaux", "original", "jpg", "jpeg", "heic",
    "raw", "png", "annee", "annees", "mois", "jour", "album", "albums", "photostream", "media", "medias", "sent", "private",
    "janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre",
    "de", "du", "des", "le", "la", "les", "et", "a", "au", "aux", "en",
})
_MOT = re.compile(r"[^\W\d_]+")
_BORDS = " -_.,;:+&"


def _sans_accents(texte: str) -> str:
    return unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()


def evenement_du_dossier(chemin: str, maintenant: datetime) -> str | None:
    """« 2019-07 Bretagne/DCIM » → « Bretagne ». Seulement dans un dossier daté, ou rangé sous un dossier daté :
    ailleurs, un nom de dossier est un classement (« Icônes »), pas un évènement."""
    candidat = None
    for nom in dossiers(chemin):
        lues, reste = _dates_du_dossier(nom, maintenant)
        if candidat is None:
            sans_vides = re.sub(r"\(\s*\)|\[\s*\]", " ", reste.replace("\x00", " ").replace("_", " "))   # « Noël (2019) »
            propre = " ".join(sans_vides.split()).strip(_BORDS)
            mots = [_sans_accents(m) for m in _MOT.findall(propre)]
            if any(len(m) >= 3 and m not in _GENERIQUES for m in mots):
                candidat = propre
        if lues:
            return candidat
    return None


# --------------------------------------------------------------------------- #
# Décider                                                                      #
# --------------------------------------------------------------------------- #
def doute_exif(prise: datetime, maintenant: datetime) -> str | None:
    """Pourquoi la date de l'appareil n'est pas crédible, ou None."""
    if prise.year < ANNEE_EXIF_MIN:
        return f"l'appareil dit {prise.year} : horloge jamais réglée ?"
    if prise.date() > maintenant.date():
        return "l'appareil donne une date future"
    if (prise.month, prise.day, prise.hour, prise.minute) == (1, 1, 0, 0):
        return "1er janvier à minuit : horloge remise à zéro ?"
    return None


def _contredit(prise: datetime, dossier: DateLue | None) -> bool:
    """L'année du dossier contredit-elle l'appareil ? Janvier suivant reste permis (« Noël 2019 »)."""
    if dossier is None or prise.year == dossier.jour.year:
        return False
    return (prise.year, prise.month) != (dossier.jour.year + 1, 1)


def decider_date(prise: datetime | None, nom: str, chemin: str, maintenant: datetime) -> Valeur | None:
    """La date retenue pour un fichier : prise de vue, sinon son nom, sinon son dossier. None = inconnue."""
    du_nom, du_dossier = date_du_nom(nom, maintenant), date_du_dossier(chemin, maintenant)
    note = None
    if prise is not None:
        note = doute_exif(prise, maintenant)
        if note is None and not _contredit(prise, du_dossier):
            return Valeur(prise.date(), "exif", "posee", "jour")
        if note is None:
            # Une photo rangée ailleurs, un scan récent d'une vieille photo : seule une personne peut le dire.
            note = f"l'appareil dit {prise.year}, le dossier {du_dossier.jour.year}"
            if du_nom is None or du_nom.year != du_dossier.jour.year:
                return Valeur(prise.date(), "exif", "a_verifier", "jour", note)
    if du_nom is not None:
        return Valeur(du_nom, "nom", "proposee", "jour", note)
    if du_dossier is not None:
        return Valeur(du_dossier.jour, "dossier", "proposee", du_dossier.precision, note)
    if prise is not None:
        return Valeur(prise.date(), "exif", "a_verifier", "jour", note)
    return None


#: « né le 12/03/1985 » date une personne, pas le document.
_NAISSANCE = re.compile(r"(?:\bn[ée]e?(?:\(e\))?\s+le\b|naissance)[^\d\n]{0,40}\d{1,2}[^\n]{0,20}?\d{4}", re.IGNORECASE)


def date_du_texte(texte: str | None, maintenant: datetime) -> DateLue | None:
    """La date que porte le début d'un document : un seul jour écrit, sinon ce que toutes ses dates ont en commun
    (le mois, l'année). Des années différentes, ou des dates futures (échéances) : on ne choisit pas."""
    jours, mois = dates_du_texte(_NAISSANCE.sub(" ", texte or ""))
    jours = {d for d in jours if d.year >= ANNEE_MIN and d <= maintenant.date()}
    mois = {(a, m) for a, m in mois if a >= ANNEE_MIN and (a, m) <= (maintenant.year, maintenant.month)}
    if len({a for a, _ in mois}) != 1:
        return None
    if len(jours) == 1 and len(mois) == 1:
        return DateLue(next(iter(jours)), "jour")
    a, m = min(mois)
    return DateLue(date(a, m, 1), "mois") if len(mois) == 1 else DateLue(date(a, 1, 1), "annee")


def decider_date_document(texte: str | None, nom: str, chemin: str, maintenant: datetime) -> Valeur | None:
    """La date d'un document : son nom, sinon son texte, sinon son dossier. Toujours proposée."""
    if du_nom := date_du_nom(nom, maintenant):
        return Valeur(du_nom, "nom", "proposee", "jour")
    if lue := date_du_texte(texte, maintenant):
        return Valeur(lue.jour, "texte", "proposee", lue.precision)
    if du_dossier := date_du_dossier(chemin, maintenant):
        return Valeur(du_dossier.jour, "dossier", "proposee", du_dossier.precision)
    return None


def decider_evenement(chemin: str, maintenant: datetime) -> Valeur | None:
    nom = evenement_du_dossier(chemin, maintenant)
    return Valeur(nom, "dossier", "proposee") if nom else None


def peut_retirer(actuelle: Valeur | None) -> bool:
    """Plus rien n'appuie cette valeur (fichier déplacé) : seule une proposition jamais décidée s'efface."""
    return actuelle is not None and actuelle.source != "main" and actuelle.etat in ("proposee", "a_verifier")


def peut_ecrire(actuelle: Valeur | None, nouvelle: Valeur, *, remplacer: bool = False,
                remplacer_main: bool = False) -> bool:
    """La nouvelle valeur peut-elle prendre la place de l'actuelle ?

    À la main : elle remplit ce qui n'est pas posé ; sur une valeur posée il faut `remplacer`, et
    `remplacer_main` en plus si elle avait été saisie. Par calcul : jamais sur une saisie ni sur une valeur
    validée (sauf la même source, relue) ; une proposition refusée ne revient que si elle a changé."""
    if actuelle is None:
        return True
    if nouvelle.source == "main":
        if actuelle.etat != "posee":
            return True
        return remplacer and (remplacer_main or actuelle.source != "main")
    if actuelle.source == "main":
        return False
    if actuelle.etat == "posee":
        return nouvelle.etat == "posee" and nouvelle.source == actuelle.source
    if actuelle.etat == "refusee":
        return (nouvelle.valeur, nouvelle.precision) != (actuelle.valeur, actuelle.precision)
    return True
