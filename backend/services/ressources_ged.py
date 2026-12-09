"""
Les ressources des Dossiers dans la recherche de la GED — plan GED-dossiers, lot 1
==================================================================================
Deux catalogues restent distincts (docs/plan-ged-dossiers.md §3) : les `documents` sont des
fichiers, les `ressources` des pointeurs (podcast, livre, association…). C'est la RECHERCHE qui
les réunit : `GET /api/search` rend, à côté des documents, une courte liste « Dans vos dossiers ».

- **Par les mots** : toujours, et sans rien indexer — le texte des ressources est déjà en base.
  PostgreSQL calcule le `tsvector` à la volée : quelques centaines de lignes, pas d'index utile.
- **Par le sens** : une fois le dossier indexé (bouton « Indexer ce dossier », tâche
  `dossier_indexer`, IA LOCALE seulement — aucune sortie réseau). Vecteurs dans `vecteurs_dossiers`.

Ce qu'on indexe d'une ressource : titre, auteur, note, résumé IA, tags, contenu (plan §3).
Le même gate de pertinence que les documents décide de ce qui est montré : une ressource sans
rapport avec la requête ne s'affiche pas. Les ressources sont PLAFONNÉES (`LIMITE`) : un dossier
de 100 entrées ne doit pas noyer les documents (plan §5, « Bruit »).
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
import uuid
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from sqlalchemy import bindparam, delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.dossier import DossierThematique, Ressource
from models.vecteur_dossier import VecteurDossier
from services import pertinence

log = get_logger(__name__)

LIMITE = 5          # ressources montrées au plus à côté des documents
NOTE_MAX = 240      # extrait de la note rendu dans un résultat
CANDIDATS = 40      # candidats demandés à chaque signal avant le gate
TEXTE_MAX = 8000    # caractères vectorisés au plus par ressource


def texte_ressource(r: Ressource) -> str:
    """Le texte cherchable d'une ressource : ce qu'elle est, et ce qu'on en a dit."""
    tags = " ".join(str(t) for t in (r.tags or []) if t)
    morceaux = [r.titre, r.auteur, r.note, r.resume_ia, tags, r.contenu]
    # Plafonné : un article entier en `contenu` multiplierait les appels à l'IA locale pour une seule
    # fiche, sans gain pour la retrouver (titre, note et résumé disent déjà de quoi elle parle).
    return "\n".join(m.strip() for m in morceaux if m and m.strip())[:TEXTE_MAX]


def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def _sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def _mots(q: str) -> list[str]:
    return [m for m in re.split(r"\W+", _sans_accents(q)) if len(m) >= 3]


async def ids_famille(db: AsyncSession, dossier_id: uuid.UUID) -> list[uuid.UUID]:
    """Le dossier et tous ses sous-dossiers (« Indexer ce dossier » couvre la famille entière)."""
    ids, a_voir = [dossier_id], [dossier_id]
    while a_voir:
        enfants = list((await db.execute(
            select(DossierThematique.id).where(DossierThematique.parent_id.in_(a_voir))
        )).scalars())
        enfants = [e for e in enfants if e not in ids]
        ids += enfants
        a_voir = enfants
    return ids


async def _empreintes(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, set[tuple[str, str]]]:
    """(empreinte, modèle) des vecteurs déjà calculés, par ressource."""
    if not ids:
        return {}
    rows = (await db.execute(
        select(VecteurDossier.ressource_id, VecteurDossier.empreinte, VecteurDossier.modele)
        .where(VecteurDossier.ressource_id.in_(ids)).distinct()
    )).all()
    faits: dict[uuid.UUID, set[tuple[str, str]]] = {}
    for rid, emp, modele in rows:
        faits.setdefault(rid, set()).add((emp, modele))
    return faits


def _modele() -> str:
    from services import runtime_config
    return runtime_config.modele_embeddings() or ""


async def etat_indexation(db: AsyncSession, dossier_id: uuid.UUID) -> dict:
    """Combien de ressources de la famille sont cherchables par le sens, avec leur texte ACTUEL."""
    ids = await ids_famille(db, dossier_id)
    ressources = list((await db.execute(select(Ressource).where(Ressource.dossier_id.in_(ids)))).scalars())
    faits = await _empreintes(db, [r.id for r in ressources])
    modele = _modele()
    a_jour = sum(1 for r in ressources if (empreinte(texte_ressource(r)), modele) in faits.get(r.id, set()))
    return {"total": len(ressources), "a_jour": a_jour, "a_indexer": len(ressources) - a_jour}


