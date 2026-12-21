"""
Service de recherche — plan cohérence-structure, étape 11, lot B
================================================================
Moteur de recherche hybride (full-text PostgreSQL + sémantique pgvector), déplacé tel quel de
`routers/search.py` pour que les services (QA, passages, apprentissage RAG, grille d'analyse…) ne
dépendent plus d'un routeur. Le routeur ne garde que les routes et la validation des paramètres.

Stratégie hybride :
  - Full-text : PostgreSQL ts_rank sur texte_extrait + nom
  - Sémantique : cosine similarity pgvector sur embeddings
  - Score hybride = fusion RRF (voir `services/fusion_recherche.py`)

Le score ci-dessus est RELATIF au lot (normalisé par le meilleur) → chaque résultat est en
plus marqué `pertinent` / `etiquette` par le gate ABSOLU de `services/pertinence.py`, seul
capable de dire « aucun document ne répond vraiment à cette requête ».

⚠️ État MÉMOIRE par processus, assumé : `_EMBED_CACHE` (LRU de 128 embeddings de requêtes,
déterministe à modèle fixe : un cache manqué ne fait que recalculer) et `_EMBED_STATE` (coupe-circuit
de 20 s quand Ollama est lent pour l'embedding) ne sont PAS un « état de tâche » : chaque process
uvicorn a les siens sans que le résultat change.
"""

from collections import OrderedDict
from dataclasses import dataclass, field

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from logger import get_logger
from models.document import Document
from models.metadata import MetadonneeIA
from services import fusion_recherche, infos_ged, pertinence
from services.infos_ged import FiltreInfos
from services.ollama_service import OllamaService
from utils.vectors import matryoshka_prefix

log = get_logger(__name__)
settings = get_settings()

# Embeddings de requêtes déjà calculés (clé : modèle + requête). Déterministe à modèle fixe.
_EMBED_CACHE: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
_EMBED_CACHE_MAX = 128
# Indicateur GLOBAL « Ollama lent pour l'embedding » (GPU pris par la vision, cold-load…). Une
# recherche embarque la requête DEUX fois (sémantique + gate) → sans ça 2×15 s = 30 s = timeout
# navigateur. Dès qu'un embed de requête échoue, on note l'instant : pendant ~20 s, TOUTES les
# recherches basculent immédiatement sur le TEXTE (pas de nouvel embed) → réactif. S'auto-répare
# passé le TTL (on retente, Ollama peut s'être libéré).
_EMBED_STATE: dict[str, float] = {"last_fail": 0.0}
_EMBED_FAIL_TTL = 20.0


# Catégories larges de type de fichier (pour regrouper/filtrer les résultats côté UI).
_TYPES_GROUPES: dict[str, set[str]] = {
    "PDF": {"pdf"},
    "Document": {"doc", "docx", "odt", "rtf", "txt", "md"},
    "Tableur": {"xls", "xlsx", "ods", "csv"},
    "Présentation": {"ppt", "pptx", "pps", "ppsx", "odp"},
    "Image": {"jpg", "jpeg", "png", "gif", "bmp", "webp", "tif", "tiff", "svg", "ico",
              "heic", "heif", "avif", "raw", "cr2", "nef", "arw", "dng", "psd"},
    "Audio": {"mp3", "wav", "flac", "aac", "ogg", "wma", "m4a", "opus", "aiff"},
    "Vidéo": {"mp4", "avi", "mkv", "mov", "wmv", "flv", "webm", "m4v", "mpg", "mpeg"},
    "Archive": {"zip", "rar", "7z", "tar", "gz"},
}
_EXT_VERS_GROUPE: dict[str, str] = {ext: grp for grp, exts in _TYPES_GROUPES.items() for ext in exts}


def _type_groupe(extension: str | None) -> str:
    """Catégorie large d'un fichier depuis son extension (PDF, Document, Image, Audio…)."""
    return _EXT_VERS_GROUPE.get((extension or "").lstrip(".").lower(), "Autre")


def _doc_resultat(doc: Document, meta: MetadonneeIA | None, score: float) -> dict:
    """Sérialise un résultat de recherche."""
    from services.file_access import chemin_affichage
    res = {
        "id": str(doc.id),
        "nom": doc.nom,
        "extension": doc.extension,
        "type_groupe": _type_groupe(doc.extension),
        "taille_octets": doc.taille_octets,
        "statut": doc.statut,
        "chemin_copie": chemin_affichage(doc.chemin or ""),  # UNC pour « copier le chemin »
        "score": round(score, 4),
        "date_import": doc.date_import.isoformat() if doc.date_import else None,
        "metadonnees_ia": {
            "categorie": meta.categorie if meta else None,
            "tags": meta.tags or [] if meta else [],
            "resume": meta.resume if meta else None,
            "langue": meta.langue if meta else None,
        },
    }
    # Document issu du wiki → lien BookStack (carte spécifique côté front : « Ouvrir dans le wiki »).
    if (doc.chemin or "").startswith("wiki://"):
        from services.runtime_config import effective
        base = (effective("bookstack_url") or "").rstrip("/")
        pid = doc.chemin.replace("wiki://", "")
        res["wiki_url"] = f"{base}/link/{pid}" if base else None
    return res


