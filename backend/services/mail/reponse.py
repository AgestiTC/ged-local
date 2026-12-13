"""
Répondre à un mail — plan mails, étapes 16 et 18 (27/11/2026, capture de Thomas)
================================================================================
La fenêtre « Répondre » : l'IA LOCALE rédige (étape 18), la personne relit et corrige, puis :

- **Créer le brouillon** : le mail est déposé (`IMAP APPEND`) dans le dossier Brouillons de la boîte,
  drapeau `\\Draft`, à relire et envoyer depuis le client mail ;
- **Envoyer maintenant** : envoi par le SMTP de la boîte, inscrit au journal d'activité (qui, quand, à
  qui, objet — jamais le corps), copie déposée dans Envoyés quand le fournisseur ne le fait pas seul.

La réponse reste dans la conversation (`In-Reply-To`, `References`), cite le mail d'origine, et porte la
signature de la boîte (décision R-1), sinon le nom de la personne. Rien n'est écrit dans la boîte ni
envoyé sans un de ces deux clics ; jamais par GECO (D-8).
"""
from __future__ import annotations

import asyncio
import imaplib
import re
import smtplib
import time
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formataddr, formatdate, getaddresses, make_msgid, parseaddr

from logger import get_logger
from services.mail.epinglage import ouvrir_smtp

log = get_logger(__name__)

TEXTE_ORIGINE_MAX = 6000      # caractères du mail d'origine montrés à l'IA
CITATION_MAX = 20_000         # caractères du mail d'origine cités sous la réponse
REPONSE_MAX = 20_000
DESTINATAIRES_MAX = 10
TOKENS_REPONSE = 900
CLE_PROMPT = "mail.reponse"
USAGE_MODELE = "rapport"      # l'écriture soignée en français : même modèle que les rapports

_ADRESSE = re.compile(r"^[^@\s<>,;\"]+@[^@\s<>,;\"]+\.[^@\s<>,;\"]+$")
_PREFIXE_RE = re.compile(r"^\s*(re|r[ée]f|tr|fw|fwd)\s*:", re.IGNORECASE)

# Fournisseurs qui rangent eux-mêmes dans « Envoyés » un mail parti par leur SMTP : une copie de plus
# ferait un doublon.
ENVOYES_PAR_LE_FOURNISSEUR = frozenset({"gmail", "microsoft365", "outlook", "yahoo", "icloud"})
NOMS_BROUILLONS = ("[gmail]/drafts", "[gmail]/brouillons", "drafts", "brouillons", "inbox.drafts",
                   "inbox.brouillons", "draft", "brouillon")
NOMS_ENVOYES = ("[gmail]/sent mail", "sent", "sent items", "sent messages", "inbox.sent",
                "envoy&aok-s", "&aok-l&aok-ments envoy&aok-s", "messages envoy&aok-s", "elements envoyes")


class ErreurReponse(Exception):
    """Motif lisible, affiché tel quel dans la fenêtre."""


# ─── Ce qu'on répond (pur) ─────────────────────────────────────────────────────────────

def lire_entetes(brut: bytes) -> dict:
    """Du mail d'origine : à qui répondre, l'objet, l'identifiant et la chaîne de la conversation, le texte."""
    msg = BytesParser(policy=policy.default).parsebytes(brut)
    corps = msg.get_body(preferencelist=("plain", "html"))
    texte = ""
    if corps is not None:
        try:
            texte = corps.get_content()
        except (LookupError, ValueError):
            texte = ""
        if corps.get_content_type() == "text/html":
            texte = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(style|script)\b.*?</\1>", " ", texte))
    return {
        "de": str(msg.get("From") or ""), "reply_to": str(msg.get("Reply-To") or ""),
        "objet": str(msg.get("Subject") or ""), "date": str(msg.get("Date") or ""),
        "message_id": str(msg.get("Message-ID") or "").strip(),
        "references": " ".join(str(msg.get("References") or "").split()),
        "texte": re.sub(r"[ \t]+\n", "\n", texte or "").strip(),
        "a": str(msg.get("To") or ""), "cc": str(msg.get("Cc") or ""),
    }


# ─── Répondre à tous, transférer, pièces jointes (étape 16, 29/11/2026) ────────────────

