"""
Tests — audit du 28/09/2026, H6 (scans qui gelaient l'API) et H7 (Synology)
==========================================================================
"""


import httpx
import pytest
from config import get_settings
from httpx import ASGITransport, AsyncClient

from services.connectors import synology

# ─── H6 / M3 : l'ancien scan disque des doublons ─────────────────────────────────────
# Retiré à l'étape 6 du plan rangement : `GET /api/duplicates` lit l'inventaire et ne parcourt plus
# rien. Ses deux tests (API vive pendant le scan, dossier démonté ≠ « aucun doublon ») sont remplacés
# dans `test_inventaire_copies.py` (pas de base d'inventaire → 503, jamais une liste vide).


@pytest.mark.asyncio
async def test_un_refus_d_extension_dit_lesquelles_sont_acceptees(db_session):
    """« Extension refusée » sans alternative : deux allers-retours perdus pendant la mesure E5."""
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.post("/api/upload", files=[("files", ("notes.md", b"# test", "text/markdown"))])
    finally:
        app.dependency_overrides.clear()
    rejet = next(x for x in r.json()["jobs"] if x.get("statut") == "rejeté")
    assert "acceptées" in rejet["raison"] and "docx" in rejet["raison"]


# ─── H7 : Synology — certificat vérifié hors LAN, mot de passe hors de l'URL ──────────

@pytest.mark.parametrize("url, verifie", [
    ("https://192.168.1.20:5001", False),           # LAN : auto-signé toléré
    ("https://10.0.0.5:5001", False),
    ("https://172.20.0.2:5001", False),
    ("https://127.0.0.1:5001", False),
    ("https://nas.local:5001", False),
    ("https://monnas.synology.me:5001", True),       # DDNS public : vérifié
    ("https://monnas.direct.quickconnect.to:5001", True),
    ("https://81.250.10.20:5001", True),             # IP publique (relais) : vérifié
])
def test_politique_de_certificat(url, verifie, monkeypatch):
    monkeypatch.setattr(get_settings(), "synology_tls_non_verifie", "")
    assert synology._verifier_tls(url) is verifie


def test_echappatoire_explicite(monkeypatch):
    monkeypatch.setattr(get_settings(), "synology_tls_non_verifie", "1")
    assert synology._verifier_tls("https://monnas.synology.me:5001") is False


@pytest.mark.asyncio
async def test_le_mot_de_passe_ne_passe_plus_par_l_url(monkeypatch):
    vues: list[httpx.Request] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        vues.append(requete)
        return httpx.Response(200, json={"success": True, "data": {"sid": "SID42"}})

    vrai = httpx.AsyncClient
    # Le connecteur passe son transport gardé (2 bis) : on le REMPLACE par le faux serveur.
    monkeypatch.setattr(synology.httpx, "AsyncClient",
                        lambda *a, **k: vrai(*a, **{**k, "transport": httpx.MockTransport(repondre)}))
    sid = await synology._login("https://192.168.1.20:5001", "admin", "S3cr3t!")

    assert sid == "SID42"
    requete = vues[0]
    assert requete.method == "POST"
    assert "S3cr3t" not in str(requete.url)
    assert b"passwd=S3cr3t%21" in requete.content


@pytest.mark.asyncio
async def test_un_certificat_refuse_le_dit_clairement(monkeypatch):
    def refuser(requete):
        raise httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")

    vrai = httpx.AsyncClient
    monkeypatch.setattr(synology.httpx, "AsyncClient",
                        lambda *a, **k: vrai(*a, **{**k, "transport": httpx.MockTransport(refuser)}))
    with pytest.raises(synology.SynologyError, match="Certificat TLS non vérifiable"):
        await synology._login("https://monnas.synology.me:5001", "admin", "x")