async def indexer_dossier(dossier_id: uuid.UUID, service, session_factory: Callable,
                          report: Callable[[int, str], Awaitable[None]] | None = None,
                          annule: Callable[[], bool] = lambda: False) -> dict:
    """
    Calcule les vecteurs des ressources de la famille dont le texte a changé (ou jamais indexées).

    Comme `ia_embed` : le calcul (appels Ollama) se fait SANS session ouverte, puis chaque
    ressource est remplacée dans une transaction courte. Une ressource modifiée pendant le calcul
    est laissée pour la prochaine fois (son texte n'est plus celui qu'on a vectorisé) ; une
    ressource supprimée entre-temps est simplement ignorée.
    """
    async with session_factory() as db:
        ids = await ids_famille(db, dossier_id)
        ressources = list((await db.execute(select(Ressource).where(Ressource.dossier_id.in_(ids)))).scalars())
        textes = {r.id: texte_ressource(r) for r in ressources}
        faits = await _empreintes(db, list(textes))
    modele = _modele()
    a_faire = [rid for rid, t in textes.items() if t and (empreinte(t), modele) not in faits.get(rid, set())]

    indexees = changees = 0
    interrompu = False
    for n, rid in enumerate(a_faire, start=1):
        if annule():
            interrompu = True
            break
        texte = textes[rid]
        lignes = await service.calculer(texte)
        async with session_factory() as db:
            r = await db.get(Ressource, rid)
            if r is None or texte_ressource(r) != texte or not lignes:
                changees += 1
                continue
            await db.execute(delete(VecteurDossier).where(VecteurDossier.ressource_id == rid))
            emp = empreinte(texte)
            for i, morceau, _vecteur, petit, modele_ligne in lignes:
                db.add(VecteurDossier(ressource_id=rid, chunk_index=i, chunk_text=morceau, empreinte=emp,
                                      embedding_small=petit, modele=modele_ligne or modele))
            await db.commit()
        indexees += 1
        if report:
            await report(min(99, 5 + int(90 * n / len(a_faire))), f"{n} / {len(a_faire)} ressources indexées")

    resultat = {"total": len(textes), "deja_a_jour": len(textes) - len(a_faire), "indexees": indexees,
                "laissees": changees, "interrompu": interrompu}
    log.info("Dossier indexé", dossier=str(dossier_id), **resultat)
    return resultat


# ── Recherche ─────────────────────────────────────────────────────────────────────────────────

# Plafonné : `contenu` peut être un texte entier, et un tsvector au-delà de 1 Mo fait échouer TOUTE la
# requête (cf. extraction.TEXTE_MAX pour les documents) — une seule ressource longue suffirait.
_TEXTE_SQL = ("coalesce(r.titre,'') || ' ' || coalesce(r.auteur,'') || ' ' || left(coalesce(r.note,''), 20000) || ' ' || "
              "left(coalesce(r.resume_ia,''), 20000) || ' ' || left(coalesce(r.contenu,''), 200000) || ' ' || "
              "coalesce(r.tags::text,'')")


def _ids(rid) -> uuid.UUID:
    return rid if isinstance(rid, uuid.UUID) else uuid.UUID(str(rid))


async def _par_les_mots(q: str, db: AsyncSession, dossiers: list[uuid.UUID] | None = None,
                        un_mot: bool = False) -> dict[uuid.UUID, float]:
    """Ressources dont le texte contient les termes de la requête → score lexical. `dossiers` filtre
    AVANT la limite (une proposition de jalon ne doit pas se perdre derrière les autres dossiers)."""
    if db.get_bind().dialect.name == "postgresql":
        tsq = "replace(plainto_tsquery('french', :q)::text, ' & ', ' | ')::tsquery" if un_mot else "plainto_tsquery('french', :q)"
        filtre = "AND r.dossier_id IN :dossiers" if dossiers is not None else ""
        stmt = text(f"""
            SELECT r.id, ts_rank(to_tsvector('french', {_TEXTE_SQL}), {tsq}) AS score
            FROM ressources r
            WHERE to_tsvector('french', {_TEXTE_SQL}) @@ {tsq} {filtre}
            ORDER BY score DESC LIMIT :limit
        """)
        params = {"q": q, "limit": CANDIDATS}
        if dossiers is not None:
            if not dossiers:
                return {}
            stmt = stmt.bindparams(bindparam("dossiers", expanding=True))
            params["dossiers"] = list(dossiers)
        rows = (await db.execute(stmt, params)).all()
        return {_ids(rid): float(s) for rid, s in rows}
    # SQLite (tests) : tous les mots significatifs présents, sans accents ni casse.
    mots = _mots(q)
    if not mots:
        return {}
    requete = select(Ressource)
    if dossiers is not None:
        requete = requete.where(Ressource.dossier_id.in_(list(dossiers)))
    trouves: dict[uuid.UUID, float] = {}
    for r in (await db.execute(requete)).scalars():
        t = _sans_accents(texte_ressource(r))
        n = sum(m in t for m in mots)
        if n == len(mots) or (un_mot and n):
            trouves[r.id] = float(n)
    return trouves


