"""
Tests — authentification qui échoue fermé (plan cohérence/sécurité, étape 2).
Limite de tentatives par IP sur /api/auth/login, alerte « authentification éteinte », rôle relu
à chaque requête. Données fictives, aucun réseau (SSO simulé par monkeypatch).
"""

from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update
from structlog.testing import capture_logs

from models.auth import OidcTentative, Utilisateur
from models.notification import Notification
from routers import auth as routeur_auth
from services import acces, oidc_service, runtime_config
from test_auth_protection import cookie, creer_session

ISSUER = "https://sso.test.invalid/webman/sso"
IP_A, IP_B = "203.0.113.5", "203.0.113.6"


@pytest.fixture(autouse=True)
def sans_relecture_de_base(monkeypatch):
    """Le middleware relit réglages et prompts en base toutes les 2 s : inutile ici (SQLite mémoire)."""
    from services import prompts

    async def rien():
        return None

    monkeypatch.setattr(runtime_config, "rafraichir_si_perime", rien)
    monkeypatch.setattr(prompts, "rafraichir_si_perime", rien)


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
def sso(monkeypatch):
    async def discover():
        return {"authorization_endpoint": f"{ISSUER}/authorize"}
    monkeypatch.setattr(oidc_service, "discover", discover)
    runtime_config._overrides.update({"oidc_issuer": ISSUER, "oidc_client_id": "matotheque-test",
                                      "oidc_redirect_uri": "https://ged.test.invalid/api/auth/callback"})


@pytest.fixture(autouse=True)
def proxy_de_confiance():
    """Le pair des tests (ASGITransport) est 127.0.0.1 : on le déclare proxy pour que X-Forwarded-For compte."""
    runtime_config._overrides["proxys_confiance"] = "127.0.0.1"


def _depuis(ip: str) -> dict:
    return {"X-Forwarded-For": ip}


class TestLimiteLoginParIp:
    @pytest.mark.asyncio
    async def test_la_21e_tentative_d_une_ip_recoit_429_une_autre_ip_passe(self, client, sso):
        for i in range(20):
            r = await client.get("/api/auth/login", headers=_depuis(IP_A))
            assert r.status_code == 302, i
        r = await client.get("/api/auth/login", headers=_depuis(IP_A))
        assert r.status_code == 429
        assert r.headers["cache-control"] == "no-store"
        assert (await client.get("/api/auth/login", headers=_depuis(IP_B))).status_code == 302

    @pytest.mark.asyncio
    async def test_fenetre_glissante_une_minute(self, client, sso, db_session):
        for _ in range(20):
            assert (await client.get("/api/auth/login", headers=_depuis(IP_A))).status_code == 302
        # Les tentatives ont plus d'une minute : la fenêtre a glissé, l'IP repasse.
        vieux = datetime.now(timezone.utc) - timedelta(seconds=90)
        await db_session.execute(update(OidcTentative).values(creee=vieux))
        await db_session.commit()
        assert (await client.get("/api/auth/login", headers=_depuis(IP_A))).status_code == 302

    @pytest.mark.asyncio
    async def test_l_ip_est_enregistree_en_base(self, client, sso, db_session):
        await client.get("/api/auth/login", headers=_depuis(IP_A))
        ligne = (await db_session.execute(select(OidcTentative))).scalars().one()
        assert ligne.ip == IP_A

    @pytest.mark.asyncio
    async def test_en_tete_forge_a_gauche_n_evite_pas_la_limite(self, client, sso):
        """Le proxy ajoute l'IP réelle à DROITE : ce que l'appelant écrit à gauche ne compte pas."""
        runtime_config._overrides["proxys_confiance"] = "127.0.0.1, 10.0.0.0/8"
        for i in range(20):
            h = {"X-Forwarded-For": f"198.51.100.{i}, {IP_A}, 10.0.0.2"}
            assert (await client.get("/api/auth/login", headers=h)).status_code == 302
        h = {"X-Forwarded-For": f"198.51.100.99, {IP_A}, 10.0.0.2"}
        assert (await client.get("/api/auth/login", headers=h)).status_code == 429

    @pytest.mark.asyncio
    async def test_un_client_non_declare_qui_forge_l_en_tete_n_est_pas_cru(self, client, sso, db_session):
        runtime_config._overrides["proxys_confiance"] = "10.9.9.9"      # le pair (127.0.0.1) n'y est pas
        for i in range(20):
            assert (await client.get("/api/auth/login", headers=_depuis(f"198.51.100.{i}"))).status_code == 302
        # 21e depuis le même pair, malgré une 21e « adresse » différente : limité sur l'adresse du pair.
        assert (await client.get("/api/auth/login", headers=_depuis("198.51.100.77"))).status_code == 429
        lignes = (await db_session.execute(select(OidcTentative.ip))).scalars().all()
        assert set(lignes) == {"127.0.0.1"}

    @pytest.mark.asyncio
    async def test_sans_proxy_declare_pair_interne_prend_la_derniere_entree(self, client, sso, db_session):
        runtime_config._overrides.pop("proxys_confiance", None)     # pair des tests = 127.0.0.1 (interne)
        await client.get("/api/auth/login", headers={"X-Forwarded-For": f"1.2.3.4, {IP_A}"})
        assert (await db_session.execute(select(OidcTentative.ip))).scalars().one() == IP_A


