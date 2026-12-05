"""Configuration UNIQUE (plan cohérence-structure, étape 13).

Un réglage a UNE source de vérité : `runtime_config` (base > environnement). Ces tests gardent :
- aucun champ de `Settings` mort (sans lecteur) ;
- aucune lecture directe des réglages d'Ollama / Tika / BookStack hors de `runtime_config` ;
- aucune variable d'environnement lue en dehors de `config.py` ;
- les surcharges de la base sont suivies À CHAUD (sans nouvelle instance) ;
- le journal de démarrage montre les valeurs effectives, jamais un secret.
"""
from __future__ import annotations

import ast
import json
import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from config import Settings, get_settings
from services import runtime_config

RACINE = Path(__file__).resolve().parent.parent
ARBRE = [p for p in RACINE.rglob("*.py")
         if not {"tests", "alembic", "venv", ".venv", "node_modules", "__pycache__"} & set(p.relative_to(RACINE).parts)]


def _source(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# ─── (a) Aucun champ de Settings sans lecteur ────────────────────────────────

def _champs_lus() -> set[str]:
    lus: set[str] = set()
    for chemin in ARBRE:
        arbre = ast.parse(_source(chemin))
        for noeud in ast.walk(arbre):
            if not isinstance(noeud, ast.Attribute):
                continue
            v = noeud.value
            if isinstance(v, ast.Name) and (v.id in {"settings", "s", "cfg"} or (v.id == "self" and chemin.name == "config.py")):
                lus.add(noeud.attr)
            elif isinstance(v, ast.Call) and getattr(v.func, "id", getattr(v.func, "attr", "")) == "get_settings":
                lus.add(noeud.attr)
    return lus


def test_aucun_champ_de_settings_sans_lecteur():
    morts = sorted(set(Settings.model_fields) - _champs_lus())
    assert not morts, f"Champs de Settings que personne ne lit : {morts}"


# ─── (b) Une seule porte d'entrée ────────────────────────────────────────────

def _fichiers_hors_runtime_config():
    return [p for p in ARBRE if p.name != "runtime_config.py"]


def test_les_reglages_ollama_ne_se_lisent_que_dans_runtime_config():
    motif = re.compile(r"(get_)?settings(\(\))?\.ollama_")
    fautifs = [str(p.relative_to(RACINE)) for p in _fichiers_hors_runtime_config()
               if p.name != "config.py" and motif.search(_source(p))]
    assert not fautifs, fautifs


def test_urls_tika_ollama_bookstack_ne_se_lisent_que_dans_runtime_config():
    motif = re.compile(r"settings\.(tika_url|ollama_url|bookstack_url|bookstack_token_)")
    fautifs = [str(p.relative_to(RACINE)) for p in _fichiers_hors_runtime_config() if motif.search(_source(p))]
    assert not fautifs, fautifs


def test_aucune_variable_d_environnement_hors_config():
    motif = re.compile(r"os\.environ|os\.getenv")
    permis = {"backup.py", "config.py"}
    fautifs = [str(p.relative_to(RACINE)) for p in ARBRE if p.name not in permis and motif.search(_source(p))]
    assert not fautifs, fautifs


# ─── (c) La surcharge de la base est suivie À CHAUD ──────────────────────────

def _client_simule(monkeypatch, recus: list[dict], reponse: dict):
    from services.ollama_service import OllamaService

    def repondre(req: httpx.Request) -> httpx.Response:
        recus.append(json.loads(req.content))
        return httpx.Response(200, json=reponse)

    monkeypatch.setattr(OllamaService, "_get_client",
                        lambda self: httpx.AsyncClient(transport=httpx.MockTransport(repondre), base_url="http://ollama.test"))


@pytest.mark.asyncio
async def test_generate_suit_le_modele_par_defaut_de_la_base(monkeypatch):
    from services.ollama_service import OllamaService
    recus: list[dict] = []
    _client_simule(monkeypatch, recus, {"response": "ok"})
    service = OllamaService(base_url="http://ollama.test")

    runtime_config._overrides["default_model"] = "modele-fictif:1b"
    await service.generate("x")
    runtime_config._overrides["default_model"] = "autre-fictif:2b"   # même instance : changement suivi
    await service.generate("x")

    assert [r["model"] for r in recus] == ["modele-fictif:1b", "autre-fictif:2b"]


@pytest.mark.asyncio
async def test_embed_suit_l_usage_embeddings_de_la_base(monkeypatch):
    from services.ollama_service import OllamaService
    recus: list[dict] = []
    _client_simule(monkeypatch, recus, {"embedding": [0.1, 0.2]})
    service = OllamaService(base_url="http://ollama.test")

    runtime_config._overrides["usage_models"] = json.dumps({"embeddings": "emb-fictif:1b"})
    await service.embed("x")

    assert recus[0]["model"] == "emb-fictif:1b"


def test_accesseurs_lisent_settings_a_l_appel(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ollama_num_ctx", 4242)
    monkeypatch.setattr(s, "ollama_pinned_model", "epingle:1b")
    monkeypatch.setattr(s, "ollama_prewarm_minutes", 0.1)
    assert runtime_config.num_ctx() == 4242
    assert runtime_config.modele_epingle() == "epingle:1b"
    assert runtime_config.prewarm_minutes() == 1.0   # jamais sous la minute


# ─── (d) Le journal de démarrage ─────────────────────────────────────────────

class _Journal:
    def __init__(self):
        self.lignes: list[tuple[str, dict]] = []

    def info(self, message, **champs):
        self.lignes.append((message, champs))


def test_journal_effectif_montre_la_base_sans_secret():
    runtime_config._overrides["tika_url"] = "http://tika.test:9998"
    runtime_config._overrides["ollama_url"] = "http://util:pw@ollama.test:11434"
    runtime_config._overrides["bookstack_token_secret"] = "SECRET-A-NE-PAS-VOIR"
    journal = _Journal()

    runtime_config.journaliser_effectif(journal)

    (_, champs), = journal.lignes
    assert champs["tika_url"] == "http://tika.test:9998 (base)"
    assert champs["ollama_url"] == "http://ollama.test:11434 (base)"
    texte = json.dumps(champs)
    assert "pw" not in texte and "SECRET-A-NE-PAS-VOIR" not in texte
    assert not (set(champs) & runtime_config.SECRET_KEYS)
    assert "default_model" in champs and "modele_embeddings" in champs


# ─── (e) Nouveaux champs et clés ─────────────────────────────────────────────

def test_cors_origins_csv(monkeypatch):
    from services import acces
    monkeypatch.setattr(get_settings(), "cors_origins", "http://a.test, http://b.test")
    assert acces.origines_cors() == ["http://a.test", "http://b.test"]
    monkeypatch.setattr(get_settings(), "cors_origins", "")
    assert "http://localhost:3003" in acces.origines_cors()


def test_synology_tls_accepte_oui(monkeypatch):
    from services.connectors import synology
    monkeypatch.setattr(get_settings(), "synology_tls_non_verifie", "oui")
    assert synology._verifier_tls("https://monnas.synology.me:5001") is False


def test_fuseau_configure(monkeypatch):
    from utils import fuseau
    monkeypatch.setattr(get_settings(), "tz", "UTC")
    assert fuseau.maintenant_local().utcoffset() == timedelta(0)
    # les anciens emplacements ré-exportent la même fonction
    from services import rattrapage_nuit
    from services.rangement import service
    assert rattrapage_nuit.maintenant_local is fuseau.maintenant_local is service.maintenant_local


def test_vision_model_a_pour_defaut_le_modele_ocr(monkeypatch):
    monkeypatch.setattr(get_settings(), "ollama_model_ocr", "ocr-fictif:1b")
    assert runtime_config.effective("vision_model") == "ocr-fictif:1b"


def test_prewarm_coupe_par_defaut_et_activable_en_base():
    # Coupé par défaut depuis le 29/09/2026 (il causait les évictions nocturnes) ; la base peut le rallumer.
    assert runtime_config.prewarm_actif() is False
    runtime_config._overrides["prewarm_enabled"] = "1"
    assert runtime_config.prewarm_actif() is True


@pytest.mark.asyncio
async def test_dictee_envoie_le_modele_voxtral_configure(monkeypatch):
    from services import video_jobs
    recus: list[bytes] = []
    vrai = httpx.AsyncClient

    def repondre(req: httpx.Request) -> httpx.Response:
        recus.append(req.content)
        return httpx.Response(200, json={"text": "bonjour"})

    monkeypatch.setattr(video_jobs.httpx, "AsyncClient", lambda **kw: vrai(transport=httpx.MockTransport(repondre)))
    runtime_config._overrides["voxtral_proxy_url"] = "http://voxtral.test"
    assert runtime_config.effective("voxtral_modele") == "whisper-1"

    assert await video_jobs.transcrire_dictee(b"x", "audio/webm") == "bonjour"
    assert b"whisper-1" in recus[0]
    runtime_config._overrides["voxtral_modele"] = "voxtral-fictif"
    await video_jobs.transcrire_dictee(b"x", "audio/webm")
    assert b"voxtral-fictif" in recus[1]


@pytest_asyncio.fixture
async def appli(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_bareme_enregistre_puis_relu(appli):
    """Régression : les clés bareme_* étaient acceptées puis ignorées (absentes de _DEFAULTS)."""
    from services.emploi_domicile.contrat_calcul import bareme as _bareme
    async with AsyncClient(transport=ASGITransport(app=appli), base_url="http://test") as c:
        r = await c.put("/api/system/config", json={"bareme_smic_horaire": "11,88",
                                                    "bareme_minimum_garanti": "4,22",
                                                    "bareme_verifie_le": "2026-01-01"})
    assert r.status_code == 200, r.text
    bareme = await _bareme(None)
    assert bareme["smic_horaire"] == Decimal("11.88")
    assert bareme["minimum_garanti"] == Decimal("4.22")
    assert bareme["verifie_le"] == "2026-01-01"