#: Pièces jointes d'un mail : au plus ce total (les serveurs refusent souvent au-delà de 20 à 25 Mo).
PJ_TOTAL_MAX = 20 * 1024 * 1024
PJ_NOMBRE_MAX = 20
OBJET_MAX = 300
MODES = ("repondre", "tous", "transferer", "nouveau")


def pieces_jointes(brut: bytes) -> list[dict]:
    """Les pièces jointes d'un mail : [{nom, type, contenu}]. Les images insérées dans le texte (sans nom de
    fichier) ne sont pas des pièces jointes. PURE."""
    msg = BytesParser(policy=policy.default).parsebytes(brut)
    pj = []
    for part in msg.iter_attachments():
        nom = part.get_filename()
        if not nom:
            continue
        try:
            contenu = part.get_payload(decode=True) or b""
        except Exception:  # noqa: BLE001 — une pièce illisible est ignorée, le transfert part sans elle
            continue
        pj.append({"nom": nom, "type": part.get_content_type(), "contenu": contenu})
    return pj


def destinataires_tous(entetes: dict, moi: str) -> tuple[str, str]:
    """« Répondre à tous » : (À, Cc). À = Reply-To sinon l'expéditeur ; Cc = les autres destinataires du mail
    d'origine (À et Cc), sans moi ni doublon. PURE."""
    a = destinataire(entetes)
    vus = {x.casefold() for x in [moi, *[y.strip() for y in a.split(",")]] if x}
    cc = []
    for _n, adr in getaddresses([entetes.get("a") or "", entetes.get("cc") or ""]):
        adr = adr.strip()
        if adr and adr.casefold() not in vus:
            vus.add(adr.casefold())
            cc.append(adr)
    return a, ", ".join(cc)


def objet_transfert(objet: str | None) -> str:
    o = " ".join((objet or "").split())
    return o if re.match(r"^\s*(tr|fw|fwd)\s*:", o, re.IGNORECASE) else f"Tr: {o}" if o else "Tr:"


def objet_libre(objet: str | None) -> str:
    """L'objet saisi : une seule ligne, borné. Lève `ErreurReponse` s'il est vide. PURE."""
    o = " ".join((objet or "").split())
    if not o:
        raise ErreurReponse("Indiquez l'objet du mail.")
    return o[:OBJET_MAX]


def bloc_transfert(entetes: dict) -> str:
    """Le mail transféré, sous le texte : ses en-têtes puis son texte, borné. PURE."""
    lignes = ["---------- Message transféré ----------", f"De : {entetes.get('de') or ''}"]
    for libelle, cle in (("Date", "date"), ("Objet", "objet"), ("À", "a"), ("Cc", "cc")):
        if entetes.get(cle):
            lignes.append(f"{libelle} : {entetes[cle]}")
    return "\n".join(lignes) + "\n\n" + (entetes.get("texte") or "")[:CITATION_MAX]


def verifier_pieces(pieces: list[dict]) -> None:
    """Nombre et poids total des pièces jointes. Lève `ErreurReponse` avec le motif. PURE."""
    if len(pieces) > PJ_NOMBRE_MAX:
        raise ErreurReponse(f"Au plus {PJ_NOMBRE_MAX} pièces jointes.")
    total = sum(len(p["contenu"]) for p in pieces)
    if total > PJ_TOTAL_MAX:
        raise ErreurReponse(f"Pièces jointes trop lourdes : {total / 1024 / 1024:.1f} Mo, "
                            f"au plus {PJ_TOTAL_MAX // 1024 // 1024} Mo.")


def destinataire(entetes: dict) -> str:
    """Répondre à : `Reply-To` s'il est là, sinon l'expéditeur."""
    adresses = [a for _n, a in getaddresses([entetes.get("reply_to") or ""]) if a]
    if adresses:
        return ", ".join(adresses)
    return parseaddr(entetes.get("de") or "")[1]


def objet_reponse(objet: str | None) -> str:
    o = " ".join((objet or "").split())
    return o if _PREFIXE_RE.match(o) else f"Re: {o}" if o else "Re:"


