"""
Sauvegarde de la base — pg_dump (manuel + AUTO planifié par le worker).
=======================================================================
Crée un dump PostgreSQL (format custom `-Fc`) dans `storage/backups/` (monté hors conteneur
via `BACKUP_DIR`). L'auto est planifié dans `job_worker._backup_scheduler`.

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
"""
import asyncio
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

from config import get_settings
from logger import get_logger

settings = get_settings()
log = get_logger(__name__)

BACKUP_DIR = Path("/app/storage/backups")

#: Tables dont on sauvegarde la STRUCTURE mais pas les données : elles se reconstruisent, et
#: pèsent à elles seules plus que tout le reste (des centaines de milliers de lignes d'inventaire).
#: Après une restauration : relancer un scan de l'inventaire ; le corps des mails se retélécharge.
#: Une table absente de la base est simplement ignorée par pg_dump.
TABLES_RECONSTRUCTIBLES = ("inv_entrees", "inv_instantanes", "inv_envoi_dossiers", "mail_corps")


def arguments_pg_dump(host: str, port: str, user: str, db: str, dest: str) -> list[str]:
    """La ligne de commande de pg_dump. Fonction PURE (le mot de passe passe par PGPASSWORD)."""
    exclusions = [f"--exclude-table-data={t}" for t in TABLES_RECONSTRUCTIBLES]
    return ["pg_dump", "-h", host, "-p", port, "-U", user, "-d", db, "-Fc", *exclusions, "-f", dest]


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
    dest = BACKUP_DIR / f"matotheque-{ts}.dump"
    env = {**os.environ, "PGPASSWORD": pwd}
    proc = await asyncio.create_subprocess_exec(
        *arguments_pg_dump(host, port, user, db, str(dest)),
        env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        # Ne JAMAIS laisser un fichier tronqué/0 octet derrière soi (il polluait la liste et
        # faisait croire à une sauvegarde existante).
        dest.unlink(missing_ok=True)
        raise RuntimeError((err or b"").decode(errors="replace")[:400] or "pg_dump a échoué")
    taille = dest.stat().st_size
    log.info("Sauvegarde base créée", fichier=dest.name, octets=taille, libre_apres=espace_libre())
    return {"fichier": dest.name, "taille_octets": taille, "date": ts}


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
            "taille_octets": st.st_size,
            "dossier": dossier,
            "date": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
        })
    return out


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
