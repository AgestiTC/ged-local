"""
Partages suivis d'une source SMB — plan partages NAS, étape 3 (04/12/2026)
==========================================================================
Remplit `source_partages` DEPUIS L'INDEX, au démarrage : une ligne par partage qui a déjà des fiches,
rattachée à la source qui le lit aujourd'hui (la plus ancienne source GED de l'hôte — règle de
`file_access._source_smb`), marquée « suivie », avec la date de sa dernière synchro réussie.

Ce que ce module NE fait PAS (étape 3 = aucun changement de comportement) : il ne touche aucune fiche, ne
modifie jamais une ligne existante (un réglage de l'utilisateur n'est pas écrasé), et ne parle pas au NAS
— les partages jamais indexés viendront de la liste du NAS à l'écran (étape 6).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, literal, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.source import ETAT_OK, PROFIL_COMPLET, PROFILS, USAGE_GED, Source, SourcePartage
from services import smb_chemins

log = get_logger(__name__)

#: Partages Synology « un dossier par compte » : la découverte y est coupée par défaut (voir `decouverte`).
PARTAGES_PAR_COMPTE = {"homes", "home"}


def decouverte_par_defaut(partage: str) -> bool:
    return partage.casefold() not in PARTAGES_PAR_COMPTE


def lignes_a_creer(couples, sources: list[dict], derniers: dict, existantes: set) -> list[dict]:
    """
    Fonction PURE. `couples` : (hôte, partage) trouvés dans l'index ; `sources` : sources SMB de la GED
    [{id, hote}] DANS L'ORDRE d'ancienneté ; `derniers` : {(source_id, partage): date de dernière synchro} ;
    `existantes` : {(source_id, partage)} déjà en table. Renvoie les lignes à insérer, triées.
    """
    lectrice: dict[str, object] = {}
    for s in sources:
        lectrice.setdefault(s["hote"], s["id"])         # la plus ancienne de l'hôte gagne
    lignes = []
    for hote, partage in sorted({c for c in couples if c[0] and c[1]}):
        sid = lectrice.get(hote)
        if sid is None or (str(sid), partage) in existantes:
            continue
        lignes.append({"source_id": sid, "partage": partage, "suivi": True,
                       "decouverte": decouverte_par_defaut(partage),
                       "dernier_sync": derniers.get((str(sid), partage))})
    return lignes


def _postgres(db: AsyncSession) -> bool:
    return db.bind.dialect.name.startswith("postgres")


async def _couples(db: AsyncSession) -> set[tuple[str, str]]:
    if _postgres(db):
        rows = (await db.execute(text(
            "SELECT DISTINCT split_part(chemin, '/', 3), split_part(chemin, '/', 4) FROM documents "
            "WHERE chemin LIKE 'smb://%'"))).all()
        return {(h, p) for h, p in rows}
    from models.document import Document
    out = set()
    for (chemin,) in (await db.execute(select(Document.chemin).where(Document.chemin.like("smb://%")))).all():
        c = smb_chemins.decouper(chemin)
        if c:
            out.add((c[0], c[1]))
    return out


async def _derniers(db: AsyncSession) -> dict[tuple[str, str], datetime]:
    if _postgres(db):
        res = (await db.execute(text(
            "SELECT parametres->>'source_id', parametres->>'partage', max(completed_at) FROM jobs "
            "WHERE type = 'sync_source' AND statut = 'completed' GROUP BY 1, 2"))).all()
        return {(sid, p): d for sid, p, d in res if sid and p}
    from models.job import Job
    out: dict = {}
    for params, fin in (await db.execute(select(Job.parametres, Job.completed_at).where(
            Job.type == "sync_source", Job.statut == "completed", Job.completed_at.is_not(None)))).all():
        cle = ((params or {}).get("source_id"), (params or {}).get("partage"))
        if cle[0] and cle[1] and (cle not in out or fin > out[cle]):
            out[cle] = fin
    return out


async def remplir_depuis_index(db: AsyncSession) -> int:
    """Crée les lignes manquantes (jamais de mise à jour). Idempotent : un second appel ne crée rien.
    Renvoie le nombre de lignes créées. Le COMMIT est à l'appelant."""
    sources = [{"id": s.id, "hote": s.hote} for s in (await db.execute(
        select(Source).where(Source.type == "smb", Source.usage == USAGE_GED, Source.hote.is_not(None))
        .order_by(Source.created_at, Source.id))).scalars().all()]
    if not sources:
        return 0
    existantes = {(str(sid), p) for sid, p in (await db.execute(
        select(SourcePartage.source_id, SourcePartage.partage))).all()}
    lignes = lignes_a_creer(await _couples(db), sources, await _derniers(db), existantes)
    if not lignes:
        return 0
    if _postgres(db):
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    # Plusieurs processus démarrent ensemble : le conflit (même source, même partage) n'est pas une erreur.
    res = await db.execute(insert(SourcePartage).values(lignes).on_conflict_do_nothing(
        index_elements=["source_id", "partage"]))
    n = res.rowcount if res.rowcount is not None and res.rowcount >= 0 else len(lignes)
    log.info("Partages suivis créés depuis l'index", nombre=n, partages=sorted(lg["partage"] for lg in lignes))
    return n


