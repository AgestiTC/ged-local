"""
lycostorrent piloté par Matothèque — étape 6 : connexion et recherche (plan lycostorrent + SeedMover, D1/D3/D6/D7).
Un FAUX lycostorrent reproduit le vrai : `X-Api-Key` exigé (401 sinon), recherche asynchrone start/results, résultats
dans le format de `services.search`. Un FAUX Plex fournit les bibliothèques. Aucune vraie appli. Données FICTIVES.
"""
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.medias_recherche import PlexTitre, PlexTitresReleve
from services import acces, crypto
from services.medias_recherche import client as lyco_client
from services.medias_recherche import possession, reglages, resultats
from services.rangement import plex

URL = "http://192.168.0.10:5002"
CLE = "cle-api-fictive-123"


def _item(titre, *, seeders=1, categories=(2000,), download=None, info_url=None, taille=1_000_000, guid=None):
    return {"title": titre, "download": download or f"magnet:?xt=urn:btih:{abs(hash(titre)):x}", "info_url": info_url,
            "guid": guid or titre, "size": taille, "seeders": seeders, "leechers": 2, "pub_date": "x", "pub_ts": 1_700_000_000,
            "pub_display": "il y a 2 j", "category": categories[0], "categories": list(categories),
            "indexer": "Idx", "provider": "jackett", "provider_initial": "J", "facets": {"year": 2021}}


RESULTATS = [
    _item("Inconnu.2020.MULTi.1080p.WEB.x264-GRP", seeders=3),
    _item("Dune.2021.MULTi.1080p.WEB.x264-GRP", seeders=50, categories=(2040,), info_url="http://192.168.0.5/t/1"),
    _item("Young.Sherlock.S01.FRENCH.1080p.WEB-GRP", seeders=20, categories=(5040,),
          download="http://192.168.0.5:9117/dl/x?apikey=SECRET-INDEXEUR", info_url="http://192.168.0.5/t/2?apikey=SECRET-INDEXEUR"),
    _item("Contenu.Adulte.2020", seeders=999, categories=(6040,)),
    _item("Mixte.2020", seeders=998, categories=(2000, 6050)),
]


class FauxLyco:
    def __init__(self):
        self.cle = CLE
        self.appels: list[tuple[str, str]] = []
        self.starts: list[dict] = []
        self.resultats = RESULTATS
        self.lectures = 0
        self.perdue = False
        self.erreur_recherche = False

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.appels.append((req.method, req.url.path))
        if req.headers.get("x-api-key") != self.cle:
            return httpx.Response(401, json={"error": "Unauthorized"})
        p = req.url.path
        if p == "/api/lyco/trackers":
            return httpx.Response(200, json={"trackers": [{"id": "12", "label": "Tracker A", "enabled": True},
                                                          {"id": "13", "label": "Tracker B", "enabled": True}]})
        if p == "/api/lyco/clients":
            return httpx.Response(200, json={"clients": [{"id": 1, "label": "qbit", "provider": "qbittorrent"}]})
        if p == "/api/lyco/search/start" and req.method == "POST":
            corps = json.loads(req.content)
            self.starts.append(corps)
            if not (corps.get("q") or "").strip():
                return httpx.Response(400, json={"error": "q requis"})
            if corps.get("trackers") == ["999"]:
                return httpx.Response(200, json={"key": None, "no_tracker": True})
            return httpx.Response(200, json={"key": "abc123", "running": True})
        if p == "/api/lyco/search/results":
            if self.perdue or req.url.params.get("key") != "abc123":
                return httpx.Response(200, json={"status": "unknown", "running": False, "count": 0, "results": []})
            self.lectures += 1
            if self.erreur_recherche:
                return httpx.Response(200, json={"status": "error", "running": False, "count": 0, "results": []})
            if self.lectures == 1:
                return httpx.Response(200, json={"status": "running", "running": True, "count": 0, "results": []})
            return httpx.Response(200, json={"status": "done", "running": False, "count": len(self.resultats),
                                             "results": self.resultats})
        return httpx.Response(404)


def enveloppe(gerer):
    """Comme le vrai lycostorrent (`@json_api`) : un JSON 2xx est rendu dans `{"ok": true, "data": …}`."""
    def emballer(req: httpx.Request) -> httpx.Response:
        rep = gerer(req)
        if 200 <= rep.status_code < 300 and rep.headers.get("content-type", "").startswith("application/json"):
            corps = json.loads(rep.content)
            if isinstance(corps, dict) and "ok" not in corps:
                return httpx.Response(rep.status_code, json={"ok": True, "data": corps})
        return rep
    return emballer


