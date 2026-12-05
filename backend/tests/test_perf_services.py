"""
Tests — plan de performance du 29/09/2026 (docs/plan-perf-2026-09.md)
====================================================================
Étape 4 : `/api/system/services` interroge ses six services EN PARALLÈLE.
Enchaînées, les sondes coûtaient ~2,6 s en prod ; en parallèle, la plus lente seulement.
"""

import asyncio
import time
from unittest.mock import patch

import pytest
from config import get_settings
from httpx import ASGITransport, AsyncClient

LENTEUR = 0.3


async def _lent_true(*_a, **_k) -> bool:
    await asyncio.sleep(LENTEUR)
    return True


async def _lent_ok(*_a, **_k) -> str:
    await asyncio.sleep(LENTEUR)
    return "ok"


@pytest.mark.asyncio
async def test_les_sondes_de_services_partent_en_parallele():
    from main import app

    with patch("routers.system_services.TikaService.check_health", _lent_true), \
         patch("routers.system_services._etat_service", _lent_ok), \
         patch("services.clamav_service.check_health", _lent_true), \
         patch("services.bookstack_service.BookStackService.configured", True), \
         patch("services.bookstack_service.BookStackService.check_health", _lent_true), \
         patch("services.transcription_service.is_enabled", lambda: True), \
         patch("services.transcription_service.check_health", _lent_true):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            debut = time.perf_counter()
            r = await c.get("/api/system/services")
            duree = time.perf_counter() - debut

    assert r.status_code == 200
    corps = r.json()
    assert all(corps[s]["ok"] for s in ("tika", "ollama", "clamav", "bookstack", "transcription"))
    assert corps["ollama"]["etat"] == "ok"
    # Six sondes de 0,3 s : 1,8 s en série. En parallèle, ~0,3 s (marge pour une CI lente).
    assert duree < 3 * LENTEUR, f"sondes enchaînées ? {duree:.2f} s"


@pytest.mark.asyncio
async def test_une_sonde_bloquee_ne_condamne_pas_les_autres(monkeypatch):
    """09/10/2026 : Voxtral arrêté → sonde de 30 s → délai du navigateur → TOUS les voyants rouges."""
    from main import app

    async def _bloquee(*_a, **_k) -> bool:
        await asyncio.sleep(30)
        return True

    monkeypatch.setattr("routers.system_services.SONDE_DELAI_MAX_S", 0.5)
    with patch("routers.system_services.TikaService.check_health", _lent_true), \
         patch("routers.system_services._etat_service", _lent_ok), \
         patch("services.clamav_service.check_health", _lent_true), \
         patch("services.bookstack_service.BookStackService.configured", True), \
         patch("services.bookstack_service.BookStackService.check_health", _lent_true), \
         patch("services.transcription_service.is_enabled", lambda: True), \
         patch("services.transcription_service.check_health", _bloquee):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            debut = time.perf_counter()
            r = await c.get("/api/system/services")
            duree = time.perf_counter() - debut

    corps = r.json()
    assert duree < 3, f"la sonde bloquée a retenu la réponse : {duree:.2f} s"
    assert corps["transcription"]["ok"] is False
    assert all(corps[s]["ok"] for s in ("tika", "ollama", "clamav", "bookstack"))


@pytest.mark.asyncio
async def test_sonde_transcription_injoignable_abandonne_au_premier_refus(monkeypatch):
    """Serveur injoignable : un seul essai, pas un par chemin (3 × 10 s en prod)."""
    import httpx

    from services import transcription_service

    essais: list[str] = []

    def refuser(requete: httpx.Request) -> httpx.Response:
        essais.append(requete.url.path)
        raise httpx.ConnectError("refusé", request=requete)

    vrai_client = httpx.AsyncClient
    monkeypatch.setattr(transcription_service, "_base_url", lambda: "http://voxtral:8011")
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: vrai_client(transport=httpx.MockTransport(refuser), **kw))
    assert await transcription_service.check_health() is False
    assert essais == ["/voxtral/state"]