async def _par_le_sens(q: str, db: AsyncSession, dossiers: list[uuid.UUID] | None = None,
                       aussi: set[uuid.UUID] | frozenset = frozenset()) -> dict[uuid.UUID, float] | None:
    """
    Cosinus (préfixe 1024-d) des ressources indexées les plus proches de la requête, plus celui des
    ressources `aussi` (trouvées par les mots) hors de ce top : comme pour les documents, un match
    lexical sans cosinus mesuré serait jugé sur le seul mot. None = la mesure n'a pas eu lieu (IA locale
    injoignable, ou SQLite) — distinct de {} (mesurée, rien de proche).
    """
    if db.get_bind().dialect.name != "postgresql":
        return None
    from services.search_service import embed_query
    from utils.vectors import matryoshka_prefix
    vecteur = await embed_query(q)
    petit = matryoshka_prefix(vecteur) if vecteur else None
    if petit is None:
        return None
    qs = "[" + ",".join(str(v) for v in petit) + "]"
    filtre = "AND v.ressource_id IN (SELECT id FROM ressources WHERE dossier_id IN :dossiers)" if dossiers is not None else ""
    stmt = text(f"""
        SELECT v.ressource_id, MIN(v.embedding_small <=> CAST(:qs AS vector)) AS dist
        FROM vecteurs_dossiers v WHERE v.embedding_small IS NOT NULL {filtre}
        GROUP BY v.ressource_id ORDER BY dist LIMIT :limit
    """)
    params = {"qs": qs, "limit": CANDIDATS}
    if dossiers is not None:
        if not dossiers:
            return {}
        stmt = stmt.bindparams(bindparam("dossiers", expanding=True))
        params["dossiers"] = list(dossiers)
    res = {_ids(rid): 1.0 - float(d) for rid, d in (await db.execute(stmt, params)).all()}
    manquants = [i for i in aussi if i not in res]
    if manquants:
        rows = (await db.execute(text("""
            SELECT ressource_id, MIN(embedding_small <=> CAST(:qs AS vector)) AS dist
            FROM vecteurs_dossiers WHERE embedding_small IS NOT NULL AND ressource_id IN :ids
            GROUP BY ressource_id
        """).bindparams(bindparam("ids", expanding=True)), {"qs": qs, "ids": manquants})).all()
        res.update({_ids(rid): 1.0 - float(d) for rid, d in rows})
    return res


def url_http(u) -> str | None:
    """
    Une adresse rendue dans un `href` (ou envoyée à une enceinte) n'est gardée que si elle est http(s).
    `javascript:`, `data:`, `file:`… → None. Trop longue → None (tronquer une URL la casserait).
    """
    if not isinstance(u, str):
        return None
    u = u.strip()
    if not u or len(u) > 2000:
        return None
    try:
        parts = urlsplit(u)
    except ValueError:
        return None
    return u if parts.scheme.lower() in ("http", "https") and parts.netloc else None


def _extrait(note: str | None) -> str | None:
    if not note:
        return None
    note = " ".join(note.split())
    return note if len(note) <= NOTE_MAX else note[:NOTE_MAX - 1].rstrip() + "…"


async def rechercher_ressources(q: str, db: AsyncSession, *, inclure_non_pertinents: bool = False,
                                par_le_sens: bool = True, limite: int = LIMITE,
                                dossiers: list[uuid.UUID] | None = None,
                                mesure: dict | None = None, un_mot: bool = False) -> list[dict]:
    """
    Les ressources des Dossiers qui répondent à `q`, au même gate que les documents. `dossiers` restreint
    la recherche (avant la limite). `mesure`, si fourni, reçoit `sens` = la mesure par le sens a eu lieu.
    `un_mot` : par les mots, UN terme suffit (repli d'une proposition sans IA) au lieu de tous.
    """
    lexical = await _par_les_mots(q, db, dossiers, un_mot)
    sens_ou_rien = await _par_le_sens(q, db, dossiers, aussi=set(lexical)) if par_le_sens else None
    if mesure is not None:
        mesure["sens"] = sens_ou_rien is not None
    sens = sens_ou_rien or {}
    candidats = set(lexical) | set(sens)
    if not candidats:
        return []
    haut, bas = pertinence.seuils()
    nb_termes = pertinence.compter_termes(q)
    lignes = (await db.execute(
        select(Ressource, DossierThematique)
        .join(DossierThematique, DossierThematique.id == Ressource.dossier_id)
        .where(Ressource.id.in_(list(candidats)))
    )).all()
    resultats = []
    for r, d in lignes:
        cos = sens.get(r.id)
        pertinent, etiquette = pertinence.evaluer(cos, r.id in lexical, haut, bas, nb_termes)
        if not (pertinent or inclure_non_pertinents):
            continue
        resultats.append({
            "type_resultat": "ressource",
            "id": str(r.id),
            "titre": r.titre,
            "auteur": r.auteur,
            "type": r.type,
            "url": url_http(r.url),
            "note": _extrait(r.note or r.resume_ia),
            "active": r.active,
            "dossier": {"id": str(d.id), "titre": d.titre, "slug": d.slug},
            "pertinence": round(cos * 100) if cos is not None else None,
            "pertinent": pertinent,
            "etiquette": etiquette,
            "_cle": (not pertinent, -(cos if cos is not None else 0.0), -lexical.get(r.id, 0.0), r.titre.lower()),
        })
    resultats.sort(key=lambda x: x["_cle"])
    for x in resultats:
        del x["_cle"]
    return resultats[:limite]
