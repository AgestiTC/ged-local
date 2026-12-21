"""
Qui parle dans une transcription PLAUD. Fonctions PURES.

OpenPlaud et Voxtral écrivent une étiquette en tête de chaque prise de parole : « [Participant 2] Bonjour. ». La
transcription est gardée TELLE QUELLE ; les noms donnés à l'écran (`{étiquette: nom}`) s'appliquent à l'affichage, dans le
document de la GED et dans le PDF. On peut donc toujours corriger un nom, ou revenir en arrière.
"""

from __future__ import annotations

import re

NOM_MAX, ETIQUETTE_MAX, PASSAGE_MAX = 80, 200, 900
_ETIQUETTE = re.compile(r"^\[([^\[\]\n]{1,%d})\][ \t]*" % ETIQUETTE_MAX)


def _etiquette(ligne: str) -> tuple[str | None, str]:
    """(étiquette, reste). « [00:12] » ou « [...] » n'est pas quelqu'un : il faut une lettre."""
    m = _ETIQUETTE.match(ligne)
    if m is None or not any(c.isalpha() for c in m[1]) or not m[1].strip():
        return None, ligne
    return m[1].strip(), ligne[m.end():]


def lister(texte: str | None) -> list[dict]:
    """`[{cle, prises}]` : les étiquettes de la transcription, dans l'ordre d'apparition."""
    vues: dict[str, int] = {}
    for ligne in (texte or "").split("\n"):
        cle, _ = _etiquette(ligne)
        if cle:
            vues[cle] = vues.get(cle, 0) + 1
    return [{"cle": c, "prises": n} for c, n in vues.items()]


def valider(noms: dict[str, str], texte: str | None) -> dict[str, str]:
    """Les noms à garder ; vide = l'étiquette d'origine. Lève `ValueError` (message à montrer)."""
    connues = {x["cle"] for x in lister(texte)}
    gardes: dict[str, str] = {}
    for cle, brut in noms.items():
        if cle not in connues:
            raise ValueError("La transcription a changé : recharge la fiche avant de renommer.")
        nom = " ".join(brut.split())
        if len(nom) > NOM_MAX:
            raise ValueError(f"Nom trop long ({NOM_MAX} caractères au plus).")
        if any(c in "[]<>" or not c.isprintable() for c in nom):
            raise ValueError("Un nom ne peut pas contenir de crochets.")
        if nom and nom != cle:
            gardes[cle] = nom
    return gardes


def nommer(texte: str, noms: dict[str, str]) -> str:
    """La transcription avec les noms choisis : seules les étiquettes de tête de ligne changent."""
    if not noms:
        return texte
    rendu = []
    for ligne in texte.split("\n"):
        cle, reste = _etiquette(ligne)
        rendu.append(f"[{noms[cle]}] {reste}" if cle in noms else ligne)
    return "\n".join(rendu)


def nommer_prose(texte: str, noms: dict[str, str]) -> str:
    """Un résumé cite « Participant 1 » : jamais « Participant 10 », et en UN passage (un nom donné n'est pas renommé)."""
    if not noms or not texte:
        return texte
    motif = "|".join(re.escape(c) for c in sorted(noms, key=len, reverse=True))
    return re.sub(rf"(?<!\w)(?:{motif})(?!\w)", lambda m: noms[m[0]], texte)


def couper(texte: str) -> list[str]:
    """Une prise de parole de dix minutes, coupée aux fins de phrase pour se lire et se citer."""
    rendu, courant = [], ""
    for phrase in re.split(r"(?<=[.!?…])\s+", texte.strip()):
        while len(phrase) > PASSAGE_MAX:   # sans ponctuation : aux espaces, sinon net
            fin = phrase.rfind(" ", 1, PASSAGE_MAX) if " " in phrase[1:PASSAGE_MAX] else PASSAGE_MAX
            if courant:
                rendu.append(courant)
                courant = ""
            rendu.append(phrase[:fin])
            phrase = phrase[fin:].lstrip()
        if courant and len(courant) + len(phrase) > PASSAGE_MAX:
            rendu.append(courant)
            courant = ""
        courant = f"{courant} {phrase}".strip()
    return rendu + ([courant] if courant else [])


def passages(texte: str | None) -> list[dict]:
    """`[{cle, texte}]`, numérotés par leur rang (dès 1). La synthèse cite ces numéros : même texte, mêmes numéros."""
    rendu: list[dict] = []
    courante: str | None = None
    for ligne in (texte or "").split("\n"):
        cle, reste = _etiquette(ligne)
        courante = cle or courante   # une ligne sans étiquette continue la prise de parole
        rendu += [{"cle": courante, "texte": m} for m in couper(reste)]
    return rendu
