"""
Retirer des dossiers de l'index GED, EN MASSE (30/11/2026)
==========================================================
La route `POST /sources/{id}/deindex` supprimait document par document par l'ORM : 4 requêtes par document
(ses jobs, ses embeddings, ses métadonnées, ses versions, puis lui), soit ~50 s pour 42 857 documents.
Ici, cinq `DELETE` par dossier, quel que soit le nombre de documents.

**Même résultat qu'avant**, à la ligne près :
- les dépendances que l'ORM supprimait par ses relations `cascade="all, delete-orphan"` sont supprimées
  EXPLICITEMENT — y compris les **jobs**, dont la clé en base est `ON DELETE SET NULL` : un `DELETE` SQL
  seul les aurait laissés orphelins au lieu de les retirer ;
- le reste (liens entre documents, faits lus, pièces de mail, scans, déplacements du Rangement…) suit les
  clés étrangères de la base, `CASCADE` ou `SET NULL`, exactement comme avec l'ORM ;
- même sélection : le chemin exact, ou tout ce qui est dessous, `LIKE` ÉCHAPPÉ.

Ne touche jamais aux fichiers du NAS : seule la GED oublie.
"""
from __future__ import annotations

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from models.embedding import Embedding
from models.job import Job
from models.metadata import MetadonneeIA
from models.version import Version

# Ce que l'ORM supprimait avec le document (relations de `Document`), dans un ordre sans conflit de clés.
DEPENDANCES = (Job, Embedding, MetadonneeIA, Version)


def selection(chemin: str):
    """Les documents d'un dossier : le chemin exact, ou tout ce qui est dessous (LIKE échappé). None si vide."""
    from routers.documents import _motif_like
    f = (chemin or "").rstrip("/")
    if not f:
        return None          # un chemin vide viserait tout ce qui commence par « / »
    return or_(Document.chemin == f, Document.chemin.like(_motif_like(f + "/"), escape="\\"))


async def retirer_dossiers(db: AsyncSession, chemins: list[str]) -> int:
    """Retire de l'index les documents des dossiers donnés. Rend le nombre de documents retirés.
    Ne valide pas la transaction : l'appelant décide (la route s'appuie sur `get_db`)."""
    retires = 0
    for chemin in chemins:
        filtre = selection(chemin)
        if filtre is None:
            continue
        ids = select(Document.id).where(filtre).scalar_subquery()
        for modele in DEPENDANCES:
            await db.execute(delete(modele).where(modele.document_id.in_(ids)).execution_options(synchronize_session=False))
        r = await db.execute(delete(Document).where(filtre).execution_options(synchronize_session=False))
        retires += r.rowcount or 0
    return retires
