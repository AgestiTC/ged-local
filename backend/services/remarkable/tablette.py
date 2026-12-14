"""
La tablette en SSH, sur le réseau local
========================================
- **Lire** (synchronisation) : `ls` et `tar` vers la sortie standard (pas de SFTP, absent de certains logiciels
  reMarkable). Une synchronisation n'écrit jamais rien.
- **Ajouter un document** (`ajouter`, appelé seulement par `envoi.py`, sur demande confirmée) : un document NEUF,
  jamais un remplacement ni une suppression. Il est préparé à côté, contrôlé, puis mis en place d'un coup.

- **Réseau local seulement** : une adresse publique est refusée (Matothèque reste 100 % locale).
- **Clé d'hôte retenue au premier contact** : si elle change (autre appareil à cette adresse, tablette
  réinitialisée), la connexion s'arrête AVANT l'envoi du mot de passe.
- **En veille n'est pas une panne** : la tablette dort presque toujours (`TabletteEnVeille`).
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import ipaddress
import json
import socket
import tarfile
import tempfile
from pathlib import Path
from typing import Protocol

from logger import get_logger
from services.remarkable.xochitl import PAGE_TABLETTE, UUID_TABLETTE

log = get_logger(__name__)

DOSSIER = "/home/root/.local/share/remarkable/xochitl"
# Même partition que DOSSIER : un envoi interrompu reste là, invisible pour la tablette, et est effacé au suivant.
PREPARATION = "/home/root/.matotheque-envoi"
RESERVE_OCTETS = 200 * 1024 * 1024   # place toujours laissée libre sur la tablette
UTILISATEUR = "root"
DELAI_CONNEXION_S = 8
DELAI_LECTURE_S = 60
CATALOGUE_MAX = 64 * 1024 * 1024
NOTE_MAX = 400 * 1024 * 1024
_RESEAUX_LOCAUX = tuple(ipaddress.ip_network(r) for r in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7"))


class ErreurTablette(RuntimeError):
    """Cause lisible, à montrer telle quelle."""


class TabletteEnVeille(ErreurTablette):
    """Injoignable : éteinte, en veille, ou hors du Wi-Fi de la maison."""


class SshFerme(ErreurTablette):
    """Éveillée et sur le réseau, mais le port SSH refuse : l'accès par le Wi-Fi est coupé (défaut du système
    de la reMarkable 2 depuis la version 3.20 environ)."""

    MESSAGE = ("La tablette est sur le réseau, mais son accès SSH par le Wi-Fi est coupé. Branche-la en USB à un "
               "ordinateur et lance une fois : ssh root@10.11.99.1 \"rm-ssh-over-wlan on\" (même mot de passe).")

    def __init__(self) -> None:
        super().__init__(self.MESSAGE)


class CleHoteChangee(ErreurTablette):
    """L'appareil qui répond n'est pas celui du premier contact."""


class Tablette(Protocol):
    """Ce qu'il faut pour lire une tablette (la vraie en SSH, une fausse dans les tests)."""

    async def catalogue(self) -> dict[str, bytes]: ...

    async def copier(self, uid: str, dossier: Path) -> None: ...


