"""
Plan GED-dossiers, lot 2 — les épisodes de podcast gardés, indexés et trouvables depuis la GED.
Données fictives, flux simulé : aucun appel réseau. La recherche PAR LE SENS demande PostgreSQL
(vérifiée sur une pile jetable) ; ici : garder sans doublon, lire, indexer par lots, pause, routes.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from models.dossier import DossierThematique, Ressource
from models.episode_podcast import EpisodePodcast, VecteurEpisode
from services import episodes_ged
from tests.test_ressources_ged import FauxEmbeddings


def _item(guid, titre, audio=True):
    return {"guid": guid, "titre": titre, "url": f"https://exemple.invalid/{guid}",
            "date_pub": datetime(2026, 1, 1 + (int(guid[-1]) if guid[-1].isdigit() else 0), tzinfo=timezone.utc),
            "duree": 1800, "audio_url": f"https://exemple.invalid/{guid}.mp3" if audio else None,
            "audio_type": "audio/mpeg"}


async def _dossier(db):
    d = DossierThematique(id=uuid.uuid4(), titre="Devenir parent", slug="devenir-parent")
    db.add(d)
    await db.flush()
    nid = Ressource(id=uuid.uuid4(), dossier_id=d.id, titre="Le Nid", type="podcast",
                    flux_url="https://exemple.invalid/nid.xml")
    mere = Ressource(id=uuid.uuid4(), dossier_id=d.id, titre="La Matrescence", type="podcast",
                     flux_url="https://exemple.invalid/mere.xml")
    sans = Ressource(id=uuid.uuid4(), dossier_id=d.id, titre="Sans Flux", type="podcast")
    vieux = Ressource(id=uuid.uuid4(), dossier_id=d.id, titre="Arrêté", type="podcast", active=False,
                      flux_url="https://exemple.invalid/vieux.xml")
    livre = Ressource(id=uuid.uuid4(), dossier_id=d.id, titre="Un livre", type="livre",
                      flux_url="https://exemple.invalid/livre.xml")
    db.add_all([nid, mere, sans, vieux, livre])
    await db.commit()
    return d, nid, mere


@pytest.fixture
def fabrique(test_engine):
    return async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)


async def _nb(db, rid=None):
    q = select(func.count()).select_from(EpisodePodcast)
    if rid:
        q = q.where(EpisodePodcast.ressource_id == rid)
    return (await db.execute(q)).scalar()


# ── Garder sans doublon ────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_relire_un_flux_ne_cree_aucun_doublon(db_session):
    _d, nid, _m = await _dossier(db_session)
    items = [_item("ep1", "Le sommeil 0-3 mois"), _item("ep2", "Les réveils nocturnes"),
             _item("ep2", "Doublon dans le même flux"), _item("art3", "Un article", audio=False)]
    r1 = await episodes_ged.enregistrer(db_session, nid.id, items)
    await db_session.commit()
    assert r1 == {"nouveaux": 2, "mis_a_jour": 0}
    r2 = await episodes_ged.enregistrer(db_session, nid.id, [_item("ep2", "Les réveils (titre corrigé)"),
                                                             _item("ep4", "Nouveau")])
    await db_session.commit()
    assert r2 == {"nouveaux": 1, "mis_a_jour": 1}
    assert await _nb(db_session, nid.id) == 3   # ep1 gardé même absent du second flux
    titre = (await db_session.execute(select(EpisodePodcast.titre).where(EpisodePodcast.guid == "ep2"))).scalar()
    assert titre == "Les réveils (titre corrigé)"


# ── Lire les flux d'un dossier ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_lire_les_flux_du_dossier(db_session, fabrique):
    d, nid, mere = await _dossier(db_session)
    lus = []

    async def faux_fetch(url, max_items):
        lus.append(url)
        if "mere" in url:
            raise RuntimeError("flux injoignable")
        return "Le Nid", [_item("ep1", "Le sommeil 0-3 mois"), _item("ep2", "Les réveils nocturnes")]

    res = await episodes_ged.lire_flux_dossier(d.id, fabrique, fetch=faux_fetch)
    # Ni le podcast arrêté, ni le livre (même avec un flux) ne sont lus.
    assert sorted(lus) == ["https://exemple.invalid/mere.xml", "https://exemple.invalid/nid.xml"]
    assert res["podcasts"] == 3 and res["lus"] == 1 and res["nouveaux"] == 2
    assert res["sans_flux"] == ["Sans Flux"]
    assert res["erreurs"] == [{"titre": "La Matrescence", "erreur": "flux injoignable"}]


@pytest.mark.asyncio
async def test_une_adresse_interne_est_refusee(db_session, fabrique):
    d = DossierThematique(id=uuid.uuid4(), titre="Piège", slug="piege")
    db_session.add(d)
    await db_session.flush()
    db_session.add(Ressource(id=uuid.uuid4(), dossier_id=d.id, titre="Interne", type="podcast",
                             flux_url="http://127.0.0.1:8000/api/version"))
    await db_session.commit()
    res = await episodes_ged.lire_flux_dossier(d.id, fabrique)   # vrai fetch_flux, garde SSRF
    assert res["lus"] == 0 and len(res["erreurs"]) == 1


# ── Indexer par lots ───────────────────────────────────────────────────────────────────────────

async def _avec_episodes(db, n=30):
    d, nid, _m = await _dossier(db)
    await episodes_ged.enregistrer(db, nid.id, [_item(f"e{i:03d}", f"Épisode {i}") for i in range(n)])
    await db.commit()
    return d


@pytest.mark.asyncio
async def test_indexer_puis_ne_rien_refaire(db_session, fabrique):
    d = await _avec_episodes(db_session)
    service = FauxEmbeddings()
    res = await episodes_ged.indexer_episodes(d.id, service, fabrique)
    assert res == {"a_indexer": 30, "indexes": 30, "reste": 0, "arret": None}
    assert service.appels[0].startswith("Le Nid — ")   # le contexte de l'émission est indexé
    res2 = await episodes_ged.indexer_episodes(d.id, service, fabrique)
    assert res2["a_indexer"] == 0
    async with fabrique() as db:
        assert (await db.execute(select(func.count()).select_from(VecteurEpisode))).scalar() == 30
        e = await episodes_ged.etat(db, d.id)
    assert e["episodes"] == 30 and e["indexes"] == 30 and e["avec_flux"] == 2
    assert e["sans_flux"] == ["Sans Flux"] and e["derniere_lecture"]


@pytest.mark.asyncio
async def test_la_pause_arrete_proprement_entre_deux_paquets(db_session, fabrique):
    d = await _avec_episodes(db_session)
    appels = iter([False, True])   # 1er paquet autorisé, puis Pause IA
    res = await episodes_ged.indexer_episodes(d.id, FauxEmbeddings(), fabrique, retenu=lambda: next(appels))
    assert res["arret"] == "pause"
    assert res["indexes"] == episodes_ged.PAQUET and res["reste"] == 30 - episodes_ged.PAQUET
    # La suite reprend là où on s'était arrêté.
    res2 = await episodes_ged.indexer_episodes(d.id, FauxEmbeddings(), fabrique)
    assert res2["a_indexer"] == 30 - episodes_ged.PAQUET and res2["arret"] is None


@pytest.mark.asyncio
async def test_le_handler_en_pause_se_remet_en_file(db_session, fabrique):
    from models.job import Job
    from services import job_handlers, runtime_config
    from services.job_worker import JobContext
    d = await _avec_episodes(db_session)
    ctx = JobContext("j1", "dossier_episodes_indexer", {"dossier_id": str(d.id), "cible": "dossier:x"}, None)
    ctx.report = AsyncMock()
    with patch.object(job_handlers, "AsyncSessionLocal", fabrique), \
         patch.object(job_handlers, "_service_embeddings", lambda: FauxEmbeddings()), \
         patch.object(runtime_config, "ia_en_pause", lambda: True):
        res = await job_handlers.handler_dossier_episodes_indexer(ctx)
    assert res["arret"] == "pause" and res["indexes"] == 0 and res["suite_job_id"]
    async with fabrique() as db:
        job = await db.get(Job, uuid.UUID(res["suite_job_id"]))
    assert job.type == "dossier_episodes_indexer" and job.statut == "pending"


# ── Recherche et routes ────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_chercher_un_episode_par_ses_mots(db_session):
    _d, nid, _m = await _dossier(db_session)
    await episodes_ged.enregistrer(db_session, nid.id, [_item("ep1", "Le sommeil 0-3 mois"),
                                                        _item("ep2", "Les réveils nocturnes")])
    await db_session.commit()
    res = await episodes_ged.rechercher_episodes("sommeil", db_session)
    assert [r["titre"] for r in res] == ["Le sommeil 0-3 mois"]
    assert res[0]["type_resultat"] == "episode" and res[0]["emission"] == "Le Nid"
    assert res[0]["audio_url"] == "https://exemple.invalid/ep1.mp3" and res[0]["duree"] == 1800
    assert res[0]["dossier"]["slug"] == "devenir-parent"
    assert await episodes_ged.rechercher_episodes("impôts", db_session) == []


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_routes_episodes(client, db_session):
    _d, nid, _m = await _dossier(db_session)
    await episodes_ged.enregistrer(db_session, nid.id, [_item("ep1", "Le sommeil 0-3 mois")])
    await db_session.commit()
    async with client as c:
        etat = (await c.get("/api/dossiers/devenir-parent/episodes")).json()
        l1 = await c.post("/api/dossiers/devenir-parent/episodes/lire")
        l2 = await c.post("/api/dossiers/devenir-parent/episodes/lire")
        with patch("services.search_service._recherche_fulltext", AsyncMock(return_value=[])):
            recherche = (await c.get("/api/search", params={"q": "sommeil", "type": "text"})).json()
    assert etat["podcasts"] == 3 and etat["episodes"] == 1 and etat["indexes"] == 0
    assert l1.status_code == 202 and l1.json()["type"] == "dossier_episodes"
    assert l2.json()["statut"] == "deja_en_cours"
    assert [e["titre"] for e in recherche["episodes"]] == ["Le sommeil 0-3 mois"]


@pytest.mark.asyncio
async def test_lire_les_episodes_d_un_podcast_les_garde(client, db_session):
    _d, nid, _m = await _dossier(db_session)
    faux = AsyncMock(return_value=("Le Nid", [_item("ep1", "Le sommeil 0-3 mois")]))
    async with client as c:
        with patch("services.rss_service.fetch_flux", faux):
            r = await c.post(f"/api/dossiers/ressources/{nid.id}/episodes")
            r2 = await c.post(f"/api/dossiers/ressources/{nid.id}/episodes")
    assert r.status_code == 200 and len(r.json()["episodes"]) == 1 and r2.status_code == 200
    assert await _nb(db_session, nid.id) == 1
