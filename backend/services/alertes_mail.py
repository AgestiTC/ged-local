"""
Résumé des alertes par mail (ROADMAP Alertes, 14/12/2026)
=========================================================
Pour qui n'ouvre pas Matothèque tous les jours : UN mail par jour au plus, à l'heure choisie par la personne, qui dit
que des alertes l'attendent dans la cloche.

- Éteint par défaut ; chacun l'allume pour SOI. Il part à l'adresse que la personne a confirmée par un code
  (`services/connexion_mail.py`), par la boîte d'envoi désignée par l'administrateur.
- Un mail sort du foyer : il ne donne que la NATURE des alertes et leur nombre, jamais un nom de document, de dossier
  ou de rendez-vous. Le détail se lit dans Matothèque.
- Seules comptent les alertes encore non lues et apparues depuis le dernier mail. Rien à dire : pas de mail.
- Le jour est réservé AVANT l'envoi (deux processus, ou un serveur qui répond trop tard) : jamais deux mails le même
  jour. Un envoi manqué n'est pas rejoué le jour même ; son contenu part dans le mail du lendemain.

Appelé chaque heure par le planificateur des échéances (`scheduler.echeances`).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.auth import Utilisateur
from models.notification import Notification, NotificationPreference
from services import acces, connexion_mail, notifier

log = get_logger(__name__)

OBJET = "Des alertes vous attendent dans Matothèque"
#: Alertes du type « bilan », absentes de `notifier.TYPES` (elles ne se coupent pas).
_AUTRES = "Autres messages"


def disponible(u: Utilisateur | None) -> bool:
    """Cette personne peut-elle recevoir le résumé ? Il faut une boîte d'envoi et une adresse confirmée."""
    return (u is not None and not u.bloque and bool(u.mail_connexion) and u.role in acces.ROLES_PERSONNES
            and connexion_mail.active())


def est_du(heure: int | None, dernier_jour: date | None, maintenant_local: datetime) -> bool:
    """Le mail du jour est-il dû ? PURE."""
    return (heure is not None and maintenant_local.hour >= heure
            and (dernier_jour is None or dernier_jour < maintenant_local.date()))


def composer(comptes: dict[str, int], adresse_site: str) -> str:
    """Le texte du mail, depuis {type d'alerte: nombre}. PURE : c'est ici que rien de personnel ne passe."""
    lignes: dict[str, int] = {}
    for type_, n in comptes.items():
        libelle = notifier.TYPES.get(type_, {}).get("libelle", _AUTRES)
        lignes[libelle] = lignes.get(libelle, 0) + n
    detail = "\n".join(f"- {libelle}" + (f" : {n}" if n > 1 else "") for libelle, n in sorted(lignes.items()))
    return (f"Bonjour,\n\nCes alertes non lues vous attendent dans la cloche de Matothèque :\n\n{detail}\n\n"
            f"Les lire : {adresse_site}\n\n"
            "Le détail n'est pas donné ici, car ce mail sort de chez vous.\n"
            "Pour ne plus le recevoir : cloche › Régler mes alertes.\n")


async def _comptes(db: AsyncSession, u: Utilisateur, depuis: datetime, maintenant: datetime) -> dict[str, int]:
    """Mes alertes non lues apparues depuis `depuis`, par type. « Apparue » = à la fin du silence si elle l'a attendu."""
    if not db.bind.dialect.name.startswith("postgres"):   # SQLite (tests) compare des dates naïves
        depuis, maintenant = depuis.replace(tzinfo=None), maintenant.replace(tzinfo=None)
    from services import modules_fermes
    fermes = await modules_fermes.lire(db, u.id, u.role)   # un menu fermé ne s'annonce pas non plus par mail
    q = (select(Notification.type, func.count())
         .where(notifier.filtre_visibles(u, True, maintenant, fermes), Notification.lu.is_(False),
                func.coalesce(Notification.visible_le, Notification.created_at) > depuis)
         .group_by(Notification.type))
    return {t: n for t, n in (await db.execute(q)).all()}


