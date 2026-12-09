"""
Rangement — noms parlants des films (plan noms parlants, étapes 2 et 3, 09/12/2026).

`Zootopie.2016.MULTI.FullBlu-Ray.x264.mkv` → `Zootopie (2016).mkv` ; un dossier au nom de téléchargement
d'abord, sa vidéo au calcul suivant. Données fictives, faux partage dans un dossier temporaire, dépôt en
mémoire, Plex simulé (bibliothèque construite à la main).
"""

from pathlib import Path

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.plan_classement import PlanProposition
from services.rangement import deplacements, plan, service
from services.rangement import noms_parlants as np_
from services.rangement import titres_episodes as te
from services.rangement.exclusions import Exclusions
from services.rangement.plex import BibliothequeFilms, FilmPlex
from services.rangement.scan import Scanner


# --------------------------------------------------------------------------- #
# Règles pures                                                                 #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("tige, attendu", [
    ("Zootopie.2016.MULTI.x264", True),
    ("Le_Bon_Film", True),
    ("Le.Bon.Film", True),
    ("Zootopie (2016)", False),
    ("1917", False),
    ("22.11.63", False),
])
def test_nom_sale(tige, attendu):
    assert np_.sale(tige) is attendu


def test_nom_voulu():
    assert np_.nom_voulu("Zootopie.2016.MULTI.x264", None, True) == ("Zootopie (2016)", False)
    assert np_.nom_voulu("Zootopie.2016.MULTI.x264", None, False) == ("Zootopie", False)
    assert np_.nom_voulu("Zootopie (2016)", None, True) is None             # déjà propre
    assert np_.nom_voulu("MULTi.1080p", None, True) is None                  # pas de titre sûr
    # Plex : il l'emporte sur un nom sale ; sur un nom propre, seulement pour le même titre.
    assert np_.nom_voulu("Zootopia.2016.x264", ("Zootopie", 2016), True) == ("Zootopie (2016)", True)
    assert np_.nom_voulu("zootopie", ("Zootopie", 2016), True) == ("Zootopie (2016)", True)
    assert np_.nom_voulu("Zootopia", ("Zootopie", 2016), True) is None
    assert np_.nom_voulu("x.y.z.MULTi", ("Star Wars: Episode IV", 1977), True) == ("Star Wars - Episode IV (1977)", True)


# --------------------------------------------------------------------------- #
# Proposer, valider par rubrique, renommer, puis le 2e temps                   #
# --------------------------------------------------------------------------- #
def _ecrire(p: Path, n: int = 10) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)


@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


def _plex(racine: str) -> list[BibliothequeFilms]:
    video = f"{racine}/Films/Dune/Dune.Part.Two.2024.MULTi/Dune.Part.Two.2024.MULTi.mkv"
    return [BibliothequeFilms("Films", (f"{racine}/Films",), (FilmPlex(video, "Dune : Deuxième partie", 2024, ()),))]


async def _parlants(db) -> dict[str, PlanProposition]:
    db.expire_all()
    return {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.par == np_.PAR))).scalars().all()}


