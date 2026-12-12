"""
GED → cloche : « nouveaux documents » et « échec d'indexation » (ROADMAP Alertes, 12/12/2026)
=============================================================================================
Une synchronisation du NAS amène des centaines de fiches en une heure : un message par document
noierait la cloche. On écrit donc UN résumé par type et par jour, regroupé par dossier (et par cause
pour les erreurs), comme les échéances des tâches :

- tant que la notification du jour n'est pas lue, chaque passe horaire la MET À JOUR (les nouveaux
  arrivés s'y ajoutent) ;
- lue, la suivante ne compte que ce qui est arrivé DEPUIS (son point de départ est l'heure de la
  dernière mise à jour de la notification lue) : rien d'autre à mémoriser.

Les copies (`doublon_de`) sont exclues : leur original est déjà compté. Réservé aux administrateurs,
comme l'écran « Documents en erreur » (Paramètres › Maintenance) ; chacun peut couper l'alerte dans
ses préférences de notification.
Appelé chaque heure par le planificateur des échéances (`scheduler.echeances`).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger

log = get_logger(__name__)

TYPE_NOUVEAUX = "ged_nouveaux_documents"
TYPE_ECHECS = "ged_echec_indexation"
LIEN_NOUVEAUX = "/ged"
LIEN_ECHECS = "/settings?section=set-maintenance"
#: Lignes lues au plus pour le résumé (le total, lui, est compté en SQL).
PLAFOND = 5000
_DOSSIERS = 3


@dataclass(frozen=True)
class Resume:
    titre: str
    contenu: str


def _pluriel(n: int, mot: str) -> str:
    return f"{n} {mot}{'s' if n > 1 else ''}"


def _dossiers(chemins: list[str]) -> str:
    """« home/[01.Agesti] (12), media/Films (3), +2 dossiers ». PURE."""
    from services.documents_erreurs import racine
    compte = Counter(racine(c) for c in chemins).most_common()
    tete = ", ".join(f"{d} ({n})" for d, n in compte[:_DOSSIERS])
    reste = len(compte) - _DOSSIERS
    return tete + (f", +{_pluriel(reste, 'dossier')}" if reste > 0 else "")


def resume_nouveaux(total: int, chemins: list[str]) -> Resume | None:
    """Le résumé des documents nouveaux, ou None s'il n'y en a pas. PURE."""
    if total <= 0:
        return None
    titre = (f"📄 {total} nouveaux documents dans la GED" if total > 1
             else "📄 1 nouveau document dans la GED")
    return Resume(titre, f"Arrivés dans : {_dossiers(chemins)}." if chemins else "")


def resume_echecs(lignes: list[tuple[str, str | None]]) -> Resume | None:
    """Le résumé des échecs d'indexation (`(chemin, erreur)`), ou None. Regroupé par CAUSE (ce qui dit quoi
    faire) puis par dossier (ce qui dit où). PURE."""
    from services.documents_erreurs import _PAR_CLE, classer
    if not lignes:
        return None
    causes = Counter(classer(e) for _, e in lignes).most_common()
    detail = " · ".join(f"{_PAR_CLE[c].libelle} ({n})" for c, n in causes)
    titre = f"⚠️ {_pluriel(len(lignes), 'document')} en échec d'indexation"
    contenu = (f"{detail}. Dans : {_dossiers([c for c, _ in lignes])}. "
               "Le détail, les conseils et « Relancer » : Paramètres › Maintenance › Documents en erreur.")
    return Resume(titre, contenu)


def _debut_du_jour(jour: date) -> datetime:
    from services import notifier
    fuseau = notifier._maintenant_local().tzinfo
    return datetime.combine(jour, time.min, fuseau).astimezone(timezone.utc)


def _utc(instant: datetime) -> datetime:
    """SQLite (tests) rend des dates naïves, en UTC."""
    return instant if instant.tzinfo else instant.replace(tzinfo=timezone.utc)


async def _depuis(db: AsyncSession, type_: str, cle: str, jour: date) -> datetime:
    """Le point de départ du résumé du jour :

    - la dernière mise à jour d'une notification du jour déjà LUE (la suivante ne compte que la suite) ;
    - sinon, là où s'est arrêtée celle de la veille (ce qui est arrivé entre sa dernière passe et minuit
      n'est pas perdu), sans remonter plus d'un jour avant minuit ;
    - sinon, minuit."""
    from models.notification import Notification
    lue = (await db.execute(select(func.max(Notification.created_at)).where(
        Notification.cle == cle, Notification.lu.is_(True)))).scalar()
    debut = _debut_du_jour(jour)
    if lue is not None:
        return max(_utc(lue), debut)
    veille = (await db.execute(select(func.max(Notification.created_at)).where(
        Notification.type == type_, Notification.cle != cle))).scalar()
    if veille is None:
        return debut
    return min(debut, max(_utc(veille), debut - timedelta(days=1)))


def _pour_la_base(db: AsyncSession, instant: datetime) -> datetime:
    """SQLite compare des chaînes : lui passer une date UTC naïve, comme celles qu'il stocke."""
    return instant if db.bind.dialect.name.startswith("postgres") else instant.replace(tzinfo=None)


async def _signaler_nouveaux(db: AsyncSession, jour: date) -> int:
    from models.document import Document
    from services import notifier
    cle = f"ged-nouveaux:{jour.isoformat()}"
    depuis = _pour_la_base(db, await _depuis(db, TYPE_NOUVEAUX, cle, jour))
    filtre = (Document.created_at >= depuis, Document.doublon_de.is_(None))
    total = (await db.execute(select(func.count()).select_from(Document).where(*filtre))).scalar() or 0
    r = resume_nouveaux(total, list((await db.execute(
        select(Document.chemin).where(*filtre).limit(PLAFOND))).scalars().all()) if total else [])
    if r is None:
        return 0
    return await notifier.notifier(db, notifier.Evenement(
        type=TYPE_NOUVEAUX, cle=cle, titre=r.titre, contenu=r.contenu, lien=LIEN_NOUVEAUX))


async def _signaler_echecs(db: AsyncSession, jour: date) -> int:
    from models.document import Document
    from services import notifier
    cle = f"ged-echecs:{jour.isoformat()}"
    depuis = _pour_la_base(db, await _depuis(db, TYPE_ECHECS, cle, jour))
    lignes = [(c, e) for c, e in (await db.execute(
        select(Document.chemin, Document.erreur)
        .where(Document.statut == "error", Document.doublon_de.is_(None), Document.updated_at >= depuis)
        .limit(PLAFOND))).all()]
    r = resume_echecs(lignes)
    if r is None:
        return 0
    return await notifier.notifier(db, notifier.Evenement(
        type=TYPE_ECHECS, cle=cle, titre=r.titre, contenu=r.contenu, lien=LIEN_ECHECS))


async def signaler(db: AsyncSession, jour: date | None = None) -> int:
    """Une passe : met à jour (ou écrit) les deux résumés du jour. Rend le nombre de lignes écrites. Engage."""
    from services import notifier
    jour = jour or notifier._maintenant_local().date()
    ecrites = 0
    for etape in (_signaler_nouveaux, _signaler_echecs):
        try:
            ecrites += await etape(db, jour)
        except Exception:  # noqa: BLE001 — une alerte manquée n'empêche pas l'autre
            log.warning("Alerte GED impossible", etape=etape.__name__, exc_info=True)
            await db.rollback()
    await db.commit()
    if ecrites:
        log.info("Alertes GED écrites", nb=ecrites)
    return ecrites
