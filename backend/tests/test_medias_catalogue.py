"""
lycostorrent piloté par Matothèque — étape 7b : Nouveautés, Découvrir, Veille (plan lycostorrent + SeedMover, D3/D4/D6/D7).
Le FAUX lycostorrent reproduit les formes réelles de la 0.74.0 (voir ses tests/test_lyco_api_browse.py) ET son enveloppe
`{"ok": true, "data": …}` / `{"ok": false, "error", "code"}`. Le faux Plex vient des tests de la recherche. Données FICTIVES.
"""
import json

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from services import acces
from services.medias_recherche import catalogue, possession, resultats
from services.medias_recherche import client as lyco_client
from tests.test_medias_recherche import FauxPlex, enveloppe, faux_plex  # noqa: F401 — fixture réutilisée

URL = "http://192.168.0.10:5002"
CLE = "cle-api-fictive-123"
MAGNET = "magnet:?xt=urn:btih:aaaa1111&dn=Dune"
LIEN_INDEXEUR = "http://192.168.0.5:9117/dl/x?apikey=SECRET-INDEXEUR&file=1"
INFO_AVEC_CLE = "http://192.168.0.5/t/2?apikey=SECRET-INDEXEUR"
EXCEPTION_LYCO = "Échec de l'envoi : connexion refusée vers SECRET-INDEXEUR"


def tv(guid="g1", title="Dune.2021.MULTi.1080p.WEB.x264-GRP", download=MAGNET, adult=False, seeders=50, **kw):
    """`torrent_view` de lycostorrent 0.74.0 (app/lyco/latest.py). `...` = champ absent (ancien cache)."""
    v = {"guid": guid, "adult": adult, "title": title, "download": download, "info_url": "http://192.168.0.5/t/1", "size": 4_000_000_000,
         "seeders": seeders, "leechers": 2, "indexer": "Idx", "provider": "jackett", "pub_display": "il y a 2 j", "pub_ts": 1_700_000_000,
         "badges": ["1080p", "WEB", "x264", "MULTi"]}
    v.update(kw)
    return {k: x for k, x in v.items() if x is not ...}


def ident(guid, indexer="Idx", download=MAGNET):
    """L'identifiant que le serveur donne au navigateur pour ce torrent."""
    return catalogue.identifiant({"guid": guid, "indexer": indexer, "download": download})


def groupes():
    return [
        {"clean_title": "Dune", "year": 2021, "media_type": "movie", "tmdb_id": 42, "title": "Dune", "vote": 8.0, "seeders": 50,
         "poster_url": "https://image.tmdb.org/t/p/w342/dune.jpg",
         "torrents": [tv("g-dune-1"), tv("g-dune-2", title="Dune.2021.2160p.UHD", seeders=10, download=MAGNET + "2"),
                      tv("g-adulte", title="Dune.XXX", adult=True, download=MAGNET + "3")]},
        # Lycostorrent 0.74 met le LIEN dans `guid` quand l'indexeur n'en donne pas : il ne doit jamais atteindre le navigateur.
        {"clean_title": "Young Sherlock", "year": 2022, "media_type": "tv", "tmdb_id": 7, "title": "Young Sherlock", "seeders": 20,
         "poster_url": "https://image.tmdb.org/t/p/w342/ys.jpg?apikey=SECRET-AFFICHE",
         "torrents": [tv(LIEN_INDEXEUR, title="Young.Sherlock.S01.FRENCH.1080p.WEB-GRP", download=LIEN_INDEXEUR,
                         info_url=INFO_AVEC_CLE, seeders=20)]},
        # Ancien cache : ni `guid` ni `adult`.
        {"clean_title": "Inconnu", "year": 2020, "torrents": [tv(guid=..., adult=..., title="Inconnu.2020.1080p", download=MAGNET + "4", seeders=3)]},
        # Groupe entièrement adulte : disparaît.
        {"clean_title": "Xxx", "year": 2020, "torrents": [tv("g-x", title="Xxx.2020", adult=True, download=MAGNET + "5")]},
    ]


def watches():
    return [
        {"id": 3, "title": "Dune", "year": 2021, "media_type": "movie", "status": "active", "continuous": False,
         "last_checked_at": "2026-12-16 10:00:00", "matched_at": "2026-12-16 09:00:00", "download_client_id": 1,
         "matches": [{"id": 31, "matched_at": "2026-12-16 09:00:00", "title": "Dune.2021.2160p.UHD", "info_url": "http://192.168.0.5/t/9",
                      "indexer": "Idx", "seeders": 12, "size": 8_000_000_000, "send_state": "pending"},
                     {"id": 32, "matched_at": "2026-12-15 09:00:00", "title": "Dune.2021.1080p", "info_url": INFO_AVEC_CLE,
                      "indexer": "Idx", "seeders": 5, "size": 4_000_000_000, "send_state": "done"}]},
        {"id": 4, "title": "Contenu pour adultes", "year": None, "media_type": "adult", "status": "active", "continuous": True,
         "last_checked_at": None, "matched_at": None, "download_client_id": None, "matches": []},
    ]


