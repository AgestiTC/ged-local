"""
Périmètre d'un jeton d'automate sur la GED — plan RAG ouvert aux applis (docs/plan-rag-applis.md, étape 1, D2).
==============================================================================================================
Une autre appli locale (NetSight MATO en premier) interroge la GED par `/api/rag/*` avec un jeton `mato_…`.
Elle ne voit que ce que l'administrateur a coché pour CE jeton dans Paramètres :

- des LIEUX : une source entière, ou un partage d'une source SMB → des préfixes de chemin de documents ;
- des CATÉGORIES GED, facultatives : quand il y en a, elles restreignent encore les lieux (jamais l'inverse :
  une catégorie seule n'ouvre pas tout le NAS).

**Refus par défaut** : aucun lieu coché = le jeton ne voit rien (`vide`). Le filtre s'applique DANS la
recherche (`search_service._filtre_sql`, avant la limite), puis une seconde fois en Python avant tout envoi
(`admet`). Une source supprimée ou devenue « rangement » ne compte plus : le périmètre se referme seul.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, select

from logger import get_logger
from models.auth import JetonApi, JetonPerimetre
from models.source import USAGE_GED, Source
from services.erreurs_metier import Interdit, Invalide

log = get_logger(__name__)

TYPE_SOURCE, TYPE_PARTAGE, TYPE_CATEGORIE = "source", "partage", "categorie"
TYPES = (TYPE_SOURCE, TYPE_PARTAGE, TYPE_CATEGORIE)
#: Partages du NAS à traiter comme personnels dans l'écran (jamais cochés d'eux-mêmes).
PARTAGES_PERSONNELS = ("homes", "home")
MAX_ENTREES = 200


@dataclass(frozen=True)
class Perimetre:
    """Ce qu'un jeton peut lire : préfixes de chemin (lieux) et catégories (minuscules ; vide = toutes)."""
    prefixes: tuple[str, ...] = ()
    categories: frozenset[str] = frozenset()
    entrees: tuple[tuple[str, str], ...] = ()     # (type, valeur) tels que cochés, pour la fiche

    @property
    def vide(self) -> bool:
        return not self.prefixes

    def admet(self, chemin: str | None, categorie: str | None) -> bool:
        """Seconde barrière, en Python : le document est-il dans un lieu coché, et d'une catégorie admise ?"""
        c = chemin or ""
        if not any(c.startswith(p + "/") for p in self.prefixes):
            return False
        return not self.categories or (categorie or "").strip().lower() in self.categories

    def conditions_sql(self, chemin: str = "fd.chemin", categorie: str = "fm.categorie") -> tuple[list[str], dict]:
        """
        Conditions à glisser dans un WHERE (PostgreSQL) : intervalle [préfixe/, préfixe0) par préfixe — le
        même tour que le filtre d'accès par dossier, qui passe par l'index `text_pattern_ops` du chemin. Un
        périmètre vide rend une condition toujours fausse : on ne « laisse pas passer » faute de réglage.
        """
        if self.vide:
            return ["1 = 0"], {}
        params: dict = {}
        lieux = []
        for i, p in enumerate(self.prefixes):
            params[f"pp{i}d"], params[f"pp{i}f"] = p + "/", p + "0"
            lieux.append(f"({chemin} ~>=~ :pp{i}d AND {chemin} ~<~ :pp{i}f)")
        conditions = ["(" + " OR ".join(lieux) + ")"]
        if self.categories:
            noms = sorted(self.categories)
            params.update({f"pc{i}": c for i, c in enumerate(noms)})
            conditions.append(f"lower({categorie}) IN ({', '.join(f':pc{i}' for i in range(len(noms)))})")
        return conditions, params

    def fiche(self) -> dict:
        """Résumé sans secret : ce qui est coché, et si le jeton voit quelque chose."""
        return {
            "entrees": [{"type": t, "valeur": v} for t, v in self.entrees],
            "vide": self.vide,
            "resume": {t: sum(1 for x, _ in self.entrees if x == t) for t in TYPES},
        }


# ── Fonctions pures ──────────────────────────────────────────────────

