"""
`POST /api/rag/passages` et le périmètre administré par `/api/auth/jetons/{id}/perimetre`
(plan RAG ouvert aux applis, étape 1). Jeton lecture admis sur ce POST ; rien ne sort hors du périmètre.
"""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from models.auth import JetonApi, SessionAuth, Utilisateur
from models.source import Source
from services import jetons_api, journal_questions, oidc_service, runtime_config

ISSUER = "https://sso.test.invalid/webman/sso"
REDIRECT = "https://ged.test.invalid/api/auth/callback"
SYNC = {"Sec-Fetch-Site": "same-origin"}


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
def auth_on():
    runtime_config._overrides.update({"auth_active": "true", "oidc_issuer": ISSUER,
                                      "oidc_client_id": "matotheque-test", "oidc_redirect_uri": REDIRECT})


@pytest.fixture
def journal():
    ouvrir = AsyncMock(return_value="22222222-2222-2222-2222-222222222222")
    with patch.object(journal_questions, "ouvrir", ouvrir):
        yield ouvrir


async def session(db, role="admin") -> str:
    ident = f"{role}-{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc)
    u = Utilisateur(emetteur=oidc_service.emetteur_configure(), sub=f"sub-{ident}", role=role, identifiant=ident)
    db.add(u)
    await db.flush()
    jeton = f"cookie-{ident}"
    db.add(SessionAuth(id=oidc_service.hacher_jeton(jeton), utilisateur_id=u.id, creee=now,
                       derniere_activite=now, expire_max=now + timedelta(days=1)))
    await db.commit()
    return jeton


def ck(jeton: str) -> dict:
    return {"Cookie": f"matotheque_session={jeton}", **SYNC}


