"""
Rangement — « Supprimer » = mettre à la corbeille du NAS (option A, 28/11/2026), dans un BAC À SABLE.

Rien n'est jamais effacé : l'élément part dans `#recycle/<son dossier d'origine>` par un lot ordinaire
(aperçu, journal, annulation). Sans corbeille activée sur le partage, rien ne bouge.
"""

from pathlib import Path

import pytest
from sqlalchemy import select

from fakes.depot_memoire import DepotMemoire
from models.plan_classement import PlanProposition
from services.rangement import corbeille, deplacements, plan, service
from services.rangement.depot import Emplacement
from services.rangement.exclusions import Exclusions
from services.rangement.scan import Scanner

FILM = "Films/Le Film (2020)"


def _ecrire(p: Path, n: int = 10) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)


@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    return d


@pytest.fixture
def emissions(monkeypatch) -> list[dict]:
    vus: list[dict] = []

    async def emit(action, statut, **kw):
        vus.append({"action": action, **kw})
    monkeypatch.setattr(deplacements.audit, "emit", emit)
    return vus


def _bac(tmp_path: Path, avec_corbeille: bool = True) -> Path:
    r = tmp_path / "media"
    _ecrire(r / FILM / "film.mkv", 500)
    _ecrire(r / "Ebook" / "livre.epub", 50)
    if avec_corbeille:
        (r / "#recycle").mkdir(parents=True)     # corbeille DSM activée sur le partage
    return r


async def _a_supprimer(db, depot, racine: Path):
    emp = await depot.creer_emplacement("Médiathèque", str(racine).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.charger_modele_media(db, depot, emp)
    await plan.calculer(db, depot, emp, ia=None)
    p = (await db.execute(select(PlanProposition).where(PlanProposition.chemin == FILM))).scalars().one()
    await plan.decider(db, p, "validee", "tclement", corbeille.CORBEILLE, plan.partage_de(emp))
    return emp, p


async def test_supprimer_met_a_la_corbeille_puis_annuler_le_remet(db_session, depot, tmp_path, emissions):
    bac = _bac(tmp_path)
    emp, p = await _a_supprimer(db_session, depot, bac)
    assert p.destination == "#recycle" and p.noeud_id is None and p.par == "humain"
    ops = await deplacements.apercu(db_session, depot, emp, [p.id])
    assert [(o["source"], o["dossier"], o["suppression"]) for o in ops] == [(FILM, "#recycle/Films", True)]

    lot = await deplacements.creer_lot(db_session, depot, emp, "ménage", "tclement", [p.id])
    await deplacements.appliquer(db_session, lot, emp, racine_autorisee=str(bac.parent))
    assert lot.statut == "range"
    assert (bac / "#recycle" / FILM / "film.mkv").exists() and not (bac / FILM).exists()
    assert [e["action"] for e in emissions] == ["rangement_suppression"]
    assert emissions[0]["auteur"] == "tclement" and emissions[0]["detail"]["taille"] == 500

    await deplacements.annuler(db_session, lot, "tclement")
    assert (bac / FILM / "film.mkv").exists() and not (bac / "#recycle" / FILM).exists()


async def test_sans_corbeille_activee_rien_ne_bouge(db_session, depot, tmp_path, emissions):
    bac = _bac(tmp_path, avec_corbeille=False)
    emp, p = await _a_supprimer(db_session, depot, bac)
    lot = await deplacements.creer_lot(db_session, depot, emp, "ménage", "tclement", [p.id])
    await deplacements.appliquer(db_session, lot, emp, racine_autorisee=str(bac.parent))
    assert lot.statut == "refuse" and "corbeille du partage absente" in lot.message
    assert (bac / FILM / "film.mkv").exists() and not (bac / "#recycle").exists()   # aucune fausse corbeille
    assert emissions == []


async def test_une_rubrique_du_plan_ne_se_supprime_pas(db_session, depot, tmp_path):
    bac = _bac(tmp_path)
    emp = await depot.creer_emplacement("Médiathèque", str(bac).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.charger_modele_media(db_session, depot, emp)
    p = await plan.proposition_pour(db_session, emp.id, "Films")
    with pytest.raises(ValueError, match="rubrique"):
        await plan.decider(db_session, p, "validee", "x", corbeille.CORBEILLE, plan.partage_de(emp))


async def test_un_refus_de_l_emplacement_bloque_la_decision(db_session, depot, tmp_path):
    bac = _bac(tmp_path)
    emp = await depot.creer_emplacement("Médiathèque", str(bac).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.charger_modele_media(db_session, depot, emp)
    await plan.calculer(db_session, depot, emp, ia=None)
    p = (await db_session.execute(select(PlanProposition).where(PlanProposition.chemin == FILM))).scalars().one()
    with pytest.raises(ValueError, match="sous-dossier"):
        await plan.decider(db_session, p, "validee", "x", corbeille.CORBEILLE, plan.partage_de(emp),
                           "corbeille hors de ce sous-dossier")
    assert p.destination != "#recycle"


def test_corbeille_seulement_a_la_racine_du_partage():
    def smb(sous: str) -> Emplacement:
        return Emplacement(id=1, libelle="x", racine=f"smb://nas/media/{sous}".rstrip("/"), source="smb",
                           partage="media", sous_dossier=sous)
    assert corbeille.corbeille_refusee(smb("/")) is None
    assert "racine du partage" in (corbeille.corbeille_refusee(smb("nas-media")) or "")
    assert corbeille.dossier_corbeille("DVD/Zootopie.mkv") == "#recycle/DVD"
    assert corbeille.dossier_corbeille("roman.epub") == "#recycle"
