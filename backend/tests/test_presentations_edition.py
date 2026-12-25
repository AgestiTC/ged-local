"""
Tests — édition d'une présentation depuis la visionneuse (Présentations, option « réordonner, éditer »)
=======================================================================================================
  - `presentation_service.normaliser_slides` : même nettoyage pour l'IA et la saisie ;
  - `PUT /api/presentations/{id}` : remplace les diapos (ordre, textes, suppressions, ajouts), le titre
    et le thème quand ils sont donnés ; 400 / 404 / 422 sur les mauvaises entrées ; le PPTX suit.

Données fictives, aucune IA appelée.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.presentation import Presentation
from services import presentation_service

SLIDES = [
    {"titre": "Contexte", "points": ["Un", "Deux"]},
    {"titre": "Chiffres", "points": ["Trois"]},
    {"titre": "Conclusion", "points": []},
]


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def presentation(db_session) -> Presentation:
    p = Presentation(titre="Bilan fictif", theme="Essai", slides=[dict(s) for s in SLIDES], document_ids=[])
    db_session.add(p)
    await db_session.commit()
    await db_session.refresh(p)
    return p


class TestNormaliserSlides:
    def test_nettoie_titres_et_points(self):
        res = presentation_service.normaliser_slides([
            {"titre": "  Vue d'ensemble ", "points": ["  a ", "", "   ", "b"]},
            {"titre": "", "points": []},
            "pas un objet",
            {"points": [3]},
        ])
        assert res == [
            {"titre": "Vue d'ensemble", "points": ["a", "b"], "document_id": None},
            {"titre": "Diapositive 2", "points": [], "document_id": None},
            {"titre": "Diapositive 3", "points": ["3"], "document_id": None},
        ]

    def test_liste_vide(self):
        assert presentation_service.normaliser_slides([]) == []


@pytest.mark.asyncio
class TestRouteModifier:
    async def test_reordonne_supprime_et_retouche(self, client, db_session, presentation):
        corps = {"slides": [
            {"titre": "Conclusion", "points": ["Fin "]},
            {"titre": " Contexte revu", "points": ["Un", "", "Deux"]},
        ]}
        r = await client.put(f"/api/presentations/{presentation.id}", json=corps)
        assert r.status_code == 200, r.text
        assert r.json()["slides"] == [
            {"titre": "Conclusion", "points": ["Fin"], "document_id": None},
            {"titre": "Contexte revu", "points": ["Un", "Deux"], "document_id": None},
        ]
        assert r.json()["titre"] == "Bilan fictif"          # non fourni : inchangé
        assert r.json()["theme"] == "Essai"
        await db_session.refresh(presentation)
        assert [s["titre"] for s in presentation.slides] == ["Conclusion", "Contexte revu"]

    async def test_titre_et_theme(self, client, presentation):
        corps = {"titre": "  Nouveau titre ", "theme": "  ", "slides": [{"titre": "", "points": []}]}
        r = await client.put(f"/api/presentations/{presentation.id}", json=corps)
        assert r.status_code == 200, r.text
        assert r.json()["titre"] == "Nouveau titre"
        assert r.json()["theme"] is None                    # thème vidé explicitement
        assert r.json()["slides"] == [{"titre": "Diapositive 1", "points": [], "document_id": None}]

    async def test_titre_blanc_garde_l_ancien(self, client, presentation):
        r = await client.put(f"/api/presentations/{presentation.id}", json={"titre": "   ", "slides": SLIDES})
        assert r.status_code == 200
        assert r.json()["titre"] == "Bilan fictif"

    async def test_sans_diapo_refuse(self, client, presentation):
        r = await client.put(f"/api/presentations/{presentation.id}", json={"slides": []})
        assert r.status_code == 422

    async def test_id_invalide_et_inconnu(self, client):
        assert (await client.put("/api/presentations/pas-un-id", json={"slides": SLIDES})).status_code == 400
        r = await client.put("/api/presentations/00000000-0000-0000-0000-000000000001", json={"slides": SLIDES})
        assert r.status_code == 404

    async def test_le_pptx_suit(self, client, presentation):
        await client.put(f"/api/presentations/{presentation.id}", json={"slides": [{"titre": "Seule", "points": ["x"]}]})
        r = await client.get(f"/api/presentations/{presentation.id}/pptx")
        assert r.status_code == 200
        from io import BytesIO
        from pptx import Presentation as Pptx
        prs = Pptx(BytesIO(r.content))
        titres = [s.shapes.title.text for s in prs.slides]
        assert titres == ["Bilan fictif", "Seule"]