async def partages_suivis(db: AsyncSession, src) -> list[SourcePartage]:
    """Les partages suivis par une source. Une source qui n'a ENCORE aucune ligne (partage indexé depuis le
    dernier passage du planificateur) prend, en mémoire, ceux que `remplir_depuis_index` lui donnerait — si
    c'est bien elle qui lit l'hôte (la plus ancienne source GED). Rien n'est écrit ici."""
    lignes = (await db.execute(select(SourcePartage).where(SourcePartage.source_id == src.id)
                               .order_by(SourcePartage.partage))).scalars().all()
    if lignes:
        return [sp for sp in lignes if sp.suivi]
    sources = [{"id": s.id, "hote": s.hote} for s in (await db.execute(
        select(Source).where(Source.type == "smb", Source.usage == USAGE_GED, Source.hote == src.hote)
        .order_by(Source.created_at, Source.id))).scalars().all()]
    couples = {c for c in await _couples(db) if c[0] == src.hote}
    return [SourcePartage(source_id=lg["source_id"], partage=lg["partage"], suivi=True, etat="ok",
                          decouverte=lg["decouverte"])
            for lg in lignes_a_creer(couples, sources, {}, set()) if lg["source_id"] == src.id]


# ─── Étape 4a : les périmètres de synchro, partage par partage (04/12/2026) ─────────────────────────────
# Avant : déduits de l'index seul (l'ancien `_scopes_indexes` du routeur sources, aujourd'hui `scopes_source`) — un dossier créé à la racine n'était
# jamais découvert, un fichier de racine était pris pour un dossier (175 échecs en 3 jours sur `photo`), un
# partage disparu échouait à chaque passage (`Scans_Epson`), et une source voyait TOUT l'index de l'hôte.
# Maintenant : les partages SUIVIS de CETTE source, leur racine lue sur le NAS, réunie à l'index.

#: Dossiers de racine jamais synchronisés (corbeille, vignettes et traces macOS).
DOSSIERS_IGNORES = {".temporaryitems", ".spotlight-v100", ".trashes", ".fseventsd"}
LIEN_SOURCES = "/settings?section=set-sources&sous=sources"


def _ignore(nom: str) -> bool:
    """Dossiers de racine jamais synchronisés : système, corbeille, et cachés (« .Maildir », « .TemporaryItems »)."""
    from services import smb_service
    return smb_service._est_dossier_systeme(nom) or nom.casefold() in DOSSIERS_IGNORES or nom.startswith(".")


def _fichier_retenu(nom: str, extensions) -> bool:
    from pathlib import Path

    from services import smb_service
    if smb_service._est_temp(nom):
        return False
    ext = Path(nom).suffix.lstrip(".").lower()
    return not extensions or ext in extensions


