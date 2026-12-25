"""
Extraits de la GED pour une question — partagés par le chat (routers/generate.py) et les applis (/api/rag).
=========================================================================================================
Sorti de `routers/generate.py` le 25/12/2026 (plan RAG ouvert aux applis, étape 1) : la même chaîne sert
désormais deux fois — mots-clés de la question → recherche de la page GED (gate de pertinence) → passage
indexé le plus proche pour les documents longs (plan RAG, B1). Un `perimetre` (services/rag_perimetre.py)
restreint la recherche aux lieux et catégories ouverts à un jeton ; None = aucune restriction propre (la
personne connectée est déjà filtrée par la base).
"""
from __future__ import annotations

import re

from sqlalchemy import select

from logger import get_logger
from models.document import Document

log = get_logger(__name__)

QUESTION_MAX = 500      # caractères de la question transmis à la recherche et aux passages
REQUETE_MAX = 200
# Mots d'une QUESTION (interrogation, politesse, verbes de demande) à retirer pour en faire une
# requête de recherche, en plus des mots vides de `pertinence`. « Quel est la licence d'athlétisme
# de Thomas ? » → « licence athlétisme thomas », la requête qui trouve l'attestation dans la GED.
MOTS_QUESTION = frozenset("""
    quel quelle quels quelles quoi comment combien où quand pourquoi qu ce cela ça
    peux peut pouvez pourrais pourriez donne donner donnez dis dire dites trouve trouver trouvez
    cherche chercher montre montrer montrez connais connaître sais savoir rappelle rappeler
    svp stp merci bonjour il ils elles y
""".split())


def requete_mots_cles(question: str) -> str:
    """Question → requête de mots-clés (ordre conservé, sans doublon, bornée). Fonction pure."""
    from services.pertinence import _MOTS_VIDES

    mots = re.findall(r"\w+", (question or "").lower())
    utiles = [m for m in mots if len(m) > 1 and m not in _MOTS_VIDES and m not in MOTS_QUESTION]
    return " ".join(dict.fromkeys(utiles))[:REQUETE_MAX].strip()


async def rechercher_pertinents(question: str, nb: int, *, perimetre=None) -> list[dict]:
    """
    La recherche de la page GED, lancée avec les mots-clés de la question : ne garde que les
    documents que le gate juge PERTINENTS (même règle qu'à l'écran). Rend des dicts au format des
    candidats de `qa_service` ({id, nom, texte, meta_texte}) complétés de chemin, extension, catégorie,
    score et pertinence. Un échec → [] : l'appelant garde son repli.
    """
    from database import AsyncSessionLocal
    from services import search_service

    requete = requete_mots_cles(question)
    if not requete:
        return []
    try:
        async with AsyncSessionLocal() as db:
            rep = await search_service.rechercher(
                q=requete, type="hybrid", limit=nb, offset=0, categorie=None, extension=None,
                inclure_non_pertinents=False, question=question, sans_docs_wiki=True, perimetre=perimetre, db=db)
            pertinents = [r for r in rep.get("resultats", []) if r.get("pertinent")][:nb]
            if not pertinents:
                return []
            docs = {str(d.id): d for d in
                    (await db.execute(select(Document).where(Document.id.in_([r["id"] for r in pertinents])))).scalars()}
    except Exception as e:  # noqa: BLE001 — un échec de recherche ne doit pas casser l'appelant
        log.warning("Recherche par mots-clés indisponible", erreur=str(e) or type(e).__name__)
        return []

    candidats = []
    for r in pertinents:
        meta = r.get("metadonnees_ia") or {}
        meta_texte = " ".join(filter(None, [meta.get("resume"), " ".join(meta.get("tags") or [])]))
        d = docs.get(r["id"])
        candidats.append({"id": r["id"], "nom": r["nom"], "texte": (d.texte_extrait or "") if d else "",
                          "meta_texte": meta_texte, "chemin": d.chemin if d else None,
                          "extension": r.get("extension"), "categorie": meta.get("categorie"),
                          "score": r.get("score"), "pertinence": r.get("pertinence")})
    return candidats


async def extraits(question: str, candidats: list[dict], nb: int, taille: int) -> list[dict]:
    """
    Pour chaque candidat retenu, l'extrait à montrer au modèle (ou à rendre à l'appli) : le texte s'il
    tient dans `taille`, sinon ses passages indexés les plus proches de la question (B1), sinon son début ;
    à défaut de texte, le résumé/tags (image sans OCR). Rend [{id, nom, extrait, passages, …candidat}] —
    `passages` = indices des morceaux réellement envoyés ([] = début du texte ou texte entier).
    """
    from services import passages as passages_proches

    retenus = candidats[:nb]
    longs = [c.get("id") for c in retenus if len((c.get("texte") or "").strip()) > taille and c.get("id")]
    proches = await passages_proches.meilleurs_passages(question[:QUESTION_MAX], longs) if longs else {}
    sortie = []
    for c in retenus:
        brut = (c.get("texte") or "").strip() or (c.get("meta_texte") or "").strip()
        extrait = passages_proches.extrait_pour(brut, proches.get(str(c.get("id"))), taille)
        if not extrait:
            continue
        envoyes = [i for i, _ in sorted(proches.get(str(c.get("id"))) or [])] if extrait.startswith("[…]") else []
        sortie.append({**c, "extrait": extrait, "passages": envoyes})
    return sortie
