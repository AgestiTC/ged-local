"""Rangement — les livres audio, côté base (09/12/2026). Données fictives, aucun réseau."""

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.document import Document
from models.job import Job
from models.plan_classement import PlanAlbum, PlanProposition
from services import job_worker, prompts
from services.rangement import deplacements, livres_plan, musique_plan, plan, service
from services.rangement.depot import Element

L = "Livres Audio"
TOUR = f"{L}/Jules Verne/Le Tour du monde"
NANA = f"{L}/Emile Zola/Nana (lu par X)"


@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


async def _poser(db, depot, emp, fichiers: list[tuple[str, str]]):
    """(chemin, empreinte) : pistes indexées ET vues au scan."""
    scan = await depot.ouvrir_scan(emp.id, "test")
    faits: set[str] = set()
    for chemin, h in fichiers:
        morceaux = chemin.split("/")
        for i in range(1, len(morceaux)):
            d = "/".join(morceaux[:i])
            if d not in faits:
                faits.add(d)
                await depot.ajouter(emp.id, scan, "/".join(morceaux[:i - 1]),
                                    [Element(nom=morceaux[i - 1], est_dossier=True, taille=0, mtime=None)])
        await depot.ajouter(emp.id, scan, "/".join(morceaux[:-1]),
                            [Element(nom=morceaux[-1], est_dossier=False, taille=10, mtime=None)])
        db.add(Document(chemin=f"{emp.racine}/{chemin}", nom=morceaux[-1], extension="mp3", hash_sha256=h or chemin,
                        taille_octets=10))
    await db.commit()


@pytest.fixture
async def emp(depot, db_session):
    e = await depot.creer_emplacement("Musique", "smb://192.0.2.1/music", source="smb", source_id="s",
                                      partage="music", sous_dossier="/")
    fichiers = [(f"{TOUR}/CD{d}/0{i}.mp3", "") for d in (1, 2) for i in (1, 2)]
    fichiers += [(f"{NANA}/0{i}.mp3", "") for i in (1, 2)]
    fichiers += [(f"{L}/Émile Zola/Germinal/0{i}.mp3", "") for i in (1, 2)]          # déjà à sa place
    fichiers += [(f"{L}/Agatha Chritie/Cartes sur table/CD1/01.mp3", "")]
    fichiers += [(f"{L}/a trier/g.mp3", f"{L}/Émile Zola/Germinal/01.mp3")]          # copie identique
    fichiers += [(f"{L}/Radio/Emission/01.mp3", "")]                                  # recueil : laissé
    fichiers += [("Musiques/Air/Moon/01.mp3", "")]                                    # la musique : pas un livre
    await _poser(db_session, depot, e, fichiers)
    return e


async def _lignes(db, type_=None):
    q = select(PlanAlbum)
    if type_:
        q = q.where(PlanAlbum.type == type_)
    return {x.chemin: x for x in (await db.execute(q)).scalars().all()}


@pytest.mark.parametrize("partage, sous, attendu", [("music", "/", "Livres Audio"), ("music", "/Livres Audio", ""),
                                                    ("music", "/Musiques", None), ("media", "/", None)])
async def test_base(depot, partage, sous, attendu):
    e = await depot.creer_emplacement("x", f"smb://192.0.2.1/{partage}{sous.rstrip('/')}", source="smb",
                                      source_id="s", partage=partage, sous_dossier=sous)
    assert livres_plan.base_de(e) == attendu


async def test_calcul_acceptation_lot(db_session, depot, emp):
    r = await livres_plan.calculer(db_session, depot, emp)
    assert (r["livres"], r["copies"], r["en_place"], r["recueils"]) == (3, 1, 1, 1)
    livres = await _lignes(db_session, "livre")
    assert {x.artiste for x in livres.values()} == {"Jules Verne", "Émile Zola", "Agatha Chritie"}
    assert livres[TOUR].disques[1]["disque"] == "CD 2"
    assert livres_plan.destination_de(emp, livres[NANA]) == f"{L}/Émile Zola/Nana"      # D1 : une orthographe
    assert "Musiques/Air/Moon" not in await _lignes(db_session)

    choisis = [livres[TOUR], livres[NANA], *(await _lignes(db_session, "livre_copie")).values()]
    b = await livres_plan.accepter(db_session, depot, emp, choisis, "tclement")
    assert b == {"acceptees": 3, "elements": 4, "deja_decides": 0, "introuvables": 0}
    ops = await deplacements.apercu(db_session, depot, emp)
    assert {(o["source"], o["dossier"]) for o in ops} == {
        *((f"{TOUR}/CD{d}/0{i}.mp3", f"{TOUR}/CD {d}") for d in (1, 2) for i in (1, 2)),
        *((f"{NANA}/0{i}.mp3", f"{L}/Émile Zola/Nana") for i in (1, 2)),
        (f"{L}/a trier", f"_Copies musique/{L}")}          # un dossier qui n'a que des copies part entier
    assert not any(o["suppression"] for o in ops)                                     # D4 : jamais effacé

    # ni le calcul du plan, ni celui de la musique, ni un recalcul des livres ne défont ces décisions
    await plan.calculer(db_session, depot, emp)
    await musique_plan.calculer(db_session, depot, emp)
    await livres_plan.calculer(db_session, depot, emp)
    props = (await db_session.execute(select(PlanProposition).where(PlanProposition.par == "livres"))).scalars().all()
    assert len(props) == 4 and all(p.statut == "validee" for p in props)
    livres = await _lignes(db_session, "livre")
    assert livres[NANA].statut == "acceptee" and f"{L}/Agatha Chritie/Cartes sur table/CD1" in livres

    assert (await livres_plan.revenir(db_session, [livres[TOUR]]))["reprises"] == 1
    reste = (await db_session.execute(select(PlanProposition).where(PlanProposition.par == "livres"))).scalars().all()
    assert len(reste) == 2