async def test_proposer_valider_renommer_puis_deuxieme_temps(client, db_session, depot, tmp_path):
    r = tmp_path / "media"
    f = r / "Films"
    _ecrire(f / "Zootopie.2016.MULTI.TRUEFRENCH.FullBlu-Ray.x264.DTS-HD.mkv", 100)
    _ecrire(f / "Zootopie.2016.MULTI.TRUEFRENCH.FullBlu-Ray.x264.DTS-HD.fr.srt", 5)
    _ecrire(f / "Le.Grand.Voyage.2019.1080p.WEB-DL" / "Le.Grand.Voyage.2019.1080p.WEB-DL.mkv", 100)
    _ecrire(f / "Le.Grand.Voyage.2019.1080p.WEB-DL" / "Sample" / "sample.mkv", 1)
    _ecrire(f / "Petit Navire (2003)" / "petit.navire.2003.720p.mkv", 100)
    _ecrire(f / "Dune" / "Dune.Part.Two.2024.MULTi" / "Dune.Part.Two.2024.MULTi.mkv", 100)   # saga
    _ecrire(f / "1917.mkv", 100)                       # déjà propre
    _ecrire(f / "MULTi.1080p.mkv", 100)                # pas de titre sûr : laissé
    _ecrire(f / "Arc.2010.x264.mkv", 100)              # « Arc (2010).mkv » existe : laissé
    _ecrire(f / "Arc (2010).mkv", 100)
    _ecrire(r / "Dessins Animes" / "Le.Roi.2001.VFF.avi", 100)
    _ecrire(r / "Series" / "Dark" / "S01" / "Dark.S01E01.WEB.mkv", 100)
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.charger_modele_media(db_session, depot, emp)
    await db_session.commit()

    bilan = await np_.calculer(db_session, depot, emp, _plex(str(r).replace("\\", "/")))
    assert (bilan["proposees"], bilan["avec_plex"], bilan["laisses"], bilan["conflits"]) == (6, 1, 1, 1), bilan
    voulus = {c: p.nouveau_nom for c, p in (await _parlants(db_session)).items()}
    assert voulus == {
        "Films/Zootopie.2016.MULTI.TRUEFRENCH.FullBlu-Ray.x264.DTS-HD.mkv": "Zootopie (2016).mkv",
        "Films/Zootopie.2016.MULTI.TRUEFRENCH.FullBlu-Ray.x264.DTS-HD.fr.srt": "Zootopie (2016).fr.srt",
        "Films/Le.Grand.Voyage.2019.1080p.WEB-DL": "Le Grand Voyage (2019)",        # 1er temps : le dossier
        "Films/Petit Navire (2003)/petit.navire.2003.720p.mkv": "Petit Navire (2003).mkv",
        "Films/Dune/Dune.Part.Two.2024.MULTi": "Dune - Deuxième partie (2024)",     # d'après Plex
        "Dessins Animes/Le.Roi.2001.VFF.avi": "Le Roi (2001).avi",
    }

    # Le calcul du plan et celui des titres d'épisodes ne retirent pas ces propositions.
    await plan.calculer(db_session, depot, emp, ia=None)
    await te.calculer(db_session, depot, emp, [])
    parlants = await _parlants(db_session)
    assert len(parlants) == 6 and {p.statut for p in parlants.values()} == {"proposee"}

    # « Valider les noms » d'une rubrique : ses dossiers et fichiers, pas ceux des autres.
    rep = await client.post("/api/inventaire/plan/renommages/valider",
                            params={"emplacement_id": emp.id, "rubrique": "films"})
    assert rep.status_code == 200 and rep.json() == {"validees": 5}
    # Le bouton des épisodes ne touche pas aux noms parlants.
    rep = await client.post("/api/inventaire/plan/renommages/valider", params={"emplacement_id": emp.id})
    assert "Dessins Animes/Le.Roi.2001.VFF.avi" not in {
        c for c, p in (await _parlants(db_session)).items() if p.statut == "validee"}

    ids = [p.id for p in (await _parlants(db_session)).values() if p.statut == "validee"]
    lot = await deplacements.creer_lot(db_session, depot, emp, "noms parlants", "tclement", ids)
    lot = await deplacements.appliquer(db_session, lot, emp, racine_autorisee=None)
    assert lot.statut == "range", lot.message
    assert sorted(p.name for p in f.iterdir()) == [
        "1917.mkv", "Arc (2010).mkv", "Arc.2010.x264.mkv", "Dune", "Le Grand Voyage (2019)", "MULTi.1080p.mkv",
        "Petit Navire (2003)", "Zootopie (2016).fr.srt", "Zootopie (2016).mkv"]
    assert [p.name for p in (f / "Dune").iterdir()] == ["Dune - Deuxième partie (2024)"]

    # 2e temps : le dossier est propre, sa vidéo prend son nom. Les renommages faits ne reviennent pas.
    await Scanner(depot, emp, Exclusions()).executer()
    bilan = await np_.calculer(db_session, depot, emp, None)
    ouvertes = {c: p.nouveau_nom for c, p in (await _parlants(db_session)).items() if p.statut == "proposee"}
    assert ouvertes == {
        "Films/Le Grand Voyage (2019)/Le.Grand.Voyage.2019.1080p.WEB-DL.mkv": "Le Grand Voyage (2019).mkv",
        "Films/Dune/Dune - Deuxième partie (2024)/Dune.Part.Two.2024.MULTi.mkv": "Dune - Deuxième partie (2024).mkv",
        "Dessins Animes/Le.Roi.2001.VFF.avi": "Le Roi (2001).avi",
    }, bilan
    assert "sans Plex" in bilan["message"]


async def test_une_proposition_de_deplacement_passe_d_abord(db_session, depot, tmp_path):
    """Un élément qui a déjà un déplacement à décider n'a pas de nom parlant ; une décision est gardée."""
    r = tmp_path / "media"
    _ecrire(r / "Films" / "Zootopie.2016.MULTI.x264.mkv", 100)
    _ecrire(r / "Films" / "Le.Roi.2001.VFF.avi", 100)
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.charger_modele_media(db_session, depot, emp)
    db_session.add(PlanProposition(emplacement_id=emp.id, chemin="Films/Zootopie.2016.MULTI.x264.mkv",
                                   est_dossier=False, taille=100, destination="00-A-TRIER", statut="proposee",
                                   par="regle"))
    await db_session.commit()

    bilan = await np_.calculer(db_session, depot, emp, None)
    assert (bilan["proposees"], bilan["occupees"]) == (1, 1), bilan
    roi = (await _parlants(db_session))["Films/Le.Roi.2001.VFF.avi"]
    await plan.decider(db_session, roi, "refusee", "tclement")
    bilan = await np_.calculer(db_session, depot, emp, None)
    assert (bilan["proposees"], bilan["gardees"]) == (0, 1), bilan
    assert (await _parlants(db_session))["Films/Le.Roi.2001.VFF.avi"].statut == "refusee"


async def test_sans_rubrique_de_films(db_session, depot, tmp_path):
    r = tmp_path / "media"
    _ecrire(r / "Series" / "Dark" / "S01" / "Dark.S01E01.mkv", 1)
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.charger_modele_media(db_session, depot, emp)
    await db_session.commit()
    assert (await np_.calculer(db_session, depot, emp, None))["statut"] == "ignore"


async def test_la_route_lance_la_tache(client, db_session, depot, tmp_path):
    r = tmp_path / "media"
    _ecrire(r / "Films" / "f.mkv", 1)
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    rep = await client.post(f"/api/inventaire/plan/noms-parlants/{emp.id}")
    assert rep.status_code == 202 and rep.json()["statut"] == "demarre"
    assert (await client.post("/api/inventaire/plan/noms-parlants/999999")).status_code == 404