def _filtre_sql(colonne: str, categorie: str | None, extension: str | None,
                infos: FiltreInfos | None = None) -> tuple[str, dict]:
    """
    Restriction « catégorie / extension / année / lieu » à glisser dans le WHERE d'une recherche, AVANT sa
    limite — `AND <colonne> IN (documents qui passent le filtre)`, ou rien sans filtre.

    Filtrer APRÈS la limite (comme avant l'audit du 28/09/2026) perdait sans rien dire tout
    document de la catégorie classé au-delà des 200 meilleurs candidats bruts : une recherche
    filtrée qui a l'air complète et ne l'est pas.
    """
    conditions, params = [], {}
    jointure = ""
    if extension:
        conditions.append("fd.extension = :f_ext")
        params["f_ext"] = extension.lstrip(".").lower()
    if categorie:
        jointure = " JOIN metadonnees_ia fm ON fm.document_id = fd.id"
        conditions.append("lower(fm.categorie) = lower(:f_cat)")
        params["f_cat"] = categorie
    if infos:
        condition, valeurs = infos.sql("fd.id")
        conditions.append(condition)
        params |= valeurs
    if not conditions:
        return "", {}
    return (f" AND {colonne} IN (SELECT fd.id FROM documents fd{jointure}"
            f" WHERE {' AND '.join(conditions)})"), params


def _options_chargement(charger_texte: bool) -> list:
    """
    Colonnes lourdes à NE PAS rapatrier. La route de recherche n'affiche jamais le texte
    extrait ni les métadonnées Tika, mais les chargeait en entier, deux fois par requête
    (branche texte + branche sémantique) — audit du 28/09/2026, M6. Le Q&R, lui, lit le texte :
    il garde `charger_texte=True` (défaut), sans quoi l'accès différé échouerait en asynchrone.
    """
    from sqlalchemy.orm import defer
    return [] if charger_texte else [defer(Document.texte_extrait), defer(Document.tika_metadata)]


async def _recherche_fulltext(q: str, db: AsyncSession, limit: int = 20, *,
                              categorie: str | None = None,
                              extension: str | None = None,
                              infos: FiltreInfos | None = None,
                              charger_texte: bool = True) -> list[tuple]:
    """
    Recherche full-text PostgreSQL via ts_vector.
    Retourne une liste de (Document, MetadonneeIA|None, score).

    `categorie` / `extension` restreignent la recherche AVANT la limite (cf. `_filtre_sql`).
    """
    filtre_u, fparams = _filtre_sql("u.id", categorie, extension, infos)
    filtre_d, _ = _filtre_sql("d.id", categorie, extension, infos)
    # Full-text sur DEUX tsvector : `d.tsv` (texte extrait + nom) et `m.tsv` (métadonnées IA :
    # résumé, tags, mots-clés, catégorie, entités) → un document sans texte (image cataloguée) reste
    # trouvable par son résumé/tags/entités.
    #
    # ⚠️ `WHERE d.tsv @@ q OR m.tsv @@ q` entre deux tables JOINTES empêche l'usage des index GIN
    # (BitmapOr impossible entre tables différentes) → Seq Scan de 66 k docs → ~30 s (régression
    # constatée). On utilise donc un **UNION ALL** : chaque branche interroge SON index
    # (idx_documents_tsv / idx_meta_tsv), puis on agrège par document (meilleur des deux rangs).
    stmt = text(f"""
        SELECT id, MAX(score) AS score FROM (
            SELECT d.id AS id, ts_rank(d.tsv, plainto_tsquery('french', :q)) AS score
            FROM documents d
            WHERE d.tsv @@ plainto_tsquery('french', :q) AND d.doublon_de IS NULL AND d.statut <> 'absent'
            UNION ALL
            SELECT m.document_id AS id, ts_rank(m.tsv, plainto_tsquery('french', :q)) AS score
            FROM metadonnees_ia m
            WHERE m.tsv @@ plainto_tsquery('french', :q)
              -- Les COPIES reprennent texte et métadonnées de leur original : sans ce filtre,
              -- un contenu présent en 6 exemplaires remontait 6 fois.
              -- Absents (fichier disparu de sa source) : exclus aussi (plan RAG, B1).
              AND NOT EXISTS (SELECT 1 FROM documents c
                              WHERE c.id = m.document_id
                                AND (c.doublon_de IS NOT NULL OR c.statut = 'absent'))
        ) u
        WHERE true{filtre_u}
        GROUP BY id
        ORDER BY score DESC
        LIMIT :limit
    """)
    params = {"q": q, "limit": limit, **fparams}
    try:
        rows = (await db.execute(stmt, params)).fetchall()
    except Exception as e:
        # `m.tsv` absente (migration métadonnées pas encore passée / en cours) → repli RAPIDE sur la
        # seule colonne `documents.tsv` (existe depuis 1.41, index GIN) : on perd la recherche dans les
        # métadonnées le temps de la migration, mais on NE retombe PAS sur le recalcul `to_tsvector` à
        # la volée (~30 s sur 66 k docs) qui faisait timeouter la recherche.
        log.warning("m.tsv indisponible — repli full-text sur documents.tsv seul", erreur=str(e) or type(e).__name__)
        await db.rollback()
        stmt_doc = text(f"""
            SELECT d.id, ts_rank(d.tsv, plainto_tsquery('french', :q)) AS score
            FROM documents d
            WHERE d.tsv @@ plainto_tsquery('french', :q) AND d.doublon_de IS NULL AND d.statut <> 'absent'{filtre_d}
            ORDER BY score DESC LIMIT :limit
        """)
        try:
            rows = (await db.execute(stmt_doc, params)).fetchall()
        except Exception:  # noqa: BLE001 — d.tsv absente aussi (très ancien) → recalcul (lent, dernier recours)
            await db.rollback()
            stmt_expr = text(f"""
                SELECT d.id,
                       ts_rank(to_tsvector('french', coalesce(d.texte_extrait,'') || ' ' || coalesce(d.nom,'')),
                               plainto_tsquery('french', :q)) AS score
                FROM documents d
                WHERE to_tsvector('french', coalesce(d.texte_extrait,'') || ' ' || coalesce(d.nom,''))
                      @@ plainto_tsquery('french', :q) AND d.statut <> 'absent'{filtre_d}
                ORDER BY score DESC LIMIT :limit
            """)
            rows = (await db.execute(stmt_expr, params)).fetchall()

    if not rows:
        return []

    doc_ids = [row[0] for row in rows]
    scores = {row[0]: float(row[1]) for row in rows}

    # Charger les documents + métadonnées
    docs_result = await db.execute(
        select(Document, MetadonneeIA)
        .options(*_options_chargement(charger_texte))
        .outerjoin(MetadonneeIA, MetadonneeIA.document_id == Document.id)
        .where(Document.id.in_(doc_ids))
    )
    doc_rows = docs_result.all()

    resultats = [(doc, meta, scores.get(doc.id, 0.0)) for doc, meta in doc_rows]
    resultats.sort(key=lambda x: x[2], reverse=True)
    return resultats