def perimetres(partage: str, nas: list[dict], idx_dossiers: set[str], idx_racine: bool, extensions,
               decouverte: bool = True) -> dict:
    """
    Fonction PURE. `nas` : la racine du partage lue sur le NAS [{nom, dossier}] ; `idx_dossiers` : les dossiers
    de 1er niveau qui ont des fiches ; `idx_racine` : des fiches sont posées à la racine. Rend
    `{scopes, nouveaux, disparus}` :
    - un périmètre récursif par dossier PRÉSENT sur le NAS — noms comparés SANS la casse (SMB l'ignore :
      `Scan/FACTURE` = `facture`), et c'est le nom de l'INDEX qui est gardé, pour que la synchro compare les
      mêmes adresses ; un dossier nouveau prend le nom du NAS ;
    - un périmètre « racine, non récursif » s'il y a des fichiers à la racine (sur le NAS ou dans l'index) ;
    - sans `decouverte` (partages « un dossier par compte »), un dossier nouveau est rendu dans `nouveaux`
      mais PAS synchronisé : il faudra le choisir ;
    - `disparus` : des dossiers indexés absents de la racine — PAS synchronisés (rien n'est marqué absent
      d'office ; le cas du déplacement en deux temps est traité à part, étape 4c).
    """
    noms: dict[str, str] = {}
    for d in idx_dossiers:
        if d:
            noms.setdefault(d.casefold(), d)
    presents, nouveaux = set(), []
    for e in nas:
        if not e.get("dossier") or _ignore(e["nom"]):
            continue
        k = e["nom"].casefold()
        presents.add(k)
        if k not in noms:
            noms[k] = e["nom"]
            nouveaux.append(e["nom"])
    retenus = {k for k in presents if decouverte or k in {d.casefold() for d in idx_dossiers if d}}
    scopes = [{"chemin": "/" + noms[k], "partage": partage, "recursive": True}
              for k in sorted(noms) if k in retenus]
    if idx_racine or any(not e.get("dossier") and _fichier_retenu(e["nom"], extensions) for e in nas):
        scopes.append({"chemin": "/", "partage": partage, "recursive": False})
    return {"scopes": scopes, "nouveaux": sorted(nouveaux),
            "disparus": sorted(noms[k] for k in noms if k not in presents)}


async def premier_niveau_indexe(db: AsyncSession, hote: str, partage: str) -> tuple[set[str], bool]:
    """Les dossiers de 1er niveau d'un partage qui ont des fiches, et s'il y a des fiches à sa racine."""
    from services.sync_service import _like_prefixe
    prefixe = f"smb://{hote}/{partage}/"
    if _postgres(db):
        rows = (await db.execute(text(
            "SELECT DISTINCT split_part(chemin, '/', 5), split_part(chemin, '/', 6) = '' FROM documents "
            "WHERE chemin LIKE :p ESCAPE '\\'"), {"p": _like_prefixe(prefixe)})).all()
    else:
        from models.document import Document
        rows = set()
        for (ch,) in (await db.execute(select(Document.chemin).where(
                Document.chemin.like(_like_prefixe(prefixe), escape="\\")))).all():
            reste = ch[len(prefixe):].split("/")
            rows.add((reste[0], len(reste) == 1))
    dossiers = {nom for nom, racine in rows if nom and not racine}
    return dossiers, any(racine for nom, racine in rows if nom)


async def scopes_indexes(db: AsyncSession, src) -> list[dict]:
    """Les dossiers indexés des partages SUIVIS par cette source, sans parler au NAS (écrans, réindexation).
    Une source SMB sans partage suivi n'a rien : elle ne voit plus l'index de tout l'hôte."""
    scopes = []
    for sp in await partages_suivis(db, src):
        dossiers, _racine = await premier_niveau_indexe(db, src.hote, sp.partage)
        scopes += [{"chemin": "/" + d, "partage": sp.partage, "recursive": True} for d in sorted(dossiers)]
    return scopes


async def _panne(db: AsyncSession, sp: SourcePartage, message: str, maintenant: datetime) -> None:
    """Un partage injoignable : signalé UNE fois, au passage à l'état ; aucune synchro, aucune fiche touchée."""
    if sp.etat == "injoignable":
        return
    from services.notifier import Evenement, notifier
    sp.etat, sp.erreur, sp.erreur_depuis = "injoignable", message[:500], maintenant
    log.warning("Partage injoignable — synchros suspendues", partage=sp.partage, erreur=message[:200])
    await notifier(db, Evenement(
        type="sources_partage_panne", cle=f"partage-panne:{sp.id}:{maintenant.isoformat()}",
        titre=f"Le partage « {sp.partage} » ne répond plus",
        contenu=(f"{message[:300]} Ses synchros sont suspendues ; aucune fiche n'est marquée absente. "
                 "Elles reprendront seules quand il répondra."),
        lien=LIEN_SOURCES))


