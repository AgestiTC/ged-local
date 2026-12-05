"""
Test de connexion IMAP / SMTP d'une boîte (étape 13, 25/11/2026)
===============================================================
« Tester et connecter » : on se connecte, on s'authentifie, on compte les dossiers et les mails de
la boîte de réception (en LECTURE seule), puis on se déconnecte — rien n'est lu ni modifié. Bibliothèque
standard (imaplib, smtplib), dans un thread. Chaque échec devient une phrase en français qui dit QUOI
corriger (mot de passe d'application, certificat, serveur, port).
"""
from __future__ import annotations

import asyncio
import imaplib
import smtplib
import socket
import ssl

from logger import get_logger
from services.destination_publique import DestinationInterdite, verifier_hote

log = get_logger(__name__)

DELAI_S = 20
# Phrase UNIQUE pour un serveur refusé, introuvable, muet ou fermé : ne pas servir de scanneur de ports.
IMPOSSIBLE = "connexion impossible — vérifiez l'adresse du serveur, le port et le mode (SSL ou STARTTLS)."


class ErreurConnexion(Exception):
    """Échec lisible, prêt à afficher."""


def _contexte(verifier: bool) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if not verifier:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def traduire(exc: BaseException, protocole: str, mdp_application: bool = False) -> str:
    """Le motif d'un échec, en français. Fonction PURE."""
    if isinstance(exc, (imaplib.IMAP4.error, smtplib.SMTPAuthenticationError)):
        conseil = (" Ce fournisseur exige un mot de passe d'application (pas votre mot de passe habituel)."
                   if mdp_application else "")
        return f"{protocole} : identifiant ou mot de passe refusé.{conseil}"
    if isinstance(exc, ssl.SSLCertVerificationError):
        return (f"{protocole} : certificat du serveur refusé. Sur un serveur local à certificat auto-signé, "
                "décochez « vérifier le certificat ».")
    if isinstance(exc, ssl.SSLError):
        return f"{protocole} : échec du chiffrement — vérifiez le port et le mode (SSL ou STARTTLS)."
    if isinstance(exc, (DestinationInterdite, OSError, EOFError)):   # gaierror, délai, refus, route… (après SSL)
        return f"{protocole} : {IMPOSSIBLE}"
    return f"{protocole} : {str(exc) or type(exc).__name__}"


def _sasl(identifiant: str, secret: str) -> str:
    """Chaîne XOAUTH2 quand `secret` est un jeton OAuth (préfixe « oauth: »)."""
    return f"user={identifiant}\x01auth=Bearer {secret[6:]}\x01\x01"


def _imap(hote, port, chiffrement, verifier, identifiant, secret) -> dict:
    ctx = _contexte(verifier)
    if chiffrement == "ssl":
        m = imaplib.IMAP4_SSL(hote, port, ssl_context=ctx, timeout=DELAI_S)
    else:
        m = imaplib.IMAP4(hote, port, timeout=DELAI_S)
        m.starttls(ssl_context=ctx)
    try:
        if secret.startswith("oauth:"):
            m.authenticate("XOAUTH2", lambda _defi: _sasl(identifiant, secret).encode())
        else:
            m.login(identifiant, secret)
        _t, dossiers = m.list()
        _t, compte = m.select("INBOX", readonly=True)
        return {"dossiers": len(dossiers or []), "inbox": int(compte[0] or 0) if compte else 0}
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001 — la déconnexion ne doit pas masquer le résultat
            pass


def _smtp(hote, port, chiffrement, verifier, identifiant, secret) -> None:
    ctx = _contexte(verifier)
    if chiffrement == "ssl":
        s = smtplib.SMTP_SSL(hote, port, context=ctx, timeout=DELAI_S)
    else:
        s = smtplib.SMTP(hote, port, timeout=DELAI_S)
        s.starttls(context=ctx)
    try:
        if secret.startswith("oauth:"):
            import base64
            s.ehlo()
            code, rep = s.docmd("AUTH", "XOAUTH2 " + base64.b64encode(_sasl(identifiant, secret).encode()).decode())
            if code != 235:
                raise smtplib.SMTPAuthenticationError(code, rep)
        else:
            s.login(identifiant, secret)
    finally:
        try:
            s.quit()
        except Exception:  # noqa: BLE001
            pass


async def _garde(serveur: tuple) -> None:
    """Refuse un serveur qui mène au réseau local (hors liste blanche `reseau_hotes_autorises`)."""
    try:
        await verifier_hote(serveur[0], int(serveur[1]))
    except DestinationInterdite as e:
        log.warning("Serveur mail refusé par le garde réseau", motif=str(e))
        raise


async def tester(*, imap: tuple, smtp: tuple | None, verifier: bool, identifiant: str, secret: str,
                 mdp_application: bool = False) -> dict:
    """Teste IMAP (obligatoire) puis SMTP (s'il est fourni). Lève `ErreurConnexion` au premier échec."""
    try:
        await _garde(imap)
        resume = await asyncio.to_thread(_imap, *imap, verifier, identifiant, secret)
    except Exception as e:  # noqa: BLE001 — tout échec devient un motif lisible
        raise ErreurConnexion(traduire(e, "IMAP", mdp_application)) from e
    if smtp and smtp[0]:
        try:
            await _garde(smtp)
            await asyncio.to_thread(_smtp, *smtp, verifier, identifiant, secret)
        except Exception as e:  # noqa: BLE001
            raise ErreurConnexion(traduire(e, "SMTP", mdp_application)) from e
        resume["smtp"] = True
    return resume
