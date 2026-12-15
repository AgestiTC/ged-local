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