def _retabli(sp: SourcePartage) -> None:
    if sp.etat != "ok":
        log.info("Partage de nouveau joignable", partage=sp.partage, depuis=sp.erreur_depuis)
    sp.etat, sp.erreur, sp.erreur_depuis = "ok", None, None


async def perimetres_source(db: AsyncSession, src, maintenant: datetime | None = None,
                            seulement: str | None = None) -> list[dict]:
    """
    Les périmètres à synchroniser pour une source SMB : ses partages SUIVIS, leur racine lue sur le NAS,
    réunie à l'index. Met à jour l'état de chaque partage (panne signalée une fois, retour constaté). Chaque
    périmètre porte `intervalle` (celui du partage, vide = celui de la source). `seulement` : un seul partage
    (bouton « Synchroniser » de son bloc, étape 6). Le COMMIT est à l'appelant.
    """
    from datetime import timezone

    from services import crypto, runtime_config, smb_service

    maintenant = maintenant or datetime.now(timezone.utc)
    lignes = await partages_suivis(db, src)
    if seulement is not None:
        lignes = [sp for sp in lignes if sp.partage.casefold() == seulement.casefold()]
    if not lignes:
        return []
    secret = crypto.decrypt(src.secret_chiffre) if src.secret_chiffre else None
    try:
        visibles = {p.casefold() for p in await smb_service.list_shares(src.hote, src.identifiant, secret, src.domaine)}
    except Exception as e:  # noqa: BLE001 — NAS éteint, réseau coupé : chaque partage suivi est en panne
        for sp in lignes:
            await _panne(db, sp, f"NAS injoignable ({type(e).__name__}).", maintenant)
        return []
    extensions = runtime_config.effective_extensions()
    scopes: list[dict] = []
    for sp in lignes:
        if sp.partage.casefold() not in visibles:
            await _panne(db, sp, "Le partage n'existe plus sur le NAS, ou le compte de la source ne le voit plus.",
                         maintenant)
            continue
        try:
            nas = await smb_service.browse(src.hote, sp.partage, "/", src.identifiant, secret, src.domaine)
        except Exception as e:  # noqa: BLE001
            await _panne(db, sp, f"Racine du partage illisible ({type(e).__name__}).", maintenant)
            continue
        _retabli(sp)
        dossiers, racine = await premier_niveau_indexe(db, src.hote, sp.partage)
        r = perimetres(sp.partage, nas, dossiers, racine, extensions, decouverte=sp.decouverte)
        if r["nouveaux"] or r["disparus"]:
            log.info("Partage — racine comparée à l'index", partage=sp.partage,
                     nouveaux=r["nouveaux"][:20], disparus=r["disparus"][:20])
        for sc in r["scopes"]:
            sc["intervalle"] = sp.intervalle_minutes
        scopes += r["scopes"]
    return scopes


# ─── Étape 4b : UNE source lectrice par partage (04/12/2026) ─────────────────────────────────────────────

async def source_lectrice(db: AsyncSession, hote: str, partage: str | None = None):
    """
    La source de la GED qui lit `smb://hote/partage/…` : celle qui SUIT ce partage ; à défaut (partage non
    suivi, ou inconnu), la règle d'avant — la plus ancienne source GED de l'hôte, de préférence une qui porte
    un mot de passe. Remplace les sept recherches « par hôte » (corbeille, accès aux fichiers, jobs, scans,
    dossiers de l'arbre) : deux sources sur un même NAS, avec deux comptes, ne se confondent plus.
    """
    sources = (await db.execute(select(Source).where(
        Source.type == "smb", Source.hote == hote, Source.usage == USAGE_GED)
        .order_by(Source.created_at, Source.id))).scalars().all()
    if not sources:
        return None
    if partage:
        from sqlalchemy import func
        suivies = set((await db.execute(select(SourcePartage.source_id).where(
            SourcePartage.source_id.in_([s.id for s in sources]), SourcePartage.suivi.is_(True),
            func.lower(SourcePartage.partage) == partage.lower()))).scalars().all())
        lectrice = next((s for s in sources if s.id in suivies), None)
        if lectrice is not None:
            return lectrice
    return next((s for s in sources if s.secret_chiffre), sources[0])


