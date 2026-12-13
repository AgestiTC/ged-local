"""
Noms de documents (Rangement) — `SCAN_0001.pdf` devient `2026-11-12_EDF_facture-electricite.pdf`.

Plan `docs/plan-noms-documents.md` (13/12/2026). Fonctions PURES : quel nom ne dit rien, ce qu'on croit de
la réponse de l'IA, et le nom écrit selon la convention. Le calcul est dans `noms_documents_plan.py`.

- **Seuls les noms qui ne disent rien sont visés** (`nom_vague`) : numéro de scanner, horodatage, code,
  « document (3) », ou un type seul (« facture.pdf »). Un nom choisi par une personne n'est jamais touché.
- **L'IA n'est pas crue sur parole** : la date doit être écrite dans le texte (sinon le mois, s'il y est),
  l'émetteur aussi. Ce qui n'y est pas est retiré du nom.
- **Une seule convention** avec les scans (`scan_proposition.nom_propose`) : `AAAA-MM-JJ_Emetteur_objet`.
"""

from __future__ import annotations

import posixpath
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timezone

from services.rangement.noms import nom_permis

#: Les documents visés. Ni photos, ni fichiers texte (du code, des journaux).
EXTENSIONS = frozenset({"pdf", "doc", "docx", "odt", "rtf", "xls", "xlsx", "ods", "ppt", "pptx", "odp", "tif", "tiff"})
FORMATS = ("scan", "lisible")
LONGUEUR_MAX = 100
CONFIANCE_MIN = 0.5

# Mots qui ne disent rien d'un document, seuls ou entre eux (sans accents, en minuscules).
_VIDES = frozenset({
    # appareils et logiciels
    "scan", "scanned", "scanner", "scans", "numerisation", "numerise", "epson", "brother", "canon", "xerox", "ricoh",
    "img", "image", "images", "dsc", "dscn", "pict", "photo", "capture", "ecran", "screenshot", "camscanner", "adobe",
    "microsoft", "word", "excel", "whatsapp", "print", "printed", "impression", "imprimer",
    # noms par défaut
    "document", "documents", "doc", "docs", "fichier", "file", "files", "page", "pages", "sans", "titre", "untitled",
    "unnamed", "nouveau", "nouvelle", "new", "copie", "copy", "pdf", "docx", "xlsx", "tmp", "temp", "output", "export",
    "download", "telechargement", "telecharge", "piece", "pieces", "jointe", "jointes", "attachment", "noname", "classeur",
    "presentation", "version", "final", "finale", "signe", "signed", "original",
    # un type seul, sans dire de qui ni de quoi
    "facture", "factures", "invoice", "receipt", "recu", "releve", "devis", "courrier", "lettre", "attestation", "contrat",
    # mots de liaison
    "des", "les", "une", "par", "pour", "the", "and",
})
_MOT = re.compile(r"[^\W_]+")
_DATE_PROPRE = re.compile(r"^(?:19|20)\d{2}(?:[-_. ]\d{2}){0,2}$")
_HEXA = re.compile(r"^[0-9a-f]{8,}$")


def sans_accents(texte: str) -> str:
    return unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()


def nom_vague(tige: str) -> bool:
    """Le nom (sans extension) ne dit-il rien du document ? Une date propre (« 2024-11 ») et un petit numéro
    (« 01 », un chapitre) sont un classement voulu : pas vagues."""
    t = sans_accents(tige).strip()
    if not t or _DATE_PROPRE.match(t) or (t.isdigit() and len(t) <= 3):
        return not t
    for mot in _MOT.findall(t):
        if any(c.isdigit() for c in mot):
            # « scan0001 », « 20241112 », un code « a3f9c2d1 » : on ne garde que les vrais mots collés.
            if _HEXA.match(mot) or len(mot) >= 16:
                continue
            morceaux = [m for m in re.split(r"\d+", mot) if len(m) >= 3]
        else:
            morceaux = [mot] if len(mot) >= 3 else []
        if any(m not in _VIDES for m in morceaux):
            return False
    return True


def vise(nom: str) -> bool:
    """Un fichier à renommer : un document, au nom vague, ni caché ni temporaire (`~$…` d'Office)."""
    tige, ext = posixpath.splitext(nom)
    return ext.lower().lstrip(".") in EXTENSIONS and nom[0] not in ".~@#" and nom_vague(tige)


