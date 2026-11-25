"""
Relève des boîtes mail — en-têtes de la boîte de réception (étape 14, 25/11/2026)
================================================================================
Le worker relève chaque boîte toutes les `mail_releve_minutes` (5 par défaut ; 0 = seulement le
bouton « Relever maintenant »). Ce qui est rapatrié : les EN-TÊTES des mails des `fenetre_jours`
derniers jours (expéditeur, destinataires, objet, date, lu, taille, pièce jointe probable) — jamais
le corps ni les pièces jointes (chargés à la demande, étape 15). La boîte est ouverte en LECTURE
SEULE (`EXAMINE`) : la relève ne marque rien comme lu.

Incrémentale : seuls les UID au-delà du dernier relevé sont lus ; un changement d'UIDVALIDITY
(dossier recréé côté serveur) reconstruit le cache du dossier. L'état « lu » des mails déjà connus
est rafraîchi à chaque passage ; un mail sorti de la fenêtre quitte le cache.
`analyser_entetes` et `analyser_fetch` sont PURES (testées sans serveur).
"""
from __future__ import annotations

import asyncio
import imaplib
import re
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from email.parser import BytesHeaderParser
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

from sqlalchemy import delete, select, text, update

from database import AsyncSessionLocal
from logger import get_logger
from services import crypto
from services.mail import connexion
from services.mail import oauth_microsoft as msoauth
from services.mail import structure

log = get_logger(__name__)

PREMIERE_RELEVE_MAX = 2000      # une première relève ne rapatrie pas plus (les plus récents)
LOT = 100
CHAMPS = ("FROM TO CC SUBJECT DATE MESSAGE-ID CONTENT-TYPE "
          # Tri (plan mails-tri-pj, M1) : abonnements, indésirables, réponses automatiques.
          "LIST-UNSUBSCRIBE LIST-UNSUBSCRIBE-POST LIST-ID PRECEDENCE AUTO-SUBMITTED REPLY-TO "
          "X-SPAM-FLAG X-SPAM-STATUS AUTHENTICATION-RESULTS")
# Gardés tels quels (décodés, bornés) dans `mail_messages.entetes_tri`, clé en minuscules.
ENTETES_TRI = ("list-unsubscribe", "list-unsubscribe-post", "list-id", "precedence", "auto-submitted",
               "reply-to", "x-spam-flag", "x-spam-status", "authentication-results")
ENTETE_TRI_MAX = 1000
_MOIS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _texte(valeur: str | None) -> str | None:
    if not valeur:
        return None
    try:
        return str(make_header(decode_header(valeur))).strip() or None
    except (UnicodeDecodeError, LookupError, ValueError):
        return valeur.strip() or None


def analyser_entetes(brut: bytes) -> dict:
    """Les champs utiles d'un bloc d'en-têtes RFC 5322 (encodages MIME décodés, date en UTC)."""
    h = BytesHeaderParser().parsebytes(brut)
    nom, adresse = parseaddr(_texte(h.get("From")) or "")
    dests = [a for _n, a in getaddresses([_texte(h.get("To")) or "", _texte(h.get("Cc")) or ""]) if a]
    try:
        date = parsedate_to_datetime(h.get("Date")) if h.get("Date") else None
        if date is not None and date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        date = date.astimezone(timezone.utc) if date else None
    except (TypeError, ValueError):
        date = None
    type_contenu = (h.get("Content-Type") or "").lower()
    tri = {}
    for cle in ENTETES_TRI:
        v = _texte(h.get(cle))
        if v:
            tri[cle] = " ".join(v.split())[:ENTETE_TRI_MAX]
    return {"expediteur": adresse.lower() or None, "expediteur_nom": nom or None,
            "destinataires": ", ".join(dests) or None, "objet": _texte(h.get("Subject")),
            "date": date, "message_id": (h.get("Message-ID") or "").strip() or None,
            "a_pj": type_contenu.startswith("multipart/mixed"), "entetes_tri": tri or None}


_UID = re.compile(rb"UID (\d+)")
_TAILLE = re.compile(rb"RFC822\.SIZE (\d+)")
_DRAPEAUX = re.compile(rb"FLAGS \(([^)]*)\)")


def analyser_fetch(reponse: list) -> list[dict]:
    """Les éléments d'une réponse `UID FETCH` d'imaplib : [{uid, lu, taille, entetes(bytes|None)}].
    Les réponses FLAGS seules (sans corps) arrivent en `bytes`, pas en tuple : gérées aussi."""
    resultat = []
    for element in reponse or []:
        if isinstance(element, tuple) and len(element) >= 2:
            tete, corps = element[0], element[1]
        elif isinstance(element, (bytes, bytearray)):
            tete, corps = element, None
        else:
            continue
        m = _UID.search(tete)
        if not m:
            continue
        drapeaux = _DRAPEAUX.search(tete)
        taille = _TAILLE.search(tete)
        resultat.append({"uid": int(m.group(1)), "lu": bool(drapeaux and b"\\Seen" in drapeaux.group(1)),
                         "taille": int(taille.group(1)) if taille else None,
                         "entetes": corps if isinstance(corps, (bytes, bytearray)) else None})
    return resultat


