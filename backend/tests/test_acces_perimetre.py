"""
Périmètre d'une personne dans le middleware — plan accès par dossier, étape 3 (12/12/2026).

Critères d'acceptation :
  - sous PostgreSQL, tant que le filtre n'est pas vérifié, une personne non administratrice est refusée
    (503) — fermé par défaut ; l'administrateur, lui, travaille ;
  - filtre prêt : la route d'un utilisateur ou d'un enfant s'exécute avec SON identifiant comme périmètre ;
    celle d'un administrateur sans périmètre ; après la requête, plus aucun périmètre.
Le filtrage lui-même (PostgreSQL) est couvert par tests/test_acces_rls.py. Données fictives.
"""
from types import SimpleNamespace

import pytest

from services import acces, acces_base
from tests.test_auth_protection import auth_on, client, cookie, creer_session  # noqa: F401


class TestPersonnesRefusees:
    @pytest.mark.parametrize("url, pret, refuse", [
        ("sqlite+aiosqlite:///:memory:", False, False),        # pas de RLS hors PostgreSQL
        ("postgresql+asyncpg://u:p@h/db", False, True),        # fermé par défaut
        ("postgresql+asyncpg://u:p@h/db", True, False),
    ])
    def test_regle(self, monkeypatch, url, pret, refuse):
        import config
        monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(database_url=url))
        monkeypatch.setattr(acces_base, "_pret", pret)
        assert acces_base.personnes_refusees() is refuse


@pytest.fixture
def perimetres_vus(monkeypatch):
    """Le périmètre tel que la ROUTE le voit (pendant l'exécution)."""
    vus = []
    origine = acces._executer_et_tracer

    async def espion(request, call_next, methode, modele):
        vus.append(acces_base.perimetre.get())
        return await origine(request, call_next, methode, modele)
    monkeypatch.setattr(acces, "_executer_et_tracer", espion)
    return vus


class TestMiddleware:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("role", ["utilisateur", "enfant"])
    async def test_personne_refusee_sans_filtre(self, client, auth_on, db_session, monkeypatch, role):
        monkeypatch.setattr(acces_base, "personnes_refusees", lambda: True)
        jeton = await creer_session(db_session, role)
        r = await client.get("/api/prompts", headers=cookie(jeton))
        assert r.status_code == 503
        assert r.json() == {"detail": "Accès momentanément indisponible"}

    @pytest.mark.asyncio
    async def test_administrateur_passe_sans_filtre(self, client, auth_on, db_session, monkeypatch):
        monkeypatch.setattr(acces_base, "personnes_refusees", lambda: True)
        jeton = await creer_session(db_session, "admin")
        r = await client.get("/api/prompts", headers=cookie(jeton))
        assert r.status_code == 200, r.text

    @pytest.mark.asyncio
    @pytest.mark.parametrize("role", ["utilisateur", "enfant"])
    async def test_la_route_porte_le_perimetre_de_la_personne(self, client, auth_on, db_session, perimetres_vus,
                                                             role):
        from sqlalchemy import select

        from models.auth import SessionAuth
        jeton = await creer_session(db_session, role)
        r = await client.get("/api/prompts", headers=cookie(jeton))
        assert r.status_code == 200, r.text
        session = (await db_session.execute(select(SessionAuth))).scalars().first()
        assert perimetres_vus == [str(session.utilisateur_id)]
        assert acces_base.perimetre.get() is None              # rien ne fuit après la requête

    @pytest.mark.asyncio
    async def test_administrateur_sans_perimetre(self, client, auth_on, db_session, perimetres_vus):
        jeton = await creer_session(db_session, "admin")
        r = await client.get("/api/prompts", headers=cookie(jeton))
        assert r.status_code == 200, r.text
        assert perimetres_vus == [None]


class TestRechercheSemantique:
    """Personne filtrée : la passe ANN active le parcours itératif de pgvector (sinon la RLS retire presque
    tous les voisins rendus par l'index) ; administrateur : rien ne change."""

    @staticmethod
    async def _sql_vus(monkeypatch, qui):
        from services import search_service as search
        vues: list[str] = []

        class _Res:
            def fetchall(self):
                return []

        class _Db:
            bind = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

            async def execute(self, stmt, params=None):
                vues.append(str(stmt))
                return _Res()

            async def rollback(self):
                pass

        async def _emb(q):
            return [0.1] * 4096
        monkeypatch.setattr(search, "embed_query", _emb)
        marque = acces_base.perimetre.set(qui)
        try:
            await search._recherche_semantique("bonjour", _Db(), limit=20)
        finally:
            acces_base.perimetre.reset(marque)
        return vues

    @pytest.mark.asyncio
    async def test_personne_parcours_iteratif(self, monkeypatch):
        vues = await self._sql_vus(monkeypatch, "11111111-1111-1111-1111-111111111111")
        assert any("hnsw.iterative_scan = relaxed_order" in s for s in vues), vues
        assert any("hnsw.max_scan_tuples" in s for s in vues)

    @pytest.mark.asyncio
    async def test_administrateur_inchange(self, monkeypatch):
        vues = await self._sql_vus(monkeypatch, None)
        assert not any("iterative_scan" in s for s in vues)
