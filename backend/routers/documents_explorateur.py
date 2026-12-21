"""
Router Documents — explorateur : arborescence, dossiers, regroupements et statistiques.

  GET /documents/tree · /documents/dossiers · /documents/groups · /documents/filtres · /documents/stats

Découpé de routers/documents.py (plan cohérence-structure, étape 14, lot D) : chemins inchangés.
⚠️ Enregistré AVANT routers/documents.py dans main.py (sinon `/documents/{document_id}` avale ces routes).
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services import arbre_documents, infos_ged
from logger import get_logger
from models.document import Document
from models.metadata import MetadonneeIA


log = get_logger(__name__)
router = APIRouter()


@router.get("/documents/tree")
async def documents_tree(
    prefixe: str = Query(default="", description="Chemin parent à déplier ('' = racines)"),
    texte: bool = Query(default=True, description="true = uniquement les docs porteurs de texte"),
    flat: bool = Query(default=False, description="true = TOUS les fichiers sous le préfixe (récursif)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Arbre de dossiers des documents indexés, **niveau par niveau** (chargement paresseux).

    Sans `prefixe` : renvoie les **racines** (sources / hôtes). Avec `prefixe` : renvoie le
    **contenu direct** de ce dossier — sous-dossiers (avec compteur) et **fichiers-feuilles**
    (avec leur `id`, cochables côté picker). `flat=true` renvoie **tous** les fichiers sous le
    préfixe (récursif) → « cocher tout le dossier ». Alimente le picker « Parcourir » de Créer.
    """
    # Agrégé en SQL (services/arbre_documents) : plus aucun chemin n'est rapatrié pour être compté en Python.
    if flat:   # « cocher tout le dossier » : tous les fichiers sous le préfixe, à plat
        fichiers, tronque = await arbre_documents.fichiers_a_plat(db, prefixe, texte)
        return {"prefixe": prefixe, "fichiers": fichiers, **({"tronque": True} if tronque else {})}
    return await arbre_documents.niveau_arbre(db, prefixe, texte)


@router.get("/documents/dossiers")
async def documents_dossiers(
    chemin: str = Query(default="", max_length=4000,
                        description="Dossier à ouvrir ('' = les emplacements : sources, wiki, dossiers locaux)"),
    db: AsyncSession = Depends(get_db),
):
    """
    La GED **dossier par dossier**, agrégée en SQL (explorateur de dossiers, maquette A — plan explorateur,
    étape 2). Sans `chemin` : les emplacements et leurs compteurs. Avec `chemin` : ses sous-dossiers comptés
    (documents, sans texte, en cours, en erreur), ses fichiers directs et le fil d'Ariane. Copies exclues.
    Déclarée AVANT `/documents/{document_id}`, qui avalerait sinon « dossiers ».
    """
    from services import dossiers_ged
    if not chemin:
        return await dossiers_ged.emplacements(db)
    return await dossiers_ged.niveau(db, chemin)


@router.get("/documents/groups")
async def document_groups(
    by: str = Query(description="Critère de regroupement : extension | categorie | tag"),
    db: AsyncSession = Depends(get_db),
):
    """
    Compte les documents par groupe (pour la vue groupée de la GED).
    Retourne [{valeur, nb}] trié par effectif décroissant.
    `valeur` peut être null pour la catégorie (= documents non classés).
    """
    if by not in ("extension", "categorie", "tag"):
        raise HTTPException(status_code=422, detail="by doit être extension | categorie | tag")

    if by == "extension":
        rows = (await db.execute(
            select(Document.extension, func.count())
            .group_by(Document.extension)
            .order_by(func.count().desc())
        )).all()
        groupes = [{"valeur": e, "nb": n} for e, n in rows]

    elif by == "categorie":
        rows = (await db.execute(
            select(MetadonneeIA.categorie, func.count())
            .select_from(Document)
            .join(MetadonneeIA, MetadonneeIA.document_id == Document.id, isouter=True)
            .group_by(MetadonneeIA.categorie)
            .order_by(func.count().desc())
        )).all()
        groupes = [{"valeur": c, "nb": n} for c, n in rows]  # c == None → non classé

    else:  # tag — un document peut porter plusieurs tags
        tag_col = func.unnest(MetadonneeIA.tags).label("tag")
        sub = select(tag_col).select_from(MetadonneeIA).subquery()
        rows = (await db.execute(
            select(sub.c.tag, func.count()).group_by(sub.c.tag).order_by(func.count().desc())
        )).all()
        groupes = [{"valeur": t, "nb": n} for t, n in rows]

    return {"by": by, "nb_groupes": len(groupes), "groupes": groupes}


@router.get("/documents/filtres")
async def filtres_infos(
    annee: int | None = Query(default=None, ge=1800, le=2200, description="Année déjà choisie"),
    lieu: str | None = Query(default=None, max_length=200, description="Commune déjà choisie"),
    pays: str | None = Query(default=None, max_length=200),
    db: AsyncSession = Depends(get_db),
):
    """Années et lieux connus, avec leur nombre de documents : les filtres de la GED."""
    return await infos_ged.choix(db, infos_ged.FiltreInfos(annee, lieu, pays))


@router.get("/documents/stats")
async def get_documents_stats(db: AsyncSession = Depends(get_db)):
    """
    Retourne des statistiques globales sur les documents indexés :
    - Total par statut
    - Taille totale
    - Top 10 catégories
    """
    from services.ged_service import GEDService
    service = GEDService()
    return await service.get_stats(db)
