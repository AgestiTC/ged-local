"""
Rangement — choisir ce qu'on range (ROADMAP, demande de Thomas du 14/11/2026).
=============================================================================
Avant : « Ranger ce qui est validé » prenait TOUTES les propositions validées de l'emplacement, et un
calcul portait sur tout l'emplacement. Deux façons de commencer petit :
  1. limiter le calcul ET le lot à un dossier (`sous`, ex. `Tom/Factures`) ;
  2. cocher, dans l'aperçu, les éléments qui entrent dans le lot (`proposition_ids`).
Piège corrigé au passage : une liste de cases VIDE valait « tout » — décocher tout aurait tout rangé.
Bac à sable (dossier temporaire), dépôt en mémoire, aucune IA.
"""

from pathlib import Path

import pytest
from sqlalchemy import select

from fakes.depot_memoire import DepotMemoire
from models.job import Job
from models.plan_classement import PlanProposition
from services.rangement import deplacements, plan, service
from services.rangement.exclusions import Exclusions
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
def bac(tmp_path) -> Path:
    r = tmp_path / "media"
    _ecrire(r / "Films" / "Le Film (2020)" / "film.mkv", 500)
    _ecrire(r / "Films" / "Dark.S01E01.mkv", 300)               # → Series/Dark/S01 (règle des séries)
    _ecrire(r / "Series" / "Autre" / "e.mkv", 300)
    _ecrire(r / "Ebook" / "livre.epub", 50)
    _ecrire(r / "roman.epub", 40)                               # → Ebook
    _ecrire(r / "setup.exe", 70)                                # → 00-A-TRIER
    return r


async def _emplacement(db, depot, racine: Path):
    emp = await depot.creer_emplacement("Médiathèque", str(racine).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.charger_modele_media(db, depot, emp)
    return emp


async def _chemins(db) -> set[str]:
    return set((await db.execute(select(PlanProposition.chemin))).scalars().all())


async def _tout_valider(db):
    for p in (await db.execute(select(PlanProposition).where(PlanProposition.statut == "proposee"))).scalars().all():
        await plan.decider(db, p, "validee", "tclement")


# ─── Le dossier choisi ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("entree,attendu", [
    (None, None), ("", None), ("/", None), ("  /Tom/Factures/ ", "Tom/Factures"), ("Tom\\Factures", "Tom/Factures"),
])
def test_normaliser_le_dossier(entree, attendu):
    assert plan.normaliser_sous(entree) == attendu


def test_un_dossier_qui_remonte_est_refuse():
    with pytest.raises(ValueError):
        plan.normaliser_sous("Tom/../Lea")


def test_dans_le_dossier_ne_confond_pas_les_prefixes():
    assert plan.dans_le_dossier("Films/X", "Films") and plan.dans_le_dossier("Films", "Films")
    assert not plan.dans_le_dossier("Films2/X", "Films")       # « Films2 » n'est pas sous « Films »
    assert plan.dans_le_dossier("roman.epub", None)


# ─── Calcul limité à un dossier ────────────────────────────────────────────────

async def test_un_calcul_limite_ne_propose_que_le_dossier_choisi(db_session, depot, bac):
    emp = await _emplacement(db_session, depot, bac)
    r = await plan.calculer(db_session, depot, emp, ia=None, sous="Films")
    assert r["sous"] == "Films"
    assert await _chemins(db_session) == {"Films/Le Film (2020)", "Films/Dark.S01E01.mkv"}


async def test_un_calcul_limite_ne_retire_rien_hors_du_dossier(db_session, depot, bac):
    emp = await _emplacement(db_session, depot, bac)
    await plan.calculer(db_session, depot, emp, ia=None)
    tout = await _chemins(db_session)
    # Deux propositions orphelines (leur élément a disparu) : une dans le dossier choisi, une hors de lui.
    db_session.add_all([PlanProposition(emplacement_id=emp.id, chemin="Films/disparu", statut="proposee"),
                        PlanProposition(emplacement_id=emp.id, chemin="Ebook/disparu", statut="proposee")])
    await db_session.commit()
    r = await plan.calculer(db_session, depot, emp, ia=None, sous="Films")
    assert r["retirees"] == 1
    assert await _chemins(db_session) == tout | {"Ebook/disparu"}   # hors du dossier : on n'en sait rien


