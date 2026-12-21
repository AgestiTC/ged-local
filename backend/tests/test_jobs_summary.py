"""GET /api/jobs/summary — un seul appel pour le badge « Tâches » (plan cohérence-structure, étape 17).
Tâches 100 % FICTIVES."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from models.document import Document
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
            Job(type="rapport", statut="completed", completed_at=maintenant, parametres={"prompt": "autre rapport"}),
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


def _job(statut, heures, type_="remarkable_transcription", document_id=None, **parametres):
    return Job(type=type_, statut=statut, document_id=document_id, parametres=parametres or None,
               completed_at=datetime.now(timezone.utc) - timedelta(hours=heures))


class TestEchecsRecents:
    """Le bandeau compte les travaux ENCORE en échec, pas les essais ratés (21/12/2026 : 45 pour une note)."""

    async def _compte(self, client, db, *jobs):
        await _ajouter(db, *jobs)
        return (await client.get("/api/jobs/summary")).json()["echecs_recents"]

    @pytest.mark.asyncio
    async def test_un_meme_travail_relance_compte_une_fois(self, client, db_session):
        jobs = [_job("failed", h, note_id="n1", correlation_id=f"c{h}") for h in range(1, 6)]
        assert await self._compte(client, db_session, *jobs, _job("failed", 2, note_id="n2")) == 2

    @pytest.mark.asyncio
    async def test_reussi_depuis_ne_compte_plus(self, client, db_session):
        assert await self._compte(client, db_session, _job("failed", 3, note_id="n1", correlation_id="a"),
                                  _job("completed", 1, note_id="n1", correlation_id="b")) == 0

    @pytest.mark.asyncio
    async def test_reussite_anterieure_ou_d_un_autre_objet_ne_repare_rien(self, client, db_session):
        assert await self._compte(client, db_session, _job("completed", 5, note_id="n1"),
                                  _job("failed", 3, note_id="n1"), _job("completed", 1, note_id="n2")) == 1

    @pytest.mark.asyncio
    async def test_lecture_directe_repare_l_echec_du_lot(self, client, db_session):
        assert await self._compte(client, db_session, _job("failed", 3, note_id="n1"),
                                  _job("completed", 1, "remarkable_lecture_directe", note_id="n1")) == 0

    @pytest.mark.asyncio
    async def test_documents(self, client, db_session):
        repare, casse = uuid.uuid4(), uuid.uuid4()
        db_session.add_all([Document(id=i, chemin=f"/fictif/{i}", nom=f"{i}.pdf", extension="pdf", hash_sha256=str(i))
                            for i in (repare, casse)])
        await db_session.commit()
        assert await self._compte(
            client, db_session,
            _job("failed", 4, "ia_enrich", repare), _job("completed", 1, "ia_enrich", repare),
            _job("failed", 4, "ia_enrich", casse, origine="lot"), _job("failed", 2, "ia_enrich", casse),
            _job("completed", 1, "ia_embed", casse),   # un autre travail sur le même document
        ) == 1


class TestAcces:
    def test_meme_regle_que_la_liste_des_jobs(self):
        assert classer("GET", "/api/jobs/summary") == classer("GET", "/api/jobs") == UTILISATEUR

    @pytest.mark.asyncio
    async def test_utilisateur_simple_peut_lire(self, client, auth_on, db_session):
        jeton = await creer_session(db_session, "utilisateur")
        r = await client.get("/api/jobs/summary", headers=cookie(jeton))
        assert r.status_code == 200, r.text
