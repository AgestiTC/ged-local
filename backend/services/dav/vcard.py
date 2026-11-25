"""
vCard (3.0 / 4.0) — lecture et écriture minimales, sans dépendance — plan mails/agenda, D4 (25/11/2026)
=====================================================================================================
Matothèque ne gère qu'une partie d'une fiche : noms, organisation, e-mails, téléphones, adresses,
anniversaire, note. Tout le RESTE (photo, champs propres à Android ou au Synology, groupes…) doit
survivre à une modification faite ici : `modifier()` remplace seulement les propriétés gérées et
recopie les autres telles quelles. Fonctions PURES.
"""
from __future__ import annotations

import re
import uuid

GEREES = ("FN", "N", "ORG", "EMAIL", "TEL", "ADR", "BDAY", "NOTE")
LIGNE_MAX = 75


def _deplier(texte: str) -> list[str]:
    """Lignes logiques : une ligne qui commence par une espace ou une tabulation continue la précédente."""
    lignes: list[str] = []
    for brute in texte.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if brute[:1] in (" ", "\t") and lignes:
            lignes[-1] += brute[1:]
        elif brute:
            lignes.append(brute)
    return lignes


def _plier(ligne: str) -> str:
    """Coupe à 75 octets (règle vCard), sans casser un caractère multi-octets."""
    if len(ligne.encode("utf-8")) <= LIGNE_MAX:
        return ligne
    morceaux, courant = [], ""
    for car in ligne:
        limite = LIGNE_MAX if not morceaux else LIGNE_MAX - 1
        if len((courant + car).encode("utf-8")) > limite:
            morceaux.append(courant)
            courant = car
        else:
            courant += car
    morceaux.append(courant)
    return "\r\n ".join(morceaux)


def _decouper(ligne: str) -> tuple[str, dict[str, str], str]:
    """« item1.EMAIL;TYPE=work:x » → ("EMAIL", {"TYPE": "work"}, "x")."""
    tete, _, valeur = ligne.partition(":")
    parties = tete.split(";")
    nom = parties[0].split(".")[-1].upper()
    params: dict[str, str] = {}
    for p in parties[1:]:
        cle, egal, val = p.partition("=")
        if egal:
            params[cle.upper()] = val.strip('"')
        else:                      # vCard 2.1 : « TEL;CELL:… »
            params.setdefault("TYPE", cle)
    return nom, params, valeur


def _echapper(v: str) -> str:
    return v.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def _desechapper(v: str) -> str:
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) in "nN" else m.group(1), v)


def _composants(v: str) -> list[str]:
    """Composants séparés par « ; » non échappés (N, ADR, ORG)."""
    return [_desechapper(x) for x in re.split(r"(?<!\\);", v)]


def lire(texte: str) -> dict:
    """La fiche → champs gérés par Matothèque. `nom_affiche` n'est jamais vide."""
    fiche: dict = {"uid": None, "nom_affiche": "", "nom": "", "prenom": "", "organisation": "",
                   "emails": [], "telephones": [], "adresses": [], "anniversaire": None, "note": ""}
    for ligne in _deplier(texte):
        nom, _params, valeur = _decouper(ligne)
        if nom == "UID":
            fiche["uid"] = valeur.strip()
        elif nom == "FN":
            fiche["nom_affiche"] = _desechapper(valeur).strip()
        elif nom == "N":
            c = _composants(valeur) + [""] * 2
            fiche["nom"], fiche["prenom"] = c[0].strip(), c[1].strip()
        elif nom == "ORG":
            fiche["organisation"] = " ".join(x for x in _composants(valeur) if x).strip()
        elif nom == "EMAIL" and valeur.strip():
            e = valeur.strip().removeprefix("mailto:").lower()
            if e not in fiche["emails"]:
                fiche["emails"].append(e)
        elif nom == "TEL" and valeur.strip():
            t = valeur.strip().removeprefix("tel:")
            if t not in fiche["telephones"]:
                fiche["telephones"].append(t)
        elif nom == "ADR":
            c = [x.strip() for x in _composants(valeur)]
            # Boîte postale ; complément ; rue ; ville ; région ; code postal ; pays
            c += [""] * (7 - len(c))
            rue = " ".join(x for x in (c[1], c[2]) if x)
            ville = " ".join(x for x in (c[5], c[3]) if x)
            adresse = ", ".join(x for x in (rue, ville, c[6]) if x)
            if adresse:
                fiche["adresses"].append(adresse)
        elif nom == "BDAY" and valeur.strip():
            fiche["anniversaire"] = valeur.strip()[:10]
        elif nom == "NOTE":
            fiche["note"] = _desechapper(valeur).strip()
    if not fiche["nom_affiche"]:
        fiche["nom_affiche"] = (" ".join(x for x in (fiche["prenom"], fiche["nom"]) if x)
                                or fiche["organisation"] or (fiche["emails"] or fiche["telephones"] or ["(sans nom)"])[0])
    return fiche