@pytest.fixture
def faux(monkeypatch):
    f = FauxLyco()
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(enveloppe(f)))
    return f


class FauxPlex:
    def __init__(self):
        self.appels = 0
        self.panne = False
        self.films = [plex.FilmPlex("/f/1", "Dune", 2021, ()), plex.FilmPlex("/f/2", "Dune", 1984, ()),
                      plex.FilmPlex("/f/3", "Amélie", 2001, ())]
        self.series = [plex.EpisodePlex("/s/1", "Young Sherlock", 1, 1, "t"), plex.EpisodePlex("/s/2", "Young Sherlock", 1, 2, "u"),
                       plex.EpisodePlex("/s/3", "Doctor Who (2005)", 1, 1, "v")]


@pytest.fixture
def faux_plex(monkeypatch):
    from services import runtime_config
    f = FauxPlex()

    async def films(url, jeton, client=None):
        f.appels += 1
        if f.panne:
            raise plex.PlexIndisponible("Plex injoignable")
        assert jeton == "jeton-plex"
        return [plex.BibliothequeFilms("Films", ("/f",), tuple(f.films))]

    async def series(url, jeton, client=None):
        if f.panne:
            raise plex.PlexIndisponible("Plex injoignable")
        return [plex.Bibliotheque("Séries", ("/s",), tuple(f.series))]
    monkeypatch.setattr(plex, "bibliotheques_films", films)
    monkeypatch.setattr(plex, "bibliotheques_series", series)
    lu = runtime_config.effective
    monkeypatch.setattr(runtime_config, "effective", lambda c: {"plex_url": "http://192.168.0.20:32400",
                                                                 "plex_token": crypto.encrypt("jeton-plex")}.get(c) or lu(c))
    return f


@pytest_asyncio.fixture
async def api(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def _regler(api, **kw):
    return await api.put("/api/medias/reglages", json={"url": URL, "cle": CLE, **kw})


# ─── Client seul ─────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_client_envoie_la_cle_et_lit_les_trackers(faux):
    async with lyco_client.ClientLyco(URL, CLE) as c:
        assert [t["id"] for t in await c.trackers()] == ["12", "13"]
        assert (await c.clients())[0]["provider"] == "qbittorrent"


@pytest.mark.asyncio
async def test_cle_refusee(faux):
    with pytest.raises(lyco_client.CleRefusee):
        async with lyco_client.ClientLyco(URL, "mauvaise") as c:
            await c.trackers()


@pytest.mark.asyncio
async def test_injoignable(monkeypatch):
    def coupe(req):
        raise httpx.ConnectError("refusé", request=req)
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(coupe))
    with pytest.raises(lyco_client.LycoInjoignable):
        async with lyco_client.ClientLyco(URL, CLE) as c:
            await c.trackers()


@pytest.mark.parametrize("url", ["http://8.8.8.8:5002", "ftp://192.168.0.10", "http://192.168.0.10:5002/x",
                                 "http://u:p@192.168.0.10:5002"])
@pytest.mark.asyncio
async def test_adresses_refusees(url):
    with pytest.raises(lyco_client.ErreurLyco):
        async with lyco_client.ClientLyco(url, CLE):
            pass


@pytest.mark.asyncio
async def test_seule_l_api_lyco_est_appelee(faux):
    async with lyco_client.ClientLyco(URL, CLE) as c:
        with pytest.raises(lyco_client.ErreurLyco):
            await c.appeler("GET", "/logout")
    assert faux.appels == []


# ─── Réglages ────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_regler_tester_et_cle_jamais_rendue(api, faux, db_session):
    r = await _regler(api)
    assert r.status_code == 200 and CLE not in r.text and r.json()["reglages"]["cle_definie"] is True
    t = await api.post("/api/medias/reglages/tester")
    assert t.json()["ok"] is True and "2 trackers" in t.json()["message"] and CLE not in t.text
    assert (await api.get("/api/medias/reglages")).text.count(CLE) == 0
    c = await reglages.connecteur(db_session)
    assert crypto.decrypt(c.cle_chiffree) == CLE and CLE not in c.cle_chiffree


