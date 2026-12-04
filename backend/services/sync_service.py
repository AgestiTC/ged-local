"""
Synchronisation incrémentale — état réel (NAS/disque) ↔ index
==============================================================
Compare ce qui existe **sur la source** à ce qui est **en base**, et n'agit que sur les
écarts. Contrairement à l'indexation (qui parcourt et retraite tout), une synchro ne
télécharge que les fichiers réellement nouveaux ou modifiés.

Quatre écarts, quatre traitements :

| Écart          | Détection                                    | Action                                   |
|----------------|----------------------------------------------|------------------------------------------|
| **Nouveau**    | chemin absent de l'index                     | pipeline complet (Tika → IA → embeddings)|
| **Modifié**    | taille OU date de modif différente           | ré-extraction + archivage d'une `version`|
| **Déplacé**    | même nom + même taille qu'un disparu         | simple UPDATE du chemin (aucun transfert)|
| **Absent**     | en index, plus sur la source                 | `statut='absent'` — **jamais supprimé**  |

Le walk réseau reste le coût dominant : il ne renvoie que des métadonnées (nom, taille,
date), donc **aucun octet de contenu n'est transféré pour les fichiers inchangés**.
"""

import asyncio
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from database import AsyncSessionLocal
from logger import get_logger
from models.document import Document
from models.source import PROFIL_CATALOGUE, PROFIL_COMPLET
from services import smb_service

log = get_logger(__name__)

# Tolérance sur les dates : les systèmes de fichiers n'ont pas tous la même granularité
# (FAT arrondit à 2 s, SMB renvoie un flottant, PostgreSQL stocke à la microseconde).
# Sans marge, chaque synchro reclasserait tout le corpus en « modifié ».
TOLERANCE_MTIME_S = 5.0

# En deçà de cet écart entre `date_import` et `date_modification_fichier`, la date stockée est
# celle du FICHIER TEMPORAIRE de rapatriement SMB — un artefact des indexations antérieures à
# `chemin_logique`/`mtime_fichier`. Elle ne dit rien du fichier sur le NAS : on l'ignore et on
# se rabat sur la taille. Les documents (re)traités depuis portent la vraie date.
ARTEFACT_TEMP_S = 300.0

# Fichiers en échec NOMMÉS dans le récap d'une synchro (le nombre, lui, est toujours exact).
MAX_ECHECS_NOMMES = 20


# ─── Énumération de la source ────────────────────────────────────────────────

async def _lister_smb(src, partage: str, chemin: str, secret: str | None, extensions,
                     illisibles: list[str] | None = None) -> dict[str, dict]:
    """{chemin_logique -> {chemin, taille, mtime, rel}} pour un sous-dossier d'un partage. Les
    sous-dossiers refusés par le NAS sont ajoutés à `illisibles` (chemins smb:// complets)."""
    entrees = await smb_service.walk_files(
        src.hote, partage, chemin, src.identifiant, secret, src.domaine, extensions
    )
    if illisibles is not None:
        illisibles.extend(f"smb://{src.hote}/{partage}{rel}" for rel in getattr(entrees, "illisibles", []))
    distants = {}
    for e in entrees:
        chemin_doc = f"smb://{src.hote}/{partage}{e['rel']}"
        distants[chemin_doc] = {"chemin": chemin_doc, "rel": e["rel"],
                                "taille": int(e["taille"]), "mtime": e.get("mtime")}
    return distants


async def _lister_racine_smb(src, partage: str, secret: str | None, extensions) -> dict[str, dict]:
    """Les FICHIERS posés à la racine d'un partage (non récursif) — plan partages, étape 4a. Avant, chacun
    était pris pour un dossier (« Unable to open directory », 175 échecs en 3 jours sur `photo`)."""
    from services.sources_partages import _fichier_retenu
    entrees = await smb_service.browse(src.hote, partage, "/", src.identifiant, secret, src.domaine)
    distants = {}
    for e in entrees:
        if e["dossier"] or not _fichier_retenu(e["nom"], extensions):
            continue
        chemin_doc = f"smb://{src.hote}/{partage}/{e['nom']}"
        distants[chemin_doc] = {"chemin": chemin_doc, "rel": "/" + e["nom"], "taille": int(e["taille"]),
                                "mtime": e.get("mtime")}
    return distants