class FauxLyco:
    def __init__(self):
        self.cle = CLE
        self.appels: list[tuple[str, str]] = []
        self.downloads: list[dict] = []
        self.envois: list[tuple[int, dict]] = []
        self.groupes = groupes()
        self.modules = [{"id": "movies", "label": "Films", "media_type": "movie"}, {"id": "tv", "label": "Séries", "media_type": "tv"},
                        {"id": "music", "label": "Musique", "media_type": None}]
        self.cache_decouvrir = True
        self.veilles = watches()
        self.deja_envoyees: set[int] = {32}
        self.occupe = False
        self.trouve = True
        self.delai_verification = False
        self.statut_download = 200
        self.erreur_proposition: tuple[int, str] | None = None
        self.panne = False

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.appels.append((req.method, req.url.path))
        if req.headers.get("x-api-key") != self.cle:
            return httpx.Response(401, json={"error": "Unauthorized"})
        if self.panne:
            raise httpx.ConnectError("refus")
        p = req.url.path
        if p == "/api/lyco/latest/modules":
            return httpx.Response(200, json={"modules": self.modules})
        if p == "/api/lyco/clients":
            return httpx.Response(200, json={"clients": [{"id": 1, "label": "qbit", "provider": "qbittorrent"}]})
        if p.startswith("/api/lyco/latest/"):
            if p.rsplit("/", 1)[1] not in {m["id"] for m in self.modules}:
                return httpx.Response(400, json={"ok": False, "error": "module inconnu", "code": "BAD_REQUEST"})
            return httpx.Response(200, json={"groups": self.groupes, "errors": [{"tracker": "T1", "error": "boom"}], "fallback": False, "cached": True})
        if p in ("/api/lyco/discover/movies", "/api/lyco/discover/tv"):
            items = [{"tmdb_id": 42, "media_type": "movie", "title": "Dune", "original_title": "Dune", "year": "2021", "vote": 8.0,
                      "poster_url": "https://image.tmdb.org/t/p/w342/dune.jpg", "torrent_count": 2},
                     {"tmdb_id": 99, "media_type": "movie", "title": "Adulte", "year": "2020", "vote": 1.0, "poster_url": None, "adult": True},
                     {"tmdb_id": 43, "media_type": "movie", "title": "Sans Plex", "year": "2023", "vote": 6.5, "poster_url": None, "torrent_count": 0}]
            return httpx.Response(200, json={"items": items, "cached": self.cache_decouvrir})
        if p == "/api/lyco/discover/torrents/movie/42":
            return httpx.Response(200, json={"torrents": [tv("g-d1"), tv(LIEN_INDEXEUR, download=LIEN_INDEXEUR, title="Dune.2021.720p"),
                                                          tv("g-ad", adult=True, download=MAGNET + "6")]})
        if p.startswith("/api/lyco/discover/torrents/"):
            return httpx.Response(200, json={"torrents": []})
        if p == "/api/lyco/discover/detail/movie/42":
            return httpx.Response(200, json={"tmdb_id": 42, "media_type": "movie", "title": "Dune", "overview": "Sur Arrakis…", "year": "2021",
                                             "vote": 8.0, "genres": ["SF", "Aventure"], "poster_url": "https://image.tmdb.org/t/p/w342/dune.jpg",
                                             "backdrop_url": None, "trailer_embed_url": "https://www.youtube-nocookie.com/embed/x"})
        if p.startswith("/api/lyco/discover/detail/"):
            return httpx.Response(404, json={"ok": False, "error": "titre introuvable", "code": "NOT_FOUND"})
        if p == "/api/lyco/veille/watches":
            return httpx.Response(200, json={"watches": self.veilles})
        if p == "/api/lyco/download" and req.method == "POST":
            self.downloads.append(json.loads(req.content))
            if self.statut_download == 200:
                return httpx.Response(200, json={"client": "qbit"})
            if self.statut_download == 400:
                return httpx.Response(400, json={"ok": False, "error": EXCEPTION_LYCO, "code": "BAD_REQUEST"})
            return httpx.Response(self.statut_download, json={"ok": False, "error": "client introuvable", "code": "NOT_FOUND"})
        if p.startswith("/api/lyco/veille/match/") and p.endswith("/send") and req.method == "POST":
            mid = int(p.split("/")[-2])
            self.envois.append((mid, json.loads(req.content)))
            if self.erreur_proposition:
                return httpx.Response(self.erreur_proposition[0], json={"ok": False, "error": self.erreur_proposition[1], "code": "X"})
            if mid not in {m["id"] for w in self.veilles for m in w["matches"]}:
                return httpx.Response(404, json={"ok": False, "error": "Proposition introuvable.", "code": "NOT_FOUND"})
            if mid in self.deja_envoyees:
                return httpx.Response(409, json={"ok": False, "error": "Proposition déjà envoyée.", "code": "CONFLICT"})
            self.deja_envoyees.add(mid)
            return httpx.Response(200, json={"client": "qbit"})
        if p.startswith("/api/lyco/veille/") and req.method == "POST":
            wid, action = int(p.split("/")[-2]), p.split("/")[-1]
            if wid not in {w["id"] for w in self.veilles}:
                return httpx.Response(404, json={"ok": False, "error": "Veille introuvable.", "code": "NOT_FOUND"})
            if action == "check":
                if self.delai_verification:
                    raise httpx.ReadTimeout("trop long")
                return httpx.Response(200, json={"busy": self.occupe, "found": self.trouve and not self.occupe})
            return httpx.Response(200, json={"status": "paused" if action == "pause" else "active"})
        return httpx.Response(404, json={"ok": False, "error": "x", "code": "NOT_FOUND"})


