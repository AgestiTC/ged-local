"""
Veille — prévenir les abonnés (plan-veille-thematique, étape 3 ; décision D6).

Après un relevé AUTOMATIQUE qui apporte du nouveau, chaque personne qui SUIT la veille reçoit UNE notification
pour cette veille : le nombre d'articles nouveaux qu'elle n'a pas lus, et son total à lire.

- Rien pour un relevé sans nouveauté, ni pour qui ne suit pas la veille (personne n'est abonné d'office).
- La clé est propre à la veille (`veille:<dossier>`) : tant que la personne n'a pas lu la précédente, elle est
  REMPLACÉE (le notifier remplace la non lue de même clé), sans empiler une alerte toutes les 6 heures.
- Préférences et heures de silence respectées (`notifier.notifier_personne`) ; personne bloquée, ou à qui le
  menu « Dossiers » est fermé : rien.
- Le relevé MANUEL ne prévient pas : la personne qui clique voit les articles arriver ; les autres abonnés
  les retrouvent à lire dans la veille.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.auth import Utilisateur
from models.dossier import DossierThematique
from models.flux_rss import VeilleAbonnement, VeilleItem
from services import modules_fermes, notifier
from services import veille_lectures as lectures

log = get_logger(__name__)

TYPE = "veille_nouveautes"


def titre(veille: str, nouveaux: int) -> str:
    quoi = "1 nouvel article" if nouveaux == 1 else f"{nouveaux} nouveaux articles"
    return f"Veille « {veille} » : {quoi}"[:200]


def lien(slug: str) -> str:
    """« Ma veille » (onglet de la page Dossiers, étape 4), filtrée sur cette veille."""
    return f"/dossiers?onglet=ma-veille&veille={slug}"


def contenu(total: int) -> str:
    return f"{total} article{'s' if total > 1 else ''} à lire dans cette veille."


async def _a_lire(db: AsyncSession, uid: uuid.UUID, dossier_id: uuid.UUID,
                  parmi: list[uuid.UUID] | None = None) -> int:
    """Articles non lus PAR CETTE PERSONNE (et non promus) du dossier, éventuellement parmi `parmi`."""
    lu = lectures.lu_effectif(uid)
    q = lectures.joindre(select(func.count()).select_from(VeilleItem), uid).where(
        VeilleItem.dossier_id == dossier_id, VeilleItem.promu.is_(False), lu.is_(False))
    if parmi is not None:
        q = q.where(VeilleItem.id.in_(parmi))
    return int((await db.execute(q)).scalar() or 0)


async def prevenir_abonnes(db: AsyncSession, dossier_id: uuid.UUID, ids_nouveaux: list,
                           maintenant_local: datetime | None = None) -> int:
    """Une notification par abonné qui a du nouveau à lire. Rend le nombre écrit. N'engage pas : `commit` à l'appelant."""
    if not ids_nouveaux:
        return 0
    ids = [i if isinstance(i, uuid.UUID) else uuid.UUID(str(i)) for i in ids_nouveaux]
    d = await db.get(DossierThematique, dossier_id)
    if d is None:
        return 0
    abonnes = (await db.execute(
        select(Utilisateur).join(VeilleAbonnement, VeilleAbonnement.utilisateur_id == Utilisateur.id)
        .where(VeilleAbonnement.dossier_id == dossier_id, Utilisateur.bloque.is_(False))
    )).scalars().all()
    ecrites = 0
    for u in abonnes:
        if "dossiers" in await modules_fermes.lire(db, u.id, u.role):
            continue
        nouveaux = await _a_lire(db, u.id, dossier_id, ids)
        if not nouveaux:
            continue
        ev = notifier.Evenement(type=TYPE, cle=f"veille:{dossier_id}", titre=titre(d.titre, nouveaux),
                                contenu=contenu(await _a_lire(db, u.id, dossier_id)), lien=lien(d.slug))
        ecrites += await notifier.notifier_personne(db, ev, u.id, maintenant_local=maintenant_local)
    if ecrites:
        log.info("Veille : abonnés prévenus", dossier=d.slug, nouveaux=len(ids), notifications=ecrites)
    return ecrites
