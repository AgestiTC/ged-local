"""
Traitement automatique des mails — étape 4 : le BROUILLON DE RÉPONSE préparé par Matothèque seule
(plan mails-traitement-automatique, § 5, décision A3).

Pour une ligne `preparer_reponse` qui est `prevue` en mode `actif` (un mail dont le statut proposé est « à
répondre » : Famille, Prioritaire), `execution.executer_lot` met en file un job GPU (`mail_suite_brouillon`, une
ligne = un job) : la ligne passe `en_cours`. Le job RELIT le mail sur la boîte (lecture seule) et demande à l'IA
LOCALE le texte de réponse — `reponse.rediger`, le MÊME prompt que le bouton « ✨ Rédiger » de la fenêtre, sans
consigne. Le texte est gardé **dans Matothèque** (A3 : `mail_actions.objet_lie`), jamais déposé dans la boîte, jamais
envoyé : ce module n'appelle ni `deposer_brouillon` ni `envoyer`, et n'importe ni IMAP ni SMTP.

Le brouillon s'ouvre dans la fenêtre « Répondre » existante, pré-rempli et modifiable ; la personne relit, puis
« Créer le brouillon » ou « Envoyer maintenant » — ses deux clics habituels. Il est dit **dépassé** quand un mail
plus récent du même expéditeur, sur le même objet (sans « Re : »), est arrivé depuis : la réponse ne porte plus
sur le dernier mot du fil.

Garde-fous — chacun envoie la ligne « à décider » avec son motif, rien n'est préparé : l'IA muette ou GECO, le
mail parti de la boîte ou illisible. Et : un statut posé à la main annule la ligne ; une catégorie sans statut
(Lettres d'info, Information, Supervision) n'a JAMAIS de brouillon, même si une ligne traînait.

Oublier (= annuler la ligne faite) : le texte est retiré ; la ligne garde qui a refusé et quand, et n'est jamais
réécrite. Rien à défaire sur la boîte : rien n'y avait été écrit.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from logger import get_logger

log = get_logger(__name__)

TYPE_JOB = "mail_suite_brouillon"
ACTION = "preparer_reponse"
QUOI = "brouillon"
APERCU_MAX = 140
MOTIF_SANS_REPONSE = "une lettre d'info ou une information n'attend pas de réponse"
MOTIF_ILLISIBLE = "mail illisible"
_PREFIXES = re.compile(r"^\s*(re|r[ée]f|tr|fw|fwd)\s*:\s*", re.IGNORECASE)


def _maintenant() -> datetime:
    return datetime.now(tz=timezone.utc)


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def cle_fil(objet: str | None) -> str:
    """« Re: RE : Réunion  de rentrée » → « réunion de rentrée » : le fil d'une conversation, par son objet. PURE."""
    o = objet or ""
    while True:
        sans = _PREFIXES.sub("", o, count=1)
        if sans == o:
            break
        o = sans
    return " ".join(o.split()).casefold()


def apercu(texte: str | None) -> str:
    """Le début du brouillon, sur une ligne, borné — pour la liste des suites. PURE."""
    t = " ".join((texte or "").split())
    return t if len(t) <= APERCU_MAX else t[:APERCU_MAX - 1].rstrip() + "…"


def resume(a) -> dict | None:
    """Ce que la suite montre sous la ligne : {redige_le, modele, apercu}, seulement quand elle est faite."""
    lie = a.objet_lie or {}
    if a.etat != "faite" or lie.get("quoi") != QUOI or not lie.get("texte"):
        return None
    return {"redige_le": lie.get("redige_le"), "modele": lie.get("modele"), "apercu": apercu(lie["texte"])}


# ─── Mise en file (depuis `execution.executer_lot`) ──────────────────────────────────────────────

async def enfiler(db, a) -> bool:
    """La ligne passe `en_cours`, un job par ligne. Vrai si le job est parti."""
    from services import job_worker
    if a.action != ACTION:
        return False
    job_id = await job_worker.enqueue(db, TYPE_JOB, {"action_id": str(a.id)})
    a.etat, a.objet_lie = "en_cours", {"job_id": job_id}
    return True


# ─── Le job : relire, rédiger, garder ────────────────────────────────────────────────────────────