@pytest.fixture
def faux(monkeypatch):
    f = FauxLyco()
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(enveloppe(f)))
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


async def _regler(api):
    return await api.put("/api/medias/reglages", json={"url": URL, "cle": CLE})


def _pas_de_lien_d_indexeur(corps: str):
    for secret in ("SECRET-INDEXEUR", "SECRET-AFFICHE", "9117", "apikey"):
        assert secret not in corps


# ─── Protection ──────────────────────────────────────────────────────────────────────────────────

def test_toutes_les_routes_7b_sont_admin_et_interdites_aux_jetons():
    chemins = [("GET", "/api/medias/nouveautes/modules"), ("GET", "/api/medias/nouveautes/{module}"),
               ("POST", "/api/medias/nouveautes/envoi"), ("GET", "/api/medias/decouvrir/{categorie}"),
               ("GET", "/api/medias/decouvrir/detail/{media_type}/{tmdb_id}"), ("GET", "/api/medias/decouvrir/torrents/{media_type}/{tmdb_id}"),
               ("POST", "/api/medias/decouvrir/envoi"), ("GET", "/api/medias/veille"), ("POST", "/api/medias/veille/{wid}/verifier"),
               ("POST", "/api/medias/veille/{wid}/pause"), ("POST", "/api/medias/veille/{wid}/reprise"),
               ("POST", "/api/medias/veille/propositions/{mid}/envoi")]
    for m, c in chemins:
        assert acces.classer(m, c) == acces.ADMIN, c
    assert "/api/medias/*" in acces.INTERDIT_AUX_JETONS


def test_les_routes_7b_existent():
    from main import app
    chemins = {getattr(r, "path", "") for r in app.router.routes}
    for c in ("/api/medias/nouveautes/modules", "/api/medias/nouveautes/{module}", "/api/medias/nouveautes/envoi",
              "/api/medias/decouvrir/{categorie}", "/api/medias/veille", "/api/medias/veille/propositions/{mid}/envoi"):
        assert c in chemins


@pytest.mark.asyncio
async def test_non_regle_409(api):
    for chemin in ("/nouveautes/modules", "/nouveautes/movies", "/decouvrir/movies", "/veille"):
        assert (await api.get(f"/api/medias{chemin}")).status_code == 409, chemin
    assert (await api.post("/api/medias/veille/3/verifier")).status_code == 409
    assert (await api.post("/api/medias/veille/propositions/31/envoi", json={"client_id": "1"})).status_code == 409


# ─── Identifiants (fonctions pures) ──────────────────────────────────────────────────────────────

def test_identifiant_guid_sobre_garde_sinon_empreinte():
    a = catalogue.identifiant({"guid": "g-1", "indexer": "A", "download": MAGNET})
    assert a.startswith("i-") and "g-1" not in a
    assert a == catalogue.identifiant({"guid": "g-1", "indexer": "A", "download": MAGNET + "x"})        # le lien ne compte pas ici
    assert a != catalogue.identifiant({"guid": "g-1", "indexer": "B", "download": MAGNET})             # même guid, autre indexeur
    h = catalogue.identifiant({"guid": LIEN_INDEXEUR, "download": LIEN_INDEXEUR})
    assert h.startswith("h-") and "http" not in h and "apikey" not in h
    assert catalogue.identifiant({"download": MAGNET}) == catalogue.identifiant({"guid": MAGNET, "download": MAGNET})   # repli = lien
    assert catalogue.identifiant({"guid": "http://x/y", "download": MAGNET}).startswith("h-")                        # guid en URL
    assert catalogue.identifiant({"guid": "", "download": ""}) is None
    assert catalogue.identifiant({"download": MAGNET}) != catalogue.identifiant({"download": MAGNET + "2"})


def test_trouver_titre():
    p = possession.Possedes(films={possession.cle("Dune"): {2021}}, series={possession.cle("Young Sherlock")})
    assert possession.trouver_titre("Dune", 2021, "movie", p) == "film"
    assert possession.trouver_titre("Dune", 2022, "movie", p) == "film"       # tolérance d'un an
    assert possession.trouver_titre("Dune", 1984, "movie", p) is None
    assert possession.trouver_titre("Dune", None, "movie", p) == "film"
    assert possession.trouver_titre("Young Sherlock (2022)", 2022, "tv", p) == "serie"
    assert possession.trouver_titre("Dune", 2021, "tv", p) is None
    assert possession.trouver_titre("Dune", 2021, None, p) is None
    assert possession.trouver_titre("???", 2021, "movie", p) is None


