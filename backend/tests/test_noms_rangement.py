"""
Rangement — titre lisible d'un nom de « release » (plan noms parlants, étape 1, 09/12/2026).
Fonctions pures, noms fictifs.
"""

from datetime import date

import pytest

from services.rangement.noms import a_des_etiquettes, nom_film, nom_permis, premiere_etiquette, titre_parlant

JOUR = date(2026, 12, 9)


@pytest.mark.parametrize("nom, attendu", [
    ("Zootopie.2016.MULTI.TRUEFRENCH.FullBlu-Ray.x264.DTS-HD", ("Zootopie", 2016)),
    ("Le.Grand.Voyage.2019.1080p.WEB-DL", ("Le Grand Voyage", 2019)),
    ("Petit Navire 2003 MULTi 2160p UHD", ("Petit Navire", 2003)),
    ("La.Foret.Bleue.Blu-Ray.mHD", ("La Foret Bleue", None)),
    ("Zootopie.2016", ("Zootopie", 2016)),
    ("Les.Trois.Cailloux.(1998).VFF.720p", ("Les Trois Cailloux", 1998)),
    ("Orage_Lointain_2011_x265", ("Orage Lointain", 2011)),
    ("Le Film H.264 AC3", ("Le Film", None)),
    ("Musique de nuit DDP5.1 2010", ("Musique de nuit", None)),
    ("Le Bon Film (2001)", ("Le Bon Film", 2001)),   # déjà propre : redonne le même nom
])
def test_titre_et_annee(nom, attendu):
    assert titre_parlant(nom, JOUR) == attendu


@pytest.mark.parametrize("nom, attendu", [
    ("1917", ("1917", None)),                          # un titre-nombre n'est pas une année
    ("1917.2019.MULTi.1080p", ("1917", 2019)),
    ("22.11.63", ("22.11.63", None)),                  # points entre chiffres gardés
    ("Blade Runner 2049", ("Blade Runner 2049", None)),  # année impossible : reste dans le titre
    ("Blade.Runner.2049.2017.MULTi", ("Blade Runner 2049", 2017)),
    ("Full Metal Veste", ("Full Metal Veste", None)),  # « full » seul n'est pas une étiquette
])
def test_noms_qui_restent_eux_memes(nom, attendu):
    assert titre_parlant(nom, JOUR) == attendu


@pytest.mark.parametrize("nom", ["MULTi.1080p", "1080p", "", "..."])
def test_sans_titre(nom):
    assert titre_parlant(nom, JOUR) is None


def test_etiquettes_par_paires_et_mot_seul():
    assert a_des_etiquettes("Dark S01E01 WEB MULTi 1080p")
    assert a_des_etiquettes("Le Film Blu Ray")
    assert not a_des_etiquettes("Web")             # un seul mot : un titre
    assert not a_des_etiquettes("Le Film Bleu")
    assert premiere_etiquette("Abc.DTS-HD") == 4


def test_nom_film_et_caracteres_interdits():
    assert nom_film("Zootopie", 2016) == "Zootopie (2016)"
    assert nom_film("Zootopie", 2016, avec_annee=False) == "Zootopie"
    assert nom_film("Zootopie", None) == "Zootopie"
    assert nom_permis("Star Wars: Episode IV") == "Star Wars - Episode IV"
    assert nom_permis('Quoi? "Oui"') == "Quoi- -Oui"
