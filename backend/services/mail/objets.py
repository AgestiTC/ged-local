"""
Traitement automatique des mails — étape 3 : la TÂCHE et le RENDEZ-VOUS créés par Matothèque seule
(plan mails-traitement-automatique, § 5, étape 3).

Pour une ligne `creer_tache` ou `proposer_rdv` qui est `prevue` en mode `actif`, `execution.executer_lot` met en
file un job GPU (`mail_suite_objet`, une ligne = un job) : la ligne passe `en_cours`. Le job RELIT le mail sur la
boîte (lecture seule), demande à l'IA LOCALE ce que le mail annonce (`depuis_mail.proposer`, le même prompt que
les boutons « 📅 Rendez-vous » / « ✓ Tâche ») puis crée l'objet comme la personne l'aurait fait depuis la fenêtre :
sur le serveur CalDAV (téléphone, Synology, Home Assistant) puis dans la copie locale, lié au mail
(`mail_liens`, `propose` vrai : l'écran Agenda / Tâches dit « proposé par Matothèque », et la note de l'objet le
dit aussi sur le téléphone).

Garde-fous — chacun envoie la ligne « à décider » avec son motif, rien n'est créé :
- l'IA muette, GECO, ou qui ne lit pas de date ; une date INCOHÉRENTE (`depuis_mail.jour_incoherent`) ;
- pas d'agenda Matothèque choisi / pas de liste de tâches par défaut ; le serveur DAV qui refuse ;
- le mail déjà parti de la boîte, ou devenu illisible.
Et : un statut posé à la main annule la ligne ; une tâche / un RDV déjà créé À LA MAIN depuis ce mail n'est pas
doublé ; une commande sans date de livraison lue = « rien à suivre » (ligne annulée, pas une alerte).

Refuser (= annuler la ligne faite) : l'objet est supprimé du serveur et de la copie locale, le lien retiré ; la
ligne garde qui a refusé et quand (`decide_par`, `annulee_le`) et n'est jamais réécrite.

Pas de doublon si le mail est relevé deux fois : une ligne par (mail, action, cible), un objet par ligne, un lien
par (personne, quoi, uid).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from logger import get_logger

log = get_logger(__name__)

TYPE_JOB = "mail_suite_objet"
#: action de la suite → « quoi » de depuis_mail / mail_liens
QUOI = {"creer_tache": "tache", "proposer_rdv": "rdv"}
MENTION = "Proposé par Matothèque : à garder, ou à refuser dans Mes mails (suite prévue du mail)."
MOTIF_SANS_DATE = "aucune date lue dans le mail"
MOTIF_LIVRAISON = "aucune date de livraison lue dans le mail : rien à suivre"
MOTIF_DEJA = "déjà créé à la main depuis ce mail"
MOTIF_SANS_AGENDA = "aucun agenda Matothèque choisi (Paramètres › Agendas et contacts)"
MOTIF_SANS_LISTE = "aucune liste de tâches par défaut (Paramètres › Agendas et contacts)"


def _maintenant() -> datetime:
    return datetime.now(tz=timezone.utc)


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def bornes_rdv(p: dict) -> tuple[date, date] | tuple[datetime, datetime]:
    """Début / fin pour l'iCal depuis la proposition (valeurs LOCALES Europe/Paris, comme le formulaire) :
    journée entière = dates (fin EXCLUSIVE) ; sinon instants UTC. PURE ; `p["jour"]` requis."""
    from services.mail.depuis_mail import FUSEAU
    jour = date.fromisoformat(p["jour"])
    jour_fin = date.fromisoformat(p.get("jour_fin") or p["jour"])
    if jour_fin < jour:
        jour_fin = jour
    if p.get("journee") or not p.get("heure"):
        return jour, jour_fin + timedelta(days=1)
    h0 = datetime.combine(jour, datetime.strptime(p["heure"], "%H:%M").time(), tzinfo=FUSEAU)
    heure_fin = p.get("heure_fin") or p["heure"]
    h1 = datetime.combine(jour_fin, datetime.strptime(heure_fin, "%H:%M").time(), tzinfo=FUSEAU)
    if h1 <= h0:
        h1 = h0 + timedelta(hours=1)
    return h0.astimezone(timezone.utc), h1.astimezone(timezone.utc)


def note_de(p: dict, m) -> str:
    """La note de l'objet créé : ce que l'IA a retenu, d'où vient le mail, et que c'est une proposition."""
    from services.mail import depuis_mail
    source = depuis_mail.ligne_source(m.objet, m.expediteur_nom, m.expediteur, m.date)
    return depuis_mail.avec_source(p.get("note"), source) + "\n\n" + MENTION


def date_de(p: dict, quoi: str) -> str | None:
    return p.get("jour") if quoi == "rdv" else p.get("echeance")


# ─── Mise en file (depuis `execution.executer_lot`) ──────────────────────────────────────────────

async def enfiler(db, a) -> bool:
    """La ligne passe `en_cours`, un job par ligne. Vrai si le job est parti."""
    from services import job_worker
    if a.action not in QUOI:
        return False
    job_id = await job_worker.enqueue(db, TYPE_JOB, {"action_id": str(a.id)})
    a.etat, a.objet_lie = "en_cours", {"job_id": job_id}
    return True


# ─── Le job : lire, proposer, créer ──────────────────────────────────────────────────────────────

async def executer(db, a, *, aujourd_hui: date | None = None, appel=None) -> str:
    """Fait la ligne `en_cours` (voir l'en-tête) ; rend son état final. Les écritures restent dans la session."""
    from models.mail import MailCompte, MailMessage
    from services.mail import depuis_mail
    from services.mail.execution import MOTIF_MAIN
    if a.etat != "en_cours" or a.action not in QUOI:
        return a.etat
    quoi = QUOI[a.action]
    m = await db.get(MailMessage, a.mail_id) if a.mail_id else None
    c = await db.get(MailCompte, a.compte_id)
    if m is None or c is None:
        return _a_decider(a, "le mail n'est plus dans Mes mails")
    if m.statut is not None:
        return _annuler(a, MOTIF_MAIN)
    if await _deja_lie(db, c.utilisateur_id, m.id, quoi):
        return _annuler(a, MOTIF_DEJA)
    cible = await destination(db, c.utilisateur_id, quoi)
    if cible is None:
        return _a_decider(a, MOTIF_SANS_AGENDA if quoi == "rdv" else MOTIF_SANS_LISTE)
    try:
        entetes = await _entetes(db, c, m)
    except Exception as e:  # noqa: BLE001 — boîte injoignable, mail parti : la personne décide
        return _a_decider(a, f"mail illisible : {e}")
    r = await depuis_mail.proposer(entetes, quoi, objet=entetes.get("objet") or m.objet, aujourd_hui=aujourd_hui,
                                   appel=appel)
    p = r["proposition"]
    if not r["ia"] or r["motif"]:
        return _a_decider(a, r["motif"] or "l'IA n'a rien proposé")
    if not date_de(p, quoi):
        return _annuler(a, MOTIF_LIVRAISON) if (a.categorie or "") == "commandes" else _a_decider(a, MOTIF_SANS_DATE)
    try:
        objet = await creer(db, cible, quoi, p, m)
    except Exception as e:  # noqa: BLE001 — serveur DAV en panne ou qui refuse : rien n'est créé
        log.warning("Suite de mail : création refusée par le serveur", action=str(a.id), erreur=str(e) or type(e).__name__)
        return _a_decider(a, f"serveur d'agenda : {e}")
    depuis_mail.lier(db, c.utilisateur_id, m, quoi, objet.uid, propose=True)
    await db.flush()                      # l'identifiant local de l'objet, pour la ligne
    a.etat, a.faite_le = "faite", _maintenant()
    a.objet_lie = {**(a.objet_lie or {}), "quoi": quoi, "uid": objet.uid, "id": str(objet.id), "titre": objet.titre,
                   "date": date_de(p, quoi), "modele": r.get("modele")}
    log.info("Suite de mail faite : objet créé", action=str(a.id), quoi=quoi, uid=objet.uid)
    return a.etat


async def _entetes(db, c, m) -> dict:
    from services.mail import reponse
    from services.mail.originaux import lire_original
    return reponse.lire_entetes(await lire_original(db, c, m))


async def _deja_lie(db, utilisateur_id, mail_id, quoi: str) -> bool:
    from sqlalchemy import select

    from models.mail import MailLien
    return (await db.execute(select(MailLien.id).where(
        MailLien.utilisateur_id == utilisateur_id, MailLien.mail_id == mail_id, MailLien.quoi == quoi).limit(1)
    )).first() is not None


async def destination(db, utilisateur_id, quoi: str):
    """(liste | source, compte DAV) où écrire : la liste de tâches PAR DÉFAUT, ou l'agenda Matothèque (écriture,
    CalDAV) — les mêmes choix que les routes `POST /taches` et `POST /agenda/evenements`. None si rien n'est réglé."""
    from sqlalchemy import select

    from models.agenda import AgendaSource
    from models.dav import DavCompte
    from models.taches import TacheListe
    if quoi == "tache":
        cible = (await db.execute(select(TacheListe).where(
            TacheListe.utilisateur_id == utilisateur_id, TacheListe.defaut.is_(True)).order_by(TacheListe.created_at)
        )).scalars().first()
    else:
        cible = (await db.execute(select(AgendaSource).where(
            AgendaSource.utilisateur_id == utilisateur_id, AgendaSource.ecriture.is_(True), AgendaSource.type == "caldav")
            .order_by(AgendaSource.created_at))).scalars().first()
    if cible is None or not cible.dav_compte_id:
        return None
    compte = await db.get(DavCompte, cible.dav_compte_id)
    return (cible, compte) if compte is not None else None


async def creer(db, cible, quoi: str, p: dict, m):
    """L'objet (Tache | AgendaEvenement), écrit sur le serveur puis en local. Lève `ErreurDav`."""
    from services.agenda import creation as agenda_creation
    from services.taches import creation as taches_creation
    ou, compte = cible
    if quoi == "tache":
        return await taches_creation.creer(db, ou, compte, titre=p["titre"], echeance=date.fromisoformat(p["echeance"]),
                                           priorite=int(p.get("priorite") or 0), description=note_de(p, m))
    debut, fin = bornes_rdv(p)
    return await agenda_creation.creer(db, ou, compte, titre=p["titre"], debut=debut, fin=fin, lieu=p.get("lieu"),
                                       description=note_de(p, m))


def _a_decider(a, motif: str) -> str:
    a.etat = "a_decider"
    a.raison = f"{a.raison} — {motif}" if a.raison else motif
    return a.etat


def _annuler(a, motif: str) -> str:
    a.etat, a.annulee_le = "annulee", _maintenant()
    a.raison = f"{a.raison} — {motif}" if a.raison else motif
    return a.etat


# ─── Refuser : défaire ───────────────────────────────────────────────────────────────────────────

async def defaire(db, a) -> None:
    """Supprime l'objet créé (serveur puis local — lève `ErreurDav` si le serveur refuse) et le lien vers le mail.
    Un objet déjà supprimé depuis le téléphone : seul le lien reste à retirer."""
    from sqlalchemy import delete, select

    from models.agenda import AgendaEvenement, AgendaSource
    from models.dav import DavCompte
    from models.mail import MailCompte, MailLien
    from models.taches import Tache, TacheListe
    from services.agenda import creation as agenda_creation
    from services.taches import creation as taches_creation
    lie = a.objet_lie or {}
    quoi, uid = lie.get("quoi") or QUOI.get(a.action), lie.get("uid")
    c = await db.get(MailCompte, a.compte_id)
    if not uid or c is None:
        return
    if quoi == "tache":
        rows = (await db.execute(select(Tache, DavCompte).join(TacheListe, TacheListe.id == Tache.liste_id)
                                 .join(DavCompte, DavCompte.id == TacheListe.dav_compte_id)
                                 .where(Tache.utilisateur_id == c.utilisateur_id, Tache.uid == uid))).all()
        for t, compte in rows:
            async with taches_creation.client(compte) as cl:
                from services.dav import carnet
                await carnet.supprimer(cl, t.href, t.etag)
            await db.delete(t)
    else:
        rows = (await db.execute(select(AgendaEvenement, DavCompte)
                                 .join(AgendaSource, AgendaSource.id == AgendaEvenement.source_id)
                                 .join(DavCompte, DavCompte.id == AgendaSource.dav_compte_id)
                                 .where(AgendaEvenement.utilisateur_id == c.utilisateur_id, AgendaEvenement.uid == uid))).all()
        for e, compte in rows:
            await agenda_creation.supprimer(db, e, compte)
    await db.execute(delete(MailLien).where(MailLien.utilisateur_id == c.utilisateur_id, MailLien.quoi == quoi,
                                            MailLien.uid == uid).execution_options(synchronize_session=False))
    log.info("Suite de mail refusée : objet supprimé", action=str(a.id), quoi=quoi, uid=uid, objets=len(rows))


# ─── Le job ──────────────────────────────────────────────────────────────────────────────────────

from database import AsyncSessionLocal  # noqa: E402
from services.job_worker import JobContext, register  # noqa: E402


@register(TYPE_JOB)
async def handler_mail_suite_objet(ctx: JobContext) -> dict:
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