@pytest.mark.asyncio
async def test_tester_cle_refusee_lisible(api, faux):
    await _regler(api, cle="mauvaise")
    t = await api.post("/api/medias/reglages/tester")
    assert t.json()["ok"] is False and t.json()["reglages"]["dernier_etat"] == "refuse"
    assert "clé d'API" in t.json()["message"] and "Paramètres › API" in t.json()["message"]


@pytest.mark.asyncio
async def test_cle_gardee_mais_pas_vers_une_autre_adresse(api, faux):
    await _regler(api)
    assert (await _regler(api, cle=None)).status_code == 200
    r = await _regler(api, url="http://192.168.0.11:5002", cle=None)
    assert r.status_code == 400 and "ressaisis" in r.json()["detail"]


@pytest.mark.asyncio
async def test_premiere_saisie_sans_cle_refusee(api):
    assert (await _regler(api, cle=None)).status_code == 400


@pytest.mark.asyncio
async def test_adresse_publique_refusee(api):
    assert (await _regler(api, url="http://8.8.8.8:5002")).status_code == 400


@pytest.mark.asyncio
async def test_oublier_puis_409(api, faux, db_session):
    await _regler(api)
    assert (await api.delete("/api/medias/reglages")).json() == {"supprime": True}
    assert await reglages.connecteur(db_session) is None
    assert (await api.post("/api/medias/reglages/tester")).status_code == 409
    assert (await api.get("/api/medias/trackers")).status_code == 409


def test_reserve_a_l_admin_et_interdit_aux_jetons():
    for methode in ("GET", "PUT", "POST", "DELETE"):
        for chemin in ("/api/medias/reglages", "/api/medias/recherche", "/api/medias/recherche/abc", "/api/medias/trackers"):
            assert acces.classer(methode, chemin) == acces.ADMIN
    assert "/api/medias/*" in acces.INTERDIT_AUX_JETONS


def test_modeles_enregistres():
    import models
    for nom in ("LycoConnecteur", "PlexTitre", "PlexTitresReleve"):
        assert nom in models.__all__


# ─── Recherche ───────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_recherche_complete_polling_et_normalisation(api, faux, faux_plex, db_session):
    await _regler(api)
    await possession.rafraichir_si_perime(db_session)
    d = await api.post("/api/medias/recherche", json={"q": "dune", "cat": "video", "trackers": ["12"]})
    assert d.status_code == 200 and d.json() == {"cle": "abc123", "aucun_tracker": False}
    assert faux.starts == [{"q": "dune", "cat": "video", "trackers": ["12"]}]
    en_cours = (await api.get("/api/medias/recherche/abc123")).json()
    assert en_cours["statut"] == "en_cours" and en_cours["resultats"] == []
    fini = (await api.get("/api/medias/recherche/abc123")).json()
    assert fini["statut"] == "terminee"
    titres = [x["titre"] for x in fini["resultats"]]
    # Triés par sources décroissantes, adultes retirés (catégorie 6000-6999, même mêlée à d'autres).
    assert titres == ["Dune.2021.MULTi.1080p.WEB.x264-GRP", "Young.Sherlock.S01.FRENCH.1080p.WEB-GRP",
                      "Inconnu.2020.MULTi.1080p.WEB.x264-GRP"]
    assert fini["adultes_masques"] == 2
    dune = fini["resultats"][0]
    assert dune["taille"] == 1_000_000 and dune["sources"] == 50 and dune["indexeur"] == "Idx"
    assert dune["info_url"] == "http://192.168.0.5/t/1" and dune["lien"].startswith("magnet:")
    assert dune["facettes"] == {"year": 2021} and dune["date"]
    assert [x["deja_possede"] for x in fini["resultats"]] == [True, True, False]
    assert [x["possede_type"] for x in fini["resultats"]] == ["film", "serie", None]


@pytest.mark.asyncio
async def test_deja_possede_seulement_pour_la_video(api, faux, faux_plex, db_session):
    await _regler(api)
    await possession.rafraichir_si_perime(db_session)
    faux.resultats = [_item("Dune.2021.FLAC", categories=(3000,)), _item("Dune.2021.1080p", categories=(2040,))]
    await api.post("/api/medias/recherche", json={"q": "dune"})
    await api.get("/api/medias/recherche/abc123")
    fini = (await api.get("/api/medias/recherche/abc123")).json()
    assert {x["titre"]: x["deja_possede"] for x in fini["resultats"]} == {"Dune.2021.FLAC": None, "Dune.2021.1080p": True}


