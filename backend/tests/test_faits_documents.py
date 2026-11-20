"""
Faits extraits par document, gardés en base (plan prompts + RAG, étape B6). Documents FICTIFS.

Acceptation du plan : le mode Question ne rappelle pas le LLM pour un document déjà lu, même après
redémarrage. Plus : un texte ou un prompt changé fait relire, un échec n'est jamais gardé, et la
mémoire des faits ne casse jamais une question.
"""
import json
import uuid
from datetime import date
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from models.fait_document import FaitDocument
from services import qa_service

DOC = "22222222-2222-2222-2222-222222222222"
REPONSE_IA = json.dumps({"est_paie": True, "employeur": "SOCIETE FICTIVE", "salarie": "Jean Exemple",
                         "periode_debut": "2024-01", "periode_fin": "2024-01"})


def _cand(texte="Bulletin de salaire fictif — janvier 2024", did=DOC):
    return {"id": did, "nom": "paie-fictive.pdf", "extension": "pdf", "texte": texte,
            "categorie": "Paie", "score": 1.0, "pertinence": 100}


@pytest.fixture
def base(test_engine):
    fabrique = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    with patch("database.AsyncSessionLocal", fabrique):
        yield fabrique


@pytest.fixture
def ia():
    with patch("services.qa_service.OllamaService") as cls:
        cls.return_value.generate = AsyncMock(return_value=REPONSE_IA)
        yield cls.return_value.generate


async def _lignes(fabrique) -> list[FaitDocument]:
    async with fabrique() as db:
        return list((await db.execute(select(FaitDocument))).scalars())


class TestFaitsGardes:
    @pytest.mark.asyncio
    async def test_un_document_deja_lu_n_appelle_plus_l_ia(self, base, ia):
        premier = await qa_service.extraire_un(_cand(), "llama3.1")
        second = await qa_service.extraire_un(_cand(), "llama3.1")
        assert ia.await_count == 1
        assert second == premier
        assert second["employeur"] == "SOCIETE FICTIVE"
        assert second["periode"] == (date(2024, 1, 1), date(2024, 1, 31))
        assert second["id"] == DOC and second["nom"] == "paie-fictive.pdf"

    @pytest.mark.asyncio
    async def test_la_ligne_porte_les_empreintes_le_modele_et_la_version(self, base, ia):
        await qa_service.extraire_un(_cand(), "llama3.1")
        [ligne] = await _lignes(base)
        assert ligne.document_id == uuid.UUID(DOC) and ligne.extraction == "qa.extraire"
        assert ligne.modele == "llama3.1" and ligne.version_prompt == 0
        assert ligne.faits["periode"] == ["2024-01-01", "2024-01-31"]
        assert len(ligne.empreinte_texte) == 64 and len(ligne.empreinte_prompt) == 64

    @pytest.mark.asyncio
    async def test_un_texte_change_fait_relire_et_remplace(self, base, ia):
        await qa_service.extraire_un(_cand(), "llama3.1")
        await qa_service.extraire_un(_cand(texte="Texte fictif ré-extrait (OCR relancé)"), "llama3.1")
        assert ia.await_count == 2
        assert len(await _lignes(base)) == 1
        await qa_service.extraire_un(_cand(texte="Texte fictif ré-extrait (OCR relancé)"), "llama3.1")
        assert ia.await_count == 2

    @pytest.mark.asyncio
    async def test_un_prompt_change_fait_relire(self, base, ia):
        await qa_service.extraire_un(_cand(), "llama3.1")
        origine = qa_service.prompts.texte("qa.extraire")
        with patch.object(qa_service.prompts, "texte", lambda cle: origine + "\nConsigne fictive ajoutée."):
            await qa_service.extraire_un(_cand(), "llama3.1")
        assert ia.await_count == 2

    @pytest.mark.asyncio
    async def test_un_echec_n_est_jamais_garde(self, base):
        with patch("services.qa_service.OllamaService") as cls:
            cls.return_value.generate = AsyncMock(side_effect=RuntimeError("panne fictive"))
            fait = await qa_service.extraire_un(_cand(), "llama3.1")
        assert fait["est_paie"] is False and fait["id"] == DOC
        assert await _lignes(base) == []

    @pytest.mark.asyncio
    async def test_texte_vide_ni_ia_ni_base(self, base, ia):
        fait = await qa_service.extraire_un(_cand(texte="   "), "llama3.1")
        assert fait["est_paie"] is False and fait["nom"] == "paie-fictive.pdf"
        assert ia.await_count == 0 and await _lignes(base) == []

    @pytest.mark.asyncio
    async def test_base_indisponible_la_question_repond_quand_meme(self, ia):
        def casse():
            raise RuntimeError("base fictive indisponible")
        with patch("database.AsyncSessionLocal", casse):
            fait = await qa_service.extraire_un(_cand(), "llama3.1")
        assert fait["employeur"] == "SOCIETE FICTIVE" and ia.await_count == 1

    @pytest.mark.asyncio
    async def test_identifiant_non_uuid_pas_garde(self, base, ia):
        await qa_service.extraire_un(_cand(did="doc-1"), "llama3.1")
        await qa_service.extraire_un(_cand(did="doc-1"), "llama3.1")
        assert ia.await_count == 2 and await _lignes(base) == []


class TestConversions:
    def test_aller_retour_de_la_periode(self):
        fait = {"est_paie": True, "employeur": "E", "salarie": None, "periode": (date(2023, 2, 1), date(2023, 3, 31))}
        assert qa_service.faits_depuis_json(qa_service.faits_vers_json(fait)) == fait

    def test_periode_illisible_ignoree(self):
        assert qa_service.faits_depuis_json({"est_paie": True, "periode": ["n'importe quoi"]})["periode"] is None

    def test_empreinte_sans_ambiguite(self):
        assert qa_service.empreinte("ab", "c") != qa_service.empreinte("a", "bc")


class TestNouvelleVersion:
    @pytest.mark.asyncio
    async def test_une_nouvelle_version_du_fichier_efface_ses_faits(self, db_session, tmp_path):
        from models.document import Document
        from services.extraction import ExtractionService

        doc = Document(chemin=str(tmp_path / "paie-fictive.pdf"), nom="paie-fictive.pdf", extension="pdf",
                       hash_sha256="a" * 64, texte_extrait=None)
        db_session.add(doc)
        await db_session.flush()
        db_session.add(FaitDocument(document_id=doc.id, extraction="qa.extraire", empreinte_texte="t",
                                    empreinte_prompt="p", faits={"est_paie": True}))
        await db_session.flush()
        fichier = tmp_path / "paie-fictive.pdf"
        fichier.write_bytes(b"contenu fictif v2")

        await ExtractionService(None, None, None)._update_version(doc, "b" * 64, fichier, db_session)

        assert (await db_session.execute(select(FaitDocument))).scalars().all() == []