async def embed_query(q: str) -> list[float] | None:
    """
    Embedding de la requête — via l'usage « embeddings » configuré (cohérent avec
    l'indexation) ; à défaut, le modèle d'embedding par défaut. None si Ollama échoue.

    Mémoïsé : une recherche embarque la même requête deux fois (top sémantique, puis mesure
    des candidats trouvés lexicalement) et l'assistant rejoue les mêmes libellés — sans cache
    on paierait un appel Ollama à chaque fois, sur le chemin critique de la recherche.
    """
    import asyncio
    import time

    from services import runtime_config

    modele = runtime_config.usage_model("embeddings") or ""
    cle = (modele, q)
    if cle in _EMBED_CACHE:
        _EMBED_CACHE.move_to_end(cle)
        return _EMBED_CACHE[cle]

    # Ollama récemment lent (< 20 s) → repli texte immédiat, pour TOUTES les requêtes (pas juste la
    # 2ᵉ passe) → aucune recherche ne paie 15 s pendant une lenteur (vision en cours).
    if (time.monotonic() - _EMBED_STATE["last_fail"]) < _EMBED_FAIL_TTL:
        return None

    try:
        # Timeout COURT (fail-fast) : si Ollama est lent à embarquer la requête (GPU pris par la
        # vision, cold-load…), on abandonne le sémantique et on retombe sur le TEXTE (instantané)
        # AVANT le timeout de 30 s du navigateur → l'utilisateur a toujours des résultats.
        #
        # `asyncio.wait_for` borne le temps MURAL TOTAL : `embed()` porte un `@retry(3 tentatives)`
        # (voulu à l'indexation) qui, sur timeout, rejouerait 3×15 s ≈ 45 s > 30 s navigateur. On
        # coupe donc l'ensemble (retries compris) à 10 s, quoi que fasse tenacity.
        embedding = await asyncio.wait_for(
            OllamaService().embed(q, model=modele or None, timeout=8.0),
            timeout=10.0,
        )
    except Exception as e:
        log.warning("Embedding requête échoué (repli texte)", erreur=str(e) or type(e).__name__)
        _EMBED_STATE["last_fail"] = time.monotonic()
        return None
    if not embedding:
        _EMBED_STATE["last_fail"] = time.monotonic()
        return None

    _EMBED_CACHE[cle] = embedding
    if len(_EMBED_CACHE) > _EMBED_CACHE_MAX:
        _EMBED_CACHE.popitem(last=False)
    return embedding


async def _charger(db: AsyncSession, scores: dict, charger_texte: bool) -> list[tuple]:
    """(Document, MetadonneeIA|None, score) pour les ids de `scores`, du meilleur au moins bon."""
    if not scores:
        return []
    rows = (await db.execute(
        select(Document, MetadonneeIA)
        .options(*_options_chargement(charger_texte))
        .outerjoin(MetadonneeIA, MetadonneeIA.document_id == Document.id)
        .where(Document.id.in_(list(scores)))
    )).all()
    resultats = [(doc, meta, scores.get(doc.id, 0.0)) for doc, meta in rows]
    resultats.sort(key=lambda x: x[2], reverse=True)
    return resultats


def sur_postgres(db: AsyncSession) -> bool:
    """Les signaux ci-dessous reposent sur pg_trgm et `tsquery` : rien ailleurs (tests SQLite)."""
    try:
        return db.bind.dialect.name == "postgresql"
    except Exception:  # noqa: BLE001
        return False


# Seuil de `word_similarity` pour le nom de fichier : mesuré le 19/11/2026 sur la prod, un titre
# exact noyé dans un nom (« 10-Fièvre au marais.mp3 » pour « Nestor Burma Fièvre au marais ») est
# à 0,57 ; un accent différent (« naît » / « nait ») reste à 0,81.
SEUIL_NOM = 0.5


