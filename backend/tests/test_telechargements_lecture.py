"""
SeedMover piloté par Matothèque — étape 3, l'écran Téléchargements en lecture. Le faux SeedMover répond avec
l'enveloppe du vrai ({"ok": true, "data": …}). Données FICTIVES.
"""
import httpx
import pytest

from services.telechargements import client as sm_client
from tests.test_telechargements_connexion import COMPTE, MDP, URL, FauxSeedMover, _regler, api  # noqa: F401

CONNEXIONS = [
    {"id": "sb", "name": "Seedbox", "kind": "sftp", "root_path": "/", "readonly": True,
     "extra": {"host": "hote-fictif", "user": "compte-fictif"}},
    {"id": "nas", "name": "NAS", "kind": "local", "root_path": "/mnt", "readonly": False, "extra": {}},
]
T = {"id": 7, "src_conn": "sb", "src_path": "/films/X", "dst_conn": "nas", "dst_path": "/Films/X", "name": "X",
     "status": "running", "enqueued_at": "2026-12-16 10:00:00", "started_at": "2026-12-16 10:01:00",
     "finished_at": None, "bytes_done": 50, "bytes_total": 200, "error": None}
REGLE = {"id": 1, "name": "Films", "enabled": True, "source_conn": "sb", "source_subfolder": "films",
         "name_regex": ".*", "min_size_mb": None, "max_size_mb": None, "dest_conn": "nas", "dest_root": "/Films",
         "strategy": "flat", "on_existing": "skip", "created_at": "2026-12-01", "seen_count": 3}


class FauxAvecDonnees(FauxSeedMover):
    def __init__(self) -> None:
        super().__init__()
        self.panne = False

    def __call__(self, req: httpx.Request) -> httpx.Response:
        rep = super().__call__(req)
        if rep.status_code != 200 or not req.url.path.startswith("/api/") or req.url.path == "/api/version":
            return rep
        if self.panne:
            return httpx.Response(500, json={"ok": False, "error": "base verrouillée", "code": "INTERNAL"})
        data = {"/api/connections": CONNEXIONS, "/api/queue": {"paused": False, "transfers": [T]},
                "/api/history": {"limit": 50, "offset": 0, "transfers": [{**T, "id": 6, "status": "error",
                                                                          "error": "disque plein"}]},
                "/api/auto-download/rules": [REGLE]}[req.url.path]
        return httpx.Response(200, json={"ok": True, "data": data})


@pytest.fixture
def faux(monkeypatch):
    f = FauxAvecDonnees()
    monkeypatch.setattr(sm_client, "TRANSPORT", httpx.MockTransport(f))
    return f


@pytest.mark.asyncio
async def test_non_reglee(api):
    assert (await api.get("/api/telechargements/etat")).json() == {"reglee": False}


@pytest.mark.asyncio
async def test_etat_lu_et_remis_en_forme(api, faux):
    await _regler(api)
    r = (await api.get("/api/telechargements/etat")).json()
    assert r["erreur"] is None and r["en_pause"] is False
    assert r["file"][0] | {} == {**r["file"][0], "nom": "X", "statut": "running", "source": "Seedbox",
                                  "destination": "NAS", "octets_faits": 50, "octets_total": 200}
    assert r["historique"][0]["erreur"] == "disque plein"
    assert r["regles"] == [{"id": 1, "nom": "Films", "active": True, "source": "Seedbox › films", "filtre": ".*",
                            "destination": "NAS › /Films", "si_existe": "skip", "deja_vus": 3,
                            "source_conn": "sb", "sous_dossier": "films", "dest_conn": "nas", "dest_root": "/Films",
                            "strategie": "flat"}]
    # Rien de `extra` (hôte, compte de la seedbox) ne sort de Matothèque.
    assert "hote-fictif" not in str(r) and "compte-fictif" not in str(r)
    assert faux.connexions == 1


@pytest.mark.asyncio
async def test_session_reutilisee_entre_deux_lectures(api, faux):
    await _regler(api)
    await api.get("/api/telechargements/etat")
    await api.get("/api/telechargements/etat")
    assert faux.connexions == 1                     # la limite de 5 connexions par minute tient


@pytest.mark.asyncio
async def test_panne_dite_sans_erreur_http(api, faux):
    await _regler(api)
    faux.panne = True
    rep = await api.get("/api/telechargements/etat")
    assert rep.status_code == 200
    assert rep.json()["erreur"] == "SeedMover : base verrouillée"


@pytest.mark.asyncio
async def test_mauvais_mot_de_passe(api, faux):
    await _regler(api, secret="faux-mot-de-passe")
    r = (await api.get("/api/telechargements/etat")).json()
    assert r["etat_connexion"] == "refuse" and "file" not in r


@pytest.mark.asyncio
async def test_enveloppe_refus_dechiffree(faux):
    async with sm_client.ClientSeedMover(URL, mode="compte", compte=COMPTE, secret=MDP) as sm:
        faux.panne = True
        with pytest.raises(sm_client.ErreurSeedMover, match="base verrouillée"):
            await sm.appeler("GET", "/api/queue")