def adresses_valides(texte: str, *, obligatoire: bool = True) -> list[str]:
    """« a@b.fr, Camille <c@d.fr> » → adresses ; lève `ErreurReponse` si une ne tient pas debout.
    `obligatoire=False` (Cc) : un champ vide rend une liste vide."""
    if not obligatoire and not (texte or "").strip():
        return []
    if not texte or "\n" in texte or "\r" in texte:
        raise ErreurReponse("Indiquez à qui écrire.")
    adresses = [a.strip() for _n, a in getaddresses([texte]) if a.strip()]
    if not adresses:
        raise ErreurReponse("Indiquez à qui écrire.")
    if len(adresses) > DESTINATAIRES_MAX:
        raise ErreurReponse(f"Au plus {DESTINATAIRES_MAX} destinataires.")
    fausses = [a for a in adresses if not _ADRESSE.match(a)]
    if fausses:
        raise ErreurReponse(f"Adresse invalide : {fausses[0]}")
    return adresses


def citation(entetes: dict) -> str:
    """Le mail d'origine, cité sous la réponse (« > »), borné."""
    texte = (entetes.get("texte") or "")[:CITATION_MAX]
    if not texte:
        return ""
    qui = entetes.get("de") or "l'expéditeur"
    quand = f"Le {entetes['date']}, " if entetes.get("date") else ""
    return f"{quand}{qui} a écrit :\n" + "\n".join("> " + ligne for ligne in texte.splitlines())


def construire(*, de_nom: str | None, de_adresse: str, a: list[str], objet: str, texte: str,
               signature: str | None, entetes: dict, cc: list[str] | None = None, mode: str = "repondre",
               pieces: list[dict] | None = None) -> EmailMessage:
    """
    Le mail, prêt à déposer ou envoyer. PURE. Les en-têtes refusent tout saut de ligne.
    `mode` : « repondre » / « tous » (le mail d'origine est cité, la conversation suivie), « transferer »
    (le mail d'origine est recopié sous le texte, sans suivre la conversation), « nouveau » (rien d'origine).
    `pieces` : [{nom, type, contenu}] jointes au mail.
    """
    corps = (texte or "").strip()
    if not corps and mode != "transferer":          # un transfert sans mot d'accompagnement reste un transfert
        raise ErreurReponse("Le texte du mail est vide." if mode == "nouveau" else "La réponse est vide.")
    if len(corps) > REPONSE_MAX:
        raise ErreurReponse("Le texte du mail est trop long.")
    if signature and signature.strip():
        corps = (corps + "\n\n" if corps else "") + "-- \n" + signature.strip()
    if mode == "transferer":
        corps += "\n\n" + bloc_transfert(entetes)
    elif mode in ("repondre", "tous"):
        cite = citation(entetes)
        if cite:
            corps += "\n\n" + cite
    pieces = pieces or []
    verifier_pieces(pieces)
    msg = EmailMessage(policy=policy.SMTP)
    msg["From"] = formataddr((de_nom, de_adresse)) if de_nom else de_adresse
    msg["To"] = ", ".join(a)
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg["Subject"] = " ".join(objet.split())
    msg["Date"] = formatdate(localtime=True)
    domaine = de_adresse.rsplit("@", 1)[-1] if "@" in de_adresse else None
    msg["Message-ID"] = make_msgid(domain=domaine)
    origine = entetes.get("message_id") or ""
    if mode in ("repondre", "tous") and origine and "\n" not in origine and "\r" not in origine:
        msg["In-Reply-To"] = origine
        msg["References"] = " ".join(x for x in (entetes.get("references") or "", origine) if x)[:4000]
    msg.set_content(corps)
    for p in pieces:
        principal, _, secondaire = (p.get("type") or "application/octet-stream").partition("/")
        if not secondaire:
            principal, secondaire = "application", "octet-stream"
        nom = " ".join(str(p["nom"]).split())[:200] or "piece-jointe"
        params = None
        if principal == "text":
            # Sans charset, un client qui affiche la pièce texte lit de l'ASCII : « accentuée » devient illisible.
            try:
                p["contenu"].decode("utf-8")
                params = {"charset": "utf-8"}
            except UnicodeDecodeError:
                pass
        msg.add_attachment(p["contenu"], maintype=principal, subtype=secondaire, filename=nom, params=params)
    return msg


# ─── Rédaction par l'IA LOCALE (étape 18) ──────────────────────────────────────────────

def texte_pour_ia(entetes: dict) -> str:
    return (f"De : {entetes.get('de') or '(inconnu)'}\nObjet : {entetes.get('objet') or '(sans objet)'}\n"
            f"Date : {entetes.get('date') or ''}\n\n{(entetes.get('texte') or '(texte illisible)')[:TEXTE_ORIGINE_MAX]}")