async def _recherche_nom(q: str, db: AsyncSession, limit: int = 20, *,
                         categorie: str | None = None, extension: str | None = None,
                         infos: FiltreInfos | None = None,
                         charger_texte: bool = True) -> list[tuple]:
    """
    Nom de fichier proche de la requête (trigrammes, index `idx_documents_nom_trgm`). Rattrape ce
    que le plein texte manque : un accent différent, un mot de la requête absent du document, un
    média sans texte. ~55 ms sur 66 k documents (relevé du 19/11/2026).
    """
    if not sur_postgres(db) or not q.strip():
        return []
    filtre_d, fparams = _filtre_sql("d.id", categorie, extension, infos)
    await db.execute(text(f"SET LOCAL pg_trgm.word_similarity_threshold = {SEUIL_NOM}"))
    rows = (await db.execute(text(f"""
        SELECT d.id, word_similarity(:q, d.nom) AS score
        FROM documents d
        WHERE :q <% d.nom AND d.doublon_de IS NULL AND d.statut <> 'absent'{filtre_d}
        ORDER BY score DESC
        LIMIT :limit
    """), {"q": q, "limit": limit, **fparams})).fetchall()
    return await _charger(db, {r[0]: float(r[1]) for r in rows}, charger_texte)


async def _recherche_meta_ou(q: str, db: AsyncSession, limit: int = 20, *,
                             categorie: str | None = None, extension: str | None = None,
                             infos: FiltreInfos | None = None,
                             charger_texte: bool = True) -> list[tuple]:
    """
    Métadonnées IA (résumé, étiquettes, mots-clés, catégorie, entités) contenant AU MOINS UN mot
    de la requête — le plein texte, lui, les exige tous (« automatiser des transferts avec
    WinSCP » n'y trouvait rien). Limité aux métadonnées : le même « ou » sur le texte complet des
    documents coûte 1,3 s, contre 17 ms ici (relevé du 19/11/2026).
    """
    if not sur_postgres(db) or not q.strip():
        return []
    filtre_d, fparams = _filtre_sql("d.id", categorie, extension, infos)
    rows = (await db.execute(text(f"""
        SELECT m.document_id, ts_rank(m.tsv, qo.t) AS score
        FROM metadonnees_ia m
        JOIN documents d ON d.id = m.document_id,
             (SELECT replace(plainto_tsquery('french', :q)::text, '&', '|')::tsquery AS t) qo
        WHERE m.tsv @@ qo.t AND d.doublon_de IS NULL AND d.statut <> 'absent'{filtre_d}
        ORDER BY score DESC
        LIMIT :limit
    """), {"q": q, "limit": limit, **fparams})).fetchall()
    return await _charger(db, {r[0]: float(r[1]) for r in rows}, charger_texte)


async def _recherche_infos(q: str, db: AsyncSession, limit: int = 20, *, charger_texte: bool = True, **filtres) -> list[tuple]:
    """Lieu, évènement et année connus (« photos de Quiberon en 2019 ») : voir `infos_ged.chercher`."""
    if not sur_postgres(db):
        return []
    trouves = await infos_ged.chercher(db, q, limit, *_filtre_sql("d.id", **filtres))
    return await _charger(db, {i: 1.0 - n / 1000 for n, i in enumerate(trouves)}, charger_texte)


async def _cosinus_pour(q: str, doc_ids: list[str], db: AsyncSession) -> dict[str, float]:
    """
    Similarité cosinus de la requête pour des documents PRÉCIS.

    Le gate de pertinence en a besoin : la recherche sémantique ne renvoie que son top N
    global, or sur un gros corpus un document trouvé lexicalement en est souvent absent. Sans
    sa mesure, on ne saurait pas s'il est vraiment proche du SENS de la requête, et le laisser
    passer sur le seul match de mots fait remonter du hors-sujet (mesuré sur les 56 k docs du
    NAS : « dossier de mariage » matche des thèses, des guides du locataire…).
    """
    if not doc_ids:
        return {}
    embedding = await embed_query(q)
    if not embedding:
        return {}

    vecteur_str = "[" + ",".join(str(v) for v in embedding) + "]"
    qsmall = matryoshka_prefix(embedding)
    if qsmall is not None:
        # Préfixe 1024-d (plan RAG, B1) : la MÊME mesure que la recherche sémantique, dont les
        # cosinus sortent de `embedding_small` — le gate comparait sinon des cosinus de deux
        # échelles. Et 4 fois moins de calcul : c'était l'essentiel du temps d'une recherche
        # (0,47 s pour ~80 candidats, relevé du 19/11/2026). Vecteur complet si le préfixe manque.
        qs = "[" + ",".join(str(v) for v in qsmall) + "]"
        stmt = text("""
            SELECT
                e.document_id,
                MAX(1 - CASE WHEN e.embedding_small IS NOT NULL
                             THEN e.embedding_small <=> CAST(:qs AS vector)
                             ELSE e.embedding <=> CAST(:embedding AS vector) END) AS score
            FROM embeddings e
            WHERE (e.embedding_small IS NOT NULL OR e.embedding IS NOT NULL)
              AND e.document_id = ANY(CAST(:ids AS uuid[]))
            GROUP BY e.document_id
        """)
        params = {"qs": qs, "embedding": vecteur_str, "ids": doc_ids}
    else:
        stmt = text("""
            SELECT
                e.document_id,
                MAX(1 - (e.embedding <=> CAST(:embedding AS vector))) AS score
            FROM embeddings e
            WHERE e.embedding IS NOT NULL
              AND e.document_id = ANY(CAST(:ids AS uuid[]))
            GROUP BY e.document_id
        """)
        params = {"embedding": vecteur_str, "ids": doc_ids}
    result = await db.execute(stmt, params)
    return {str(row[0]): float(row[1]) for row in result.fetchall()}


