"""
Échéances des tâches → cloche — plan mails/agenda, D6 (27/11/2026)
==================================================================
UNE notification par personne et par jour (« 2 tâches pour aujourd'hui, 1 en retard »), pas une par
tâche : une liste reprise d'ailleurs avec vingt tâches en retard ne doit pas noyer la cloche. Seules
comptent les tâches à faire dont l'échéance tombe aujourd'hui ou dans les `JOURS_RETARD` derniers
jours ; au-delà, la tâche reste visible dans l'écran Tâches (« En retard »), sans rappel.

Tant que la notification du jour n'est pas lue, elle est mise à jour à chaque passe (une tâche
ajoutée pour aujourd'hui s'y ajoute) ; lue, elle ne revient pas avant le lendemain.
Appelé chaque heure par le worker (`scheduler.echeances._jalons_scheduler`).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger

log = get_logger(__name__)

TYPE = "taches_echeance"
JOURS_RETARD = 7
FUSEAU = ZoneInfo("Europe/Paris")


def jour_local(echeance: datetime, journee: bool) -> date:
    """Le jour (heure de Paris) d'une échéance ; une échéance « jour » garde sa date."""
    if journee:
        return echeance.date()
    return echeance.astimezone(FUSEAU).date() if echeance.tzinfo else echeance.date()


def resume(taches: list[tuple[str, date]], aujourdhui: date) -> tuple[str, str] | None:
    """(titre, contenu) de la notification du jour, ou None s'il n'y a rien à rappeler. PURE."""
    du_jour = [t for t, j in taches if j == aujourdhui]
    retard = [t for t, j in taches if aujourdhui - timedelta(days=JOURS_RETARD) <= j < aujourdhui]
    if not du_jour and not retard:
        return None
    morceaux = []
    if du_jour:
        morceaux.append(f"{len(du_jour)} tâche{'s' if len(du_jour) > 1 else ''} pour aujourd'hui")
    if retard:
        morceaux.append(f"{len(retard)} en retard")
    titres = (du_jour + retard)[:5]
    reste = len(du_jour) + len(retard) - len(titres)
    contenu = " · ".join(titres) + (f" (+{reste})" if reste > 0 else "")
    return ", ".join(morceaux)[:200], contenu[:500]


async def signaler(db: AsyncSession, aujourdhui: date | None = None) -> int:
    """Écrit / met à jour la notification du jour de chaque personne. Rend le nombre écrit. Engage."""
    from models.auth import Utilisateur
    from models.notification import Notification
    from models.taches import Tache, TacheListe
    from services import notifier

    aujourdhui = aujourdhui or notifier._maintenant_local().date()
    borne = datetime.combine(aujourdhui - timedelta(days=JOURS_RETARD + 1), datetime.min.time(), FUSEAU)
    lignes = (await db.execute(
        select(Tache.utilisateur_id, Tache.titre, Tache.echeance, Tache.echeance_journee)
        .join(TacheListe, TacheListe.id == Tache.liste_id)
        .where(TacheListe.actif.is_(True), Tache.fait.is_(False), Tache.echeance.isnot(None),
               Tache.echeance >= borne))).all()
    par_personne: dict = {}
    for uid, titre, echeance, journee in lignes:
        par_personne.setdefault(uid, []).append((titre, jour_local(echeance, journee)))
    auth = notifier._auth_active()
    ecrites = 0
    for uid, taches in par_personne.items():
        texte = resume(sorted(taches, key=lambda x: x[1], reverse=True), aujourdhui)
        if texte is None:
            continue
        u = await db.get(Utilisateur, uid)
        # Sans identifiant, `notifier` viserait tout le monde : une tâche est personnelle, on s'abstient.
        if auth and (u is None or not u.identifiant or u.bloque):
            continue
        cle = f"taches:{uid}:{aujourdhui.isoformat()}"
        lue = (await db.execute(select(Notification.id).where(
            Notification.cle == cle, Notification.lu.is_(True)).limit(1))).first()
        if lue:
            continue
        ev = notifier.Evenement(type=TYPE, cle=cle, titre=texte[0], contenu=texte[1], lien="/taches")
        ecrites += await notifier.notifier(db, ev, pour_role=None, proprietaire=u.identifiant if u else None)
    await db.commit()
    if ecrites:
        log.info("Échéances des tâches signalées", nb=ecrites)
    return ecrites
