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
from services.mail.epinglage import ouvrir_imap
from services.mail import connexion
from services.mail import oauth_microsoft as msoauth
from services.mail import dossiers as dossiers_imap
from services.mail import corbeille, indesirables, structure, traitement, tri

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
    # garde anti-SSRF (liste blanche : reseau_hotes_autorises) + connexion à l'IP validée (anti-rebinding)
    m = ouvrir_imap(hote, port, chiffrement, ctx, connexion.DELAI_S)
    if secret.startswith("oauth:"):
        m.authenticate("XOAUTH2", lambda _defi: connexion._sasl(identifiant, secret).encode())
    else:
        m.login(identifiant, secret)
    return m


# Dossier Spam du fournisseur (plan mails-tri-pj, M1b) : relevé en LECTURE, comme la réception.
SPAM = "Spam"                     # nom logique dans `mail_messages.dossier`, quel que soit le serveur
NOMS_SPAM = ("[gmail]/spam", "spam", "junk", "junk e-mail", "junk email", "courrier ind&aok-sirable",
             "inbox.spam", "inbox.junk", "bulk mail", "indesirables", "courrier indesirable")
_LISTE = re.compile(rb'^\((?P<drapeaux>[^)]*)\)\s+(?:"(?:[^"\\]|\\.)*"|NIL)\s+(?P<nom>.+)$', re.I)


_nom_liste = dossiers_imap._nom_liste   # une seule lecture des noms de LIST (étape 1 des dossiers)


def trouver_spam(lignes: list) -> str | None:
    """
    Réponse de `LIST "" "*"` → le dossier des indésirables : celui marqué `\\Junk` (RFC 6154, Gmail,
    Outlook, Dovecot), sinon un nom connu. None s'il n'y en a pas. PURE.
    """
    par_nom: dict[str, str] = {}
    for ligne in lignes or []:
        if not isinstance(ligne, (bytes, bytearray)):
            continue
        m = _LISTE.match(bytes(ligne).strip())
        if not m:
            continue
        nom = _nom_liste(m.group("nom"))
        if rb"\junk" in m.group("drapeaux").lower():
            return nom
        par_nom.setdefault(nom.lower(), nom)
    for connu in NOMS_SPAM:
        if connu in par_nom:
            return par_nom[connu]
    return None


def _quoter(dossier: str) -> str:
    """Nom de dossier pour SELECT : entre guillemets s'il contient une espace ou un caractère spécial."""
    if re.fullmatch(r"[A-Za-z0-9._/\[\]-]+", dossier):
        return dossier
    return '"' + dossier.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _releve_dossier(m, dossier: str, fenetre_jours: int, uidvalidity_connue: int | None,
                    dernier_uid: int | None, maintenant: datetime) -> dict | None:
    """Un dossier, ouvert en LECTURE SEULE : UIDVALIDITY, nouveaux en-têtes, état « lu » de la fenêtre.
    None si le dossier ne s'ouvre pas."""
    typ, _ = m.select(_quoter(dossier), readonly=True)
    if typ != "OK":
        return None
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