# Voisins demandés à la 1ʳᵉ passe ANN, et `hnsw.ef_search` (pgvector : maximum 1000) : il doit être ≥ à la sonde,
# sinon l'index s'arrête à 200 résultats alors que la requête en attend 400 (étape 15).
PROBE_ANN = 400
EF_SEARCH = min(1000, max(PROBE_ANN, 200))
# Personne filtrée (services/acces_base.py) : l'index HNSW rend ses voisins de TOUT le corpus, puis la RLS
# retire ceux qu'elle ne voit pas — il ne resterait presque rien. pgvector ≥ 0.8 : le parcours itératif
# continue tant que le filtre n'a pas laissé assez de lignes, jusqu'à ce plafond de vecteurs examinés.
MAX_VECTEURS_FILTRE = 100_000


async def _parcours_iteratif_si_filtre(db: AsyncSession) -> None:
    from services import acces_base
    if acces_base.perimetre.get() is None or not sur_postgres(db):
        return
    await db.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    await db.execute(text(f"SET LOCAL hnsw.max_scan_tuples = {MAX_VECTEURS_FILTRE}"))


async def _recherche_semantique(q: str, db: AsyncSession, limit: int = 20, *,
                                categorie: str | None = None,
                                extension: str | None = None,
                                infos: FiltreInfos | None = None,
                                charger_texte: bool = True) -> list[tuple]:
    """
    Recherche sémantique via cosine similarity sur les embeddings pgvector.
    Retourne une liste de (Document, MetadonneeIA|None, score).

    Avec un filtre `categorie` / `extension`, on NE passe PAS par l'index HNSW : il rend les
    N plus proches voisins de TOUT le corpus, puis on filtrerait — un sous-ensemble peu
    représenté (une catégorie rare) n'en sortirait presque rien. On calcule alors la distance
    EXACTE, mais sur les seuls documents du filtre (préfixe 1024-d, peu coûteux).
    """
    query_embedding = await embed_query(q)
    if not query_embedding:
        return []

    filtre_e, fparams = _filtre_sql("e.document_id", categorie, extension, infos)
    qsmall = matryoshka_prefix(query_embedding)
    scores: dict = {}

    if filtre_e and qsmall is not None:
        qs = "[" + ",".join(str(v) for v in qsmall) + "]"
        rows = (await db.execute(text(f"""
            SELECT e.document_id, MIN(e.embedding_small <=> CAST(:qs AS vector)) AS dist
            FROM embeddings e
            WHERE e.embedding_small IS NOT NULL{filtre_e}
            GROUP BY e.document_id
            ORDER BY dist
            LIMIT :limit
        """), {"qs": qs, "limit": limit, **fparams})).fetchall()
        scores = {did: 1.0 - float(dist) for did, dist in rows}

    # ── 1ᵉ passe ANN (E7) : préfixe Matryoshka 1024-d indexé HNSW → ~4 ms au lieu de scanner tous
    # les vecteurs 4096-d (non indexables par pgvector, plafond 2000 dims). Repli sur le scan complet
    # si la colonne 1024-d/l'index n'est pas prête. NB : CAST(:x AS vector) (le `::` casse le parseur).
    if not filtre_e and qsmall is not None:
        qs = "[" + ",".join(str(v) for v in qsmall) + "]"
        try:
            # ef_search < LIMIT : l'index ne renvoie QUE ef_search voisins, pas les 400 demandés.
            await db.execute(text(f"SET LOCAL hnsw.ef_search = {EF_SEARCH}"))
            await _parcours_iteratif_si_filtre(db)
            rows = (await db.execute(text("""
                SELECT document_id, (embedding_small <=> CAST(:qs AS vector)) AS dist
                FROM embeddings
                WHERE embedding_small IS NOT NULL
                ORDER BY dist
                LIMIT :probe
            """), {"qs": qs, "probe": PROBE_ANN})).fetchall()
            for did, dist in rows:
                sim = 1.0 - float(dist)
                if sim > scores.get(did, -2.0):
                    scores[did] = sim
        except Exception as e:
            log.warning("ANN 1024-d indisponible — repli scan complet", erreur=str(e) or type(e).__name__)
            await db.rollback()
            scores = {}

    if not scores:
        # Repli : scan complet des vecteurs 4096 (correct mais lent — colonne 1024-d pas encore prête).
        vecteur_str = "[" + ",".join(str(v) for v in query_embedding) + "]"
        rows = (await db.execute(text(f"""
            SELECT e.document_id, MAX(1 - (e.embedding <=> CAST(:embedding AS vector))) AS score
            FROM embeddings e
            WHERE e.embedding IS NOT NULL{filtre_e}
            GROUP BY e.document_id
            ORDER BY score DESC
            LIMIT :limit
        """), {"embedding": vecteur_str, "limit": limit, **fparams})).fetchall()
        scores = {row[0]: float(row[1]) for row in rows}

    if not scores:
        return []

    doc_ids = sorted(scores, key=scores.get, reverse=True)[:limit]
    # Absents (fichier disparu de sa source) : écartés après coup — l'index HNSW ne connaît que
    # les vecteurs ; la sonde de 400 voisins laisse de la marge.
    absents = set((await db.execute(
        select(Document.id).where(Document.id.in_(doc_ids), Document.statut == "absent")
    )).scalars())
    doc_ids = [d for d in doc_ids if d not in absents]
    docs_result = await db.execute(
        select(Document, MetadonneeIA)
        .options(*_options_chargement(charger_texte))
        .outerjoin(MetadonneeIA, MetadonneeIA.document_id == Document.id)
        .where(Document.id.in_(doc_ids))
    )
    doc_rows = docs_result.all()

    resultats = [(doc, meta, scores.get(doc.id, 0.0)) for doc, meta in doc_rows]
    resultats.sort(key=lambda x: x[2], reverse=True)
    return resultats


