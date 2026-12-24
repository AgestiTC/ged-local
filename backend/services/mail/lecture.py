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
_STYLE = re.compile(r"<\s*style\b.*?</\s*style\s*>", re.IGNORECASE | re.DOTALL)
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


def dossier_imap(compte, message) -> str:
    """Nom, sur le serveur, du dossier d'un mail du cache : la réception, le dossier Spam relevé (M1b), ou un
    dossier suivi (plan mails-ecrire-boite, étape 1 : son nom serveur, tel quel)."""
    dossier = getattr(message, "dossier", "INBOX") or "INBOX"
    if dossier == "INBOX":
        return "INBOX"
    if dossier != "Spam":
        return dossier
    if not getattr(compte, "spam_dossier", None):
        raise ErreurLecture("Le dossier Spam de cette boîte n'est plus connu : relevez-la, puis rouvrez le mail.")
    return compte.spam_dossier


def _lire_sync(imap: tuple, verifier: bool, identifiant: str, secret: str,
               uidvalidity: int, uid: int, marquer_lu: bool, dossier: str = "INBOX") -> bytes:
    from services.mail.releve import _connecter, _quoter
    m = _connecter(*imap, verifier, identifiant, secret)
    try:
        typ, _ = m.select(_quoter(dossier), readonly=not marquer_lu)
        if typ != "OK":
            raise ErreurLecture("Boîte de réception introuvable." if dossier == "INBOX"
                                else f"Dossier « {dossier} » introuvable.")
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
    dossier = dossier_imap(compte, message)
    # Le dossier Spam est relevé EN LECTURE (T-5) : l'ouvrir ne le marque pas lu sur la boîte.
    marquer = not message.lu and dossier == "INBOX"
    secret = await secret_de(db, compte)
    try:
        brut = await asyncio.to_thread(
            _lire_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement), compte.imap_verifier_tls,
            compte.identifiant, secret, message.uidvalidity, message.uid, marquer, dossier)
    except (ErreurLecture, connexion.ErreurConnexion):
        raise
    except Exception as e:  # noqa: BLE001
        raise ErreurLecture(connexion.traduire(e, "IMAP")) from e
    if marquer:
        message.lu = True
    return analyser_message(brut)


def _lire_plusieurs_sync(imap: tuple, verifier: bool, identifiant: str, secret: str, dossier: str,
                         uidvalidity: int, uids: list[int]) -> dict[int, bytes]:
    """Plusieurs mails d'un dossier, en LECTURE SEULE (rien n'est marqué lu), une seule connexion."""
    from services.mail.releve import _UID, _connecter, _quoter
    m = _connecter(*imap, verifier, identifiant, secret)
    try:
        typ, _ = m.select(_quoter(dossier), readonly=True)
        if typ != "OK" or int((m.response("UIDVALIDITY")[1] or [b"0"])[0] or 0) != uidvalidity or not uids:
            return {}
        _t, rep = m.uid("FETCH", ",".join(str(u) for u in uids), "(BODY.PEEK[])")
        sortie: dict[int, bytes] = {}
        for e in rep or []:
            if isinstance(e, tuple) and len(e) > 1 and (u := _UID.search(e[0] or b"")):
                sortie[int(u.group(1))] = bytes(e[1])
        return sortie
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


TEXTE_LU_MAX = 2 * 1024 * 1024   # un mail plus gros n'est pas rapatrié pour l'IA : son début ne vaut pas 2 Mo


async def debuts_textes(db, compte, messages: list, longueur: int) -> dict:
    """{id du mail: début du texte lisible} — en lecture seule, borné ; un mail illisible est absent."""
    from services.mail.releve import secret_de
    secret = await secret_de(db, compte)
    groupes: dict[tuple[str, int], list] = {}
    for m in messages:
        if m.taille and m.taille > TEXTE_LU_MAX:
            continue
        try:
            groupes.setdefault((dossier_imap(compte, m), m.uidvalidity), []).append(m)
        except ErreurLecture:
            continue
    sortie: dict = {}
    for (dossier, validite), lot in groupes.items():
        try:
            bruts = await asyncio.to_thread(
                _lire_plusieurs_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement),
                compte.imap_verifier_tls, compte.identifiant, secret, dossier, validite, [m.uid for m in lot])
        except Exception as e:  # noqa: BLE001 — l'IA jugera sur les en-têtes seuls
            raise ErreurLecture(connexion.traduire(e, "IMAP")) from e
        for m in lot:
            if (brut := bruts.get(m.uid)) is None:
                continue
            a = analyser_message(brut)
            texte = a.get("texte") or re.sub(r"<[^>]+>", " ", _STYLE.sub(" ", a.get("html") or ""))
            sortie[m.id] = " ".join(_html.unescape(texte).split())[:longueur]
    return sortie


async def marquer_lus(db, compte, messages: list) -> int:
    """« Marquer la liste lue » pour une boîte : un seul STORE par UIDVALIDITY."""
    from services.mail.releve import secret_de
    # Seulement la réception : le dossier Spam est relevé en lecture (T-5).
    a_marquer = [m for m in messages if not m.lu and getattr(m, "dossier", "INBOX") == "INBOX"]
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