@pytest.mark.asyncio
async def test_adresses_a_cle_d_indexeur_jamais_relayees(api, faux, faux_plex):
    await _regler(api)
    await api.post("/api/medias/recherche", json={"q": "sherlock"})
    await api.get("/api/medias/recherche/abc123")
    corps = (await api.get("/api/medias/recherche/abc123")).text
    assert "SECRET-INDEXEUR" not in corps


@pytest.mark.asyncio
async def test_adulte_jamais_demande(api, faux):
    await _regler(api)
    r = await api.post("/api/medias/recherche", json={"q": "x", "cat": "adult"})
    assert r.status_code == 422 and faux.starts == []
    for cat in ("video", "music", "game", "app", "other", None):
        assert (await api.post("/api/medias/recherche", json={"q": "x", "cat": cat})).status_code == 200
    assert all(s["cat"] != "adult" for s in faux.starts)


@pytest.mark.asyncio
async def test_requete_vide_et_trackers_invalides(api, faux):
    await _regler(api)
    assert (await api.post("/api/medias/recherche", json={"q": "   "})).status_code == 422
    assert (await api.post("/api/medias/recherche", json={"q": "x", "trackers": ["../../etc"]})).status_code == 422
    assert faux.starts == []


@pytest.mark.asyncio
async def test_aucun_tracker(api, faux):
    await _regler(api)
    r = await api.post("/api/medias/recherche", json={"q": "x", "trackers": ["999"]})
    assert r.json() == {"cle": None, "aucun_tracker": True}


@pytest.mark.asyncio
async def test_recherche_perdue_et_en_erreur(api, faux):
    await _regler(api)
    faux.perdue = True
    assert (await api.get("/api/medias/recherche/abc123")).json()["statut"] == "inconnue"
    faux.perdue, faux.erreur_recherche = False, True
    assert (await api.get("/api/medias/recherche/abc123")).json()["statut"] == "erreur"


@pytest.mark.asyncio
async def test_cle_de_recherche_illisible_refusee(api, faux):
    await _regler(api)
    assert (await api.get("/api/medias/recherche/a b;c")).status_code in (404, 422)
    assert (await api.get("/api/medias/recherche/" + "a" * 300)).status_code == 422


@pytest.mark.asyncio
async def test_lyco_injoignable_message_lisible(api, faux, monkeypatch):
    await _regler(api)

    def coupe(req):
        raise httpx.ConnectError("refusé", request=req)
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(coupe))
    for methode, chemin, corps in (("POST", "/api/medias/recherche", {"q": "x"}), ("GET", "/api/medias/recherche/abc123", None),
                                   ("GET", "/api/medias/trackers", None)):
        r = await api.request(methode, chemin, json=corps)
        assert r.status_code == 502 and "lycostorrent ne répond pas" in r.json()["detail"]


@pytest.mark.asyncio
async def test_cle_refusee_pendant_la_recherche(api, faux):
    await _regler(api, cle="mauvaise")
    r = await api.post("/api/medias/recherche", json={"q": "x"})
    assert r.status_code == 502 and "clé d'API" in r.json()["detail"]


@pytest.mark.asyncio
async def test_non_regle_409(api):
    assert (await api.post("/api/medias/recherche", json={"q": "x"})).status_code == 409


@pytest.mark.asyncio
async def test_trackers_et_clients(api, faux):
    await _regler(api)
    assert (await api.get("/api/medias/trackers")).json()["trackers"][0] == {"id": "12", "label": "Tracker A"}
    assert (await api.get("/api/medias/clients")).json()["clients"] == [{"id": "1", "label": "qbit", "provider": "qbittorrent"}]


@pytest.mark.asyncio
async def test_plex_absent_ou_en_panne_la_recherche_marche(api, faux, faux_plex, db_session):
    await _regler(api)
    faux_plex.panne = True
    await possession.rafraichir_si_perime(db_session)
    await api.post("/api/medias/recherche", json={"q": "x"})
    await api.get("/api/medias/recherche/abc123")
    fini = (await api.get("/api/medias/recherche/abc123")).json()
    assert fini["statut"] == "terminee" and len(fini["resultats"]) == 3
    assert all(x["deja_possede"] is None for x in fini["resultats"])
    assert fini["plex"] == "indisponible"


