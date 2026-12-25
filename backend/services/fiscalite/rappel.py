"""
Rappel de la déclaration dans la cloche — une fois par an, au printemps
======================================================================
Le bandeau de saison (`recapitulatif.campagne`) ne se voit que dans l'onglet « Aide à la
déclaration » : on n'y va pas si l'on a oublié qu'il existe. Ce rappel pousse UNE notification par
an, dès que la campagne approche (mars) ou est ouverte (avril-juin), vers les adultes du foyer,
chacun selon ses préférences (Paramètres › Alertes, « Rappel de la déclaration d'impôts »).

Deux règles :

- **une fois par an** : l'année déjà rappelée est gardée dans `config` (clé `fiscalite_rappel`),
  pas déduite de la cloche — une notification supprimée par la personne ne doit pas revenir à la
  passe suivante (le planificateur tourne chaque heure, sur deux processus) ;
- **aucune date limite** : comme le bandeau, le rappel dit la saison et renvoie au portail.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.config import Config
from services.fiscalite import recapitulatif

log = get_logger(__name__)

TYPE = "fiscalite_campagne"
CLE_CONFIG = "fiscalite_rappel"
LIEN = "/admin?onglet=impots"
#: Les saisons qui déclenchent le rappel. Passée l'été, on ne relance plus.
SAISONS = ("approche", "ouverte")


def evenement(aujourdhui: date):
    """L'alerte de l'année si la saison s'y prête, sinon None. PURE."""
    from services.notifier import Evenement

    saison = recapitulatif.campagne(aujourdhui)
    if saison.etat not in SAISONS:
        return None
    an = saison.annee_a_declarer
    return Evenement(
        type=TYPE, cle=f"fiscalite:campagne:{an}",
        titre=f"Déclaration des revenus {an} : votre récapitulatif est prêt",
        contenu=(f"{saison.message} Matothèque a rassemblé les cases et les pièces de {an} ; il reste à "
                 "compléter ce qui manque et à exporter le récapitulatif.")[:500],
        lien=LIEN)


async def signaler(db: AsyncSession, aujourdhui: date | None = None) -> bool:
    """Écrit le rappel s'il est dû et pas encore envoyé cette année. Rend True s'il a été envoyé.
    Engage (`commit`)."""
    from services import notifier

    aujourdhui = aujourdhui or notifier._maintenant_local().date()
    ev = evenement(aujourdhui)
    if ev is None:
        return False
    an = str(recapitulatif.campagne(aujourdhui).annee_a_declarer)
    ligne = (await db.execute(select(Config).where(Config.cle == CLE_CONFIG))).scalar_one_or_none()
    if ligne is not None and ligne.valeur == an:
        return False
    await notifier.notifier(db, ev, pour_role=None)
    if ligne is None:
        db.add(Config(cle=CLE_CONFIG, valeur=an))
    else:
        ligne.valeur = an
    await db.commit()
    log.info("Rappel de la déclaration envoyé", annee=an)
    return True