async def adresse_locale(adresse: str, port: int) -> str:
    """L'IP du réseau local à joindre. Lève `ErreurTablette` pour une adresse publique ou inconnue."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(adresse, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise ErreurTablette(f"Adresse introuvable : {adresse}") from e
    ips = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos]
    if not ips or any(not any(ip in r for r in _RESEAUX_LOCAUX if r.version == ip.version) for ip in ips):
        raise ErreurTablette("L'adresse doit être celle de la tablette sur le réseau local (ex. 192.168.…)")
    return str(ips[0])


async def joignable(adresse: str, port: int, delai: float = 4) -> bool:
    """La tablette est-elle réveillée ? Une simple ouverture de connexion, sans mot de passe. Lève `SshFerme`
    si elle répond mais refuse : la dire « en veille » ferait chercher au mauvais endroit."""
    try:
        ip = await adresse_locale(adresse, port)
        _, ecriture = await asyncio.wait_for(asyncio.open_connection(ip, port), delai)
    except ConnectionRefusedError as e:
        raise SshFerme from e
    except (ErreurTablette, OSError, TimeoutError, asyncio.TimeoutError):
        return False
    ecriture.close()
    return True


def deballer_note(archive, uid: str, dossier: Path) -> int:
    """Écrit les fichiers UTILES d'une archive `tar` (pages `.rm`, PDF d'origine) dans `dossier`. Chaque nom
    est reconstruit, jamais suivi : une archive piégée ne peut pas sortir du dossier."""
    ecrits = total = 0
    with tarfile.open(fileobj=archive, mode="r|*") as tar:
        for m in tar:
            parties = m.name.removeprefix("./").split("/")
            if not m.isreg():
                continue
            if parties == [f"{uid}.pdf"]:
                cible = dossier / "source.pdf"
            elif (len(parties) == 2 and parties[0] == uid and parties[1].endswith(".rm")
                  and PAGE_TABLETTE.match(parties[1][:-3])):
                cible = dossier / "pages" / parties[1]
            else:
                continue
            total += m.size
            if total > NOTE_MAX:
                raise ErreurTablette("Note trop grosse (plus de 400 Mo)")
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_bytes(tar.extractfile(m).read())
            ecrits += 1
    return ecrits


class TabletteSSH:
    """À utiliser avec `async with`. `cle_hote` connue : exigée ; None : retenue dans `cle_vue`."""

    def __init__(self, adresse: str, port: int, mot_de_passe: str, cle_hote: str | None = None):
        self.adresse, self.port, self._secret, self.cle_hote = adresse, port, mot_de_passe, cle_hote
        self.cle_vue: str | None = None
        self._cnx = None

    async def __aenter__(self) -> "TabletteSSH":
        import asyncssh

        ip = await adresse_locale(self.adresse, self.port)
        parent = self

        class Client(asyncssh.SSHClient):
            def validate_host_public_key(self, host, addr, port, key) -> bool:
                parent.cle_vue = key.get_fingerprint()
                return parent.cle_hote in (None, parent.cle_vue)

        try:
            self._cnx = await asyncio.wait_for(asyncssh.connect(
                ip, self.port, username=UTILISATEUR, password=self._secret, client_factory=Client,
                known_hosts=([], [], []), client_keys=None, agent_path=None, config=None,
                preferred_auth="password,keyboard-interactive", login_timeout=DELAI_CONNEXION_S,
                # La tablette (dropbear) ne propose parfois que ssh-rsa.
                server_host_key_algs=["ssh-ed25519", "ecdsa-sha2-nistp256", "rsa-sha2-512", "rsa-sha2-256", "ssh-rsa"],
            ), DELAI_CONNEXION_S + 4)
        except asyncssh.HostKeyNotVerifiable as e:
            raise CleHoteChangee("L'appareil qui répond à cette adresse n'est pas la tablette connue (ou elle a été "
                                 "réinitialisée). Le mot de passe n'a pas été envoyé.") from e
        except asyncssh.PermissionDenied as e:
            raise ErreurTablette("Mot de passe refusé par la tablette. Il change à chaque remise à zéro : relis-le sur "
                                 "la tablette.") from e
        except ConnectionRefusedError as e:
            raise SshFerme from e
        except (OSError, TimeoutError, asyncio.TimeoutError, asyncssh.ConnectionLost) as e:
            raise TabletteEnVeille("La tablette ne répond pas : réveille-la et vérifie qu'elle est sur le Wi-Fi de la "
                                   "maison.") from e
        except asyncssh.Error as e:
            raise ErreurTablette(f"Connexion SSH impossible ({type(e).__name__})") from e
        return self

    async def __aexit__(self, *exc) -> None:
        if self._cnx is not None:
            self._cnx.close()

    async def _sortie(self, commande: str, vers, maximum: int) -> None:
        """La sortie standard d'une commande, écrite dans `vers` ; bornée en taille et en attente."""
        import asyncssh

        total = 0
        try:
            async with self._cnx.create_process(commande, encoding=None) as proc:
                while bloc := await asyncio.wait_for(proc.stdout.read(256 * 1024), DELAI_LECTURE_S):
                    total += len(bloc)
                    if total > maximum:
                        raise ErreurTablette("La tablette envoie plus de données que prévu : lecture arrêtée.")
                    vers.write(bloc)
        except (OSError, TimeoutError, asyncio.TimeoutError, asyncssh.Error) as e:
            raise TabletteEnVeille("La tablette s'est endormie pendant la lecture : ce qui est copié est gardé, la "
                                   "suite viendra au prochain essai.") from e

    async def catalogue(self) -> dict[str, bytes]:
        """`{nom: contenu}` des fichiers `.metadata` et `.content`."""
        tampon = io.BytesIO()
        await self._sortie(f"cd {DOSSIER} && L=$(ls | grep -E '^[0-9a-f-]+[.](metadata|content)$') && "
                           "[ -n \"$L\" ] && tar -cf - $L", tampon, CATALOGUE_MAX)
        if not tampon.tell():
            raise ErreurTablette("Aucune note trouvée : est-ce bien une tablette reMarkable ?")
        tampon.seek(0)
        with tarfile.open(fileobj=tampon, mode="r:") as tar:
            return {m.name.removeprefix("./"): tar.extractfile(m).read() for m in tar if m.isreg()}

    async def copier(self, uid: str, dossier: Path) -> None:
        if not UUID_TABLETTE.match(uid):   # jamais autre chose qu'un identifiant dans la commande
            raise ErreurTablette("Identifiant de note invalide")
        with tempfile.TemporaryFile() as archive:
            await self._sortie(f"cd {DOSSIER} && L=$(ls -d {uid} {uid}.pdf 2>/dev/null); "
                               "[ -n \"$L\" ] && tar -cf - $L", archive, NOTE_MAX)
            if archive.tell():
                archive.seek(0)
                await asyncio.to_thread(deballer_note, archive, uid, dossier)

    async def _commande(self, commande: str, entree: bytes | Path | None = None) -> tuple[int, bytes]:
        """(code de sortie, sortie standard) d'une commande courte, avec `entree` sur son entrée standard."""
        import asyncssh

        async def alimenter(proc) -> None:
            if isinstance(entree, Path):
                with entree.open("rb") as f:
                    while bloc := await asyncio.to_thread(f.read, 256 * 1024):
                        proc.stdin.write(bloc)
                        await asyncio.wait_for(proc.stdin.drain(), DELAI_LECTURE_S)
            elif entree:
                proc.stdin.write(entree)
            proc.stdin.write_eof()

        try:
            async with self._cnx.create_process(commande, encoding=None) as proc:
                await alimenter(proc)
                sortie = await asyncio.wait_for(proc.stdout.read(), DELAI_LECTURE_S)   # jusqu'à la fin
                await asyncio.wait_for(proc.wait_closed(), DELAI_LECTURE_S)
                return (proc.exit_status if proc.exit_status is not None else -1), sortie
        except (OSError, TimeoutError, asyncio.TimeoutError, asyncssh.Error) as e:
            raise TabletteEnVeille("La tablette s'est endormie pendant l'envoi : réveille-la et recommence.") from e

    async def etat_document(self, uid: str) -> tuple[bool, dict]:
        """(cet identifiant est-il déjà pris ?, son `.metadata`). Pris sans metadata = reste d'un document effacé."""
        _exiger_uuid(uid)
        code, sortie = await self._commande(
            f"cd {DOSSIER} || exit 9; ls -d {uid}* 2>/dev/null | head -n 1; cat {uid}.metadata 2>/dev/null; true")
        if code:
            raise ErreurTablette("Dossier des documents introuvable : est-ce bien une tablette reMarkable ?")
        premiere, _, reste = sortie.partition(b"\n")
        try:
            meta = json.loads(reste)
        except ValueError:
            meta = {}
        return bool(premiere.strip()), meta if isinstance(meta, dict) else {}

    async def ajouter(self, uid: str, genre: str, source: Path, metadata: bytes, content: bytes) -> None:
        """Ajoute un document neuf. Le `.metadata` arrive en DERNIER : sans lui, la tablette ignore le reste."""
        _exiger_uuid(uid)
        if genre not in ("pdf", "epub"):
            raise ErreurTablette("Seuls les PDF et les EPUB peuvent être envoyés.")
        code, sortie = await self._commande(
            f"rm -rf {PREPARATION} && mkdir -p {PREPARATION} && df -Pk {DOSSIER} | tail -n 1 | awk '{{print $4}}'")
        libre = sortie.strip()
        if code or not libre.isdigit():
            raise ErreurTablette("Impossible de préparer l'envoi sur la tablette.")
        if int(libre) * 1024 < source.stat().st_size + RESERVE_OCTETS:
            raise ErreurTablette("Plus assez de place sur la tablette pour ce document.")
        for ext, donnees in ((genre, source), ("content", content), ("metadata", metadata)):
            attendu = await asyncio.to_thread(_sha256, donnees)
            fichier = f"{PREPARATION}/{uid}.{ext}"
            code, sortie = await self._commande(f"cat > {fichier} && sha256sum {fichier}", donnees)
            if code or sortie.split(b" ")[0].decode("ascii", "replace") != attendu:
                raise ErreurTablette("Le document est mal arrivé sur la tablette : rien n'a été ajouté. Recommence.")
        code, _ = await self._commande(
            f"cd {PREPARATION} && [ -z \"$(ls -d {DOSSIER}/{uid}* 2>/dev/null)\" ] && "
            f"mv {uid}.{genre} {uid}.content {DOSSIER}/ && sync && mv {uid}.metadata {DOSSIER}/ && sync && "
            f"cd / && rmdir {PREPARATION}")
        if code:
            raise ErreurTablette("La tablette a refusé d'enregistrer le document.")

    async def recharger(self) -> bool:
        """Relance l'application de la tablette, seule façon connue de lui faire voir un document ajouté.
        `reset-failed` d'abord : plusieurs relances rapprochées mettraient sinon le service en échec."""
        try:
            code, _ = await self._commande("systemctl reset-failed xochitl; systemctl restart xochitl")
        except ErreurTablette:
            return False
        return code == 0


def _exiger_uuid(uid: str) -> None:
    if not UUID_TABLETTE.fullmatch(uid):   # jamais autre chose qu'un identifiant dans une commande
        raise ErreurTablette("Identifiant de document invalide")


def _sha256(donnees: bytes | Path) -> str:
    if isinstance(donnees, bytes):
        return hashlib.sha256(donnees).hexdigest()
    with donnees.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
