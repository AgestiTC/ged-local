"""
ZIP : l'archive est scannée par ClamAV AVANT Tika, comme `process_file` et `ia_contenu`.

Plan docs/plan-coherence-structure-2026-12.md, étape 1. Un verdict infecté OU `non_scanne` refuse
l'archive : rien n'est lu par Tika, rien n'est indexé (pas d'indexation silencieuse).
Données fictives générées ici ; aucun vrai fichier.
"""
import zipfile
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from models import Base
from models.document import Document
from services import clamav_service
from services.extraction import ArchiveRefusee, ExtractionService


@pytest_asyncio.fixture
async def mem_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False})
    with patch("models.embedding.HALFVEC", lambda dim: None):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def archive(tmp_path):
    chemin = tmp_path / "lot.zip"
    with zipfile.ZipFile(chemin, "w") as z:
        z.writestr("a.txt", "contenu fictif")
    return chemin


@pytest.fixture
def service():
    tika = MagicMock()
    tika.extract_metadata = AsyncMock(return_value=[
        {"X-TIKA:content": "Texte fictif du sous-document.", "resourceName": "a.txt",
         "Content-Type": "text/plain"}])
    return ExtractionService(tika, MagicMock(), MagicMock())


async def _nb_documents(db) -> int:
    return len((await db.execute(select(Document.id))).all())


@pytest.mark.asyncio
async def test_zip_sain_declenche_scan_avant_tika(service, archive, mem_db):
    ordre = []
    scan = AsyncMock(side_effect=lambda p: ordre.append("scan") or (True, None, clamav_service.SAIN))
    service.tika.extract_metadata.side_effect = lambda *a, **k: ordre.append("tika") or [
        {"X-TIKA:content": "Texte fictif.", "resourceName": "a.txt", "Content-Type": "text/plain"}]
    with patch.object(clamav_service, "scan_file", scan):
        ids = await service.process_zip(archive, db=mem_db, differer_ia=True)
    scan.assert_awaited_once_with(str(archive))
    assert ordre == ["scan", "tika"]
    assert len(ids) == 1


@pytest.mark.asyncio
async def test_zip_antivirus_desactive_reste_accepte(service, archive, mem_db):
    with patch.object(clamav_service, "scan_file",
                      AsyncMock(return_value=(True, None, clamav_service.DESACTIVE))):
        ids = await service.process_zip(archive, db=mem_db, differer_ia=True)
    assert len(ids) == 1


@pytest.mark.asyncio
async def test_zip_infecte_leve_sans_rien_indexer(service, archive, mem_db):
    with patch.object(clamav_service, "scan_file",
                      AsyncMock(return_value=(False, "Eicar-Test", clamav_service.INFECTE))):
        with pytest.raises(ArchiveRefusee, match="Eicar-Test"):
            await service.process_zip(archive, db=mem_db)
    service.tika.extract_metadata.assert_not_awaited()
    assert await _nb_documents(mem_db) == 0


@pytest.mark.asyncio
async def test_zip_non_scanne_leve_sans_rien_indexer(service, archive, mem_db):
    with patch.object(clamav_service, "scan_file",
                      AsyncMock(return_value=(True, None, clamav_service.NON_SCANNE))):
        with pytest.raises(ArchiveRefusee, match="non examin"):
            await service.process_zip(archive, db=mem_db)
    service.tika.extract_metadata.assert_not_awaited()
    assert await _nb_documents(mem_db) == 0


# ─── Tâche de fond de l'upload : refus propre, pas de trace, archive infectée supprimée ───────────

class _SessionFausse:
    """Session SQLAlchemy minimale : un job en base, rollback/commit enregistrés."""

    def __init__(self, job, appels):
        self._job, self._appels = job, appels

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def execute(self, *_a, **_k):
        resultat = MagicMock()
        resultat.scalar_one_or_none.return_value = self._job
        return resultat

    async def flush(self):
        pass

    async def commit(self):
        self._appels.append("commit")

    async def rollback(self):
        self._appels.append("rollback")


async def _lancer(archive, erreur, monkeypatch):
    import uuid
    from types import SimpleNamespace
    from services import extraction_factory as upload

    job = SimpleNamespace(statut="pending", erreur=None, started_at=None, completed_at=None, resultat=None)
    appels: list = []
    service = MagicMock()
    service.process_zip = AsyncMock(side_effect=erreur)
    monkeypatch.setattr(upload, "creer_service_extraction", lambda: service)
    monkeypatch.setattr("database.AsyncSessionLocal", lambda: _SessionFausse(job, appels))
    erreurs_journal = MagicMock()
    monkeypatch.setattr(upload.log, "error", erreurs_journal)
    await upload.executer_extraction_fichier(archive, "upload", str(uuid.uuid4()))
    return job, appels, erreurs_journal


@pytest.mark.asyncio
async def test_upload_zip_infecte_job_failed_propre_et_archive_supprimee(archive, monkeypatch):
    job, appels, erreurs = await _lancer(
        archive, ArchiveRefusee("Menace détectée par l'antivirus : Eicar", infecte=True), monkeypatch)
    assert job.statut == "failed" and "Eicar" in job.erreur
    assert "rollback" in appels
    assert not archive.exists()
    erreurs.assert_not_called()   # pas de trace d'erreur : c'est un refus attendu


@pytest.mark.asyncio
async def test_upload_zip_non_scanne_job_failed_archive_gardee(archive, monkeypatch):
    job, appels, erreurs = await _lancer(archive, ArchiveRefusee("Archive non examinée"), monkeypatch)
    assert job.statut == "failed" and "non examin" in job.erreur
    assert archive.exists()
    erreurs.assert_not_called()


@pytest.mark.asyncio
async def test_upload_autre_erreur_reste_journalisee_en_erreur(archive, monkeypatch):
    job, _appels, erreurs = await _lancer(archive, RuntimeError("panne Tika"), monkeypatch)
    assert job.statut == "failed" and archive.exists()
    erreurs.assert_called_once()