@pytest.mark.asyncio
async def test_la_requete_de_lecture_ne_lit_jamais_plex(api, faux, faux_plex):
    await _regler(api)
    await api.post("/api/medias/recherche", json={"q": "x"})
    await api.get("/api/medias/recherche/abc123")
    fini = (await api.get("/api/medias/recherche/abc123")).json()
    assert faux_plex.appels == 0                      # cache jamais rempli : pas de badge, mais pas de lecture de Plex
    assert fini["statut"] == "terminee" and all(x["deja_possede"] is None for x in fini["resultats"])


@pytest.mark.asyncio
async def test_plex_non_configure(api, faux):
    await _regler(api)
    await api.post("/api/medias/recherche", json={"q": "x"})
    await api.get("/api/medias/recherche/abc123")
    fini = (await api.get("/api/medias/recherche/abc123")).json()
    assert all(x["deja_possede"] is None for x in fini["resultats"]) and fini["plex"] == "non_configure"


# ─── Filtre adulte (pur) ─────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("item,adulte", [
    ({"categories": [6000]}, True), ({"categories": [6040]}, True), ({"categories": ["6999"]}, True),
    ({"categories": [2000, 6050]}, True), ({"categories": [], "category": 6010}, True),
    ({"categories": [{"id": 6000, "name": "XXX"}]}, True), ({"categories": [{"id": "6040"}]}, True),
    ({"categories": ["XXX/DVD"]}, True), ({"categories": ["Adult"]}, True), ({"category": "Adulte XXX"}, True),
    ({"categories": [{"id": 2040, "name": "Movies/HD"}]}, False), ({"categories": ["Movies/HD"]}, False),
    ({"categories": [2040]}, False), ({"categories": [5999, 7000]}, False), ({"categories": ["abc", None]}, False), ({}, False),
])
def test_est_adulte(item, adulte):
    assert resultats.est_adulte(item) is adulte


def test_normaliser_tolere_les_champs_absents():
    r = resultats.normaliser({"title": "T"})
    assert r["titre"] == "T" and r["taille"] == 0 and r["sources"] == 0 and r["lien"] is None and r["facettes"] == {}
    assert resultats.normaliser({"title": ""}) is None and resultats.normaliser("pas un dict") is None


# ─── Correspondance « déjà possédé » (pur) ───────────────────────────────────────────────────────

@pytest.fixture
def possedes():
    return possession.Possedes(films={possession.cle("Dune"): {2021, 1984}, possession.cle("Amélie"): {2001},
                                      possession.cle("Sans année"): {0}},
                               series={possession.cle("Young Sherlock"), possession.cle("Doctor Who")})


@pytest.mark.parametrize("nom,attendu", [
    ("Dune.2021.MULTi.1080p.WEB.x264-GRP", "film"),
    ("Dune.1984.1080p.BluRay.x264", "film"),
    ("Dune.2022.1080p", "film"),                       # tolérance d'un an (2021 ± 1)
    ("Dune.2000.1080p", None),                        # même titre, autre année
    ("Dune.1080p.WEB", None),                         # sans année et Plex a deux Dune : ambigu, pas marqué
    ("Amelie.1080p.WEB", "film"),                     # sans année, un seul film de ce titre
    ("Amelie.2002.FRENCH.720p.BluRay", "film"),       # accents, casse, ± 1 an
    ("AMÉLIE (2001)", "film"),
    ("Young.Sherlock.2026.S01E02.1080p", "serie"),    # série, année du titre ignorée
    ("Young.Sherlock.S02.MULTi.1080p", "serie"),
    ("Doctor.Who.2005.S03.720p", "serie"),
    ("Sans.Annee.1999.1080p", "film"),                # Plex sans année : le titre suffit
    ("Autre.Chose.2021.1080p", None),
    ("1080p.WEB", None),
    ("", None),
    ("日本語のタイトル.2020.1080p", None),              # clé vide après normalisation : jamais un faux positif
    ("Фильм.S01.1080p", None),
])
def test_correspondance(possedes, nom, attendu):
    assert possession.trouver(nom, possedes) == attendu
    assert possession.possede(nom, possedes) is (attendu is not None)


