"""
Règles par catégorie de la GED (plan de classement, conception § 4 : type `categorie_ged`).

Le plan ne connaît que l'inventaire (noms, tailles) ; la GED, elle, a lu les documents. On retrouve la
fiche d'un élément par son chemin complet, et sa catégorie sert de critère de règle :

- un FICHIER a la catégorie de sa fiche ;
- un DOSSIER part entier : il n'a de catégorie que si au moins `PART_MIN` de ses documents indexés la
  partagent, avec `DOCUMENTS_MIN` documents au moins. Un dossier mélangé n'en a pas, et passe aux règles
  suivantes ou à l'IA. Les documents sans catégorie comptent contre : on ne devine pas.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from models.metadata import MetadonneeIA
from services.rangement.depot import Emplacement
from utils.sql_like import commence_par

TYPE = "categorie_ged"
PART_MIN = 0.8
DOCUMENTS_MIN = 3


def dominante(par_categorie: dict[str | None, int]) -> str | None:
    """La catégorie qui vaut pour tout un dossier, ou None s'il est trop petit ou mélangé. Fonction PURE."""
    total = sum(par_categorie.values())
    nommees = {c: n for c, n in par_categorie.items() if c}
    if total < DOCUMENTS_MIN or not nommees:
        return None
    categorie, n = max(nommees.items(), key=lambda x: x[1])
    return categorie if n >= PART_MIN * total else None


async def categorie_de(db: AsyncSession, emp: Emplacement, chemin: str, est_dossier: bool) -> str | None:
    """La catégorie GED de l'élément `chemin` (relatif à l'emplacement) ; None s'il n'est pas indexé."""
    complet = f"{emp.racine.rstrip('/')}/{chemin}"
    requete = (select(MetadonneeIA.categorie, func.count()).select_from(Document)
               .outerjoin(MetadonneeIA, MetadonneeIA.document_id == Document.id)
               .where(Document.statut.in_(("extracted", "enriched"))).group_by(MetadonneeIA.categorie))
    if est_dossier:
        requete = requete.where(commence_par(Document.chemin, complet + "/"))
        return dominante({c: n for c, n in (await db.execute(requete)).all()})
    lignes = (await db.execute(requete.where(Document.chemin == complet))).all()
    return next((c for c, _n in lignes if c), None)
