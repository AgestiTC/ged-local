"""
Rangement — aperçu du futur nom des épisodes (24/11/2026, option A choisie par Thomas).

Une proposition de la règle des séries (un pack vidé dans `Series/NCIS/S09`, un épisode isolé) porte le
nom que chaque épisode recevra de « Titres des épisodes (Plex) » : sans titre dès le calcul du plan,
avec le titre français de Plex une fois ce bouton passé. AUCUN renommage n'en découle : c'est un aperçu.
Données fictives, faux partage dans un dossier temporaire, dépôt en mémoire, Plex simulé.
"""

from pathlib import Path

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.plan_classement import PlanProposition
from routers.inventaire_plan import _proposition_json
from services.rangement import deplacements, plan, plex, service
from services.rangement import titres_episodes as te
from services.rangement.exclusions import Exclusions
from services.rangement.scan import Scanner

PACK = "Series/NCIS/NCIS/NCIS.S09"
E18 = "NCIS.2003.S09E18.MULTi.1080p.mkv"
E18_PLEX = "NCIS - Enquêtes spéciales - S09E18 - Le Fantôme"


def _ecrire(p: Path, n: int = 10) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)


@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


@pytest.fixture
async def media(tmp_path, depot):
    r = tmp_path / "media"
    _ecrire(r / PACK / E18, 300)
    _ecrire(r / PACK / "NCIS.2003.S09E18.MULTi.1080p.fr.srt", 5)
    _ecrire(r / PACK / "NCIS.S09E19.mkv", 300)
    _ecrire(r / PACK / "lisez-moi.txt", 1)                                  # ni vidéo ni compagnon
    _ecrire(r / "Series" / "NCIS" / "Origines" / "NCIS.Origins.S01E02.mkv", 100)   # sous-série : déplacée entière
    _ecrire(r / "Series" / "Dark" / "Dark.S02E01.mkv", 150)                 # épisode isolé
    _ecrire(r / "Series" / "Dark" / "S01" / "Dark - S01E01 - Secrets.mkv", 150)   # déjà en place
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    return emp, r


async def _props(db) -> dict[str, PlanProposition]:
    return {p.chemin: p for p in (await db.execute(select(PlanProposition))).scalars().all()}


async def _regles_seules(db, depot, emp) -> dict[str, PlanProposition]:
    await plan.charger_modele_media(db, depot, emp)
    await plan.calculer(db, depot, emp, ia=None)
    return await _props(db)


def _biblio() -> list[plex.Bibliotheque]:
    return [plex.Bibliotheque("Séries", ("/media/Series",), (
        plex.EpisodePlex(f"/media/{PACK}/{E18}", "NCIS : Enquêtes spéciales", 9, 18, "Le Fantôme"),
        plex.EpisodePlex("/media/Series/Dark/Dark.S02E01.mkv", "Dark", 2, 1, "Épisode 1"),   # titre vide
    ))]


async def test_le_calcul_du_plan_donne_le_nom_sans_titre(db_session, depot, media):
    emp, _ = media
    props = await _regles_seules(db_session, depot, emp)
    p = props[PACK]
    assert (p.destination, p.contenu, p.statut) == ("Series/NCIS/S09", True, "proposee")
    assert p.noms_prevus["par"] == "regle"
    assert dict(p.noms_prevus["noms"]) == {
        E18: "NCIS - S09E18.mkv",
        "NCIS.2003.S09E18.MULTi.1080p.fr.srt": "NCIS - S09E18.fr.srt",   # le sous-titre suit sa vidéo
        "NCIS.S09E19.mkv": "NCIS - S09E19.mkv",
    }
    d = props["Series/Dark/Dark.S02E01.mkv"]
    assert d.destination == "Series/Dark/S02"
    assert dict(d.noms_prevus["noms"]) == {"Dark.S02E01.mkv": "Dark - S02E01.mkv"}
    # Une sous-série déplacée entière n'a pas encore de saison : pas d'aperçu.
    assert props["Series/NCIS/Origines"].noms_prevus is None
    # L'aperçu est exposé par l'API.
    assert _proposition_json(p)["noms_prevus"] == p.noms_prevus


async def test_titres_plex_completent_l_apercu_sans_rien_renommer(db_session, depot, media):
    emp, r = media
    await _regles_seules(db_session, depot, emp)
    bilan = await te.calculer(db_session, depot, emp, _biblio())
    assert bilan["apercus"] == 2, bilan
    props = await _props(db_session)
    p = props[PACK]
    assert p.noms_prevus["par"] == "plex"
    assert dict(p.noms_prevus["noms"]) == {
        E18: f"{E18_PLEX}.mkv",
        "NCIS.2003.S09E18.MULTi.1080p.fr.srt": f"{E18_PLEX}.fr.srt",
        "NCIS.S09E19.mkv": "NCIS - S09E19.mkv",                        # inconnu de Plex : sans titre
    }
    assert props["Series/Dark/Dark.S02E01.mkv"].noms_prevus["par"] == "regle"   # « Épisode 1 » n'est pas un titre
    assert p.statut == "proposee" and p.nouveau_nom is None           # toujours un déplacement
    assert (r / PACK / E18).is_file()                                 # rien n'a bougé

    # « Règles seules » relancé : les titres de Plex restent.
    await plan.calculer(db_session, depot, emp, ia=None)
    assert (await _props(db_session))[PACK].noms_prevus["par"] == "plex"


async def test_l_apercu_du_lot_montre_le_futur_nom(db_session, depot, media):
    emp, _ = media
    await _regles_seules(db_session, depot, emp)
    await te.calculer(db_session, depot, emp, _biblio())
    p = (await _props(db_session))[PACK]
    await plan.decider(db_session, p, "validee", "tclement")
    ops = {o["source"]: o for o in await deplacements.apercu(db_session, depot, emp, [p.id])}
    assert ops[f"{PACK}/{E18}"]["nom"] == E18                          # le lot range sous le nom ACTUEL
    assert ops[f"{PACK}/{E18}"]["nom_prevu"] == f"{E18_PLEX}.mkv"
    assert ops[f"{PACK}/lisez-moi.txt"]["nom_prevu"] is None