async def test_un_livre_qui_a_bouge_n_est_pas_range_a_moitie(db_session, depot, emp):
    await livres_plan.calculer(db_session, depot, emp)
    x = (await _lignes(db_session, "livre"))[TOUR]
    x.disques = [*x.disques, {"chemin": f"{TOUR}/CD3", "fichiers": None, "disque": "CD 3"}]
    await db_session.commit()
    b = await livres_plan.accepter(db_session, depot, emp, [x], "t")
    assert b["introuvables"] == 1 and x.statut == "proposee"
    assert not (await db_session.execute(select(PlanProposition))).scalars().all()


async def test_decision_prise_ailleurs_gardee(db_session, depot, emp):
    await livres_plan.calculer(db_session, depot, emp)
    db_session.add(PlanProposition(emplacement_id=emp.id, chemin=NANA, statut="refusee", taille=1))
    await db_session.commit()
    x = (await _lignes(db_session, "livre"))[NANA]
    b = await livres_plan.accepter(db_session, depot, emp, [x], "t")
    assert b["deja_decides"] == 1 and b["acceptees"] == 0 and x.statut == "proposee"


async def test_ia_de_nuit(db_session, depot, emp):
    await livres_plan.calculer(db_session, depot, emp)
    (await _lignes(db_session, "livre"))[NANA].confiance = 0.4                       # un cas douteux
    await db_session.commit()
    vus = {"auteurs": [], "livres": []}

    async def ia_auteurs(liste):
        vus["auteurs"].append(liste)
        return {"auteurs": [{"numero": 1, "auteur": "Agatha Christie"}, {"numero": 2, "auteur": "Victor Hugo"}]}

    async def ia_livres(liste):
        vus["livres"].append(liste)
        return {"livres": [{"numero": 1, "auteur": "Émile Zola", "titre": "Nana", "cycle": "Les Rougon-Macquart",
                            "tome": 9, "confiance": 0.8, "raison": "roman connu"}]}

    async def panne(liste):
        raise TimeoutError

    r = await livres_plan.identifier_par_ia(db_session, depot, emp, panne, panne)
    assert "IA indisponible" in r["message"] and len(await _lignes(db_session, "livre")) == 3

    r = await livres_plan.identifier_par_ia(db_session, depot, emp, ia_livres, ia_auteurs)
    assert vus["auteurs"][0].startswith("1. Agatha Chritie\n2. Jules Verne")
    assert (r["auteurs_corriges"], r["reconnus"]) == (1, 1)                           # « Victor Hugo » : refusé
    assert f"1. {NANA}" in vus["livres"][0] and "01.mp3 | 02.mp3" in vus["livres"][0]
    livres = await _lignes(db_session, "livre")
    assert livres[NANA].source == "ia"
    assert livres_plan.destination_de(emp, livres[NANA]) == f"{L}/Émile Zola/Les Rougon-Macquart/09 - Nana"

    # un recalcul garde l'IA et la correction d'auteur ; plus rien à lui soumettre
    r = await livres_plan.calculer(db_session, depot, emp)
    assert r["a_identifier"] == 0
    livres = await _lignes(db_session, "livre")
    assert livres[NANA].cycle == "Les Rougon-Macquart"
    assert livres[f"{L}/Agatha Chritie/Cartes sur table/CD1"].artiste == "Agatha Christie"
    r = await livres_plan.identifier_par_ia(db_session, depot, emp, ia_livres, ia_auteurs)
    assert (r["auteurs_vus"], r["douteux"]) == (0, 0) and len(vus["auteurs"]) == 1


