"""
Sélecteurs de maintenance des documents — plan cohérence-structure, étape 11, lot E
====================================================================================
Requêtes SQL des lots de rattrapage (enrichissement, embeddings, reprise de texte, analyse de contenu),
déplacées de `routers/documents.py` pour que le rattrapage de nuit n'importe plus un routeur.

⚠️ `job_handlers` ne doit JAMAIS importer ce module au niveau module : ce module importe
`job_handlers` (ECHECS_ENRICH_MAX, TYPES_ENRICH) — l'inverse ferait un cycle.
"""
from sqlalchemy import func, or_, select
from sqlalchemy.orm import load_only

from models.document import Document
from models.embedding import Embedding
from models.job import Job
from models.metadata import MetadonneeIA
from services import sources_partages
from services.job_handlers import ECHECS_ENRICH_MAX, TYPES_ENRICH


# Texte présent / absent d'après `texte_len` (taille tenue à jour à l'écriture), SANS décompression de
# `texte_extrait` (étape 15). Quand `texte_len` est inconnu (NULL : fiche d'avant la colonne, le remplissage de
# masse est facultatif), `octet_length(texte_extrait)` lit la taille dans l'en-tête TOAST sans décompresser :
# les compteurs restent justes sans que le remplissage soit nécessaire.
LONGUEUR_TEXTE = func.coalesce(Document.texte_len, func.octet_length(Document.texte_extrait), 0)
AVEC_TEXTE = LONGUEUR_TEXTE > 0
SANS_TEXTE = LONGUEUR_TEXTE == 0


def select_leger():
    """`select(Document)` sans le texte ni les métadonnées Tika : les lots n'utilisent que id, nom, chemin et
    updated_at, et chaque ligne pèse sinon jusqu'à 800 Ko. Lire un autre attribut lèverait (chargement différé
    interdit en asynchrone) : charger explicitement ce qu'il faut."""
    return select(Document).options(
        load_only(Document.id, Document.nom, Document.chemin, Document.updated_at, Document.statut))


def compte(stmt):
    """`SELECT count(*)` d'un sélecteur de lot, avec les mêmes jointures et filtres mais SANS la liste de colonnes
    de `Document` (un `.subquery()` la porterait, texte compris)."""
    return stmt.with_only_columns(func.count(Document.id), maintain_column_froms=True).order_by(None)


def en_echec_repete():
    """Sous-requête : ids des documents dont l'enrichissement a échoué au moins ECHECS_ENRICH_MAX fois."""
    return (
        select(Job.document_id)
        .where(Job.type.in_(TYPES_ENRICH), Job.statut == "failed", Job.document_id.isnot(None))
        .group_by(Job.document_id)
        .having(func.count() >= ECHECS_ENRICH_MAX)
    )


def a_reenrichir():
    """Docs avec texte, non catalogués, SANS catégorie (jamais enrichis ou enrichis à vide)."""
    return (
        select_leger()
        .outerjoin(MetadonneeIA, MetadonneeIA.document_id == Document.id)
        .where(AVEC_TEXTE)
        .where(Document.statut != "catalogued")
        .where(Document.doublon_de.is_(None))      # une copie suit son original : pas de 2ᵉ analyse
        .where(MetadonneeIA.categorie.is_(None))   # pas de méta OU méta vide (sans catégorie)
        .where(~sources_partages.ia_coupee(Document.chemin))  # partage « sans IA » / « catalogue »
    )


def a_vectoriser():
    """Originaux AVEC texte, SANS aucun embedding et sans `ia_embed` actif. Un `ia_embed` en échec
    laisse un document `enriched` sans vecteurs (invisible à la recherche sémantique) : rien d'autre
    ne le rattrape. Une copie suit son original ; un média catalogué n'a pas de texte."""
    sans_vecteurs = ~select(Embedding.id).where(Embedding.document_id == Document.id).exists()
    en_file = select(Job.document_id).where(
        Job.type == "ia_embed", Job.statut.in_(("pending", "running")), Job.document_id.isnot(None))
    return (
        select_leger()
        .where(AVEC_TEXTE)
        .where(Document.statut != "catalogued")
        .where(Document.doublon_de.is_(None))
        .where(sans_vecteurs)
        .where(~Document.id.in_(en_file))
        .where(~sources_partages.ia_coupee(Document.chemin))  # partage « sans IA » / « catalogue »
    )


def texte_dormant():
    """Documents SANS texte dont les métadonnées Tika contiennent pourtant le contenu extrait."""
    from services.extraction import CLES_CONTENU_TIKA
    return select_leger().where(
        SANS_TEXTE,
        or_(*(Document.tika_metadata[cle].as_string().isnot(None) for cle in CLES_CONTENU_TIKA)),
    )


def scope_filter(scope: str):
    """Filtre SQL des candidats à l'analyse de contenu selon le scope."""
    from services.extraction import _IMAGE_EXTS
    vide = SANS_TEXTE
    if scope == "images":
        # IMAGES cataloguées uniquement (décrites par l'IA vision) — évite de rapatrier vidéos/audio
        # (téléchargés pour rien, risque disque) que `media` inclurait.
        return (Document.statut == "catalogued") & Document.extension.in_(sorted(_IMAGE_EXTS))
    if scope == "media":
        return Document.statut == "catalogued"
    if scope == "erreurs":
        # Uniquement ce qui a ÉCHOUÉ (Tika muet, fichier illisible…) — pour rejouer une panne
        # corrigée sans rapatrier les milliers de documents légitimement sans texte.
        return (Document.statut == "error") & vide
    if scope == "empty":
        return (Document.statut.in_(("extracted", "error"))) & vide
    if scope == "enriched_empty":
        # Docs marqués « enriched » mais au texte VIDE (ex. scans jamais OCR-isés, enrichis à
        # vide avant l'OCR) — jamais repris par les autres scopes. À re-analyser.
        return (Document.statut == "enriched") & vide
    # all : médias catalogués + tout doc SANS texte (extracted / error / enriched-à-vide)
    return (Document.statut == "catalogued") | (Document.statut.in_(("extracted", "error", "enriched")) & vide)
