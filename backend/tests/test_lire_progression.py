"""Canal de progression d'indexation : lu par une API publique, jamais par l'attribut privé."""
import ast
from pathlib import Path

from services import indexation_sources as src


def test_lire_progression_copie_et_retire():
    cle = "job-test-lire"
    src._progression.pop(cle, None)
    assert src.lire_progression(cle) == {}            # clé inconnue : dict vide, pas d'erreur
    src.demarrer_progression(cle)
    src._prog_total(cle, 3)
    src._prog_tick(cle)
    etat = src.lire_progression(cle)
    assert etat["total"] == 3 and etat["fait"] == 1 and etat["phase"] == "indexation"
    etat["fait"] = 99                                  # une copie : le canal n'est pas modifié
    assert src.lire_progression(cle)["fait"] == 1
    assert src.lire_progression(cle, retirer=True)["fait"] == 1
    assert cle not in src._progression and src.lire_progression(cle) == {}


def test_job_handlers_ne_lit_pas_l_attribut_prive():
    arbre = ast.parse((Path(__file__).resolve().parent.parent / "services" / "job_handlers.py").read_text(encoding="utf-8"))
    privees = [n.attr for n in ast.walk(arbre) if isinstance(n, ast.Attribute)
               and isinstance(n.value, ast.Name) and n.value.id == "srcmod" and n.attr.startswith("_")]
    assert not privees, privees
