"""
Arbre des documents indexés, niveau par niveau — agrégé EN SQL (item « 8 bis » de l'épic cohérence-structure)
=============================================================================================================
`GET /documents/tree` (sélecteur « Parcourir » de Créer) chargeait tous les chemins sous le préfixe pour
compter les sous-dossiers en Python : sur 229 000 documents, déplier la racine rapatriait des centaines de
milliers de lignes. Ici PostgreSQL compte (`GROUP BY` sur le premier segment du reste du chemin) et seuls les
FICHIERS DIRECTS du niveau sont lus, avec leurs détails.

Contrat inchangé : mêmes clés, même tri, mêmes racines. Les copies (`doublon_de`) sont comptées, comme avant
(contrairement à `/documents/dossiers`). Portable PostgreSQL / SQLite : `strpos` ou `instr`, `substr`, `ltrim` ;
seule la racine des chemins `scheme://hôte` s'écrit par expression régulière en PostgreSQL (repli SQLite : le
texte avant `://` ne contient pas de `/`).
"""
from __future__ import annotations

from sqlalchemy import case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from services.documents_maintenance import AVEC_TEXTE, LONGUEUR_TEXTE
from services.dossiers_ged import label_noeud, libelles_sources
from utils.sql_like import commence_par

_SCHEMA_HOTE = r"^[a-z0-9]+://[^/]+"

# Plafonds : au-delà, la réponse porte `tronque: true` (absent sinon) plutôt que de tout rapatrier.
FICHIERS_NIVEAU_MAX = 2000
FICHIERS_PLAT_MAX = 20000


def normaliser_prefixe(prefixe: str) -> str:
    """Préfixe de « contenu du dossier » : toujours terminé par `/` (`smb://h` → `smb://h/`, `wiki://` inchangé).
    Sans cela `…/y1` attraperait `…/y10` et `smb://h` le voisin `smb://h2`. '' (racines) reste vide."""
    return prefixe if not prefixe or prefixe.endswith("/") else prefixe + "/"


def _pos(d: str, chaine, motif):
    """Position (1-based, 0 si absent) de `motif` dans `chaine`."""
    return func.strpos(chaine, motif) if d == "postgresql" else func.instr(chaine, motif)


def _dialecte(db: AsyncSession) -> str:
    return db.get_bind().dialect.name


def _filtres(prefixe: str, texte: bool) -> list:
    """Document indexé (chemin non NULL), porteur de texte si demandé, sous le préfixe (LIKE échappé, servi
    par `idx_documents_chemin_motif`) — vérifié en plus à la casse près, SQLite ignorant la casse en LIKE."""
    f = [Document.chemin.isnot(None)]
    if texte:
        f.append(AVEC_TEXTE)
    p = normaliser_prefixe(prefixe)
    if p:
        f += [commence_par(Document.chemin, p), func.substr(Document.chemin, 1, len(p)) == p]
    return f


# Longueur du texte, NULL quand elle est INCONNUE (ni `texte_len` ni `texte_extrait`) : le front ne doit pas la
# prendre pour 0. Le filtre « avec texte » garde, lui, la définition à repli 0 (`AVEC_TEXTE`).
_LONGUEUR_OU_NULL = func.coalesce(Document.texte_len, func.octet_length(Document.texte_extrait))


def _racine_sql(d: str):
    """Même découpe que `dossiers_ged.racine_chemin` : `wiki://` ; `scheme://hôte` ; sinon « / » + 1er segment."""
    ch = Document.chemin
    nu = func.ltrim(ch, "/")
    s = _pos(d, nu, "/")
    local = literal("/") + case((s > 0, func.substr(nu, 1, s - 1)), else_=nu)
    if d == "postgresql":
        schema = func.substring(ch, _SCHEMA_HOTE)
        quand = schema.isnot(None)
    else:
        p = _pos(d, ch, "://")
        apres = func.substr(ch, p + 3)
        q = _pos(d, apres, "/")
        quand = (p > 1) & (func.substr(ch, 1, p - 1).notlike("%/%")) & (func.length(apres) > 0) & (func.substr(apres, 1, 1) != "/")
        schema = case((q > 0, func.substr(ch, 1, p + 1 + q)), else_=ch)
    return case((ch.like("wiki://%"), literal("wiki://")), (quand, schema), else_=local)


