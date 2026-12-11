"""
Sauvegardes chiffrées et phrase de protection (ROADMAP « Sauvegarde », points 1 et 2 — 09/12/2026).
=================================================================================================

UNE phrase secrète, choisie par l'administrateur, protège les sauvegardes :
  - elle **chiffre** les sauvegardes (manuelles ET automatiques) ;
  - elle **autorise la suppression** d'une sauvegarde depuis l'interface.

La phrase n'est JAMAIS stockée. Comment le worker chiffre-t-il alors la nuit, sans personne pour
la saisir ? Par une paire de clés RSA créée avec la phrase :
  - la clé **publique** (en base, en clair) suffit à chiffrer : le worker n'a besoin de rien d'autre ;
  - la clé **privée** est gardée chiffrée PAR la phrase (PKCS#8) : sans la phrase, elle ne sert à rien.

Chaque sauvegarde chiffrée est AUTONOME : son en-tête porte la clé privée (chiffrée par la phrase).
Une base perdue n'emporte donc pas le moyen de relire ses sauvegardes — il suffit du fichier et de
la phrase (`python -m outils.dechiffrer_sauvegarde`).

Format d'un fichier (`MATOSAV1`) :
    MAGIC (8) | u32 taille + clé privée PEM chiffrée | u16 taille + clé AES enveloppée (RSA-OAEP)
    | préfixe de nonce (4) | blocs : drapeau (1) + u32 taille + AES-256-GCM(bloc)
Le drapeau (0 = suite, 1 = fin) est authentifié (données associées) : un fichier TRONQUÉ (pas de
bloc final) ou retouché est refusé, jamais restauré à moitié.
"""
from __future__ import annotations

import os
import struct
from pathlib import Path
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"MATOSAV1"
#: Taille d'un bloc chiffré (1 Mio) : un dump de 4 Go = ~4 000 blocs, mémoire constante.
TAILLE_BLOC = 1024 * 1024
#: Longueur minimale de la phrase : elle protège TOUTES les sauvegardes, hors ligne (pas de
#: limite d'essais possible sur un fichier volé).
PHRASE_MIN = 12
_SUITE, _FIN = b"\x00", b"\x01"
_OAEP = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


class PhraseIncorrecte(Exception):
    """La phrase ne déverrouille pas la clé privée."""


class SauvegardeIllisible(Exception):
    """Fichier tronqué, retouché ou qui n'est pas une sauvegarde chiffrée."""


def valider_phrase(phrase: str) -> None:
    if len(phrase or "") < PHRASE_MIN:
        raise ValueError(f"La phrase doit faire au moins {PHRASE_MIN} caractères.")


def generer_cles(phrase: str) -> tuple[str, str]:
    """(clé publique PEM, clé privée PEM chiffrée par la phrase)."""
    valider_phrase(phrase)
    privee = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    publique = privee.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return publique, _chiffrer_privee(privee, phrase)


def _chiffrer_privee(privee, phrase: str) -> str:
    return privee.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(phrase.encode())).decode()


def _ouvrir_privee(privee_pem: str | bytes, phrase: str):
    donnees = privee_pem.encode() if isinstance(privee_pem, str) else privee_pem
    try:
        return serialization.load_pem_private_key(donnees, password=(phrase or "").encode())
    except (ValueError, TypeError) as exc:
        raise PhraseIncorrecte("Phrase incorrecte.") from exc


def verifier_phrase(privee_pem: str, phrase: str) -> bool:
    try:
        _ouvrir_privee(privee_pem, phrase)
        return True
    except PhraseIncorrecte:
        return False


def changer_phrase(privee_pem: str, ancienne: str, nouvelle: str) -> str:
    """Rechiffre la MÊME clé privée sous une nouvelle phrase : les sauvegardes déjà faites restent
    lisibles… avec l'ANCIENNE phrase (leur en-tête garde l'ancienne enveloppe)."""
    valider_phrase(nouvelle)
    return _chiffrer_privee(_ouvrir_privee(privee_pem, ancienne), nouvelle)


