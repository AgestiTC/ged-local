"""
Refus définitifs de Tika (09/12/2026)
=====================================
Tika 4 répond 413 `{"status":"PAYLOAD_LIMIT_EXCEEDED"}` quand le texte extrait d'un fichier dépasse sa
limite (archive pleine de texte…). Avant : 3 envois du même fichier (jusqu'à 3 Go) et un message
illisible « RetryError[…HTTPStatusError] » ; Tika gardait chaque envoi refusé dans son /tmp (103 Go).
Ici : un refus 4xx n'est JAMAIS retenté et donne un message lisible ; un 5xx reste retenté ; le
rattrapage de nuit ne renvoie plus un fichier que Tika refusera toujours.
Fichiers 100 % fictifs ; Tika simulé (aucun appel réseau).
"""
import uuid
from pathlib import Path

import httpx
import pytest

from models.document import Document
from services import rattrapage_nuit as rn
from services import tika_service
from services.tika_service import PREFIXE_REFUS_TIKA, TikaRefus, TikaService


class _TikaSimule:
    """Remplace `_envoyer` : compte les envois et rend la réponse voulue."""

    def __init__(self, reponse: httpx.Response):
        self.reponse = reponse
        self.envois = 0

    async def __call__(self, chemin, file_path, accept):
        self.envois += 1
        return self.reponse


def _reponse(code: int, **kw) -> httpx.Response:
    return httpx.Response(code, request=httpx.Request("PUT", "http://tika.test/rmeta/text"), **kw)


@pytest.fixture
def fichier(tmp_path) -> Path:
    f = tmp_path / "archive-fictive.zip"
    f.write_bytes(b"PK fictif")
    return f


async def _pas_d_attente(_secondes):
    return None


@pytest.fixture(autouse=True)
def _sans_attente(monkeypatch):
    """Ni verrou en base ni attente entre deux essais : seul le nombre d'envois compte ici."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def libre():
        yield

    monkeypatch.setattr(tika_service, "_verrou_tika", libre)
    for nom in ("extract_metadata", "extract_text"):
        monkeypatch.setattr(getattr(TikaService, nom).retry, "sleep", _pas_d_attente)


class TestRefusDefinitif:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("methode", ["extract_metadata", "extract_text"])
    async def test_413_un_seul_envoi_et_message_lisible(self, fichier, methode):
        service = TikaService()
        tika = _TikaSimule(_reponse(413, json={"status": "PAYLOAD_LIMIT_EXCEEDED"}))
        service._envoyer = tika
        with pytest.raises(TikaRefus) as exc:
            await getattr(service, methode)(fichier)
        assert tika.envois == 1
        message = str(exc.value)
        assert message.startswith(PREFIXE_REFUS_TIKA)
        assert "HTTP 413" in message and "trop volumineux" in message
        assert "RetryError" not in message

    @pytest.mark.asyncio
    async def test_autre_4xx_aussi_sans_nouvel_essai(self, fichier):
        service = TikaService()
        tika = _TikaSimule(_reponse(422, text="Unprocessable"))
        service._envoyer = tika
        with pytest.raises(TikaRefus, match="HTTP 422"):
            await service.extract_metadata(fichier)
        assert tika.envois == 1

    @pytest.mark.asyncio
    async def test_5xx_reste_retente_trois_fois(self, fichier):
        service = TikaService()
        tika = _TikaSimule(_reponse(503, text="Tika redémarre"))
        service._envoyer = tika
        with pytest.raises(Exception):
            await service.extract_metadata(fichier)
        assert tika.envois == 3

    @pytest.mark.asyncio
    async def test_reponse_correcte_inchangee(self, fichier):
        service = TikaService()
        service._envoyer = _TikaSimule(_reponse(200, json=[{"X-TIKA:content": "Texte fictif"}]))
        assert await service.extract_metadata(fichier) == [{"X-TIKA:content": "Texte fictif"}]


async def _doc(db, nom, erreur) -> Document:
    d = Document(chemin=f"/fictif/{nom}", nom=nom, extension="zip", hash_sha256=f"h-{uuid.uuid4().hex[:8]}",
                 statut="error", texte_extrait="", erreur=erreur)
    db.add(d)
    await db.flush()
    return d


class TestRattrapageDeNuit:
    @pytest.mark.asyncio
    async def test_un_refus_definitif_n_est_plus_renvoye_chaque_semaine(self, db_session):
        from sqlalchemy import select

        from models.job import Job
        refuse = await _doc(db_session, "trop-gros.zip",
                            f"{PREFIXE_REFUS_TIKA} : le texte extrait dépasse la limite de Tika (HTTP 413).")
        panne = await _doc(db_session, "tika-coupe.zip", "Tika injoignable")
        sans_message = await _doc(db_session, "inconnu.zip", None)
        await db_session.commit()

        bilan = await rn.executer(db_session, plafond=100)
        await db_session.commit()

        repris = {j.document_id for j in (await db_session.execute(
            select(Job).where(Job.type == "ia_contenu"))).scalars().all()}
        assert bilan["erreurs"] == 2
        assert repris == {panne.id, sans_message.id}
        assert refuse.id not in repris