@pytest.mark.asyncio
async def test_chaque_reponse_porte_sa_duree_serveur():
    """Étape 6 : Server-Timing, pour lire la part serveur dans le navigateur (onglet Timing)."""
    import re

    from main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/api/version")
    assert re.fullmatch(r"app;dur=\d+\.\d", r.headers["Server-Timing"])


@pytest.mark.asyncio
@pytest.mark.parametrize("jours, restants", [("0", 3), ("", 3), ("abc", 3), ("30", 2)])
async def test_conservation_du_journal_d_audit(db_session, test_engine, monkeypatch, jours, restants):
    """Étape 7 : 0 (défaut) garde TOUT ; N supprime ce qui a plus de N jours, et seulement ça."""
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from models.audit import AuditEvent
    from services import job_worker, runtime_config

    maintenant = datetime.now(timezone.utc)
    for age in (1, 29, 45):
        db_session.add(AuditEvent(acteur="worker", action="enrich", statut="success",
                                  created_at=maintenant - timedelta(days=age)))
    await db_session.commit()

    monkeypatch.setitem(runtime_config._overrides, "audit_retention_jours", jours)
    with patch("services.job_worker.AsyncSessionLocal",
               async_sessionmaker(test_engine, expire_on_commit=False)):
        supprimes = await job_worker._purger_audit_ancien()

    reste = (await db_session.execute(select(func.count()).select_from(AuditEvent))).scalar_one()
    assert reste == restants and supprimes == 3 - restants


@pytest.mark.asyncio
async def test_la_sonde_ollama_se_nomme_aupres_de_la_passerelle(monkeypatch):
    """Sans `X-AI-Project`, l'AIGUILLEUR comptait 518 sondes anonymes par nuit (29/09/2026)."""
    import httpx

    from routers.system_services import _etat_service
    from services.ollama_service import entetes_projet

    monkeypatch.setattr(get_settings(), "ai_project", "ged-local")
    recues: list[httpx.Request] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        recues.append(requete)
        return httpx.Response(200, json={"models": []})

    vrai_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: vrai_client(transport=httpx.MockTransport(repondre), **kw))
    assert await _etat_service("http://passerelle:21450", "/api/tags", headers=entetes_projet()) == "ok"
    assert recues[0].headers["X-AI-Project"] == "ged-local"


def _serveur(monkeypatch, routes: dict):
    """Serveur de transcription simulé : chemin → (code, corps JSON) ; chemin absent = 404."""
    import httpx

    from services import transcription_service

    essais: list[str] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        essais.append(requete.url.path)
        code, corps = routes.get(requete.url.path, (404, {}))
        if code == "lent":
            raise httpx.ReadTimeout("trop lent", request=requete)
        return httpx.Response(code, json=corps)

    vrai_client = httpx.AsyncClient
    monkeypatch.setattr(transcription_service, "_base_url", lambda: "http://192.0.2.1:8012")
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: vrai_client(transport=httpx.MockTransport(repondre), **kw))
    return essais


@pytest.mark.asyncio
@pytest.mark.parametrize("etat, attendu", [
    ({"sleeping": True, "busy": 0, "idle_s": 9}, True),     # en veille : se réveille à la demande
    ({"sleeping": False, "busy": 1, "idle_s": 0}, True),
    ({"sleeping": None, "busy": 0, "idle_s": 0}, False),    # vLLM injoignable derrière le proxy
])
async def test_proxy_voxtral_juge_sur_son_etat_sans_v1_models(monkeypatch, etat, attendu):
    """20/11/2026 : `/v1/models` du proxy attendait une passerelle Ollama injoignable → pastille rouge à tort."""
    from services import transcription_service

    essais = _serveur(monkeypatch, {"/voxtral/state": (200, etat), "/v1/models": ("lent", None)})
    assert await transcription_service.check_health() is attendu
    assert essais == ["/voxtral/state"]


@pytest.mark.asyncio
async def test_autre_serveur_sans_etat_voxtral_sonde_comme_avant(monkeypatch):
    from services import transcription_service

    essais = _serveur(monkeypatch, {"/v1/models": (200, {"data": []})})
    assert await transcription_service.check_health() is True
    assert essais == ["/voxtral/state", "/v1/models"]
