"""Rangement — la recherche des sagas se relance seule après un scan (12/12/2026, ROADMAP « sagas »).

Un film NOUVEAU dans « Films » ou « Dessins Animes » enfile `plan_sagas` (Plex tout de suite, l'IA la
nuit, comme le bouton « Chercher les sagas »), une seule fois. Sans film nouveau : rien.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fakes.depot_memoire import DepotMemoire
from sqlalchemy import select

from models.job import Job
from services import job_worker
from services.rangement import alertes, plan, service
from services.rangement.exclusions import Exclusions
from services.rangement.scan import Scanner


def _ecrire(p: Path, n: int = 10) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)


@pytest.fixture
def depot(monkeypatch) -> DepotMemoire:
    d = DepotMemoire()
    monkeypatch.setattr(service, "fabrique", lambda: d)
    # Le disque réel de la machine de test ne doit pas ajouter d'alerte « disque occupé ».
    monkeypatch.setattr(alertes, "occupation", lambda racine: (50.0, 100 * 2**30))
    return d


async def _mediatheque(db, depot, tmp_path):
    bac = tmp_path / "media"
    _ecrire(bac / "Films" / "Le Film (2020)" / "film.mkv", 500)
    _ecrire(bac / "Dessins Animes" / "Vieux (1990)" / "v.mkv", 100)
    _ecrire(bac / "Ebook" / "livre.epub", 50)
    emp = await depot.creer_emplacement("Médiathèque", str(bac).replace("\\", "/"))
    await Scanner(depot, emp, Exclusions()).executer()
    await plan.charger_modele_media(db, depot, emp)
    await plan.calculer(db, depot, emp, ia=None)
    await db.commit()
    return bac, emp


async def _types(db) -> list[str]:
    return sorted(j.type for j in (await db.execute(select(Job))).scalars().all())


async def test_un_film_nouveau_relance_les_sagas_une_seule_fois(db_session, depot, tmp_path):
    bac, emp = await _mediatheque(db_session, depot, tmp_path)
    _ecrire(bac / "Films" / "Dune (2021)" / "dune.mkv", 300)
    await Scanner(depot, emp, Exclusions()).executer()
    assert "Films/Dune (2021)" in await plan.nouveaux_elements(db_session, depot, emp)

    await alertes.apres_scan(db_session, depot, emp)
    await alertes.apres_scan(db_session, depot, emp)      # la tournée repasse : pas d'empilement
    await db_session.commit()

    assert await _types(db_session) == ["plan_propositions", "plan_regles", "plan_sagas"]
    [j] = (await db_session.execute(select(Job).where(Job.type == "plan_sagas"))).scalars().all()
    assert j.parametres["emplacement_id"] == emp.id and j.parametres["ia"] is True   # Plex puis l'IA la nuit


async def test_un_dessin_anime_nouveau_relance_aussi_les_sagas(db_session, depot, tmp_path):
    bac, emp = await _mediatheque(db_session, depot, tmp_path)
    _ecrire(bac / "Dessins Animes" / "Astérix (1967)" / "a.mkv", 300)
    await Scanner(depot, emp, Exclusions()).executer()

    await alertes.apres_scan(db_session, depot, emp)
    await db_session.commit()

    assert "plan_sagas" in await _types(db_session)


async def test_sans_film_nouveau_pas_de_recherche_de_sagas(db_session, depot, tmp_path):
    bac, emp = await _mediatheque(db_session, depot, tmp_path)
    _ecrire(bac / "roman.epub", 40)                       # nouveau, mais pas un film
    await Scanner(depot, emp, Exclusions()).executer()

    await alertes.apres_scan(db_session, depot, emp)
    await db_session.commit()

    assert await _types(db_session) == ["plan_propositions", "plan_regles"]


async def test_scan_sans_rien_de_nouveau_n_enfile_rien(db_session, depot, tmp_path):
    _, emp = await _mediatheque(db_session, depot, tmp_path)
    await Scanner(depot, emp, Exclusions()).executer()

    await alertes.apres_scan(db_session, depot, emp)
    await db_session.commit()

    assert await _types(db_session) == []


async def test_une_recherche_deja_en_file_suffit(db_session, depot, tmp_path):
    bac, emp = await _mediatheque(db_session, depot, tmp_path)
    await job_worker.enqueue(db_session, "plan_sagas", {"emplacement_id": emp.id, "ia": False,
                                                        "cible": f"emplacement:{emp.id}"})
    await db_session.commit()
    _ecrire(bac / "Films" / "Dune (2021)" / "dune.mkv", 300)
    await Scanner(depot, emp, Exclusions()).executer()

    await alertes.apres_scan(db_session, depot, emp)
    await db_session.commit()

    assert (await _types(db_session)).count("plan_sagas") == 1
