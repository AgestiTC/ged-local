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
