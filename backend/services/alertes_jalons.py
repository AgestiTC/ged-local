"""
Alertes d'échéance des jalons du planning (ROADMAP « Notifications d'échéance », 24/11/2026).

Le planning d'un dossier (« Devenir parent ») listait ses échéances sans jamais prévenir. Ce module
les signale dans la cloche (`services/notifier.py`, donc aussi en notification Windows), une fois
par palier :

- jalon à date **précise** (rendez-vous pris, examen daté en semaines d'aménorrhée) :
  « Dans N jours » quand il arrive dans la semaine, puis « Demain » / « Aujourd'hui » ;
- jalon **obligatoire** dont on ne connaît que la période (« vers le 4ᵉ mois ») : « À faire à partir
  du … » dans la semaine qui précède le début de sa période. Un simple conseil sans date n'alerte pas :
  la cloche doit rester rare pour rester lue.

Un palier déjà signalé ne revient JAMAIS, même lu (clé `jalon:<id>:<palier>`) : le contrôle tourne
toutes les heures, il ne doit pas rappeler en boucle ce qu'on a déjà vu. Un jalon coché « fait » ne
prévient plus. Chacun peut couper l'alerte dans ses préférences de notification ; les heures de
silence s'appliquent comme pour toute notification.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from services.notifier import Evenement

log = get_logger(__name__)

TYPE = "jalons_echeance"
#: Avance de la première alerte, en jours.
DELAI_JOURS = 7

_JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
         "octobre", "novembre", "décembre")


def date_fr(d: date) -> str:
    """« mardi 3 décembre » — sans l'année, ces alertes portent sur la semaine qui vient. PURE."""
    jour = "1er" if d.day == 1 else str(d.day)
    return f"{_JOURS[d.weekday()]} {jour} {_MOIS[d.month - 1]}"


def heure_fr(hhmm: str) -> str:
    """« 09:00 » → « 9 h », « 14:30 » → « 14 h 30 ». Texte illisible : rendu tel quel. PURE."""
    try:
        h, m = hhmm.strip().split(":")[:2]
        return f"{int(h)} h" + ("" if int(m) == 0 else f" {m}")
    except ValueError:
        return hhmm


@dataclass(frozen=True)
class JalonADater:
    """Ce qu'il faut savoir d'un jalon pour décider d'une alerte (découplé de l'ORM : testable pur)."""
    id: str
    titre: str
    date_prevue: date | None
    precise: bool
    obligatoire: bool
    fait: bool
    heure_debut: str | None
    echeance: str | None
    dossier_slug: str
    dossier_titre: str
    concerne: str | None = None          # personne concernée ; None = le foyer


def alerte(j: JalonADater, aujourdhui: date) -> Evenement | None:
    """L'alerte due AUJOURD'HUI pour ce jalon, ou None. Un seul palier à la fois : le plus urgent. PURE."""
    if j.fait or j.date_prevue is None:
        return None
    ecart = (j.date_prevue - aujourdhui).days
    if ecart < 0 or ecart > DELAI_JOURS:
        return None
    lien = f"/dossiers/{j.dossier_slug}?onglet=planning"
    if j.precise:
        if ecart <= 1:
            palier, quand = "veille", ("Aujourd'hui" if ecart == 0 else "Demain")
        else:
            palier, quand = "semaine", f"Dans {ecart} jours"
        horaire = f" à {heure_fr(j.heure_debut)}" if j.heure_debut else ""
        contenu = f"{date_fr(j.date_prevue).capitalize()}{horaire} — {j.dossier_titre}."
        titre = f"{quand} : {j.titre}"
    elif j.obligatoire:
        palier = "periode"
        titre = f"À faire à partir du {date_fr(j.date_prevue)} : {j.titre}"
        contenu = (f"Échéance : {j.echeance}. " if j.echeance else "") + f"{j.dossier_titre}."
    else:
        return None
    return Evenement(type=TYPE, cle=f"jalon:{j.id}:{palier}", titre=titre[:200], contenu=contenu[:500], lien=lien)


async def _jalons_ouverts(db: AsyncSession) -> list[JalonADater]:
    from models.dossier import DossierThematique
    from models.jalon import Jalon
    from services.jalons_planning import ancre_courante as _ancre_courante, date_prevue as _date_prevue

    ancre = _ancre_courante()
    lignes = (await db.execute(
        select(Jalon, DossierThematique.slug, DossierThematique.titre)
        .join(DossierThematique, DossierThematique.id == Jalon.dossier_id)
        .where(Jalon.fait.is_(False)))).all()
    sortie = []
    for j, slug, titre_dossier in lignes:
        iso, precise = _date_prevue(j, ancre)
        sortie.append(JalonADater(
            id=str(j.id), titre=j.titre, date_prevue=date.fromisoformat(iso) if iso else None,
            precise=precise, obligatoire=bool(j.obligatoire), fait=bool(j.fait), heure_debut=j.heure_debut,
            echeance=j.echeance, dossier_slug=slug, dossier_titre=titre_dossier, concerne=j.concerne))
    return sortie


async def signaler_echeances(db: AsyncSession, aujourdhui: date | None = None) -> int:
    """Écrit les alertes dues et pas encore envoyées. Rend le nombre d'alertes nouvelles. Engage (`commit`)."""
    from models.notification import Notification
    from services import notifier

    aujourdhui = aujourdhui or notifier._maintenant_local().date()
    dues = [ev for j in await _jalons_ouverts(db) if (ev := alerte(j, aujourdhui)) is not None]
    if not dues:
        return 0
    # Déjà signalé (lu ou non) = ne revient pas. La cloche remplacerait une non lue de même clé ;
    # une LUE, elle, serait recréée à chaque passage horaire.
    deja = set((await db.execute(
        select(Notification.cle).where(Notification.cle.in_([ev.cle for ev in dues])))).scalars().all())
    nouvelles = 0
    for ev in dues:
        if ev.cle in deja:
            continue
        if await notifier.notifier(db, ev, pour_role=None):
            nouvelles += 1
    await db.commit()
    if nouvelles:
        log.info("Échéances du planning signalées", nb=nouvelles)
    return nouvelles