class TestAuthEteinte:
    @pytest.mark.asyncio
    async def test_me_porte_l_alerte_quand_l_auth_est_eteinte(self, client):
        assert not oidc_service.auth_active()
        corps = (await client.get("/api/auth/me")).json()
        assert corps["alerte"] == "authentification éteinte"

    @pytest.mark.asyncio
    async def test_pas_d_alerte_quand_l_auth_est_active(self, client, db_session):
        runtime_config._overrides["auth_active"] = "true"
        jeton = await creer_session(db_session, "utilisateur")
        corps = (await client.get("/api/auth/me", headers=cookie(jeton))).json()
        assert "alerte" not in corps

    @pytest.mark.asyncio
    async def test_pas_d_alerte_pendant_une_suspension_explicite(self, client, db_session):
        """La suspension est marquée en base ; elle a son propre bandeau (`suspension_jusqua`)."""
        from models.config import Config
        runtime_config._overrides["auth_active"] = "true"
        db_session.add(Config(cle=acces.CLE_SUSPENSION,
                              valeur=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()))
        await db_session.commit()
        corps = (await client.get("/api/auth/me")).json()
        assert "alerte" not in corps and corps["suspension_jusqua"]

    @pytest.mark.asyncio
    async def test_demarrage_journalise_et_notifie_une_fois(self, db_session):
        with capture_logs() as logs:
            await acces.signaler_auth_eteinte(db_session)
            await acces.signaler_auth_eteinte(db_session)   # 2 workers : la clé dédoublonne
        avert = [e for e in logs if e["log_level"] == "warning" and "authentification" in e["event"].lower()]
        assert avert and "éteinte" in avert[0]["event"].lower()
        await db_session.commit()
        n = (await db_session.execute(select(func.count()).select_from(Notification).where(
            Notification.type == "auth_eteinte", Notification.lu.is_(False)))).scalar_one()
        assert n == 1

    @pytest.mark.asyncio
    async def test_demarrage_silencieux_si_l_auth_est_active(self, db_session):
        runtime_config._overrides["auth_active"] = "true"
        with capture_logs() as logs:
            await acces.signaler_auth_eteinte(db_session)
        assert not [e for e in logs if e["log_level"] == "warning"]
        n = (await db_session.execute(select(func.count()).select_from(Notification))).scalar_one()
        assert n == 0

    def test_le_defaut_n_est_pas_change(self):
        assert runtime_config.default_value("auth_active") == "false"


