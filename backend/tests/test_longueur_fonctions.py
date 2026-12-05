"""Plafonds de taille avec cliquet (plan cohérence-structure, étape 14, lot 0).

- 800 lignes par fichier, 150 lignes par fonction, sur routers/, services/ (récursif), database.py et
  migrations/ ; hors `services/prompts.py` et `services/dossier_seed.py` (données, pas de logique).
- `TOLERES_FICHIERS` / `TOLERES_FONCTIONS` : l'existant qui dépasse encore, avec sa taille ACTUELLE.
  Le cliquet ne tourne que dans un sens : échec si un toléré GROSSIT, ou s'il repasse sous le plafond
  sans avoir été retiré de la liste. On met la liste à jour à la fin de chaque lot de découpage.
"""
import ast
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
MAX_FICHIER = 800
MAX_FONCTION = 150
EXCLUS = {"services/prompts.py", "services/dossier_seed.py"}

# nom de fichier -> nombre de lignes actuel
TOLERES_FICHIERS: dict[str, int] = {
    "database.py": 839,
    "routers/documents.py": 1181,
    "routers/dossiers.py": 1223,
    "routers/emploi_domicile_visites.py": 805,
    "routers/inventaire.py": 908,
    "routers/system.py": 1485,
    "services/extraction.py": 1257,
    "services/grille_analyse.py": 943,
    "services/job_handlers.py": 891,
    "services/job_worker.py": 1536,
    "services/ollama_service.py": 1094,
}

# "fichier::fonction" -> nombre de lignes actuel
TOLERES_FONCTIONS: dict[str, int] = {
    "database.py::init_db": 494,
    "routers/system.py::test_service": 165,
    "services/diagnostic_ia.py::analyser": 159,
    "services/emploi_domicile/contrat.py::generer": 253,
    "services/extraction.py::_enrich_sans_usage": 154,
    "services/extraction.py::process_file": 240,
}


def _fichiers() -> list[Path]:
    trouves: list[Path] = []
    for d in ("routers", "services", "migrations"):
        trouves += sorted((RACINE / d).rglob("*.py"))
    trouves.append(RACINE / "database.py")
    return [f for f in trouves if f.exists() and f.relative_to(RACINE).as_posix() not in EXCLUS]


def mesurer() -> tuple[dict[str, int], dict[str, int]]:
    """(fichiers > plafond, fonctions > plafond) — avec leur taille."""
    gros_fichiers: dict[str, int] = {}
    grosses_fonctions: dict[str, int] = {}
    for f in _fichiers():
        rel = f.relative_to(RACINE).as_posix()
        texte = f.read_text(encoding="utf-8")
        nb = len(texte.splitlines())
        if nb > MAX_FICHIER:
            gros_fichiers[rel] = nb
        for n in ast.walk(ast.parse(texte)):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                taille = (n.end_lineno or n.lineno) - n.lineno + 1
                if taille > MAX_FONCTION:
                    cle = f"{rel}::{n.name}"
                    grosses_fonctions[cle] = max(taille, grosses_fonctions.get(cle, 0))
    return gros_fichiers, grosses_fonctions


def _verifier(reel: dict[str, int], tolere: dict[str, int], unite: str) -> None:
    nouveaux = {k: v for k, v in reel.items() if k not in tolere}
    assert not nouveaux, f"{unite} au-dessus du plafond et non tolérés : {nouveaux}"
    grossis = {k: (tolere[k], v) for k, v in reel.items() if k in tolere and v > tolere[k]}
    assert not grossis, f"{unite} toléré(s) qui grossissent (avant, après) : {grossis}"
    obsoletes = sorted(k for k in tolere if k not in reel)
    assert not obsoletes, f"{unite} repassé(s) sous le plafond : à retirer de la liste : {obsoletes}"


def test_taille_des_fichiers():
    _verifier(mesurer()[0], TOLERES_FICHIERS, "fichiers")


def test_taille_des_fonctions():
    _verifier(mesurer()[1], TOLERES_FONCTIONS, "fonctions")
