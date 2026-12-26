"""Veille par personne (plan-veille-thematique, étape 1) : abonnements, et « lu » propre à chacun."""
import uuid
from datetime import datetime, timezone

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.auth import Utilisateur
from models.dossier import DossierThematique
from models.flux_rss import FluxRss, VeilleItem


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield app, AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


def _en_tant_que(app, qui):
    from routers.dossiers_veille import personne_veille
    app.dependency_overrides[personne_veille] = lambda: qui


async def _personne(db, nom) -> Utilisateur:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role="utilisateur")
    db.add(u)
    await db.flush()
    return u


async def _veille(db, n=3, lus=()) -> tuple[DossierThematique, list[VeilleItem]]:
    d = DossierThematique(titre="Veille informatique", slug=f"veille-info-{uuid.uuid4().hex[:6]}")
    db.add(d)
    await db.flush()
    f = FluxRss(dossier_id=d.id, url="https://exemple.test/flux.xml", titre="Flux fictif")
    db.add(f)
    await db.flush()
    items = [VeilleItem(flux_id=f.id, dossier_id=d.id, guid=f"g{i}", titre=f"Article {i}", lu=(i in lus),
                        date_pub=datetime(2026, 12, 20 + i, tzinfo=timezone.utc)) for i in range(n)]
    db.add_all(items)
    await db.commit()
    return d, items


async def _lus(c, slug) -> dict:
    r = await c.get(f"/api/dossiers/{slug}/veille")
    assert r.status_code == 200, r.text
    return {it["titre"]: it["lu"] for it in r.json()["items"]}


async def test_lu_chez_l_une_pas_chez_l_autre(client, db_session):
    app, c = client
    thomas, mlb = await _personne(db_session, "Thomas"), await _personne(db_session, "MLB")
    d, items = await _veille(db_session)

    _en_tant_que(app, thomas)
    assert (await c.post(f"/api/dossiers/veille/{items[0].id}/lu", json={"lu": True})).status_code == 200
    assert (await _lus(c, d.slug))["Article 0"] is True
    assert (await c.get(f"/api/dossiers/{d.slug}/flux")).json()["non_lus"] == 2

    _en_tant_que(app, mlb)
    assert (await _lus(c, d.slug))["Article 0"] is False
    assert (await c.get(f"/api/dossiers/{d.slug}/flux")).json()["non_lus"] == 3
    # Filtre « à lire » : chacun le sien.
    r = await c.get(f"/api/dossiers/{d.slug}/veille", params={"non_lus": True})
    assert r.json()["nb"] == 3
    # La colonne commune n'a pas bougé.
    await db_session.refresh(items[0])
    assert items[0].lu is False


async def test_l_ancien_lu_commun_reste_lu_pour_tous(client, db_session):
    app, c = client
    thomas, mlb = await _personne(db_session, "Thomas"), await _personne(db_session, "MLB")
    d, _ = await _veille(db_session, lus=(1,))
    for qui in (thomas, mlb):
        _en_tant_que(app, qui)
        assert (await _lus(c, d.slug))["Article 1"] is True
    # MLB le remet « à lire » pour elle seule.
    item1 = next(i for i in (await c.get(f"/api/dossiers/{d.slug}/veille")).json()["items"] if i["titre"] == "Article 1")
    await c.post(f"/api/dossiers/veille/{item1['id']}/lu", json={"lu": False})
    assert (await _lus(c, d.slug))["Article 1"] is False
    _en_tant_que(app, thomas)
    assert (await _lus(c, d.slug))["Article 1"] is True


async def test_tout_marquer_lu_ne_vaut_que_pour_soi(client, db_session):
    app, c = client
    thomas, mlb = await _personne(db_session, "Thomas"), await _personne(db_session, "MLB")
    d, items = await _veille(db_session)
    _en_tant_que(app, thomas)
    await c.post(f"/api/dossiers/veille/{items[2].id}/lu", json={"lu": True})
    r = await c.post(f"/api/dossiers/{d.slug}/veille/lu-tout")
    assert r.json()["marques"] == 2
    assert all((await _lus(c, d.slug)).values())
    assert (await c.post(f"/api/dossiers/{d.slug}/veille/lu-tout")).json()["marques"] == 0
    _en_tant_que(app, mlb)
    assert not any((await _lus(c, d.slug)).values())


async def test_suivre_puis_ne_plus_suivre(client, db_session):
    app, c = client
    thomas, mlb = await _personne(db_session, "Thomas"), await _personne(db_session, "MLB")
    d, items = await _veille(db_session)
    _en_tant_que(app, thomas)
    assert (await c.get(f"/api/dossiers/{d.slug}/flux")).json()["abonne"] is False
    assert (await c.post(f"/api/dossiers/{d.slug}/veille/abonnement")).json() == {"abonne": True}
    assert (await c.post(f"/api/dossiers/{d.slug}/veille/abonnement")).status_code == 200   # idempotent
    assert (await c.get(f"/api/dossiers/{d.slug}/flux")).json()["abonne"] is True
    await c.post(f"/api/dossiers/veille/{items[0].id}/lu", json={"lu": True})
    ab = (await c.get("/api/dossiers/veille/abonnements")).json()["abonnements"]
    assert [(a["slug"], a["non_lus"]) for a in ab] == [(d.slug, 2)]

    _en_tant_que(app, mlb)   # personne n'est abonné d'office
    assert (await c.get("/api/dossiers/veille/abonnements")).json()["abonnements"] == []
    assert (await c.get(f"/api/dossiers/{d.slug}/flux")).json()["abonne"] is False

    _en_tant_que(app, thomas)
    assert (await c.delete(f"/api/dossiers/{d.slug}/veille/abonnement")).json() == {"abonne": False}
    assert (await c.get("/api/dossiers/veille/abonnements")).json()["abonnements"] == []
    assert (await _lus(c, d.slug))["Article 0"] is True   # ses lectures restent


