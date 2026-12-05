"""
`keep_alive` : ce qui part vraiment vers Ollama.

Régression mesurée le 05/09/2026 par la capture E0 d'AIGUILLEUR sur la PRODUCTION
(192.168.42.83). `_keep_alive_for()` renvoyait la **chaîne** `"-1"` pour le modèle épinglé.
Ollama attend une durée Go (« 30m », « -1s ») ou un **nombre de secondes** : `"-1"` n'est ni
l'un ni l'autre, et part en HTTP 400 (`time: missing unit in duration "-1"`) en 1 ms.

488 refus en 7 h 30, soit 9,5 % du trafic de la carte — invisibles, parce que le repli
« même famille » prenait le relais et qu'aucun code de retour n'était regardé. Conséquence :
l'enrichissement ne tournait jamais sur llama3.1, et la chaîne de repli finissait par charger
un modèle de 41 Gio dont le débordement faisait évincer… le llama3.1 épinglé que ce code
protège.

D'où l'assertion sur le TYPE, et pas seulement sur la valeur : `-1` et `"-1"` sont deux
choses différentes pour Ollama, et c'est toute l'histoire.
"""

import pytest

from config import get_settings
from services.ollama_service import OllamaService

settings = get_settings()  # le singleton que lit runtime_config à l'appel


@pytest.fixture
def epingle(monkeypatch):
    monkeypatch.setattr(settings, "ollama_pinned_model", "llama3.1:latest", raising=False)
    monkeypatch.setattr(settings, "ollama_keep_alive", "30m", raising=False)


class TestKeepAlivePourModele:
    def test_modele_epingle_recoit_un_ENTIER(self, epingle):
        """`-1` l'entier (secondes) est accepté ; `"-1"` la chaîne est refusée en 400."""
        valeur = OllamaService._keep_alive_for("llama3.1:latest")
        assert valeur == -1
        assert isinstance(valeur, int) and not isinstance(valeur, str)

    def test_comparaison_sur_la_famille_pas_le_tag(self, epingle):
        """`llama3.1` et `llama3.1:latest` désignent le même modèle épinglé."""
        assert OllamaService._keep_alive_for("llama3.1") == -1
        assert OllamaService._keep_alive_for("LLAMA3.1:8b") == -1

    def test_autres_modeles_gardent_le_defaut(self, epingle):
        """Un modèle non épinglé ne doit surtout pas rester résident indéfiniment."""
        assert OllamaService._keep_alive_for("Qwen3.6-35B:latest") == "30m"
        assert OllamaService._keep_alive_for("qwen3-embedding:8b") == "30m"
        assert OllamaService._keep_alive_for(None) == "30m"

    def test_sans_modele_epingle_configure(self, monkeypatch):
        """Aucun épinglage configuré → personne n'est traité à part."""
        monkeypatch.setattr(settings, "ollama_pinned_model", "", raising=False)
        monkeypatch.setattr(settings, "ollama_keep_alive", "30m", raising=False)
        assert OllamaService._keep_alive_for("llama3.1:latest") == "30m"

    def test_aucun_modele_epingle_PAR_DEFAUT(self):
        """
        Le défaut épinglait llama3.1 « pour JARVIS », qui était passé sur ministral-3 : le
        09/10/2026, un batch a ainsi évincé le vrai modèle de JARVIS pendant 3 h 43.
        """
        from config import Settings
        assert Settings.model_fields["ollama_pinned_model"].default == ""


class TestValeurDEnvironnement:
    """
    `OLLAMA_KEEP_ALIVE=-1` dans un `.env` rejouerait exactement le même 400 par un autre
    chemin. On retire le piège plutôt que de compter sur la vigilance : `-1`, `"-1s"` et
    `"-1"` se ressemblent à l'œil et ne font pas du tout la même chose.
    """

    @pytest.mark.parametrize(
        "configure, attendu",
        [
            ("30m", "30m"),      # durée Go valide → transmise telle quelle
            ("-1s", "-1s"),      # durée négative AVEC unité → valide, telle quelle
            ("-1", -1),          # LE piège : chaîne sans unité → entier de secondes
            ("300", 300),
            ("0", 0),            # déchargement immédiat, valeur légitime
            ("  -1  ", -1),      # espaces d'un .env recopié à la main
            ("", "30m"),         # vide → défaut, jamais une valeur qu'Ollama refuserait
        ],
    )
    def test_normalisation(self, monkeypatch, configure, attendu):
        monkeypatch.setattr(settings, "ollama_pinned_model", "llama3.1:latest", raising=False)
        monkeypatch.setattr(settings, "ollama_keep_alive", configure, raising=False)
        # Un modèle NON épinglé : c'est là que la valeur d'environnement est utilisée.
        resultat = OllamaService._keep_alive_for("Qwen3.6-35B:latest")
        assert resultat == attendu
        assert type(resultat) is type(attendu)   # "300" et 300 ne valent PAS la même chose
