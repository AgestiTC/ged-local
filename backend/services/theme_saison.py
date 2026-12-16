"""
Thèmes des saisons et des fêtes — côté serveur (plan docs/plan-navbar-themes-saisons.md)
=======================================================================================
- Liste des thèmes : la même que l'écran (frontend/src/themes/palettes.js) ; un test vérifie qu'elles
  ne divergent pas.
- Préférences d'apparence d'une personne (étape 6) : validées ici, rangées dans `apparence_utilisateur`.
- Le défaut de la maison (étape 6) : fixé par l'administrateur, gardé dans `runtime_config`
  (`apparence_defaut`).
"""
from __future__ import annotations

import json
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, field_validator

THEMES: tuple[str, ...] = (
    "neutre", "nouvel-an", "epiphanie", "chandeleur", "mardi-gras",
    "paques", "ete", "rentree", "halloween", "noel",
)
THEME_PAR_DEFAUT = "neutre"


class BorneFixe(BaseModel):
    type: Literal["fixe"]
    mois: int = Field(ge=1, le=12)
    jour: int = Field(ge=1, le=31)


class BornePaques(BaseModel):
    type: Literal["paques"]
    decalage: int = Field(ge=-120, le=120)


Borne = Annotated[Union[BorneFixe, BornePaques], Field(discriminator="type")]


class Plage(BaseModel):
    debut: Borne
    fin: Borne


class PreferencesApparence(BaseModel):
    """Ce qu'une personne choisit dans Système › Apparence. Mêmes champs que le store de l'écran."""
    disposition: Literal["haut", "lateral"] = "haut"
    mode: Literal["calendrier", "fixe"] = "calendrier"
    theme_fixe: str = THEME_PAR_DEFAUT
    plages: dict[str, Plage] = Field(default_factory=dict)
    frise: bool = True
    animations: bool = False
    scenes: bool = True   # scènes animées dans la barre (T2 bis)

    @field_validator("theme_fixe")
    @classmethod
    def _theme_connu(cls, v: str) -> str:
        if v not in THEMES:
            raise ValueError(f"thème inconnu : {v}")
        return v

    @field_validator("plages")
    @classmethod
    def _plages_connues(cls, v: dict[str, Plage]) -> dict[str, Plage]:
        inconnus = set(v) - (set(THEMES) - {THEME_PAR_DEFAUT})
        if inconnus:
            raise ValueError(f"plages inconnues : {', '.join(sorted(inconnus))}")
        return v


def defaut_maison(brut: str | None) -> dict:
    """Le défaut fixé par l'administrateur ; une valeur abîmée retombe sur le défaut de l'appli."""
    try:
        return PreferencesApparence.model_validate(json.loads(brut or "{}")).model_dump()
    except (ValueError, TypeError):
        return PreferencesApparence().model_dump()


# ─── Calendrier des fêtes (étape 7) ─────────────────────────────────────────────────────────
# Même calendrier que l'écran (frontend/src/themes/calendrier.ts, PLAGES_PAR_DEFAUT) : un test
# compare les deux. Une borne est ("fixe", mois, jour) ou ("paques", décalage en jours).
PLAGES_CALENDRIER: dict[str, tuple[tuple, tuple]] = {
    "nouvel-an": (("fixe", 12, 31), ("fixe", 1, 2)),
    "epiphanie": (("fixe", 1, 3), ("fixe", 1, 10)),
    "chandeleur": (("fixe", 2, 1), ("fixe", 2, 3)),
    "mardi-gras": (("paques", -52), ("paques", -47)),
    "paques": (("paques", -7), ("paques", 1)),
    "ete": (("fixe", 6, 21), ("fixe", 8, 20)),
    "rentree": (("fixe", 8, 21), ("fixe", 9, 15)),
    "halloween": (("fixe", 10, 24), ("fixe", 11, 1)),
    "noel": (("fixe", 12, 1), ("fixe", 12, 30)),
}

#: Ce que chaque thème évoque, donné à l'IA pour choisir (et rien d'autre : aucune donnée personnelle).
DESCRIPTIONS: dict[str, str] = {
    "neutre": "bleu habituel, aucune fête",
    "nouvel-an": "Jour de l'an, nuit et or, confettis",
    "epiphanie": "Épiphanie, galette des rois, couronnes",
    "chandeleur": "Chandeleur, crêpes",
    "mardi-gras": "Mardi gras, carnaval, masques",
    "paques": "Pâques, œufs et cloches, printemps",
    "ete": "été, vacances, soleil et vagues",
    "rentree": "rentrée des classes, cartables et crayons",
    "halloween": "Halloween, citrouilles et chauves-souris",
    "noel": "Noël, sapin et guirlandes",
}


def paques(annee: int):
    """Dimanche de Pâques : le calcul déjà vérifié des congés de naissance (dates 2024-2035 testées)."""
    from services.conges.regles import _paques
    return _paques(annee)


def _date_borne(borne: tuple, annee: int):
    from datetime import date, timedelta
    if borne[0] == "paques":
        return paques(annee) + timedelta(days=borne[1])
    return date(annee, borne[1], borne[2])


def _bornes_autour(theme: str, jour) -> tuple | None:
    """(début, fin) de la plage du thème qui contient `jour`, ou None. Gère la plage à cheval sur l'an."""
    debut, fin = PLAGES_CALENDRIER[theme]
    for annee in (jour.year - 1, jour.year):
        d, f = _date_borne(debut, annee), _date_borne(fin, annee)
        if f < d:                                   # 31 déc. → 2 janv. : la fin est l'année suivante
            f = _date_borne(fin, annee + 1)
        if d <= jour <= f:
            return d, f
    return None


def theme_du_calendrier(jour) -> str:
    """Thème du jour d'après le calendrier ; en cas de chevauchement, la plage la plus courte gagne."""
    trouves = []
    for theme in PLAGES_CALENDRIER:
        bornes = _bornes_autour(theme, jour)
        if bornes:
            trouves.append(((bornes[1] - bornes[0]).days, theme))
    return min(trouves)[1] if trouves else THEME_PAR_DEFAUT


#: Fenêtre des thèmes proposés à l'IA autour du jour : une fête qui approche ou vient de finir.
AVANT_J, APRES_J = 3, 7


def candidats(jour) -> list[str]:
    """Les seuls thèmes que l'IA peut choisir pour `jour` : celui du calendrier et les fêtes à moins de
    `APRES_J` jours devant ou `AVANT_J` derrière. Jamais Halloween en décembre. Le neutre n'est proposé
    qu'en dehors de toute fête : l'IA ne peut pas éteindre Noël, seulement trancher entre deux fêtes
    voisines ou annoncer celle qui arrive. Un seul candidat = rien à demander à l'IA."""
    from datetime import timedelta
    du_jour = theme_du_calendrier(jour)
    proches = {du_jour}
    for n in range(-AVANT_J, APRES_J + 1):
        j = jour + timedelta(days=n)
        proches.update(t for t in PLAGES_CALENDRIER if _bornes_autour(t, j))
    if du_jour != THEME_PAR_DEFAUT:
        proches.discard(THEME_PAR_DEFAUT)
    return [t for t in THEMES if t in proches]
