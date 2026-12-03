"""
Pièces jointes d'un mail, lues dans sa STRUCTURE IMAP (plan mails, étape M1, 25/11/2026)
=========================================================================================
`UID FETCH … (UID BODYSTRUCTURE)` décrit les parties d'un mail SANS en télécharger le contenu ni le
marquer lu. On en tire les vraies pièces jointes — nom, type, taille, numéro de partie (pour les
télécharger plus tard, étape M5) — en écartant ce qui n'en est pas : corps texte/HTML, images
intégrées (`cid:`), signatures cryptographiques.

Tout est PUR (testé sans serveur). Une structure illisible rend `None` : la relève garde alors
l'ancienne estimation (`multipart/mixed`), jamais une erreur.
"""
from __future__ import annotations

import re
from email.header import decode_header, make_header
from urllib.parse import unquote

PIECES_MAX = 50
NOM_MAX = 200
# Ce qui n'est jamais une pièce jointe utile, même nommé.
TYPES_ECARTES = frozenset({"application/pgp-signature", "application/pkcs7-signature",
                           "application/x-pkcs7-signature", "application/pgp-keys"})

# Début d'une réponse FETCH : « <numéro de séquence> ( ». Les attributs suivent, dans n'importe quel ordre.
_DEBUT_FETCH = re.compile(rb"(\d+) \(")
_LITTERAL = re.compile(rb"\{(\d+)\}$")


# ─── Lecture de la réponse imaplib ─────────────────────────────────────────────────────

def _quoter(octets: bytes) -> bytes:
    return b'"' + octets.replace(b"\\", b"\\\\").replace(b'"', b'\\"') + b'"'


def aplatir(reponse: list) -> bytes:
    """Réponse imaplib (bytes et tuples « …{n} » + littéral) → un seul flux, littéraux remis entre guillemets."""
    flux = b""
    for element in reponse or []:
        if isinstance(element, tuple) and len(element) >= 2:
            tete, litteral = element[0] or b"", element[1] or b""
            tete = _LITTERAL.sub(b"", tete.rstrip())
            flux += tete + _quoter(litteral)
        elif isinstance(element, (bytes, bytearray)):
            flux += bytes(element)
    return flux


def _jetons(flux: bytes, i: int):
    """Jetons d'une expression IMAP à partir de `i` : '(' ')' chaînes, NIL (None), atomes."""
    n = len(flux)
    while i < n:
        c = flux[i:i + 1]
        if c in (b" ", b"\r", b"\n"):
            i += 1
        elif c in (b"(", b")"):
            yield c, i + 1
            i += 1
        elif c == b'"':
            j, morceaux = i + 1, bytearray()
            while j < n and flux[j:j + 1] != b'"':
                if flux[j:j + 1] == b"\\" and j + 1 < n:
                    j += 1
                morceaux += flux[j:j + 1]
                j += 1
            yield bytes(morceaux).decode("utf-8", "replace"), j + 1
            i = j + 1
        else:
            j = i
            while j < n and flux[j:j + 1] not in (b" ", b"(", b")", b"\r", b"\n"):
                j += 1
            atome = flux[i:j].decode("ascii", "replace")
            yield (None if atome.upper() == "NIL" else atome), j
            i = j


def _lire_liste_et_fin(flux: bytes, debut: int) -> tuple[list | None, int]:
    """L'expression parenthésée qui commence à `debut` → (liste imbriquée, position après la ')' fermante).
    (None, debut) si elle est mal formée ou tronquée."""
    pile: list[list] = []
    for jeton, pos in _jetons(flux, debut):
        if jeton == b"(":
            nouvelle: list = []
            if pile:
                pile[-1].append(nouvelle)
            pile.append(nouvelle)
        elif jeton == b")":
            if not pile:
                return None, debut
            fermee = pile.pop()
            if not pile:
                return fermee, pos
        else:
            if not pile:
                return None, debut
            pile[-1].append(jeton)
    return None, debut


def _lire_liste(flux: bytes, debut: int) -> list | None:
    """L'expression parenthésée qui commence à `debut` → liste imbriquée (None si mal formée)."""
    return _lire_liste_et_fin(flux, debut)[0]