def prefixe_source(source: Source) -> str | None:
    """Préfixe de chemin des documents d'une source entière (None = source sans chemin)."""
    base = (source.chemin_base or "").strip().strip("/")
    if source.type == "smb":
        if not source.hote:
            return None
        return f"smb://{source.hote}" + (f"/{base}" if base else "")
    chemin = (source.chemin_base or "").strip().rstrip("/")
    return chemin or None


def prefixe_partage(source: Source, partage: str) -> str | None:
    """Préfixe de chemin d'un partage d'une source SMB : `smb://hôte/partage` (le partage peut porter un sous-dossier)."""
    p = (partage or "").strip().strip("/")
    if source.type != "smb" or not source.hote or not p:
        return None
    return f"smb://{source.hote}/{p}"


def decouper_partage(valeur: str) -> tuple[str, str]:
    """« <id source>:<partage> » → (id, partage) ; ("", "") si la forme n'y est pas."""
    sid, sep, partage = (valeur or "").partition(":")
    return (sid.strip(), partage.strip()) if sep else ("", "")


def personnel(partage: str) -> bool:
    """Un partage à signaler comme personnel dans l'écran (`homes`, `homes/Tom`…)."""
    tete = (partage or "").strip().strip("/").split("/", 1)[0].lower()
    return tete in PARTAGES_PERSONNELS


# ── Base ────────────────────────────────────────────────────────────

async def _sources_ged(db, ids: set[str]) -> dict[str, Source]:
    uuids = []
    for s in ids:
        try:
            uuids.append(uuid.UUID(s))
        except ValueError:
            continue
    if not uuids:
        return {}
    rows = (await db.execute(select(Source).where(Source.id.in_(uuids)))).scalars().all()
    return {str(s.id): s for s in rows if (s.usage or USAGE_GED) == USAGE_GED}


def _composer(entrees: list[tuple[str, str]], sources: dict[str, Source]) -> Perimetre:
    prefixes: list[str] = []
    categories: set[str] = set()
    for t, v in entrees:
        if t == TYPE_SOURCE:
            s = sources.get(v)
            p = prefixe_source(s) if s else None
        elif t == TYPE_PARTAGE:
            sid, partage = decouper_partage(v)
            s = sources.get(sid)
            p = prefixe_partage(s, partage) if s else None
        else:
            if v.strip():
                categories.add(v.strip().lower())
            continue
        if p and p not in prefixes:
            prefixes.append(p)
    return Perimetre(prefixes=tuple(prefixes), categories=frozenset(categories), entrees=tuple(entrees))


async def charger(db, jeton_id) -> Perimetre:
    """Le périmètre d'un jeton tel qu'il s'applique MAINTENANT (sources relues : une source retirée se referme)."""
    rows = (await db.execute(select(JetonPerimetre).where(JetonPerimetre.jeton_id == jeton_id)
                             .order_by(JetonPerimetre.type, JetonPerimetre.valeur))).scalars().all()
    entrees = [(r.type, r.valeur) for r in rows]
    ids = {v for t, v in entrees if t == TYPE_SOURCE} | {decouper_partage(v)[0] for t, v in entrees if t == TYPE_PARTAGE}
    return _composer(entrees, await _sources_ged(db, ids))