# ─── Nouveautés ──────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_modules(api, faux):
    await _regler(api)
    r = await api.get("/api/medias/nouveautes/modules")
    assert r.status_code == 200
    assert r.json()["modules"] == [{"id": "movies", "label": "Films", "media_type": "movie"},
                                   {"id": "tv", "label": "Séries", "media_type": "tv"},
                                   {"id": "music", "label": "Musique", "media_type": None}]


@pytest.mark.asyncio
async def test_nouveautes_normalisees_sans_adulte_sans_lien_d_indexeur(api, faux, faux_plex):
    await _regler(api)
    r = await api.get("/api/medias/nouveautes/movies")
    assert r.status_code == 200
    d = r.json()
    _pas_de_lien_d_indexeur(r.text)
    titres = [g["titre"] for g in d["groupes"]]
    assert titres == ["Dune", "Young Sherlock", "Inconnu"]                      # le groupe adulte disparaît, l'adulte d'un groupe aussi
    dune = d["groupes"][0]
    assert [t["guid"] for t in dune["torrents"]] == [ident("g-dune-1"), ident("g-dune-2")]
    assert dune["torrents"][0]["lien"] == MAGNET and dune["torrents"][0]["badges"] == ["1080p", "WEB", "x264", "MULTi"]
    assert dune["annee"] == 2021 and dune["tmdb_id"] == 42
    assert "affiche" not in dune and "image.tmdb.org" not in r.text                  # aucune affiche : rien d'Internet pour le navigateur
    ys = d["groupes"][1]
    assert ys["torrents"][0]["lien"] is None and ys["torrents"][0]["info_url"] is None and ys["torrents"][0]["guid"].startswith("h-")
    ancien = d["groupes"][2]
    assert ancien["torrents"][0]["guid"].startswith("h-")                     # pas de guid : repli sur l'empreinte du lien
    assert d["trackers_en_erreur"] == ["T1"]


@pytest.mark.asyncio
async def test_nouveautes_deja_dans_plex_d_apres_le_cache(api, faux, faux_plex, db_session):
    await _regler(api)
    await possession.rafraichir_si_perime(db_session)
    faux_plex.appels = 0
    faux.groupes = [g for g in groupes() if g["clean_title"] in ("Dune", "Young Sherlock")]
    d = (await api.get("/api/medias/nouveautes/movies")).json()
    assert d["plex"] == "ok"
    dune, ys = d["groupes"]
    assert dune["deja_possede"] is True and dune["possede_type"] == "film"
    assert dune["torrents"][0]["deja_possede"] is True
    assert ys["deja_possede"] is True and ys["possede_type"] == "serie"
    assert faux_plex.appels == 0                                                  # jamais Plex en direct


@pytest.mark.asyncio
async def test_nouveautes_musique_sans_plex(api, faux, faux_plex, db_session):
    await _regler(api)
    await possession.rafraichir_si_perime(db_session)
    faux.groupes = [{"clean_title": "Dune", "year": 2021, "title": "Dune (OST)", "artist": "Zimmer", "torrents": [tv("m1")]}]
    g = (await api.get("/api/medias/nouveautes/music")).json()["groupes"][0]
    assert g["deja_possede"] is None and g["artiste"] == "Zimmer" and g["torrents"][0]["deja_possede"] is None


@pytest.mark.asyncio
async def test_nouveautes_sans_plex_la_liste_marche(api, faux):
    await _regler(api)
    d = (await api.get("/api/medias/nouveautes/movies")).json()
    assert d["plex"] == "non_configure" and d["groupes"][0]["deja_possede"] is None


@pytest.mark.asyncio
async def test_nouveautes_module_invalide_ou_inconnu(api, faux):
    await _regler(api)
    assert (await api.get("/api/medias/nouveautes/a%20b")).status_code == 422
    r = await api.get("/api/medias/nouveautes/inconnu")
    assert r.status_code == 502 and "refuse" in r.json()["detail"]                 # lycostorrent répond 400 : lisible


@pytest.mark.asyncio
async def test_envoi_nouveaute_avec_guid(api, faux):
    await _regler(api)
    r = await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": ident("g-dune-2"), "client_id": "1", "categorie": " films "})
    assert r.status_code == 200 and r.json() == {"envoye": True, "client": "qbit"}
    assert faux.downloads == [{"url": MAGNET + "2", "client_id": 1, "category": "films"}]       # le lien vient de lycostorrent