def _releve_sync(imap: tuple, verifier: bool, identifiant: str, secret: str, fenetre_jours: int,
                 uidvalidity_connue: int | None, dernier_uid: int | None, maintenant: datetime,
                 spam: dict | None = None, dossiers: list[dict] | None = None) -> dict:
    """
    Le travail IMAP (thread) : la boîte de réception, puis — si `spam` est donné ({nom, uidvalidity,
    dernier_uid} déjà connus, ou vides) — le dossier Spam du fournisseur, lui aussi en lecture seule.
    Un Spam introuvable ou illisible n'est jamais un échec de relève (`r["spam"]` vaut alors None).
    Étape 1 des dossiers : `LIST "" "*"` est lu à chaque relève (`r["liste"]`, l'arbre du serveur), et les
    dossiers SUIVIS donnés (`dossiers` : {nom, uidvalidity, dernier_uid}) sont relevés à leur tour, en lecture
    seule, chacun pour son compte (`r["dossiers"][nom]`, None si le dossier ne s'ouvre pas).
    """
    m = _connecter(*imap, verifier, identifiant, secret)
    try:
        r = _releve_dossier(m, "INBOX", fenetre_jours, uidvalidity_connue, dernier_uid, maintenant)
        if r is None:
            raise connexion.ErreurConnexion("IMAP : boîte de réception introuvable.")
        lignes: list = []
        if spam is not None or dossiers is not None:
            try:
                lignes = m.list('""', "*")[1] or []
            except Exception as e:  # noqa: BLE001 — sans LIST, l'arbre n'est pas rafraîchi ; la relève continue
                log.info("Liste des dossiers non lue", erreur=str(e) or type(e).__name__)
            r["liste"] = dossiers_imap.analyser_liste(lignes)
        if spam is not None:
            r["spam"], r["spam_nom"] = None, None
            try:
                nom = spam.get("nom") or trouver_spam(lignes)
                if nom:
                    r["spam_nom"] = nom
                    r["spam"] = _releve_dossier(m, nom, fenetre_jours, spam.get("uidvalidity"),
                                                spam.get("dernier_uid"), maintenant)
            except Exception as e:  # noqa: BLE001
                log.info("Dossier Spam non relevé", erreur=str(e) or type(e).__name__)
        r["dossiers"] = {}
        for d in dossiers or []:
            try:
                r["dossiers"][d["nom"]] = _releve_dossier(m, d["nom"], fenetre_jours, d.get("uidvalidity"),
                                                          d.get("dernier_uid"), maintenant)
            except Exception as e:  # noqa: BLE001 — un dossier illisible ne coûte pas la relève
                log.info("Dossier suivi non relevé", dossier=d["nom"], erreur=str(e) or type(e).__name__)
                r["dossiers"][d["nom"]] = None
        return r
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


async def secret_de(db, c) -> str:
    """Voir `_secret_de` ; une clé de chiffrement changée devient une erreur de connexion lisible, par boîte."""
    try:
        return await _secret_de(db, c)
    except crypto.CleChangee as e:
        log.error("Secret de boîte mail illisible (clé changée)", compte=str(c.id), aide=crypto.DETAIL_CLE_CHANGEE)
        raise connexion.ErreurConnexion(crypto.MESSAGE_CLE_CHANGEE) from e


