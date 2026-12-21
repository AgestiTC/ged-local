"""Tests — plan partages NAS, étape 7 (05/12/2026) : le profil de traitement d'un partage.

`complet` : tout, comme avant. `sans_ia` : Tika seul (texte et étiquettes), aucune tâche d'IA. `catalogue` :
nom, taille, date, sans même lire le fichier. Acceptation du plan : un nouveau fichier d'un partage
« catalogue seul » ne crée aucune tâche d'IA ; changer de profil ne retraite rien de déjà indexé.
Données fictives ; Tika et Ollama simulés.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.document import Document
from models.job import Job
from models.metadata import MetadonneeIA
from models.source import Source, SourcePartage
from services import sources_partages, sync_service
from services.extraction import ExtractionService
from services.sources_partages import ReglageRefuse, choisir_profil, profil_du_chemin, regler_partage

HOTE = "192.168.42.200"
T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


async def _nas(db, profils: dict[str, str]) -> Source:
    src = Source(libelle="NAS fictif", type="smb", hote=HOTE, identifiant="lecteur", usage="ged", created_at=T0)
    db.add(src)
    await db.flush()
    for partage, profil in profils.items():
        db.add(SourcePartage(source_id=src.id, partage=partage, suivi=True, profil=profil))
    await db.flush()
    return src


def test_le_reglage_de_la_source_qui_suit_l_emporte():
    assert choisir_profil([]) == "complet", "partage jamais réglé : comme avant"
    assert choisir_profil([("sans_ia", False), ("catalogue", True)]) == "catalogue"
    assert choisir_profil([("sans_ia", False)]) == "sans_ia"
    assert choisir_profil([("inconnu", True)]) == "complet", "valeur inattendue : on ne coupe rien"


@pytest.mark.asyncio
async def test_profil_lu_depuis_le_chemin(db_session):
    await _nas(db_session, {"music": "sans_ia", "photo": "catalogue"})
    assert await profil_du_chemin(db_session, f"smb://{HOTE}/music/Album/01.mp3") == "sans_ia"
    assert await profil_du_chemin(db_session, f"smb://{HOTE}/Photo/IMG.pdf") == "catalogue", "sans la casse"
    assert await profil_du_chemin(db_session, f"smb://{HOTE}/homes/Tom/a.pdf") == "complet"
    assert await profil_du_chemin(db_session, "smb://autre-nas/music/a.mp3") == "complet"
    assert await profil_du_chemin(db_session, "/app/documents/local.pdf") == "complet"


# ─── Le pipeline : aucune tâche d'IA pour un partage « sans IA » ───────────────────────────────────────

@pytest.fixture
def fichier(tmp_path):
    f = tmp_path / "morceau_fictif.pdf"
    f.write_bytes(b"%PDF-1.4 contenu fictif de l'etape 7")
    return f


@pytest.mark.asyncio
@pytest.mark.parametrize("partage,profil,jobs_attendus", [
    ("music", "sans_ia", 0),
    ("music", "catalogue", 0),     # arrivé au pipeline malgré tout (reprise d'une erreur) : pas d'IA non plus
    ("homes", "complet", 1),
])
async def test_un_nouveau_fichier_ne_cree_aucune_tache_d_ia(db_session, mock_tika, mock_ollama,
                                                             mock_embedding_service, fichier,
                                                             partage, profil, jobs_attendus):
    await _nas(db_session, {partage: profil})
    service = ExtractionService(mock_tika, mock_ollama, mock_embedding_service)
    doc_id = await service.process_file(fichier, source="watch", db=db_session,
                                        chemin_logique=f"smb://{HOTE}/{partage}/Album/{fichier.name}")
    await db_session.commit()

    doc = await db_session.get(Document, uuid.UUID(doc_id))
    assert doc.statut == "extracted" and doc.texte_extrait, "Tika passe toujours : texte et étiquettes gardés"
    jobs = (await db_session.execute(select(Job))).scalars().all()
    assert len(jobs) == jobs_attendus
    mock_ollama.generate.assert_not_awaited()


@pytest.mark.asyncio
async def test_transcription_en_boucle_signalee_en_erreur_sans_ia(db_session, mock_tika, mock_ollama,
                                                                  mock_embedding_service, tmp_path):
    """21/12/2026 : le texte répété sans fin est refusé, et le document le DIT (sans texte, il passerait inaperçu)."""
    from services import documents_erreurs
    from services.transcription_service import TranscriptionEnBoucle
    son = tmp_path / "memo_fictif.mp3"
    son.write_bytes(b"ID3 memo fictif")
    mock_tika.extract_metadata = AsyncMock(return_value=[{"Content-Type": "audio/mpeg"}])
    service = ExtractionService(mock_tika, mock_ollama, mock_embedding_service)
    with patch("services.extraction.transcription_service.is_enabled", return_value=True), \
         patch("services.extraction.transcription_service.transcribe", AsyncMock(side_effect=TranscriptionEnBoucle(2, 3))):
        doc_id = await service.process_file(son, source="watch", db=db_session, differer_ia=True)
    doc = await db_session.get(Document, uuid.UUID(str(doc_id)))
    assert doc.statut == "error" and doc.texte_extrait is None
    assert documents_erreurs.classer(doc.erreur) == "boucle"
    assert (await db_session.execute(select(Job))).scalars().all() == []


@pytest.mark.asyncio
async def test_sans_ia_pas_de_transcription(db_session, mock_tika, mock_ollama, mock_embedding_service, tmp_path):
    await _nas(db_session, {"music": "sans_ia"})
    mp3 = tmp_path / "morceau_fictif.mp3"
    mp3.write_bytes(b"ID3 donnees audio fictives")
    mock_tika.extract_metadata = AsyncMock(return_value=[{"Content-Type": "audio/mpeg", "xmpDM:album": "Album"}])
    service = ExtractionService(mock_tika, mock_ollama, mock_embedding_service)
    with patch("services.extraction.transcription_service.is_enabled", return_value=True), \
         patch("services.extraction.transcription_service.transcribe", AsyncMock(return_value="paroles")) as tr:
        doc_id = await service.process_file(mp3, source="watch", db=db_session,
                                            chemin_logique=f"smb://{HOTE}/music/Album/{mp3.name}")
    tr.assert_not_awaited()
    doc = await db_session.get(Document, uuid.UUID(doc_id))
    assert doc.tika_metadata.get("xmpDM:album") == "Album", "les étiquettes du morceau restent (P4)"


@pytest.mark.asyncio
async def test_un_scan_finalise_a_la_main_garde_son_ia(db_session, mock_tika, mock_ollama,
                                                       mock_embedding_service, fichier):
    await _nas(db_session, {"Scan": "sans_ia"})
    service = ExtractionService(mock_tika, mock_ollama, mock_embedding_service)
    doc_id = await service.process_file(fichier, source="watch", db=db_session, differer_ia=False,
                                        chemin_logique=f"smb://{HOTE}/Scan/{fichier.name}")
    assert (await db_session.get(Document, uuid.UUID(doc_id))).statut == "enriched"


# ─── La synchro : « catalogue » ne lit pas le fichier ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_la_synchro_d_un_partage_catalogue_ne_fait_que_referencer(test_engine):
    fabrique = async_sessionmaker(test_engine, expire_on_commit=False)
    async with fabrique() as db:
        src = await _nas(db, {"photo": "catalogue"})
        await db.commit()
    service = MagicMock()
    service.catalogue_media = AsyncMock()
    service.process_file = AsyncMock()
    entree = {"chemin": f"smb://{HOTE}/photo/Vacances/compte_rendu.pdf", "rel": "/Vacances/compte_rendu.pdf",
              "taille": 1200, "mtime": T0.timestamp()}
    with patch.object(sync_service, "AsyncSessionLocal", fabrique), \
         patch.object(sync_service.smb_service, "fetch_to_temp", AsyncMock()) as fetch:
        assert await sync_service._profil_partage(src, "photo") == "catalogue"
        assert await sync_service._profil_partage(src, "homes") == "complet"
        await sync_service._traiter_fichier(service, src, "photo", None, entree, 10**9, catalogue_seul=True)
    service.catalogue_media.assert_awaited_once()
    service.process_file.assert_not_awaited()
    fetch.assert_not_awaited()


@pytest.mark.asyncio
async def test_synchroniser_lit_le_profil_une_fois_et_le_transmet():
    src = MagicMock(type="local", chemin_base="/x")
    vus = []

    async def traiter(service, src, partage, secret, entree, taille_max, catalogue_seul=False):
        vus.append(catalogue_seul)
        return False

    distants = {"/a.pdf": {"chemin": "/x/a.pdf", "taille": 1, "mtime": 1}}
    with patch.object(sync_service, "_lister_local", AsyncMock(return_value=distants)), \
         patch.object(sync_service, "_lister_index", AsyncMock(return_value={})), \
         patch.object(sync_service, "_appliquer_deplacements", AsyncMock(return_value=0)), \
         patch.object(sync_service, "_marquer_absents", AsyncMock(return_value=0)), \
         patch.object(sync_service, "_reactiver", AsyncMock(return_value=0)), \
         patch.object(sync_service, "_profil_partage", AsyncMock(return_value="catalogue")) as profil, \
         patch.object(sync_service, "_traiter_fichier", side_effect=traiter), \
         patch("services.extraction_factory.creer_service_extraction", return_value=object()):
        await sync_service.synchroniser(src, None, "/", None)
    assert vus == [True] and profil.await_count == 1


# ─── Changer de profil : rien n'est retraité ; les rattrapages s'en tiennent au profil ─────────────────

@pytest.mark.asyncio
async def test_changer_de_profil_ne_retraite_rien_et_les_rattrapages_le_respectent(db_session):
    from services.documents_maintenance import a_reenrichir as _a_reenrichir, a_vectoriser as _a_vectoriser
    src = await _nas(db_session, {"music": "complet", "homes": "complet"})
    docs = {}
    for nom, partage in (("chanson.mp3", "music"), ("facture.pdf", "homes"), ("paroles.txt", "music")):
        d = Document(chemin=f"smb://{HOTE}/{partage}/{nom}", nom=nom, extension=nom.rsplit(".", 1)[1],
                     hash_sha256=uuid.uuid4().hex * 2, texte_extrait="texte fictif", statut="extracted")
        db_session.add(d)
        docs[nom] = d
    await db_session.flush()
    # Une fiche IA déjà faite sur un morceau : elle reste, quel que soit le profil.
    db_session.add(MetadonneeIA(document_id=docs["paroles.txt"].id, categorie="musique", tags=[]))
    await db_session.flush()

    async def a_reprendre(sel):
        return {d.nom for d in (await db_session.execute(sel)).scalars().all()}

    assert await a_reprendre(_a_reenrichir()) == {"chanson.mp3", "facture.pdf"}

    sp = await regler_partage(db_session, src, "music", profil="sans_ia")
    await db_session.commit()
    assert sp.profil == "sans_ia"
    assert (await db_session.execute(select(Job))).scalars().all() == [], "aucun retraitement mis en file"
    categories = (await db_session.execute(select(MetadonneeIA.categorie))).scalars().all()
    assert categories == ["musique"], "la fiche IA déjà faite reste"
    assert await a_reprendre(_a_reenrichir()) == {"facture.pdf"}, "« Relancer l'IA » et la nuit l'écartent"
    assert await a_reprendre(_a_vectoriser()) == {"facture.pdf"}

    await regler_partage(db_session, src, "music", profil="complet")
    assert await a_reprendre(_a_reenrichir()) == {"chanson.mp3", "facture.pdf"}, "revenir en arrière rend l'IA"


@pytest.mark.asyncio
async def test_un_profil_inconnu_est_refuse(db_session):
    src = await _nas(db_session, {})
    with pytest.raises(ReglageRefuse):
        await regler_partage(db_session, src, "music", profil="tout")


def test_le_tableau_expose_le_profil():
    lignes = sources_partages.assembler([{"partage": "music", "suivi": True, "profil": "sans_ia"}],
                                        ["music"], {}, {}, {})
    assert lignes[0]["profil"] == "sans_ia"