@pytest.mark.asyncio
async def test_envoi_nouveaute_sans_guid_repli_sur_l_empreinte_du_lien(api, faux):
    await _regler(api)
    d = (await api.get("/api/medias/nouveautes/movies")).json()
    ancien = d["groupes"][2]["torrents"][0]["guid"]
    sherlock = d["groupes"][1]["torrents"][0]["guid"]
    for ident, lien in ((ancien, MAGNET + "4"), (sherlock, LIEN_INDEXEUR)):
        r = await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": ident, "client_id": "1"})
        assert r.status_code == 200, r.text
        assert faux.downloads[-1]["url"] == lien
        _pas_de_lien_d_indexeur(r.text)


@pytest.mark.asyncio
async def test_envoi_nouveaute_refuse_l_adulte_et_l_inconnu(api, faux):
    await _regler(api)
    # Le torrent adulte est retrouvé (lycostorrent ancien qui ne filtrerait pas) : refusé, rien n'est envoyé.
    r = await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": ident("g-adulte"), "client_id": "1"})
    assert r.status_code == 422 and faux.downloads == []
    r = await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": "n-existe-pas", "client_id": "1"})
    assert r.status_code == 404 and faux.downloads == []
    assert (await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": "", "client_id": "1"})).status_code == 422
    assert (await api.post("/api/medias/nouveautes/envoi", json={"module": "../x", "guid": "g", "client_id": "1"})).status_code == 422
    assert (await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": "g", "client_id": "1", "categorie": "a/b"})).status_code == 422


@pytest.mark.asyncio
async def test_envoi_nouveaute_lien_inutilisable_refuse(api, faux):
    await _regler(api)
    faux.groupes = [{"clean_title": "Z", "torrents": [tv("g-js", download="javascript:alert(1)"), tv("g-vide", download="")]}]
    for g in ("g-js", "g-vide"):
        assert (await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": ident(g), "client_id": "1"})).status_code in (404, 422)
    assert faux.downloads == []


@pytest.mark.asyncio
async def test_envoi_nouveaute_erreurs_du_client_torrent(api, faux):
    await _regler(api)
    corps = {"module": "movies", "guid": ident("g-dune-1"), "client_id": "9"}
    faux.statut_download = 404
    assert (await api.post("/api/medias/nouveautes/envoi", json=corps)).status_code == 404
    faux.statut_download = 400
    r = await api.post("/api/medias/nouveautes/envoi", json=corps)
    assert r.status_code == 502
    _pas_de_lien_d_indexeur(r.text)


@pytest.mark.asyncio
async def test_envoi_nouveaute_peut_etre_abouti(api, faux, monkeypatch):
    await _regler(api)
    base = faux.__call__

    def lent(req):
        if req.url.path == "/api/lyco/download":
            raise httpx.ReadTimeout("délai")
        return base(req)
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(enveloppe(lent)))
    r = await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": ident("g-dune-1"), "client_id": "1"})
    assert r.status_code == 502 and "peut-être abouti" in r.json()["detail"]


# ─── Découvrir ───────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_grille_decouvrir(api, faux, faux_plex, db_session):
    await _regler(api)
    await possession.rafraichir_si_perime(db_session)
    r = await api.get("/api/medias/decouvrir/movies")
    assert r.status_code == 200
    d = r.json()
    assert [c["titre"] for c in d["items"]] == ["Dune", "Sans Plex"]                # adulte retiré
    assert d["items"][0] == {"tmdb_id": 42, "media_type": "movie", "titre": "Dune", "annee": 2021, "note": 8.0,
                             "nb_torrents": 2,
                             "deja_possede": True, "possede_type": "film"}
    assert d["items"][1]["deja_possede"] is False and d["en_cache"] is True and d["plex"] == "ok"
    faux.cache_decouvrir = False
    assert (await api.get("/api/medias/decouvrir/movies")).json()["en_cache"] is False


@pytest.mark.asyncio
async def test_grille_decouvrir_categorie_inconnue(api, faux):
    await _regler(api)
    assert (await api.get("/api/medias/decouvrir/musique")).status_code == 422


@pytest.mark.asyncio
async def test_detail_decouvrir_sans_bande_annonce(api, faux, faux_plex):
    await _regler(api)
    r = await api.get("/api/medias/decouvrir/detail/movie/42")
    assert r.status_code == 200
    f = r.json()["fiche"]
    assert f["titre"] == "Dune" and f["resume"] == "Sur Arrakis…" and f["genres"] == ["SF", "Aventure"]
    assert "youtube" not in r.text and "trailer" not in r.text
    assert (await api.get("/api/medias/decouvrir/detail/movie/43")).status_code == 502          # 404 lycostorrent : lisible
    assert (await api.get("/api/medias/decouvrir/detail/music/42")).status_code == 422


@pytest.mark.asyncio
async def test_torrents_decouvrir(api, faux, faux_plex, db_session):
    await _regler(api)
    await possession.rafraichir_si_perime(db_session)
    r = await api.get("/api/medias/decouvrir/torrents/movie/42")
    assert r.status_code == 200
    _pas_de_lien_d_indexeur(r.text)
    t = r.json()["torrents"]
    assert len(t) == 2 and t[0]["deja_possede"] is True and t[1]["lien"] is None and t[1]["guid"].startswith("h-")
    assert (await api.get("/api/medias/decouvrir/torrents/movie/5")).json() == {"torrents": []}
    assert (await api.get("/api/medias/decouvrir/torrents/movie/0")).status_code == 422


@pytest.mark.asyncio
async def test_envoi_decouvrir(api, faux):
    await _regler(api)
    id_lien = (await api.get("/api/medias/decouvrir/torrents/movie/42")).json()["torrents"][1]["guid"]
    corps = {"media_type": "movie", "tmdb_id": 42, "client_id": "1"}
    r = await api.post("/api/medias/decouvrir/envoi", json={**corps, "guid": id_lien})
    assert r.status_code == 200 and faux.downloads == [{"url": LIEN_INDEXEUR, "client_id": 1}]
    _pas_de_lien_d_indexeur(r.text)
    assert (await api.post("/api/medias/decouvrir/envoi", json={**corps, "guid": ident("g-d1")})).status_code == 200
    assert (await api.post("/api/medias/decouvrir/envoi", json={**corps, "guid": ident("g-ad")})).status_code == 422
    assert (await api.post("/api/medias/decouvrir/envoi", json={**corps, "guid": "inconnu"})).status_code == 404
    assert (await api.post("/api/medias/decouvrir/envoi", json={**corps, "tmdb_id": 5, "guid": ident("g-d1")})).status_code == 404
    assert len(faux.downloads) == 2


# ─── Veille ──────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_veilles_lues_sans_lien_ni_adulte(api, faux, faux_plex, db_session):
    await _regler(api)
    await possession.rafraichir_si_perime(db_session)
    r = await api.get("/api/medias/veille")
    assert r.status_code == 200
    _pas_de_lien_d_indexeur(r.text)
    v = r.json()["veilles"]
    assert [x["titre"] for x in v] == ["Dune"]                                   # la veille adulte n'existe pas pour Matothèque
    assert v[0]["statut"] == "active" and v[0]["continue"] is False
    p = v[0]["propositions"]
    assert [(x["id"], x["envoyee"]) for x in p] == [(31, False), (32, True)]
    assert p[0]["info_url"] == "http://192.168.0.5/t/9" and p[1]["info_url"] is None and p[0]["deja_possede"] is True
    assert all("lien" not in x and "download" not in x for x in p)


@pytest.mark.asyncio
async def test_verifier_une_veille(api, faux):
    await _regler(api)
    r = await api.post("/api/medias/veille/3/verifier")
    assert r.status_code == 200 and r.json() == {"occupe": False, "trouve": True}
    faux.occupe = True
    assert (await api.post("/api/medias/veille/3/verifier")).json() == {"occupe": True, "trouve": False}
    faux.occupe, faux.trouve = False, False
    assert (await api.post("/api/medias/veille/3/verifier")).json() == {"occupe": False, "trouve": False}


@pytest.mark.asyncio
async def test_verifier_veille_inconnue_404_et_delai_long_504(api, faux):
    await _regler(api)
    assert (await api.post("/api/medias/veille/99/verifier")).status_code == 404
    faux.delai_verification = True
    r = await api.post("/api/medias/veille/3/verifier")
    assert r.status_code == 504 and "dans quelques minutes" in r.json()["detail"]


@pytest.mark.asyncio
async def test_verifier_utilise_un_delai_plus_long(api, faux, monkeypatch):
    await _regler(api)
    vus: list = []
    base = httpx.AsyncClient.request

    async def espion(self, methode, url, **kw):
        vus.append((str(url), kw.get("timeout")))
        return await base(self, methode, url, **kw)
    monkeypatch.setattr(httpx.AsyncClient, "request", espion)
    await api.post("/api/medias/veille/3/verifier")
    await api.get("/api/medias/veille")
    delais = dict(vus)
    assert delais["/api/lyco/veille/3/check"].read >= 120
    assert delais["/api/lyco/veille/watches"] is None                              # les autres gardent le délai ordinaire


@pytest.mark.asyncio
async def test_pause_et_reprise(api, faux):
    await _regler(api)
    assert (await api.post("/api/medias/veille/3/pause")).json() == {"statut": "paused"}
    assert (await api.post("/api/medias/veille/3/reprise")).json() == {"statut": "active"}
    assert (await api.post("/api/medias/veille/99/pause")).status_code == 404
    assert (await api.post("/api/medias/veille/99/reprise")).status_code == 404
    assert (await api.post("/api/medias/veille/0/pause")).status_code == 422


@pytest.mark.asyncio
async def test_envoyer_une_proposition_puis_409(api, faux):
    await _regler(api)
    r = await api.post("/api/medias/veille/propositions/31/envoi", json={"client_id": "1", "categorie": "films"})
    assert r.status_code == 200 and r.json() == {"envoye": True, "client": "qbit"}
    assert faux.envois == [(31, {"client_id": 1, "category": "films"})]
    r = await api.post("/api/medias/veille/propositions/31/envoi", json={"client_id": "1"})
    assert r.status_code == 409 and "déjà été envoyée" in r.json()["detail"]
    assert (await api.get("/api/medias/reglages")).json()["reglages"]["dernier_etat"] == "ok"       # un refus fonctionnel n'est pas une panne


@pytest.mark.asyncio
async def test_proposition_deja_envoyee_cote_lyco_409(api, faux):
    await _regler(api)
    assert (await api.post("/api/medias/veille/propositions/32/envoi", json={"client_id": "1"})).status_code == 409


@pytest.mark.asyncio
async def test_proposition_inconnue_ou_client_inconnu_404_distincts(api, faux):
    await _regler(api)
    r = await api.post("/api/medias/veille/propositions/999/envoi", json={"client_id": "1"})
    assert r.status_code == 404 and "Proposition" in r.json()["detail"]
    faux.envois.clear()
    r = await api.post("/api/medias/veille/propositions/31/envoi", json={"client_id": "9"})
    assert r.status_code == 404 and "Client torrent" in r.json()["detail"]
    assert faux.envois == []                                                     # le client est vérifié AVANT : rien n'est envoyé
    assert ("GET", "/api/lyco/clients") in faux.appels


@pytest.mark.asyncio
async def test_proposition_refus_400_sans_fuite(api, faux):
    await _regler(api)
    faux.erreur_proposition = (400, EXCEPTION_LYCO)
    r = await api.post("/api/medias/veille/propositions/31/envoi", json={"client_id": "1"})
    assert r.status_code == 502
    _pas_de_lien_d_indexeur(r.text)


@pytest.mark.asyncio
async def test_proposition_envoi_incertain(api, faux, monkeypatch):
    await _regler(api)
    base = faux.__call__

    def lent(req):
        if "/match/" in req.url.path:
            raise httpx.ReadTimeout("délai")
        return base(req)
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(enveloppe(lent)))
    r = await api.post("/api/medias/veille/propositions/31/envoi", json={"client_id": "1"})
    assert r.status_code == 502 and "peut-être abouti" in r.json()["detail"]


@pytest.mark.asyncio
async def test_proposition_corps_invalide(api, faux):
    await _regler(api)
    assert (await api.post("/api/medias/veille/propositions/31/envoi", json={})).status_code == 422
    assert (await api.post("/api/medias/veille/propositions/31/envoi", json={"client_id": "a b"})).status_code == 422
    assert (await api.post("/api/medias/veille/propositions/31/envoi", json={"client_id": "1", "categorie": "a/b"})).status_code == 422
    assert faux.envois == []


@pytest.mark.asyncio
async def test_lyco_injoignable_message_lisible(api, faux):
    await _regler(api)
    faux.panne = True
    for chemin in ("/nouveautes/movies", "/decouvrir/movies", "/veille"):
        r = await api.get(f"/api/medias{chemin}")
        assert r.status_code == 502 and "lycostorrent" in r.json()["detail"], chemin
    assert (await api.post("/api/medias/veille/3/verifier")).status_code == 502
    assert (await api.get("/api/medias/reglages")).json()["reglages"]["dernier_etat"] == "injoignable"


@pytest.mark.asyncio
async def test_cle_refusee(api, faux):
    await _regler(api)
    faux.cle = "autre"
    r = await api.get("/api/medias/veille")
    assert r.status_code == 502 and "refuse" in r.json()["detail"]


# ─── Relectures du 17/12 ─────────────────────────────────────────────────────────────────────────

def test_meme_guid_chez_deux_indexeurs_deux_identifiants():
    assert ident("g", "A") != ident("g", "B")


@pytest.mark.asyncio
async def test_identifiant_ambigu_409_rien_envoye(api, faux):
    await _regler(api)
    faux.groupes = [{"clean_title": "Z", "torrents": [tv("dup", download=MAGNET), tv("dup", download=MAGNET + "AUTRE")]}]
    r = await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": ident("dup"), "client_id": "1"})
    assert r.status_code == 409 and "ambigu" in r.json()["detail"] and faux.downloads == []


@pytest.mark.asyncio
async def test_doublon_au_meme_lien_inoffensif(api, faux):
    await _regler(api)
    faux.groupes = [{"clean_title": "Z", "torrents": [tv("dup")]}, {"clean_title": "Z2", "torrents": [tv("dup")]}]
    r = await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": ident("dup"), "client_id": "1"})
    assert r.status_code == 200 and len(faux.downloads) == 1


@pytest.mark.asyncio
async def test_decouvrir_identifiant_ambigu_409(api, faux, monkeypatch):
    await _regler(api)
    base = faux.__call__

    def double(req):
        if req.url.path == "/api/lyco/discover/torrents/movie/42":
            return httpx.Response(200, json={"torrents": [tv("dup", download=MAGNET), tv("dup", download=MAGNET + "2")]})
        return base(req)
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(enveloppe(double)))
    r = await api.post("/api/medias/decouvrir/envoi", json={"media_type": "movie", "tmdb_id": 42, "guid": ident("dup"), "client_id": "1"})
    assert r.status_code == 409 and faux.downloads == []


