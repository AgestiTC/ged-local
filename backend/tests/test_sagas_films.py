"""
Rangement — sagas de films, étape 1 (28/11/2026) : lire les collections Plex (faux serveur httpx, aucun
réseau) et en tirer les sagas à proposer. Données fictives.
"""

import httpx
import pytest

from services.rangement import plex, sagas
from services.rangement.plex import BibliothequeFilms, FilmPlex

RUBRIQUES = {"films": "Films", "dessins animes": "Dessins Animes", "series": "Series", "dvd": "DVD"}


def _f(fichier: str, titre: str, annee: int, *collections: str) -> FilmPlex:
    return FilmPlex(fichier, titre, annee, tuple(collections))


FILMS = BibliothequeFilms("Films", ("/data/media/Films",), (
    _f("/data/media/Films/Dune (1984)/Dune.1984.mkv", "Dune", 1984, "Dune Collection"),
    _f("/data/media/Films/Dune (2021)/Dune.2021.mkv", "Dune", 2021, "Dune Collection"),
    _f("/data/media/Films/Dune (2021)/Dune.2021.bonus.mkv", "Dune", 2021, "Dune Collection"),   # même film
    _f("/data/media/Films/Dune/Dune Part Two (2024)/Dune2.mkv", "Dune : Deuxième partie", 2024, "Dune Collection"),
    _f("/data/media/Films/Asterix.Mission.Cleopatre.2002.mkv", "Astérix & Obélix : Mission Cléopâtre", 2002,
       "Astérix et Obélix - Saga"),
    _f("/data/media/Films/Astérix aux Jeux Olympiques (2008)/a.mkv", "Astérix aux Jeux olympiques", 2008,
       "Astérix et Obélix - Saga"),
    _f("/data/media/Films/Seul (2010)/seul.mkv", "Seul", 2010, "Une collection d'un film"),
    _f("/data/media/Films/Sans Collection (2015)/x.mkv", "Sans collection", 2015),
    # Déjà réunis par Thomas sous un autre nom (« Bond ») : un seul élément de 1er niveau → pas proposé.
    _f("/data/media/Films/Bond/Skyfall (2012)/s.mkv", "Skyfall", 2012, "James Bond Collection"),
    _f("/data/media/Films/Bond/Spectre (2015)/s.mkv", "Spectre", 2015, "James Bond Collection"),
))
ANIMES = BibliothequeFilms("Dessins animés", ("/data/media/Dessins Animes",), (
    _f("/data/media/Dessins Animes/Astérix le Gaulois (1967)/a.mkv", "Astérix le Gaulois", 1967,
       "Astérix et Obélix - Saga"),
    _f("/data/media/Dessins Animes/Les 12 travaux d'Astérix (1976)/a.mkv", "Les 12 travaux d'Astérix", 1976,
       "Astérix et Obélix - Saga"),
))
HORS_PORTEE = BibliothequeFilms("DVD", ("/data/media/DVD",), (
    _f("/data/media/DVD/Avatar (2009)/a.mkv", "Avatar", 2009, "Avatar Collection"),
    _f("/data/media/DVD/Avatar 2 (2022)/a.mkv", "Avatar : La Voie de l'eau", 2022, "Avatar Collection"),
))


def _par_cle(liste):
    return {s.cle: s for s in liste}


@pytest.mark.parametrize("collection, attendu", [
    ("Dune Collection", "Dune"),
    ("Collection Dune", "Dune"),
    ("James Bond - Saga", "James Bond"),
    ("La saga Harry Potter", "Harry Potter"),
    ("Saga : Alien", "Alien"),
    ("Star Wars: Skywalker Saga", "Star Wars- Skywalker"),
    ("Collection", "Collection"),          # rien d'autre : on garde le nom tel quel
])
def test_nom_court(collection, attendu):
    assert sagas.nom_court(collection) == attendu


