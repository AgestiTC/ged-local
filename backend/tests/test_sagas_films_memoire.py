"""
Rangement — sagas de films, étape 2 (28/11/2026) : mémoire des sagas (table `plan_sagas`), Plex puis IA
de nuit, « Ignorer » retenu, routes. Sur un faux partage `media` scanné dans le dépôt en mémoire, Plex
et IA simulés. Données fictives.
"""

from pathlib import Path

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.job import Job
from models.plan_classement import PlanSaga
from services import job_worker, prompts
from services.rangement import plan, sagas, service
from services.rangement.exclusions import Exclusions
from services.rangement.plex import BibliothequeFilms, FilmPlex
from services.rangement.scan import Scanner


def _ecrire(p: Path, n: int = 10) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)


@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


@pytest.fixture
async def media(tmp_path, depot, db_session):
    r = tmp_path / "media"
    for film in ("Dune (1984)", "Dune (2021)", "Avatar (2009)", "Avatar 2 (2022)", "Seul (2010)",
                 "Le Hobbit 1", "Le Hobbit 2", "Le Hobbit 3"):
        _ecrire(r / "Films" / film / "film.mkv", 100)
    _ecrire(r / "Dessins Animes" / "Astérix le Gaulois (1967)" / "a.mkv", 50)
    _ecrire(r / "Series" / "Dark" / "S01" / "e1.mkv", 40)
    emp = await depot.creer_emplacement("Médiathèque", str(r).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.charger_modele_media(db_session, depot, emp)
    return emp


def _plex(*films: tuple[str, str]) -> list[BibliothequeFilms]:
    """Plex simulé : (dossier du film sous Films, collection)."""
    return [BibliothequeFilms("Films", ("/plex/Films",), tuple(
        FilmPlex(f"/plex/Films/{d}/film.mkv", d, None, (c,) if c else ()) for d, c in films))]


PLEX = _plex(("Dune (1984)", "Dune Collection"), ("Dune (2021)", "Dune Collection"), ("Seul (2010)", ""))


async def _lignes(db):
    return {s.cle: s for s in (await db.execute(select(PlanSaga))).scalars().all()}


async def test_plex_puis_recalcul_garde_ignoree_et_nom_choisi(db_session, depot, media):
    r = await sagas.calculer(db_session, depot, media, bibliotheques=PLEX)
    assert r["plex"]["nouvelles"] == 1
    dune = (await _lignes(db_session))["films/dune"]
    assert dune.source == "plex" and dune.statut == "proposee" and len(dune.membres) == 2

    dune.nom = "Dune - Arrakis"          # renommée par Thomas
    await db_session.commit()
    await sagas.calculer(db_session, depot, media, bibliotheques=PLEX)
    assert (await _lignes(db_session))["films/dune"].nom == "Dune - Arrakis"   # jamais écrasé

    dune.statut = "ignoree"
    await db_session.commit()
    r = await sagas.calculer(db_session, depot, media, bibliotheques=PLEX)
    assert r["plex"]["ignorees_gardees"] == 1 and (await _lignes(db_session))["films/dune"].statut == "ignoree"


async def test_une_saga_plex_disparue_est_retiree_mais_pas_si_plex_n_est_pas_lu(db_session, depot, media):
    await sagas.calculer(db_session, depot, media, bibliotheques=PLEX)
    await sagas.calculer(db_session, depot, media, bibliotheques=None)            # Plex injoignable
    assert "films/dune" in await _lignes(db_session)
    r = await sagas.calculer(db_session, depot, media, bibliotheques=_plex(("Seul (2010)", "")))
    assert r["plex"]["retirees"] == 1 and await _lignes(db_session) == {}


async def test_l_ia_ne_voit_que_les_films_sans_saga_et_ne_peut_rien_inventer(db_session, depot, media):
    await sagas.calculer(db_session, depot, media, bibliotheques=PLEX)
    vus: dict[str, list[str]] = {}

    async def ia(rubrique, noms):
        vus[rubrique] = noms
        if rubrique != "Films":
            return {"sagas": []}
        i = {n: k for k, n in enumerate(noms, 1)}
        return {"sagas": [
            {"nom": "Avatar", "films": [i["Avatar (2009)"], i["Avatar 2 (2022)"]], "confiance": 0.9, "raison": "suites"},
            {"nom": "Le Hobbit Collection", "films": [i["Le Hobbit 1"], i["Le Hobbit 2"], 999], "confiance": 2},
            {"nom": "Fantôme", "films": [999, 998]},                       # numéros hors liste : écartée
            {"nom": "Doublon", "films": [i["Avatar (2009)"], i["Seul (2010)"]]},   # Avatar déjà pris : 1 film
        ]}

    r = await sagas.calculer(db_session, depot, media, ia=ia)
    assert "Dune (1984)" not in vus["Films"] and "Dune (2021)" not in vus["Films"]   # couverts par Plex
    assert vus["Dessins Animes"] == ["Astérix le Gaulois (1967)"] and "Series" not in vus
    lignes = await _lignes(db_session)
    assert set(lignes) == {"films/dune", "films/avatar", "films/le hobbit"} and r["ia"]["nouvelles"] == 2
    hobbit = lignes["films/le hobbit"]
    assert hobbit.source == "ia" and hobbit.confiance == 1.0 and len(hobbit.membres) == 2


async def test_ia_en_panne_ne_retire_rien(db_session, depot, media):
    async def ia_ok(rubrique, noms):
        i = {n: k for k, n in enumerate(noms, 1)}
        return {"sagas": [{"nom": "Avatar", "films": [i["Avatar (2009)"], i["Avatar 2 (2022)"]]}]} \
            if rubrique == "Films" else {"sagas": []}

    async def ia_en_panne(rubrique, noms):
        raise TimeoutError("Ollama")

    await sagas.calculer(db_session, depot, media, ia=ia_ok)
    r = await sagas.calculer(db_session, depot, media, ia=ia_en_panne)
    assert "IA indisponible" in r["message"] and "films/avatar" in await _lignes(db_session)


async def test_accepter_cree_le_dossier_et_propose_les_films_que_le_calcul_garde(db_session, depot, media):
    from models.plan_classement import PlanNoeud, PlanProposition

    await plan.calculer(db_session, depot, media, ia=None)                 # les films ont leurs propositions
    await sagas.calculer(db_session, depot, media, bibliotheques=PLEX)
    dune = (await _lignes(db_session))["films/dune"]
    bilan = await sagas.accepter(db_session, depot, media, dune, "tclement")
    assert bilan["dossier"] == "Films/Dune" and bilan["proposees"] == 2 and dune.statut == "acceptee"
    noeud = (await db_session.execute(select(PlanNoeud).where(PlanNoeud.chemin == "Films/Dune"))).scalar_one()
    assert noeud.parent_id is not None and not noeud.verrouille

    async def props():
        return {p.chemin: p for p in (await db_session.execute(select(PlanProposition))).scalars().all()}
    p = (await props())["Films/Dune (2021)"]
    assert (p.destination, p.par, p.statut) == ("Films/Dune", "saga", "proposee")

    # Le calcul du plan (règles) ne les remet pas dans « Films ».
    await plan.calculer(db_session, depot, media, ia=None)
    assert {c: (x.destination, x.par) for c, x in (await props()).items() if c.startswith("Films/Dune ")} == {
        "Films/Dune (1984)": ("Films/Dune", "saga"), "Films/Dune (2021)": ("Films/Dune", "saga")}
    with pytest.raises(ValueError):
        await sagas.accepter(db_session, depot, media, dune, "tclement")      # pas deux fois


async def test_accepter_ne_touche_pas_une_decision_deja_prise(db_session, depot, media):
    from models.plan_classement import PlanProposition

    await plan.calculer(db_session, depot, media, ia=None)
    p = (await db_session.execute(select(PlanProposition).where(PlanProposition.chemin == "Films/Dune (1984)"))).scalar_one()
    await plan.decider(db_session, p, "refusee", "tclement")              # Thomas l'a laissé où il est
    await sagas.calculer(db_session, depot, media, bibliotheques=PLEX)
    bilan = await sagas.accepter(db_session, depot, media, (await _lignes(db_session))["films/dune"], "tclement")
    assert bilan["proposees"] == 1 and bilan["deja_decidees"] == 1 and p.statut == "refusee"


def test_classes_et_prompt():
    assert job_worker.classe_tache("plan_sagas_ia") == "gpu"   # en lot : la plage de nuit (D4)
    assert job_worker.classe_tache("plan_sagas") == "io"       # Plex : tout de suite
    texte = prompts.rendre("rangement.sagas", rubrique="Films", liste="1. Dune (2021)\n2. Dune (1984)")
    assert "1. Dune (2021)" in texte and '"sagas"' in texte


async def test_routes_des_sagas(client, db_session, depot, media):
    await sagas.calculer(db_session, depot, media, bibliotheques=PLEX)
    r = await client.get("/api/inventaire/plan/sagas", params={"emplacement_id": media.id})
    assert r.status_code == 200
    [dune] = r.json()["sagas"]
    assert dune["dossier"] == "Films/Dune" and dune["nb_films"] == 2 and dune["source"] == "plex"

    r = await client.patch(f"/api/inventaire/plan/sagas/{dune['id']}", json={"nom": "Dune : Arrakis"})
    assert r.status_code == 200 and r.json()["nom"] == "Dune - Arrakis"      # « : » interdit dans un dossier
    assert (await client.post(f"/api/inventaire/plan/sagas/{dune['id']}/ignorer")).json()["statut"] == "ignoree"
    assert (await client.post(f"/api/inventaire/plan/sagas/{dune['id']}/reprendre")).json()["statut"] == "proposee"
    assert (await client.post("/api/inventaire/plan/sagas/999/ignorer")).status_code == 404

    premier = await client.post(f"/api/inventaire/plan/sagas/{media.id}/chercher", json={"ia": True})
    second = await client.post(f"/api/inventaire/plan/sagas/{media.id}/chercher")
    assert premier.status_code == 202 and second.json()["statut"] == "deja_en_file"
    jobs = (await db_session.execute(select(Job).where(Job.type == "plan_sagas"))).scalars().all()
    assert len(jobs) == 1 and jobs[0].parametres["ia"] is True

    # Accepter pendant un calcul du plan en cours : refusé, sans attendre (409).
    db_session.add(Job(type="plan_propositions", statut="running", parametres={"emplacement_id": media.id}))
    await db_session.commit()
    assert (await client.post(f"/api/inventaire/plan/sagas/{dune['id']}/accepter")).status_code == 409
    en_cours = (await db_session.execute(select(Job).where(Job.statut == "running"))).scalar_one()
    en_cours.statut = "completed"
    await db_session.commit()
    r = await client.post(f"/api/inventaire/plan/sagas/{dune['id']}/accepter")
    assert r.status_code == 200 and r.json()["dossier"] == "Films/Dune - Arrakis" and r.json()["saga"]["statut"] == "acceptee"
    assert (await client.post(f"/api/inventaire/plan/sagas/{dune['id']}/ignorer")).status_code == 400