def nettoyer_redaction(brut: str, personne: str | None = None) -> str:
    """Le texte de l'IA, sans balises de code ni ligne « Objet : » en tête, ni le nom de la personne en
    dernière ligne — la signature est ajoutée automatiquement (vu le 27/11 : l'IA signe malgré la consigne). PURE."""
    t = (brut or "").strip()
    t = re.sub(r"^```[a-z]*\n?|\n?```$", "", t).strip()
    t = re.sub(r"^(objet|subject)\s*:[^\n]*\n+", "", t, flags=re.IGNORECASE).strip()
    noms = {n.strip().lower() for n in ((personne or ""), (personne or "").split(" ")[0]) if n.strip()}
    lignes = t.split("\n")
    while len(lignes) > 1 and lignes[-1].strip().strip(".,").lower() in noms:
        lignes.pop()
        while len(lignes) > 1 and not lignes[-1].strip():
            lignes.pop()
    return "\n".join(lignes).strip()[:REPONSE_MAX]


async def _appel_ollama(prompt: str, modele: str) -> str:
    from services import prompts
    from services.ollama_service import OllamaService
    with prompts.usage_pour(CLE_PROMPT):
        return await OllamaService().generate(prompt, model=modele, num_predict=TOKENS_REPONSE)


async def rediger(entetes: dict, *, personne: str, consigne: str | None, appel=None) -> dict:
    """Le texte de réponse proposé par l'IA LOCALE. Jamais GECO : un tel modèle est refusé."""
    from services import prompts, runtime_config
    from services.ollama_service import est_geco

    modele = runtime_config.model_for(USAGE_MODELE)
    if est_geco(modele):
        raise ErreurReponse("L'usage « rapport » désigne un modèle GECO : un mail ne part jamais vers GECO. "
                            "Choisissez un modèle local pour cet usage, ou écrivez la réponse vous-même.")
    prompt = prompts.rendre_cadre(CLE_PROMPT, personne=personne or "la personne",
                                  mail=prompts.encadrer_donnee(texte_pour_ia(entetes), "mail"),
                            consigne=(consigne or "").strip()[:1000] or "(aucune : réponds simplement et poliment)")
    try:
        texte = nettoyer_redaction(await (appel or _appel_ollama)(prompt, modele), personne)
    except Exception as e:  # noqa: BLE001 — l'IA muette ne bloque pas : on écrit soi-même
        log.warning("Réponse : IA sans réponse", erreur=str(e) or type(e).__name__)
        raise ErreurReponse("L'IA locale n'a pas répondu : réessayez, ou écrivez la réponse vous-même.") from e
    if not texte:
        raise ErreurReponse("L'IA locale n'a rien proposé : précisez la consigne, ou écrivez la réponse vous-même.")
    return {"texte": texte, "modele": modele, "version_prompt": prompts.version_servie(CLE_PROMPT)}


# ─── Brouillons et Envoyés : trouver le dossier (pur) ──────────────────────────────────

def trouver_dossier(lignes: list, drapeau: bytes, noms_connus: tuple[str, ...]) -> str | None:
    """Réponse de `LIST "" "*"` → le dossier marqué `drapeau` (RFC 6154), sinon un nom connu, sinon None."""
    from services.mail.releve import _LISTE, _nom_liste
    par_nom: dict[str, str] = {}
    for ligne in lignes or []:
        if not isinstance(ligne, (bytes, bytearray)):
            continue
        m = _LISTE.match(bytes(ligne).strip())
        if not m:
            continue
        nom = _nom_liste(m.group("nom"))
        if drapeau in m.group("drapeaux").lower():
            return nom
        par_nom.setdefault(nom.lower(), nom)
    for connu in noms_connus:
        if connu in par_nom:
            return par_nom[connu]
    return None


# ─── Écrire dans la boîte, envoyer (I/O) ───────────────────────────────────────────────

