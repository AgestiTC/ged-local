"""Lecture à voix haute des réponses de l'IA (14/12/2026) : texte nettoyé, choix PAR PERSONNE, confirmation
quand la voix n'est pas connue comme locale. FAUX Home Assistant, données FICTIVES."""
import json
import time
import uuid

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.auth import Utilisateur
from services import acces, lecture_voix as lv, maison_service, rappels_vocaux as rv

ENCEINTE = {"cible": "media_player.ha_googlehome", "nom": "HA-GOOGLEHOME", "tts": "tts.piper"}
JABRA = {"cible": "assist_satellite.ha_jabra", "nom": "HA-JABRA"}


class TestTexte:
    @pytest.mark.parametrize("md,dit", [
        ("## Titre\n- **un** point\n- deux", "Titre. un point. deux."),
        ("Voir [la fiche](https://x.test/a) [1] 👍", "Voir la fiche."),
        ("Voir https://x.test/a?b=c", "Voir adresse à l'écran."),
        ("| a | b |\n|---|---|\n| 1 | 2 |\nFin.", "Un tableau est à l'écran. Fin."),
        ("```py\nx = 1\n```\nFin.", "Un extrait de code est à l'écran. Fin."),
        ("Un *mot* et nom_de_fichier, 3 * 4", "Un mot et nom_de_fichier, 3 * 4."),
        ("- [x] fait\n---\n> cité", "fait. cité."),
        ("<b>gras</b> si a < b", "gras si a < b."),
        ("3. Troisième point", "3. Troisième point."),
        ("🙂 ** **\n---", ""),
    ])
    def test_nettoyage(self, md, dit):
        assert lv.texte_a_lire(md) == dit

    @pytest.mark.parametrize("brut,dit", [
        ("Une phrase coupée\nau bord de la page.\nLa suite", "Une phrase coupée au bord de la page. La suite."),
        ("une démons-\ntration et peut-être", "une démonstration et peut-être."),
        ("BOUTIQUE\nMAGASIN FICTIF\n\nMontant : 9,00 EUR", "BOUTIQUE. MAGASIN FICTIF. Montant : 9,00 EUR."),
        ("Fin.\nminuscule", "Fin. minuscule."),
        ("", ""),
    ])
    def test_document_lignes_recollees(self, brut, dit):
        assert lv.texte_a_lire(lv.phrases_de_document(brut)) == dit

    def test_document_tres_long_dit_que_la_suite_est_a_l_ecran(self):
        assert lv.texte_a_lire(lv.phrases_de_document("mot\n" * 100_000)).endswith(lv.SUITE)

    def test_coupe_a_une_fin_de_phrase(self):
        t = lv.texte_a_lire("Une phrase fictive. " * 500)
        assert t.endswith("fictive." + lv.SUITE) and len(t) <= lv.LONGUEUR_MAX + len(lv.SUITE)

    @pytest.mark.parametrize("motif", ["<!--", "<a", "[", "![", "[1,", "*", "_a", "- ", "> ", " ", "```a", "http://", "* * "])
    def test_texte_mal_forme_ne_bloque_pas_le_serveur(self, motif):
        debut = time.perf_counter()
        lv.texte_a_lire(motif * (400_000 // len(motif)) + "x")
        assert time.perf_counter() - debut < 3        # sans bornes : plus de 100 s

    def test_voix_locales(self):
        assert lv.voix_reconnue_locale("tts.piper") and lv.voix_reconnue_locale("tts.salon_piper_2")
        for v in (None, "tts.google_translate_fr_com", "tts.home_assistant_cloud", "tts.pipercloud"):
            assert not lv.voix_reconnue_locale(v)


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def _connecter(app, db, nom) -> None:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role="utilisateur")
    db.add(u)
    await db.commit()
    app.dependency_overrides[acces.exiger_utilisateur] = lambda: u


@pytest.fixture
def ha(monkeypatch):
    class Faux:
        appels: list = []
        panne: Exception | None = None
    Faux.appels = []

    def repondre(req: httpx.Request) -> httpx.Response:
        if Faux.panne:
            raise Faux.panne
        if req.url.path == "/api/states":
            return httpx.Response(200, json=[
                {"entity_id": e, "state": "idle"} for e in
                ("assist_satellite.ha_jabra", "media_player.ha_googlehome", "tts.piper", "tts.google_translate")])
        Faux.appels.append((req.url.path, json.loads(req.content)))
        return httpx.Response(200, json=[])

    monkeypatch.setattr(maison_service, "configure", lambda: True)
    monkeypatch.setattr(maison_service, "_base", lambda: "http://ha.exemple.test")
    monkeypatch.setattr(maison_service, "_entetes", lambda: {"Authorization": "Bearer fictif"})
    monkeypatch.setattr(rv, "TRANSPORT", httpx.MockTransport(repondre))
    return Faux


class TestRoutes:
    @pytest.mark.asyncio
    async def test_choix_par_personne_puis_lecture(self, client, db_session, ha):
        app, c = client
        await _connecter(app, db_session, "Camille")
        assert (await c.get("/api/maison/lecture")).json() == {"configure": True, "choix": None}
        assert (await c.post("/api/maison/lecture", json={"texte": "Bonjour"})).status_code == 422
        a = (await c.get("/api/maison/lecture/appareils")).json()
        assert [x["entity_id"] for x in a["assistants"]] == ["assist_satellite.ha_jabra"]
        assert {v["entity_id"]: v["locale"] for v in a["voix"]} == {"tts.piper": True, "tts.google_translate": False}

        r = (await c.put("/api/maison/lecture", json=ENCEINTE)).json()["choix"]
        assert r["locale"] and r["arretable"]
        r = (await c.post("/api/maison/lecture", json={"texte": "**Bonjour**"})).json()
        assert r["nom"] == "HA-GOOGLEHOME" and not r["coupe"]
        assert ha.appels[-1] == ("/api/services/tts/speak", {
            "entity_id": "tts.piper", "media_player_entity_id": "media_player.ha_googlehome",
            "message": "Bonjour.", "cache": False})
        assert (await c.post("/api/maison/lecture/arreter")).status_code == 200
        assert ha.appels[-1] == ("/api/services/media_player/media_stop", {"entity_id": "media_player.ha_googlehome"})

        await _connecter(app, db_session, "Dominique")
        assert (await c.get("/api/maison/lecture")).json()["choix"] is None

    @pytest.mark.asyncio
    @pytest.mark.parametrize("choix", [{**ENCEINTE, "tts": "tts.google_translate"}, JABRA])
    async def test_voix_inconnue_jamais_sans_confirmation(self, client, db_session, ha, choix):
        app, c = client
        await _connecter(app, db_session, "Camille")
        await c.put("/api/maison/lecture", json=choix)
        assert (await c.post("/api/maison/lecture", json={"texte": "Bonjour"})).status_code == 409
        assert ha.appels == []
        assert (await c.post("/api/maison/lecture", json={"texte": "Bonjour", "confirme_internet": True})).status_code == 200
        # Déclarée locale par la personne : plus de question.
        await c.put("/api/maison/lecture", json={**choix, "voix_locale": True})
        assert (await c.post("/api/maison/lecture", json={"texte": "Bonjour"})).status_code == 200
        assert len(ha.appels) == 2

    @pytest.mark.asyncio
    async def test_assistant_vocal(self, client, db_session, ha):
        app, c = client
        await _connecter(app, db_session, "Camille")
        r = (await c.put("/api/maison/lecture", json={**JABRA, "tts": "tts.piper", "voix_locale": True})).json()["choix"]
        assert r["tts"] is None and not r["arretable"]
        # HA ne répond qu'à la fin de l'annonce : un délai de LECTURE dépassé n'est pas un échec…
        ha.panne = httpx.ReadTimeout("long")
        assert (await c.post("/api/maison/lecture", json={"texte": "Bonjour"})).status_code == 200
        # … sauf sur une enceinte, qui répond dès que la lecture est lancée…
        await c.put("/api/maison/lecture", json=ENCEINTE)
        r = await c.post("/api/maison/lecture", json={"texte": "Bonjour"})
        assert r.status_code == 502 and "pas confirmé" in r.json()["detail"]
        await c.put("/api/maison/lecture", json={**JABRA, "voix_locale": True})
        # … et un échec de connexion en est toujours un.
        ha.panne = httpx.ConnectError("refusé")
        r = await c.post("/api/maison/lecture", json={"texte": "Bonjour"})
        assert r.status_code == 502 and "injoignable" in r.json()["detail"]
        assert (await c.post("/api/maison/lecture/arreter")).status_code == 502

    @pytest.mark.asyncio
    @pytest.mark.parametrize("corps", [
        {**ENCEINTE, "tts": None}, {**ENCEINTE, "cible": "light.salon"}, {**ENCEINTE, "cible": "media_player.x/../y"}])
    async def test_choix_refuses(self, client, db_session, ha, corps):
        app, c = client
        await _connecter(app, db_session, "Camille")
        assert (await c.put("/api/maison/lecture", json=corps)).status_code == 422

    def test_ferme_aux_enfants(self):
        assert acces.ferme_aux_enfants("/api/maison/lecture")
