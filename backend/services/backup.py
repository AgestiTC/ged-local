"""
Sauvegarde de la base — pg_dump (manuel + AUTO planifié par le worker).
=======================================================================
Crée un dump PostgreSQL (format custom `-Fc`) dans `storage/backups/` (monté hors conteneur
via `BACKUP_DIR`). L'auto est planifié dans `scheduler.sauvegarde._backup_scheduler`.

RESTAURATION — depuis la v1.228.0 (25/11/2026), l'image embarque `postgresql-client-16`, la même
version majeure que le serveur : un dump récent se restaure par le conteneur *postgres* lui-même :

    docker cp <dump> docflow_postgres:/tmp/d.dump
    docker exec docflow_postgres pg_restore -U <user> -d <db> --clean --if-exists --no-owner /tmp/d.dump

⚠️ Dumps faits AVANT la v1.228.0 : client v17, format NON lisible par un pg_restore v16 (piège du
17/07). Les restaurer avec un client v17 jetable, sur le réseau de l'application :

    docker run --rm --network docflow_network -v <dossier_du_dump>:/d -e PGPASSWORD=… postgres:17 \\
      pg_restore -h postgres -U <user> -d <db> --clean --if-exists --no-owner /d/<dump>

(les WARNING `already exists` / `unrecognized parameter transaction_timeout` sont cosmétiques ;
pg_restore continue).

SAUVEGARDE CHIFFRÉE (`…-chiffree.dump`, depuis la v1.316.0) : la déchiffrer d'abord, avec la phrase
de protection (le fichier se suffit à lui-même, la base peut être perdue) :

    docker compose exec -it backend python -m outils.dechiffrer_sauvegarde \
        /app/storage/backups/<sauvegarde>-chiffree.dump -o /app/storage/restauration.dump

puis restaurer `restauration.dump` comme ci-dessus, et le supprimer ensuite (il est en clair).
"""
import asyncio
import contextlib
import os
import re
import shutil
import time
from datetime import datetime, timezone

try:
    import fcntl
except ImportError:  # Windows (poste de dev) : pas de verrou inter-process
    fcntl = None  # type: ignore[assignment]
from pathlib import Path
from urllib.parse import unquote

from config import get_settings
from logger import get_logger
from services.backup_chiffrement import est_chiffree

settings = get_settings()
log = get_logger(__name__)

BACKUP_DIR = Path("/app/storage/backups")

#: Tables dont on sauvegarde la STRUCTURE mais pas les données : elles se reconstruisent, et
#: pèsent à elles seules plus que tout le reste (des centaines de milliers de lignes d'inventaire).
#: Après une restauration : relancer un scan de l'inventaire ; le corps des mails se retélécharge.
#: Une table absente de la base est simplement ignorée par pg_dump.
TABLES_RECONSTRUCTIBLES = ("inv_entrees", "inv_instantanes", "inv_envoi_dossiers", "mail_corps")


def arguments_pg_dump(host: str, port: str, user: str, db: str, dest: str | None) -> list[str]:
    """La ligne de commande de pg_dump. Fonction PURE (le mot de passe passe par PGPASSWORD).
    `dest` None = sur la sortie standard (sauvegarde chiffrée : le clair ne touche jamais le disque)."""
    exclusions = [f"--exclude-table-data={t}" for t in TABLES_RECONSTRUCTIBLES]
    sortie = ["-f", dest] if dest else []
    return ["pg_dump", "-h", host, "-p", port, "-U", user, "-d", db, "-Fc", *exclusions, *sortie]


def cles_chiffrement() -> tuple[str, str] | None:
    """(clé publique, clé privée chiffrée) si le chiffrement des sauvegardes est ACTIF, sinon None.
    Voir services/backup_chiffrement.py : la phrase n'est jamais stockée, la clé publique suffit."""
    from services import runtime_config
    if not runtime_config.est_actif(runtime_config.effective("backup_chiffre")):
        return None
    publique = runtime_config.effective("backup_cle_publique")
    privee = runtime_config.effective("backup_cle_privee")
    return (publique, privee) if publique and privee else None


