"""
Rangement — regrouper les sagas de films (plan `docs/plan-sagas-films.md`, étape 1, 28/11/2026).

Fonctions PURES : à partir des collections Plex (`plex.bibliotheques_films`), dire quelles sagas
proposer dans chaque rubrique du périmètre (D3 : Films et Dessins Animes), sous quel nom court (D1), un
dossier par rubrique pour une saga mixte (D2). Rien n'est écrit ici ; l'IA (étape 2) complète la nuit.

Un « membre » est l'élément de 1er niveau de la rubrique qui contient le film : le dossier du film
(`Films/Dune (2021)`) ou le fichier posé seul (`Films/Dune.2021.mkv`). Un film déjà rangé dans le dossier
de sa saga (`Films/Dune/Dune (2021)`) est « rangé » : compté, jamais reproposé.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from services.rangement.plex import BibliothequeFilms, relatif

#: D3 — rubriques où l'on cherche des sagas (comparaison sans casse ni accents).
RUBRIQUES_SAGAS = frozenset({"films", "dessins animes"})

# « Dune Collection », « Collection Dune », « James Bond - Saga », « La saga Harry Potter », « Saga : Alien »
_MOTS = r"(?:la\s+saga|la\s+collection|collection|saga)"
_DEBUT = re.compile(rf"^\s*{_MOTS}\s*[-:–]?\s*", re.IGNORECASE)
_FIN = re.compile(rf"\s*[-:–]?\s*{_MOTS}\s*$", re.IGNORECASE)


def cle(texte: str) -> str:
    """Forme de comparaison : sans accents, sans casse, espaces réduits (« Astérix » = « asterix »)."""
    t = unicodedata.normalize("NFD", texte)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().casefold()


def nom_court(collection: str) -> str:
    """D1 — le nom du dossier : la collection sans « Collection » ni « Saga » (« Dune Collection » → « Dune »).
    Caractères interdits dans un nom de dossier Windows/SMB remplacés (« : » → « - »)."""
    nom = _FIN.sub("", _DEBUT.sub("", collection)).strip(" -:–")
    nom = re.sub(r'[<>:"/\\|?*]', "-", nom or collection).strip(" .")
    return re.sub(r"\s+", " ", nom)


@dataclass
class Membre:
    chemin: str           # relatif à l'emplacement : `Films/Dune (2021)`
    titre: str
    annee: int | None
    range: bool = False   # déjà dans le dossier de la saga


@dataclass
class SagaProposee:
    rubrique: str
    nom: str
    collection: str               # le nom d'origine dans Plex
    source: str = "plex"
    membres: list[Membre] = field(default_factory=list)

    @property
    def cle(self) -> str:
        return f"{cle(self.rubrique)}/{cle(self.nom)}"

    @property
    def a_ranger(self) -> list[Membre]:
        return [m for m in self.membres if not m.range]


def _membre(rel: str, nom_saga: str, titre: str, annee: int | None) -> Membre | None:
    """Le membre d'un fichier Plex (`rel` = chemin relatif à l'emplacement, `Films/…`)."""
    parts = rel.split("/")
    if len(parts) < 2:
        return None
    if len(parts) >= 3 and cle(parts[1]) == cle(nom_saga):
        # Déjà dans le dossier de la saga : le film est `Films/Dune/<dossier ou fichier du film>`.
        return Membre("/".join(parts[:3]), titre, annee, range=True)
    return Membre("/".join(parts[:2]), titre, annee)


def sagas_plex(bibliotheques: list[BibliothequeFilms], rubriques: dict[str, str]) -> list[SagaProposee]:
    """Les sagas à proposer d'après les collections Plex.

    `rubriques` : nœuds de 1er niveau du plan, nom en minuscules → nom réel ; seuls ceux du périmètre D3
    sont retenus. Une saga = (rubrique, nom court) : une saga mixte donne un dossier par rubrique (D2).
    Écartées : moins de 2 films, ou tous déjà rangés. Un film de plusieurs collections (« Marvel » et
    « Avengers ») figure dans chacune : l'acceptation (étape 3) tranche."""
    dans_portee = {k: v for k, v in rubriques.items() if cle(v) in RUBRIQUES_SAGAS}
    if not dans_portee:
        return []
    sagas: dict[tuple[str, str], SagaProposee] = {}
    for b in bibliotheques:
        for f in b.films:
            if not f.collections:
                continue
            rel = relatif(f.fichier, b.dossiers, dans_portee)
            if rel is None:
                continue
            rubrique = rel.split("/", 1)[0]
            for collection in f.collections:
                nom = nom_court(collection)
                m = _membre(rel, nom, f.titre, f.annee)
                if m is None:
                    continue
                s = sagas.setdefault((cle(rubrique), cle(nom)), SagaProposee(rubrique, nom, collection))
                if all(x.chemin != m.chemin for x in s.membres):   # plusieurs fichiers d'un même film
                    s.membres.append(m)
    sortie = [s for s in sagas.values() if len(s.membres) >= 2 and s.a_ranger]
    for s in sortie:
        s.membres.sort(key=lambda m: (m.annee or 9999, cle(m.titre)))
    return sorted(sortie, key=lambda s: (cle(s.rubrique), cle(s.nom)))
