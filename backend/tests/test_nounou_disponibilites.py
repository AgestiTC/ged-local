"""
Fiche nounou — disponibilités structurées (25/11/2026, demandé le 13/09)
========================================================================
Places en trois états (+ « non renseigné » qui ne se lit jamais « non »), grille d'horaires à
plusieurs plages par jour, vacances scolaires. Le texte libre reste pour les exceptions.
Personnes FICTIVES.
"""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from services.emploi_domicile import horaires

SEMAINE = {
    "lundi": [{"debut": "14:00", "fin": "18:00"}, {"debut": "08:30", "fin": "12:00"}],
    "mardi": [{"debut": "08:30", "fin": "18:00"}],
    "mercredi": [],
}


class TestGrille:
    def test_plusieurs_plages_triees_jour_vide_omis(self):
        g = horaires.normaliser(SEMAINE)
        assert list(g) == ["lundi", "mardi"]
        assert g["lundi"] == [{"debut": "08:30", "fin": "12:00"}, {"debut": "14:00", "fin": "18:00"}]

    def test_heures_par_semaine(self):
        assert horaires.heures_par_semaine(horaires.normaliser(SEMAINE)) == 7.5 + 9.5
        assert horaires.heures_par_semaine(None) is None

    @pytest.mark.parametrize("grille, motif", [
        ({"lundi": [{"debut": "12:00", "fin": "09:00"}]}, "finit avant"),
        ({"lundi": [{"debut": "08:00", "fin": "12:00"}, {"debut": "11:00", "fin": "15:00"}]}, "chevauchent"),
        ({"lundi": [{"debut": "8h", "fin": "12:00"}]}, "Heure invalide"),
        ({"jeudy": []}, "Jour inconnu"),
        ({"lundi": [{"debut": f"0{h}:00", "fin": f"0{h}:30"} for h in range(5)]}, "plages au plus"),
    ])
    def test_ce_qui_ne_peut_pas_etre_vrai_est_refuse(self, grille, motif):
        with pytest.raises(ValueError, match=motif):
            horaires.normaliser(grille)

    def test_grille_vide_vaut_non_renseigne(self):
        assert horaires.normaliser({}) is None
        assert horaires.normaliser({"lundi": []}) is None

    def test_libelle_de_la_place(self):
        assert horaires.libelle_place("oui", None) == "Place disponible"
        assert horaires.libelle_place("a_partir_du", "2027-09-01") == "Disponible à partir du 01/09/2027"
        assert horaires.libelle_place("non", None) == "Pas de place sur les prochains mois"
        assert horaires.libelle_place(None, "2027-09-01") is None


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
async def dossier(client):
    from main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        await c.post("/api/dossiers", json={"titre": "Devenir parent"})
        await c.patch("/api/dossiers/devenir-parent",
                      json={"modules": {"emploi-domicile": {"profil": "assmat"}}})
    return "devenir-parent"


class TestRoutes:
    @pytest.mark.asyncio
    async def test_non_renseigne_par_defaut(self, client, dossier):
        async with client as c:
            r = (await c.post(f"/api/emploi-domicile/{dossier}/intervenants", json={"nom": "Fictive"})).json()
        assert r["place_dispo"] is None and r["vacances_scolaires"] is None
        assert r["horaires"] is None and r["heures_semaine"] is None and r["place_libelle"] is None

    @pytest.mark.asyncio
    async def test_saisie_et_remise_a_non_renseigne(self, client, dossier):
        async with client as c:
            iid = (await c.post(f"/api/emploi-domicile/{dossier}/intervenants", json={"nom": "Fictive"})).json()["id"]
            r = (await c.patch(f"/api/emploi-domicile/intervenants/{iid}", json={
                "place_dispo": "a_partir_du", "disponible_le": "2027-09-01",
                "vacances_scolaires": "non", "horaires": SEMAINE})).json()
            assert r["place_libelle"] == "Disponible à partir du 01/09/2027"
            assert r["heures_semaine"] == 17.0 and list(r["horaires"]) == ["lundi", "mardi"]
            assert r["vacances_scolaires"] == "non"
            # Revenir à « non renseigné » : NULL explicite, ce n'est pas « non ».
            r = (await c.patch(f"/api/emploi-domicile/intervenants/{iid}",
                               json={"vacances_scolaires": None, "horaires": {}})).json()
        assert r["vacances_scolaires"] is None and r["horaires"] is None

    @pytest.mark.asyncio
    async def test_grille_impossible_refusee_en_clair(self, client, dossier):
        async with client as c:
            iid = (await c.post(f"/api/emploi-domicile/{dossier}/intervenants", json={"nom": "Fictive"})).json()["id"]
            r = await c.patch(f"/api/emploi-domicile/intervenants/{iid}",
                              json={"horaires": {"lundi": [{"debut": "12:00", "fin": "09:00"}]}})
        assert r.status_code == 422 and "finit avant" in r.json()["detail"]

    @pytest.mark.asyncio
    async def test_etat_inconnu_refuse(self, client, dossier):
        async with client as c:
            r = await c.post(f"/api/emploi-domicile/{dossier}/intervenants",
                             json={"nom": "Fictive", "place_dispo": "peut-etre"})
        assert r.status_code == 422

    @pytest.mark.asyncio
    async def test_la_comparaison_garde_le_vide_comme_vide(self, client, dossier):
        async with client as c:
            a = (await c.post(f"/api/emploi-domicile/{dossier}/intervenants", json={
                "nom": "Alpha", "place_dispo": "oui", "vacances_scolaires": "oui", "horaires": SEMAINE})).json()["id"]
            b = (await c.post(f"/api/emploi-domicile/{dossier}/intervenants", json={"nom": "Beta"})).json()["id"]
            comp = (await c.get(f"/api/emploi-domicile/{dossier}/comparaison", params={"ids": f"{a},{b}"})).json()
        reperes = {r["cle"]: r for r in comp["reperes"]}
        assert reperes["place_dispo"]["valeurs"] == ["Place disponible", None]
        assert reperes["vacances_scolaires"]["valeurs"] == ["Travaille", None]
        assert reperes["heures_semaine"]["valeurs"] == [17.0, None]
        assert "pas encore demandé" in reperes["place_dispo"]["note"]