class Chiffreur:
    """Écrit un flux chiffré dans `sortie`, bloc par bloc (mémoire constante)."""

    def __init__(self, publique_pem: str, privee_pem: str, sortie: BinaryIO):
        cle_publique = serialization.load_pem_public_key(publique_pem.encode())
        cle = AESGCM.generate_key(bit_length=256)
        self._aes = AESGCM(cle)
        self._prefixe = os.urandom(4)
        self._compteur = 0
        self._tampon = bytearray()
        self._sortie = sortie
        enveloppe = cle_publique.encrypt(cle, _OAEP)
        privee = privee_pem.encode()
        sortie.write(MAGIC + struct.pack(">I", len(privee)) + privee
                     + struct.pack(">H", len(enveloppe)) + enveloppe + self._prefixe)

    def _bloc(self, clair: bytes, drapeau: bytes) -> None:
        nonce = self._prefixe + struct.pack(">Q", self._compteur)
        self._compteur += 1
        chiffre = self._aes.encrypt(nonce, clair, drapeau)
        self._sortie.write(drapeau + struct.pack(">I", len(chiffre)) + chiffre)

    def ecrire(self, donnees: bytes) -> None:
        self._tampon += donnees
        while len(self._tampon) > TAILLE_BLOC:
            self._bloc(bytes(self._tampon[:TAILLE_BLOC]), _SUITE)
            del self._tampon[:TAILLE_BLOC]

    def terminer(self) -> None:
        """Le bloc FINAL (éventuellement vide) : sans lui, le fichier est réputé tronqué."""
        self._bloc(bytes(self._tampon), _FIN)
        self._tampon.clear()


def _lire(entree: BinaryIO, n: int) -> bytes:
    donnees = entree.read(n)
    if len(donnees) != n:
        raise SauvegardeIllisible("Sauvegarde tronquée.")
    return donnees


def dechiffrer(entree: BinaryIO, sortie: BinaryIO, phrase: str) -> int:
    """Déchiffre `entree` vers `sortie` ; rend le nombre d'octets en clair écrits.
    Lève PhraseIncorrecte ou SauvegardeIllisible (rien n'est garanti dans `sortie` dans ce cas)."""
    if entree.read(len(MAGIC)) != MAGIC:
        raise SauvegardeIllisible("Ce fichier n'est pas une sauvegarde chiffrée de Matothèque.")
    (n_privee,) = struct.unpack(">I", _lire(entree, 4))
    if n_privee > 64 * 1024:
        raise SauvegardeIllisible("En-tête de sauvegarde invalide.")
    privee = _ouvrir_privee(_lire(entree, n_privee), phrase)
    (n_env,) = struct.unpack(">H", _lire(entree, 2))
    try:
        cle = privee.decrypt(_lire(entree, n_env), _OAEP)
    except ValueError as exc:
        raise SauvegardeIllisible("Clé de la sauvegarde illisible (fichier retouché ?).") from exc
    aes = AESGCM(cle)
    prefixe = _lire(entree, 4)
    compteur = total = 0
    while True:
        drapeau = entree.read(1)
        if not drapeau:
            raise SauvegardeIllisible("Sauvegarde tronquée : le bloc final manque.")
        if drapeau not in (_SUITE, _FIN):
            raise SauvegardeIllisible("Sauvegarde retouchée.")
        (n,) = struct.unpack(">I", _lire(entree, 4))
        if n > TAILLE_BLOC + 64:
            raise SauvegardeIllisible("Bloc de sauvegarde invalide.")
        try:
            clair = aes.decrypt(prefixe + struct.pack(">Q", compteur), _lire(entree, n), drapeau)
        except InvalidTag as exc:
            raise SauvegardeIllisible("Sauvegarde retouchée ou corrompue.") from exc
        compteur += 1
        sortie.write(clair)
        total += len(clair)
        if drapeau == _FIN:
            if entree.read(1):
                raise SauvegardeIllisible("Données en trop après le bloc final.")
            return total


def est_chiffree(chemin: Path) -> bool:
    try:
        with open(chemin, "rb") as f:
            return f.read(len(MAGIC)) == MAGIC
    except OSError:
        return False
