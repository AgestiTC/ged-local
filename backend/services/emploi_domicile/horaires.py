"""
Grille d'horaires d'une intervenante — validation et heures par semaine (25/11/2026)
==================================================================================
La fiche gardait « jours et horaires proposés » en texte libre. La grille dit la règle, jour par
jour, avec PLUSIEURS plages (9 h-12 h puis 14 h-18 h : une seule plage forcerait à mentir sur la
pause) ; le texte libre reste pour les exceptions.

`normaliser` refuse ce qui ne peut pas être vrai (fin avant le début, plages qui se chevauchent,
jour inconnu) au lieu de l'enregistrer : une grille fausse fausserait les heures par semaine, le
chiffre qui fonde la mensualisation d'un contrat. Fonctions PURES.
"""
from __future__ import annotations

import re

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
PLAGES_MAX = 4
_HEURE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _minutes(heure: str) -> int:
    m = _HEURE.match(heure or "")
    if not m:
        raise ValueError(f"Heure invalide : « {heure} » (attendu HH:MM, de 00:00 à 23:59).")
    return int(m.group(1)) * 60 + int(m.group(2))


def normaliser(horaires: dict | None) -> dict | None:
    """La grille validée, jours dans l'ordre, plages triées ; jour sans plage omis. Vide → None.
    `ValueError` (message en français) si elle ne peut pas être vraie."""
    if not horaires:
        return None
    if not isinstance(horaires, dict):
        raise ValueError("La grille d'horaires doit associer un jour à ses plages.")
    inconnus = [str(j) for j in horaires if j not in JOURS]
    if inconnus:
        raise ValueError(f"Jour inconnu : {', '.join(inconnus)}.")
    grille: dict[str, list[dict]] = {}
    for jour in JOURS:
        plages = horaires.get(jour) or []
        if not isinstance(plages, list):
            raise ValueError(f"{jour.capitalize()} : liste de plages attendue.")
        if len(plages) > PLAGES_MAX:
            raise ValueError(f"{jour.capitalize()} : {PLAGES_MAX} plages au plus.")
        propres = []
        for p in plages:
            if not isinstance(p, dict):
                raise ValueError(f"{jour.capitalize()} : plage illisible.")
            debut, fin = str(p.get("debut") or ""), str(p.get("fin") or "")
            if _minutes(fin) <= _minutes(debut):
                raise ValueError(f"{jour.capitalize()} : la plage {debut}–{fin} finit avant de commencer.")
            propres.append({"debut": debut, "fin": fin})
        propres.sort(key=lambda p: _minutes(p["debut"]))
        for a, b in zip(propres, propres[1:]):
            if _minutes(b["debut"]) < _minutes(a["fin"]):
                raise ValueError(f"{jour.capitalize()} : les plages {a['debut']}–{a['fin']} et "
                                 f"{b['debut']}–{b['fin']} se chevauchent.")
        if propres:
            grille[jour] = propres
    return grille or None


def heures_par_semaine(horaires: dict | None) -> float | None:
    """Total des plages de la semaine, en heures (arrondi au quart d'heure). Pas de grille → None."""
    if not horaires:
        return None
    total = sum(_minutes(p["fin"]) - _minutes(p["debut"])
                for jour in JOURS for p in (horaires.get(jour) or []))
    return round(total / 15) * 15 / 60


PLACES = {"oui": "Place disponible", "non": "Pas de place sur les prochains mois"}


def libelle_place(etat: str | None, date_iso: str | None) -> str | None:
    """« Place disponible », « Disponible à partir du 01/09/2027 »… ; non renseigné → None."""
    if etat == "a_partir_du":
        if not date_iso:
            return "Disponible à partir du [date à préciser]"
        a, m, j = date_iso.split("-")
        return f"Disponible à partir du {j}/{m}/{a}"
    return PLACES.get(etat or "")


# ─── La grille traduite en champs du contrat (25/11/2026) ──────────────────────────────
# Les heures par semaine fondent la mensualisation : recalculées de tête et recopiées, une
# erreur se propage au salaire de toute l'année. On les DÉDUIT de la grille ; le contrat reste
# corrigeable (la grille annoncée n'est pas forcément la grille négociée).

#: Champs du contrat que la grille remplit — et seulement eux.
CHAMPS_CONTRAT = ("jours", "horaires", "jours_semaine", "heures_jour", "heures_semaine")


def _heure_courte(hhmm: str) -> str:
    """« 08:30 » → « 8h30 », « 18:00 » → « 18h »."""
    h, m = hhmm.split(":")
    return f"{int(h)}h{m if m != '00' else ''}"


def _nombre(valeur: float) -> str:
    """36.0 → « 36 », 37.5 → « 37,5 » (lu par le contrat, virgule acceptée)."""
    return f"{valeur:g}".replace(".", ",")


def _plages_texte(plages: list[dict]) -> str:
    return ", ".join(f"{_heure_courte(p['debut'])} – {_heure_courte(p['fin'])}" for p in plages)


def _jours_texte(jours: list[str]) -> str:
    """« du lundi au jeudi » si consécutifs (au moins 3), sinon « lundi, mardi et jeudi »."""
    rangs = [JOURS.index(j) for j in jours]
    if len(jours) >= 3 and rangs == list(range(rangs[0], rangs[0] + len(rangs))):
        return f"du {jours[0]} au {jours[-1]}"
    return jours[0] if len(jours) == 1 else f"{', '.join(jours[:-1])} et {jours[-1]}"


def champs_contrat(horaires: dict | None) -> dict[str, str]:
    """Les champs du contrat déduits d'une grille VALIDÉE ; grille vide → {} (rien n'est écrasé).

    `heures_jour` n'est donné que si tous les jours travaillés ont la même durée ; `horaires`
    tient en une ligne si tous les jours ont les mêmes plages, sinon il est détaillé par jour."""
    if not horaires:
        return {}
    jours = [j for j in JOURS if horaires.get(j)]
    if not jours:
        return {}
    durees = {j: sum(_minutes(p["fin"]) - _minutes(p["debut"]) for p in horaires[j]) for j in jours}
    champs = {
        "jours": _jours_texte(jours),
        "jours_semaine": str(len(jours)),
        "heures_semaine": _nombre(heures_par_semaine(horaires)),
    }
    if len(set(durees.values())) == 1:
        champs["heures_jour"] = _nombre(round(durees[jours[0]] / 15) * 15 / 60)
    textes = {j: _plages_texte(horaires[j]) for j in jours}
    if len(set(textes.values())) == 1:
        champs["horaires"] = textes[jours[0]]
    else:
        champs["horaires"] = " ; ".join(f"{j} : {t}" for j, t in textes.items())
    return champs