def test_cles_vides_ignorees_a_l_ecriture_et_a_la_lecture():
    films = [plex.BibliothequeFilms("F", (), (plex.FilmPlex("/a", "日本語", 2020, ()), plex.FilmPlex("/b", "Dune", 2021, ())))]
    bibs = [plex.Bibliotheque("S", (), (plex.EpisodePlex("/c", "Сериал", 1, 1, "t"),))]
    p = possession._cache_de(films, bibs)
    assert "" not in p.films and "" not in p.series and set(p.films) == {"dune"} and p.series == set()
    vide = possession.Possedes(films={"": {2020}}, series={""})       # même un cache déjà pollué ne marque rien
    assert possession.trouver("日本語.2020.1080p", vide) is None and possession.trouver("Сериал.S01.720p", vide) is None


# ─── Cache Plex (6 h), rempli HORS requête ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_charger_ne_lit_que_le_cache(db_session, faux_plex):
    assert await possession.charger(db_session) is None and faux_plex.appels == 0
    assert await possession.rafraichir_si_perime(db_session) == "ok" and faux_plex.appels == 1
    p = await possession.charger(db_session)
    assert possession.possede("Dune.2021.1080p", p) and possession.possede("Young.Sherlock.S01.1080p", p)
    assert possession.possede("Doctor.Who.2005.S01.1080p", p)
    assert faux_plex.appels == 1


@pytest.mark.asyncio
async def test_rafraichissement_une_fois_puis_apres_6_h(db_session, faux_plex):
    await possession.rafraichir_si_perime(db_session)
    assert await possession.rafraichir_si_perime(db_session) == "frais" and faux_plex.appels == 1
    r = await db_session.get(PlexTitresReleve, "plex")
    r.rafraichi_le = datetime.now(timezone.utc) - timedelta(hours=7)
    r.tente_le = datetime.now(timezone.utc) - timedelta(hours=7)
    await db_session.commit()
    faux_plex.films = [plex.FilmPlex("/f/9", "Nouveau", 2024, ())]
    assert await possession.rafraichir_si_perime(db_session) == "ok" and faux_plex.appels == 2
    p = await possession.charger(db_session)
    assert not possession.possede("Dune.2021.1080p", p) and possession.possede("Nouveau.2024.1080p", p)


@pytest.mark.asyncio
async def test_un_autre_processus_a_deja_reserve_le_rafraichissement(db_session, faux_plex):
    """Le droit de lire Plex se prend par un UPDATE conditionnel commité : tente_le récent = on s'abstient."""
    await possession.rafraichir_si_perime(db_session)
    r = await db_session.get(PlexTitresReleve, "plex")
    r.rafraichi_le = datetime.now(timezone.utc) - timedelta(hours=7)
    r.tente_le = datetime.now(timezone.utc) - timedelta(seconds=30)
    await db_session.commit()
    assert await possession.rafraichir_si_perime(db_session) == "pause" and faux_plex.appels == 1


@pytest.mark.asyncio
async def test_panne_garde_l_ancien_cache_et_n_insiste_pas(db_session, faux_plex):
    await possession.rafraichir_si_perime(db_session)
    r = await db_session.get(PlexTitresReleve, "plex")
    r.rafraichi_le = r.tente_le = datetime.now(timezone.utc) - timedelta(hours=7)
    await db_session.commit()
    faux_plex.panne = True
    assert await possession.rafraichir_si_perime(db_session) == "echec"
    p = await possession.charger(db_session)
    assert p is not None and possession.possede("Dune.2021.1080p", p)       # l'ancien cache sert
    appels = faux_plex.appels
    assert await possession.rafraichir_si_perime(db_session) == "pause"
    assert faux_plex.appels == appels                                      # pas de nouvel essai avant quelques minutes
    assert await possession.etat_plex(db_session) == "ok"


@pytest.mark.asyncio
async def test_panne_sans_cache(db_session, faux_plex):
    faux_plex.panne = True
    assert await possession.rafraichir_si_perime(db_session) == "echec"
    assert await possession.charger(db_session) is None
    assert await possession.etat_plex(db_session) == "indisponible"


@pytest.mark.asyncio
async def test_non_configure(db_session):
    assert await possession.rafraichir_si_perime(db_session) == "non_configure"
    assert await possession.charger(db_session) is None
    assert await possession.etat_plex(db_session) == "non_configure"