async def _lister_local(src, chemin: str, extensions) -> dict[str, dict]:
    """Idem pour une source locale (volume monté). Le `stat` est déporté en thread."""
    from services.folder_watcher import _est_cache
    from utils.file_utils import sous_chemin

    cible = sous_chemin(src.chemin_base, chemin)   # refuse un `..` qui sortirait de la source

    def _scan() -> dict[str, dict]:
        trouves = {}
        for f in cible.rglob("*"):
            try:
                if not f.is_file() or _est_cache(f):
                    continue
                if f.suffix.lstrip(".").lower() not in extensions:
                    continue
                st = f.stat()
                cle = str(f.resolve())
                trouves[cle] = {"chemin": cle, "rel": cle, "taille": st.st_size, "mtime": st.st_mtime}
            except OSError:
                continue  # fichier disparu/illisible en cours de scan → ignoré
        return trouves

    return await asyncio.to_thread(_scan)


def _like_prefixe(prefixe: str) -> str:
    """
    Échappe les jokers SQL du préfixe. `_` et `%` sont **courants dans les noms de fichiers**
    (`01_bebe`) et valent « n'importe quel caractère » dans un LIKE : sans échappement, la photo
    de l'index déborderait sur des dossiers voisins, qui seraient alors vus comme « absents ».
    """
    return prefixe.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


async def _lister_index(prefixe: str, directs: bool = False) -> dict[str, dict]:
    """Photo de l'index sous ce préfixe : {chemin -> {id, taille, mtime, import, statut}}.
    `directs` : seulement les fiches posées DIRECTEMENT sous le préfixe (racine d'un partage)."""
    async with AsyncSessionLocal() as db:
        req = (select(Document.id, Document.chemin, Document.taille_octets,
                      Document.date_modification_fichier, Document.date_import, Document.statut)
               .where(Document.chemin.like(_like_prefixe(prefixe), escape="\\")))
        if directs:
            req = req.where(~Document.chemin.like(_like_prefixe(prefixe) + "/%", escape="\\"))
        rows = (await db.execute(req)).all()
    return {
        r.chemin: {"id": r.id, "chemin": r.chemin, "taille": r.taille_octets or 0,
                   "mtime": r.date_modification_fichier, "import": r.date_import, "statut": r.statut}
        for r in rows
    }


# ─── Diff ────────────────────────────────────────────────────────────────────

def _mtime_exploitable(idx: dict) -> bool:
    """La date stockée décrit-elle le fichier source (et non le temporaire de rapatriement) ?"""
    if not idx.get("mtime") or not idx.get("import"):
        return False
    return abs((idx["mtime"] - idx["import"]).total_seconds()) > ARTEFACT_TEMP_S


def _a_change(idx: dict, dist: dict) -> bool:
    """Taille différente, ou date de modif postérieure (quand elle est exploitable)."""
    if int(idx["taille"] or 0) != int(dist["taille"]):
        return True
    if dist.get("mtime") and _mtime_exploitable(idx):
        return abs(idx["mtime"].timestamp() - float(dist["mtime"])) > TOLERANCE_MTIME_S
    return False


def _apparier_deplaces(nouveaux: list[dict], absents: list[dict]) -> list[tuple[dict, dict]]:
    """
    Un fichier déplacé/renommé se présente comme « un disparu ici + un nouveau là ».
    On les rapproche sur (nom, taille) — et **seulement si l'appariement est unique des deux
    côtés**, pour ne jamais confondre deux homonymes de même taille. Un déplacement reconnu
    coûte un simple UPDATE : ni transfert, ni ré-extraction, ni doublon.
    """
    def cle(d: dict) -> tuple:
        return (Path(d["chemin"]).name.lower(), int(d["taille"] or 0))

    par_nouveau, par_absent = defaultdict(list), defaultdict(list)
    for n in nouveaux:
        par_nouveau[cle(n)].append(n)
    for a in absents:
        par_absent[cle(a)].append(a)

    return [
        (par_absent[k][0], v[0])
        for k, v in par_nouveau.items()
        if len(v) == 1 and len(par_absent.get(k, [])) == 1
    ]


