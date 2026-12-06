"""
Indexation d'une source (local ou SMB) — plan cohérence-structure, étape 11, lot A
==================================================================================
Déplacé tel quel de `routers/sources.py` : le worker (`job_handlers`) et la synchro n'ont plus à
importer un routeur. `_progression` est un canal INTERNE au process worker (voir ci-dessous).
"""
import asyncio
import os
from pathlib import Path

from database import AsyncSessionLocal
from logger import get_logger
from services import extraction_factory, smb_service

log = get_logger(__name__)

# Progression d'une indexation EN COURS, par JOB — canal INTERNE au process worker : la tâche
# `_index_*` y compte ses fichiers, le handler (même process) le recopie en base toutes les
# secondes. ⚠️ Ne JAMAIS le lire depuis une route : l'API tourne dans d'autres process, qui
# ne voient pas ce dict (la barre restait figée sur « énumération 0/0 » — audit 28/09/2026,
# H3). La route lit la table `jobs`. Clé par job et non par source : deux jobs d'une même
# source cumulaient leurs compteurs (« 40047/34290 »).
_progression: dict[str, dict] = {}


def demarrer_progression(cle: str) -> None:
    """Ouvre le compteur du job `cle` (appelé par le handler, même process que la tâche d'indexation)."""
    _prog_demarrer(cle)


def lire_progression(cle: str, *, retirer: bool = False) -> dict:
    """État du compteur du job `cle` (`{}` s'il n'existe pas), copié : l'appelant ne touche pas au canal.
    `retirer=True` le supprime en le lisant (fin du job : sinon il s'accumule). Process worker SEUL."""
    etat = _progression.pop(cle, None) if retirer else _progression.get(cle)
    return dict(etat) if etat else {}


def _prog_demarrer(cle: str) -> None:
    _progression[cle] = {"en_cours": True, "phase": "enumeration", "total": 0, "fait": 0}


def _prog_trouves(cle: str, trouves: int) -> None:
    """Pendant le parcours SMB au fil de l'eau : fichiers vus jusqu'ici (le total n'est pas connu)."""
    if cle in _progression:
        _progression[cle]["trouves"] = trouves


def _prog_total(cle: str, total: int) -> None:
    if cle in _progression:
        _progression[cle].update({"phase": "indexation", "total": total})


def _prog_tick(cle: str) -> None:
    if cle in _progression:
        _progression[cle]["fait"] += 1


def _prog_fin(cle: str) -> None:
    if cle in _progression:
        _progression[cle].update({"en_cours": False, "phase": "termine"})


def _dt_utc(epoch: float | None):
    """Epoch SMB (flottant) → datetime UTC, ou None si le serveur ne la fournit pas."""
    from datetime import datetime, timezone
    if not epoch:
        return None
    try:
        return datetime.fromtimestamp(float(epoch), tz=timezone.utc)
    except (OSError, OverflowError, ValueError):
        return None



async def index_local(chemin_base, chemin, recursive, cle_progression=None):
    """`cle_progression` : clé du job dans `_progression` (canal interne au worker)."""
    from services.folder_watcher import _est_cache, media_a_cataloguer
    from services import runtime_config
    exts = runtime_config.effective_extensions()
    service = extraction_factory.creer_service_extraction()
    from utils.file_utils import sous_chemin
    cible = sous_chemin(chemin_base, chemin)   # refuse un `..` qui sortirait de la source

    # Parcours du système de fichiers (stat sur chaque entrée) déporté en thread :
    # sur un gros arbre, le rglob synchrone bloquerait l'event loop au démarrage.
    def _lister_fichiers() -> list[Path]:
        it = cible.rglob("*") if recursive else cible.iterdir()
        return [f for f in it if f.is_file() and not _est_cache(f)
                and f.suffix.lstrip(".").lower() in exts]

    fichiers = await asyncio.to_thread(_lister_fichiers)
    # `media_a_cataloguer` (≠ `in MEDIA_EXTENSIONS`) route l'AUDIO vers le pipeline complet
    # (→ transcription) dès qu'un serveur de transcription est configuré ; sinon catalogue léger.
    nb_media = sum(1 for f in fichiers if media_a_cataloguer(f.suffix))
    log.info("Indexation source locale", chemin=str(cible), nb=len(fichiers), nb_media_catalogue=nb_media)
    if cle_progression:
        _prog_total(cle_progression, len(fichiers))
    try:
        for f in fichiers:
            async with AsyncSessionLocal() as db:
                try:
                    if media_a_cataloguer(f.suffix):
                        # Média (hors audio transcriptible) : catalogue léger (pas de Tika/IA/embeddings)
                        await service.catalogue_media(chemin=str(f), nom=f.name, taille=f.stat().st_size, source="watch", db=db)
                    else:
                        await service.process_file(f, source="watch", db=db)
                    await db.commit()
                except Exception as e:
                    log.error("Erreur indexation", fichier=str(f), erreur=str(e))
            if cle_progression:
                _prog_tick(cle_progression)
            await asyncio.sleep(0)  # rendre la main à l'event loop entre deux fichiers
    finally:
        if cle_progression:
            _prog_fin(cle_progression)