# ─── Lot limité à un dossier, ou aux cases cochées ─────────────────────────────

async def test_l_apercu_limite_a_un_dossier(db_session, depot, bac):
    emp = await _emplacement(db_session, depot, bac)
    await plan.calculer(db_session, depot, emp, ia=None)
    await _tout_valider(db_session)
    ops = await deplacements.apercu(db_session, depot, emp, sous="Films")
    assert [o["source"] for o in ops] == ["Films/Dark.S01E01.mkv"]
    with pytest.raises(deplacements.RangementRefuse):
        await deplacements.apercu(db_session, depot, emp, sous="../ailleurs")


async def test_seules_les_cases_cochees_entrent_dans_le_lot(db_session, depot, bac):
    emp = await _emplacement(db_session, depot, bac)
    await plan.calculer(db_session, depot, emp, ia=None)
    await _tout_valider(db_session)
    roman = (await db_session.execute(select(PlanProposition).where(
        PlanProposition.chemin == "roman.epub"))).scalar_one()
    lot = await deplacements.creer_lot(db_session, depot, emp, "un seul", "tclement", [roman.id])
    assert [o["source"] for o in lot.operations] == ["roman.epub"] and lot.nb == 1


async def test_tout_decocher_ne_range_rien(db_session, depot, bac):
    emp = await _emplacement(db_session, depot, bac)
    await plan.calculer(db_session, depot, emp, ia=None)
    await _tout_valider(db_session)
    assert await deplacements.apercu(db_session, depot, emp, []) == []
    with pytest.raises(deplacements.RangementRefuse):
        await deplacements.creer_lot(db_session, depot, emp, "vide", None, [])


# ─── Routes ────────────────────────────────────────────────────────────────────

async def test_routes_apercu_et_lot(client, db_session, depot, bac):
    emp = await _emplacement(db_session, depot, bac)
    await plan.calculer(db_session, depot, emp, ia=None)
    await _tout_valider(db_session)
    r = await client.post("/api/inventaire/rangement/apercu", json={"emplacement_id": emp.id, "sous": "/Films/"})
    assert r.status_code == 200 and r.json()["nb"] == 1
    r = await client.post("/api/inventaire/rangement/lots",
                          json={"emplacement_id": emp.id, "proposition_ids": [], "libelle": "rien"})
    assert r.status_code == 400                                 # aucune case cochée : aucun lot


async def test_route_calcul_limite_et_anti_empilement(client, db_session, depot, bac):
    emp = await _emplacement(db_session, depot, bac)
    url = f"/api/inventaire/plan/calcul/{emp.id}"
    assert (await client.post(url, params={"sous": "../x"})).status_code == 400
    films = (await client.post(url, params={"sous": "Films"})).json()
    assert films["statut"] == "demarre"
    # Un calcul de « Films » qui attend couvre « Films/Le Film (2020) »… mais pas tout l'emplacement.
    assert (await client.post(url, params={"sous": "Films/Le Film (2020)"})).json() == {
        "job_id": films["job_id"], "statut": "deja_en_file"}
    tout = (await client.post(url)).json()
    assert tout["statut"] == "demarre"
    # Tout l'emplacement, en attente, couvre n'importe quel dossier.
    assert (await client.post(url, params={"sous": "Ebook"})).json()["job_id"] == tout["job_id"]
    params = sorted((p.get("sous") or "") for p in (await db_session.execute(select(Job.parametres))).scalars().all())
    assert params == ["", "Films"]