async def _secret_de(db, c) -> str:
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
        spam = {"nom": c.spam_dossier, "uidvalidity": c.spam_uidvalidity, "dernier_uid": c.spam_dernier_uid}
        suivis = await dossiers_imap.a_relever(db, c.id)
        try:
            r = await asyncio.to_thread(_releve_sync, (c.imap_hote, c.imap_port, c.imap_chiffrement),
                                        c.imap_verifier_tls, c.identifiant, secret, c.fenetre_jours,
                                        c.uidvalidity, c.dernier_uid, maintenant, spam, suivis)
        except connexion.ErreurConnexion:
            raise
        except Exception as e:  # noqa: BLE001 — tout échec IMAP devient un motif lisible
            raise connexion.ErreurConnexion(connexion.traduire(e, "IMAP")) from e

        listes = await listes_de(db, c.utilisateur_id)
        stats = await _appliquer(db, MailMessage, c.id, "INBOX", r, c.dernier_uid, listes)
        c.uidvalidity, c.dernier_uid = r["uidvalidity"], stats.pop("dernier_uid")
        # Dossier Spam (M1b) : même traitement, suivi à part ; absent ou illisible = rien n'y change.
        if r.get("spam"):
            s = await _appliquer(db, MailMessage, c.id, SPAM, r["spam"], c.spam_dernier_uid, listes)
            c.spam_dossier, c.spam_uidvalidity = r["spam_nom"], r["spam"]["uidvalidity"]
            c.spam_dernier_uid = s.pop("dernier_uid")
            stats["spam"] = s
        # Dossiers du serveur (étape 1) : l'arbre est rafraîchi, puis chaque dossier SUIVI met son cache à jour,
        # sous son nom serveur — les lots IA et les suites prévues ne regardent que la réception et le Spam.
        stats["dossiers"] = await dossiers_imap.synchroniser(db, c, r.get("liste") or [], r.get("spam_nom") or c.spam_dossier)
        stats["suivis"] = await _appliquer_suivis(db, MailMessage, c, r.get("dossiers") or {}, listes)
        await db.execute(delete(MailMessage).where(MailMessage.compte_id == c.id, MailMessage.dossier.like("%\x1fperdu")))
        stats["traces_purgees"] = await corbeille.purger_traces(db, c.id)     # étape 4 : trace gardée 30 jours
        stats["classes"] = await rattraper_classement(db, MailMessage, c.id)
        stats["indesirables_rejuges"] = await rattraper_indesirables(db, MailMessage, c.id, listes)
        await db.flush()
        # Des mails douteux (indice faible) : l'IA LOCALE tranche en lot de fond (M2).
        stats["douteux_en_file"] = await indesirables.enfiler_si_douteux(db, c.id, c.libelle)
        # Des mails qu'aucune règle ne classe : l'IA LOCALE propose catégorie et statut en lot de fond (M4).
        stats["tri_en_file"] = await tri.enfiler_si_besoin(db, c.id, c.libelle)
        # Les mails déjà triés (par règle, à l'instant) reçoivent leur SUITE PRÉVUE en lot de fond (plan
        # traitement automatique, étape 1) ; rien tant que le mode est éteint.
        stats["suites_en_file"] = await traitement.enfiler_si_besoin(db, c.id, c.libelle)
        # Des pièces jointes utiles : l'IA LOCALE propose où les ranger, en lot de fond (M5). Un échec ici
        # ne coûte pas la relève : les PJ attendront la suivante.
        try:
            from services.mail import pieces
            stats["pj_nouvelles"] = await pieces.inventorier(db, c.id)
            stats["pj_en_file"] = await pieces.enfiler_si_besoin(db, c.id, c.libelle)
        except Exception as e:  # noqa: BLE001
            log.warning("Inventaire des pièces jointes en échec", compte=str(c.id), erreur=str(e) or type(e).__name__)
        c.derniere_releve, c.erreur = maintenant, None
        await db.commit()
        log.info("Boîte relevée", compte=str(c.id), **stats)
        return stats


RATTRAPAGE_MAX = 2000


async def rattraper_classement(db, MailMessage, compte_id) -> int:
    """Les mails pas encore triés reçoivent leur catégorie par règle, et ceux triés PAR RÈGLE sont rejoués
    (les règles s'enrichissent : M4 après M3). Jamais un tri de l'IA ni de l'utilisateur. Borné ; idempotent
    (rien n'est écrit si la règle redonne la même chose ; un mail sans règle reste à l'IA)."""
    from sqlalchemy import and_, or_
    candidats = (await db.execute(select(MailMessage).where(
        MailMessage.compte_id == compte_id,
        or_(and_(MailMessage.categorie.is_(None), MailMessage.categorie_par.is_(None)),
            MailMessage.categorie_par == "regle")).limit(RATTRAPAGE_MAX))).scalars().all()
    return sum(1 for m in candidats if tri.poser(m, m.entetes_tri))


async def listes_de(db, utilisateur_id) -> dict[str, str]:
    """Listes blanche / noire de l'utilisateur : {motif: liste}."""
    from models.mail import MailListeExpediteur
    rows = (await db.execute(select(MailListeExpediteur.motif, MailListeExpediteur.liste).where(
        MailListeExpediteur.utilisateur_id == utilisateur_id))).all()
    return {motif: liste for motif, liste in rows}


async def rattraper_indesirables(db, MailMessage, compte_id, listes: dict[str, str]) -> int:
    """Les mails relevés avant M2 (jamais jugés) reçoivent un verdict, par règle. Borné ; idempotent."""
    candidats = (await db.execute(select(MailMessage).where(
        MailMessage.compte_id == compte_id, MailMessage.indesirable_par.is_(None)).limit(RATTRAPAGE_MAX))).scalars().all()
    return sum(1 for m in candidats if indesirables.poser(m, m.entetes_tri, listes))


