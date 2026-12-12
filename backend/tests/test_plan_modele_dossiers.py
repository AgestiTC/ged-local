"""
Plan de classement — modèle « les dossiers actuels » (option A du 12/12/2026, homes/Tom).

docs/decision-rangement-homes-tom.md : la numérotation de Thomas devient le plan (rubriques
verrouillées, rien renommé) ; `@@@-trier URGENT` est une rubrique « à trier » — une file d'attente,
pas une place : son contenu est à placer, et y rester n'est pas « en place ».
"""

from pathlib import Path

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.plan_classement import PlanNoeud, PlanProposition, PlanRegle
from services.rangement import plan, service
from services.rangement.exclusions import Exclusions
from services.rangement.scan import Scanner

A_TRIER_TOM = "@@@-trier URGENT"


def _ecrire(p: Path, n: int = 10) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)


@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


async def _emplacement(depot, racine: Path):
    emp = await depot.creer_emplacement("Home-TOM", str(racine).replace("\\", "/"))
    # Comme la prod (SMB sur le SOUS-dossier homes/Tom) : « @@@-trier URGENT » n'est pas un dossier système.
    await Scanner(depot, emp, Exclusions(arobase_racine=False)).executer()
    return emp


@pytest.fixture
async def homes(tmp_path, depot):
    r = tmp_path / "homes"
    _ecrire(r / "[01.Agesti]" / "Clients" / "devis.pdf", 50)
    _ecrire(r / "[02-données]" / "Banque" / "releve.pdf", 30)
    _ecrire(r / A_TRIER_TOM / "IMB" / "audit.docx", 400)
    _ecrire(r / A_TRIER_TOM / "Cahier d'exploitation.docx", 20)
    _ecrire(r / ".Maildir" / "cur" / "mail", 5)                       # caché : jamais une rubrique
    _ecrire(r / "vrac.txt", 5)                                         # fichier isolé à la racine
    return await _emplacement(depot, r)


def _props(db_session):
    async def lire():
        return {p.chemin: p for p in (await db_session.execute(select(PlanProposition))).scalars().all()}
    return lire


def test_est_a_trier_reconnait_les_files_d_attente():
    assert plan.est_a_trier("00-A-TRIER") and plan.est_a_trier(A_TRIER_TOM)
    assert plan.est_a_trier(f"{A_TRIER_TOM}/IMB")                     # le 1er niveau décide
    assert not plan.est_a_trier("[01.Agesti]") and not plan.est_a_trier("Films/Trier les photos")
    assert not plan.est_a_trier(None) and not plan.est_a_trier("")


def test_rubrique_a_trier_du_plan():
    def n(chemin):
        return PlanNoeud(partage="homes", nom=chemin, chemin=chemin)
    assert plan.a_trier_du_plan([n("[01.Agesti]"), n(A_TRIER_TOM)]) == A_TRIER_TOM
    assert plan.a_trier_du_plan([n(A_TRIER_TOM), n("00-A-TRIER")]) == "00-A-TRIER"
    assert plan.a_trier_du_plan([n("[01.Agesti]")]) == "00-A-TRIER"


def test_la_ligne_du_prompt_dit_qu_un_element_a_trier_n_est_pas_range():
    c = plan.Candidat(chemin=f"{A_TRIER_TOM}/IMB", nom="IMB", est_dossier=True, taille=1, parent=A_TRIER_TOM)
    assert "À TRIER" in plan._placement(c) and "choisis-lui sa vraie place" in plan._placement(c)
    c.parent = "[01.Agesti]"
    assert "DÉJÀ rangé" in plan._placement(c)
    c.parent = ""
    assert "racine du partage" in plan._placement(c)


async def test_les_dossiers_actuels_deviennent_le_plan(db_session, depot, homes):
    r = await plan.charger_modele(db_session, depot, homes)
    noeuds = {n.chemin: n for n in (await db_session.execute(select(PlanNoeud))).scalars().all()}
    # Le dossier à trier existe déjà : pas de 00-A-TRIER en plus ; le dossier caché n'est pas une rubrique.
    assert set(noeuds) == {"[01.Agesti]", "[02-données]", A_TRIER_TOM}
    assert all(n.verrouille and n.partage == "homes" and n.origine == "modele" for n in noeuds.values())
    assert noeuds[A_TRIER_TOM].description and noeuds["[01.Agesti]"].description is None
    assert (await db_session.execute(select(PlanRegle))).scalars().all() == []   # aucune règle de départ
    assert r == {"partage": "homes", "noeuds_crees": 3, "regles_creees": 0}
    # Idempotent.
    assert (await plan.charger_modele(db_session, depot, homes))["noeuds_crees"] == 0


async def test_sans_dossier_a_trier_00_a_trier_est_ajoute(db_session, depot, tmp_path):
    r = tmp_path / "homes"
    _ecrire(r / "[01.Agesti]" / "devis.pdf")
    emp = await _emplacement(depot, r)
    await plan.charger_modele(db_session, depot, emp)
    noeuds = {n.chemin: n for n in (await db_session.execute(select(PlanNoeud))).scalars().all()}
    assert set(noeuds) == {"[01.Agesti]", "00-A-TRIER"} and not noeuds["00-A-TRIER"].verrouille


async def test_media_garde_son_propre_modele(db_session, depot, tmp_path):
    r = tmp_path / "media"
    _ecrire(r / "Films" / "film.mkv")
    _ecrire(r / "Series" / "Dark" / "S01" / "e1.mkv")
    emp = await _emplacement(depot, r)
    resultat = await plan.charger_modele(db_session, depot, emp)
    assert resultat["partage"] == "media" and resultat["regles_creees"] >= 1   # règles de départ de media


async def test_premier_lot_limite_au_dossier_a_trier(db_session, depot, homes):
    """Le scénario du 1er lot : calcul limité à `@@@-trier URGENT`. Ses éléments sont à placer un par un ;
    l'IA qui les « garde » à trier les laisse SANS PLACE (pas « en place »), et rien hors du dossier."""
    await plan.charger_modele(db_session, depot, homes)
    vus: list[str] = []

    async def ia(c, noeuds):
        vus.append(c.chemin)
        assert plan.est_a_trier(c.parent)
        if c.nom == "IMB":
            return "[01.Agesti]", "audit chez un client", 0.8
        return A_TRIER_TOM, "rien ne convient", 0.2

    r = await plan.calculer(db_session, depot, homes, ia=ia, sous=A_TRIER_TOM)
    props = await _props(db_session)()
    assert sorted(vus) == [f"{A_TRIER_TOM}/Cahier d'exploitation.docx", f"{A_TRIER_TOM}/IMB"]
    assert set(props) == set(vus)                                       # rien hors du dossier choisi
    imb = props[f"{A_TRIER_TOM}/IMB"]
    assert (imb.statut, imb.destination, imb.par) == ("proposee", "[01.Agesti]", "ia")
    reste = props[f"{A_TRIER_TOM}/Cahier d'exploitation.docx"]
    assert reste.statut == "sans_place" and reste.destination == A_TRIER_TOM
    assert r["statut"] == "termine" and r["sous"] == A_TRIER_TOM


async def test_un_element_deja_dans_une_rubrique_reste_en_place(db_session, depot, homes):
    await plan.charger_modele(db_session, depot, homes)

    async def ia(c, noeuds):
        return c.parent or "[02-données]", "déjà au bon endroit", 0.9

    await plan.calculer(db_session, depot, homes, ia=ia, sous="[01.Agesti]")
    assert (await _props(db_session)())["[01.Agesti]/Clients"].statut == "en_place"