# ─── Déplacement en deux temps (plan partages, étape 4c — 04/12/2026) ─────────────────────────────────
# `_apparier_deplaces` ne voit qu'UNE passe, et un seul dossier. Une copie puis une suppression vues à deux
# passes, ou d'un dossier de 1er niveau à un autre (deux jobs), donnaient « une fiche absente + une fiche
# nouvelle » : la nouvelle repartait de zéro (cas du mariage, 191 photos, 12/11/2026). On rapproche donc,
# DANS LE MÊME PARTAGE et sur 30 jours, ce que la passe n'a pas su apparier :
#   (1) un fichier NOUVEAU ↔ une fiche déjà ABSENTE → la fiche absente est recollée à la nouvelle adresse
#       (simple UPDATE, comme un déplacement : ni transfert, ni ré-extraction) ;
#   (2) une fiche qui DISPARAÎT ↔ une fiche présente créée depuis peu ailleurs dans le partage → l'ancienne
#       (son historique, ses liens, ses réglages) reprend l'adresse, la récente est retirée de l'index —
#       SEULEMENT si la récente n'a rien d'irremplaçable (aucune saisie à la main, aucune version) et n'est
#       pas plus avancée qu'elle ; sinon on ne touche à rien et l'ancienne passe « absente » comme avant.
# Même règle d'appariement qu'avant : même nom (sans casse) et même taille, unique des deux côtés.

FENETRE_DIFFERE_JOURS = 30
RANG_STATUT = {"enriched": 3, "extracted": 2, "catalogued": 1}


def recente_remplacable(ancienne: dict, recente: dict) -> bool:
    """Fonction PURE. La fiche récente peut-elle céder la place à l'ancienne sans rien perdre d'irremplaçable ?"""
    if recente.get("manuel") or recente.get("versions"):
        return False
    return RANG_STATUT.get(recente.get("statut"), 0) <= RANG_STATUT.get(ancienne.get("statut"), 0)


async def _candidats_partage(racine_partage: str, hors: str, cles: set[tuple[str, int]], statut_absent: bool,
                             depuis: datetime) -> list[dict]:
    """Fiches du partage (hors du périmètre en cours) portant un des couples (nom, taille) cherchés."""
    if not cles:
        return []
    from sqlalchemy import func
    noms = sorted({n for n, _t in cles})
    async with AsyncSessionLocal() as db:
        req = (select(Document.id, Document.chemin, Document.nom, Document.taille_octets, Document.statut)
               .where(Document.chemin.like(_like_prefixe(racine_partage), escape="\\"),
                      ~Document.chemin.like(_like_prefixe(hors), escape="\\"),
                      func.lower(Document.nom).in_(noms)))
        if statut_absent:
            req = req.where(Document.statut == "absent", Document.updated_at >= depuis)
        else:
            req = req.where(Document.statut != "absent", Document.date_import >= depuis,
                            Document.doublon_de.is_(None))
        rows = (await db.execute(req)).all()
    return [{"id": r.id, "chemin": r.chemin, "taille": r.taille_octets or 0, "statut": r.statut}
            for r in rows if ((r.nom or "").lower(), int(r.taille_octets or 0)) in cles]


