"""
GED « dossier par dossier » — plan explorateur, étape 2 (29/11/2026)
====================================================================
Alimente la vue « Dossiers » de la GED et l'écran Sources (maquette A). Tout est AGRÉGÉ EN SQL :
`/documents/tree` rapatriait chaque chemin sous le préfixe pour compter en Python — 283 522 lignes par
clic à la racine de NAS-MATO.

- `emplacements(db)` : les racines (une source SMB, un connecteur, le wiki, un dossier local), avec leurs
  compteurs ;
- `niveau(db, chemin)` : le contenu direct d'un dossier — sous-dossiers comptés, fichiers du niveau
  (au plus `FICHIERS_MAX`, le reste est compté) — et le fil d'Ariane.

Compteurs : `documents`, `sans_texte` (texte extrait vide : rien à chercher ni à analyser), `en_cours`
(en attente d'extraction ou d'analyse), `erreurs`. Les COPIES (`doublon_de`) sont exclues, comme partout :
elles suivent leur original. Portable PostgreSQL (prod) / SQLite (tests) : `strpos` ou `instr`, et pas de
`split_part`. La longueur du texte se lit par `octet_length` en PostgreSQL : la taille stockée, sans
décompresser des centaines de milliers de caractères.
"""
from __future__ import annotations

import re

from sqlalchemy import and_, case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from models.source import Source
from utils.sql_like import motif_like

FICHIERS_MAX = 500
EN_COURS = ("pending", "extracted")


def _dialecte(db: AsyncSession) -> str:
    return db.get_bind().dialect.name


def _pos(d: str, chaine, motif):
    """Position (1-based, 0 si absent) de `motif` dans `chaine`."""
    return func.strpos(chaine, motif) if d == "postgresql" else func.instr(chaine, motif)


def _longueur_texte(d: str):
    """Taille du texte d'après `texte_len` (tenue à jour à l'écriture) : plus de lecture ni de décompression de
    `texte_extrait` sur toute la table. `d` reste en paramètre : même signature pour les deux moteurs."""
    return func.coalesce(Document.texte_len, func.octet_length(Document.texte_extrait), 0)


def _compteurs(d: str) -> list:
    return [
        func.count().label("documents"),
        func.sum(case((func.coalesce(_longueur_texte(d), 0) == 0, 1), else_=0)).label("sans_texte"),
        func.sum(case((Document.statut.in_(EN_COURS), 1), else_=0)).label("en_cours"),
        func.sum(case((Document.statut == "error", 1), else_=0)).label("erreurs"),
    ]


def _dict_compteurs(r) -> dict:
    return {"documents": int(r.documents or 0), "sans_texte": int(r.sans_texte or 0),
            "en_cours": int(r.en_cours or 0), "erreurs": int(r.erreurs or 0)}


def racine_chemin(ch: str) -> str:
    """
    Racine d'un chemin de document = premier niveau navigable.
      - `smb://192.168.42.200/home/x.pdf`  → `smb://192.168.42.200`  (les partages en dessous)
      - `synology://<sid>/rest`            → `synology://<sid>`
      - `wiki://<pageid>`                  → `wiki://`  (tous les docs wiki regroupés)
      - `/app/documents/x.pdf` (local)     → `/app/documents` (1er segment absolu)
    """
    if ch.startswith("wiki://"):
        return "wiki://"
    m = re.match(r"^([a-z0-9]+://[^/]+)", ch)
    if m:
        return m.group(1)
    # Chemin local absolu : on garde le 1er segment comme racine.
    reste = ch.lstrip("/").split("/", 1)[0]
    return "/" + reste if reste else "/"


# Nom d'usage des schémas de chemin, pour nommer une racine dont la source a disparu.
SERVICES = {"gdrive": "Google Drive", "synology": "Synology", "webdav": "WebDAV",
            "remarkable": "reMarkable", "smb": "Partage réseau"}


_EST_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def label_noeud(chemin: str, prefixe: str, libelles: dict[str, str] | None = None) -> str:
    """
    Libellé lisible d'un nœud : dernier segment du chemin.

    **Les racines réseau sont traduites en nom de source** quand on le connaît. Sans ça,
    l'arborescence affichait `a1618c1a-3e14-4953-b3e6-445e428f65c1` — l'identifiant interne
    du connecteur — là où l'utilisateur attend « Google Drive (…) ». Les libellés existent
    en base depuis toujours : c'est seulement la traduction qui manquait.

    Vaut aussi pour SMB : « NAS-MATO » se lit mieux qu'une adresse IP, et c'est le nom que
    l'utilisateur a lui-même donné à sa source.
    """
    if chemin == "wiki://":
        return "Wiki"
    if "://" in chemin and chemin.count("/") == 2:
        schema, hote = chemin.split("://", 1)     # « 192.168.42.200 » ou un UUID de source
        connu = (libelles or {}).get(hote)
        if connu:
            return connu
        # Source disparue : ses documents restent indexés, mais plus aucun libellé ne les
        # nomme. Laisser l'UUID brut serait le pire des deux mondes — illisible ET muet sur
        # la raison. On dit le service et on dit que la source n'existe plus, ce qui rend
        # l'arbitrage possible : réindexer sous une nouvelle source, ou purger.
        if _EST_UUID.match(hote):
            return f"{SERVICES.get(schema, schema)} (source supprimée)"
        return hote
    return chemin.rstrip("/").rsplit("/", 1)[-1] or chemin