def _reste(prefixe: str):
    """Reste du chemin après le préfixe (normalisé), sans `/` de tête."""
    return func.ltrim(func.substr(Document.chemin, len(normaliser_prefixe(prefixe)) + 1), "/")


def requete_agregat(db: AsyncSession, prefixe: str, texte: bool):
    """La requête de comptage : (racine | 1er segment du reste) → nombre de documents."""
    d = _dialecte(db)
    if not prefixe:
        cle = _racine_sql(d).label("cle")
        return select(cle, func.count().label("nb")).where(*_filtres("", texte)).group_by(cle)
    reste = _reste(prefixe)
    barre = _pos(d, reste, "/")
    cle = func.substr(reste, 1, barre - 1).label("cle")
    return select(cle, func.count().label("nb")).where(*_filtres(prefixe, texte), barre > 0).group_by(cle)


async def niveau_arbre(db: AsyncSession, prefixe: str, texte: bool) -> dict:
    """Contenu direct de `prefixe` ('' = racines) : sous-dossiers comptés + fichiers du niveau, détaillés."""
    # Traduction des racines techniques : utile au seul niveau racine (plus bas, les segments sont des noms).
    libelles = await libelles_sources(db) if not prefixe else {}
    base = prefixe.rstrip("/")
    comptes = (await db.execute(requete_agregat(db, prefixe, texte))).all()
    dossiers = [(c if not prefixe else f"{base}/{c}", int(n)) for c, n in comptes if c is not None]
    fichiers: list[dict] = []
    tronque = False
    if prefixe:
        reste = _reste(prefixe)
        rows = (await db.execute(
            select(Document.id, Document.nom, Document.extension, Document.statut, Document.taille_octets,
                   Document.chemin, Document.doublon_de,
                   _LONGUEUR_OU_NULL.label("texte_longueur"))   # NULL = inconnue (repli octet_length déjà fait)
            .where(*_filtres(prefixe, texte), reste != "", _pos(_dialecte(db), reste, "/") == 0)
            .order_by(func.lower(Document.nom), Document.id).limit(FICHIERS_NIVEAU_MAX + 1)
        )).all()
        tronque = len(rows) > FICHIERS_NIVEAU_MAX
        rows = rows[:FICHIERS_NIVEAU_MAX]
        fichiers = [
            {"id": str(r[0]), "nom": r[1], "extension": r[2], "statut": r[3],
             "taille_octets": r[4], "chemin": r[5], "copie": r[6] is not None,
             "texte_longueur": None if r[7] is None else int(r[7]), "exploitable": bool(r[7])}
            for r in rows
        ]
        fichiers.sort(key=lambda f: (f["nom"] or "").lower())
    sortie = sorted(({"chemin": c, "nom": label_noeud(c, prefixe, libelles), "nb": n} for c, n in dossiers),
                    key=lambda x: x["nom"].lower())
    rep = {"prefixe": prefixe, "dossiers": sortie, "fichiers": fichiers}
    if tronque:
        rep["tronque"] = True
    return rep


async def fichiers_a_plat(db: AsyncSession, prefixe: str, texte: bool) -> tuple[list[dict], bool]:
    """TOUS les fichiers sous le préfixe (récursif) — « cocher tout le dossier » — avec de quoi estimer le
    contexte : taille du fichier et longueur du texte (`texte_len`, repli `octet_length`, None si inconnue).
    Plafonné à `FICHIERS_PLAT_MAX` ; le second élément dit si la liste a été coupée."""
    rows = (await db.execute(
        select(Document.id, Document.nom, Document.taille_octets, _LONGUEUR_OU_NULL.label("texte_longueur"))
        .where(*_filtres(prefixe, texte))
        .order_by(Document.chemin, Document.id).limit(FICHIERS_PLAT_MAX + 1)
    )).all()
    tronque = len(rows) > FICHIERS_PLAT_MAX
    return [{"id": str(r[0]), "nom": r[1], "taille_octets": r[2],
             "texte_longueur": None if r[3] is None else int(r[3])} for r in rows[:FICHIERS_PLAT_MAX]], tronque
