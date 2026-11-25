"""
Tests — sections et sous-dossiers des dossiers thématiques (25/11/2026)
=======================================================================
Plan `docs/plan-dossiers-import-sous-dossier-geco.md` :
- étape 1 : import vers un sous-dossier de destination (`destination`) ;
- étape 5 : déplacer TOUTE une section (`groupe`) vers un autre dossier de la même famille ;
- contrôle de famille ajouté au déplacement d'une ressource ;
- étape 7 : renommer un dossier ne change pas son slug.
Données 100 % fictives.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def _famille(c):
    """Un parent avec un sous-dossier « langue-des-signes », et un dossier étranger."""
    parent = (await c.post("/api/dossiers", json={"titre": "Tranche fictive"})).json()
    enfant = (await c.post("/api/dossiers", json={"titre": "langue-des-signes", "parent": parent["slug"]})).json()
    etranger = (await c.post("/api/dossiers", json={"titre": "Autre sujet fictif"})).json()
    return parent, enfant, etranger


async def _ressource(c, slug, titre, groupe=None, url=None, active=True):
    corps = {"titre": titre, "groupe": groupe, "url": url, "active": active}
    r = await c.post(f"/api/dossiers/{slug}/ressources", json=corps)
    assert r.status_code == 201, r.text
    return r.json()


async def _titres(c, slug):
    return [r["titre"] for r in (await c.get(f"/api/dossiers/{slug}")).json()["ressources"]]


# ─── Étape 5 : déplacer une section ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_section_deplacee_entiere_ordre_et_nom_conserves(client):
    async with client as c:
        parent, enfant, _ = await _famille(c)
        await _ressource(c, enfant["slug"], "Déjà là")
        for i in range(1, 4):
            await _ressource(c, parent["slug"], f"Sourd {i}", groupe="Enfant sourd")
        await _ressource(c, parent["slug"], "Sourd archivé", groupe="Enfant sourd", active=False)
        await _ressource(c, parent["slug"], "Autre", groupe="Côté grand public")

        resp = await c.post(f"/api/dossiers/{parent['slug']}/groupes/deplacer",
                            json={"groupe": "Enfant sourd", "dossier": enfant["slug"]})
        assert resp.status_code == 200, resp.text
        assert resp.json()["deplacees"] == 4
        assert resp.json()["destination"]["slug"] == enfant["slug"]

        assert await _titres(c, parent["slug"]) == ["Autre"]
        det = (await c.get(f"/api/dossiers/{enfant['slug']}")).json()
        assert [r["titre"] for r in det["ressources"]] == ["Déjà là", "Sourd 1", "Sourd 2", "Sourd 3", "Sourd archivé"]
        assert "Enfant sourd" in det["groupes"]   # la section réapparaît telle quelle


@pytest.mark.asyncio
async def test_section_sans_groupe(client):
    async with client as c:
        parent, enfant, _ = await _famille(c)
        await _ressource(c, parent["slug"], "Orpheline")
        await _ressource(c, parent["slug"], "Rangée", groupe="Section A")
        resp = await c.post(f"/api/dossiers/{parent['slug']}/groupes/deplacer",
                            json={"groupe": "Sans groupe", "dossier": enfant["slug"]})
        assert resp.status_code == 200 and resp.json()["deplacees"] == 1
        assert await _titres(c, enfant["slug"]) == ["Orpheline"]


@pytest.mark.asyncio
async def test_section_vers_le_parent(client):
    async with client as c:
        parent, enfant, _ = await _famille(c)
        await _ressource(c, enfant["slug"], "Remonte", groupe="G")
        resp = await c.post(f"/api/dossiers/{enfant['slug']}/groupes/deplacer",
                            json={"groupe": "G", "dossier": parent["slug"]})
        assert resp.status_code == 200
        assert await _titres(c, parent["slug"]) == ["Remonte"]


@pytest.mark.asyncio
async def test_section_refusee_hors_famille_ou_vers_soi(client):
    async with client as c:
        parent, _, etranger = await _famille(c)
        await _ressource(c, parent["slug"], "Reste", groupe="G")
        hors = await c.post(f"/api/dossiers/{parent['slug']}/groupes/deplacer",
                            json={"groupe": "G", "dossier": etranger["slug"]})
        soi = await c.post(f"/api/dossiers/{parent['slug']}/groupes/deplacer",
                           json={"groupe": "G", "dossier": parent["slug"]})
        assert hors.status_code == 422 and soi.status_code == 422
        assert await _titres(c, parent["slug"]) == ["Reste"]


@pytest.mark.asyncio
async def test_section_inconnue_404(client):
    async with client as c:
        parent, enfant, _ = await _famille(c)
        resp = await c.post(f"/api/dossiers/{parent['slug']}/groupes/deplacer",
                            json={"groupe": "N'existe pas", "dossier": enfant["slug"]})
        assert resp.status_code == 404


# ─── Déplacement d'une ressource : même famille seulement ────────────────────

@pytest.mark.asyncio
async def test_ressource_hors_famille_refusee(client):
    async with client as c:
        parent, enfant, etranger = await _famille(c)
        r = await _ressource(c, parent["slug"], "Une")
        assert (await c.post(f"/api/dossiers/ressources/{r['id']}/deplacer",
                             json={"dossier": etranger["slug"]})).status_code == 422
        ok = await c.post(f"/api/dossiers/ressources/{r['id']}/deplacer", json={"dossier": enfant["slug"]})
        assert ok.status_code == 200 and ok.json()["dossier_id"] == enfant["id"]


# ─── Étape 1 : import vers un sous-dossier ───────────────────────────────────

@pytest.mark.asyncio
async def test_import_vers_sous_dossier_et_completion_du_parent(client):
    async with client as c:
        parent, enfant, _ = await _famille(c)
        await _ressource(c, parent["slug"], "Sans lien")             # à compléter, reste dans le parent
        await _ressource(c, enfant["slug"], "Déjà rangée", url="https://exemple.invalid/a")
        resp = await c.post(f"/api/dossiers/{parent['slug']}/ressources/import", json={
            "destination": enfant["slug"],
            "ressources": [
                {"titre": "Nouvelle", "url": "https://exemple.invalid/n"},
                {"titre": "Sans lien", "url": "https://exemple.invalid/s"},
                {"titre": "Doublon", "url": "https://exemple.invalid/a"},
            ],
        })
        assert resp.status_code == 201, resp.text
        corps = resp.json()
        assert (corps["ajoutees"], corps["completees"], corps["ignorees"]) == (1, 1, 1)
        assert corps["destination"]["slug"] == enfant["slug"]

        assert await _titres(c, enfant["slug"]) == ["Déjà rangée", "Nouvelle"]
        res_parent = (await c.get(f"/api/dossiers/{parent['slug']}")).json()["ressources"]
        assert [(r["titre"], r["url"]) for r in res_parent] == [("Sans lien", "https://exemple.invalid/s")]


@pytest.mark.asyncio
async def test_import_sans_destination_inchange(client):
    async with client as c:
        parent, _, _ = await _famille(c)
        resp = await c.post(f"/api/dossiers/{parent['slug']}/ressources/import",
                            json={"ressources": [{"titre": "Ici"}]})
        assert resp.status_code == 201 and "destination" not in resp.json()
        assert await _titres(c, parent["slug"]) == ["Ici"]


@pytest.mark.asyncio
async def test_import_destination_hors_famille_422(client):
    async with client as c:
        parent, _, etranger = await _famille(c)
        resp = await c.post(f"/api/dossiers/{parent['slug']}/ressources/import",
                            json={"destination": etranger["slug"], "ressources": [{"titre": "X"}]})
        assert resp.status_code == 422
        assert await _titres(c, etranger["slug"]) == []


# ─── Étape 7 : renommer garde le slug ────────────────────────────────────────

@pytest.mark.asyncio
async def test_renommer_garde_le_slug(client):
    async with client as c:
        _, enfant, _ = await _famille(c)
        resp = await c.patch(f"/api/dossiers/{enfant['slug']}", json={"titre": "Langue des signes"})
        assert resp.status_code == 200
        assert (resp.json()["titre"], resp.json()["slug"]) == ("Langue des signes", enfant["slug"])
        assert (await c.patch(f"/api/dossiers/{enfant['slug']}", json={"titre": ""})).status_code == 422