def _date_imap(d: datetime) -> str:
    return f"{d.day:02d}-{_MOIS[d.month - 1]}-{d.year}"


def _connecter(hote, port, chiffrement, verifier, identifiant, secret):
    ctx = connexion._contexte(verifier)
    if chiffrement == "ssl":
        m = imaplib.IMAP4_SSL(hote, port, ssl_context=ctx, timeout=connexion.DELAI_S)
    else:
        m = imaplib.IMAP4(hote, port, timeout=connexion.DELAI_S)
        m.starttls(ssl_context=ctx)
    if secret.startswith("oauth:"):
        m.authenticate("XOAUTH2", lambda _defi: connexion._sasl(identifiant, secret).encode())
    else:
        m.login(identifiant, secret)
    return m


def _releve_sync(imap: tuple, verifier: bool, identifiant: str, secret: str, fenetre_jours: int,
                 uidvalidity_connue: int | None, dernier_uid: int | None, maintenant: datetime) -> dict:
    """Le travail IMAP (thread) : UIDVALIDITY, nouveaux en-têtes, état « lu » de la fenêtre."""
    m = _connecter(*imap, verifier, identifiant, secret)
    try:
        typ, _ = m.select("INBOX", readonly=True)
        if typ != "OK":
            raise connexion.ErreurConnexion("IMAP : boîte de réception introuvable.")
        uidvalidity = int((m.response("UIDVALIDITY")[1] or [b"0"])[0] or 0)
        depuis = maintenant - timedelta(days=fenetre_jours)
        _t, donnees = m.uid("SEARCH", None, "SINCE", _date_imap(depuis))
        fenetre = sorted(int(x) for x in ((donnees or [b""])[0] or b"").split())
        reconstruire = uidvalidity_connue is not None and uidvalidity != uidvalidity_connue
        seuil = 0 if (reconstruire or uidvalidity_connue is None) else (dernier_uid or 0)
        nouveaux_uids = [u for u in fenetre if u > seuil][-PREMIERE_RELEVE_MAX:]
        nouveaux = []
        for i in range(0, len(nouveaux_uids), LOT):
            lot = ",".join(str(u) for u in nouveaux_uids[i:i + LOT])
            _t, rep = m.uid("FETCH", lot, f"(UID FLAGS RFC822.SIZE BODY.PEEK[HEADER.FIELDS ({CHAMPS})])")
            lus_lot = analyser_fetch(rep)
            # Structure des parties (vraies pièces jointes), dans une requête À PART : selon le serveur,
            # BODYSTRUCTURE viendrait avant ou après le bloc d'en-têtes, et l'association au bon mail
            # deviendrait fragile. BODYSTRUCTURE ne lit aucun corps : rien n'est marqué lu.
            try:
                _t, rep_s = m.uid("FETCH", lot, "(UID BODYSTRUCTURE)")
                structures = structure.structures_par_uid(rep_s)
            except Exception as e:  # noqa: BLE001 — la structure est un plus, jamais un échec de relève
                log.info("Structure des mails non relevée", erreur=str(e) or type(e).__name__)
                structures = {}
            for e in lus_lot:
                e["structure"] = structures.get(e["uid"])
            nouveaux.extend(lus_lot)
        lus = {}
        anciens = [u for u in fenetre if u <= seuil]
        for i in range(0, len(anciens), 500):
            _t, rep = m.uid("FETCH", ",".join(str(u) for u in anciens[i:i + 500]), "(UID FLAGS)")
            lus.update({e["uid"]: e["lu"] for e in analyser_fetch(rep)})
        return {"uidvalidity": uidvalidity, "reconstruire": reconstruire, "nouveaux": nouveaux,
                "lus": lus, "fenetre": fenetre}
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


async def secret_de(db, c) -> str:
    """Le secret IMAP de la boîte : mot de passe déchiffré, ou jeton d'accès Microsoft frais
    (« oauth:<jeton> ») — le jeton de rafraîchissement renouvelé est réenregistré."""
    if c.auth == "oauth_microsoft":
        jetons = await msoauth.rafraichir(msoauth.reglages(), crypto.decrypt(c.oauth_refresh_chiffre or ""))
        c.oauth_refresh_chiffre = crypto.encrypt(jetons["refresh_token"])
        await db.commit()
        return "oauth:" + jetons["access_token"]
    return crypto.decrypt(c.secret_chiffre or "") or ""


