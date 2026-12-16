"""Apparence par personne (plan thèmes des saisons, étape 6) : préférences validées, une ligne par personne
(ou le poste local, authentification éteinte), défaut de la maison réservé à l'admin. Données FICTIVES."""
import json
import re
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from routers import apparence as route
from services import acces, runtime_config, theme_saison

PALETTES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "themes" / "palettes.js"

NOEL = {"debut": {"type": "fixe", "mois": 12, "jour": 20}, "fin": {"type": "fixe", "mois": 12, "jour": 26}}


@pytest_asyncio.fixture
async def client(db_session, monkeypatch):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setitem(runtime_config._overrides, route.CLE_DEFAUT, "")
    monkeypatch.setitem(runtime_config._overrides, route.CLE_CHOIX_IA, "")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


def _personne(monkeypatch, role="utilisateur"):
    """Simule une personne connectée, authentification allumée."""
    p = SimpleNamespace(id=uuid.uuid4(), role=role)
    monkeypatch.setattr(route, "_auth_active", lambda: True)
    monkeypatch.setattr(route, "_qui", lambda request: p)
    return p


def test_meme_liste_de_themes_que_l_ecran():
    ids = tuple(re.findall(r'^\s*id: "([a-z-]+)"', PALETTES.read_text(encoding="utf-8"), re.M))
    assert ids == theme_saison.THEMES


async def test_sans_choix_le_defaut_de_la_maison(client):
    r = await client.get("/api/apparence")
    assert r.status_code == 200
    d = r.json()
    assert d["preferences"] is None and d["choix_ia"] is None and d["peut_admin"] is True   # auth éteinte
    assert d["defaut"] == theme_saison.PreferencesApparence().model_dump()
    assert d["defaut"]["disposition"] == "haut" and d["defaut"]["mode"] == "calendrier"


async def test_enregistrer_relire_puis_revenir_au_defaut(client):
    prefs = {"disposition": "lateral", "mode": "fixe", "theme_fixe": "halloween", "plages": {"noel": NOEL},
             "frise": False, "animations": True, "scenes": False}
    assert (await client.put("/api/apparence", json=prefs)).status_code == 200
    assert (await client.get("/api/apparence")).json()["preferences"] == prefs
    prefs["theme_fixe"] = "ete"
    assert (await client.put("/api/apparence", json=prefs)).status_code == 200          # mise à jour
    assert (await client.get("/api/apparence")).json()["preferences"]["theme_fixe"] == "ete"
    assert (await client.delete("/api/apparence")).json() == {"preferences": None}
    assert (await client.get("/api/apparence")).json()["preferences"] is None


@pytest.mark.parametrize("mauvais", [
    {"theme_fixe": "saint-valentin"},
    {"disposition": "bas"},
    {"plages": {"inconnu": NOEL}},
    {"plages": {"neutre": NOEL}},
    {"plages": {"noel": {"debut": {"type": "fixe", "mois": 13, "jour": 1}, "fin": NOEL["fin"]}}},
    {"plages": {"paques": {"debut": {"type": "paques", "decalage": 500}, "fin": {"type": "paques", "decalage": 1}}}},
    {"plages": {"paques": {"debut": {"type": "lune"}, "fin": {"type": "paques", "decalage": 1}}}},
])
async def test_preferences_mal_formees_refusees(client, mauvais):
    assert (await client.put("/api/apparence", json=mauvais)).status_code == 422


async def test_chacun_ses_preferences(client, monkeypatch):
    _personne(monkeypatch)
    await client.put("/api/apparence", json={"mode": "fixe", "theme_fixe": "paques"})
    _personne(monkeypatch)                                   # une autre personne
    assert (await client.get("/api/apparence")).json()["preferences"] is None


async def test_defaut_de_la_maison_reserve_a_l_admin(client, monkeypatch):
    _personne(monkeypatch, "utilisateur")
    r = await client.put("/api/apparence/defaut", json={"mode": "fixe", "theme_fixe": "noel"})
    assert r.status_code == 403
    _personne(monkeypatch, "admin")
    assert (await client.put("/api/apparence/defaut", json={"mode": "fixe", "theme_fixe": "noel"})).status_code == 200
    _personne(monkeypatch, "utilisateur")
    d = (await client.get("/api/apparence")).json()
    assert d["defaut"]["theme_fixe"] == "noel" and d["peut_admin"] is False


async def test_auth_allumee_sans_personne_refuse(client, monkeypatch):
    monkeypatch.setattr(route, "_auth_active", lambda: True)
    monkeypatch.setattr(route, "_qui", lambda request: None)
    assert (await client.get("/api/apparence")).status_code == 403


def test_choix_ia_ignore_un_theme_invente(monkeypatch):
    monkeypatch.setitem(runtime_config._overrides, route.CLE_CHOIX_IA,
                        json.dumps({"jour": "2026-12-15", "theme": "saint-valentin", "raison": "x"}))
    assert route.choix_ia() is None
    monkeypatch.setitem(runtime_config._overrides, route.CLE_CHOIX_IA,
                        json.dumps({"jour": "2026-12-15", "theme": "noel", "raison": "Noël approche"}))
    assert route.choix_ia() == {"jour": "2026-12-15", "theme": "noel", "raison": "Noël approche", "par": "calendrier"}
    monkeypatch.setitem(runtime_config._overrides, route.CLE_CHOIX_IA, "pas du json")
    assert route.choix_ia() is None


def test_defaut_abime_retombe_sur_le_defaut_de_l_appli():
    assert theme_saison.defaut_maison('{"theme_fixe": "inconnu"}') == theme_saison.PreferencesApparence().model_dump()
    assert theme_saison.defaut_maison("") == theme_saison.PreferencesApparence().model_dump()


def test_regles_d_acces():
    assert acces.classer("GET", "/api/apparence") == acces.UTILISATEUR
    assert acces.classer("PUT", "/api/apparence/defaut") == acces.UTILISATEUR   # vérifié par la route
    assert not acces.ferme_aux_enfants("/api/apparence")
