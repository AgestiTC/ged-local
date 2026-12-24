"""
Traitement automatique des mails — étape 5 : le RÉSUMÉ DU MATIN dans la cloche
(plan mails-traitement-automatique, § 4 et § 5).

« 42 reçus, 35 traités seuls, 7 à décider » — **une seule** notification par jour et par personne, écrite à la fin
d'une passe de calcul des suites (`traitement.calculer`), pour la personne dont c'est la boîte :

- la fenêtre comptée va du résumé **précédent** (sa dernière écriture) à maintenant — au plus 48 h ; sans résumé
  d'avant, les 24 dernières heures. Deux relèves le même jour donnent UN résumé : tant que celui du jour n'est pas
  lu, la passe suivante le MET À JOUR (même clé, `notifier._ecrire` remplace la non lue) ; une fois lu, rien de plus
  ce jour-là ;
- **zéro mail reçu = pas de résumé** (rien à dire) ;
- la notification suit les réglages d'alertes de la personne (type `mail_traitement_resume`, coupable dans
  Paramètres › Alertes ; heures de silence ; mail récapitulatif existant) et ne nomme ni expéditeur ni objet :
  des nombres, et le lien vers la file « À décider » (`/mails?vue=a_decider`).

« reçus » = mails relevés dans la fenêtre (hors indésirables) ; « traités seuls » = mails dont au moins une suite
a été FAITE par Matothèque (mode actif) dans la fenêtre ; « à décider » = mails dont une suite attend encore la
personne, à l'instant du résumé.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from logger import get_logger

log = get_logger(__name__)

TYPE = "mail_traitement_resume"
LIEN = "/mails?vue=a_decider"
FENETRE_MAX = timedelta(hours=48)
FENETRE_DEFAUT = timedelta(hours=24)


# ─── Pur ──────────────────────────────────────────────────────────────────────────────────────────

def _n(n: int, un: str, des: str) -> str:
    return f"{n} {un if n == 1 else des}"


#: Les suites qui ÉCRIVENT (plan mails-ecrire-boite, étape 5), comptées à part dans le résumé.
ECRITS = (("archives", "archiver_ged", "archivé dans la GED", "archivés dans la GED"),
          ("classes", "classer_dossier", "classé dans un dossier du serveur", "classés dans un dossier du serveur"),
          ("corbeille", "supprimer", "mis à la corbeille", "mis à la corbeille"),
          ("purges", "supprimer_definitivement", "supprimé définitivement de la corbeille",
           "supprimés définitivement de la corbeille"))


def composer(recus: int, traites: int, a_decider: int, ecrits: dict | None = None) -> tuple[str, str]:
    """(titre, contenu Markdown) du résumé. PURE. Les nombres seulement : rien du contenu des mails.
    `ecrits` (étape 5 du plan « écrire dans la boîte ») : {archives, classes, corbeille, purges} — une ligne de plus
    quand l'un d'eux n'est pas nul."""
    titre = f"✉️ Mails : {_n(recus, 'reçu', 'reçus')}, {_n(traites, 'traité seul', 'traités seuls')}, {a_decider} à décider"
    lignes = [f"- **{_n(recus, 'mail reçu', 'mails reçus')}** depuis le dernier résumé.",
              f"- **{traites}** {'traité' if traites == 1 else 'traités'} par Matothèque seule (suite prévue faite : "
              "marqué traité, pièce rangée, tâche ou rendez-vous proposé, brouillon préparé).",
              (f"- **{_n(a_decider, 'mail attend', 'mails attendent')} votre décision** : « Faire quand même » ou "
               "« Ne rien faire », dans la file À décider." if a_decider
               else "- Rien n'attend votre décision.")]
    parts = [f"**{_n((ecrits or {}).get(cle, 0), un, des)}**" for cle, _action, un, des in ECRITS if (ecrits or {}).get(cle)]
    if parts:
        lignes.insert(2, f"- Et sur la boîte : {', '.join(parts)} — chaque geste se défait depuis la suite du mail.")
    return titre, "\n".join(lignes)


def cle_du_jour(utilisateur_id, jour: date) -> str:
    return f"mail-resume:{utilisateur_id or 'poste'}:{jour.isoformat()}"


# ─── Compter ─────────────────────────────────────────────────────────────────────────────────────

def _pour_la_base(db, instant: datetime) -> datetime:
    """SQLite (tests) compare des chaînes : une date UTC naïve, comme celles qu'il stocke."""
    return instant if db.bind.dialect.name.startswith("postgres") else instant.replace(tzinfo=None)


def _utc(instant: datetime) -> datetime:
    return instant if instant.tzinfo else instant.replace(tzinfo=timezone.utc)


