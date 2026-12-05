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

from sqlalchemy import delete, or_, select, text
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
    from utils.sql_like import commence_par
    f = (chemin or "").rstrip("/")
    if not f:
        return None          # un chemin vide viserait tout ce qui commence par « / »
    return or_(Document.chemin == f, commence_par(Document.chemin, f + "/"))


async def retirer_dossiers(db: AsyncSession, chemins: list[str]) -> int:
    """Retire de l'index les documents des dossiers donnés. Rend le nombre de documents retirés.
    Ne valide pas la transaction : l'appelant décide (la route s'appuie sur `get_db`)."""
    retires = 0
    for chemin in chemins:
        filtre = selection(chemin)
        if filtre is None:
            continue
        retires += await retirer_selection(db, filtre)
    return retires


async def retirer_selection(db: AsyncSession, filtre) -> int:
    """Retire de l'index les documents que `filtre` (condition SQL sur `Document`) désigne, avec leurs
    dépendances, en cinq `DELETE` — quel que soit leur nombre, sans charger un seul document (ni son texte).
    Rend le nombre de documents retirés. Ne valide pas la transaction."""
    ids = select(Document.id).where(filtre).scalar_subquery()
    for modele in DEPENDANCES:
        await db.execute(delete(modele).where(modele.document_id.in_(ids)).execution_options(synchronize_session=False))
    r = await db.execute(delete(Document).where(filtre).execution_options(synchronize_session=False))
    return r.rowcount or 0


# Une copie (`doublon_de`) dont l'original a été retiré de l'index — corbeille, désindexation, purge des
# absentes, fusion, déplacement en deux temps — disparaît de la recherche (les copies en sont exclues).
# Plutôt que de réparer chacun de ces chemins, un rattrapage unique : la plus ancienne copie restante
# devient l'original, les autres la désignent. Constaté le 04/12/2026 : 3 zip du dossier mariage
# orphelins après la purge des 193 absentes.
_PROMOUVOIR = """
    WITH o AS (
        SELECT d.id,
               row_number() OVER w AS rang,
               first_value(d.id) OVER w AS premier
        FROM documents d
        WHERE d.doublon_de IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM documents x WHERE x.id = d.doublon_de)
        WINDOW w AS (PARTITION BY d.doublon_de ORDER BY d.date_import, d.id)
    )
    UPDATE documents AS t SET doublon_de = CASE WHEN o.rang = 1 THEN NULL ELSE o.premier END
    FROM o WHERE t.id = o.id
"""


async def promouvoir_copies_orphelines(db: AsyncSession) -> int:
    """Rend le nombre de copies rattachées (0 sous SQLite, qui ne le compte pas avec un CTE). Ne valide pas
    la transaction. Idempotent ; PostgreSQL et SQLite."""
    r = await db.execute(text(_PROMOUVOIR))
    return max(r.rowcount or 0, 0)