# Fusion par défaut de la recherche hybride (plan RAG, B1) — voir `services/fusion_recherche.py`.
FUSION_DEFAUT = fusion_recherche.RRF   # mesuré par B0 le 19/11/2026 : MRR 0,362 → 0,417
# RRF : poids de chaque signal, et candidats demandés aux deux signaux d'appoint (nom de fichier,
# métadonnées « au moins un mot ») — chaque candidat de plus coûte une mesure de cosinus au gate.
POIDS_RRF = {"texte": 1.0, "nom": 1.0, "meta_ou": 0.5, "sens": 1.0, "infos": 1.0}
LIMITE_APPOINT = 30


@dataclass
class Hybride:
    """Résultat de `recherche_hybride` : candidats fusionnés + signaux utiles au gate."""
    candidats: list[tuple]
    texte: list[tuple] = field(default_factory=list)
    sens: list[tuple] = field(default_factory=list)
    cos_abs: dict[str, float] = field(default_factory=dict)
    ids_texte: set[str] = field(default_factory=set)
    ids_infos: set[str] = field(default_factory=set)   # trouvés par leur lieu ou leur évènement
    moteur_semantique: str = "non_utilise"
    repli_texte: bool = False


async def recherche_hybride(q: str, db: AsyncSession, *, type: str = "hybrid", limit: int = 20,
                            categorie: str | None = None, extension: str | None = None,
                            infos: FiltreInfos | None = None, par_infos: bool = False,
                            charger_texte: bool = True, fusion: str | None = None,
                            mesurer_cosinus: bool = True, exclure: set | None = None) -> Hybride:
    """
    LA recherche de Matothèque (plan RAG, B1) — la GED, l'assistant et le mode Question passent
    tous par ici, au lieu de trois copies de la même fusion.

    `type` : hybrid | text | semantic. `limit` : candidats demandés à chaque signal. `fusion` :
    `ponderee` (historique : texte strict + sens) ou `rrf` (texte strict, nom de fichier
    approché, métadonnées « au moins un mot », sens). Les documents `absent` et les copies sont
    exclus partout. `cos_abs` est complété pour les candidats trouvés hors du top sémantique
    (`mesurer_cosinus`) : c'est ce qu'il faut au gate de pertinence.

    `par_infos` cherche aussi dans le lieu et l'évènement : page GED seulement (une photo n'aide pas à répondre).
    """
    fusion = fusion or FUSION_DEFAUT
    filtres = {"categorie": categorie, "extension": extension, "infos": infos, "charger_texte": charger_texte}
    texte: list[tuple] = []
    sens: list[tuple] = []
    nom: list[tuple] = []
    meta_ou: list[tuple] = []

    # Le plein texte sert aussi en sémantique pur : il reste le discriminant du gate (une requête
    # sans réponse ne matche aucun mot), sinon ce mode serait arbitrairement plus strict.
    texte = await _recherche_fulltext(q, db, limit=limit, **filtres)
    if type in ("hybrid", "semantic"):
        sens = await _recherche_semantique(q, db, limit=limit, **filtres)
    if type == "hybrid" and fusion == fusion_recherche.RRF:
        appoint = min(limit, LIMITE_APPOINT)
        nom = await _recherche_nom(q, db, limit=appoint, **filtres)
        meta_ou = await _recherche_meta_ou(q, db, limit=appoint, **filtres)
    trouves_infos = await _recherche_infos(q, db, limit=limit, **filtres) if par_infos and type != "semantic" else []
    if exclure:
        # Questions IA (plan doc-applis, étape 3) : un doc déjà servi par le wiki n'est pas cité deux fois.
        texte, sens, nom, meta_ou, trouves_infos = ([t for t in liste if t[0].id not in exclure]
                                                    for liste in (texte, sens, nom, meta_ou, trouves_infos))

    # Le moteur sémantique a-t-il VRAIMENT tourné ? Sans cette réponse, un Ollama occupé ou
    # arrêté rendait « 0 résultat » — lu « ce document n'existe pas », alors que la recherche
    # n'avait pas eu lieu. Il a tourné s'il a rendu des résultats, ou si l'embedding de la
    # requête est en cache (calculé, simplement sans voisin). Sinon `embed_query` a échoué.
    moteur = "non_utilise"
    if type in ("hybrid", "semantic"):
        from services import runtime_config
        calcule = (runtime_config.usage_model("embeddings") or "", q) in _EMBED_CACHE
        moteur = "ok" if (sens or calcule) else "indisponible"
    # En sémantique pur, un moteur indisponible ne doit pas se lire « rien trouvé » : on montre
    # les résultats plein texte (déjà calculés pour le gate), et la réponse le DIT.
    repli = type == "semantic" and moteur == "indisponible"

    if type == "hybrid":
        if fusion == fusion_recherche.RRF:
            p = POIDS_RRF
            signaux = [(texte, p["texte"]), (nom, p["nom"]), (meta_ou, p["meta_ou"]), (sens, p["sens"])]
            # Seulement s'il a répondu : une liste vide abaisserait tous les scores affichés.
            candidats = fusion_recherche.rrf(signaux + ([(trouves_infos, p["infos"])] if trouves_infos else []))
        else:
            candidats = fusion_recherche.ponderee(texte, sens)
    elif type == "text" or repli:
        candidats = fusion_recherche.rrf([(texte, 1.0), (trouves_infos, 1.0)]) if trouves_infos else texte
    else:
        candidats = sens

    # Pertinence ABSOLUE (cosinus brut) — indépendante de la normalisation, qui met toujours le
    # top à ~100 % même quand le lot entier est hors-sujet. Sert au gate et aux tranches de
    # pertinence de la GED. Un nom de fichier proche vaut preuve lexicale, comme le plein texte.
    cos_abs = {str(d.id): s for d, m, s in sens}
    ids_texte = {str(d.id) for d, m, s in texte} | {str(d.id) for d, m, s in nom}

    # Candidats trouvés lexicalement mais absents du top sémantique : on MESURE leur cosinus au
    # lieu de les accepter sur le seul match de mots — sur un gros corpus ce match est un signal
    # faible (« dossier » et « mariage » se croisent dans quantité de documents sans rapport).
    if mesurer_cosinus and type != "text" and sens:
        manquants = [str(d.id) for d, m, s in candidats if str(d.id) not in cos_abs]
        cos_abs.update(await _cosinus_pour(q, manquants, db))

    return Hybride(candidats=candidats, texte=texte, sens=sens, cos_abs=cos_abs, ids_texte=ids_texte,
                   ids_infos={str(d.id) for d, m, s in trouves_infos},
                   moteur_semantique=moteur, repli_texte=repli)