def bearer(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


async def jeton_direct(db, portee="lecture") -> tuple[str, JetonApi]:
    clair = jetons_api.nouveau_jeton()
    j = JetonApi(nom=f"netsight-{uuid.uuid4().hex[:6]}", empreinte=jetons_api.empreinte(clair), role="utilisateur",
                portee=portee)
    db.add(j)
    await db.commit()
    return clair, j


async def source_ged(db) -> Source:
    s = Source(id=uuid.uuid4(), libelle="NAS", type="smb", hote="nas", chemin_base=None)
    db.add(s)
    await db.commit()
    return s


DEDANS = {"id": "11111111-1111-1111-1111-111111111111", "nom": "compose.yml", "texte": "services: web",
          "meta_texte": "", "chemin": "smb://nas/docker/compose.yml", "extension": "yml", "categorie": "Technique",
          "score": 0.9, "pertinence": "élevée"}
DEHORS = {"id": "22222222-2222-2222-2222-222222222222", "nom": "paie.pdf", "texte": "Bulletin de paie",
          "meta_texte": "", "chemin": "smb://nas/homes/Tom/paie.pdf", "extension": "pdf", "categorie": "Paie",
          "score": 0.8, "pertinence": "moyenne"}


@pytest.fixture
def recherche():
    with patch("services.rag_extraits.rechercher_pertinents", AsyncMock(return_value=[DEDANS, DEHORS])) as r, \
         patch("services.passages.meilleurs_passages", AsyncMock(return_value={})):
        yield r


class TestPassages:
    @pytest.mark.asyncio
    async def test_sans_jeton_401(self, client, auth_on):
        r = await client.post("/api/rag/passages", json={"question": "docker compose"})
        assert r.status_code == 401

    @pytest.mark.asyncio
    async def test_jeton_sans_perimetre_403_perimetre_vide(self, client, auth_on, db_session, recherche, journal):
        clair, _ = await jeton_direct(db_session)
        r = await client.post("/api/rag/passages", json={"question": "docker compose"}, headers=bearer(clair))
        assert r.status_code == 403 and r.json()["detail"].startswith("perimetre_vide")
        recherche.assert_not_awaited()
        journal.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_jeton_lecture_ne_recoit_que_son_perimetre(self, client, auth_on, db_session, recherche, journal):
        s = await source_ged(db_session)
        clair, j = await jeton_direct(db_session)
        from models.auth import JetonPerimetre
        db_session.add(JetonPerimetre(jeton_id=j.id, type="partage", valeur=f"{s.id}:docker"))
        await db_session.commit()
        r = await client.post("/api/rag/passages", json={"question": "docker compose", "nb": 3}, headers=bearer(clair))
        assert r.status_code == 200, r.text
        corps = r.json()
        assert [p["document_id"] for p in corps["passages"]] == [DEDANS["id"]]     # la paie du home ne sort jamais
        assert corps["passages"][0]["extrait"] == "services: web" and corps["passages"][0]["chunks"] == []
        assert corps["perimetre"]["vide"] is False and corps["perimetre"]["resume"]["partage"] == 1
        assert corps["journal_id"] == "22222222-2222-2222-2222-222222222222"
        # La recherche a reçu le périmètre (filtre AVANT la limite), et le journal porte l'origine et l'auteur.
        assert recherche.await_args.kwargs["perimetre"].prefixes == ("smb://nas/docker",)
        kw = journal.await_args.kwargs
        assert kw["origine"] == "rag_applis" and kw["auteur"] == f"jeton:{j.nom}"
        assert kw["sources"] == [{"id": DEDANS["id"], "nom": "compose.yml", "passages": []}]

    @pytest.mark.asyncio
    async def test_jeton_de_poste_403(self, client, auth_on, db_session, recherche):
        clair, _ = await jeton_direct(db_session, portee="agent")
        r = await client.post("/api/rag/passages", json={"question": "docker compose"}, headers=bearer(clair))
        assert r.status_code == 403

    @pytest.mark.asyncio
    async def test_session_utilisateur_sans_perimetre_propre(self, client, auth_on, db_session, recherche, journal):
        cookie = await session(db_session, "utilisateur")
        r = await client.post("/api/rag/passages", json={"question": "docker compose"}, headers=ck(cookie))
        assert r.status_code == 200, r.text
        assert r.json()["perimetre"] is None and len(r.json()["passages"]) == 2
        assert recherche.await_args.kwargs["perimetre"] is None

    @pytest.mark.asyncio
    @pytest.mark.parametrize("corps", [{"question": "ab"}, {"question": "docker", "nb": 11},
                                       {"question": "docker", "taille": 10}])
    async def test_bornes_422(self, client, auth_on, db_session, corps):
        cookie = await session(db_session, "utilisateur")
        assert (await client.post("/api/rag/passages", json=corps, headers=ck(cookie))).status_code == 422


class TestPerimetreAdmin:
    @pytest.mark.asyncio
    async def test_lire_et_remplacer(self, client, auth_on, db_session):
        s = await source_ged(db_session)
        _, j = await jeton_direct(db_session)
        cookie = await session(db_session, "admin")
        r = await client.get(f"/api/auth/jetons/{j.id}/perimetre", headers=ck(cookie))
        assert r.status_code == 200 and r.json()["vide"] is True and r.json()["entrees"] == []
        r = await client.put(f"/api/auth/jetons/{j.id}/perimetre", headers=ck(cookie),
                             json={"entrees": [{"type": "partage", "valeur": f"{s.id}:docker"},
                                               {"type": "categorie", "valeur": "Technique"}]})
        assert r.status_code == 200, r.text
        assert r.json()["vide"] is False and r.json()["resume"] == {"source": 0, "partage": 1, "categorie": 1}
        r = await client.get(f"/api/auth/jetons/{j.id}/perimetre", headers=ck(cookie))
        assert [e["type"] for e in r.json()["entrees"]] == ["categorie", "partage"]

    @pytest.mark.asyncio
    async def test_source_inconnue_422_et_jeton_inconnu_404(self, client, auth_on, db_session):
        _, j = await jeton_direct(db_session)
        cookie = await session(db_session, "admin")
        r = await client.put(f"/api/auth/jetons/{j.id}/perimetre", headers=ck(cookie),
                             json={"entrees": [{"type": "source", "valeur": str(uuid.uuid4())}]})
        assert r.status_code == 422
        assert (await client.get(f"/api/auth/jetons/{uuid.uuid4()}/perimetre", headers=ck(cookie))).status_code == 404

    @pytest.mark.asyncio
    async def test_jamais_par_un_jeton_ni_un_utilisateur(self, client, auth_on, db_session):
        clair, j = await jeton_direct(db_session, portee="ecriture")
        r = await client.put(f"/api/auth/jetons/{j.id}/perimetre", headers=bearer(clair), json={"entrees": []})
        assert r.status_code == 403            # /api/auth/* est hors de portée de tout jeton
        cookie = await session(db_session, "utilisateur")
        assert (await client.get(f"/api/auth/jetons/{j.id}/perimetre", headers=ck(cookie))).status_code == 403


class TestPerimetreLecture:
    """`GET /api/rag/perimetre` (ce que l'appelant voit) et `GET /api/auth/perimetre-ged/choix` (l'écran)."""

    @pytest.mark.asyncio
    async def test_jeton_lit_son_perimetre_meme_vide(self, client, auth_on, db_session):
        clair, j = await jeton_direct(db_session)
        r = await client.get("/api/rag/perimetre", headers=bearer(clair))
        assert r.status_code == 200, r.text
        assert r.json()["mode"] == "jeton" and r.json()["vide"] is True and r.json()["nb_documents"] == 0
        s = await source_ged(db_session)
        from models.auth import JetonPerimetre
        db_session.add(JetonPerimetre(jeton_id=j.id, type="partage", valeur=f"{s.id}:docker"))
        await db_session.commit()
        r = await client.get("/api/rag/perimetre", headers=bearer(clair))
        assert r.json()["vide"] is False and r.json()["resume"]["partage"] == 1 and r.json()["jeton"] == j.nom

    @pytest.mark.asyncio
    async def test_session_voit_mode_session(self, client, auth_on, db_session):
        cookie = await session(db_session, "utilisateur")
        r = await client.get("/api/rag/perimetre", headers=ck(cookie))
        assert r.status_code == 200 and r.json()["mode"] == "session"

    @pytest.mark.asyncio
    async def test_choix_admin_seulement(self, client, auth_on, db_session):
        s = await source_ged(db_session)
        from models.source import USAGE_RANGEMENT, SourcePartage
        rangement = Source(id=uuid.uuid4(), libelle="NAS rangement", type="smb", hote="nas", usage=USAGE_RANGEMENT)
        db_session.add_all([rangement, SourcePartage(source_id=s.id, partage="docker", suivi=True),
                            SourcePartage(source_id=s.id, partage="homes", suivi=True)])
        await db_session.commit()
        admin = await session(db_session, "admin")
        r = await client.get("/api/auth/perimetre-ged/choix", headers=ck(admin))
        assert r.status_code == 200, r.text
        corps = r.json()
        assert [x["libelle"] for x in corps["sources"]] == ["NAS"]          # la source du Rangement n'est pas proposée
        assert {p["partage"]: p["personnel"] for p in corps["partages"]} == {"docker": False, "homes": True}
        assert any(c["categorie"] for c in corps["categories"])            # au moins la liste fermée
        utilisateur = await session(db_session, "utilisateur")
        assert (await client.get("/api/auth/perimetre-ged/choix", headers=ck(utilisateur))).status_code == 403
        clair, _ = await jeton_direct(db_session)
        assert (await client.get("/api/auth/perimetre-ged/choix", headers=bearer(clair))).status_code == 403