def choisir_profil(lignes) -> str:
    """
    Fonction PURE. `lignes` : (profil, suivi) des réglages de ce partage sur l'hôte (une par source qui le
    connaît). Le réglage de la source qui le SUIT l'emporte ; sinon le premier ; rien de réglé → `complet`.
    """
    lignes = list(lignes)
    suivie = next((p for p, suivi in lignes if suivi), None)
    profil = suivie or (lignes[0][0] if lignes else None)
    return profil if profil in PROFILS else PROFIL_COMPLET


async def profil_du_chemin(db: AsyncSession, chemin: str | None) -> str:
    """
    Profil de traitement (plan partages, étape 7) du partage qui porte `smb://hôte/partage/…` : `complet`
    (tout), `sans_ia` (texte et étiquettes par Tika, aucune IA) ou `catalogue` (nom, taille, date, sans même
    lire le fichier). Hors SMB, ou partage jamais réglé : `complet`, comme avant.
    """
    c = smb_chemins.decouper(chemin)
    if c is None:
        return PROFIL_COMPLET
    lignes = (await db.execute(
        select(SourcePartage.profil, SourcePartage.suivi).join(Source, Source.id == SourcePartage.source_id)
        .where(Source.hote == c.hote, Source.usage == USAGE_GED,
               func.lower(SourcePartage.partage) == c.partage.lower())
        .order_by(Source.created_at, Source.id))).all()
    return choisir_profil(lignes)


def ia_coupee(colonne_chemin):
    """
    Condition SQL : le document (`colonne_chemin` = `Document.chemin`) est dans un partage dont le profil
    coupe l'IA. Les rattrapages automatiques (« Relancer l'IA », vecteurs manquants, rattrapage de nuit)
    l'écartent : sinon ils rendraient l'IA, chaque nuit, à ce que le profil lui a retiré.
    """
    motif = literal("smb://") + Source.hote + literal("/") + SourcePartage.partage + literal("/%")
    return (select(SourcePartage.id).join(Source, Source.id == SourcePartage.source_id)
            .where(SourcePartage.profil != PROFIL_COMPLET, Source.usage == USAGE_GED,
                   colonne_chemin.like(motif))
            .exists())


def identifiants(src) -> tuple[str | None, str | None, str | None] | None:
    """(identifiant, secret déchiffré, domaine) d'une source ; None sans source."""
    if src is None:
        return None
    from services import crypto
    return src.identifiant, (crypto.decrypt(src.secret_chiffre) if src.secret_chiffre else None), src.domaine


# ─── Étape 6 : Paramètres › Sources, un bloc par partage (04/12/2026) ───────────────────────────────────

#: Champs du compte rendu de synchro additionnés sur les périmètres d'un partage.
CHAMPS_RECAP = ("nouveaux", "modifies", "deplaces", "absents", "revenus", "echecs", "nb_dossiers_illisibles")


def resume_recap(recap: dict | None) -> dict | None:
    """Les comptes rendus d'un partage (un par périmètre) additionnés, avec la date du plus récent. Fonction pure."""
    if not recap:
        return None
    out = {c: 0 for c in CHAMPS_RECAP}
    dates = []
    for r in recap.values():
        if not isinstance(r, dict):
            continue
        for c in CHAMPS_RECAP:
            out[c] += int(r.get(c) or 0)
        if r.get("date"):
            dates.append(str(r["date"]))
    out["date"] = max(dates) if dates else None
    out["perimetres"] = len(recap)
    return out


