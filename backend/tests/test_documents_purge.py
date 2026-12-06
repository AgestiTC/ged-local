"""Plan de purge des doublons (service) : même hash ou même chemin, on garde le mieux enrichi."""
from datetime import datetime, timedelta, timezone

import pytest

from models.document import Document
from services import documents_purge


def _doc(nom, h, chemin, statut, age=0):
    return Document(nom=nom, chemin=chemin, extension="pdf", hash_sha256=h, statut=statut,
                    created_at=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=age))


def test_meilleur_prefere_le_statut_puis_le_plus_recent():
    a = _doc("a", "h", "/a", "extracted", 5)
    b = _doc("b", "h", "/b", "enriched", 1)
    c = _doc("c", "h", "/c", "enriched", 3)
    assert documents_purge.meilleur([a, b, c]) is c


@pytest.mark.asyncio
async def test_calcul_purge_groupes_par_hash_et_par_chemin(db_session):
    db_session.add_all([
        _doc("fiche-a", "H1", "/x/a.pdf", "enriched", 2), _doc("fiche-b", "H1", "/y/a.pdf", "error", 1),
        _doc("seul", "H2", "/x/seul.pdf", "enriched"),
        _doc("rescan-1", "H3", "/z/r.pdf", "pending", 1), _doc("rescan-2", "H4", "/z/r.pdf", "extracted", 2),
    ])
    await db_session.commit()
    a_supprimer, groupes = await documents_purge.calcul_purge(db_session)
    assert sorted(d.nom for d in a_supprimer.values()) == ["fiche-b", "rescan-1"]
    assert sorted(g["type"] for g in groupes) == ["chemin", "hash"]
    g_hash = next(g for g in groupes if g["type"] == "hash")
    assert g_hash["garder"]["nom"] == "fiche-a" and g_hash["supprimer"] == [{"nom": "fiche-b", "chemin": "/y/a.pdf"}]


@pytest.mark.asyncio
async def test_calcul_purge_base_vide(db_session):
    assert await documents_purge.calcul_purge(db_session) == ({}, [])
