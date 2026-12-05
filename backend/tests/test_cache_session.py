"""
Cache de session du contrôle d'accès (plan cohérence-structure, étape 16) : amortisseur de lecture par
processus, TTL 5 s, clé = empreinte du cookie, invalidé localement à la déconnexion et au blocage.
« L'état est en base » reste la vérité : l'autre processus API peut servir jusqu'à TTL secondes de plus.
"""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event

from models.auth import SessionAuth, Utilisateur
from services import acces, oidc_service
from tests.test_auth_protection import SYNC, cookie, creer_session  # noqa: F401 — fixtures de réutilisation


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def cache_actif(monkeypatch):
    from services import runtime_config
    runtime_config._overrides["auth_active"] = "true"
    monkeypatch.setattr(acces, "TTL_SESSION_S", 5.0)
    acces.vider_cache_sessions()
    yield
    acces.vider_cache_sessions()


@pytest.fixture
def lectures_sessions(test_engine):
    """Compteur des SELECT sur sessions_auth."""
    n = {"lectures": 0}

    def avant(conn, cursor, statement, *a):
        if statement.lstrip().upper().startswith("SELECT") and "sessions_auth" in statement:
            n["lectures"] += 1

    event.listen(test_engine.sync_engine, "before_cursor_execute", avant)
    yield n
    event.remove(test_engine.sync_engine, "before_cursor_execute", avant)


@pytest.mark.asyncio
async def test_50_requetes_font_au_plus_2_lectures(client, db_session, cache_actif, lectures_sessions):
    jeton = await creer_session(db_session)
    lectures_sessions["lectures"] = 0
    for _ in range(50):
        r = await client.get("/api/prompts", headers={**cookie(jeton), **SYNC})
        assert r.status_code == 200
    assert lectures_sessions["lectures"] <= 2


@pytest.mark.asyncio
async def test_deconnexion_effective_a_la_requete_suivante(client, db_session, cache_actif):
    jeton = await creer_session(db_session)
    h = {**cookie(jeton), **SYNC}
    assert (await client.get("/api/prompts", headers=h)).status_code == 200      # mise en cache
    assert (await client.post("/api/auth/logout", headers=h)).status_code == 200
    assert (await client.get("/api/prompts", headers=h)).status_code == 401


@pytest.mark.asyncio
async def test_blocage_effectif_a_la_requete_suivante(client, db_session, cache_actif):
    admin = await creer_session(db_session, role="admin", sub="sub-admin-cache")
    cible = await creer_session(db_session, role="utilisateur", sub="sub-cible-cache")
    assert (await client.get("/api/prompts", headers={**cookie(cible), **SYNC})).status_code == 200
    from sqlalchemy import select
    fiche = (await db_session.execute(select(Utilisateur).where(Utilisateur.sub == "sub-cible-cache"))).scalar_one()
    r = await client.post(f"/api/auth/utilisateurs/{fiche.id}/bloquer", json={"bloque": True},
                          headers={**cookie(admin), **SYNC})
    assert r.status_code == 200, r.text
    assert (await client.get("/api/prompts", headers={**cookie(cible), **SYNC})).status_code == 401


@pytest.mark.asyncio
async def test_ttl_ecoule_relecture(client, db_session, cache_actif, lectures_sessions, monkeypatch):
    jeton = await creer_session(db_session)
    h = {**cookie(jeton), **SYNC}
    horloge = {"t": 1000.0}
    monkeypatch.setattr(acces, "_horloge", lambda: horloge["t"])
    await client.get("/api/prompts", headers=h)
    lectures_sessions["lectures"] = 0
    horloge["t"] += 4.9
    await client.get("/api/prompts", headers=h)
    assert lectures_sessions["lectures"] == 0
    horloge["t"] += 0.2   # 5,1 s : périmé
    await client.get("/api/prompts", headers=h)
    assert lectures_sessions["lectures"] >= 1


