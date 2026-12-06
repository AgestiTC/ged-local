"""
Service de chiffrement — Fernet (AES symétrique)
================================================
Chiffre les secrets locaux stockés en base (ex. identifiants SMB des sources).
Convention modèle AgestiTC : secrets JAMAIS en clair, jamais en log.

Clé maître, par ordre de priorité :
  1. `SECRET_KEY_FILE` : chemin d'un fichier (secret Docker, ex. /run/secrets/secret_key) ;
  2. `SECRET_KEY` : variable d'env ;
  3. `storage/.secret.key` (volume hôte), **auto-générée** au 1er boot, en `0600`.
⚠️ Ne JAMAIS changer la clé après mise en prod (les secrets en base deviendraient
illisibles : `decrypt` lève alors `CleChangee`, que `main.py` traduit en HTTP 409).
"""

import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from config import get_settings
from logger import get_logger

log = get_logger(__name__)
settings = get_settings()

class ErreurCrypto(Exception):
    """Base des erreurs de chiffrement (message en français, prêt à afficher)."""


class CleChangee(ErreurCrypto):
    """Un secret chiffré en base ne se déchiffre plus avec la clé maître actuelle."""


# Message renvoyé au CLIENT : neutre (ne révèle ni la source de la clé ni son emplacement).
MESSAGE_CLE_CHANGEE = ("Un secret enregistré ne peut plus être déchiffré : la clé de chiffrement a changé. "
                       "Voir le journal du serveur.")
# Détail pour le JOURNAL seulement (main.py, au moment du 409).
DETAIL_CLE_CHANGEE = ("Clé Fernet changée depuis l'enregistrement du secret. Retrouvez la clé d'origine — fichier "
                      "désigné par SECRET_KEY_FILE, variable SECRET_KEY, ou storage/.secret.key (sauvegarde du "
                      "volume) — ou ressaisissez le secret concerné.")

_PREFIX = "enc::"  # marqueur pour distinguer un secret chiffré d'un texte clair
_KEY_FILE = Path(settings.storage_uploads).parent / ".secret.key"  # storage/.secret.key

_fernet: Fernet | None = None
_cle_maitre: bytes = b""


def _restreindre(chemin: Path) -> None:
    """chmod 0600, au mieux (sans effet utile sous Windows ou sur un montage qui refuse)."""
    try:
        os.chmod(chemin, 0o600)
    except OSError:
        pass


def _ecrire_prive(chemin: Path, contenu: str) -> None:
    """Écrit le fichier directement en 0600 (jamais lisible par d'autres, même un instant)."""
    fd = os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(contenu)
    _restreindre(chemin)


def _cle_configuree() -> str:
    """
    Clé fournie par une source EXPLICITE (`SECRET_KEY_FILE` puis `SECRET_KEY`), ou "" si aucune n'est
    configurée. Une source configurée mais défaillante (fichier absent/illisible/vide, variable vide)
    lève une erreur : on ne génère JAMAIS une clé neuve à sa place (les secrets en base deviendraient
    illisibles).
    """
    chemin = settings.secret_key_file
    if chemin:
        try:
            cle = Path(chemin).read_text(encoding="utf-8").strip()
        except OSError as exc:
            log.error("SECRET_KEY_FILE illisible", fichier=chemin, erreur=str(exc))
            raise RuntimeError("SECRET_KEY_FILE défini mais illisible ou vide : refus de générer une clé neuve") from exc
        if not cle:
            log.error("SECRET_KEY_FILE vide", fichier=chemin)
            raise RuntimeError("SECRET_KEY_FILE défini mais illisible ou vide : refus de générer une clé neuve")
        return cle
    if settings.secret_key is not None:
        cle = settings.secret_key.strip()
        if not cle:
            raise RuntimeError("SECRET_KEY défini mais vide : refus de générer une clé neuve")
        return cle
    return ""


def _get_fernet() -> Fernet:
    """Retourne l'instance Fernet (clé env > fichier persisté > génération)."""
    global _fernet, _cle_maitre
    if _fernet is not None:
        return _fernet

    key = _cle_configuree()
    if not key:
        # Lit la clé persistée, ou en génère une nouvelle (1er boot)
        try:
            if _KEY_FILE.exists():
                key = _KEY_FILE.read_text(encoding="utf-8").strip()
                _restreindre(_KEY_FILE)
            else:
                key = Fernet.generate_key().decode()
                _KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
                _ecrire_prive(_KEY_FILE, key)
                log.info("Clé Fernet générée et persistée", fichier=str(_KEY_FILE))
        except OSError as exc:
            log.error("Impossible de lire/écrire la clé Fernet", erreur=str(exc))
            raise

    _cle_maitre = key.encode() if isinstance(key, str) else key
    _fernet = Fernet(_cle_maitre)
    return _fernet


def cle_derivee(contexte: str) -> bytes:
    """
    Clé de signature HMAC propre à un usage, dérivée de la clé maître (aucun secret de plus à gérer).
    Le `contexte` sépare les usages : une signature faite pour l'un n'est pas valable pour l'autre.
    """
    import hashlib
    import hmac
    _get_fernet()
    return hmac.new(_cle_maitre, b"matotheque-signature:" + contexte.encode(), hashlib.sha256).digest()


def encrypt(plaintext: str) -> str:
    """Chiffre une chaîne. Retourne un token préfixé `enc::`."""
    if plaintext is None:
        return ""
    token = _get_fernet().encrypt(plaintext.encode())
    return _PREFIX + token.decode()


def decrypt(token: str) -> str:
    """
    Déchiffre un token `enc::…`. Si non chiffré (legacy), retourne tel quel.
    Lève `CleChangee` si le token ne se déchiffre pas avec la clé actuelle (clé changée ou token altéré) :
    ne JAMAIS rendre "" à sa place, on se connecterait avec un mot de passe vide.
    """
    if not token:
        return ""
    if not token.startswith(_PREFIX):
        log.warning("Secret lu SANS préfixe de chiffrement (valeur en clair en base ?)")
        return token  # tolérant : valeur en clair (ne devrait pas arriver)
    try:
        return _get_fernet().decrypt(token[len(_PREFIX):].encode()).decode()
    except InvalidToken:
        log.error("Déchiffrement impossible : la clé maître a changé ou le secret est altéré")
        raise CleChangee(MESSAGE_CLE_CHANGEE) from None   # `from None` : le token ne doit pas suivre l'exception


def is_encrypted(value: str) -> bool:
    """Indique si une valeur est déjà chiffrée."""
    return bool(value) and value.startswith(_PREFIX)
