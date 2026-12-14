"""« La carte graphique est occupée » : message clair et rapide, sans second essai (14/12/2026)."""
import asyncio
import json
import time

import httpx
import pytest

from services import carte_occupee as co
from services import ia_echecs
from services.classement_echecs import EchecAttendu
from services.ollama_service import OllamaService


def _brancher(monkeypatch, repondre):
    """OllamaService parle à un faux serveur ; rend la liste des corps reçus."""
    recus = []

    async def route(requete: httpx.Request) -> httpx.Response:
        recus.append(json.loads(requete.content))
        return await repondre(requete)

    async def rien(*a, **k):
        return None

    monkeypatch.setattr(OllamaService, "_get_client", lambda self: httpx.AsyncClient(
        base_url="http://ia.test.invalid", transport=httpx.MockTransport(route)))
    monkeypatch.setattr(ia_echecs, "noter", rien)
    return recus


async def _lent(requete):
    await asyncio.sleep(30)
    return httpx.Response(200, json={})


async def test_sans_premier_mot_on_abandonne_vite_et_sans_rejouer(monkeypatch):
    recus = _brancher(monkeypatch, _lent)
    debut = time.monotonic()
    with pytest.raises(co.CarteOccupee, match="carte graphique est occupée") as e:
        await OllamaService().generate("x", model="m", attente_max=0.2)
    assert time.monotonic() - debut < 5 and len(recus) == 1
    assert isinstance(e.value, EchecAttendu)   # le worker affiche le message tel quel


async def test_premier_mot_arrive_la_limite_ne_s_applique_plus(monkeypatch):
    class Flux(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"response": "Bon"}\n'
            await asyncio.sleep(0.5)            # plus long que la limite : l'IA travaille, on la laisse finir
            yield b'{"response": "jour"}\n{"response": "", "done": true, "load_duration": 5}\n'

    async def repondre(requete):
        return httpx.Response(200, stream=Flux())

    recus = _brancher(monkeypatch, repondre)
    assert await OllamaService().generate("x", model="m", attente_max=0.2, num_predict=9) == "Bonjour"
    assert recus[0]["stream"] is True and recus[0]["options"]["num_predict"] == 9


async def test_flux_coupe_avant_la_fin_n_est_pas_une_reponse(monkeypatch):
    async def repondre(requete):
        return httpx.Response(200, content=b'{"response": "Bon"}\n')
    async with httpx.AsyncClient(base_url="http://ia.test.invalid", transport=httpx.MockTransport(repondre)) as c:
        with pytest.raises(RuntimeError, match="interrompue"):
            await co.generer_sans_attendre(c, {"model": "m"}, 1)


async def test_sans_attente_max_rien_ne_change(monkeypatch):
    async def repondre(requete):
        return httpx.Response(200, json={"response": "ok"})
    recus = _brancher(monkeypatch, repondre)
    assert await OllamaService().generate("x", model="m") == "ok"
    assert recus[0]["stream"] is False


def _http(code, chemin):
    req = httpx.Request("POST", "http://x.test.invalid" + chemin)
    return httpx.HTTPStatusError("boum", request=req, response=httpx.Response(code, request=req))


@pytest.mark.parametrize("exc, attendu", [
    (_http(504, "/api/generate"), True),
    (httpx.ReadTimeout("", request=httpx.Request("POST", "http://x.test.invalid/api/chat")), True),
    (_http(500, "/api/generate"), False),
    (_http(504, "/rmeta/text"), False),                     # Tika : rien à voir avec la carte graphique
    (httpx.ReadTimeout("sans requête"), False),
    (ValueError("x"), False),
    (None, False),
])
def test_seul_un_delai_de_l_ia_est_reconnu(exc, attendu):
    assert co.delai_ia_depasse(exc) is attendu


async def test_504_epuise_est_reconnu_sous_l_enveloppe_tenacity(monkeypatch):
    async def repondre(requete):
        return httpx.Response(504, request=requete)
    _brancher(monkeypatch, repondre)
    monkeypatch.setattr(OllamaService.generate.retry, "sleep", lambda s: asyncio.sleep(0))
    with pytest.raises(Exception) as e:
        await OllamaService().generate("x", model="m")
    assert co.delai_ia_depasse(e.value)


async def test_correction_de_note_limite_son_attente(monkeypatch):
    from services import runtime_config
    from services.remarkable import lecture
    vus = {}

    class Faux:
        async def generate(self, prompt, **kw):
            vus.update(kw)
            raise co.CarteOccupee()

    monkeypatch.setattr(lecture, "OllamaService", Faux)
    monkeypatch.setattr(runtime_config, "model_for", lambda u: "local")
    with pytest.raises(co.CarteOccupee):
        await lecture.proposer_correction("Réunion mardi")
    assert vus["attente_max"] == co.ATTENTE_PREMIER_MOT_S