async def test_numeros_seulement_dans_les_livres_ranges(db_session, depot, emp):
    r = await livres_plan.proposer_numeros(db_session, depot, emp)
    props = (await db_session.execute(select(PlanProposition))).scalars().all()
    assert {(p.chemin, p.nouveau_nom, p.par) for p in props} == {
        (f"{L}/Émile Zola/Germinal/0{i}.mp3", f"00{i}.mp3", "numeros") for i in (1, 2)}
    assert r["proposees"] == 2
    props[0].statut = "validee"
    await db_session.commit()
    assert (await livres_plan.proposer_numeros(db_session, depot, emp))["gardees"] == 1
    ops = await deplacements.apercu(db_session, depot, emp)
    assert [(o["renommage"], o["dossier"]) for o in ops] == [(True, f"{L}/Émile Zola/Germinal")]


async def test_emplacement_sans_scan_ou_autre_partage(db_session, depot):
    autre = await depot.creer_emplacement("Homes", "smb://192.0.2.1/homes/x", source="smb", source_id="s",
                                          partage="homes", sous_dossier="/x")
    assert (await livres_plan.calculer(db_session, depot, autre))["statut"] == "ignore"
    vide = await depot.creer_emplacement("Musique", "smb://192.0.2.1/music", source="smb", source_id="s",
                                         partage="music", sous_dossier="/")
    assert "scanné" in (await livres_plan.calculer(db_session, depot, vide))["message"]


def test_classes_et_prompts():
    assert job_worker.classe_tache("plan_livres") == "io" and job_worker.classe_tache("plan_livres_ia") == "gpu"
    assert job_worker.classe_tache("plan_livres_numeros") == "io"
    assert '"livres"' in prompts.rendre("rangement.livres", liste="1. x")
    assert '"auteurs"' in prompts.rendre("rangement.livres_auteurs", liste="1. x")


async def test_routes(client, db_session, depot, emp):
    u = "/api/inventaire/plan/livres"
    r1, r2 = await client.post(f"{u}/{emp.id}/chercher"), await client.post(f"{u}/{emp.id}/chercher")
    assert r1.status_code == 202 and r2.json()["statut"] == "deja_en_file"
    assert (await client.post(f"{u}/{emp.id}/numeroter")).status_code == 202
    assert sorted(j.type for j in (await db_session.execute(select(Job))).scalars()) == [
        "plan_livres", "plan_livres_numeros"]

    d = (await client.get(u, params={"emplacement_id": emp.id})).json()
    assert d["concerne"] and d["livres"] and d["lignes"] == []                        # visible avant tout calcul
    await livres_plan.calculer(db_session, depot, emp)
    d = (await client.get(u, params={"emplacement_id": emp.id})).json()
    assert len(d["lignes"]) == 4
    tour = next(x for x in d["lignes"] if x["chemin"] == TOUR)
    assert tour["destination"] == TOUR and len(tour["disques"]) == 2
    i = tour["id"]
    # la liste de la musique ne montre pas les livres, et ne peut pas les sélectionner
    m = (await client.get("/api/inventaire/plan/musique", params={"emplacement_id": emp.id})).json()
    assert all(x["type"] in ("album", "copie") for x in m["lignes"])
    assert (await client.post(f"/api/inventaire/plan/musique/{emp.id}/ignorer", json={"ids": [i]})).status_code == 404

    r = await client.patch(f"{u}/{emp.id}/{i}", json={"auteur": "Jules Verne", "titre": "Le Tour du monde",
                                                      "cycle": "Voyages extraordinaires", "numero": 11})
    assert r.json()["destination"] == f"{L}/Jules Verne/Voyages extraordinaires/11 - Le Tour du monde"
    await livres_plan.calculer(db_session, depot, emp)
    assert (await _lignes(db_session, "livre"))[TOUR].cycle == "Voyages extraordinaires"   # gardée
    assert (await client.patch(f"{u}/{emp.id}/{i}", json={"auteur": "..", "titre": "x"})).status_code == 400

    assert (await client.post(f"{u}/{emp.id}/ignorer", json={"ids": [i]})).json() == {"ignorees": 1}
    assert (await client.post(f"{u}/{emp.id}/reprendre", json={"ids": [i]})).json()["reprises"] == 1
    assert (await client.post(f"{u}/{emp.id}/accepter", json={"ids": [i, 9999]})).status_code == 404
    db_session.add(Job(type="plan_regles", statut="running", parametres={"emplacement_id": emp.id}))
    await db_session.commit()
    assert (await client.post(f"{u}/{emp.id}/accepter", json={"ids": [i]})).status_code == 409
    (await db_session.execute(select(Job).where(Job.statut == "running"))).scalar_one().statut = "completed"
    await db_session.commit()
    assert (await client.post(f"{u}/{emp.id}/accepter", json={"ids": [i]})).json()["acceptees"] == 1
    assert (await client.get(u, params={"emplacement_id": 999})).status_code == 404
