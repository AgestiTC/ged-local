"""
Anniversaires des contacts dans l'agenda — plan mails/agenda, D5b (26/11/2026) — pur, testé.
=============================================================================================
Calculés à l'affichage depuis la copie locale des carnets (`contacts_cache.anniversaire`, BDAY de la
vCard) : rien n'est écrit dans un agenda — le téléphone les montre déjà depuis ses contacts, les
publier les doublerait. Journées entières, une par an, comme les autres journées entières (00:00 UTC,
fin exclusive le lendemain).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

SOURCE = "anniversaires"
LIBELLE = "Anniversaires"
COULEUR = "#db2777"

_COMPLET = re.compile(r"^(\d{4})-?(\d{2})-?(\d{2})")
_SANS_ANNEE = re.compile(r"^--(\d{2})-?(\d{2})")


def lire(valeur: str | None) -> tuple[int | None, int, int] | None:
    """BDAY → (année ou None, mois, jour). « 1985-04-12 », « 19850412 », « --04-12 », « --0412 ».
    Une année avant 1900 (1604 chez Apple = « année inconnue ») compte comme absente."""
    v = (valeur or "").strip()
    m = _SANS_ANNEE.match(v)
    if m:
        annee, mois, jour = None, int(m.group(1)), int(m.group(2))
    else:
        m = _COMPLET.match(v)
        if not m:
            return None
        annee, mois, jour = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if annee < 1900:
            annee = None
    try:
        date(2000, mois, jour)          # 2000 est bissextile : le 29 février passe
    except ValueError:
        return None
    return annee, mois, jour


def _jour_de(annee: int, mois: int, jour: int) -> date:
    """Le 29 février se fête le 28 les années non bissextiles."""
    try:
        return date(annee, mois, jour)
    except ValueError:
        return date(annee, 2, 28)


def occurrences(contacts, debut: datetime, fin: datetime) -> list[dict]:
    """
    `contacts` : itérable de (id, nom, BDAY). Rend les anniversaires qui touchent [debut, fin[, au format
    des événements de l'API, sans doublon (même nom, même jour : la personne est dans deux carnets).
    """
    vus: set[tuple[str, int, int]] = set()
    sortie: list[dict] = []
    for cid, nom, bday in contacts:
        lu = lire(bday)
        nom = (nom or "").strip()
        if not lu or not nom:
            continue
        naissance, mois, jour = lu
        cle = (nom.casefold(), mois, jour)
        if cle in vus:
            continue
        vus.add(cle)
        for annee in range(debut.year - 1, fin.year + 1):
            j = _jour_de(annee, mois, jour)
            a = datetime(j.year, j.month, j.day, tzinfo=timezone.utc)
            b = a + timedelta(days=1)
            if not (a < fin and b > debut):
                continue
            age = annee - naissance if naissance and annee > naissance else None
            sortie.append({
                "id": f"anniv-{cid}-{annee}", "source_id": SOURCE, "source": LIBELLE, "couleur": COULEUR,
                "titre": f"Anniversaire de {nom}" + (f" ({age} ans)" if age else ""),
                "debut": a.isoformat(), "fin": b.isoformat(), "journee": True, "recurrent": True,
                "lieu": None, "description": None, "supprimable": False,
            })
    return sorted(sortie, key=lambda e: e["debut"])
