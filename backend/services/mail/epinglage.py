"""
IMAP / SMTP vers une adresse ÉPINGLÉE (anti-rebinding DNS)
==========================================================
`verifier_hote_sync` résout le nom, vérifie que TOUTES ses adresses sont publiques et rend celle à utiliser.
Ces helpers s'y connectent directement : `imaplib` et `smtplib` ne re-résolvent donc pas le nom (qu'un DNS
hostile pourrait faire pointer vers le LAN la seconde fois). Le NOM reste utilisé pour le TLS : SNI et
vérification du certificat (`server_hostname`).

Hôte en liste blanche ou IP littérale : rien à épingler, on appelle `imaplib.IMAP4*` / `smtplib.SMTP*`
tels quels (ce qui garde ces classes remplaçables par les tests).
"""
from __future__ import annotations

import imaplib
import smtplib
import socket
import ssl

from services.destination_publique import verifier_hote_sync


class _Imap4Epingle(imaplib.IMAP4):
    def __init__(self, host, port, ip, timeout=None):
        self._ip = ip
        super().__init__(host, port, timeout=timeout)

    def _create_socket(self, timeout):
        return socket.create_connection((self._ip, self.port), timeout) if timeout else \
            socket.create_connection((self._ip, self.port))


class _Imap4SslEpingle(_Imap4Epingle):
    def __init__(self, host, port, ip, ssl_context, timeout=None):
        self.ssl_context = ssl_context
        super().__init__(host, port, ip, timeout=timeout)

    def _create_socket(self, timeout):
        sock = super()._create_socket(timeout)
        return self.ssl_context.wrap_socket(sock, server_hostname=self.host)   # SNI + certificat = le NOM


class _SmtpEpingle(smtplib.SMTP):
    def __init__(self, host, port, ip, timeout):
        self._ip = ip
        super().__init__(host, port, timeout=timeout)

    def _get_socket(self, host, port, timeout):
        return super()._get_socket(self._ip, port, timeout)


class _SmtpSslEpingle(smtplib.SMTP_SSL):
    def __init__(self, host, port, ip, context, timeout):
        self._ip = ip
        super().__init__(host, port, context=context, timeout=timeout)

    def _get_socket(self, host, port, timeout):
        # SMTP_SSL enveloppe la socket de SMTP._get_socket avec `server_hostname=self._host` (le nom).
        return super()._get_socket(self._ip, port, timeout)


def ouvrir_imap(hote: str, port: int, chiffrement: str, ctx: ssl.SSLContext, delai: float) -> imaplib.IMAP4:
    """Connexion IMAP (SSL direct ou STARTTLS) après garde ; `DestinationInterdite` si l'hôte est refusé."""
    ip = verifier_hote_sync(hote, int(port))
    if chiffrement == "ssl":
        if ip:
            return _Imap4SslEpingle(hote, port, ip, ctx, timeout=delai)
        return imaplib.IMAP4_SSL(hote, port, ssl_context=ctx, timeout=delai)
    m = _Imap4Epingle(hote, port, ip, timeout=delai) if ip else imaplib.IMAP4(hote, port, timeout=delai)
    m.starttls(ssl_context=ctx)
    return m


def ouvrir_smtp(hote: str, port: int, chiffrement: str, ctx: ssl.SSLContext, delai: float) -> smtplib.SMTP:
    """Connexion SMTP (SSL direct ou STARTTLS) après garde ; `DestinationInterdite` si l'hôte est refusé."""
    ip = verifier_hote_sync(hote, int(port))
    if chiffrement == "ssl":
        if ip:
            return _SmtpSslEpingle(hote, port, ip, ctx, delai)
        return smtplib.SMTP_SSL(hote, port, context=ctx, timeout=delai)
    s = _SmtpEpingle(hote, port, ip, delai) if ip else smtplib.SMTP(hote, port, timeout=delai)
    s.starttls(context=ctx)
    return s
