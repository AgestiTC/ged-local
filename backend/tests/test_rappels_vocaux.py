"""
Rappels vocaux par Home Assistant (plan mails/agenda, D7, 27/11/2026)
=====================================================================
Automatisation générée relue en YAML : déclencheur « début de RDV − N min », condition « la personne
est à la maison » (c'est HA qui décide, Matothèque ne connaît aucune position), journées entières
ignorées, plage silencieuse, annonce par assistant vocal ou par voix + enceinte. Réglages incomplets
refusés. Routes : réglages PAR PERSONNE, annonce d'essai contre un FAUX Home Assistant, échec propre
(message, pas d'exception) si HA est injoignable ou pas relié. Données FICTIVES.
"""
import uuid

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.auth import Utilisateur
from services import maison_service, rappels_vocaux as rv

yaml = pytest.importorskip("yaml")

COMPLET = {"calendrier": "calendar.perso", "personne": "person.camille", "mode": "satellite",
           "cible": "assist_satellite.salon", "tts": None, "delai_minutes": 15,
           "silence_debut": "22:00", "silence_fin": "07:30"}


class TestAutomatisation:
    def test_structure_satellite(self):
        a = yaml.safe_load(rv.automatisation(COMPLET, "Camille"))
        assert a["alias"] == "Matothèque — rappel de rendez-vous (Camille)" and a["mode"] == "queued"
        [t] = a["trigger"]
        assert t == {"platform": "calendar", "event": "start", "entity_id": "calendar.perso", "offset": "-0:15:00"}
        presence, journee, plage = a["condition"]
        assert presence == {"condition": "state", "entity_id": "person.camille", "state": "home"}
        assert "all_day" in journee["value_template"]
        assert plage == {"condition": "time", "after": "07:30:00", "before": "22:00:00"}
        [act] = a["action"]
        assert act["service"] == "assist_satellite.announce" and act["target"] == {"entity_id": "assist_satellite.salon"}
        assert act["data"]["message"].startswith("Dans 15 minutes : {{ trigger.calendar_event.summary }}")
        assert "calendar_event.location" in act["data"]["message"]

    def test_voix_sur_enceinte_delai_long_sans_silence(self):
        r = {**COMPLET, "mode": "tts", "cible": "media_player.cuisine", "tts": "tts.piper", "delai_minutes": 90,
             "silence_debut": "00:00", "silence_fin": "00:00"}
        a = yaml.safe_load(rv.automatisation(r))
        assert a["trigger"][0]["offset"] == "-1:30:00"
        assert [c["condition"] for c in a["condition"]] == ["state", "template"]     # pas de plage silencieuse
        [act] = a["action"]
        assert act["service"] == "tts.speak" and act["target"] == {"entity_id": "tts.piper"}
        assert act["data"]["media_player_entity_id"] == "media_player.cuisine"

    def test_reglages_incomplets_ou_invalides(self):
        assert rv.verifier(COMPLET) == []
        assert rv.verifier({**COMPLET, "personne": None, "cible": "media_player.x"}) == ["la personne", "où annoncer"]
        assert rv.verifier({**COMPLET, "mode": "tts", "cible": "media_player.x"}) == ["la voix"]
        with pytest.raises(ValueError, match="la personne"):
            rv.automatisation({**COMPLET, "personne": "light.salon"})
        with pytest.raises(ValueError, match="Heure invalide"):
            rv.automatisation({**COMPLET, "silence_debut": "25:00"})

    def test_analyse_des_entites(self):
        e = rv.analyser_entites([
            {"entity_id": "person.camille", "state": "home", "attributes": {"friendly_name": "Camille"}},
            {"entity_id": "calendar.perso", "state": "off"}, {"entity_id": "light.salon", "state": "on"},
            {"entity_id": "assist_satellite.salon", "state": "idle"}, {"entity_id": "tts.piper", "state": "unknown"},
            {"entity_id": "media_player.cuisine", "state": "off", "attributes": {"friendly_name": "Cuisine"}}])
        assert [x["entity_id"] for x in e["personnes"]] == ["person.camille"]
        assert e["personnes"][0]["etat"] == "home" and e["lecteurs"][0]["nom"] == "Cuisine"
        assert set(e) == {"calendriers", "personnes", "satellites", "lecteurs", "voix", "capteurs"}


# ─── Routes ───────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def _personne(db, nom) -> Utilisateur:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role="utilisateur")
    db.add(u)
    await db.flush()
    return u


def _en_tant_que(app, qui):
    from routers.dav import exiger_utilisateur
    app.dependency_overrides[exiger_utilisateur] = lambda: qui


