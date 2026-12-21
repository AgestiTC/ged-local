"""
Router Search — GET /api/search
================================
Recherche hybride : full-text PostgreSQL + sémantique pgvector.

Endpoints :
  GET /search?q=...&type=hybrid    → recherche hybride (défaut)
  GET /search?q=...&type=text      → full-text uniquement
  GET /search?q=...&type=semantic  → sémantique uniquement
  GET /search/tags                 → liste tous les tags existants
  GET /search/categories           → liste toutes les catégories

Stratégie hybride :
  - Full-text : PostgreSQL ts_rank sur texte_extrait + nom
  - Sémantique : cosine similarity pgvector sur embeddings
  - Score hybride = 0.4 * score_text + 0.6 * score_semantique

Le score ci-dessus est RELATIF au lot (normalisé par le meilleur) → chaque résultat est en
plus marqué `pertinent` / `etiquette` par le gate ABSOLU de `services/pertinence.py`, seul
capable de dire « aucun document ne répond vraiment à cette requête ».
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services import search_service
from services.infos_ged import FiltreInfos

router = APIRouter()


@router.get("/search")
async def search(
    q: str = Query(..., min_length=1, description="Requête de recherche"),
    type: str = Query(default="hybrid", description="hybrid | text | semantic"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, description="Décalage pour la pagination"),
    categorie: str | None = Query(default=None, description="Filtrer par catégorie"),
    extension: str | None = Query(default=None, description="Filtrer par extension"),
    annee: int | None = Query(default=None, ge=1800, le=2200, description="Filtrer par année connue"),
    lieu: str | None = Query(default=None, max_length=200, description="Filtrer par commune connue"),
    pays: str | None = Query(default=None, max_length=200, description="Pays de la commune"),
    inclure_non_pertinents: bool = Query(
        default=False,
        description="Marquer tous les résultats pertinents (neutralise le gate de pertinence)",
    ),
    question: str | None = Query(default=None, include_in_schema=False,
                                 description="Question d'origine (chat) pour l'apprentissage B4 ; défaut = q"),
    sans_docs_wiki: bool = Query(default=False, include_in_schema=False,
                                 description="Chat : écarter les docs d'applis déjà publiés dans le wiki"),
    db: AsyncSession = Depends(get_db),
):
    """
    Recherche hybride full-text + sémantique dans les documents indexés.
    """
    if type not in ("hybrid", "text", "semantic"):
        raise HTTPException(status_code=400, detail="type doit être : hybrid, text ou semantic")
    return await search_service.rechercher(
        q, type=type, limit=limit, offset=offset, categorie=categorie, extension=extension,
        infos=FiltreInfos(annee, lieu, pays),
        inclure_non_pertinents=inclure_non_pertinents, question=question,
        sans_docs_wiki=sans_docs_wiki, db=db)


@router.get("/search/tags")
async def list_tags(db: AsyncSession = Depends(get_db)):
    """Retourne tous les tags existants avec leur fréquence."""
    return await search_service.lister_tags(db)


@router.get("/search/categories")
async def list_categories(db: AsyncSession = Depends(get_db)):
    """Retourne toutes les catégories existantes avec leur fréquence."""
    return await search_service.lister_categories(db)