async def _appliquer_suivis(db, MailMessage, c, resultats: dict, listes: dict[str, str]) -> int:
    """Les dossiers suivis relevés → leur cache et leur suivi incrémental. Rend le nombre de nouveaux mails."""
    from models.mail import MailDossier
    if not resultats:
        return 0
    rows = (await db.execute(select(MailDossier).where(
        MailDossier.compte_id == c.id, MailDossier.nom.in_(list(resultats))))).scalars().all()
    nouveaux = 0
    for d in rows:
        rd = resultats.get(d.nom)
        if not rd:
            continue
        s = await _appliquer(db, MailMessage, c.id, d.nom, rd, d.dernier_uid, listes)
        d.uidvalidity, d.dernier_uid = rd["uidvalidity"], s["dernier_uid"]
        nouveaux += s["nouveaux"]
    return nouveaux


async def _appliquer(db, MailMessage, compte_id, dossier: str, r: dict, dernier_connu: int | None,
                     listes: dict[str, str] | None = None) -> dict:
    """Le résultat IMAP d'UN dossier → le cache : nouveaux mails, état « lu », mails sortis de la fenêtre.
    Chaque requête est bornée au dossier : la relève de la réception ne touche jamais au Spam."""
    du_dossier = (MailMessage.compte_id == compte_id, MailMessage.dossier == dossier)
    if r["reconstruire"]:
        await db.execute(delete(MailMessage).where(*du_dossier))
    nouveaux_uids = {e["uid"] for e in r["nouveaux"]}
    # Déjà en cache sous cet UID (mail déplacé ici par l'étape 3, ligne suivie grâce à COPYUID) : pas de doublon.
    deja = {uid for (uid,) in (await db.execute(select(MailMessage.uid).where(
        *du_dossier, MailMessage.uidvalidity == r["uidvalidity"], MailMessage.uid.in_(list(nouveaux_uids))))).all()} \
        if nouveaux_uids and not r["reconstruire"] else set()
    for e in r["nouveaux"]:
        if e["uid"] in deja:
            continue
        champs = analyser_entetes(e["entetes"] or b"")
        pieces = structure.pieces_jointes(e.get("structure"))
        if pieces is not None:      # structure lue : elle fait foi (images intégrées et signatures écartées)
            champs["a_pj"] = bool(pieces)
        nouveau = MailMessage(compte_id=compte_id, dossier=dossier, uidvalidity=r["uidvalidity"], uid=e["uid"],
                              lu=e["lu"], taille=e["taille"], pieces=pieces, **champs)
        tri.poser(nouveau, champs.get("entetes_tri"))   # catégorie et statut proposé, par règle (M3, M4)
        indesirables.poser(nouveau, champs.get("entetes_tri"), listes)   # indésirable, sain ou douteux (M2)
        db.add(nouveau)
    for uid, lu in r["lus"].items():
        await db.execute(update(MailMessage).where(
            *du_dossier, MailMessage.uidvalidity == r["uidvalidity"], MailMessage.uid == uid).values(lu=lu))
    # Sorti de la fenêtre (ou supprimé côté serveur) : quitte le cache.
    fenetre = set(r["fenetre"])
    connus = (await db.execute(select(MailMessage.id, MailMessage.uid).where(
        *du_dossier, MailMessage.uidvalidity == r["uidvalidity"]))).all()
    retires = [i for i, uid in connus if uid not in fenetre and uid not in nouveaux_uids]
    if retires:
        await db.execute(delete(MailMessage).where(MailMessage.id.in_(retires)))
    base = 0 if r["reconstruire"] else (dernier_connu or 0)
    return {"nouveaux": len(r["nouveaux"]) - len(deja), "fenetre": len(r["fenetre"]), "retires": len(retires),
            "dernier_uid": max([base, *nouveaux_uids])}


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