def assembler(lignes: list[dict], nas: list[str] | None, index: dict[str, dict], autres: dict[str, str],
              en_cours: dict[str, int]) -> list[dict]:
    """
    Fonction PURE : une entrée par partage, que le partage vienne des réglages (`lignes`), du NAS (`nas`,
    None = NAS injoignable) ou de l'index (`index` : partage → compteurs). Noms comparés sans la casse (SMB) ;
    le nom affiché est celui des réglages, sinon de l'index, sinon du NAS. `autres` : partage (casefold) →
    libellé de l'AUTRE source de l'hôte qui le suit. Tri : suivis d'abord, puis par nombre de fiches.
    """
    noms: dict[str, str] = {}
    for n in (nas or []):
        noms[n.casefold()] = n
    for n in index:
        noms[n.casefold()] = n
    reglages = {lg["partage"].casefold(): lg for lg in lignes}
    for k, lg in reglages.items():
        noms[k] = lg["partage"]
    vus_nas = {n.casefold() for n in nas} if nas is not None else None
    idx = {n.casefold(): c for n, c in index.items()}
    out = []
    for k, nom in noms.items():
        lg = reglages.get(k, {})
        c = idx.get(k, {})
        out.append({
            "partage": nom,
            "suivi": bool(lg.get("suivi")),
            "suivi_par": autres.get(k),
            "sur_nas": None if vus_nas is None else k in vus_nas,
            "fiches": c.get("fiches", 0), "volume": c.get("volume", 0),
            "absentes": c.get("absentes", 0), "erreurs": c.get("erreurs", 0),
            "intervalle_minutes": lg.get("intervalle_minutes"),
            "profil": lg.get("profil") or "complet",
            "etat": lg.get("etat") or "ok", "erreur": lg.get("erreur"),
            "erreur_depuis": lg.get("erreur_depuis"), "dernier_sync": lg.get("dernier_sync"),
            "recap": resume_recap(lg.get("dernier_recap")),
            "en_cours": en_cours.get(k, 0),
        })
    out.sort(key=lambda p: (not p["suivi"], -p["fiches"], p["partage"].casefold()))
    return out


async def _compteurs_index(db: AsyncSession, hote: str) -> dict[str, dict]:
    """Par partage de l'hôte : fiches, volume (octets), absentes, en erreur."""
    from services.sync_service import _like_prefixe
    if _postgres(db):
        rows = (await db.execute(text(
            "SELECT split_part(chemin, '/', 4), count(*), coalesce(sum(taille_octets), 0), "
            "count(*) FILTER (WHERE statut = 'absent'), count(*) FILTER (WHERE statut = 'error') "
            "FROM documents WHERE chemin LIKE :p ESCAPE '\\' GROUP BY 1"), {"p": _like_prefixe(f"smb://{hote}/")})).all()
    else:
        from models.document import Document
        agg: dict[str, list] = {}
        for chemin, taille, statut in (await db.execute(select(Document.chemin, Document.taille_octets, Document.statut)
                                                        .where(Document.chemin.like(f"smb://{hote}/%")))).all():
            c = smb_chemins.decouper(chemin)
            if not c:
                continue
            a = agg.setdefault(c[1], [c[1], 0, 0, 0, 0])
            a[1] += 1
            a[2] += taille or 0
            a[3] += statut == "absent"
            a[4] += statut == "error"
        rows = list(agg.values())
    return {p: {"fiches": n, "volume": int(v), "absentes": a, "erreurs": e} for p, n, v, a, e in rows if p}


async def _syncs_en_cours(db: AsyncSession, source_id) -> dict[str, int]:
    """Synchros en file ou en cours, par partage (casefold), pour CETTE source."""
    from models.job import Job
    out: dict[str, int] = {}
    for (params,) in (await db.execute(select(Job.parametres).where(
            Job.type == "sync_source", Job.statut.in_(("pending", "running"))))).all():
        params = params or {}
        if str(params.get("source_id")) == str(source_id) and params.get("partage"):
            k = str(params["partage"]).casefold()
            out[k] = out.get(k, 0) + 1
    return out


async def tableau_partages(db: AsyncSession, src, lire_nas: bool = True) -> dict:
    """
    Le bloc « partages » d'une source SMB (Paramètres › Sources) : chaque partage connu — réglé, visible sur
    le NAS ou présent dans l'index —, son suivi, ses compteurs, sa dernière synchro, sa panne éventuelle.
    Le NAS est interrogé une fois, borné à 10 s : injoignable, l'écran s'affiche quand même (`nas_joignable`).
    """
    import asyncio

    from services import crypto, smb_service

    lignes = [{"partage": sp.partage, "suivi": sp.suivi, "intervalle_minutes": sp.intervalle_minutes,
               "profil": sp.profil, "etat": sp.etat, "erreur": sp.erreur,
               "erreur_depuis": sp.erreur_depuis.isoformat() if sp.erreur_depuis else None,
               "dernier_sync": sp.dernier_sync.isoformat() if sp.dernier_sync else None,
               "dernier_recap": sp.dernier_recap}
              for sp in (await db.execute(select(SourcePartage).where(SourcePartage.source_id == src.id))).scalars()]
    autres: dict[str, str] = {}
    for libelle, partage in (await db.execute(
            select(Source.libelle, SourcePartage.partage).join(SourcePartage, SourcePartage.source_id == Source.id)
            .where(Source.hote == src.hote, Source.id != src.id, SourcePartage.suivi.is_(True)))).all():
        autres[partage.casefold()] = libelle
    nas, erreur_nas = None, None
    if lire_nas:
        secret = crypto.decrypt(src.secret_chiffre) if src.secret_chiffre else None
        try:
            nas = await asyncio.wait_for(smb_service.list_shares(src.hote, src.identifiant, secret, src.domaine), 10)
        except Exception as e:  # noqa: BLE001 — NAS éteint, délai : on affiche ce que l'index sait
            erreur_nas = f"NAS injoignable ({type(e).__name__})."
    partages = assembler(lignes, nas, await _compteurs_index(db, src.hote), autres,
                         await _syncs_en_cours(db, src.id))
    return {"nas_joignable": nas is not None, "erreur_nas": erreur_nas,
            "intervalle_source": src.sync_intervalle_minutes, "partages": partages}