def _lignes_gerees(champs: dict) -> list[str]:
    prenom, nom = (champs.get("prenom") or "").strip(), (champs.get("nom") or "").strip()
    organisation = (champs.get("organisation") or "").strip()
    fn = (champs.get("nom_affiche") or "").strip() or " ".join(x for x in (prenom, nom) if x) or organisation \
        or next(iter(champs.get("emails") or []), "") or "(sans nom)"
    lignes = [f"FN:{_echapper(fn)}", f"N:{_echapper(nom)};{_echapper(prenom)};;;"]
    if organisation:
        lignes.append(f"ORG:{_echapper(organisation)}")
    for e in champs.get("emails") or []:
        if e and e.strip():
            lignes.append(f"EMAIL;TYPE=INTERNET:{e.strip()}")
    for t in champs.get("telephones") or []:
        if t and t.strip():
            lignes.append(f"TEL;TYPE=VOICE:{t.strip()}")
    for a in champs.get("adresses") or []:
        if a and a.strip():
            # Adresse saisie d'un bloc : rangée dans la rue (les clients l'affichent telle quelle).
            lignes.append(f"ADR;TYPE=HOME:;;{_echapper(a.strip())};;;;")
    if champs.get("anniversaire"):
        lignes.append(f"BDAY:{str(champs['anniversaire']).strip()[:10]}")
    if (champs.get("note") or "").strip():
        lignes.append(f"NOTE:{_echapper(champs['note'].strip())}")
    return lignes


def creer(champs: dict, uid: str | None = None) -> tuple[str, str]:
    """(texte vCard 3.0, uid) d'une nouvelle fiche."""
    uid = uid or str(uuid.uuid4())
    lignes = ["BEGIN:VCARD", "VERSION:3.0", f"UID:{uid}", "PRODID:-//Matotheque//Contacts//FR",
              *_lignes_gerees(champs), "END:VCARD"]
    return "\r\n".join(_plier(x) for x in lignes) + "\r\n", uid


def modifier(texte: str, champs: dict) -> str:
    """Remplace les propriétés gérées, garde TOUT le reste (photo, champs Android, groupes…)."""
    gardees: list[str] = []
    for ligne in _deplier(texte):
        nom, _p, _v = _decouper(ligne)
        if nom in ("BEGIN", "END") or nom in GEREES:
            continue
        gardees.append(ligne)
    if not any(_decouper(x)[0] == "VERSION" for x in gardees):
        gardees.insert(0, "VERSION:3.0")
    lignes = ["BEGIN:VCARD", *gardees, *_lignes_gerees(champs), "END:VCARD"]
    return "\r\n".join(_plier(x) for x in lignes) + "\r\n"


def normaliser_telephone(t: str) -> str:
    """Pour comparer deux numéros : chiffres seuls, « +33 » / « 0033 » ramenés à « 0 »."""
    chiffres = re.sub(r"\D", "", t or "")
    if chiffres.startswith("0033"):
        chiffres = "0" + chiffres[4:]
    elif chiffres.startswith("33") and len(chiffres) == 11:
        chiffres = "0" + chiffres[2:]
    return chiffres