async def _reserver(db: AsyncSession, u: Utilisateur, jour: date) -> bool:
    """Prend le mail du jour pour ce processus. Faux : un autre l'a déjà pris."""
    P = NotificationPreference
    res = await db.execute(update(P).where(P.utilisateur_id == u.id, or_(P.mail_jour.is_(None), P.mail_jour < jour))
                           .values(mail_jour=jour).execution_options(synchronize_session=False))
    await db.commit()
    return bool(res.rowcount)


async def _noter(db: AsyncSession, u_id, **valeurs) -> None:
    await db.execute(update(NotificationPreference).where(NotificationPreference.utilisateur_id == u_id)
                     .values(**valeurs).execution_options(synchronize_session=False))
    await db.commit()


async def _traiter(db: AsyncSession, u: Utilisateur, dernier: datetime | None, jour: date, maintenant: datetime) -> bool:
    """Le mail du jour d'une personne. Rend vrai s'il est parti."""
    from services.mail.reponse import ErreurReponse
    ident, adresse, qui = u.id, u.mail_connexion, u.identifiant
    depuis = dernier or maintenant - timedelta(days=1)
    comptes = await _comptes(db, u, depuis if depuis.tzinfo else depuis.replace(tzinfo=timezone.utc), maintenant)
    if not await _reserver(db, u, jour):
        return False
    if not comptes:
        await _noter(db, ident, mail_dernier=maintenant, mail_erreur=None)
        return False
    try:
        await connexion_mail.envoyer(db, adresse, OBJET, composer(comptes, connexion_mail.adresse_site()))
    except Exception as e:  # noqa: BLE001 — l'échec est dit dans les préférences de la personne et au journal
        await db.rollback()
        motif = str(e) if isinstance(e, ErreurReponse) else "la boîte d'envoi ne répond pas."
        log.error("Résumé des alertes non envoyé", identifiant=qui, erreur=type(e).__name__, motif=motif)
        await _noter(db, ident, mail_erreur=motif[:300])
        return False
    await _noter(db, ident, mail_dernier=maintenant, mail_erreur=None)
    log.info("Résumé des alertes envoyé par mail", identifiant=qui, alertes=sum(comptes.values()))
    return True


async def envoyer_resumes(db: AsyncSession, maintenant_local: datetime | None = None) -> int:
    """Une passe : le mail du jour de chaque personne qui l'attend. Rend le nombre de mails partis."""
    from services import oidc_service
    if not oidc_service.auth_active() or not connexion_mail.active():
        return 0
    maintenant_local = maintenant_local or notifier._maintenant_local()
    maintenant, jour = maintenant_local.astimezone(timezone.utc), maintenant_local.date()
    P = NotificationPreference
    lignes = (await db.execute(select(Utilisateur.id, P.mail_heure, P.mail_jour, P.mail_dernier)
                               .join(P, P.utilisateur_id == Utilisateur.id)
                               .where(P.mail_heure.is_not(None)))).all()
    partis = 0
    for ident, heure, dernier_jour, dernier in lignes:
        if not est_du(heure, dernier_jour, maintenant_local):
            continue
        try:
            u = await db.get(Utilisateur, ident, populate_existing=True)
            if disponible(u):
                partis += await _traiter(db, u, dernier, jour, maintenant)
        except Exception:  # noqa: BLE001 — une personne en échec n'empêche pas les autres
            log.warning("Résumé des alertes impossible", exc_info=True)
            await db.rollback()
    return partis


def regler(pref: NotificationPreference, heure: int | None, maintenant_local: datetime) -> None:
    """Allume, change l'heure ou éteint. Allumé après l'heure du jour : le premier mail part demain."""
    if heure is not None and pref.mail_heure is None:
        pref.mail_jour = maintenant_local.date() if maintenant_local.hour >= heure else None
        pref.mail_dernier = maintenant_local.astimezone(timezone.utc)
    if heure is None:
        pref.mail_erreur = None
    pref.mail_heure = heure