async def index_smb(hote, partage, chemin, identifiant, secret, domaine, cle_progression=None,
                     cancel_event=None):
    from services import runtime_config
    from services.folder_watcher import media_a_cataloguer
    service = extraction_factory.creer_service_extraction()
    # Les fichiers arrivent AU FIL du parcours (`FluxFichiersSMB`, 25/11/2026) : la première fiche
    # est créée dès le premier fichier vu, au lieu d'attendre l'énumération de tout l'arbre
    # (plusieurs minutes sans rien sur un gros `home`). Tant que le parcours tourne, la phase
    # reste « enumeration » avec `trouves`/`fait` ; à sa fin, le total est posé et la barre
    # devient un pourcentage. `cancel_event` arrête aussi le parcours (thread non interruptible).
    from utils.file_utils import chemin_partage
    flux = smb_service.FluxFichiersSMB(hote, partage, chemin_partage(chemin), identifiant, secret,
                                       domaine, runtime_config.effective_extensions(),
                                       cancel_event=cancel_event)
    try:
        taille_max = int(float(runtime_config.effective("index_taille_max_mo") or 2048)) * 1024 * 1024
    except (TypeError, ValueError):
        taille_max = 2048 * 1024 * 1024
    log.info("Indexation source SMB — au fil du parcours", hote=hote, partage=partage)
    nb, nb_media, total_pose = 0, 0, False

    def _suivre() -> None:
        """Recopie l'état du parcours dans le compteur du job."""
        nonlocal total_pose
        if not cle_progression or total_pose:
            return
        if flux.parcours_fini:
            _prog_total(cle_progression, flux.trouves)
            if flux.illisibles and cle_progression in _progression:
                # Remontés dans le résultat du job : « N dossier(s) non lu(s) », avec les premiers nommés.
                _progression[cle_progression]["illisibles"] = flux.illisibles
            total_pose = True
        else:
            _prog_trouves(cle_progression, flux.trouves)

    try:
        async for entry in flux:
            _suivre()
            nb += 1
            rel, taille = entry["rel"], entry["taille"]
            chemin_doc = f"smb://{hote}/{partage}{rel}"
            ext = Path(rel).suffix.lstrip(".").lower()
            try:
                if media_a_cataloguer(ext) or taille > taille_max:
                    # Médias (hors audio transcriptible) : catalogue léger (nom/taille) SANS fetch ni
                    # Tika/IA/embeddings. L'audio, lui, part dans le `else` → fetch + transcription.
                    # Fichiers TROP VOLUMINEUX : idem — on les référence sans les rapatrier. Un ZIP de
                    # 8,9 Go téléchargé en /tmp avait saturé le disque du LXC et bloqué PostgreSQL
                    # (incident 21/07). Seuil = `index_taille_max_mo`.
                    if media_a_cataloguer(ext):
                        nb_media += 1
                    else:
                        log.warning("Fichier trop volumineux — référencé sans extraction",
                                    fichier=rel, octets=taille, max_octets=taille_max)
                    async with AsyncSessionLocal() as db:
                        await service.catalogue_media(chemin=chemin_doc, nom=Path(rel).name, taille=taille,
                                                      source="watch", date_modification=_dt_utc(entry.get("mtime")), db=db)
                        await db.commit()
                else:
                    # Documents : pipeline complet (fetch temp → extraction → IA → embeddings).
                    # `chemin_logique` fait enregistrer le chemin smb:// dès l'insertion : la
                    # détection de version compare alors au BON chemin (avant, on corrigeait le
                    # chemin après coup et un fichier modifié créait une ligne en double).
                    tmp = None
                    try:
                        tmp = await smb_service.fetch_to_temp(hote, partage, rel, identifiant, secret, domaine)
                        async with AsyncSessionLocal() as db:
                            await service.process_file(
                                Path(tmp), source="watch", db=db,
                                chemin_logique=chemin_doc,
                                mtime_fichier=_dt_utc(entry.get("mtime")),
                            )
                            await db.commit()
                    finally:
                        if tmp and os.path.exists(tmp):
                            os.unlink(tmp)
            except Exception as e:
                log.error("Erreur indexation SMB", fichier=rel, erreur=str(e))
            finally:
                if cle_progression:
                    _prog_tick(cle_progression)
                await asyncio.sleep(0)  # rendre la main à l'event loop entre deux fichiers
        _suivre()   # parcours vide ou fini sans nouveau fichier : poser le total quand même
        log.info("Indexation source SMB terminée", hote=hote, partage=partage, nb=nb,
                 nb_media_catalogue=nb_media, nb_dossiers_illisibles=len(flux.illisibles))
    except smb_service.WalkAnnule:
        log.info("Énumération SMB annulée", hote=hote, partage=partage, nb_deja_traites=nb)
    finally:
        if cle_progression:
            _prog_fin(cle_progression)