# --------------------------------------------------------------------------- #
# Les dates écrites dans un texte                                              #
# --------------------------------------------------------------------------- #
_MOIS = {m: i for i, noms in enumerate((
    ("janvier", "janv", "january", "jan"), ("fevrier", "fevr", "fev", "february", "feb"), ("mars", "march", "mar"),
    ("avril", "avr", "april", "apr"), ("mai", "may"), ("juin", "june", "jun"), ("juillet", "juil", "july", "jul"),
    ("aout", "august", "aug"), ("septembre", "september", "sept", "sep"), ("octobre", "october", "oct"),
    ("novembre", "november", "nov"), ("decembre", "december", "dec")), 1) for m in noms}
_M = "|".join(sorted(_MOIS, key=len, reverse=True))
_ISO = re.compile(r"(?<!\d)((?:19|20)\d{2})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
_JMA = re.compile(r"(?<!\d)(\d{1,2})\s?[-/.]\s?(\d{1,2})\s?[-/.]\s?((?:19|20)\d{2}|\d{2})(?!\d)")
_LETTRES = re.compile(rf"(?<!\d)(\d{{1,2}})(?:er|st|nd|rd|th)?\s+({_M})\.?,?\s+((?:19|20)\d{{2}})(?!\d)")
_ANGLAIS = re.compile(rf"\b({_M})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+((?:19|20)\d{{2}})(?!\d)")
_MOIS_ANNEE = re.compile(rf"\b({_M})\.?\s+((?:19|20)\d{{2}})(?!\d)")
_MOIS_CHIFFRES = re.compile(r"(?<![\d/.-])(\d{1,2})[/-]((?:19|20)\d{2})(?!\d)")


def dates_du_texte(texte: str) -> tuple[set[date], set[tuple[int, int]]]:
    """Les jours, et les mois (année, mois), écrits dans un texte — à la française, ISO ou en toutes lettres."""
    t = sans_accents(texte)
    jours: set[date] = set()

    def ajouter(a: int, m: int, j: int) -> None:
        a += 2000 if a < 70 else 1900 if a < 100 else 0
        try:
            jours.add(date(a, m, j))
        except ValueError:
            pass

    for m in _ISO.finditer(t):
        ajouter(int(m[1]), int(m[2]), int(m[3]))
    for m in _JMA.finditer(t):
        ajouter(int(m[3]), int(m[2]), int(m[1]))
    for m in _LETTRES.finditer(t):
        ajouter(int(m[3]), _MOIS[m[2]], int(m[1]))
    for m in _ANGLAIS.finditer(t):
        ajouter(int(m[3]), _MOIS[m[1]], int(m[2]))
    mois = {(d.year, d.month) for d in jours} | {(int(m[2]), _MOIS[m[1]]) for m in _MOIS_ANNEE.finditer(t)}
    mois |= {(int(m[2]), int(m[1])) for m in _MOIS_CHIFFRES.finditer(t) if 1 <= int(m[1]) <= 12}
    return jours, mois


# --------------------------------------------------------------------------- #
# La réponse de l'IA, vérifiée                                                 #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Reconnu:
    date: str | None       # « 2026-11-12 », ou « 2026-11 » si seul le mois est écrit
    emetteur: str | None
    objet: str | None
    confiance: float
    ecartes: tuple[str, ...] = ()   # ce que l'IA a dit et que le texte ne confirme pas


def _ecrit_dans(nom: str, texte: str) -> bool:
    """Les mots du nom (3 lettres et plus, sinon le nom entier) sont-ils tous dans le texte ?"""
    dans = set(_MOT.findall(sans_accents(texte)))
    tous = _MOT.findall(sans_accents(nom))
    mots = [m for m in tous if len(m) >= 3] or tous
    return bool(mots) and all(m in dans for m in mots)


def lire_reponse(brut: dict | None, texte: str, *, maintenant: datetime | None = None) -> Reconnu:
    """Ce qu'on garde de la réponse de l'IA, confrontée au texte du document."""
    from services.scan_proposition import _texte, lire_confiance, lire_date   # même lecture prudente que les scans

    brut = brut if isinstance(brut, dict) else {}
    maintenant = maintenant or datetime.now(timezone.utc)
    ecartes: list[str] = []
    quand = None
    lue = lire_date(brut.get("date"), maintenant=maintenant)
    if lue is not None:
        jours, mois = dates_du_texte(texte)
        if lue.date() in jours:
            quand = lue.strftime("%Y-%m-%d")
        elif (lue.year, lue.month) in mois:
            # Le jour dit n'est pas écrit. Un seul jour de ce mois l'est : c'est lui (« le 3 mars », relu « 1er »).
            du_mois = [j for j in jours if (j.year, j.month) == (lue.year, lue.month)]
            quand = du_mois[0].isoformat() if len(du_mois) == 1 else lue.strftime("%Y-%m")
        else:
            ecartes.append("date")
    emetteur = _texte(brut.get("emetteur"), 40)
    emetteur = re.sub(r"^(?:M|Mr|Mme|Mlle|Monsieur|Madame)\.?\s+", "", emetteur) if emetteur else None
    if emetteur and not _ecrit_dans(emetteur, texte):
        emetteur = None
        ecartes.append("émetteur")
    objet = _texte(brut.get("objet"), 60)
    if objet and objet.isupper() and " " in objet:
        objet = objet.capitalize()   # « BULLETIN DE PAIE »
    if objet and (nom_vague(objet) and not emetteur):
        objet = None   # « document » sans émetteur n'apprend rien de plus que « SCAN_0001 »
    return Reconnu(quand, emetteur, objet, lire_confiance(brut.get("confiance")), tuple(ecartes))


def nom_voulu(r: Reconnu, nom_actuel: str, fmt: str = "scan") -> str | None:
    """Le nom écrit selon la convention, avec l'extension d'origine ; None si on n'en sait pas assez
    (pas d'objet, confiance basse, ou ni date ni émetteur confirmés avec une confiance moyenne)."""
    if not r.objet or r.confiance < CONFIANCE_MIN:
        return None
    if not r.date and not r.emetteur and r.confiance < 0.8:
        return None
    ext = posixpath.splitext(nom_actuel)[1]
    parties = [r.date, r.emetteur, r.objet]
    if fmt == "lisible":
        tige = nom_permis(" - ".join(p.replace(" - ", " ").strip() for p in parties if p))[:LONGUEUR_MAX].strip(" .-")
        return tige + ext.lower() if len(tige) >= 3 else None
    from services.scan_proposition import nom_propose
    objet = r.objet[:1].lower() + r.objet[1:] if not r.objet[:2].isupper() else r.objet
    objet = re.sub(r"\b[dl]['’]", "", objet, flags=re.IGNORECASE)   # « compte rendu d'analyses » → « …-analyses »
    morceaux = [re.sub(r"[^A-Za-z0-9-]+", "-", unicodedata.normalize("NFKD", p.replace("'", "-").replace("’", "-"))
                       .encode("ascii", "ignore").decode()).strip("-") for p in (r.date, r.emetteur, objet) if p]
    nom = nom_propose("_".join(m for m in morceaux if m), nom_actuel)
    return posixpath.splitext(nom)[0] + ext.lower() if nom else None


def nom_corrige(saisi: str, nom_actuel: str) -> str:
    """Un nom tapé à la main : permis sur le NAS, extension d'origine imposée. Lève ValueError s'il est vide."""
    ext = posixpath.splitext(nom_actuel)[1]
    t = (saisi or "").strip()
    if t.casefold().endswith(ext.casefold()) and ext:
        t = t[:-len(ext)]
    t = nom_permis(t)
    if len(t) > 150:
        raise ValueError("Nom trop long (150 caractères au plus).")
    if not t or t.startswith(("@", "#", "~")):
        raise ValueError("Nom vide ou réservé au NAS.")
    return t + ext


def nom_libre(nom: str, pris: set[str]) -> str:
    """`nom`, ou `nom_2`, `nom_3`… si un voisin le porte déjà (casse ignorée, comme le NAS)."""
    tige, ext = posixpath.splitext(nom)
    n, essai = 2, nom
    while essai.casefold() in pris:
        essai = f"{tige}_{n}{ext}"
        n += 1
    return essai