async def _rattacher_differes(ecarts: dict, racine_partage: str, prefixe: str) -> int:
    """Applique (1) et (2) sur les écarts d'une passe ; les retire de `nouveaux` / `absents`. Rend le nombre
    de fiches recollées (comptées comme déplacements)."""
    from datetime import timedelta

    from sqlalchemy import delete

    from models.metadata import MetadonneeIA
    from models.version import Version
    from services.desindexation import DEPENDANCES

    depuis = datetime.now(timezone.utc) - timedelta(days=FENETRE_DIFFERE_JOURS)
    cle = lambda d: (Path(d["chemin"]).name.lower(), int(d["taille"] or 0))  # noqa: E731
    recolles = 0

    # (1) nouveau ↔ déjà absent
    if ecarts["nouveaux"]:
        absents = await _candidats_partage(racine_partage, prefixe, {cle(n) for n in ecarts["nouveaux"]},
                                           True, depuis)
        paires = _apparier_deplaces(ecarts["nouveaux"], absents)
        if paires:
            async with AsyncSessionLocal() as db:
                for ancien, nouveau in paires:
                    doc = await db.get(Document, ancien["id"])
                    if not doc:
                        continue
                    fiche = (await db.execute(select(MetadonneeIA.id).where(MetadonneeIA.document_id == doc.id))).first()
                    log.info("Déplacement en deux temps — fiche absente recollée", ancien=doc.chemin, nouveau=nouveau["chemin"])
                    doc.chemin, doc.nom = nouveau["chemin"], Path(nouveau["chemin"]).name
                    doc.date_modification_fichier = _dt(nouveau.get("mtime")) or doc.date_modification_fichier
                    doc.statut = statut_au_retour(bool(doc.texte_extrait), fiche is not None)
                await db.commit()
            vus = {id(n) for _a, n in paires}
            ecarts["nouveaux"] = [n for n in ecarts["nouveaux"] if id(n) not in vus]
            recolles += len(paires)

    # (2) disparu ↔ présent récent ailleurs dans le partage
    if ecarts["absents"]:
        recents = await _candidats_partage(racine_partage, prefixe, {cle(a) for a in ecarts["absents"]},
                                           False, depuis)
        paires = _apparier_deplaces(recents, ecarts["absents"])     # (ancien, récent)
        faits = set()
        if paires:
            async with AsyncSessionLocal() as db:
                for ancien, recent in paires:
                    manuel = (await db.execute(select(MetadonneeIA.categorie_manuelle, MetadonneeIA.champs_manuels)
                                               .where(MetadonneeIA.document_id == recent["id"]))).first()
                    versions = (await db.execute(select(Version.id).where(Version.document_id == recent["id"]).limit(1))).first()
                    info = {"statut": recent["statut"], "versions": versions is not None,
                            "manuel": bool(manuel and (manuel[0] or manuel[1]))}
                    if not recente_remplacable({"statut": ancien.get("statut")}, info):
                        continue
                    for modele in DEPENDANCES:
                        await db.execute(delete(modele).where(modele.document_id == recent["id"]))
                    await db.execute(delete(Document).where(Document.id == recent["id"]))
                    doc = await db.get(Document, ancien["id"])
                    log.info("Déplacement en deux temps — l'ancienne fiche reprend l'adresse", ancien=doc.chemin,
                             nouveau=recent["chemin"])
                    doc.chemin, doc.nom = recent["chemin"], Path(recent["chemin"]).name
                    faits.add(id(ancien))
                await db.commit()
        ecarts["absents"] = [a for a in ecarts["absents"] if id(a) not in faits]
        recolles += len(faits)
    return recolles


def diff(distants: dict[str, dict], indexes: dict[str, dict]) -> dict:
    """Classe les écarts. Fonction PURE (aucune I/O) — c'est elle que testent les tests."""
    nouveaux, modifies, revenus, inchanges = [], [], [], 0
    for chemin, dist in distants.items():
        idx = indexes.get(chemin)
        if idx is None:
            nouveaux.append(dist)
        elif _a_change(idx, dist):
            modifies.append(dist)
        elif idx.get("statut") == "absent":
            # Réapparu à l'identique (partage remonté, dossier restauré) → simple réactivation,
            # sans re-télécharger ni ré-extraire quoi que ce soit.
            revenus.append(idx)
        else:
            inchanges += 1

    absents = [idx for chemin, idx in indexes.items()
               if chemin not in distants and idx.get("statut") != "absent"]

    deplaces = _apparier_deplaces(nouveaux, absents)
    ids_deplaces = {id(a) for a, _ in deplaces} | {id(n) for _, n in deplaces}
    return {
        "nouveaux": [n for n in nouveaux if id(n) not in ids_deplaces],
        "modifies": modifies,
        "absents": [a for a in absents if id(a) not in ids_deplaces],
        "deplaces": deplaces,
        "revenus": revenus,
        "inchanges": inchanges,
    }


# ─── Application des écarts ──────────────────────────────────────────────────

async def _est_copie(doc_id: str | None) -> bool:
    """La fiche créée est-elle la copie d'un contenu déjà indexé ailleurs ?"""
    if not doc_id:
        return False
    import uuid as _uuid
    async with AsyncSessionLocal() as db:
        return (await db.execute(
            select(Document.doublon_de).where(Document.id == _uuid.UUID(str(doc_id)))
        )).scalar() is not None


async def _profil_partage(src, partage: str | None) -> str:
    """Profil de traitement du partage synchronisé (plan partages, étape 7) ; `complet` hors SMB."""
    if src.type != "smb" or not partage:
        return PROFIL_COMPLET
    from services import sources_partages
    async with AsyncSessionLocal() as db:
        return await sources_partages.profil_du_chemin(db, f"smb://{src.hote}/{partage}/")