def test_sagas_tirees_des_collections_plex():
    s = _par_cle(sagas.sagas_plex([FILMS, ANIMES, HORS_PORTEE], RUBRIQUES))
    assert set(s) == {"films/dune", "films/asterix et obelix", "dessins animes/asterix et obelix"}

    dune = s["films/dune"]
    assert dune.rubrique == "Films" and dune.nom == "Dune" and dune.collection == "Dune Collection"
    assert [(m.chemin, m.range) for m in dune.membres] == [
        ("Films/Dune (1984)", False), ("Films/Dune (2021)", False), ("Films/Dune/Dune Part Two (2024)", True)]
    assert len(dune.a_ranger) == 2

    # D2 : une saga mixte donne un dossier par rubrique ; un fichier seul est son propre membre.
    assert [m.chemin for m in s["films/asterix et obelix"].membres] == [
        "Films/Asterix.Mission.Cleopatre.2002.mkv", "Films/Astérix aux Jeux Olympiques (2008)"]
    assert s["dessins animes/asterix et obelix"].rubrique == "Dessins Animes"
    assert len(s["dessins animes/asterix et obelix"].membres) == 2


def test_saga_entierement_rangee_ou_d_un_seul_film_ecartee():
    tout_range = BibliothequeFilms("Films", ("/data/media/Films",), (
        _f("/data/media/Films/Dune/Dune (1984)/a.mkv", "Dune", 1984, "Dune Collection"),
        _f("/data/media/Films/Dune/Dune (2021)/a.mkv", "Dune", 2021, "Dune Collection"),
    ))
    assert sagas.sagas_plex([tout_range], RUBRIQUES) == []
    noms = {s.nom for s in sagas.sagas_plex([FILMS], RUBRIQUES)}
    assert "Une collection d'un film" not in noms and "James Bond" not in noms


def test_hors_perimetre_ou_sans_rubrique():
    assert sagas.sagas_plex([HORS_PORTEE], RUBRIQUES) == []        # DVD : hors D3
    assert sagas.sagas_plex([FILMS], {"series": "Series"}) == []   # pas de rubrique Films dans le plan


# --------------------------------------------------------------------------- #
# Client Plex (faux serveur)                                                   #
# --------------------------------------------------------------------------- #
def _faux_plex(jeton_ok="jeton-fictif"):
    def repondre(req: httpx.Request) -> httpx.Response:
        if req.headers.get("X-Plex-Token") != jeton_ok:
            return httpx.Response(401)
        if req.url.path == "/library/sections":
            return httpx.Response(200, json={"MediaContainer": {"Directory": [
                {"key": "2", "type": "show", "title": "Séries", "Location": [{"path": "/data/media/Series"}]},
                {"key": "1", "type": "movie", "title": "Films", "Location": [{"path": "/data/media/Films"}]}]}})
        if req.url.path == "/library/sections/1/all":
            assert req.url.params.get("type") == "1" and req.url.params.get("includeCollections") == "1"
            return httpx.Response(200, json={"MediaContainer": {"Metadata": [
                {"title": "Dune", "year": 2021, "Collection": [{"tag": "Dune Collection"}],
                 "Media": [{"Part": [{"file": "/data/media/Films/Dune (2021)/Dune.2021.mkv"}]}]},
                {"title": "Seul", "year": "inconnue",
                 "Media": [{"Part": [{"file": "/data/media/Films/Seul/seul.mkv"}]}]}]}})
        return httpx.Response(404)
    return httpx.AsyncClient(transport=httpx.MockTransport(repondre), base_url="http://plex.local:32400")


async def test_client_plex_lit_les_films_et_leurs_collections():
    async with _faux_plex() as client:
        bibs = await plex.bibliotheques_films("http://plex.local:32400", "jeton-fictif\n", client)
    assert [b.titre for b in bibs] == ["Films"] and bibs[0].dossiers == ("/data/media/Films",)
    dune, seul = bibs[0].films
    assert dune.collections == ("Dune Collection",) and dune.annee == 2021
    assert seul.collections == () and seul.annee is None


async def test_client_plex_jeton_refuse():
    async with _faux_plex() as client:
        with pytest.raises(plex.PlexIndisponible, match="401"):
            await plex.bibliotheques_films("http://plex.local:32400", "mauvais", client)