class ReglageRefuse(ValueError):
    """Réglage d'un partage impossible (message affichable)."""


async def regler_partage(db: AsyncSession, src, partage: str, *, suivi: bool | None = None,
                         intervalle_minutes: int | None = None, intervalle_fourni: bool = False,
                         profil: str | None = None) -> SourcePartage:
    """
    Suivre / ne plus suivre un partage, régler sa fréquence. Ne plus suivre arrête ses synchros SANS retirer
    ses fiches. Un partage n'a qu'UNE source lectrice par hôte (décision 2 de l'étape 2) : le suivre ici alors
    qu'une autre source de l'hôte le suit est refusé. Le COMMIT est à l'appelant.
    """
    nom = (partage or "").strip().strip("/")
    if not nom or "/" in nom or "\\" in nom:
        raise ReglageRefuse("Nom de partage invalide.")
    if intervalle_fourni and intervalle_minutes is not None and not (0 <= intervalle_minutes <= 7 * 24 * 60):
        raise ReglageRefuse("Fréquence invalide.")
    if profil is not None and profil not in PROFILS:
        raise ReglageRefuse("Profil de traitement inconnu.")
    sp = (await db.execute(select(SourcePartage).where(
        SourcePartage.source_id == src.id, func.lower(SourcePartage.partage) == nom.lower()))).scalar_one_or_none()
    if suivi:
        autre = (await db.execute(
            select(Source.libelle).join(SourcePartage, SourcePartage.source_id == Source.id)
            .where(Source.hote == src.hote, Source.id != src.id, SourcePartage.suivi.is_(True),
                   func.lower(SourcePartage.partage) == nom.lower()))).scalar()
        if autre:
            raise ReglageRefuse(f"« {nom} » est déjà suivi par la source « {autre} » : un partage n'est lu "
                                "que par une source. Arrête de le suivre là-bas d'abord.")
    if sp is None:
        sp = SourcePartage(source_id=src.id, partage=nom, suivi=False,
                           decouverte=decouverte_par_defaut(nom), etat=ETAT_OK)
        db.add(sp)
    if suivi is not None:
        sp.suivi = suivi
    if intervalle_fourni:
        sp.intervalle_minutes = intervalle_minutes
    if profil is not None:
        # Vaut pour ce qui ARRIVE : rien de déjà indexé n'est retraité, ni dépouillé de sa fiche IA.
        sp.profil = profil
    await db.flush()
    log.info("Partage réglé", source=src.libelle, partage=sp.partage, suivi=sp.suivi,
             intervalle=sp.intervalle_minutes, profil=sp.profil)
    return sp


async def scopes_source(db: AsyncSession, src: Source) -> list[dict]:
    """
    Périmètres à re-scanner : les dossiers de 1er niveau qui contiennent DÉJÀ des documents.
    On ne parcourt pas les partages entiers ni les dossiers vides — ciblage du travail réel,
    et un job par périmètre (donc parallélisables et annulables séparément).
    """
    if src.type == "local":
        return [{"chemin": "/", "partage": None, "recursive": True}]
    # Plan partages, étape 4a : les dossiers indexés des partages SUIVIS par CETTE source (avant : tout
    # l'index de l'hôte — une seconde source du même NAS aurait tout re-parcouru avec son propre compte).
    return await scopes_indexes(db, src)
