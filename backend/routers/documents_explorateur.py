"""
Router Documents — explorateur : arborescence, dossiers, regroupements et statistiques.

  GET /documents/tree · /documents/dossiers · /documents/groups · /documents/stats

Découpé de routers/documents.py (plan cohérence-structure, étape 14, lot D) : chemins inchangés.
⚠️ Enregistré AVANT routers/documents.py dans main.py (sinon `/documents/{document_id}` avale ces routes).
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.dossiers_ged import (
    label_noeud as _label_noeud, libelles_sources as _libelles_sources, racine_chemin as _racine_chemin,
)
from utils.sql_like import motif_like as _motif_like
from logger import get_logger
from models.document import Document
from models.metadata import MetadonneeIA
from services.documents_maintenance import (
    AVEC_TEXTE as _AVEC_TEXTE, LONGUEUR_TEXTE as _LONGUEUR_TEXTE,
)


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
    from collections import defaultdict

    # Mode « cocher tout le dossier » : tous les fichiers sous le préfixe, à plat.
    if flat:
        stmt = select(Document.id, Document.nom).where(Document.chemin.isnot(None))
        if texte:
            stmt = stmt.where(_AVEC_TEXTE)
        if prefixe:
            stmt = stmt.where(Document.chemin.like(_motif_like(prefixe), escape="\\"))
        rows = (await db.execute(stmt)).all()
        return {"prefixe": prefixe, "fichiers": [{"id": str(r[0]), "nom": r[1]} for r in rows]}

    # Chemins concernés (filtre texte + sous l'éventuel préfixe). On ne charge que la colonne
    # `chemin` pour compter les sous-dossiers ; les détails des fichiers de CE niveau sont
    # récupérés ensuite en une requête ciblée (peu de fichiers directs par dossier).
    stmt = select(Document.chemin).where(Document.chemin.isnot(None))
    if texte:
        stmt = stmt.where(_AVEC_TEXTE)
    if prefixe:
        stmt = stmt.where(Document.chemin.like(_motif_like(prefixe), escape="\\"))
    chemins = (await db.execute(stmt)).scalars().all()

    # Traduction des racines techniques : seulement utile au niveau racine, où l'on affiche
    # des identifiants de source. Plus bas dans l'arbre, les segments sont déjà des noms.
    libelles = await _libelles_sources(db) if not prefixe else {}

    dossiers: dict[str, int] = defaultdict(int)
    fichiers_chemins: list[str] = []
    base = prefixe.rstrip("/")

    for ch in chemins:
        if not prefixe:
            # Niveau racine : on regroupe par racine (source/hôte).
            dossiers[_racine_chemin(ch)] += 1
            continue
        if not ch.startswith(prefixe):
            continue
        reste = ch[len(prefixe):].lstrip("/")
        if not reste:
            continue
        if "/" in reste:
            seg = reste.split("/", 1)[0]
            dossiers[f"{base}/{seg}"] += 1
        else:
            fichiers_chemins.append(ch)

    # Détails des fichiers directs de ce niveau (id cochable, nom, ext, statut, taille).
    fichiers = []
    if fichiers_chemins:
        # `texte_longueur` : nombre de caractères extraits, calculé en SQL pour ne PAS rapatrier
        # des mégaoctets de texte. Deux usages : savoir si le document est exploitable (> 0), et
        # estimer le CONTEXTE réellement envoyé au modèle — la taille du fichier ne dit rien
        # là-dessus (un PDF de 3,7 Mo peut ne contenir que quelques milliers de caractères).
        rows = (await db.execute(
            select(Document.id, Document.nom, Document.extension, Document.statut,
                   Document.taille_octets, Document.chemin, Document.doublon_de,
                   _LONGUEUR_TEXTE.label("texte_longueur"))   # NULL = inconnue → repli octet_length, jamais « vide »
            .where(Document.chemin.in_(fichiers_chemins))
        )).all()
        fichiers = [
            {"id": str(r[0]), "nom": r[1], "extension": r[2], "statut": r[3],
             "taille_octets": r[4], "chemin": r[5], "copie": r[6] is not None,
             "texte_longueur": int(r[7] or 0), "exploitable": bool(r[7])}
            for r in rows
        ]
        fichiers.sort(key=lambda f: (f["nom"] or "").lower())

    dossiers_out = sorted(
        ({"chemin": c, "nom": _label_noeud(c, prefixe, libelles), "nb": n} for c, n in dossiers.items()),
        key=lambda d: d["nom"].lower(),
    )
    return {"prefixe": prefixe, "dossiers": dossiers_out, "fichiers": fichiers}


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
