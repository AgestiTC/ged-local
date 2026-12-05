"""GET /api/jobs/summary — un seul appel pour le badge « Tâches » (plan cohérence-structure, étape 17).
Tâches 100 % FICTIVES."""

from datetime import datetime, timedelta, timezone

import pytest

from models.job import Job
from services.acces import UTILISATEUR, classer
from test_auth_protection import SYNC, auth_on, client, cookie, creer_session  # noqa: F401 — fixtures

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


async def _ajouter(db, *jobs):
    db.add_all(jobs)
    await db.commit()


class TestSummary:
    @pytest.mark.asyncio
    async def test_base_vide(self, client):
        r = await client.get("/api/jobs/summary")
        assert r.status_code == 200, r.text
        corps = r.json()
        assert (corps["en_cours"], corps["en_attente"], corps["echecs_recents"]) == (0, 0, 0)
        assert corps["derniers"] == [] and corps["actifs"] == []

    @pytest.mark.asyncio
    async def test_compteurs_par_statut(self, client, db_session):
        maintenant = datetime.now(timezone.utc)
        await _ajouter(
            db_session,
            *[Job(type="analyze", statut="running", started_at=maintenant) for _ in range(2)],
            *[Job(type="analyze", statut="pending") for _ in range(3)],
            Job(type="rapport", statut="completed", completed_at=maintenant),
            Job(type="rapport", statut="failed", completed_at=maintenant - timedelta(hours=1)),
            # Échec ancien : hors de la fenêtre des échecs « récents ».
            Job(type="rapport", statut="failed", completed_at=maintenant - timedelta(days=3)),
        )
        corps = (await client.get("/api/jobs/summary")).json()
        assert corps["en_cours"] == 2 and corps["en_attente"] == 3 and corps["echecs_recents"] == 1

    @pytest.mark.asyncio
    async def test_dix_derniers_du_plus_recent_au_plus_ancien(self, client, db_session):
        await _ajouter(db_session, *[
            Job(type="demo", statut="completed", created_at=T0 + timedelta(minutes=i)) for i in range(14)
        ])
        derniers = (await client.get("/api/jobs/summary")).json()["derniers"]
        assert len(derniers) == 10
        dates = [d["created_at"] for d in derniers]
        assert dates == sorted(dates, reverse=True)
        assert dates[0].startswith("2026-12-05T12:13")
        for cle in ("id", "type", "statut", "created_at", "started_at", "progress"):
            assert cle in derniers[0]

    @pytest.mark.asyncio
    async def test_actifs_remontent_un_job_ancien_en_cours(self, client, db_session):
        # Un job qui tourne depuis longtemps, noyé sous 10 récents : la mini-barre doit le suivre.
        await _ajouter(db_session,
                       Job(type="analyze", statut="running", created_at=T0 - timedelta(days=1), progress=40),
                       *[Job(type="demo", statut="completed", created_at=T0 + timedelta(minutes=i)) for i in range(12)])
        corps = (await client.get("/api/jobs/summary")).json()
        assert all(d["statut"] == "completed" for d in corps["derniers"])
        assert [a["progress"] for a in corps["actifs"]] == [40]

    @pytest.mark.asyncio
    async def test_echec_sans_date_de_fin_compte_via_la_creation(self, client, db_session):
        maintenant = datetime.now(timezone.utc)
        await _ajouter(db_session,
                       Job(type="rapport", statut="failed", completed_at=None, created_at=maintenant),
                       Job(type="rapport", statut="failed", completed_at=None, created_at=maintenant - timedelta(days=5)))
        assert (await client.get("/api/jobs/summary")).json()["echecs_recents"] == 1

    @pytest.mark.asyncio
    async def test_ni_resultat_ni_parametres_complets(self, client, db_session):
        await _ajouter(db_session, Job(type="indexation", statut="running",
                                       parametres={"chemin": "/a/b", "secret": "x"}, resultat={"fuite": 1}))
        corps = (await client.get("/api/jobs/summary")).json()
        assert "secret" not in str(corps)
        assert corps["derniers"][0]["parametres"] == {"chemin": "/a/b"}
        assert "resultat" not in corps["derniers"][0]          # omis pour les derniers…
        assert corps["actifs"][0]["resultat"] == {"fuite": 1}  # …gardé pour les jobs en cours (temps restant)

    @pytest.mark.asyncio
    async def test_summary_n_est_pas_pris_pour_un_id(self, client):
        # Ordre des routes : /jobs/summary ne doit pas tomber dans /jobs/{job_id} (400 « ID invalide »).
        r = await client.get("/api/jobs/summary")
        assert r.status_code == 200 and "en_cours" in r.json()


class TestAcces:
    def test_meme_regle_que_la_liste_des_jobs(self):
        assert classer("GET", "/api/jobs/summary") == classer("GET", "/api/jobs") == UTILISATEUR

    @pytest.mark.asyncio
    async def test_utilisateur_simple_peut_lire(self, client, auth_on, db_session):
        jeton = await creer_session(db_session, "utilisateur")
        r = await client.get("/api/jobs/summary", headers=cookie(jeton))
        assert r.status_code == 200, r.text
