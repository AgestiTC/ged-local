"""Les exports (PDF, DOCX, noms de fichiers) datent en heure du foyer, pas en UTC du conteneur.

Vu le 23/12/2026 : le PDF de l'arborescence disait « généré à 15:32 » alors qu'il était 16 h 32 à Paris.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from services import export_service
from utils import fuseau


def test_le_fuseau_du_foyer_est_paris_dans_l_image():
    assert str(fuseau.fuseau_local()) == "Europe/Paris"


def test_les_exports_datent_en_heure_du_foyer(monkeypatch):
    fixe = datetime(2026, 12, 23, 16, 32, tzinfo=ZoneInfo("Europe/Paris"))
    monkeypatch.setattr(export_service, "maintenant_local", lambda: fixe)
    assert "Rapport généré le 23/12/2026 à 16:32" in export_service._html_document("Titre", "<p>x</p>")
    assert export_service._nom_fichier("Titre", "pdf").endswith("_20261223_163200.pdf")
