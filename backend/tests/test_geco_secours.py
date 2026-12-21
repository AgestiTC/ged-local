"""Tests — relais vers IA GECO quand la carte de PC-GAME est saturée (services/geco_secours.py). Rien sur le réseau."""

import json
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker
from tenacity import RetryError

from services import bascule_geco, geco_secours, modeles_externes, runtime_config
from services.ollama_service import ErreurGeco, OllamaService, usage_ia

GECO = "geco/modele-fictif"


@pytest.fixture
def pile(monkeypatch):
    """Ollama local et GECO simulés. `pile.local` = suite des réponses locales (statut, ou texte)."""
    class Pile:
        local: list = []
        geco = 200
        appels: list = []
        traces: list = []
        pret = True
        permis = True
    Pile.local, Pile.appels, Pile.traces = [], [], []

    def route_locale(req: httpx.Request) -> httpx.Response:
        Pile.appels.append(("local", req.url.path, req.headers.get("X-AI-Sortie")))
        r = Pile.local.pop(0)
        if isinstance(r, int):
            return httpx.Response(r, json={"error": "sature"})
        corps = {"response": r, "message": {"content": r}, "done": True}
        return httpx.Response(200, content=json.dumps(corps) + "\n")

    def route_geco(req: httpx.Request) -> httpx.Response:
        Pile.appels.append(("geco", req.url.path, json.loads(req.content)["model"]))
        if Pile.geco != 200:
            return httpx.Response(Pile.geco, json={})
        return httpx.Response(200, json={"choices": [{"message": {"content": "réponse GECO"}}]})

    def client(route):
        return httpx.AsyncClient(base_url="http://ia.test.invalid", transport=httpx.MockTransport(route))

    async def tracer(*a, **kw):
        Pile.traces.append(kw["detail"])

    monkeypatch.setattr(OllamaService, "_get_client", lambda self: client(route_locale))
    monkeypatch.setattr(OllamaService, "_client_geco", lambda self, delai, usage: client(route_geco))
    monkeypatch.setattr("services.audit.emit_strict", tracer)
    monkeypatch.setattr("services.ia_echecs.noter", AsyncMock())
    monkeypatch.setattr("services.ollama_service.authentification_en_base", AsyncMock(return_value=True))
    monkeypatch.setattr("services.ollama_service.destination_en_base", AsyncMock(return_value="local"))
    monkeypatch.setattr(bascule_geco, "geco_pret", AsyncMock(side_effect=lambda: Pile.pret))
    monkeypatch.setattr(geco_secours, "permis_en_base", AsyncMock(side_effect=lambda: Pile.permis))
    monkeypatch.setattr(geco_secours, "_annoncer", AsyncMock())
    monkeypatch.setattr(OllamaService.generate.retry, "wait", lambda *_: 0)
    runtime_config._overrides["geco_modele"] = GECO
    return Pile


async def _appeler(voie: str) -> str:
    s = OllamaService()
    if voie == "generate":
        return await s.generate("x", model="local")
    flux = s.generate_stream("x", model="local") if voie == "stream" else s.chat_stream([{"role": "user", "content": "x"}], model="local")
    return "".join([m async for m in flux])


VOIES = pytest.mark.parametrize("voie", ["generate", "stream", "chat"])


@VOIES
@pytest.mark.parametrize("statut", [502, 503, 504])
@pytest.mark.asyncio
async def test_carte_saturee_la_demande_part_chez_geco_une_seule_fois(pile, voie, statut):
    pile.local = [statut]
    with geco_secours.ouvrir("/api/test") as secours:
        assert await _appeler(voie) == "réponse GECO"
    assert secours.utilise
    assert [a[0] for a in pile.appels] == ["local", "geco"]
    assert pile.appels[0][2] == "geco-si-besoin" and pile.appels[1][2] == GECO
    assert pile.traces[0]["motif"] == ("pc_game_injoignable" if statut == 502 else "carte_saturee") and pile.traces[0]["origine"] == "/api/test"


@VOIES
@pytest.mark.asyncio
async def test_carte_libre_rien_ne_sort(pile, voie):
    pile.local = ["bonjour"]
    with geco_secours.ouvrir("/api/test") as secours:
        assert await _appeler(voie) == "bonjour"
    assert not secours.utilise and not pile.traces


@VOIES
@pytest.mark.asyncio
async def test_sans_autorisation_rien_ne_sort_ni_en_tete(pile, voie):
    """Traitement de fond, autre compte, courrier, modèle choisi : aucun relais ouvert."""
    pile.local = [503, 503]
    with pytest.raises((httpx.HTTPStatusError, RetryError)):
        await _appeler(voie)
    assert all(a[0] == "local" and a[2] is None for a in pile.appels)


