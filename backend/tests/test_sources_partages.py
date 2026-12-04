"""Tests — plan partages NAS, étape 3 (04/12/2026) : `source_partages` rempli DEPUIS L'INDEX, rattaché à la
source qui lit l'hôte aujourd'hui (la plus ancienne source GED), sans jamais écraser un réglage, idempotent,
aucune fiche touchée. Données fictives."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from models.document import Document
from models.job import Job
from models.source import Source, SourcePartage
from services.sources_partages import lignes_a_creer, remplir_depuis_index

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


class TestLignesACreer:
    def test_la_plus_ancienne_source_ged_de_l_hote_lit_le_partage(self):
        a, b = uuid.uuid4(), uuid.uuid4()
        lignes = lignes_a_creer({("nas", "homes"), ("nas", "music"), ("autre", "x"), ("nas", "")},
                                [{"id": a, "hote": "nas"}, {"id": b, "hote": "nas"}],
                                {(str(a), "music"): T0}, existantes=set())
        assert [(lg["source_id"], lg["partage"], lg["suivi"], lg["dernier_sync"]) for lg in lignes] == [
            (a, "homes", True, None), (a, "music", True, T0)], "hôte sans source GED et partage vide ignorés"

    def test_une_ligne_existante_n_est_jamais_recree(self):
        a = uuid.uuid4()
        assert lignes_a_creer({("nas", "homes")}, [{"id": a, "hote": "nas"}], {}, {(str(a), "homes")}) == []


async def _source(db, libelle, usage="ged", age=0) -> Source:
    s = Source(libelle=libelle, type="smb", hote="192.168.42.200", identifiant=libelle, usage=usage,
               created_at=T0 - timedelta(days=age))
    db.add(s)
    await db.flush()
    return s


@pytest.mark.asyncio
async def test_rempli_depuis_l_index_sans_rien_ecraser(db_session):
    await _source(db_session, "svc-rangement", usage="rangement", age=30)
    tom = await _source(db_session, "Tom", age=20)
    await _source(db_session, "svc-ged", age=1)
    for i, ch in enumerate(["homes/Tom/a.pdf", "homes/MLB/b.pdf", "music/x.mp3", "photo/IMG.jpg"]):
        db_session.add(Document(chemin=f"smb://192.168.42.200/{ch}", nom=ch.rsplit("/", 1)[1], extension="pdf",
                                hash_sha256=str(i) * 64))
    db_session.add(Document(chemin="/app/documents/local.pdf", nom="local.pdf", extension="pdf", hash_sha256="9" * 64))
    db_session.add_all([
        Job(type="sync_source", statut="completed", parametres={"source_id": str(tom.id), "partage": "music"},
            completed_at=T0),
        Job(type="sync_source", statut="completed", parametres={"source_id": str(tom.id), "partage": "music"},
            completed_at=T0 + timedelta(hours=1)),
        Job(type="sync_source", statut="failed", parametres={"source_id": str(tom.id), "partage": "photo"},
            completed_at=T0 + timedelta(hours=2)),
    ])
    # Un réglage déjà fait (photo : plus suivi) ne doit pas être écrasé.
    db_session.add(SourcePartage(source_id=tom.id, partage="photo", suivi=False))
    await db_session.flush()

    assert await remplir_depuis_index(db_session) == 2
    assert await remplir_depuis_index(db_session) == 0, "idempotent"
    lignes = {p.partage: p for p in (await db_session.execute(select(SourcePartage))).scalars().all()}
    assert set(lignes) == {"homes", "music", "photo"}
    assert {p.source_id for p in lignes.values()} == {tom.id}, \
        "la source du Rangement et la source GED plus récente ne lisent pas ces partages"
    assert lignes["homes"].suivi and lignes["music"].suivi and not lignes["photo"].suivi
    assert lignes["music"].dernier_sync.replace(tzinfo=timezone.utc) == T0 + timedelta(hours=1), \
        "dernière synchro RÉUSSIE"
    assert lignes["homes"].dernier_sync is None and lignes["music"].profil == "complet"
    assert lignes["music"].etat == "ok"