def _conn() -> tuple[str, str, str, str, str]:
    """(user, password, host, port, db) depuis DATABASE_URL.

    ⚠️ Le mot de passe (et l'utilisateur) sont URL-ENCODÉS dans DATABASE_URL (config.py fait
    `quote(password, safe='')`) : un mot de passe `openssl rand -base64` contient `/ + =` → `%2F %2B %3D`.
    SQLAlchemy les décode pour se connecter ; ici il faut donc **DÉCODER** (`unquote`) avant de les
    passer à pg_dump/pg_restore, sinon `pg_dump` reçoit le mot de passe encodé → auth échoue (bug 17/07).
    """
    url = settings.database_url
    m = re.match(r".+://([^:]+):([^@]+)@([^:/]+):?(\d+)?/([^?]+)", url)
    if not m:
        raise RuntimeError("DATABASE_URL non parsable")
    user, pwd, host, port, db = m.groups()
    user, pwd = unquote(user), unquote(pwd)
    return user, pwd, host, port or "5432", db


def espace_libre() -> int:
    """Octets libres sur le volume qui héberge les sauvegardes."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    return shutil.disk_usage(BACKUP_DIR).free


def taille_estimee() -> int:
    """Taille probable du prochain dump = la plus grosse sauvegarde existante (défaut 2 Go)."""
    tailles = [f.stat().st_size for f in BACKUP_DIR.glob("*.dump")] if BACKUP_DIR.exists() else []
    return max(tailles) if tailles else 2 * 1024**3


async def dump() -> dict:
    """
    Lance pg_dump → fichier .dump horodaté. Retourne {fichier, taille_octets, date}.

    ⚠️ Vérifie l'espace libre AVANT de lancer pg_dump (incident 21/07 : le disque du LXC s'est
    rempli — 8 dumps × 1,5 Go — puis chaque tentative échouait en laissant un fichier **0 octet**,
    et PostgreSQL lui-même ne pouvait plus écrire). On refuse proprement plutôt que de saturer,
    et on **supprime le fichier partiel** si pg_dump échoue.
    """
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    with _verrou_exclusif():
        # Sous le verrou, aucun autre dump ne tourne : un `.partial` présent est le reste d'un
        # dump INTERROMPU (conteneur redémarré en plein pg_dump) — jamais une sauvegarde.
        for reste in BACKUP_DIR.glob(f"*{SUFFIXE_PARTIEL}"):
            reste.unlink(missing_ok=True)
            log.warning("Sauvegarde interrompue retirée", fichier=reste.name)
        return await _dump_sous_verrou()


#: Suffixe d'un dump EN COURS. Le fichier ne prend son nom `.dump` qu'une fois pg_dump terminé
#: avec succès : un conteneur arrêté en plein dump (chaque déploiement) laissait sinon un `.dump`
#: tronqué (2,2 Go sur 4,3), listé et compté dans la rétention comme une vraie sauvegarde —
#: 3 des 8 sauvegardes gardées en prod étaient inutilisables le 28/11/2026.
SUFFIXE_PARTIEL = ".dump.partial"


class SauvegardeEnCours(RuntimeError):
    """Une autre sauvegarde (manuelle ou auto, autre conteneur) tourne déjà."""


@contextlib.contextmanager
def _verrou_exclusif():
    """Verrou de fichier partagé par l'API et le worker (même dossier monté) : deux pg_dump de
    20 min en parallèle doublaient la charge du LXC. Sans `fcntl` (poste Windows) : pas de verrou."""
    if fcntl is None:
        yield
        return
    with open(BACKUP_DIR / ".verrou", "a+") as f:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SauvegardeEnCours("Une sauvegarde est déjà en cours — réessayer dans une vingtaine de minutes.") from exc
        try:
            yield
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def secondes_avant_prochaine(heures: float, maintenant: float | None = None) -> float:
    """Combien attendre avant la prochaine sauvegarde AUTO, d'après la plus récente déjà faite.
    0 = due. Sans cela, chaque redémarrage du worker relançait un dump 5 min après le boot : six
    déploiements dans la journée = six dumps (dont plusieurs tués en route)."""
    if heures <= 0:
        return 0.0
    dates = [f.stat().st_mtime for f in BACKUP_DIR.glob("*.dump")] if BACKUP_DIR.exists() else []
    if not dates:
        return 0.0
    ecoule = (maintenant if maintenant is not None else time.time()) - max(dates)
    return max(0.0, heures * 3600 - ecoule)


async def _dump_sous_verrou() -> dict:
    besoin = int(taille_estimee() * 1.3)          # marge : le dump peut grossir
    libre = espace_libre()
    if libre < besoin:
        raise RuntimeError(
            f"Espace disque insuffisant pour sauvegarder : {libre / 1024**3:.1f} Go libres, "
            f"~{besoin / 1024**3:.1f} Go nécessaires. Réduis la rétention, libère de la place, "
            f"ou pointe BACKUP_DIR vers un stockage externe (NAS)."
        )

    user, pwd, host, port, db = _conn()
    ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d-%H%M%S")
    cles = cles_chiffrement()
    nom = f"matotheque-{ts}-chiffree" if cles else f"matotheque-{ts}"
    dest = BACKUP_DIR / f"{nom}.dump"
    partiel = BACKUP_DIR / f"{nom}{SUFFIXE_PARTIEL}"
    env = {**os.environ, "PGPASSWORD": pwd}
    proc = await asyncio.create_subprocess_exec(
        *arguments_pg_dump(host, port, user, db, None if cles else str(partiel)),
        env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        err = await (_chiffrer_flux(proc, partiel, *cles) if cles else _attendre(proc))
    except Exception:
        partiel.unlink(missing_ok=True)
        raise
    if proc.returncode != 0:
        # Ne JAMAIS laisser un fichier tronqué/0 octet derrière soi (il polluait la liste et
        # faisait croire à une sauvegarde existante).
        partiel.unlink(missing_ok=True)
        raise RuntimeError((err or b"").decode(errors="replace")[:400] or "pg_dump a échoué")
    os.replace(partiel, dest)                     # atomique : un `.dump` est TOUJOURS complet
    taille = dest.stat().st_size
    log.info("Sauvegarde base créée", fichier=dest.name, octets=taille, chiffree=bool(cles),
             libre_apres=espace_libre())
    return {"fichier": dest.name, "taille_octets": taille, "date": ts, "chiffree": bool(cles)}


async def _attendre(proc) -> bytes:
    _, err = await proc.communicate()
    return err or b""


async def _chiffrer_flux(proc, partiel: Path, publique: str, privee: str) -> bytes:
    """Lit pg_dump sur sa sortie standard et l'écrit CHIFFRÉ dans `partiel`, bloc par bloc.
    La sortie d'erreur est lue en parallèle : un pg_dump bavard bloquerait sinon sur un tuyau plein."""
    from services.backup_chiffrement import TAILLE_BLOC, Chiffreur

    async def erreurs() -> bytes:
        return await proc.stderr.read() if proc.stderr else b""

    tache_err = asyncio.ensure_future(erreurs())
    try:
        with open(partiel, "wb") as f:
            chiffreur = Chiffreur(publique, privee, f)
            while True:
                morceau = await proc.stdout.read(TAILLE_BLOC)
                if not morceau:
                    break
                chiffreur.ecrire(morceau)
            chiffreur.terminer()
        await proc.wait()
    except BaseException:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
        tache_err.cancel()
        raise
    return await tache_err


