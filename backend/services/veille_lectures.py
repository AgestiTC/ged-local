"""
Veille : abonnements et « lu » PAR PERSONNE (plan-veille-thematique, étape 1, D4-D5).

- Un article est lu pour une personne si elle a une ligne `veille_lectures` qui le dit ; sans ligne,
  c'est la colonne commune `veille_items.lu` qui vaut. Ainsi ce qui était lu avant la mise en service
  le reste pour tout le monde, sans recopie, et une personne arrivée plus tard ne voit pas ressurgir
  des centaines d'anciens articles.
- Personne d'identifié (authentification éteinte) : on lit et on écrit la colonne commune, comme avant.
- « Promouvoir » reste commun (la ressource appartient au dossier) : rien ici n'y touche.
"""

import uuid

from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.dossier import DossierThematique
from models.flux_rss import VeilleAbonnement, VeilleItem, VeilleLecture


def lu_effectif(uid: uuid.UUID | None):
    """Expression SQL du « lu » vu par cette personne (à combiner avec `joindre`)."""
    if uid is None:
        return VeilleItem.lu
    return func.coalesce(VeilleLecture.lu, VeilleItem.lu)


def joindre(q, uid: uuid.UUID | None):
    """Ajoute à une requête sur `VeilleItem` la lecture de cette personne (jointure externe)."""
    if uid is None:
        return q
    return q.outerjoin(VeilleLecture, and_(VeilleLecture.item_id == VeilleItem.id,
                                           VeilleLecture.utilisateur_id == uid))


async def _lecture(db: AsyncSession, uid: uuid.UUID, item_id: uuid.UUID) -> VeilleLecture | None:
    return (await db.execute(select(VeilleLecture).where(
        VeilleLecture.utilisateur_id == uid, VeilleLecture.item_id == item_id))).scalar_one_or_none()


async def est_lu(db: AsyncSession, uid: uuid.UUID | None, item: VeilleItem) -> bool:
    if uid is None:
        return item.lu
    ligne = await _lecture(db, uid, item.id)
    return item.lu if ligne is None else ligne.lu


async def marquer(db: AsyncSession, uid: uuid.UUID | None, item: VeilleItem, lu: bool) -> None:
    """Lu / non lu d'un article pour cette personne (ou pour tous, sans identité). Ne commite pas."""
    if uid is None:
        item.lu = lu
        return
    ligne = await _lecture(db, uid, item.id)
    if ligne is None:
        db.add(VeilleLecture(utilisateur_id=uid, item_id=item.id, lu=lu))
    else:
        ligne.lu = lu


async def marquer_tout(db: AsyncSession, uid: uuid.UUID | None, dossier_id: uuid.UUID) -> int:
    """Marque lus, pour cette personne, les articles encore à lire du dossier. Ne commite pas."""
    if uid is None:
        res = await db.execute(update(VeilleItem).where(
            VeilleItem.dossier_id == dossier_id, VeilleItem.lu.is_(False), VeilleItem.promu.is_(False)
        ).values(lu=True))
        return res.rowcount or 0
    a_lire = list((await db.execute(joindre(select(VeilleItem.id), uid).where(
        VeilleItem.dossier_id == dossier_id, VeilleItem.promu.is_(False), lu_effectif(uid).is_(False)
    ))).scalars().all())
    if not a_lire:
        return 0
    existantes = set((await db.execute(select(VeilleLecture.item_id).where(
        VeilleLecture.utilisateur_id == uid, VeilleLecture.item_id.in_(a_lire)))).scalars().all())
    if existantes:
        await db.execute(update(VeilleLecture).where(
            VeilleLecture.utilisateur_id == uid, VeilleLecture.item_id.in_(existantes)).values(lu=True))
    for iid in a_lire:
        if iid not in existantes:
            db.add(VeilleLecture(utilisateur_id=uid, item_id=iid, lu=True))
    return len(a_lire)


async def non_lus_par_flux(db: AsyncSession, uid: uuid.UUID | None, dossier_id: uuid.UUID) -> dict:
    """{flux_id: nombre d'articles à lire pour cette personne} (articles promus exclus)."""
    q = joindre(select(VeilleItem.flux_id, func.count()), uid).where(
        VeilleItem.dossier_id == dossier_id, VeilleItem.promu.is_(False), lu_effectif(uid).is_(False)
    ).group_by(VeilleItem.flux_id)
    return dict((await db.execute(q)).all())


# ─── Abonnements ───────────────────────────────────────────────────────────────

async def est_abonne(db: AsyncSession, uid: uuid.UUID, dossier_id: uuid.UUID) -> bool:
    return (await db.execute(select(VeilleAbonnement.id).where(
        VeilleAbonnement.utilisateur_id == uid, VeilleAbonnement.dossier_id == dossier_id))).first() is not None


async def abonner(db: AsyncSession, uid: uuid.UUID, dossier_id: uuid.UUID) -> bool:
    """Abonne cette personne ; `False` si elle l'était déjà (idempotent). Ne commite pas."""
    if await est_abonne(db, uid, dossier_id):
        return False
    db.add(VeilleAbonnement(utilisateur_id=uid, dossier_id=dossier_id))
    return True


async def desabonner(db: AsyncSession, uid: uuid.UUID, dossier_id: uuid.UUID) -> bool:
    """Retire l'abonnement ; `False` s'il n'existait pas. Ses lectures sont gardées. Ne commite pas."""
    ligne = (await db.execute(select(VeilleAbonnement).where(
        VeilleAbonnement.utilisateur_id == uid, VeilleAbonnement.dossier_id == dossier_id))).scalar_one_or_none()
    if ligne is None:
        return False
    await db.delete(ligne)
    return True


async def mes_abonnements(db: AsyncSession, uid: uuid.UUID) -> list[dict]:
    """Les veilles que suit cette personne, avec le nombre d'articles qu'elle n'a pas lus."""
    dossiers = (await db.execute(
        select(DossierThematique).join(VeilleAbonnement, VeilleAbonnement.dossier_id == DossierThematique.id)
        .where(VeilleAbonnement.utilisateur_id == uid).order_by(DossierThematique.titre)
    )).scalars().all()
    sortie = []
    for d in dossiers:
        sortie.append({"dossier_id": str(d.id), "slug": d.slug, "titre": d.titre,
                       "non_lus": sum((await non_lus_par_flux(db, uid, d.id)).values())})
    return sortie
