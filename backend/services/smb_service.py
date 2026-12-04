"""
Service SMB — lister partages, parcourir, lire (pysmb)
======================================================
Permet à Matothèque de découvrir et lire des fichiers sur un serveur SMB
distant (NAS), pour choisir quels dossiers indexer sans rien monter.

pysmb est synchrone → chaque appel est exécuté dans un thread (`asyncio.to_thread`)
pour ne pas bloquer l'event loop async de FastAPI.
"""

import asyncio
import logging
import tempfile
from pathlib import Path

from smb.SMBConnection import SMBConnection
from smb.smb_structs import OperationFailure

from logger import get_logger

log = get_logger(__name__)

# pysmb loggue CHAQUE message SMB2 (très verbeux) → on coupe le bruit
for _noisy in ("SMB", "SMB.SMBConnection", "NMB", "NMB.NetBIOS"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

_PORT = 445  # SMB direct TCP


def _connect(hote: str, identifiant: str | None, secret: str | None, domaine: str | None) -> SMBConnection:
    """Ouvre une connexion SMB (NTLMv2, direct TCP). Invité si pas d'identifiant."""
    user = identifiant or "guest"
    pwd = secret or ""
    conn = SMBConnection(
        user, pwd, "matotheque", hote,
        domain=domaine or "",
        use_ntlm_v2=True, is_direct_tcp=True,
    )
    if not conn.connect(hote, _PORT, timeout=10):
        raise ConnectionError(f"Connexion SMB refusée sur {hote}")
    return conn


# ─── Versions synchrones (exécutées en thread) ────────────────────────────────

def _list_shares_sync(hote, identifiant, secret, domaine) -> list[str]:
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        # type 0 = disque ; on exclut les partages admin/cachés ($)
        return sorted(
            s.name for s in conn.listShares()
            if getattr(s, "type", 0) == 0 and not s.name.endswith("$")
        )
    finally:
        conn.close()


def _browse_sync(hote, partage, chemin, identifiant, secret, domaine) -> list[dict]:
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        entries = []
        for f in conn.listPath(partage, chemin or "/"):
            if f.filename in (".", ".."):
                continue
            entries.append({
                "nom": f.filename,
                "dossier": bool(f.isDirectory),
                "taille": int(f.file_size),
                # Date de modif (epoch) : la synchro des fichiers de racine s'en sert (plan partages, 4a).
                "mtime": float(getattr(f, "last_write_time", 0) or 0) or None,
            })
        entries.sort(key=lambda e: (not e["dossier"], e["nom"].lower()))
        return entries
    finally:
        conn.close()


def _fetch_to_temp_sync(hote, partage, chemin, identifiant, secret, domaine) -> str:
    """Télécharge un fichier vers un fichier temporaire local. Retourne son chemin."""
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        suffix = Path(chemin).suffix
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        try:
            conn.retrieveFile(partage, chemin, tmp)
        finally:
            tmp.close()
        return tmp.name
    finally:
        conn.close()


def _est_temp(nom: str) -> bool:
    """Fichier temporaire/caché à ignorer (ex. ~$doc.xlsx, .DS_Store, *.tmp)."""
    return (
        nom.startswith("~$") or nom.startswith(".")
        or nom.lower().endswith((".tmp", ".bak", ".crdownload", ".part"))
    )


# Dossiers système (Synology surtout) à ne jamais indexer : corbeille, miniatures, snapshots
DOSSIERS_SYSTEME = {"#recycle", "@eadir", "#snapshot", "#recycle bin", "$recycle.bin"}


def _est_dossier_systeme(nom: str) -> bool:
    return nom.lower() in DOSSIERS_SYSTEME


class WalkAnnule(Exception):
    """Levée quand l'énumération SMB est annulée (drapeau `cancel_event` positionné)."""


#: Dossiers non lus nommés au plus dans un résultat (le nombre, lui, est exact).
MAX_ILLISIBLES_NOMMES = 20


class FichiersSMB(list):
    """La liste des fichiers d'un parcours SMB, plus `illisibles` : les sous-dossiers que le NAS a
    refusé d'ouvrir (droit retiré au compte…), sautés au lieu de faire échouer tout le parcours."""

    def __init__(self, fichiers=(), illisibles=()):
        super().__init__(fichiers)
        self.illisibles: list[str] = list(illisibles)


def _walk_files_sync(hote, partage, chemin, identifiant, secret, domaine, extensions,
                     cancel_event=None, on_fichier=None) -> FichiersSMB:
    """Liste récursivement les fichiers (filtrés par extension) avec taille et date de modif.
    Retourne [{rel, taille, mtime}] — taille : cataloguer les médias sans fetch ; mtime (epoch)
    : détecter les fichiers modifiés lors d'une synchro incrémentale, sans rien télécharger.

    `cancel_event` (threading.Event) : vérifié avant la connexion puis à chaque dossier →
    l'énumération, non interruptible par `task.cancel()` (thread), s'arrête proprement quand
    l'annulation est demandée.

    `on_fichier(entree)` : appelé (dans le thread) pour chaque fichier retenu, dès qu'il est vu —
    c'est ce qui permet d'indexer AU FIL du parcours (`FluxFichiersSMB`)."""
    if cancel_event is not None and cancel_event.is_set():
        raise WalkAnnule()
    conn = _connect(hote, identifiant, secret, domaine)
    fichiers: list[dict] = []
    illisibles: list[str] = []
    racine = chemin or "/"
    try:
        def _rec(rel: str):
            if cancel_event is not None and cancel_event.is_set():
                raise WalkAnnule()
            try:
                entrees = conn.listPath(partage, rel or "/")
            except OperationFailure:
                if rel == racine:
                    raise   # la racine du périmètre refusée : un échec franc, comme avant
                # Un sous-dossier fermé au compte (ex. `homes/Tom/Rapport-PDF`, 14/11/2026) : on le saute
                # et on le NOMME, au lieu d'arrêter toute l'indexation sans créer une seule fiche.
                log.warning("Dossier SMB illisible — sauté", partage=partage, dossier=rel)
                illisibles.append(rel)
                return
            for f in entrees:
                if f.filename in (".", "..") or _est_temp(f.filename):
                    continue
                sous = f"{rel.rstrip('/')}/{f.filename}"
                if f.isDirectory:
                    if _est_dossier_systeme(f.filename):
                        continue  # corbeille / @eaDir / snapshots → ignorés
                    _rec(sous)
                else:
                    ext = Path(f.filename).suffix.lstrip(".").lower()
                    if not extensions or ext in extensions:
                        entree = {
                            "rel": sous,
                            "taille": int(f.file_size),
                            # last_write_time : epoch flottant. Absent/0 sur certains serveurs
                            # → None, et la synchro retombe alors sur la comparaison de taille.
                            "mtime": float(getattr(f, "last_write_time", 0) or 0) or None,
                        }
                        fichiers.append(entree)
                        if on_fichier is not None:
                            on_fichier(entree)
        _rec(racine)
    finally:
        conn.close()
    return FichiersSMB(fichiers, illisibles)


# ─── Écriture SMB (déplacement vers corbeille) ────────────────────────────────
# pysmb sait écrire : createDirectory / rename / storeFile / deleteFiles.
# Utilisé pour déplacer un fichier vers une corbeille « A-SUPPRIMER-MATOTEQUE/ »
# (jamais de suppression définitive). Opérations DESTRUCTIVES → à manier avec soin.

def _ensure_dir_sync(hote, partage, chemin, identifiant, secret, domaine) -> None:
    """Crée le dossier (et ses parents) sur le partage s'il n'existe pas."""
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        cur = ""
        for part in [p for p in chemin.strip("/").split("/") if p]:
            cur = f"{cur}/{part}"
            try:
                conn.createDirectory(partage, cur)
            except Exception:
                pass  # existe déjà → on continue
    finally:
        conn.close()


def _move_sync(hote, partage, src, dst, identifiant, secret, domaine) -> None:
    """Déplace/renomme un fichier dans le partage (src, dst = chemins relatifs)."""
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        conn.rename(partage, src, dst)
    finally:
        conn.close()


def _exists_sync(hote, partage, chemin, identifiant, secret, domaine) -> bool:
    """Vrai si un fichier/dossier existe à ce chemin relatif."""
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        try:
            conn.getAttributes(partage, chemin)
            return True
        except Exception:
            return False
    finally:
        conn.close()


def _store_text_sync(hote, partage, chemin, contenu, identifiant, secret, domaine) -> None:
    """Écrit un petit fichier texte (validation d'écriture)."""
    import io
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        conn.storeFile(partage, chemin, io.BytesIO(contenu.encode("utf-8")))
    finally:
        conn.close()


def _store_file_sync(hote, partage, chemin, local_path, identifiant, secret, domaine) -> None:
    """Dépose un fichier local sur le partage (rangement d'un scan vers le NAS)."""
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        with open(local_path, "rb") as fh:
            conn.storeFile(partage, chemin, fh)
    finally:
        conn.close()


def _delete_file_sync(hote, partage, chemin, identifiant, secret, domaine) -> None:
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        conn.deleteFiles(partage, chemin)
    finally:
        conn.close()


def _delete_dir_sync(hote, partage, chemin, identifiant, secret, domaine) -> None:
    conn = _connect(hote, identifiant, secret, domaine)
    try:
        conn.deleteDirectory(partage, chemin)
    finally:
        conn.close()


# ─── Wrappers async ───────────────────────────────────────────────────────────

async def list_shares(hote, identifiant=None, secret=None, domaine=None) -> list[str]:
    return await asyncio.to_thread(_list_shares_sync, hote, identifiant, secret, domaine)


async def browse(hote, partage, chemin="/", identifiant=None, secret=None, domaine=None) -> list[dict]:
    return await asyncio.to_thread(_browse_sync, hote, partage, chemin, identifiant, secret, domaine)


async def fetch_to_temp(hote, partage, chemin, identifiant=None, secret=None, domaine=None) -> str:
    return await asyncio.to_thread(_fetch_to_temp_sync, hote, partage, chemin, identifiant, secret, domaine)


async def walk_files(hote, partage, chemin, identifiant=None, secret=None, domaine=None,
                     extensions=None, cancel_event=None) -> FichiersSMB:
    """Retourne [{rel, taille, mtime}] (récursif, filtré par extension) ; `.illisibles` = les
    sous-dossiers refusés, sautés. `cancel_event` rend l'énumération annulable (voir `_walk_files_sync`)."""
    return await asyncio.to_thread(_walk_files_sync, hote, partage, chemin, identifiant,
                                   secret, domaine, extensions, cancel_event)


class FluxFichiersSMB:
    """Les fichiers d'un parcours SMB livrés AU FIL de l'énumération (25/11/2026).

    Avant, l'indexation attendait la liste COMPLÈTE : sur un gros `home`, plusieurs minutes
    « Énumération des fichiers… » sans une fiche créée. Ici le parcours tourne dans un thread qui
    dépose chaque fichier dans une file ; `async for` les rend dès qu'ils arrivent.

    - `trouves` : fichiers vus par le parcours jusqu'ici (livrés ou encore en file) ;
      `parcours_fini` : passe à vrai DÈS que le parcours s'achève, même s'il reste des fichiers
      en file — c'est là que le total est connu ; `illisibles` : connus à ce moment-là.
    - La file n'est PAS bornée : le parcours ne doit pas attendre l'indexation (des heures), sinon
      la connexion SMB resterait ouverte tout ce temps. 65 000 petits dicts tiennent en mémoire.
    - Une erreur du parcours (racine refusée, `WalkAnnule`) remonte au `async for`, après les
      fichiers déjà livrés — la racine refusée échoue donc toujours avant toute fiche.
    - Sortir de la boucle avant la fin (annulation, exception) positionne `cancel_event` : le
      thread s'arrête au dossier suivant au lieu de finir l'arbre pour rien.
    """

    _FIN = object()

    def __init__(self, hote, partage, chemin, identifiant=None, secret=None, domaine=None,
                 extensions=None, cancel_event=None):
        import threading
        self._args = (hote, partage, chemin, identifiant, secret, domaine, extensions)
        self.cancel_event = cancel_event if cancel_event is not None else threading.Event()
        self.trouves = 0
        self.parcours_fini = False
        self.illisibles: list[str] = []
        self._fil = None

    async def __aiter__(self):
        loop = asyncio.get_running_loop()
        file: asyncio.Queue = asyncio.Queue()

        # Exécutées SUR la boucle (call_soon_threadsafe) : l'ordre des appels du thread est gardé,
        # et les compteurs ne sont touchés que par la boucle.
        def recu(entree):
            self.trouves += 1
            file.put_nowait(entree)

        def fini(res, exc):
            self.parcours_fini = True
            if res is not None:
                self.illisibles = list(getattr(res, "illisibles", []))
            file.put_nowait((self._FIN, exc))

        def parcourir():
            try:
                res = _walk_files_sync(*self._args, cancel_event=self.cancel_event,
                                       on_fichier=lambda e: loop.call_soon_threadsafe(recu, e))
                loop.call_soon_threadsafe(fini, res, None)
            except BaseException as exc:  # noqa: BLE001 — relayée telle quelle au consommateur
                loop.call_soon_threadsafe(fini, None, exc)

        # Référence gardée sur l'objet : le thread peut finir APRÈS la sortie de la boucle
        # (annulation), la tâche qui l'attend ne doit pas être ramassée en cours de route.
        self._fil = asyncio.ensure_future(asyncio.to_thread(parcourir))
        termine = False
        try:
            while True:
                item = await file.get()
                if isinstance(item, tuple) and len(item) == 2 and item[0] is self._FIN:
                    termine = True
                    if item[1] is not None:
                        raise item[1]
                    return
                yield item
        finally:
            if not termine:
                self.cancel_event.set()   # le thread s'arrête au prochain dossier


async def ensure_dir(hote, partage, chemin, identifiant=None, secret=None, domaine=None) -> None:
    await asyncio.to_thread(_ensure_dir_sync, hote, partage, chemin, identifiant, secret, domaine)


async def move_file(hote, partage, src, dst, identifiant=None, secret=None, domaine=None) -> None:
    await asyncio.to_thread(_move_sync, hote, partage, src, dst, identifiant, secret, domaine)


async def exists(hote, partage, chemin, identifiant=None, secret=None, domaine=None) -> bool:
    return await asyncio.to_thread(_exists_sync, hote, partage, chemin, identifiant, secret, domaine)


async def store_text(hote, partage, chemin, contenu, identifiant=None, secret=None, domaine=None) -> None:
    await asyncio.to_thread(_store_text_sync, hote, partage, chemin, contenu, identifiant, secret, domaine)


async def store_file(hote, partage, chemin, local_path, identifiant=None, secret=None, domaine=None) -> None:
    await asyncio.to_thread(_store_file_sync, hote, partage, chemin, local_path, identifiant, secret, domaine)


async def delete_file(hote, partage, chemin, identifiant=None, secret=None, domaine=None) -> None:
    await asyncio.to_thread(_delete_file_sync, hote, partage, chemin, identifiant, secret, domaine)


async def delete_dir(hote, partage, chemin, identifiant=None, secret=None, domaine=None) -> None:
    await asyncio.to_thread(_delete_dir_sync, hote, partage, chemin, identifiant, secret, domaine)


async def test_connexion(hote, identifiant=None, secret=None, domaine=None) -> dict:
    """Teste la connexion et retourne {ok, partages|erreur}."""
    try:
        shares = await list_shares(hote, identifiant, secret, domaine)
        return {"ok": True, "partages": shares}
    except Exception as exc:
        log.warning("Test SMB échoué", hote=hote, erreur=str(exc))
        return {"ok": False, "erreur": str(exc)}