def liste() -> list[dict]:
    """Sauvegardes disponibles (plus récentes d'abord) : nom, taille, dossier, date."""
    if not BACKUP_DIR.exists():
        return []
    dossier = str(BACKUP_DIR)
    out = []
    for f in sorted(BACKUP_DIR.glob("*.dump"), key=lambda p: p.name, reverse=True):
        st = f.stat()
        out.append({
            "fichier": f.name,
            "chiffree": est_chiffree(f),
            "taille_octets": st.st_size,
            "dossier": dossier,
            "date": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
        })
    return out


def chemin_sauvegarde(fichier: str) -> Path:
    """Le chemin d'une sauvegarde d'après son NOM seul (anti-traversée) ; ValueError sinon."""
    if not fichier or "/" in fichier or "\\" in fichier or ".." in fichier or not fichier.endswith(".dump"):
        raise ValueError("Nom de fichier invalide")
    return BACKUP_DIR / fichier


def supprimer(fichier: str) -> None:
    """Supprime UNE sauvegarde (la phrase a été vérifiée par l'appelant). FileNotFoundError si absente."""
    chemin = chemin_sauvegarde(fichier)
    if not chemin.is_file():
        raise FileNotFoundError(fichier)
    chemin.unlink()
    log.warning("Sauvegarde supprimée à la main", fichier=fichier)


def prune(garder: int) -> int:
    """Ne conserve que les `garder` sauvegardes les plus récentes ; supprime les plus anciennes.
    Retourne le nombre de fichiers supprimés. `garder <= 0` → ne purge rien (garde-fou)."""
    if garder <= 0 or not BACKUP_DIR.exists():
        return 0
    fichiers = sorted(BACKUP_DIR.glob("*.dump"), key=lambda p: p.name, reverse=True)
    supprimes = 0
    for f in fichiers[garder:]:
        try:
            f.unlink()
            supprimes += 1
        except OSError as e:
            log.warning("Purge sauvegarde impossible", fichier=f.name, erreur=str(e))
    if supprimes:
        log.info("Anciennes sauvegardes purgées", supprimees=supprimes, gardees=garder)
    return supprimes