async def depuis(db, utilisateur_id, cle: str, maintenant: datetime) -> datetime:
    """Le début de la fenêtre : la dernière écriture d'un résumé PRÉCÉDENT de cette personne (autre clé), bornée à
    48 h ; sans résumé d'avant, 24 h."""
    from sqlalchemy import func, select

    from models.notification import Notification
    q = select(func.max(Notification.created_at)).where(Notification.type == TYPE, Notification.cle != cle)
    q = q.where(Notification.utilisateur_id == utilisateur_id) if utilisateur_id else q.where(Notification.utilisateur_id.is_(None))
    veille = (await db.execute(q)).scalar()
    if veille is None:
        return maintenant - FENETRE_DEFAUT
    return max(_utc(veille), maintenant - FENETRE_MAX)


async def compter(db, utilisateur_id, debut: datetime, maintenant: datetime) -> dict:
    """{recus, traites, a_decider} sur TOUTES les boîtes de la personne."""
    from sqlalchemy import func, select

    from models.mail import MailAction, MailCompte, MailMessage
    from services.mail import traitement
    boites = select(MailCompte.id).where(MailCompte.utilisateur_id == utilisateur_id)
    d0, d1 = _pour_la_base(db, debut), _pour_la_base(db, maintenant)
    recus = (await db.execute(select(func.count()).select_from(MailMessage).where(
        MailMessage.compte_id.in_(boites), MailMessage.indesirable.is_not(True),
        MailMessage.created_at > d0, MailMessage.created_at <= d1))).scalar() or 0
    traites = (await db.execute(select(func.count(func.distinct(MailAction.mail_id))).where(
        MailAction.compte_id.in_(boites), MailAction.etat == "faite", MailAction.mode == "actif",
        MailAction.faite_le > d0, MailAction.faite_le <= d1))).scalar() or 0
    a_decider = (await db.execute(select(func.count()).select_from(MailMessage).where(
        MailMessage.compte_id.in_(boites), MailMessage.indesirable.is_not(True),
        traitement.a_decider(MailMessage)))).scalar() or 0
    # Étape 5 du plan « écrire dans la boîte » : ce qui a été écrit sur la boîte ou dans la GED par l'automate.
    par_action = dict((await db.execute(select(MailAction.action, func.count()).where(
        MailAction.compte_id.in_(boites), MailAction.etat == "faite", MailAction.mode == "actif",
        MailAction.action.in_([action for _cle, action, *_ in ECRITS]),
        MailAction.faite_le > d0, MailAction.faite_le <= d1).group_by(MailAction.action))).all())
    ecrits = {cle: int(par_action.get(action, 0)) for cle, action, *_ in ECRITS}
    return {"recus": int(recus), "traites": int(traites), "a_decider": int(a_decider), "ecrits": ecrits}


# ─── Signaler ────────────────────────────────────────────────────────────────────────────────────

async def deja_lu(db, utilisateur_id, cle: str) -> bool:
    from sqlalchemy import select

    from models.notification import Notification
    q = select(Notification.id).where(Notification.cle == cle, Notification.lu.is_(True))
    q = q.where(Notification.utilisateur_id == utilisateur_id) if utilisateur_id else q.where(Notification.utilisateur_id.is_(None))
    return (await db.execute(q.limit(1))).first() is not None


async def signaler(db, utilisateur_id, *, maintenant: datetime | None = None) -> int:
    """Écrit (ou met à jour) le résumé du jour de cette personne. Rend 1 s'il a été écrit, 0 sinon (rien reçu,
    résumé du jour déjà lu, alerte coupée). N'engage pas : l'appelant fait `commit`."""
    from services import notifier
    maintenant = maintenant or datetime.now(tz=timezone.utc)
    jour = maintenant.astimezone(notifier._maintenant_local().tzinfo).date()
    uid = await destinataire(db, utilisateur_id)
    cle = cle_du_jour(uid, jour)
    if await deja_lu(db, uid, cle):
        return 0
    debut = await depuis(db, uid, cle, maintenant)
    n = await compter(db, utilisateur_id, debut, maintenant)
    if not n["recus"]:
        return 0
    titre, contenu = composer(n["recus"], n["traites"], n["a_decider"], n.get("ecrits"))
    ecrit = await notifier.notifier_personne(db, notifier.Evenement(type=TYPE, cle=cle, titre=titre, contenu=contenu,
                                                                    lien=LIEN), uid)
    if ecrit:
        log.info("Résumé du traitement des mails", utilisateur=str(uid), **{k: v for k, v in n.items() if k != "ecrits"},
                 **n.get("ecrits", {}))
    return int(ecrit)


async def destinataire(db, utilisateur_id) -> uuid.UUID | None:
    """La personne visée : elle-même si l'authentification est active et qu'elle existe ; sinon le poste local
    (ligne sans destinataire) — jamais « tout le monde »."""
    from models.auth import Utilisateur
    from services import notifier
    if not notifier._auth_active() or not utilisateur_id:
        return None
    u = await db.get(Utilisateur, utilisateur_id)
    return u.id if u is not None and not u.bloque else None
