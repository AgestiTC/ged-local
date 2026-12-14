"""Règles par catégorie GED du plan de classement (services/rangement/plan_categories.py)."""

from pathlib import Path

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.document import Document
from models.metadata import MetadonneeIA
from models.plan_classement import PlanNoeud, PlanProposition, PlanRegle
from services.rangement import plan, plan_categories, service
from services.rangement.exclusions import Exclusions
from services.rangement.scan import Scanner


def test_dominante():
    d = plan_categories.dominante
    assert d({"Impôts": 4, "Santé": 1}) == "Impôts", "80 % tout juste"
    assert d({"Impôts": 3, "Santé": 1}) is None, "mélangé"
    assert d({"Impôts": 4, None: 2}) is None, "les documents sans catégorie comptent contre"
    assert d({"Impôts": 2}) is None, "trop peu de documents"
    assert d({None: 9}) is None and d({}) is None


@pytest.fixture
async def tom(tmp_path, db_session, monkeypatch):
    depot = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: depot)
    racine = str(tmp_path / "homes").replace("\\", "/")
    fichiers = {"@@@-trier/avis.pdf": "Impôts", "@@@-trier/ordonnance.pdf": "Santé", "@@@-trier/inconnu.pdf": None,
                "@@@-trier/photo.jpg": "-",   # pas dans la GED
                "@@@-trier/Fisc 2020/a.pdf": "Impôts", "@@@-trier/Fisc 2020/b.pdf": "Impôts", "@@@-trier/Fisc 2020/c.pdf": "Impôts",
                "@@@-trier/Fisc_2020/a.pdf": "Santé",   # voisin : `_` ne doit pas valoir « n'importe quoi »
                "@@@-trier/Vrac/a.pdf": "Impôts", "@@@-trier/Vrac/b.pdf": "Santé", "@@@-trier/Vrac/c.pdf": "Impôts",
                "10-ADMIN/rangé.pdf": "Impôts"}
    for chemin, categorie in fichiers.items():
        f = Path(racine) / chemin
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x" * 20)
        if categorie == "-":
            continue
        doc = Document(chemin=f"{racine}/{chemin}", nom=f.name, extension="pdf", hash_sha256=chemin, taille_octets=20,
                       texte_extrait="t", statut="enriched")
        db_session.add(doc)
        await db_session.flush()
        if categorie:
            db_session.add(MetadonneeIA(document_id=doc.id, categorie=categorie))
    emp = await depot.creer_emplacement("Homes", racine)
    await Scanner(depot, emp, Exclusions(arobase_racine=False)).executer()   # comme la prod (SMB sur homes/Tom)
    await plan.charger_modele_dossiers(db_session, depot, emp)
    await db_session.commit()
    return depot, emp


async def _regle(db, valeur="impôts", **k):
    n = (await db.execute(select(PlanNoeud).where(PlanNoeud.chemin == "10-ADMIN"))).scalar_one()
    db.add(PlanRegle(type="categorie_ged", valeur=valeur, noeud_id=n.id, active=True, **k))
    await db.commit()


async def _props(db):
    return {p.chemin: p for p in (await db.execute(select(PlanProposition))).scalars().all()}


async def test_la_categorie_place_fichiers_et_dossiers_homogenes(tom, db_session):
    depot, emp = tom
    await _regle(db_session)
    await plan.calculer(db_session, depot, emp)
    p = await _props(db_session)
    places = {c for c, x in p.items() if x.statut == "proposee"}
    assert places == {"@@@-trier/avis.pdf", "@@@-trier/Fisc 2020"}
    assert p["@@@-trier/Fisc 2020"].destination == "10-ADMIN"
    assert p["@@@-trier/avis.pdf"].raison == "catégorie GED « impôts »"
    assert p["10-ADMIN/rangé.pdf"].statut == "en_place"
    assert p["@@@-trier/Vrac"].statut == "sans_place", "un dossier mélangé ne part pas entier"


async def test_sans_regle_de_categorie_la_ged_n_est_pas_interrogee(tom, db_session, monkeypatch):
    depot, emp = tom

    async def interdit(*a):
        raise AssertionError("requête inutile")

    monkeypatch.setattr(plan_categories, "categorie_de", interdit)
    assert (await plan.calculer(db_session, depot, emp))["statut"] == "termine"


async def test_la_route_accepte_le_type(tom, db_session, client):
    n = (await db_session.execute(select(PlanNoeud).where(PlanNoeud.chemin == "10-ADMIN"))).scalar_one()
    r = await client.post("/api/inventaire/plan/regles", json={"type": "categorie_ged", "valeur": "Impôts", "noeud_id": n.id})
    assert r.status_code == 201, r.text
    assert "categorie_ged" in (await client.get("/api/inventaire/plan")).json()["types_regle"]