async def remplacer(db, jeton: JetonApi, entrees: list[dict], par: str | None) -> Perimetre:
    """Remplace tout le périmètre d'un jeton par `entrees` ([{type, valeur}]) ; vérifie chaque ligne, puis écrit."""
    if jeton.portee == "agent":
        raise Invalide("Un jeton de poste n'a pas de périmètre GED : il n'atteint que /api/agent.")
    if len(entrees) > MAX_ENTREES:
        raise Invalide(f"Trop d'éléments cochés ({len(entrees)} > {MAX_ENTREES}).")
    propres: list[tuple[str, str]] = []
    for e in entrees:
        t, v = str(e.get("type") or "").strip(), str(e.get("valeur") or "").strip()
        if t not in TYPES or not v:
            raise Invalide(f"Élément de périmètre illisible : {t!r} / {v[:60]!r}.")
        if (t, v) not in propres:
            propres.append((t, v))
    ids = {v for t, v in propres if t == TYPE_SOURCE} | {decouper_partage(v)[0] for t, v in propres if t == TYPE_PARTAGE}
    sources = await _sources_ged(db, ids)
    for t, v in propres:
        if t == TYPE_SOURCE and v not in sources:
            raise Invalide("Source inconnue, ou qui ne sert pas la GED.")
        if t == TYPE_PARTAGE:
            sid, partage = decouper_partage(v)
            s = sources.get(sid)
            if s is None or prefixe_partage(s, partage) is None:
                raise Invalide("Partage inconnu : attendu « <id de source SMB>:<partage> ».")
    await db.execute(delete(JetonPerimetre).where(JetonPerimetre.jeton_id == jeton.id))
    for t, v in propres:
        db.add(JetonPerimetre(jeton_id=jeton.id, type=t, valeur=v, cree_par=par))
    await db.commit()
    p = _composer(propres, sources)
    log.warning("Périmètre GED d'un jeton remplacé", jeton=jeton.nom, par=par, nb=len(propres), vide=p.vide)
    return p


async def effectif(request, db) -> Perimetre | None:
    """
    Le périmètre à appliquer à la requête : celui du jeton qui la porte, ou None pour une personne connectée
    (son périmètre est déjà le filtre d'accès par dossier, posé par la base). Jeton sans lieu coché → 403.
    """
    jeton = getattr(request.state, "jeton", None)
    if jeton is None:
        return None
    p = await charger(db, jeton.id)
    if p.vide:
        log.warning("Jeton refusé sur /api/rag : aucun périmètre GED coché", jeton=jeton.nom)
        raise Interdit("perimetre_vide : aucun lieu de la GED n'est ouvert à ce jeton (Paramètres › Utilisateurs › jetons).")
    return p


# ── Écran Paramètres (étape 2) ──────────────────────────────────────

async def compter(db, perimetre: Perimetre) -> int | None:
    """Documents visibles par le périmètre (PostgreSQL seulement ; None = compte indisponible, 0 si vide)."""
    from sqlalchemy import text

    from services.search_service import sur_postgres

    if perimetre.vide:
        return 0
    if not sur_postgres(db):
        return None
    conds, params = perimetre.conditions_sql("d.chemin", "m.categorie")
    jointure = " JOIN metadonnees_ia m ON m.document_id = d.id" if perimetre.categories else ""
    try:
        n = (await db.execute(text(
            f"SELECT count(*) FROM documents d{jointure} WHERE d.doublon_de IS NULL AND d.statut <> 'absent'"
            f" AND {' AND '.join(conds)}"), params)).scalar()
        return int(n or 0)
    except Exception as e:  # noqa: BLE001 — le compte est une aide, pas une condition
        log.warning("Compte du périmètre indisponible", erreur=str(e) or type(e).__name__)
        return None


async def choix(db) -> dict:
    """Ce que l'écran peut cocher : sources de la GED, leurs partages (les personnels signalés), catégories."""
    from models.source import SourcePartage
    from services.search_listes import lister_categories

    sources = (await db.execute(select(Source).where(Source.usage == USAGE_GED).order_by(Source.libelle))).scalars().all()
    ids = [s.id for s in sources]
    partages = (await db.execute(select(SourcePartage).where(SourcePartage.source_id.in_(ids))
                                 .order_by(SourcePartage.partage))).scalars().all() if ids else []
    cats = await lister_categories(db)
    comptes = {c["categorie"]: c["nb_documents"] for c in cats["categories"]}
    noms = list(dict.fromkeys([*(c["categorie"] for c in cats["categories"]), *cats.get("liste", [])]))
    return {
        "sources": [{"id": str(s.id), "libelle": s.libelle, "type": s.type, "hote": s.hote,
                     "chemin_base": s.chemin_base, "actif": bool(s.actif)} for s in sources],
        "partages": [{"source_id": str(p.source_id), "partage": p.partage, "suivi": bool(p.suivi),
                      "personnel": personnel(p.partage)} for p in partages],
        "categories": [{"categorie": n, "nb_documents": comptes.get(n, 0)} for n in noms],
    }