async def test_sans_identite_le_lu_reste_commun_et_suivre_est_refuse(client, db_session):
    app, c = client
    d, items = await _veille(db_session)
    _en_tant_que(app, None)
    flux = (await c.get(f"/api/dossiers/{d.slug}/flux")).json()
    assert flux["abonne"] is None
    await c.post(f"/api/dossiers/veille/{items[0].id}/lu", json={"lu": True})
    await db_session.refresh(items[0])
    assert items[0].lu is True
    assert (await c.post(f"/api/dossiers/{d.slug}/veille/lu-tout")).json()["marques"] == 2
    r = await c.post(f"/api/dossiers/{d.slug}/veille/abonnement")
    assert r.status_code == 409
    assert "Connectez-vous" in r.json()["detail"]
    assert (await c.get("/api/dossiers/veille/abonnements")).status_code == 409


async def test_un_article_promu_ne_compte_plus(client, db_session):
    app, c = client
    thomas = await _personne(db_session, "Thomas")
    d, items = await _veille(db_session)
    _en_tant_que(app, thomas)
    assert (await c.post(f"/api/dossiers/veille/{items[0].id}/promouvoir", json={})).status_code == 201
    assert (await c.get(f"/api/dossiers/{d.slug}/flux")).json()["non_lus"] == 2


def test_la_veille_reste_fermee_aux_enfants():
    from services.acces import ferme_aux_enfants
    for route in ("/api/dossiers/veille/abonnements", "/api/dossiers/{ref}/veille/abonnement",
                  "/api/dossiers/veille/{item_id}/lu", "/api/dossiers/veille/moi", "/api/dossiers/veille/moi/lu-tout"):
        assert ferme_aux_enfants(route), route


# ─── « Ma veille » (étape 4) ───────────────────────────────────────────────────

async def test_ma_veille_seulement_mes_abonnements_et_filtre(client, db_session):
    app, c = client
    thomas = await _personne(db_session, "Thomas")
    info, _ = await _veille(db_session, n=2)
    eau, _ = await _veille(db_session, n=3)
    pas_suivie, _ = await _veille(db_session, n=4)
    _en_tant_que(app, thomas)
    for d in (info, eau):
        assert (await c.post(f"/api/dossiers/{d.slug}/veille/abonnement")).status_code == 200

    r = (await c.get("/api/dossiers/veille/moi")).json()
    assert r["nb"] == 5 and r["non_lus"] == 5
    assert {v["slug"] for v in r["veilles"]} == {info.slug, eau.slug}
    assert {it["veille_slug"] for it in r["items"]} == {info.slug, eau.slug}   # jamais la veille non suivie
    assert all(it["source"] == "Flux fictif" and it["veille_titre"] for it in r["items"])

    r = (await c.get("/api/dossiers/veille/moi", params={"veille": eau.slug})).json()
    assert r["nb"] == 3 and r["non_lus"] == 3 and len(r["veilles"]) == 2      # le filtre garde la liste complète
    assert (await c.get("/api/dossiers/veille/moi", params={"veille": pas_suivie.slug})).status_code == 404


async def test_ma_veille_le_compteur_suit_mes_lectures(client, db_session):
    app, c = client
    thomas, mlb = await _personne(db_session, "Thomas"), await _personne(db_session, "MLB")
    info, items = await _veille(db_session, n=2)
    eau, _ = await _veille(db_session, n=3)
    for qui in (thomas, mlb):
        _en_tant_que(app, qui)
        for d in (info, eau):
            await c.post(f"/api/dossiers/{d.slug}/veille/abonnement")

    _en_tant_que(app, thomas)
    await c.post(f"/api/dossiers/veille/{items[0].id}/lu", json={"lu": True})
    assert (await c.get("/api/dossiers/veille/moi")).json()["non_lus"] == 4
    r = (await c.get("/api/dossiers/veille/moi", params={"non_lus": True})).json()
    assert r["nb"] == 4
    # « Tout marquer lu » sur le filtre en cours : seulement cette veille, et seulement pour moi.
    assert (await c.post("/api/dossiers/veille/moi/lu-tout", params={"veille": eau.slug})).json() == {"marques": 3}
    assert (await c.get("/api/dossiers/veille/moi")).json()["non_lus"] == 1

    _en_tant_que(app, mlb)
    assert (await c.get("/api/dossiers/veille/moi")).json()["non_lus"] == 5


async def test_ma_veille_sans_identite_409(client):
    app, c = client
    _en_tant_que(app, None)
    assert (await c.get("/api/dossiers/veille/moi")).status_code == 409
    assert (await c.post("/api/dossiers/veille/moi/lu-tout")).status_code == 409
