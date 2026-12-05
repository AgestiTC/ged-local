"""
Plan cohérence-structure, étape 12 — l'extraction passe par le worker durable
==============================================================================
Avant : `BackgroundTasks` dans l'API (perdue au redémarrage, `folder_tag` jamais écrit en base,
ligne `jobs` laissée `pending` à vie). Maintenant : un job `extraction` (classe `depot`) exécuté par
le worker, repris après un crash comme les autres.

Aucun appel réseau : Tika, Ollama et les embeddings sont simulés ; SQLite en mémoire.
"""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.document import Document
from models.job import Job
from services import extraction_factory, job_handlers, job_worker as jw
from services.classement_echecs import EchecAttendu
from services.extraction import ExtractionService

TEXTE = "Contrat de maintenance — texte de test fictif."


@pytest_asyncio.fixture
async def banc(test_engine, mock_tika, mock_ollama, mock_embedding_service):
    """Fabrique de sessions branchée partout où le worker et le handler ouvrent leur session."""
    f = async_sessionmaker(test_engine, expire_on_commit=False)
    mock_tika.extract_metadata = AsyncMock(
        side_effect=lambda *_a, **_k: [{"tk:content": TEXTE, "Content-Type": "application/pdf"}])
    service = ExtractionService(mock_tika, mock_ollama, mock_embedding_service)
    with patch.object(jw, "AsyncSessionLocal", f), patch.object(job_handlers, "AsyncSessionLocal", f), \
         patch("database.AsyncSessionLocal", f), \
         patch.object(extraction_factory, "creer_service_extraction", lambda: service), \
         patch.object(jw, "_HANDLERS", dict(jw._HANDLERS)):
        jw._HANDLERS.setdefault("extraction", job_handlers.handler_extraction)
        yield f, mock_ollama


async def _enfiler(f, params: dict, document_id=None) -> str:
    async with f() as db:
        jid = await jw.enqueue(db, "extraction", params, document_id=document_id)
        await db.commit()
    return jid


@pytest.mark.asyncio
async def test_un_job_extraction_est_pris_par_la_classe_depot_puis_termine(banc, tmp_path):
    f, mock_ollama = banc
    fichier = tmp_path / "contrat.pdf"
    fichier.write_bytes(b"%PDF-1.4 contenu")
    jid = await _enfiler(f, {"fichier": str(fichier), "source": "upload", "folder_tag": "Contrats"})

    assert await jw._claim("depot", 1) == [jid]
    await jw._run(jid)

    async with f() as db:
        job = await db.get(Job, uuid.UUID(jid))
        doc = (await db.execute(select(Document))).scalar_one()
    assert job.statut == "completed"
    assert job.resultat["doc_id"] == str(doc.id)
    assert doc.texte_extrait == TEXTE
    mock_ollama.generate.assert_not_called()   # l'IA est différée (jobs d'étape), pas dans l'extraction


@pytest.mark.asyncio
async def test_le_dossier_d_origine_est_transmis_a_l_extraction(banc, tmp_path):
    """Le bug d'avant : `folder_tag` n'était jamais écrit dans les paramètres du job."""
    f, _ = banc
    fichier = tmp_path / "a.pdf"
    fichier.write_bytes(b"%PDF-1.4 a")
    jid = await _enfiler(f, {"fichier": str(fichier), "source": "upload", "folder_tag": "Factures"})
    appels = []
    service = extraction_factory.creer_service_extraction()
    vrai = service.process_file

    async def espion(*a, **k):
        appels.append(k.get("folder_tag"))
        return await vrai(*a, **k)

    service.process_file = espion
    await jw._claim("depot", 1)
    await jw._run(jid)
    assert appels == ["Factures"]


@pytest.mark.asyncio
async def test_fichier_absent_le_job_echoue_avec_un_message_clair(banc, tmp_path):
    f, _ = banc
    jid = await _enfiler(f, {"fichier": str(tmp_path / "disparu.pdf"), "source": "upload"})
    await jw._claim("depot", 1)
    await jw._run(jid)
    async with f() as db:
        job = await db.get(Job, uuid.UUID(jid))
    assert job.statut == "failed" and "disparu.pdf" in job.erreur


