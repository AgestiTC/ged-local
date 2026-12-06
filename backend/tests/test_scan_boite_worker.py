"""Plan cohérence-structure, étape 15 — le rattachement de la boîte à scans sort de GET /scan/inbox."""
import pytest
import pytest_asyncio
import sqlalchemy as sa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event

from models.document import Document


@pytest_asyncio.fixture
async def client(db_session):
    from database import get_db
    from main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def test_get_inbox_n_appelle_plus_rattacher_nouveaux(client, monkeypatch):
    from services import scan_service

    async def _interdit(db):
        raise AssertionError("rattacher_nouveaux appelé depuis GET /scan/inbox")

    monkeypatch.setattr(scan_service, "rattacher_nouveaux", _interdit)
    r = await client.get("/api/scan/inbox")
    assert r.status_code == 200, r.text
    assert "scans" in r.json()


async def test_rattacher_nouveaux_utilise_un_like_sans_charger_le_document(db_session, test_engine):
    from services import runtime_config, scan_service
    runtime_config._overrides["scan_boite_chemin"] = "smb://nas/Documents/Scans_1"
    db_session.add(Document(chemin="smb://nas/Documents/Scans_1/a.pdf", nom="a", extension="pdf",
                            hash_sha256="a" * 64, statut="enriched", texte_extrait="beaucoup de texte"))
    db_session.add(Document(chemin="smb://nas/Documents/ScansX1/b.pdf", nom="b", extension="pdf",
                            hash_sha256="b" * 64, statut="enriched"))
    await db_session.flush()
    vues: list[str] = []
    event.listen(test_engine.sync_engine, "before_cursor_execute",
                 lambda c, cu, s, p, ctx, m: vues.append(s))
    assert await scan_service.rattacher_nouveaux(db_session) == 1     # `_` littéral : le voisin est ignoré
    sel = [s for s in vues if "FROM documents" in s]
    assert sel and all("texte_extrait" not in s and "tika_metadata" not in s for s in sel)
    assert any("LIKE" in s.upper() for s in sel)


async def test_rattachement_apres_synchro_ne_leve_jamais(monkeypatch):
    from services import scan_service

    async def _boom(db):
        raise RuntimeError("base indisponible")

    monkeypatch.setattr(scan_service, "rattacher_nouveaux", _boom)
    assert await scan_service.rattacher_boite_en_tache_de_fond() == 0


def test_les_handlers_de_synchro_et_de_capture_rattachent():
    import pathlib
    services = pathlib.Path(__file__).resolve().parent.parent / "services"
    # le handler de capture vit dans job_handlers_scan.py depuis le découpage (étape 14 bis)
    src = "".join((services / f).read_text(encoding="utf-8")
                  for f in ("job_handlers.py", "job_handlers_scan.py"))
    assert src.count("rattacher_boite_en_tache_de_fond") >= 2