async def relever(compte_id) -> dict:
    """Relève une boîte et met le cache à jour. Lève `ErreurConnexion` / `ErreurOAuth` (motif lisible)."""
    from models.mail import MailCompte, MailMessage
    async with AsyncSessionLocal() as db:
        c = await db.get(MailCompte, compte_id)
        if c is None:
            return {"ignore": True}
        secret = await secret_de(db, c)
        maintenant = datetime.now(timezone.utc)
        try:
            r = await asyncio.to_thread(_releve_sync, (c.imap_hote, c.imap_port, c.imap_chiffrement),
                                        c.imap_verifier_tls, c.identifiant, secret, c.fenetre_jours,
                                        c.uidvalidity, c.dernier_uid, maintenant)
        except connexion.ErreurConnexion:
            raise
        except Exception as e:  # noqa: BLE001 — tout échec IMAP devient un motif lisible
            raise connexion.ErreurConnexion(connexion.traduire(e, "IMAP")) from e

        if r["reconstruire"]:
            await db.execute(delete(MailMessage).where(MailMessage.compte_id == c.id, MailMessage.dossier == "INBOX"))
        nouveaux_uids = {e["uid"] for e in r["nouveaux"]}
        for e in r["nouveaux"]:
            champs = analyser_entetes(e["entetes"] or b"")
            pieces = structure.pieces_jointes(e.get("structure"))
            if pieces is not None:      # structure lue : elle fait foi (images intégrées et signatures écartées)
                champs["a_pj"] = bool(pieces)
            db.add(MailMessage(compte_id=c.id, dossier="INBOX", uidvalidity=r["uidvalidity"], uid=e["uid"],
                               lu=e["lu"], taille=e["taille"], pieces=pieces, **champs))
        for uid, lu in r["lus"].items():
            await db.execute(update(MailMessage).where(
                MailMessage.compte_id == c.id, MailMessage.uidvalidity == r["uidvalidity"], MailMessage.uid == uid,
            ).values(lu=lu))
        # Sorti de la fenêtre (ou supprimé côté serveur) : quitte le cache.
        fenetre = set(r["fenetre"])
        connus = (await db.execute(select(MailMessage.id, MailMessage.uid).where(
            MailMessage.compte_id == c.id, MailMessage.uidvalidity == r["uidvalidity"]))).all()
        retires = [i for i, uid in connus if uid not in fenetre and uid not in nouveaux_uids]
        if retires:
            await db.execute(delete(MailMessage).where(MailMessage.id.in_(retires)))
        base = 0 if r["reconstruire"] else (c.dernier_uid or 0)
        c.uidvalidity = r["uidvalidity"]
        c.dernier_uid = max([base, *nouveaux_uids])
        c.derniere_releve, c.erreur = maintenant, None
        await db.commit()
        stats = {"nouveaux": len(r["nouveaux"]), "fenetre": len(r["fenetre"]), "retires": len(retires)}
        log.info("Boîte relevée", compte=str(c.id), **stats)
        return stats


# ─── Tâche durable + planificateur (worker) ───────────────────────────────────────────

from services.job_worker import JobContext, register  # noqa: E402

_RELEVE_LOCK = 724100519   # verrou d'avis : un seul processus planifie


@register("mail_releve")
async def handler_mail_releve(ctx: JobContext) -> dict:
    import uuid
    from models.mail import MailCompte
    cid = uuid.UUID(ctx.parametres["compte_id"])
    try:
        return await relever(cid)
    except (connexion.ErreurConnexion, msoauth.ErreurOAuth) as e:
        async with AsyncSessionLocal() as db:
            c = await db.get(MailCompte, cid)
            if c is not None:
                c.erreur = str(e)
                c.derniere_releve = datetime.now(timezone.utc)
                await db.commit()
        raise


async def planifier() -> int:
    """Enfile une relève pour chaque boîte dont l'intervalle est écoulé (jamais deux à la fois)."""
    from models.mail import MailCompte
    from services import job_worker, runtime_config
    try:
        minutes = int(float(runtime_config.effective("mail_releve_minutes") or 0))
    except (TypeError, ValueError):
        minutes = 0
    if minutes <= 0:
        return 0
    n = 0
    maintenant = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        if not (await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _RELEVE_LOCK})).scalar():
            return 0
        for c in (await db.execute(select(MailCompte))).scalars().all():
            if c.derniere_releve and c.derniere_releve > maintenant - timedelta(minutes=minutes):
                continue
            deja = (await db.execute(text(
                "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'mail_releve' "
                "AND parametres->>'compte_id' = :cid LIMIT 1"), {"cid": str(c.id)})).scalar()
            if deja:
                continue
            await job_worker.enqueue(db, "mail_releve", {"compte_id": str(c.id), "cible": c.libelle})
            n += 1
        await db.commit()
    return n


async def planificateur() -> None:
    """Boucle du worker : une passe par minute ; une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(90)
    while True:
        try:
            await planifier()
        except Exception as e:  # noqa: BLE001
            log.error("Planification de la relève des mails échouée", erreur=str(e))
        await asyncio.sleep(60)
