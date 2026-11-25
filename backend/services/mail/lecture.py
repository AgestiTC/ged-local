"""
Lecture sécurisée d'un mail — plan mails, étape 15 (25/11/2026)
================================================================
Le corps n'est JAMAIS stocké : il est relu à la demande sur la boîte (IMAP), analysé ici, et rendu
au navigateur sous une forme qui ne peut rien exécuter ni rien appeler :

- le HTML est nettoyé (scripts, cadres, formulaires, gestionnaires `on…` retirés) ET enveloppé
  d'une politique de sécurité de contenu `default-src 'none'` : aucune image distante (pas de
  pixel de suivi), aucun script, aucune feuille externe. Le navigateur l'affiche en plus dans une
  `<iframe sandbox>` sans `allow-scripts` — deux barrières indépendantes ;
- les images intégrées (`cid:`) sont remplacées par des `data:` (plafond 2 Mo chacune) ;
- les pièces jointes sont LISTÉES (nom, type, taille), pas téléchargées.

Ouvrir un mail le marque lu sur la boîte (drapeau IMAP `\\Seen`), comme tout client mail : c'est
une action de l'utilisateur. Rien d'autre n'est écrit.
"""
from __future__ import annotations

import asyncio
import base64
import html as _html
import re
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser

from services.mail import connexion

TAILLE_MAX = 25 * 1024 * 1024        # au-delà, on ne rapatrie pas le mail dans le serveur
IMAGE_INTEGREE_MAX = 2 * 1024 * 1024

CSP = ("default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:; "
       "form-action 'none'; base-uri 'none'")

_BALISES_RETIREES = re.compile(
    r"<\s*(script|iframe|frame|frameset|object|embed|applet|form|link|base)\b.*?(?:</\s*\1\s*>|/?>)",
    re.IGNORECASE | re.DOTALL)