@VOIES
@pytest.mark.asyncio
async def test_geco_indisponible_on_redemande_en_local_sans_refus_rapide(pile, voie):
    pile.local, pile.pret = [503, "bonjour"], False
    with geco_secours.ouvrir("/api/test"):
        assert await _appeler(voie) == "bonjour"
    assert [a[2] for a in pile.appels] == ["geco-si-besoin", None]


@VOIES
@pytest.mark.asyncio
async def test_interrupteur_coupe_rien_ne_sort(pile, voie):
    pile.local, pile.permis = [503, "bonjour"], False
    with geco_secours.ouvrir("/api/test"):
        assert await _appeler(voie) == "bonjour"
    assert all(a[0] == "local" for a in pile.appels)


@pytest.mark.asyncio
async def test_usage_de_fond_et_image_jamais_relayes(pile):
    pile.local = [503] * 4
    with geco_secours.ouvrir("/api/test"):
        with usage_ia("enrichissement"), pytest.raises((httpx.HTTPStatusError, RetryError)):
            await _appeler("generate")
        with pytest.raises((httpx.HTTPStatusError, RetryError)):
            await OllamaService().generate("x", model="local", images=["aa"])
    assert all(a[0] == "local" and a[2] is None for a in pile.appels)


@pytest.mark.asyncio
async def test_echec_geco_n_est_pas_rejoue(pile):
    pile.local, pile.geco = [503], 500
    with geco_secours.ouvrir("/api/test"), pytest.raises(ErreurGeco):
        await _appeler("generate")
    assert [a[0] for a in pile.appels] == ["local", "geco"]


@pytest.mark.asyncio
async def test_erreur_ordinaire_pas_relayee(pile):
    pile.local = [400, 400]
    with geco_secours.ouvrir("/api/test"), pytest.raises((httpx.HTTPStatusError, RetryError)):
        await _appeler("generate")
    assert all(a[0] == "local" for a in pile.appels)


class TestQuiEstRelaye:
    @pytest.fixture(autouse=True)
    def base(self, monkeypatch):
        from services import audit
        runtime_config._overrides["geco_modele"] = GECO
        self.role = "admin"
        monkeypatch.setattr(audit, "role_courant", lambda: self.role)
        monkeypatch.setattr(audit, "auteur_courant", lambda: "personne-fictive")
        monkeypatch.setattr(modeles_externes, "_installes", AsyncMock(return_value=["llama3.1:latest"]))
        monkeypatch.setattr(runtime_config, "model_candidates", AsyncMock(return_value=["llama3.1:latest"]))

    async def _secours(self, demande=None) -> bool:
        return (await modeles_externes.resoudre_modele_interactif(demande)).secours

    @pytest.mark.asyncio
    async def test_admin_en_auto_seulement(self):
        assert await self._secours()
        assert not await self._secours("llama3.1:latest")
        self.role = "utilisateur"
        assert not await self._secours()

    @pytest.mark.asyncio
    async def test_interrupteur_ou_modele_absent(self):
        runtime_config._overrides["geco_bascule_auto"] = "false"
        assert not await self._secours()
        runtime_config._overrides.update(geco_bascule_auto="true", geco_modele="")
        assert not await self._secours()

    @pytest.mark.asyncio
    async def test_rapport_relayable_courrier_jamais(self):
        from routers import generate
        assert (await generate._resoudre_complet(None)).secours
        assert not (await generate._resoudre_courrier(None)).secours

    def test_job(self):
        ok = {"secours_geco": True, "proprietaire_role": "admin", "proprietaire": "p"}
        f = modeles_externes.secours_du_job
        assert f("rapport", ok)
        assert not f("ia_enrich", ok)
        assert not f("rapport", {**ok, "proprietaire_role": "utilisateur"})
        assert not f("rapport", {**ok, "proprietaire": "jeton:x"})
        assert not f("rapport", {**ok, "secours_geco": None})


@pytest.mark.asyncio
async def test_permis_en_base(db_session, monkeypatch):
    monkeypatch.setattr("database.AsyncSessionLocal", async_sessionmaker(db_session.bind, expire_on_commit=False))
    lire = geco_secours.permis_en_base
    assert await lire()
    await runtime_config.set_many(db_session, {"ia_bascule_releves": bascule_geco.REFUS})
    await db_session.commit()
    assert not await lire()     # « IA LOCAL » cliqué pendant une bascule : on reste local
    await runtime_config.set_many(db_session, {"ia_bascule_releves": "", "geco_bascule_auto": "false"})
    await db_session.commit()
    assert not await lire()