@pytest.mark.asyncio
async def test_ttl_ecoule_voit_un_changement_fait_en_base_par_un_autre_process(client, db_session, cache_actif,
                                                                              monkeypatch):
    """Au plus TTL secondes de retard : après expiration, la base redevient la vérité."""
    from sqlalchemy import delete
    jeton = await creer_session(db_session)
    h = {**cookie(jeton), **SYNC}
    horloge = {"t": 1000.0}
    monkeypatch.setattr(acces, "_horloge", lambda: horloge["t"])
    assert (await client.get("/api/prompts", headers=h)).status_code == 200
    await db_session.execute(delete(SessionAuth))   # « l'autre worker » a supprimé la session
    await db_session.commit()
    assert (await client.get("/api/prompts", headers=h)).status_code == 200   # amortisseur, dans le TTL
    horloge["t"] += 6
    assert (await client.get("/api/prompts", headers=h)).status_code == 401


@pytest.mark.asyncio
async def test_ttl_zero_desactive_le_cache(client, db_session, lectures_sessions, monkeypatch):
    from services import runtime_config
    runtime_config._overrides["auth_active"] = "true"
    monkeypatch.setattr(acces, "TTL_SESSION_S", 0.0)
    jeton = await creer_session(db_session)
    lectures_sessions["lectures"] = 0
    for _ in range(5):
        await client.get("/api/prompts", headers={**cookie(jeton), **SYNC})
    assert lectures_sessions["lectures"] >= 5


def test_le_cache_est_borne(monkeypatch):
    monkeypatch.setattr(acces, "TTL_SESSION_S", 5.0)
    monkeypatch.setattr(acces, "_horloge", lambda: 1.0)
    acces.vider_cache_sessions()
    for i in range(acces.CACHE_SESSIONS_MAX + 50):
        acces._memoriser_session(f"h{i}", object())
    assert len(acces._cache_sessions) <= acces.CACHE_SESSIONS_MAX
    acces.vider_cache_sessions()


@pytest.mark.asyncio
async def test_invalidation_apres_le_commit(client, db_session, cache_actif, monkeypatch):
    """Invalider AVANT le commit laisserait une requête concurrente remettre la session valide en cache."""
    from sqlalchemy import select
    admin = await creer_session(db_session, role="admin", sub="sub-admin-ordre")
    await creer_session(db_session, role="utilisateur", sub="sub-cible-ordre")
    fiche = (await db_session.execute(select(Utilisateur).where(Utilisateur.sub == "sub-cible-ordre"))).scalar_one()
    ordre = []
    vrai_commit = db_session.commit

    async def commit():
        ordre.append("commit")
        await vrai_commit()

    monkeypatch.setattr(db_session, "commit", commit)
    vraie = acces.invalider_utilisateur
    monkeypatch.setattr(acces, "invalider_utilisateur", lambda uid: (ordre.append("invalider"), vraie(uid)))
    r = await client.post(f"/api/auth/utilisateurs/{fiche.id}/bloquer", json={"bloque": True},
                          headers={**cookie(admin), **SYNC})
    assert r.status_code == 200
    assert "invalider" in ordre
    assert ordre.index("invalider") > max(i for i, e in enumerate(ordre) if e == "commit" and i < ordre.index("invalider"))
    assert ordre[ordre.index("invalider") - 1] == "commit"


def test_eviction_lru(monkeypatch):
    monkeypatch.setattr(acces, "TTL_SESSION_S", 5.0)
    monkeypatch.setattr(acces, "_horloge", lambda: 1.0)
    monkeypatch.setattr(acces, "CACHE_SESSIONS_MAX", 3)
    acces.vider_cache_sessions()
    for k in ("a", "b", "c"):
        acces._memoriser_session(k, object())
    acces._memoriser_session("a", object())   # « a » redevient la plus récente
    acces._memoriser_session("d", object())   # évince la plus ancienne : « b »
    assert set(acces._cache_sessions) == {"c", "a", "d"}
    acces.vider_cache_sessions()