async def rechercher(q: str, *, type: str = "hybrid", limit: int = 20, offset: int = 0,
                     categorie: str | None = None, extension: str | None = None,
                     infos: FiltreInfos | None = None,
                     inclure_non_pertinents: bool = False, question: str | None = None,
                     sans_docs_wiki: bool = False, db: AsyncSession) -> dict:
    """
    Recherche hybride full-text + sémantique dans les documents indexés (corps de `GET /api/search`).
    Le type (`hybrid` | `text` | `semantic`) est validé par l'appelant.
    """
    exclure = None
    if sans_docs_wiki:
        from services.doc_applications import ids_publies_dans_wiki
        exclure = await ids_publies_dans_wiki(db)
    h = await recherche_hybride(q, db, type=type, limit=min(limit + offset + 50, 200),
                                categorie=categorie, extension=extension, infos=infos, par_infos=not sans_docs_wiki,
                                charger_texte=False, exclure=exclure)
    resultats_candidats, cos_abs, ids_texte = h.candidats, h.cos_abs, h.ids_texte
    moteur_semantique, repli_texte = h.moteur_semantique, h.repli_texte

    # Le classement apprend des retours (plan RAG, B4) : les documents jugés pertinents pour des
    # questions proches montent, ceux jugés hors sujet descendent — effet borné, gate inchangé.
    from services import apprentissage_rag
    # Appel direct (mesure B0, chat) sans `question` : on retombe sur la requête.
    question = question if isinstance(question, str) and question.strip() else q
    resultats_candidats, nb_ajustes = apprentissage_rag.ajuster(
        resultats_candidats, await apprentissage_rag.votes_pour(question, db),
        cle=lambda t: str(t[0].id), score=lambda t: t[2], avec_score=lambda t, s: (t[0], t[1], s))

    # Gate appliqué à TOUS les candidats (pas seulement à la page) : `nb_pertinents` doit
    # répondre « aucun document pertinent » pour la recherche entière, pas pour la page 1.
    # On ne retire rien — les non-pertinents restent marqués dans la réponse, ce qui rend
    # « Afficher quand même » instantané côté front, sans second appel.
    haut, bas = pertinence.seuils()
    gate: dict[str, tuple[bool, str]] = {}
    nb_termes = pertinence.compter_termes(q)
    for d, m, s in resultats_candidats:
        doc_id = str(d.id)
        pertinent, etiquette = pertinence.evaluer(
            cos_abs.get(doc_id), doc_id in ids_texte, haut, bas, nb_termes
        )
        # Le lieu demandé est celui de la photo : un cosinus bas (description de l'image) n'y change rien.
        if not pertinent and doc_id in h.ids_infos:
            pertinent, etiquette = True, pertinence.MOYENNE
        gate[doc_id] = (True, etiquette) if inclure_non_pertinents else (pertinent, etiquette)
    nb_pertinents = sum(1 for pertinent, _ in gate.values() if pertinent)

    # Les pertinents D'ABORD, à score égal l'ordre habituel. Le classement reste le score
    # hybride, mais celui-ci est relatif et mêle lexical et sémantique : un faux positif bien
    # « écrit » peut devancer un vrai résultat. Mesuré sur le corpus NAS (56 k docs) : pour
    # « dossier de mariage », les 15 premiers étaient tous non pertinents alors que 34 l'étaient
    # plus bas — sans ce tri, la page 1 filtrée serait vide et la pagination inexploitable.
    resultats_candidats = sorted(
        resultats_candidats, key=lambda t: (not gate[str(t[0].id)][0], -t[2])
    )

    total_filtre = len(resultats_candidats)
    resultats_finaux = resultats_candidats[offset:offset + limit]

    # Les ressources des Dossiers (plan GED-dossiers, lot 1) : une courte liste À CÔTÉ des documents,
    # jamais mêlée à leur classement ni à leur pagination — les documents rendus ne changent pas.
    # Seulement en page 1 et sans filtre propre aux fichiers (catégorie, extension, année, lieu). Le chat ne les
    # demande pas. Un échec ici ne coûte jamais la recherche des documents.
    # Les épisodes de podcast gardés (lot 2) suivent la même règle, dans une liste à eux.
    ressources: list[dict] = []
    episodes: list[dict] = []
    # Les Dossiers du foyer sont fermés aux enfants (services/acces.py) : pas non plus par la recherche.
    from services import audit
    if offset == 0 and not categorie and not extension and not infos and not sans_docs_wiki and audit.role_courant() != "enfant":
        from services import episodes_ged, ressources_ged
        # SAVEPOINT, pas `db.rollback()` : un rollback de session EXPIRE les documents déjà
        # trouvés (resultats_finaux), et leur relecture plus bas tomberait en erreur (chargement
        # implicite interdit en async) → toute la recherche en 500. Le savepoint n'annule que
        # sa sous-transaction, et laisse la transaction utilisable après une erreur SQL.
        try:
            async with db.begin_nested():
                ressources = await ressources_ged.rechercher_ressources(
                    q, db, inclure_non_pertinents=inclure_non_pertinents, par_le_sens=type != "text")
        except Exception as e:  # noqa: BLE001
            log.warning("Recherche dans les Dossiers indisponible", erreur=str(e) or type(e).__name__)
            ressources = []
        try:
            async with db.begin_nested():
                episodes = await episodes_ged.rechercher_episodes(
                    q, db, inclure_non_pertinents=inclure_non_pertinents, par_le_sens=type != "text")
        except Exception as e:  # noqa: BLE001
            log.warning("Recherche dans les épisodes indisponible", erreur=str(e) or type(e).__name__)
            episodes = []

    infos_docs = await infos_ged.connues_pour(db, [d.id for d, _, _ in resultats_finaux])

    return {
        "query": q,
        "type": type,
        "total": total_filtre,
        "offset": offset,
        "limit": limit,
        "has_more": offset + limit < total_filtre,
        "nb_pertinents": nb_pertinents,
        "nb_masques": total_filtre - nb_pertinents,
        "seuils": {"haut": haut, "bas": bas},
        # « indisponible » : la recherche par le sens n'a PAS eu lieu (Ollama occupé ou arrêté) —
        # les résultats ne viennent que du texte, l'écran doit le dire.
        "moteur_semantique": moteur_semantique,
        "repli_texte": repli_texte,
        "apprentissage": nb_ajustes,   # documents dont le rang a bougé grâce aux retours (B4)
        "ressources": ressources,      # ressources des Dossiers (type_resultat « ressource »)
        "episodes": episodes,          # épisodes de podcast gardés (type_resultat « episode »)
        "resultats": [
            {
                **_doc_resultat(d, m, s),
                "infos": infos_docs.get(str(d.id)),
                "type_resultat": "document",
                "pertinence": (
                    round(cos_abs[str(d.id)] * 100) if str(d.id) in cos_abs else None
                ),
                "pertinent": gate[str(d.id)][0],
                "etiquette": gate[str(d.id)][1],
            }
            for d, m, s in resultats_finaux
        ],
    }


