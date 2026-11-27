"""Tests — pause des lots IA pendant une transcription Voxtral (27/11/2026). Aucun appel réseau."""
import pytest

from services import voxtral_pause as vp


@pytest.fixture(autouse=True)
def _propre():
    vp._reinitialiser()
    yield
    vp._reinitialiser()


def test_lecture_transcribing_prime_sur_busy():
    assert vp.transcription_en_cours({"busy": 0, "transcribing": 1}) is True
    # Entre deux morceaux : busy retombe à 0, la transcription continue → retenu.
    assert vp.transcription_en_cours({"busy": 0, "transcribing": 2, "sleeping": False}) is True
    # transcribing présent et nul : busy ne compte plus.
    assert vp.transcription_en_cours({"busy": 1, "transcribing": 0}) is False


def test_lecture_repli_sur_busy_et_reponses_douteuses():
    assert vp.transcription_en_cours({"busy": 1, "sleeping": False}) is True
    assert vp.transcription_en_cours({"busy": 0}) is False
    assert vp.transcription_en_cours(None) is False
    assert vp.transcription_en_cours({"transcribing": "?"}) is False
    assert vp.transcription_en_cours([]) is False


@pytest.mark.asyncio
async def test_proxy_injoignable_ne_retient_rien(monkeypatch):
    async def _absent():
        return None
    monkeypatch.setattr(vp, "_lire_etat", _absent)
    assert await vp.lots_retenus() is False


@pytest.mark.asyncio
async def test_etat_mis_en_cache(monkeypatch):
    appels = []

    async def _occupe():
        appels.append(1)
        return {"busy": 1, "transcribing": 1}
    monkeypatch.setattr(vp, "_lire_etat", _occupe)
    assert await vp.lots_retenus() is True
    assert await vp.lots_retenus() is True
    assert len(appels) == 1   # relu au plus toutes les RELECTURE_S


@pytest.mark.asyncio
async def test_sans_proxy_regle_aucun_appel(monkeypatch):
    monkeypatch.setattr("services.video_jobs.proxy_url", lambda: "")
    assert await vp._lire_etat() is None


@pytest.mark.asyncio
async def test_proxy_injoignable_reel(monkeypatch):
    # Port fermé en local : échec de connexion immédiat → None, sans lever.
    monkeypatch.setattr("services.video_jobs.proxy_url", lambda: "http://127.0.0.1:9")
    assert await vp._lire_etat() is None
