"""
Contrat généré — sortie GELÉE (plan cohérence-structure, étape 14, lot E).

Avant de découper `contrat.generer` (253 lignes), sa sortie a été figée dans des fichiers de référence
FICTIFS (`tests/donnees/contrat_reference/*.md`) : assistante maternelle ou non × année complète ou non ×
frais ou non. Le découpage ne doit pas changer une virgule. Pour régénérer volontairement après une vraie
modification du gabarit : `GELER_CONTRATS=1 pytest tests/test_contrat_reference.py`, puis relire le diff.
"""
import os
from decimal import Decimal
from pathlib import Path

import pytest

from services.emploi_domicile import calcul, contrat, profils

DOSSIER = Path(__file__).resolve().parent / "donnees" / "contrat_reference"

CHAMPS = {**contrat.EXEMPLE, "agrement_numero": "00-0000-000", "agrement_echeance": "2030-01-31", "places": "3",
          "enfant_naissance": "2025-02-14", "lieu_accueil": "", "taches": "ménage et repassage",
          "fait_le": "2026-08-20", "jours_semaine": "4",
          # montants : des Decimal, comme les convertit le routeur avant d'appeler `generer`
          "taux_horaire": Decimal("4.20"), "entretien_jour": Decimal("3.60"), "repas_jour": Decimal("4.00"),
          "tarif_km": Decimal("0.45")}

# (nom, profil, année complète, avec frais, avec date de barème)
CAS = [
    ("assmat_complete_frais", "assmat", True, True, True),
    ("assmat_incomplete_sans_frais", "assmat", False, False, False),
    ("aide_complete_sans_frais", "aide_domicile", True, False, False),
    ("aide_incomplete_frais", "aide_domicile", False, True, True),
]


def _generer(profil_cle: str, complete: bool, avec_frais: bool, avec_bareme: bool) -> str:
    champs = dict(CHAMPS)
    if avec_bareme:
        champs["bareme_verifie_le"] = "2026-01-15"
    m = calcul.mensualiser(taux_horaire=Decimal("4.20"), heures_semaine=Decimal("48"),
                           annee_complete=complete, semaines=None if complete else 44,
                           majoration=Decimal("10"))
    frais = calcul.estimer_frais(jours_semaine=4, semaines=m.semaines, entretien_jour=Decimal("3.60"),
                                 repas_jour=Decimal("4.00"), km_semaine=Decimal("10")) if avec_frais else None
    return contrat.generer(
        profil=profils.profil(profil_cle),
        employeur=contrat.Partie("Employeur Fictif", "1 rue Imaginaire, 00000 Nullepart", "0000000000", "e@exemple.test"),
        salariee=contrat.Partie("Salariée Fictive", None, "", "s@exemple.test"),
        champs=champs, mensualisation=m, frais=frais)


@pytest.mark.parametrize("nom, profil_cle, complete, avec_frais, avec_bareme", CAS)
def test_sortie_identique_a_la_reference(nom, profil_cle, complete, avec_frais, avec_bareme):
    texte = _generer(profil_cle, complete, avec_frais, avec_bareme)
    fichier = DOSSIER / f"{nom}.md"
    if os.environ.get("GELER_CONTRATS") == "1":
        fichier.write_text(texte, encoding="utf-8", newline="\n")
    assert fichier.exists(), "référence absente : GELER_CONTRATS=1 pour la créer"
    assert texte == fichier.read_text(encoding="utf-8")


def test_sans_mensualisation_et_champs_vides():
    """Cas dégradé : tout est `[À COMPLÉTER]`, jamais une valeur devinée."""
    texte = contrat.generer(profil=profils.profil("assmat"), employeur=contrat.Partie(), salariee=contrat.Partie(),
                            champs={}, mensualisation=None, frais=None)
    fichier = DOSSIER / "vide.md"
    if os.environ.get("GELER_CONTRATS") == "1":
        fichier.write_text(texte, encoding="utf-8", newline="\n")
    assert texte == fichier.read_text(encoding="utf-8")
    assert contrat.MANQUANT in texte
