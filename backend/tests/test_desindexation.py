"""
Désindexation en masse (30/11/2026) : MÊME résultat que la suppression document par document de l'ORM.
Données FICTIVES. Les documents du dossier et ce que l'ORM supprimait avec eux (jobs, embeddings,
métadonnées, versions) disparaissent — aucun job orphelin ; les voisins restent intacts.
"""
import uuid

import pytest
from sqlalchemy import func, select

from models.document import Document
from models.embedding import Embedding
from models.job import Job
from models.metadata import MetadonneeIA
from models.version import Version
from services import desindexation

NAS = "smb://10.0.0.9"


async def _doc_complet(db, chemin: str) -> Document:
    d = Document(chemin=chemin, nom=chemin.rsplit("/", 1)[-1], extension="pdf", hash_sha256=uuid.uuid4().hex,
                 statut="enriched", texte_extrait="Texte fictif.")
    db.add(d)
    await db.flush()
    db.add_all([
        MetadonneeIA(document_id=d.id, categorie="Factures", entites={}),
        Embedding(document_id=d.id, chunk_index=0, chunk_text="x", embedding="[0.1]", modele_embedding="m"),
        Version(document_id=d.id, numero_version=1, hash_sha256="h"),
        Job(type="ia_embed", statut="pending", document_id=d.id),
    ])
    await db.flush()
    return d


async def _compte(db, modele, **egal) -> int:
    q = select(func.count()).select_from(modele)
    for k, v in egal.items():
        q = q.where(getattr(modele, k).is_(None) if v is None else getattr(modele, k) == v)
    return int(await db.scalar(q) or 0)


@pytest.mark.asyncio
async def test_retire_le_dossier_et_ses_dependances_pas_les_voisins(db_session):
    db = db_session
    for c in ("Factures/2025/a.pdf", "Factures/2025/b.pdf", "Factures/c.pdf", "Photos/d.pdf", "Factures-bis/e.pdf"):
        await _doc_complet(db, f"{NAS}/home/{c}")
    await db.commit()

    retires = await desindexation.retirer_dossiers(db, [f"{NAS}/home/Factures/"])
    await db.commit()
    db.expire_all()

    assert retires == 3
    restants = sorted((await db.execute(select(Document.chemin))).scalars().all())
    assert restants == [f"{NAS}/home/Factures-bis/e.pdf", f"{NAS}/home/Photos/d.pdf"]   # « Factures-bis » n'est pas dessous
    for modele in (MetadonneeIA, Embedding, Version):
        assert await _compte(db, modele) == 2                       # celles des deux voisins seulement
    assert await _compte(db, Job) == 2                              # jobs RETIRÉS, pas laissés orphelins
    assert await _compte(db, Job, document_id=None) == 0


@pytest.mark.asyncio
async def test_chemin_exact_like_echappe_et_chemin_vide(db_session):
    db = db_session
    for c in ("100%_net/a.pdf", "100xxnet/b.pdf", "seul.pdf"):
        await _doc_complet(db, f"{NAS}/{c}")
    await db.commit()

    assert await desindexation.retirer_dossiers(db, ["", "/"]) == 0          # rien : un chemin vide viserait tout
    assert await desindexation.retirer_dossiers(db, [f"{NAS}/100%_net", f"{NAS}/seul.pdf"]) == 2
    await db.commit()
    db.expire_all()
    assert (await db.execute(select(Document.chemin))).scalars().all() == [f"{NAS}/100xxnet/b.pdf"]