_META = re.compile(r"<\s*meta\b[^>]*>", re.IGNORECASE)
_GESTIONNAIRES = re.compile(r"""\s+on[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", re.IGNORECASE)
_JAVASCRIPT = re.compile(r"""(href|src)\s*=\s*(["']?)\s*javascript:[^"'>\s]*\2""", re.IGNORECASE)
_SRC_DISTANT = re.compile(r"""(<img\b[^>]*?\bsrc\s*=\s*)(["'])(https?:|//)[^"']*\2""", re.IGNORECASE)
_CID = re.compile(r"""cid:([^"'\s>)]+)""", re.IGNORECASE)


class ErreurLecture(Exception):
    """Motif lisible, affiché tel quel."""


def nettoyer_html(brut: str, images: dict[str, str] | None = None) -> tuple[str, int]:
    """(HTML sûr et autonome, nombre d'images distantes bloquées)."""
    s = _BALISES_RETIREES.sub("", brut)
    s = _META.sub("", s)
    s = _GESTIONNAIRES.sub("", s)
    s = _JAVASCRIPT.sub(r'\1="#"', s)
    bloquees = len(_SRC_DISTANT.findall(s))
    s = _SRC_DISTANT.sub(r'\1\2\2 data-bloquee="1"', s)
    if images:
        s = _CID.sub(lambda m: images.get(m.group(1).strip("<>"), "about:blank"), s)
    tete = (f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
            '<meta charset="utf-8"><base target="_blank">'
            '<style>body{font-family:system-ui,sans-serif;font-size:14px;margin:8px;word-wrap:break-word}'
            'img{max-width:100%;height:auto}</style>')
    return f"<!DOCTYPE html><html><head>{tete}</head><body>{s}</body></html>", bloquees


def _nom_piece(p: EmailMessage) -> str:
    return p.get_filename() or "(sans nom)"


def analyser_message(brut: bytes) -> dict:
    """Le message complet → ce que l'écran affiche (texte, HTML sûr, pièces jointes)."""
    msg: EmailMessage = BytesParser(policy=policy.default).parsebytes(brut)  # type: ignore[assignment]
    images: dict[str, str] = {}
    pieces: list[dict] = []
    for p in msg.walk():
        if p.is_multipart():
            continue
        cid = (p.get("Content-ID") or "").strip().strip("<>")
        dispo = p.get_content_disposition()
        charge = p.get_payload(decode=True) or b""
        if cid and p.get_content_maintype() == "image" and len(charge) <= IMAGE_INTEGREE_MAX:
            images[cid] = f"data:{p.get_content_type()};base64,{base64.b64encode(charge).decode()}"
            if dispo != "attachment":
                continue
        if dispo == "attachment" or (dispo == "inline" and p.get_filename()):
            pieces.append({"nom": _nom_piece(p), "type": p.get_content_type(), "taille": len(charge)})

    texte = html = None
    corps = msg.get_body(preferencelist=("plain",))
    if corps is not None:
        texte = corps.get_content()
    corps_html = msg.get_body(preferencelist=("html",))
    bloquees = 0
    if corps_html is not None:
        html, bloquees = nettoyer_html(corps_html.get_content(), images)
    elif texte is not None:
        # Texte seul : on l'enveloppe aussi, pour un rendu uniforme et tout aussi isolé.
        html, _ = nettoyer_html(f"<pre style='white-space:pre-wrap;font-family:inherit'>{_html.escape(texte)}</pre>")

    return {
        "de": str(msg.get("From") or ""), "a": str(msg.get("To") or ""), "cc": str(msg.get("Cc") or ""),
        "objet": str(msg.get("Subject") or ""), "date": str(msg.get("Date") or ""),
        "message_id": str(msg.get("Message-ID") or ""),
        "texte": texte, "html": html, "images_bloquees": bloquees, "pieces": pieces,
    }


def _lire_sync(imap: tuple, verifier: bool, identifiant: str, secret: str,
               uidvalidity: int, uid: int, marquer_lu: bool) -> bytes:
    from services.mail.releve import _connecter
    m = _connecter(*imap, verifier, identifiant, secret)
    try:
        typ, _ = m.select("INBOX", readonly=not marquer_lu)
        if typ != "OK":
            raise ErreurLecture("Boîte de réception introuvable.")
        actuelle = int((m.response("UIDVALIDITY")[1] or [b"0"])[0] or 0)
        if actuelle != uidvalidity:
            raise ErreurLecture("La boîte a été réorganisée côté serveur : relevez-la, puis rouvrez le mail.")
        _t, rep = m.uid("FETCH", str(uid), "(BODY.PEEK[])")
        brut = next((e[1] for e in rep or [] if isinstance(e, tuple) and len(e) > 1), None)
        if not brut:
            raise ErreurLecture("Ce mail n'est plus sur le serveur (supprimé ou déplacé).")
        if marquer_lu:
            m.uid("STORE", str(uid), "+FLAGS", "(\\Seen)")
        return bytes(brut)
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


def _marquer_lus_sync(imap: tuple, verifier: bool, identifiant: str, secret: str,
                      uidvalidity: int, uids: list[int]) -> int:
    from services.mail.releve import _connecter
    m = _connecter(*imap, verifier, identifiant, secret)
    try:
        typ, _ = m.select("INBOX")
        if typ != "OK":
            raise ErreurLecture("Boîte de réception introuvable.")
        if int((m.response("UIDVALIDITY")[1] or [b"0"])[0] or 0) != uidvalidity or not uids:
            return 0
        m.uid("STORE", ",".join(str(u) for u in uids), "+FLAGS", "(\\Seen)")
        return len(uids)
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


async def lire(db, compte, message) -> dict:
    """Relit `message` sur la boîte `compte` et le rend affichable. Marque lu (boîte + cache)."""
    from services.mail.releve import secret_de
    if message.taille and message.taille > TAILLE_MAX:
        raise ErreurLecture(f"Mail trop volumineux pour être lu ici ({message.taille // (1024 * 1024)} Mo) : "
                            "ouvrez-le dans votre messagerie.")
    secret = await secret_de(db, compte)
    try:
        brut = await asyncio.to_thread(
            _lire_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement), compte.imap_verifier_tls,
            compte.identifiant, secret, message.uidvalidity, message.uid, not message.lu)
    except (ErreurLecture, connexion.ErreurConnexion):
        raise
    except Exception as e:  # noqa: BLE001
        raise ErreurLecture(connexion.traduire(e, "IMAP")) from e
    message.lu = True
    return analyser_message(brut)


async def marquer_lus(db, compte, messages: list) -> int:
    """« Marquer la liste lue » pour une boîte : un seul STORE par UIDVALIDITY."""
    from services.mail.releve import secret_de
    a_marquer = [m for m in messages if not m.lu]
    if not a_marquer:
        return 0
    secret = await secret_de(db, compte)
    par_validite: dict[int, list[int]] = {}
    for m in a_marquer:
        par_validite.setdefault(m.uidvalidity, []).append(m.uid)
    n = 0
    try:
        for validite, uids in par_validite.items():
            n += await asyncio.to_thread(
                _marquer_lus_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement),
                compte.imap_verifier_tls, compte.identifiant, secret, validite, uids)
    except (ErreurLecture, connexion.ErreurConnexion):
        raise
    except Exception as e:  # noqa: BLE001
        raise ErreurLecture(connexion.traduire(e, "IMAP")) from e
    for m in a_marquer:
        m.lu = True
    return n