class TestRoleRelu:
    @pytest_asyncio.fixture(autouse=True)
    async def _auth(self):
        runtime_config._overrides["auth_active"] = "true"

    @pytest.mark.asyncio
    async def test_un_admin_retrograde_perd_les_routes_admin_a_la_requete_suivante(self, client, db_session):
        jeton = await creer_session(db_session, "admin", sub="s-adm")
        r = await client.get("/api/system/config", headers=cookie(jeton))
        assert r.status_code == 200
        await db_session.execute(update(Utilisateur).where(Utilisateur.sub == "s-adm").values(role="utilisateur"))
        await db_session.commit()
        r = await client.get("/api/system/config", headers=cookie(jeton))
        assert r.status_code == 403
        assert (await client.get("/api/auth/me", headers=cookie(jeton))).json()["utilisateur"]["role"] == "utilisateur"

    @pytest.mark.asyncio
    async def test_un_utilisateur_promu_gagne_les_routes_admin(self, client, db_session):
        jeton = await creer_session(db_session, "utilisateur", sub="s-usr")
        assert (await client.get("/api/system/config", headers=cookie(jeton))).status_code == 403
        await db_session.execute(update(Utilisateur).where(Utilisateur.sub == "s-usr").values(role="admin"))
        await db_session.commit()
        assert (await client.get("/api/system/config", headers=cookie(jeton))).status_code == 200

    @pytest.mark.asyncio
    async def test_un_compte_bloque_perd_l_acces_a_la_requete_suivante(self, client, db_session):
        jeton = await creer_session(db_session, "admin", sub="s-blq")
        assert (await client.get("/api/prompts", headers=cookie(jeton))).status_code == 200
        await db_session.execute(update(Utilisateur).where(Utilisateur.sub == "s-blq").values(bloque=True))
        await db_session.commit()
        assert (await client.get("/api/prompts", headers=cookie(jeton))).status_code == 401


class TestIpSourceParDefaut:
    """`ip_source` en direct, avec une fausse requête : pair, X-Forwarded-For, `proxys_confiance`."""

    @staticmethod
    def _req(pair, xff=None):
        from types import SimpleNamespace
        entetes = {"x-forwarded-for": xff} if xff is not None else {}
        return SimpleNamespace(client=SimpleNamespace(host=pair), headers=entetes)

    def test_a_pair_interne_liste_vide_derniere_entree(self):
        runtime_config._overrides.pop("proxys_confiance", None)
        assert routeur_auth.ip_source(self._req("172.18.0.5", "1.2.3.4, 192.168.42.17")) == "192.168.42.17"

    def test_b_pair_public_en_tete_forge_ignore(self):
        runtime_config._overrides.pop("proxys_confiance", None)
        assert routeur_auth.ip_source(self._req("203.0.113.9", "1.2.3.4, 5.6.7.8")) == "203.0.113.9"

    def test_c_liste_renseignee_saute_les_proxys(self):
        runtime_config._overrides["proxys_confiance"] = "172.16.0.0/12,192.168.42.83"
        assert routeur_auth.ip_source(self._req("172.18.0.5", "203.0.113.9, 192.168.42.83")) == "203.0.113.9"

    def test_d_texte_libre_ignore_repli_pair(self):
        runtime_config._overrides.pop("proxys_confiance", None)
        assert routeur_auth.ip_source(self._req("172.18.0.5", "unknown")) == "172.18.0.5"
        runtime_config._overrides["proxys_confiance"] = "172.16.0.0/12"
        assert routeur_auth.ip_source(self._req("172.18.0.5", "unknown")) == "172.18.0.5"

    def test_e_pair_ipv4_mappe_reconnu_interne(self):
        runtime_config._overrides.pop("proxys_confiance", None)
        assert routeur_auth.ip_source(self._req("::ffff:172.18.0.5", "192.168.42.17")) == "192.168.42.17"
        runtime_config._overrides["proxys_confiance"] = "172.16.0.0/12"
        assert routeur_auth.ip_source(self._req("::ffff:172.18.0.5", "203.0.113.9")) == "203.0.113.9"

    def test_pas_d_en_tete_repli_pair(self):
        runtime_config._overrides.pop("proxys_confiance", None)
        assert routeur_auth.ip_source(self._req("172.18.0.5")) == "172.18.0.5"