async def _traiter_fichier(service, src, partage, secret, entree: dict, taille_max: int,
                           catalogue_seul: bool = False) -> bool:
    """
    Indexe (ou ré-indexe) un fichier : catalogue léger si média/volumineux — ou si le partage est en profil
    « catalogue » (`catalogue_seul`) —, pipeline sinon (qui lit lui-même le profil « sans IA »).
    Renvoie True si le fichier a été reconnu comme la COPIE d'un contenu déjà indexé.
    """
    from services.folder_watcher import media_a_cataloguer

    chemin_doc = entree["chemin"]
    nom = Path(chemin_doc).name
    ext = Path(nom).suffix.lstrip(".").lower()
    taille = int(entree["taille"])
    mtime = _dt(entree.get("mtime"))

    if catalogue_seul or media_a_cataloguer(ext) or taille > taille_max:
        # Ni transfert ni IA : on ne fait que référencer (et rafraîchir taille/date).
        async with AsyncSessionLocal() as db:
            existant = (await db.execute(
                select(Document).where(Document.chemin == chemin_doc)
            )).scalar_one_or_none()
            if existant:
                existant.taille_octets, existant.date_modification_fichier = taille, mtime
                if existant.statut == "absent":
                    existant.statut = "catalogued"
            else:
                await service.catalogue_media(chemin=chemin_doc, nom=nom, taille=taille,
                                              source="watch", date_modification=mtime, db=db)
            await db.commit()
        return False

    if src.type == "local":
        async with AsyncSessionLocal() as db:
            doc_id = await service.process_file(Path(chemin_doc), source="watch", db=db)
            await db.commit()
        return await _est_copie(doc_id)

    tmp = None
    try:
        tmp = await smb_service.fetch_to_temp(src.hote, partage, entree["rel"],
                                              src.identifiant, secret, src.domaine)
        async with AsyncSessionLocal() as db:
            doc_id = await service.process_file(Path(tmp), source="watch", db=db,
                                                chemin_logique=chemin_doc, mtime_fichier=mtime)
            await db.commit()
        return await _est_copie(doc_id)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def _dt(epoch):
    """Epoch (float) ou datetime → datetime UTC, tolérant aux valeurs absentes/aberrantes."""
    if not epoch:
        return None
    if isinstance(epoch, datetime):
        return epoch
    try:
        return datetime.fromtimestamp(float(epoch), tz=timezone.utc)
    except (OSError, OverflowError, ValueError):
        return None


async def _appliquer_deplacements(paires: list[tuple[dict, dict]]) -> int:
    """Recolle chemin et nom sur la ligne existante — le document garde son historique."""
    if not paires:
        return 0
    async with AsyncSessionLocal() as db:
        for absent, nouveau in paires:
            doc = await db.get(Document, absent["id"])
            if not doc:
                continue
            log.info("Document déplacé", ancien=doc.chemin, nouveau=nouveau["chemin"])
            doc.chemin = nouveau["chemin"]
            doc.nom = Path(nouveau["chemin"]).name
            doc.date_modification_fichier = _dt(nouveau.get("mtime")) or doc.date_modification_fichier
            if doc.statut == "absent":
                doc.statut = "catalogued"
        await db.commit()
    return len(paires)


async def _marquer_absents(absents: list[dict]) -> int:
    """
    Marque `statut='absent'` — **aucune suppression**. Un partage temporairement injoignable ou
    un dossier démonté ne doit jamais provoquer de perte : la purge reste une action explicite
    de l'utilisateur (page Doublons/Corbeille).
    """
    if not absents:
        return 0
    async with AsyncSessionLocal() as db:
        for a in absents:
            doc = await db.get(Document, a["id"])
            if doc:
                doc.statut = "absent"
        await db.commit()
    return len(absents)


def statut_au_retour(a_du_texte: bool, a_une_fiche_ia: bool) -> str:
    """
    Statut d'un document qui réapparaît. Fonction PURE. « enriched » veut dire « a une fiche IA » :
    un document resté « extracted » (IA en échec ou pas encore passée) avant de disparaître ne doit
    pas revenir « enriched » sur la seule foi de son texte — il sortirait des lots « Relancer l'IA ».
    """
    if a_une_fiche_ia:
        return "enriched"
    return "extracted" if a_du_texte else "catalogued"