async def lister_tags(db: AsyncSession) -> dict:
    """Retourne tous les tags existants avec leur fréquence."""
    stmt = text("""
        SELECT unnest(tags) AS tag, count(*) AS nb
        FROM metadonnees_ia
        WHERE tags IS NOT NULL AND array_length(tags, 1) > 0
        GROUP BY tag
        ORDER BY nb DESC, tag
        LIMIT 2000
    """)
    result = await db.execute(stmt)
    rows = result.fetchall()

    return {
        "total": len(rows),
        "tags": [{"tag": row[0], "nb_documents": row[1]} for row in rows],
    }


async def lister_categories(db: AsyncSession) -> dict:
    """Retourne toutes les catégories existantes avec leur fréquence."""
    stmt = (
        select(MetadonneeIA.categorie, func.count().label("nb"))
        .where(MetadonneeIA.categorie.isnot(None))
        .group_by(MetadonneeIA.categorie)
        .order_by(func.count().desc())
    )
    result = await db.execute(stmt)
    rows = result.all()

    from services import categories as liste_fermee
    return {
        "total": len(rows),
        "categories": [{"categorie": row[0], "nb_documents": row[1]} for row in rows],
        # Liste fermée (A3) + catégories imposées par les règles : ce que propose la correction (B7).
        "liste": [*liste_fermee.LISTE[:-1], *sorted(await liste_fermee.valides_en_plus(db) - set(liste_fermee.LISTE)),
                  liste_fermee.AUTRE],
    }