def test_adulte_ecarte_a_chaque_niveau():
    t = tv("ok")
    assert catalogue.groupe({"clean_title": "A", "adult": True, "torrents": [t]}, "movie", None) is None
    assert catalogue.groupe({"clean_title": "A", "category": 6040, "torrents": [t]}, "movie", None) is None
    assert catalogue.groupe({"clean_title": "A", "torrents": [t]}, "movie", None) is not None
    assert catalogue.carte({"tmdb_id": 1, "title": "A", "adult": True}, "movie", None) is None
    assert catalogue.carte({"tmdb_id": 1, "title": "A", "categories": [6000]}, "movie", None) is None
    assert catalogue.carte({"tmdb_id": 1, "title": "A"}, "movie", None) is not None
    assert catalogue.fiche({"title": "A", "adult": True}, "movie", None) is None
    assert catalogue.fiche({"title": "A", "category": 6010}, "movie", None) is None
    assert catalogue.proposition({"id": 1, "title": "A", "adult": True}, None) is None
    assert catalogue.proposition({"id": 1, "title": "A", "categories": [6040]}, None) is None
    assert catalogue.proposition({"id": 1, "title": "A"}, None) is not None
    assert catalogue.veille({"id": 1, "title": "A", "adult": True, "matches": []}, None) is None
    assert catalogue.veille({"id": 1, "title": "A", "media_type": "adult", "matches": []}, None) is None