@pytest.fixture
def faux_ha(monkeypatch):
    appels: list[tuple[str, str, dict]] = []

    def ha(req: httpx.Request) -> httpx.Response:
        import json
        appels.append((req.method, req.url.path, json.loads(req.content or b"{}")))
        if req.url.path == "/api/states":
            return httpx.Response(200, json=[{"entity_id": "person.camille", "state": "home"},
                                             {"entity_id": "calendar.perso", "state": "off"}])
        if req.url.path == "/api/services/assist_satellite/announce":
            return httpx.Response(200, json=[])
        return httpx.Response(400)

    monkeypatch.setattr(maison_service, "configure", lambda: True)
    monkeypatch.setattr(maison_service, "_base", lambda: "http://ha.exemple.test")
    monkeypatch.setattr(maison_service, "_entetes", lambda: {"Authorization": "Bearer fictif"})
    monkeypatch.setattr(rv, "TRANSPORT", httpx.MockTransport(ha))
    return appels


class TestRoutes:
    @pytest.mark.asyncio
    async def test_reglages_par_personne_et_automatisation(self, client, db_session, faux_ha):
        app, c = client
        camille, dominique = await _personne(db_session, "Camille"), await _personne(db_session, "Dominique")
        await db_session.commit()
        _en_tant_que(app, camille)
        r = (await c.get("/api/rappels/reglages")).json()
        assert r["reglages"]["delai_minutes"] == 15 and r["ha_configure"] and "l'agenda" in r["manques"]
        assert (await c.get("/api/rappels/automatisation")).status_code == 422
        r = await c.put("/api/rappels/reglages", json=COMPLET)
        assert r.status_code == 200 and r.json()["manques"] == []
        y = (await c.get("/api/rappels/automatisation")).json()["yaml"]
        assert "person.camille" in y and "(Camille)" in y
        assert (await c.put("/api/rappels/reglages", json={**COMPLET, "personne": "x"})).status_code == 422
        # Les réglages de Camille ne sont pas ceux de Dominique.
        _en_tant_que(app, dominique)
        assert (await c.get("/api/rappels/reglages")).json()["reglages"]["calendrier"] is None
        ent = (await c.get("/api/rappels/home-assistant")).json()
        assert ent["configure"] and [p["entity_id"] for p in ent["personnes"]] == ["person.camille"]

    @pytest.mark.asyncio
    async def test_annonce_d_essai(self, client, db_session, faux_ha):
        app, c = client
        _en_tant_que(app, await _personne(db_session, "Camille"))
        r = (await c.post("/api/rappels/tester", json=COMPLET)).json()
        assert r == {"ok": True, "erreur": None}
        assert faux_ha[-1] == ("POST", "/api/services/assist_satellite/announce",
                               {"entity_id": "assist_satellite.salon", "message": rv.MESSAGE_ESSAI})
        # Service refusé par HA (400) → message lisible.
        r = (await c.post("/api/rappels/tester", json={**COMPLET, "mode": "tts", "cible": "media_player.x",
                                                         "tts": "tts.piper"})).json()
        assert not r["ok"] and "refuse l'annonce" in r["erreur"]
        # Rien choisi → pas d'appel, message.
        n = len(faux_ha)
        r = (await c.post("/api/rappels/tester", json={**COMPLET, "cible": None})).json()
        assert not r["ok"] and "où annoncer" in r["erreur"] and len(faux_ha) == n

    @pytest.mark.asyncio
    async def test_ha_injoignable_ou_non_relie(self, client, db_session, monkeypatch):
        app, c = client
        _en_tant_que(app, await _personne(db_session, "Camille"))

        def panne(req):
            raise httpx.ConnectError("refusé", request=req)

        monkeypatch.setattr(maison_service, "configure", lambda: True)
        monkeypatch.setattr(maison_service, "_base", lambda: "http://ha.exemple.test")
        monkeypatch.setattr(maison_service, "_entetes", lambda: {})
        monkeypatch.setattr(rv, "TRANSPORT", httpx.MockTransport(panne))
        r = await c.post("/api/rappels/tester", json=COMPLET)
        assert r.status_code == 200 and r.json() == {"ok": False, "erreur": "Home Assistant injoignable (ConnectError)."}
        assert (await c.get("/api/rappels/home-assistant")).status_code == 502
        monkeypatch.setattr(maison_service, "configure", lambda: False)
        r = (await c.post("/api/rappels/tester", json=COMPLET)).json()
        assert not r["ok"] and "Paramètres" in r["erreur"]
        assert (await c.get("/api/rappels/home-assistant")).json()["configure"] is False
