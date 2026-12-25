"""
Tests — illustrations des diapos (Présentations, option « images dans les diapos », 25/12/2026)
===============================================================================================
  - `normaliser_slides(…, documents=…)` : « source » (numéro, IA) ou `document_id` (éditeur) → document
    de la présentation, jamais un document étranger ;
  - `rendre_illustration` : 1re page d'un PDF ou photo → PNG ; autre format → ValueError ;
  - `GET /presentations/{id}` liste les documents sources avec « illustrable » ;
  - `GET /presentations/{id}/illustrations/{doc}` : PNG mis en cache, 404 hors présentation, 415 si format ;
  - le PPTX porte l'image sur la diapo illustrée seulement.

Fichiers fabriqués dans tmp_path, aucune IA appelée.
"""

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.document import Document
from models.presentation import Presentation
from services import presentation_service


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


@pytest.fixture
def fichiers(tmp_path):
    """Un PDF d'une page, une photo PNG 300×150, un « docx » (texte) : trois formats, deux illustrables."""
    import fitz
    from PIL import Image
    pdf = tmp_path / "bilan.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "Bilan fictif")
        doc.save(str(pdf))
    photo = tmp_path / "photo.png"
    Image.new("RGB", (300, 150), (200, 30, 30)).save(photo)
    docx = tmp_path / "note.docx"
    docx.write_text("pas un vrai docx", encoding="utf-8")
    return {"pdf": pdf, "png": photo, "docx": docx}


@pytest.fixture
def cache_tmp(tmp_path, monkeypatch):
    dossier = tmp_path / "cache"
    monkeypatch.setattr(presentation_service, "chemin_illustration",
                        lambda pid, did: dossier / str(pid) / f"{did}.png")
    return dossier


@pytest_asyncio.fixture
async def jeu(db_session, fichiers, cache_tmp):
    docs = {}
    for cle, chemin in fichiers.items():
        d = Document(nom=chemin.name, chemin=str(chemin), extension=chemin.suffix.lstrip("."),
                     hash_sha256=uuid.uuid4().hex, statut="enriched", taille_octets=1)
        db_session.add(d)
        docs[cle] = d
    etranger = Document(nom="ailleurs.pdf", chemin=str(fichiers["pdf"]), extension="pdf",
                        hash_sha256=uuid.uuid4().hex, statut="enriched", taille_octets=1)
    db_session.add(etranger)
    await db_session.flush()
    ids = {k: str(d.id) for k, d in docs.items()}
    p = Presentation(titre="Bilan fictif", slides=[
        {"titre": "Contexte", "points": ["Un"], "document_id": ids["pdf"]},
        {"titre": "Sans image", "points": ["Deux"], "document_id": None},
    ], document_ids=[ids["pdf"], ids["png"], ids["docx"]])
    db_session.add(p)
    await db_session.commit()
    await db_session.refresh(p)
    return {"p": p, "ids": ids, "etranger": str(etranger.id)}


class TestNormalisation:
    DOCS = ["d1", "d2", "d3"]

    def test_source_numerotee_de_l_ia(self):
        res = presentation_service.normaliser_slides([
            {"titre": "A", "points": [], "source": 2},
            {"titre": "B", "points": [], "source": "3"},
            {"titre": "C", "points": [], "source": 7},
            {"titre": "D", "points": [], "source": None},
            {"titre": "E", "points": [], "source": "zéro"},
        ], documents=self.DOCS)
        assert [s["document_id"] for s in res] == ["d2", "d3", None, None, None]

    def test_document_id_explicite_borne_a_la_presentation(self):
        res = presentation_service.normaliser_slides([
            {"titre": "A", "points": [], "document_id": "d1"},
            {"titre": "B", "points": [], "document_id": "ailleurs"},
            {"titre": "C", "points": [], "document_id": "", "source": 1},
        ], documents=self.DOCS)
        assert [s["document_id"] for s in res] == ["d1", None, "d1"]

    def test_sans_liste_le_document_id_est_garde_tel_quel(self):
        res = presentation_service.normaliser_slides([{"titre": "A", "points": [], "document_id": "x", "source": 1}])
        assert res[0]["document_id"] == "x"

    def test_illustrable(self):
        assert presentation_service.illustrable("pdf") and presentation_service.illustrable(".JPG")
        assert not presentation_service.illustrable("docx") and not presentation_service.illustrable(None)


class TestRendu:
    def test_pdf_et_photo_donnent_un_png(self, fichiers):
        from io import BytesIO
        from PIL import Image
        png = presentation_service.rendre_illustration(str(fichiers["pdf"]), "pdf")
        assert png[:4] == b"\x89PNG"
        assert Image.open(BytesIO(png)).width <= presentation_service.ILLUSTRATION_LARGEUR_MAX
        png2 = presentation_service.rendre_illustration(str(fichiers["png"]), "png")
        assert Image.open(BytesIO(png2)).size == (300, 150)

    def test_autre_format_refuse(self, fichiers):
        with pytest.raises(ValueError):
            presentation_service.rendre_illustration(str(fichiers["docx"]), "docx")


@pytest.mark.asyncio
class TestRoutes:
    async def test_get_liste_les_documents_sources(self, client, jeu):
        r = await client.get(f"/api/presentations/{jeu['p'].id}")
        assert r.status_code == 200
        docs = r.json()["documents"]
        assert [d["nom"] for d in docs] == ["bilan.pdf", "photo.png", "note.docx"]
        assert [d["illustrable"] for d in docs] == [True, True, False]

    async def test_illustration_servie_puis_mise_en_cache(self, client, jeu, cache_tmp):
        url = f"/api/presentations/{jeu['p'].id}/illustrations/{jeu['ids']['pdf']}"
        r = await client.get(url)
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
        fichier = cache_tmp / str(jeu["p"].id) / f"{jeu['ids']['pdf']}.png"
        assert fichier.exists()
        fichier.write_bytes(b"\x89PNGcache")                      # le 2e appel lit le cache, ne rend plus
        assert (await client.get(url)).content == b"\x89PNGcache"

    async def test_refus_hors_presentation_et_format(self, client, jeu):
        base = f"/api/presentations/{jeu['p'].id}/illustrations"
        assert (await client.get(f"{base}/{jeu['etranger']}")).status_code == 404
        assert (await client.get(f"{base}/{jeu['ids']['docx']}")).status_code == 415

    async def test_put_ignore_un_document_etranger(self, client, jeu):
        corps = {"slides": [
            {"titre": "A", "points": [], "document_id": jeu["ids"]["png"]},
            {"titre": "B", "points": [], "document_id": jeu["etranger"]},
        ]}
        r = await client.put(f"/api/presentations/{jeu['p'].id}", json=corps)
        assert r.status_code == 200, r.text
        assert [s["document_id"] for s in r.json()["slides"]] == [jeu["ids"]["png"], None]
        assert len(r.json()["documents"]) == 3

    async def test_pptx_porte_l_image_sur_la_diapo_illustree(self, client, jeu):
        from io import BytesIO
        from pptx import Presentation as Pptx
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        r = await client.get(f"/api/presentations/{jeu['p'].id}/pptx")
        assert r.status_code == 200
        prs = Pptx(BytesIO(r.content))
        images = [any(sh.shape_type == MSO_SHAPE_TYPE.PICTURE for sh in s.shapes) for s in prs.slides]
        assert images == [False, True, False]                     # titre, Contexte (PDF), Sans image