@pytest.mark.parametrize("url,garde", [
    ("http://t.fictif/details.php?id=12", True),
    ("https://t.fictif/torrents/12", True),
    ("http://t.fictif/d?apikey=X", False), ("http://t.fictif/d?api_key=X", False), ("http://t.fictif/d?API-KEY=X", False),
    ("http://t.fictif/d?passkey=X", False), ("http://t.fictif/d?password=X", False), ("http://t.fictif/d?pass=X", False),
    ("http://t.fictif/d?token=X", False), ("http://t.fictif/d?secret=X", False), ("http://t.fictif/d?torrent_pass=X", False),
    ("http://t.fictif/d?id=1&auth=X", False), ("http://t.fictif/d?sig=X", False),
    ("http://t.fictif/d#token=X", False), ("http://user:mdp@t.fictif/d", False), ("http://user@t.fictif/d", False),
    ("javascript:alert(1)", False), ("ftp://t.fictif/x", False), ("http:///x", False), ("", False), (None, False),
])
def test_info_url_refus_des_secrets(url, garde):
    assert (resultats._http(url) is not None) is garde


@pytest.mark.asyncio
async def test_identifiants_simples_ne_commencent_pas_par_un_point(api, faux):
    await _regler(api)
    for mauvais in (".", "..", ".cache", "a b"):
        r = await api.post("/api/medias/nouveautes/envoi", json={"module": mauvais, "guid": "x", "client_id": "1"})
        assert r.status_code == 422, mauvais
        r = await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": "x", "client_id": mauvais})
        assert r.status_code == 422, mauvais
    assert (await api.get("/api/medias/nouveautes/.cache")).status_code == 422
    assert (await api.post("/api/medias/nouveautes/envoi", json={"module": "movies", "guid": "x", "client_id": "a.b-1"})).status_code == 404


