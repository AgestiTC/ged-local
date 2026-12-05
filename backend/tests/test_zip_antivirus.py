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


# ─── Extraction durable (étape 12) : refus propre, pas de trace d'erreur, archive infectée supprimée ───

class _SessionFausse:
    """Session SQLAlchemy minimale : rollback/commit enregistrés."""

    def __init__(self, appels):
        self._appels = appels

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def commit(self):
        self._appels.append("commit")

    async def rollback(self):
        self._appels.append("rollback")


def _service_qui_refuse(erreur):
    service = MagicMock()
    service.process_zip = AsyncMock(side_effect=erreur)
    return service


async def _extraire(archive, erreur, monkeypatch):
    from services import extraction_factory

    appels: list = []
    monkeypatch.setattr(extraction_factory, "creer_service_extraction", lambda: _service_qui_refuse(erreur))
    monkeypatch.setattr("database.AsyncSessionLocal", lambda: _SessionFausse(appels))
    erreurs_journal = MagicMock()
    monkeypatch.setattr(extraction_factory.log, "error", erreurs_journal)
    try:
        await extraction_factory.extraire_fichier(archive, "upload")
    except Exception as e:  # noqa: BLE001 — on inspecte ce qui remonte
        return e, appels, erreurs_journal
    return None, appels, erreurs_journal


@pytest.mark.asyncio
async def test_extraire_fichier_zip_infecte_echec_attendu_et_archive_supprimee(archive, monkeypatch):
    from services.classement_echecs import EchecAttendu
    exc, appels, erreurs = await _extraire(
        archive, ArchiveRefusee("Menace détectée par l'antivirus : Eicar", infecte=True), monkeypatch)
    assert isinstance(exc, EchecAttendu) and "Eicar" in str(exc)
    assert "rollback" in appels and "commit" not in appels
    assert not archive.exists()
    erreurs.assert_not_called()   # pas de trace d'erreur : c'est un refus attendu


@pytest.mark.asyncio
async def test_extraire_fichier_zip_non_examine_archive_gardee(archive, monkeypatch):
    from services.classement_echecs import EchecAttendu
    exc, _appels, erreurs = await _extraire(archive, ArchiveRefusee("Archive non examinée"), monkeypatch)
    assert isinstance(exc, EchecAttendu) and "non examin" in str(exc)
    assert archive.exists()
    erreurs.assert_not_called()


@pytest.mark.asyncio
async def test_extraire_fichier_autre_erreur_remonte_telle_quelle(archive, monkeypatch):
    exc, appels, _ = await _extraire(archive, RuntimeError("panne Tika"), monkeypatch)
    assert type(exc) is RuntimeError and "panne Tika" in str(exc)
    assert "rollback" in appels and archive.exists()


# Même scénario par le worker : le job finit `failed` avec le motif, sans trace d'erreur ni report.

@pytest_asyncio.fixture
async def banc_worker(test_engine):
    from services import extraction_factory, job_handlers, job_worker as jw
    f = async_sessionmaker(test_engine, expire_on_commit=False)
    with patch.object(jw, "AsyncSessionLocal", f), patch.object(job_handlers, "AsyncSessionLocal", f),          patch("database.AsyncSessionLocal", f),          patch.object(jw, "_HANDLERS", {"extraction": job_handlers.handler_extraction}):
        yield f, jw, extraction_factory


async def _job_via_worker(banc, archive, erreur, monkeypatch):
    import uuid
    from models.job import Job
    f, jw, factory = banc
    monkeypatch.setattr(factory, "creer_service_extraction", lambda: _service_qui_refuse(erreur))
    erreurs = MagicMock()
    monkeypatch.setattr(factory.log, "error", erreurs)
    monkeypatch.setattr(jw.log, "error", erreurs)
    async with f() as db:
        jid = await jw.enqueue(db, "extraction", {"fichier": str(archive), "source": "upload", "type": "zip"})
        await db.commit()
    assert await jw._claim("depot", 1) == [jid]
    await jw._run(jid)
    async with f() as db:
        return await db.get(Job, uuid.UUID(jid)), erreurs


@pytest.mark.asyncio
async def test_worker_zip_infecte_job_failed_eicar_archive_supprimee(banc_worker, archive, monkeypatch):
    job, erreurs = await _job_via_worker(
        banc_worker, archive, ArchiveRefusee("Menace détectée par l'antivirus : Eicar", infecte=True), monkeypatch)
    assert job.statut == "failed" and "Eicar" in job.erreur
    assert not archive.exists()
    erreurs.assert_not_called()


@pytest.mark.asyncio
async def test_worker_zip_non_examine_archive_conservee(banc_worker, archive, monkeypatch):
    job, erreurs = await _job_via_worker(banc_worker, archive, ArchiveRefusee("Archive non examinée"), monkeypatch)
    assert job.statut == "failed" and "non examin" in job.erreur
    assert archive.exists()
    erreurs.assert_not_called()