@pytest.mark.asyncio
async def test_parametre_fichier_manquant(banc):
    f, _ = banc
    jid = await _enfiler(f, {"source": "upload"})
    await jw._claim("depot", 1)
    await jw._run(jid)
    async with f() as db:
        job = await db.get(Job, uuid.UUID(jid))
    assert job.statut == "failed" and "fichier manquant" in job.erreur


@pytest.mark.asyncio
async def test_une_panne_tika_laisse_le_job_failed_et_journalise_l_erreur(banc, tmp_path, monkeypatch):
    f, _ = banc
    fichier = tmp_path / "x.pdf"
    fichier.write_bytes(b"%PDF-1.4 x")
    service = extraction_factory.creer_service_extraction()
    service.process_file = AsyncMock(side_effect=RuntimeError("panne Tika"))
    jid = await _enfiler(f, {"fichier": str(fichier), "source": "upload"})
    await jw._claim("depot", 1)
    await jw._run(jid)
    async with f() as db:
        job = await db.get(Job, uuid.UUID(jid))
    assert job.statut == "failed" and "panne Tika" in job.erreur
    assert fichier.exists()


@pytest.mark.asyncio
async def test_extraire_fichier_refus_attendu_leve_echec_attendu(tmp_path):
    from services.extraction import ArchiveRefusee
    archive = tmp_path / "a.zip"
    archive.write_bytes(b"PK")
    service = AsyncMock()
    service.process_zip = AsyncMock(side_effect=ArchiveRefusee("Menace détectée : Eicar", infecte=True))
    with patch.object(extraction_factory, "creer_service_extraction", lambda: service), \
         patch("database.AsyncSessionLocal") as sess:
        db = AsyncMock()
        sess.return_value.__aenter__.return_value = db
        with pytest.raises(EchecAttendu, match="Eicar"):
            await extraction_factory.extraire_fichier(archive, "upload")
    db.rollback.assert_awaited()
    assert not archive.exists()


# ─── Orphelins : un crash du worker ne perd plus l'extraction ────────────────

async def _job_running_depuis_2_jours(f, **champs) -> str:
    async with f() as db:
        jid = uuid.uuid4()
        db.add(Job(id=jid, type="extraction", statut="running", parametres={"fichier": "x", "source": "upload"},
                   started_at=datetime.now(timezone.utc) - timedelta(days=2),
                   created_at=datetime.now(timezone.utc) - timedelta(days=2), **champs))
        await db.commit()
    return str(jid)


@pytest.mark.asyncio
async def test_un_orphelin_est_remis_en_attente_puis_repris(banc):
    f, _ = banc
    jid = await _job_running_depuis_2_jours(f)
    remis, abandonnes = await jw.reprendre_orphelins()
    assert (remis, abandonnes) == (1, 0)
    async with f() as db:
        job = await db.get(Job, uuid.UUID(jid))
    assert job.statut == "pending" and job.reprises == 1

    await jw._purger_pending_fantomes()   # extraction a un handler : jamais purgé
    async with f() as db:
        assert (await db.get(Job, uuid.UUID(jid))).statut == "pending"
    assert await jw._claim("depot", 1) == [jid]


@pytest.mark.asyncio
async def test_au_dela_de_trois_reprises_l_orphelin_echoue(banc):
    f, _ = banc
    jid = await _job_running_depuis_2_jours(f, reprises=jw.MAX_REPRISES)
    remis, abandonnes = await jw.reprendre_orphelins()
    assert abandonnes == 1
    async with f() as db:
        assert (await db.get(Job, uuid.UUID(jid))).statut == "failed"


# ─── Classe `depot` ──────────────────────────────────────────────────────────

def test_classe_depot():
    assert jw.classe_tache("extraction") == "depot"
    assert jw.DEPOT_TYPES == frozenset({"extraction"})
    assert "depot" in jw.CLASSES
    assert jw._budget("depot") == jw.CONCURRENCE_DEPOT == 2
    assert "extraction" in jw.INTERACTIF_TYPES
    assert "extraction" not in jw.TIKA_FOND_TYPES
    assert jw.priorite("extraction") == 0