async def executer(db, a, *, appel=None) -> str:
    """Fait la ligne `en_cours` (voir l'en-tête) ; rend son état final. Les écritures restent dans la session."""
    from models.mail import MailCompte, MailMessage
    from services.mail import reponse, tri
    from services.mail.execution import MOTIF_MAIN
    if a.etat != "en_cours" or a.action != ACTION:
        return a.etat
    m = await db.get(MailMessage, a.mail_id) if a.mail_id else None
    c = await db.get(MailCompte, a.compte_id)
    if m is None or c is None:
        return _a_decider(a, "le mail n'est plus dans Mes mails")
    if m.statut is not None:
        return _annuler(a, MOTIF_MAIN)
    if (m.categorie or "") in tri.SANS_STATUT:
        return _annuler(a, MOTIF_SANS_REPONSE)
    try:
        entetes = await _entetes(db, c, m)
    except Exception as e:  # noqa: BLE001 — boîte injoignable, mail parti : la personne décide
        return _a_decider(a, f"{MOTIF_ILLISIBLE} : {e}")
    personne = await nom_de(db, c.utilisateur_id)
    try:
        r = await reponse.rediger(entetes, personne=personne, consigne=None, appel=appel)
    except reponse.ErreurReponse as e:
        return _a_decider(a, str(e))
    quand = _maintenant()
    a.etat, a.faite_le = "faite", quand
    a.objet_lie = {**(a.objet_lie or {}), "quoi": QUOI, "texte": r["texte"], "modele": r.get("modele"),
                   "version_prompt": r.get("version_prompt"), "au_nom_de": personne, "redige_le": quand.isoformat(),
                   "a": reponse.destinataire(entetes) or m.expediteur,
                   "objet": reponse.objet_reponse(entetes.get("objet") or m.objet)}
    log.info("Suite de mail faite : brouillon de réponse préparé", action=str(a.id), modele=r.get("modele"),
             longueur=len(r["texte"]))
    return a.etat


async def _entetes(db, c, m) -> dict:
    from services.mail import reponse
    from services.mail.originaux import lire_original
    return reponse.lire_entetes(await lire_original(db, c, m))


async def nom_de(db, utilisateur_id) -> str:
    """Au nom de qui l'IA écrit : le nom de la personne, sinon son identifiant (comme la route « Rédiger »)."""
    from models.auth import Utilisateur
    u = await db.get(Utilisateur, utilisateur_id) if utilisateur_id else None
    return ((u.nom or u.identifiant) if u else None) or "la personne"


def _a_decider(a, motif: str) -> str:
    a.etat = "a_decider"
    a.raison = f"{a.raison} — {motif}" if a.raison else motif
    return a.etat


def _annuler(a, motif: str) -> str:
    a.etat, a.annulee_le = "annulee", _maintenant()
    a.raison = f"{a.raison} — {motif}" if a.raison else motif
    return a.etat


# ─── Lecture : le brouillon, et s'il est dépassé ─────────────────────────────────────────────────

async def plus_recent_dans_le_fil(db, m):
    """Le mail le plus récent du MÊME expéditeur sur le MÊME objet (sans « Re : »), reçu après `m` dans la même boîte
    — None s'il n'y en a pas. Les indésirables ne comptent pas."""
    from sqlalchemy import func, select

    from models.mail import MailMessage
    if m is None or not m.expediteur or m.date is None:
        return None
    rows = (await db.execute(select(MailMessage).where(
        MailMessage.compte_id == m.compte_id, MailMessage.id != m.id, MailMessage.date > m.date,
        func.lower(MailMessage.expediteur) == m.expediteur.lower(), MailMessage.indesirable.is_not(True))
        .order_by(MailMessage.date.desc()).limit(50))).scalars().all()
    cle = cle_fil(m.objet)
    for x in rows:
        if cle_fil(x.objet) == cle:
            return x
    return None


async def lire(db, a) -> dict | None:
    """Le brouillon d'une ligne faite, pour la fenêtre « Répondre » : texte, qui, quand, et `depasse`
    ({date, objet} du mail plus récent du fil, sinon None). None si la ligne n'en porte pas (ou plus)."""
    from models.mail import MailMessage
    lie = a.objet_lie or {}
    if a.etat != "faite" or lie.get("quoi") != QUOI or not lie.get("texte"):
        return None
    m = await db.get(MailMessage, a.mail_id) if a.mail_id else None
    recent = await plus_recent_dans_le_fil(db, m)
    return {"texte": lie["texte"], "modele": lie.get("modele"), "au_nom_de": lie.get("au_nom_de"),
            "redige_le": lie.get("redige_le"), "a": lie.get("a"), "objet": lie.get("objet"),
            "mail_id": str(a.mail_id) if a.mail_id else None,
            "depasse": {"date": recent.date.isoformat() if recent.date else None, "objet": recent.objet} if recent else None}


# ─── Oublier : défaire ───────────────────────────────────────────────────────────────────────────

def defaire(a) -> None:
    """Le texte est retiré de la ligne ; rien à défaire sur la boîte (rien n'y avait été écrit)."""
    lie = dict(a.objet_lie or {})
    lie.pop("texte", None)
    a.objet_lie = {**lie, "oublie": True}
    log.info("Suite de mail refusée : brouillon oublié", action=str(a.id))


# ─── Le job ──────────────────────────────────────────────────────────────────────────────────────

from database import AsyncSessionLocal  # noqa: E402
from services.job_worker import JobContext, register  # noqa: E402


@register(TYPE_JOB)
async def handler_mail_suite_brouillon(ctx: JobContext) -> dict:
    from models.mail import MailAction
    async with AsyncSessionLocal() as db:
        try:
            a = await db.get(MailAction, uuid.UUID(ctx.parametres["action_id"]))
        except (KeyError, ValueError):
            a = None
        if a is None:
            return {"ignore": True}
        etat = await executer(db, a)
        await db.commit()
        return {"action_id": str(a.id), "etat": etat, "raison": a.raison}
