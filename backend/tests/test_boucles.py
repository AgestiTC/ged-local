"""Reconnaître une transcription en boucle (`utils.boucles`). Textes fabriqués."""
import pytest

from utils.boucles import en_boucle

NORMAL = " ".join(f"mot{i} et la suite du sujet numéro {i}" for i in range(300))


@pytest.mark.parametrize("texte", [
    "oui " * 80,
    "Et donc, on continue. " * 20,
    NORMAL + " " + "je ne sais pas " * 40,                                # bon début, puis l'emballement
    "Bonjour. " + (" ".join(f"a{i}" for i in range(40)) + " ") * 12,
    "Merci, MERCI… merci ! " * 30,                                        # casse et ponctuation ignorées
])
def test_boucles(texte):
    assert en_boucle(texte)


@pytest.mark.parametrize("texte", [
    None, "", "Bonjour.", NORMAL,
    "Non, non, non, non, non, non, non, non, non, non !",                 # insistance
    ("au clair de la lune mon ami pierrot prête moi ta plume " * 8),      # refrain
    " ".join(f"point {i} validé" for i in range(200)),                    # liste : un mot change à chaque fois
])
def test_paroles_normales(texte):
    assert not en_boucle(texte)


def test_points_de_suspension_sans_fin():
    assert en_boucle("[Participant 1] " + "... " * 200)
    assert not en_boucle("Euh... oui... enfin... " * 3 + "« Bon ! » — dit-il...")
