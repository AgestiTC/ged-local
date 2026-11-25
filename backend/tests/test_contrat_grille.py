"""
Contrat nounou — jours, horaires et heures DÉDUITS de la grille de la fiche (25/11/2026)
======================================================================================
Les heures par semaine fondent la mensualisation : recopiées de tête, une erreur se propage au
salaire de toute l'année. Pré-remplies à la création, reprises à la demande sur un contrat
existant (refusé s'il est signé ou si la fiche n'a pas de grille). Personnes FICTIVES.
"""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from services.emploi_domicile import horaires

QUATRE_JOURS = {j: [{"debut": "08:30", "fin": "17:30"}] for j in ("lundi", "mardi", "mercredi", "jeudi")}
IRREGULIERE = {
    "lundi": [{"debut": "08:30", "fin": "12:00"}, {"debut": "14:00", "fin": "18:00"}],
    "mardi": [{"debut": "08:30", "fin": "18:00"}],
}


class TestChampsContrat:
    def test_semaine_reguliere(self):
        assert horaires.champs_contrat(QUATRE_JOURS) == {
            "jours": "du lundi au jeudi", "jours_semaine": "4", "heures_semaine": "36",
            "heures_jour": "9", "horaires": "8h30 – 17h30"}

    def test_semaine_irreguliere_detaillee_par_jour_sans_heures_par_jour(self):
        c = horaires.champs_contrat(IRREGULIERE)
        assert c["jours"] == "lundi et mardi" and c["heures_semaine"] == "17"
        assert "heures_jour" not in c
        assert c["horaires"] == "lundi : 8h30 – 12h, 14h – 18h ; mardi : 8h30 – 18h"

    def test_demi_heure_avec_virgule(self):
        c = horaires.champs_contrat({"lundi": [{"debut": "08:00", "fin": "15:30"}]})
        assert c["heures_semaine"] == "7,5" and c["jours"] == "lundi"

    def test_jours_non_consecutifs(self):
        c = horaires.champs_contrat({j: [{"debut": "09:00", "fin": "17:00"}] for j in ("lundi", "mardi", "jeudi")})
        assert c["jours"] == "lundi, mardi et jeudi"

    def test_sans_grille_rien(self):
        assert horaires.champs_contrat(None) == {} and horaires.champs_contrat({}) == {}


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def _fiche(c, grille=None) -> str:
    await c.post("/api/dossiers", json={"titre": "Devenir parent"})
    await c.patch("/api/dossiers/devenir-parent", json={"modules": {"emploi-domicile": {"profil": "assmat"}}})
    corps = {"nom": "Fictive"} | ({"horaires": grille} if grille else {})
    return (await c.post("/api/emploi-domicile/devenir-parent/intervenants", json=corps)).json()["id"]


class TestRoutes:
    @pytest.mark.asyncio
    async def test_contrat_pre_rempli_depuis_la_grille(self, client):
        async with client as c:
            iid = await _fiche(c, QUATRE_JOURS)
            ct = (await c.post(f"/api/emploi-domicile/intervenants/{iid}/contrats", json={"champs": {}})).json()
        assert ct["champs"]["heures_semaine"] == "36" and ct["champs"]["jours"] == "du lundi au jeudi"

    @pytest.mark.asyncio
    async def test_l_ecran_prime_sur_la_grille(self, client):
        async with client as c:
            iid = await _fiche(c, QUATRE_JOURS)
            ct = (await c.post(f"/api/emploi-domicile/intervenants/{iid}/contrats",
                               json={"champs": {"heures_semaine": "30"}})).json()
        assert ct["champs"]["heures_semaine"] == "30"

    @pytest.mark.asyncio
    async def test_reprise_sur_un_contrat_existant(self, client):
        async with client as c:
            iid = await _fiche(c)
            cid = (await c.post(f"/api/emploi-domicile/intervenants/{iid}/contrats",
                                json={"champs": {"heures_jour": "9", "taux_horaire": "4,20"}})).json()["id"]
            await c.patch(f"/api/emploi-domicile/intervenants/{iid}", json={"horaires": IRREGULIERE})
            r = (await c.post(f"/api/emploi-domicile/contrats/{cid}/depuis-grille")).json()
        assert r["repris"]["heures_semaine"] == "17"
        assert r["champs"]["heures_semaine"] == "17"
        assert r["champs"]["heures_jour"] is None, "une ancienne durée par jour ne survit pas à une grille irrégulière"
        assert r["champs"]["taux_horaire"] == "4,20", "le reste du contrat ne bouge pas"

    @pytest.mark.asyncio
    async def test_sans_grille_refus(self, client):
        async with client as c:
            iid = await _fiche(c)
            cid = (await c.post(f"/api/emploi-domicile/intervenants/{iid}/contrats", json={"champs": {}})).json()["id"]
            r = await c.post(f"/api/emploi-domicile/contrats/{cid}/depuis-grille")
        assert r.status_code == 409 and "pas de grille" in r.json()["detail"]

    @pytest.mark.asyncio
    async def test_contrat_signe_refus(self, client):
        async with client as c:
            iid = await _fiche(c, QUATRE_JOURS)
            cid = (await c.post(f"/api/emploi-domicile/intervenants/{iid}/contrats", json={"champs": {}})).json()["id"]
            await c.patch(f"/api/emploi-domicile/contrats/{cid}", json={"statut": "signe"})
            r = await c.post(f"/api/emploi-domicile/contrats/{cid}/depuis-grille")
        assert r.status_code == 409 and "avenant" in r.json()["detail"]
