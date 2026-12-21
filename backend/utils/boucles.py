"""
Reconnaître un texte « en boucle » : un modèle de transcription qui s'emballe répète le même passage jusqu'à la
fin du morceau. Constaté le 21/12/2026 sur une réunion de 81 min : plus de la moitié du texte, enregistrée telle quelle.
"""
from __future__ import annotations

import re

# Longueur du passage répété (en mots), nombre de répétitions À LA SUITE, et longueur totale à partir desquels ce
# n'est plus de la parole : « non, non, non… » ou un refrain restent loin en dessous.
PASSAGE_MAX = 40
REPETITIONS_MIN = 10
MOTS_MIN = 60

_MOT = re.compile(r"\w+")
# « ... ... ... » : la même panne, sans un seul mot.
_PONCTUATION = re.compile(r"(?:[^\w\s]\s*){%d}" % (3 * MOTS_MIN))


def en_boucle(texte: str | None) -> bool:
    """Un même passage de 1 à `PASSAGE_MAX` mots se répète-t-il sans interruption ? Casse et ponctuation ignorées ;
    une longue suite de ponctuation seule compte aussi."""
    if _PONCTUATION.search(texte or ""):
        return True
    mots = _MOT.findall((texte or "").lower())
    for pas in range(1, PASSAGE_MAX + 1):
        seuil = max(MOTS_MIN, pas * REPETITIONS_MIN) - pas   # mots égaux à celui d'avant : le premier passage n'en est pas
        suite = 0
        for avant, mot in zip(mots, mots[pas:]):
            suite = suite + 1 if mot == avant else 0
            if suite >= seuil:
                return True
    return False