def _deposer_sync(imap: tuple, verifier: bool, identifiant: str, secret: str, msg_bytes: bytes,
                  drapeau: bytes, noms: tuple[str, ...], drapeaux_message: str) -> str:
    from services.mail.releve import _connecter, _quoter
    m = _connecter(*imap, verifier, identifiant, secret)
    try:
        _t, lignes = m.list('""', "*")
        dossier = trouver_dossier(lignes or [], drapeau, noms)
        if dossier is None and drapeau == b"\\drafts":
            # Boîte sans dossier Brouillons (serveur minimal) : on le crée, au même clic que le dépôt.
            typ, _r = m.create("Drafts")
            dossier = "Drafts" if typ == "OK" else None
        if dossier is None:
            quoi = "Brouillons" if drapeau == b"\\drafts" else "Envoyés"
            raise ErreurReponse(f"Dossier « {quoi} » introuvable dans la boîte.")
        typ, rep = m.append(_quoter(dossier), drapeaux_message, imaplib.Time2Internaldate(time.time()), msg_bytes)
        if typ != "OK":
            raise ErreurReponse(f"Le serveur a refusé le dépôt dans « {dossier} » : {rep!r}"[:300])
        return dossier
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


def _envoyer_sync(smtp: tuple, verifier: bool, identifiant: str, secret: str, msg: EmailMessage,
                  expediteur: str) -> None:
    from services.mail import connexion
    hote, port, chiffrement = smtp
    ctx = connexion._contexte(verifier)
    # garde anti-SSRF (liste blanche : reseau_hotes_autorises) + connexion à l'IP validée (anti-rebinding)
    s = ouvrir_smtp(hote, port, chiffrement, ctx, connexion.DELAI_S)
    try:
        if secret.startswith("oauth:"):
            import base64
            s.ehlo()
            code, rep = s.docmd("AUTH", "XOAUTH2 " + base64.b64encode(connexion._sasl(identifiant, secret).encode()).decode())
            if code != 235:
                raise smtplib.SMTPAuthenticationError(code, rep)
        else:
            s.login(identifiant, secret)
        s.send_message(msg, from_addr=expediteur)
    finally:
        try:
            s.quit()
        except Exception:  # noqa: BLE001
            pass


async def deposer_brouillon(db, compte, msg: EmailMessage) -> str:
    """Le mail dans Brouillons (drapeau `\\Draft`) — UNE écriture dans la boîte, sur un clic. Rend le dossier."""
    from services.mail import connexion
    from services.mail.releve import secret_de
    secret = await secret_de(db, compte)
    try:
        return await asyncio.to_thread(
            _deposer_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement), compte.imap_verifier_tls,
            compte.identifiant, secret, bytes(msg), b"\\drafts", NOMS_BROUILLONS, "(\\Draft \\Seen)")
    except ErreurReponse:
        raise
    except Exception as e:  # noqa: BLE001
        raise ErreurReponse(connexion.traduire(e, "IMAP")) from e


async def envoyer_seul(db, compte, msg: EmailMessage) -> str:
    """Envoi par le SMTP de la boîte, SANS copie dans Envoyés (un lien de connexion n'a pas à y rester).
    Rend le secret de la boîte, pour qui veut ensuite y déposer une copie."""
    from services.mail import connexion
    from services.mail.releve import secret_de
    if not compte.smtp_hote:
        raise ErreurReponse("Cette boîte n'a pas de serveur d'envoi (SMTP) : créez un brouillon, ou réglez "
                            "l'envoi dans Mes mails › Mes boîtes.")
    secret = await secret_de(db, compte)
    smtp = (compte.smtp_hote, compte.smtp_port or 587, compte.smtp_chiffrement or "starttls")
    try:
        await asyncio.to_thread(_envoyer_sync, smtp, compte.imap_verifier_tls, compte.identifiant, secret, msg,
                                compte.adresse)
    except Exception as e:  # noqa: BLE001
        raise ErreurReponse(connexion.traduire(e, "SMTP")) from e
    return secret


async def envoyer(db, compte, msg: EmailMessage) -> str | None:
    """Envoi par le SMTP de la boîte, puis copie dans Envoyés si le fournisseur ne la fait pas. Rend le
    dossier de la copie (ou None). Un échec de la copie n'annule pas l'envoi : il est seulement signalé."""
    secret = await envoyer_seul(db, compte, msg)
    if compte.fournisseur in ENVOYES_PAR_LE_FOURNISSEUR:
        return None
    try:
        return await asyncio.to_thread(
            _deposer_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement), compte.imap_verifier_tls,
            compte.identifiant, secret, bytes(msg), b"\\sent", NOMS_ENVOYES, "(\\Seen)")
    except Exception as e:  # noqa: BLE001 — le mail est parti ; seule la copie manque
        log.warning("Réponse envoyée, copie dans Envoyés impossible", compte=str(compte.id),
                    erreur=str(e) or type(e).__name__)
        return None