async def _reactiver(revenus: list[dict]) -> int:
    """Un document réapparu à l'identique retrouve son statut normal (sans retraitement)."""
    if not revenus:
        return 0
    from models.metadata import MetadonneeIA
    async with AsyncSessionLocal() as db:
        ids = [r["id"] for r in revenus]
        # Fiche IA = une catégorie : la même définition que l'enrichissement lui-même.
        avec_fiche = set((await db.execute(
            select(MetadonneeIA.document_id).where(MetadonneeIA.document_id.in_(ids),
                                                   MetadonneeIA.categorie.isnot(None)))).scalars())
        for r in revenus:
            doc = await db.get(Document, r["id"])
            if doc and doc.statut == "absent":
                doc.statut = statut_au_retour(bool(doc.texte_extrait), doc.id in avec_fiche)
        await db.commit()
    return len(revenus)


# ─── Point d'entrée ──────────────────────────────────────────────────────────

async def synchroniser(src, partage: str | None, chemin: str, secret: str | None,
                       ctx=None, recursif: bool = True) -> dict:
    """
    Synchronise un périmètre (source + partage + sous-dossier) et renvoie le récapitulatif
    `{nouveaux, modifies, absents, deplaces, inchanges}`.

    `ctx` (JobContext) est optionnel : progression et annulation quand on tourne en job durable.
    """
    from services import runtime_config

    extensions = runtime_config.effective_extensions()
    try:
        taille_max = int(float(runtime_config.effective("index_taille_max_mo") or 2048)) * 1024 * 1024
    except (TypeError, ValueError):
        taille_max = 2048 * 1024 * 1024

    if ctx:
        await ctx.report(progress=0, message="Énumération de la source…")

    illisibles: list[str] = []
    racine_seule = src.type == "smb" and not recursif
    if src.type == "smb":
        if not partage:
            raise ValueError("partage requis pour une source SMB")
        if racine_seule:
            distants = await _lister_racine_smb(src, partage, secret, extensions)
            prefixe = f"smb://{src.hote}/{partage}/"
        else:
            distants = await _lister_smb(src, partage, chemin, secret, extensions, illisibles)
            prefixe = f"smb://{src.hote}/{partage}{chemin.rstrip('/')}".rstrip("/") + "/"
    else:
        distants = await _lister_local(src, chemin, extensions)
        from utils.file_utils import sous_chemin
        prefixe = str(sous_chemin(src.chemin_base, chemin)).rstrip("/") + "/"

    indexes = await _lister_index(prefixe, directs=racine_seule)
    # Un dossier que le NAS a refusé d'ouvrir n'a pas été LU : ses documents déjà indexés ne sont pas
    # « absents », on ne sait rien d'eux. On les écarte de la comparaison (ni absent, ni revenu).
    if illisibles:
        prefixes = tuple(d.rstrip("/") + "/" for d in illisibles)
        indexes = {c: i for c, i in indexes.items() if not c.startswith(prefixes)}
        log.warning("Synchro — dossiers non lus, laissés tels quels", source=src.libelle, chemin=chemin,
                    nb=len(illisibles), dossiers=illisibles[:smb_service.MAX_ILLISIBLES_NOMMES])
    recap_illisibles = ({"nb_dossiers_illisibles": len(illisibles),
                         "dossiers_illisibles": illisibles[:smb_service.MAX_ILLISIBLES_NOMMES]} if illisibles else {})

    # 🔴 GARDE-FOU : un walk qui ne renvoie RIEN alors que l'index contient des documents
    # signifie presque toujours un incident (partage démonté, droits perdus, dossier renommé),
    # pas une suppression massive. On refuse alors de toucher au statut de quoi que ce soit.
    # La racine d'un partage (non récursif) n'est pas concernée : si le partage ne répondait pas, sa lecture
    # aurait LEVÉ ; une racine lue et vide veut vraiment dire « plus de fichier à la racine ».
    if not distants and indexes and not racine_seule:
        log.error("Synchro ABANDONNÉE — la source ne renvoie aucun fichier alors que l'index en "
                  "contient : partage injoignable ou dossier renommé ?",
                  source=src.libelle, chemin=chemin, en_index=len(indexes))
        raise RuntimeError(
            f"Synchro abandonnée : aucun fichier trouvé sur la source alors que {len(indexes)} "
            f"document(s) sont indexés sous ce chemin. Vérifie que le partage est joignable et "
            f"que le dossier n'a pas été renommé — aucun document n'a été modifié."
        )

    ecarts = diff(distants, indexes)
    # Plan partages, 4c : ce que la passe n'a pas apparié, rapproché dans tout le partage, sur 30 jours.
    nb_differes = 0
    if src.type == "smb" and partage and not racine_seule and (ecarts["nouveaux"] or ecarts["absents"]):
        nb_differes = await _rattacher_differes(ecarts, f"smb://{src.hote}/{partage}/", prefixe)

    a_traiter = ecarts["nouveaux"] + ecarts["modifies"]
    log.info("Synchro — écarts détectés", source=src.libelle, chemin=chemin,
             nouveaux=len(ecarts["nouveaux"]), modifies=len(ecarts["modifies"]),
             absents=len(ecarts["absents"]), deplaces=len(ecarts["deplaces"]),
             revenus=len(ecarts["revenus"]), inchanges=ecarts["inchanges"])

    # Écarts « gratuits » d'abord : ils n'impliquent aucun transfert.
    nb_deplaces = await _appliquer_deplacements(ecarts["deplaces"]) + nb_differes
    nb_absents = await _marquer_absents(ecarts["absents"])
    nb_revenus = await _reactiver(ecarts["revenus"])

    if not a_traiter:
        # Rien à extraire → on ne réveille NI Tika NI Ollama. Une synchro à vide doit être
        # quasi gratuite, sinon on ne peut pas la planifier fréquemment.
        if ctx:
            await ctx.report(progress=100, message="Aucun écart de contenu")
        return {"nouveaux": 0, "modifies": 0, "absents": nb_absents, "deplaces": nb_deplaces,
                "revenus": nb_revenus, "inchanges": ecarts["inchanges"], "traites": 0,
                "copies": 0, "echecs": 0, "fichiers_en_echec": [], "annule": False, **recap_illisibles}

    from routers.sources import _extraction_service
    service = _extraction_service()
    catalogue_seul = bool(a_traiter) and await _profil_partage(src, partage) == PROFIL_CATALOGUE

    # Un fichier en échec n'arrête pas la synchro — mais il se COMPTE et se NOMME. Avant (audit
    # du 28/09/2026, H5), il n'était que journalisé : l'écran affichait « +50 nouveau(x) » alors
    # que 15 n'avaient pas été indexés. Il reste « nouveau » pour la synchro suivante, qui le
    # retentera — encore faut-il savoir qu'il y a quelque chose à retenter.
    traites, copies, annule = 0, 0, False
    en_echec: list[str] = []
    for i, entree in enumerate(a_traiter, start=1):
        if ctx and ctx.cancelled:
            annule = True
            break
        try:
            if await _traiter_fichier(service, src, partage, secret, entree, taille_max, catalogue_seul):
                copies += 1
            traites += 1
        except Exception as e:  # noqa: BLE001 — un fichier en erreur ne doit pas arrêter la synchro
            log.error("Synchro — échec sur un fichier", fichier=entree["chemin"], erreur=str(e))
            en_echec.append(entree["chemin"])
        if ctx:
            await ctx.report(progress=round(i / len(a_traiter) * 100),
                             message=f"{i}/{len(a_traiter)} fichier(s) traité(s)"
                                     + (f" — {len(en_echec)} en échec" if en_echec else ""))
        await asyncio.sleep(0)  # rend la main : l'annulation reste réactive

    # `nouveaux` = les VRAIES nouveautés : une copie reconnue n'en est pas une (elle était
    # recomptée « nouvelle » à chaque passage tant que son emplacement n'était pas enregistré).
    return {"nouveaux": max(0, len(ecarts["nouveaux"]) - copies), "copies": copies,
            "modifies": len(ecarts["modifies"]),
            "absents": nb_absents, "deplaces": nb_deplaces, "revenus": nb_revenus,
            "inchanges": ecarts["inchanges"], "traites": traites,
            "echecs": len(en_echec),
            # Les premiers seulement : de quoi aller voir, sans gonfler le récap stocké en base.
            "fichiers_en_echec": en_echec[:MAX_ECHECS_NOMMES],
            "annule": annule, **recap_illisibles}