async def libelles_sources(db: AsyncSession) -> dict[str, str]:
    """
    Table de traduction « racine technique → nom donné par l'utilisateur ».

    Indexée à la fois par l'**identifiant** de la source (les connecteurs cloud écrivent
    `gdrive://<uuid>/…`) et par son **hôte** (SMB écrit `smb://<ip>/…`) : les deux formes se
    rencontrent dans `documents.chemin`, et une seule table les couvre.
    """
    lignes = (await db.execute(select(Source.id, Source.libelle, Source.hote))).all()
    table: dict[str, str] = {}
    for ident, libelle, hote in lignes:
        if not libelle:
            continue
        table[str(ident)] = libelle
        if hote:
            table[hote] = libelle
    return table


def _filtre_originaux():
    return and_(Document.chemin.isnot(None), Document.chemin != "", Document.doublon_de.is_(None))


def _racine_sql(d: str):
    """Même découpe que `racine_chemin`, en SQL :
    `smb://hote/…` → `smb://hote` ; `wiki://…` → `wiki://` ; `/app/documents/…` → `/app`."""
    ch = Document.chemin
    p = _pos(d, ch, "://")
    apres = func.substr(ch, p + 3)
    q = _pos(d, apres, "/")
    reste_local = func.substr(ch, 2)
    s = _pos(d, reste_local, "/")
    return case(
        (ch.like("wiki://%"), literal("wiki://")),
        (and_(p > 0, q > 0), func.substr(ch, 1, p + 1 + q)),
        (p > 0, ch),
        (s > 0, func.substr(ch, 1, s)),
        else_=ch,
    )


def prefixe_de(chemin: str) -> str:
    """Le préfixe des chemins SOUS un dossier : « smb://h/home » → « smb://h/home/ » ; « wiki:// » inchangé."""
    return chemin if chemin.endswith("/") else chemin + "/"


def fil(chemin: str, libelles: dict[str, str]) -> list[dict]:
    """Fil d'Ariane, de la racine (nommée comme sa source) jusqu'au dossier courant. PURE."""
    racine = racine_chemin(chemin)
    etapes = [{"libelle": label_noeud(racine, "", libelles), "chemin": racine}]
    courant = racine
    for seg in [s for s in chemin[len(racine):].split("/") if s]:
        courant = prefixe_de(courant) + seg
        etapes.append({"libelle": seg, "chemin": courant})
    return etapes


async def emplacements(db: AsyncSession) -> dict:
    """Les racines, avec leurs compteurs, les plus fournies d'abord."""
    d = _dialecte(db)
    racine = _racine_sql(d).label("racine")
    lignes = (await db.execute(
        select(racine, *_compteurs(d)).where(_filtre_originaux()).group_by(racine))).all()
    libelles = await libelles_sources(db)
    sortie = [{"chemin": r.racine, "libelle": label_noeud(r.racine, "", libelles), **_dict_compteurs(r)}
              for r in lignes if r.racine]
    sortie.sort(key=lambda e: (-e["documents"], e["libelle"].lower()))
    totaux = {k: sum(e[k] for e in sortie) for k in ("documents", "sans_texte", "en_cours", "erreurs")}
    return {"chemin": "", "emplacements": sortie, "totaux": totaux}


async def niveau(db: AsyncSession, chemin: str) -> dict:
    """Contenu direct de `chemin` : sous-dossiers comptés, fichiers du niveau, fil d'Ariane, totaux."""
    d = _dialecte(db)
    pre = prefixe_de(chemin)
    sous = and_(_filtre_originaux(), Document.chemin.like(motif_like(pre), escape="\\"))
    reste = func.substr(Document.chemin, len(pre) + 1)
    barre = _pos(d, reste, "/")

    totaux_r = (await db.execute(select(*_compteurs(d)).where(sous))).one()
    seg = func.substr(reste, 1, barre - 1).label("seg")
    rangees = (await db.execute(
        select(seg, *_compteurs(d)).where(sous, barre > 0).group_by(seg))).all()
    dossiers = [{"nom": r.seg, "chemin": pre + r.seg, **_dict_compteurs(r)} for r in rangees if r.seg]
    dossiers.sort(key=lambda x: (-x["documents"], x["nom"].lower()))

    fichiers_r = (await db.execute(
        select(Document.id, Document.nom, Document.chemin, Document.statut, Document.extension,
               func.coalesce(_longueur_texte(d), 0).label("longueur"))
        .where(sous, barre == 0, reste != "")
        .order_by(Document.nom).limit(FICHIERS_MAX + 1))).all()
    fichiers = [{"id": str(r.id), "nom": r.nom, "chemin": r.chemin, "statut": r.statut, "extension": r.extension,
                 "exploitable": bool(r.longueur)} for r in fichiers_r[:FICHIERS_MAX]]

    totaux = _dict_compteurs(totaux_r)
    nb_fichiers = totaux["documents"] - sum(x["documents"] for x in dossiers)
    totaux.update({"dossiers": len(dossiers), "fichiers": nb_fichiers})
    return {"chemin": chemin, "fil": fil(chemin, await libelles_sources(db)), "totaux": totaux,
            "dossiers": dossiers, "fichiers": fichiers, "reste_fichiers": max(0, nb_fichiers - len(fichiers))}