@pytest.mark.asyncio
async def test_echec_a_l_ecriture_du_cache_sans_exception_ni_cache_casse(db_session, faux_plex, monkeypatch):
    """Chemin IntegrityError : rollback, pas de MissingGreenlet, l'essai est noté et le cache précédent reste lisible."""
    from sqlalchemy.exc import IntegrityError
    await possession.rafraichir_si_perime(db_session)
    r = await db_session.get(PlexTitresReleve, "plex")
    r.rafraichi_le = r.tente_le = datetime.now(timezone.utc) - timedelta(hours=7)
    await db_session.commit()

    async def casse(db, p, maintenant):
        raise IntegrityError("insert", {}, Exception("doublon"))
    monkeypatch.setattr(possession, "_remplacer", casse)
    assert await possession.rafraichir_si_perime(db_session) == "echec"
    p = await possession.charger(db_session)
    assert p is not None and possession.possede("Dune.2021.1080p", p)
    assert (await possession.etat_plex(db_session)) == "ok"
    assert await possession.rafraichir_si_perime(db_session) == "pause"


@pytest.mark.asyncio
async def test_pas_une_copie_de_l_index(db_session, faux_plex):
    """Le cache ne garde que titre normalisé + année : ni chemin de fichier, ni collection."""
    await possession.rafraichir_si_perime(db_session)
    from sqlalchemy import select
    lignes = (await db_session.execute(select(PlexTitre))).scalars().all()
    assert {c.name for c in PlexTitre.__table__.columns} == {"id", "genre", "cle", "annee"}
    assert {(x.genre, x.cle, x.annee) for x in lignes} >= {("film", "dune", 2021), ("film", "dune", 1984),
                                                          ("serie", "youngsherlock", 0), ("serie", "doctorwho", 0)}
    assert any(i.columns.keys() == ["genre", "cle"] for i in PlexTitre.__table__.indexes)


@pytest.mark.asyncio
async def test_planificateur_une_passe(db_session, faux_plex, monkeypatch):
    import database
    monkeypatch.setattr(database, "AsyncSessionLocal", lambda: _Session(db_session))
    from services.medias_recherche import possession as pos
    monkeypatch.setattr(pos, "AsyncSessionLocal", lambda: _Session(db_session))
    await pos.passe()
    assert faux_plex.appels == 1


class _Session:
    def __init__(self, s): self.s = s
    async def __aenter__(self): return self.s
    async def __aexit__(self, *a): return False


# ─── Le reste (client, tri) ──────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_redirection_message_distinct(monkeypatch):
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(lambda r: httpx.Response(301, headers={"location": "https://192.168.0.10:5002/api/lyco/trackers"})))
    with pytest.raises(lyco_client.ErreurLyco) as e:
        async with lyco_client.ClientLyco(URL, CLE) as c:
            await c.trackers()
    assert not isinstance(e.value, lyco_client.CleRefusee) and "redirection" in str(e.value).casefold()
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "/login?next=/api"})))
    with pytest.raises(lyco_client.CleRefusee):
        async with lyco_client.ClientLyco(URL, CLE) as c:
            await c.trackers()


@pytest.mark.asyncio
async def test_autre_erreur_de_transport_lisible(monkeypatch):
    def casse(req):
        raise httpx.ReadError("coupé", request=req)
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(casse))
    with pytest.raises(lyco_client.LycoInjoignable):
        async with lyco_client.ClientLyco(URL, CLE) as c:
            await c.trackers()


@pytest.mark.asyncio
async def test_tri_avant_troncature(api, faux, faux_plex):
    await _regler(api)
    faux.resultats = [_item(f"Titre{i}", seeders=i) for i in range(1200)]
    await api.post("/api/medias/recherche", json={"q": "x"})
    await api.get("/api/medias/recherche/abc123")
    fini = (await api.get("/api/medias/recherche/abc123")).json()
    assert len(fini["resultats"]) == 500 and fini["resultats"][0]["sources"] == 1199 and fini["resultats"][-1]["sources"] == 700


@pytest.mark.asyncio
async def test_reponse_sans_enveloppe_toujours_lue(monkeypatch):
    """Une version de lycostorrent (ou une route) qui rendrait le JSON nu reste lisible."""
    f = FauxLyco()
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(f))
    async with lyco_client.ClientLyco(URL, CLE) as lyco:
        assert [t["id"] for t in await lyco.trackers()] == ["12", "13"]