def structures_par_uid(reponse: list) -> dict[int, list]:
    """Réponse de `UID FETCH (UID BODYSTRUCTURE)` → {uid: structure brute (listes imbriquées)}.

    Chaque réponse `n (attribut valeur …)` est lue comme une liste d'attributs : la RFC 3501 n'impose
    AUCUN ordre (Gmail et Dovecot donnent l'UID d'abord, GreenMail après la structure).
    """
    flux = aplatir(reponse)
    resultat: dict[int, list] = {}
    i = 0
    while (m := _DEBUT_FETCH.search(flux, i)) is not None:
        attributs, fin = _lire_liste_et_fin(flux, m.end() - 1)
        if attributs is None:           # réponse tronquée : on cherche la suivante, sans erreur
            i = m.end()
            continue
        i = fin
        valeurs = {attributs[k].upper(): attributs[k + 1] for k in range(0, len(attributs) - 1, 2)
                   if isinstance(attributs[k], str)}
        uid, structure = valeurs.get("UID"), valeurs.get("BODYSTRUCTURE")
        if isinstance(uid, str) and uid.isdigit() and isinstance(structure, list):
            resultat[int(uid)] = structure
    return resultat


# ─── Pièces jointes ────────────────────────────────────────────────────────────────────

def _texte(v) -> str:
    return v if isinstance(v, str) else ""


def _parametres(v) -> dict[str, str]:
    """(\"name\" \"a.pdf\" \"charset\" \"utf-8\") → {'name': 'a.pdf', 'charset': 'utf-8'}."""
    if not isinstance(v, list):
        return {}
    return {_texte(v[i]).lower(): _texte(v[i + 1]) for i in range(0, len(v) - 1, 2)}


def _decoder_nom(p: dict[str, str]) -> str | None:
    """Nom de fichier : RFC 2231 (`filename*=utf-8''…`), puis RFC 2047 (`=?utf-8?…?=`), puis tel quel."""
    for cle in ("filename*", "name*"):
        if p.get(cle):
            v = p[cle]
            charset, _, reste = v.partition("''") if "''" in v else ("utf-8", "", v)
            try:
                return unquote(reste, encoding=charset or "utf-8", errors="replace")
            except LookupError:
                return unquote(reste)
    for cle in ("filename", "name"):
        if p.get(cle):
            try:
                return str(make_header(decode_header(p[cle])))
            except (UnicodeDecodeError, LookupError, ValueError):
                return p[cle]
    return None


def _partie_simple(noeud: list, numero: str) -> dict | None:
    """Une partie non multipart → pièce jointe, ou None si c'est un corps, une image intégrée, une signature."""
    typ = f"{_texte(noeud[0]).lower()}/{_texte(noeud[1]).lower()}" if len(noeud) > 1 else ""
    params = _parametres(noeud[2]) if len(noeud) > 2 else {}
    contenu_id = noeud[3] if len(noeud) > 3 else None
    try:
        taille = int(noeud[6]) if len(noeud) > 6 and noeud[6] is not None else None
    except (TypeError, ValueError):
        taille = None
    # Position de la « disposition » : après les champs propres au type (RFC 3501, 7.4.2).
    if typ.startswith("text/"):
        i_dispo = 9
    elif typ == "message/rfc822":
        i_dispo = 11
    else:
        i_dispo = 8
    dispo = noeud[i_dispo] if len(noeud) > i_dispo and isinstance(noeud[i_dispo], list) else None
    dispo_type = _texte(dispo[0]).lower() if dispo else ""
    dispo_params = _parametres(dispo[1]) if dispo and len(dispo) > 1 else {}
    nom = _decoder_nom(dispo_params) or _decoder_nom(params)

    if typ in TYPES_ECARTES:
        return None
    if dispo_type != "attachment":
        if typ in ("text/plain", "text/html") or not nom:
            return None                     # le corps du mail, ou une partie sans nom
        if typ.startswith("image/") and contenu_id:
            return None                     # image intégrée au HTML (cid:), pas une pièce jointe
    return {"partie": numero, "type": typ or "application/octet-stream",
            "nom": (nom or f"piece-{numero}")[:NOM_MAX], "taille": taille}


def _parcourir(noeud, numero: str, pieces: list[dict]) -> None:
    if not isinstance(noeud, list) or not noeud or len(pieces) >= PIECES_MAX:
        return
    if isinstance(noeud[0], list):          # multipart : (partie)(partie)… "sous-type" …
        k = 0
        for enfant in noeud:
            if not isinstance(enfant, list):
                break                       # le sous-type et les extensions suivent les enfants
            k += 1
            _parcourir(enfant, f"{numero}.{k}" if numero else str(k), pieces)
        return
    piece = _partie_simple(noeud, numero or "1")
    if piece:
        pieces.append(piece)


def pieces_jointes(structure: list | None) -> list[dict] | None:
    """Structure BODYSTRUCTURE → [{partie, type, nom, taille}] (vide = aucune vraie PJ) ; None si illisible."""
    if not isinstance(structure, list) or not structure:
        return None
    pieces: list[dict] = []
    try:
        _parcourir(structure, "", pieces)
    except (IndexError, TypeError, ValueError):
        return None
    return pieces