@pytest.mark.asyncio
async def test_verifier_libere_la_session_avant_l_appel_long(api, faux, db_session, monkeypatch):
    await _regler(api)
    ordre: list[str] = []
    commit = db_session.commit

    async def espion():
        ordre.append("commit")
        return await commit()
    monkeypatch.setattr(db_session, "commit", espion)
    base = faux.__call__

    def vu(req):
        if req.url.path.endswith("/check"):
            ordre.append("appel-long")
        return base(req)
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(enveloppe(vu)))
    assert (await api.post("/api/medias/veille/3/verifier")).status_code == 200
    assert ordre.index("commit") < ordre.index("appel-long")


@pytest.mark.asyncio
async def test_recherche_meme_guid_liens_differents_409(api, faux, monkeypatch):
    await _regler(api)

    def recherche(req):
        if req.url.path == "/api/lyco/search/results":
            r = [{"title": "A", "guid": "dup", "download": MAGNET, "category": 2000}, {"title": "A", "guid": "dup", "download": MAGNET + "2", "category": 2000}]
            return httpx.Response(200, json={"status": "done", "results": r})
        return faux(req)
    monkeypatch.setattr(lyco_client, "TRANSPORT", httpx.MockTransport(enveloppe(recherche)))
    r = await api.post("/api/medias/envoi", json={"cle": "abc123", "guid": "dup", "client_id": "1"})
    assert r.status_code == 409 and "ambigu" in r.json()["detail"] and faux.downloads == []
