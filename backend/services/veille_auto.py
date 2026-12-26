"""
Relevé AUTOMATIQUE de la veille (plan-veille-thematique, étape 2 ; décisions D2 et D3).

Une sortie internet sans clic, donc une AUTORISATION PERMANENTE, à deux verrous éteints par défaut :
  - l'interrupteur général `veille_auto_active` (Paramètres › Demandes Mise à jour internet) ;
  - la case « Relever automatiquement » d'un dossier (`releve_auto`), cochée par un administrateur.
Interrupteur éteint = AUCUNE requête, quels que soient les dossiers cochés.

Chaque dossier autorisé est relevé au plus toutes les `veille_auto_heures` heures (6 par défaut), par le même
`rss_service.rafraichir_dossier` que le bouton manuel (garde anti-SSRF, plafond de taille, HTML retiré), avec
`origine="auto"` : les flux en pause (10 erreurs de suite) sont sautés.

Plusieurs processus font tourner les planificateurs (API `--workers 2` + worker) : un dossier est RÉSERVÉ par
une mise à jour atomique de `veille_auto_le` AVANT de sortir. Un seul processus l'emporte ; l'autre voit la date
fraîche et passe son tour. (Un verrou d'avis transactionnel ne suffirait pas : `rafraichir_dossier` committe.)
"""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.dossier import DossierThematique
from models.flux_rss import FluxRss
from services import runtime_config, veille_notifications
from services.rss_service import PAUSE_APRES, rafraichir_dossier

log = get_logger(__name__)

HEURES_MIN, HEURES_MAX = 1, 168
TOUR_S = 900            # le planificateur regarde toutes les 15 min s'il y a un dossier à relever
DEMARRAGE_S = 240       # laisse le démarrage se stabiliser


def active() -> bool:
    return runtime_config.est_actif(runtime_config.effective("veille_auto_active"))


def heures() -> int:
    """Intervalle entre deux relevés d'un même dossier, borné (une valeur illisible rend 6)."""
    try:
        h = int(str(runtime_config.effective("veille_auto_heures")).strip())
    except ValueError:
        return 6
    return max(HEURES_MIN, min(HEURES_MAX, h))


def _seuil(maintenant: datetime) -> datetime:
    return maintenant - timedelta(hours=heures())


async def dossiers_dus(db: AsyncSession, maintenant: datetime) -> list[uuid.UUID]:
    """Dossiers cochés, avec au moins un flux actif, pas relevés automatiquement depuis l'intervalle."""
    seuil = _seuil(maintenant)
    avec_flux = select(FluxRss.dossier_id).where(FluxRss.actif.is_(True))
    q = (select(DossierThematique.id)
         .where(DossierThematique.releve_auto.is_(True),
                DossierThematique.id.in_(avec_flux),
                or_(DossierThematique.veille_auto_le.is_(None), DossierThematique.veille_auto_le < seuil))
         .order_by(DossierThematique.veille_auto_le.asc().nulls_first()))
    return list((await db.execute(q)).scalars().all())


async def reserver(db: AsyncSession, dossier_id: uuid.UUID, maintenant: datetime) -> bool:
    """Prend le dossier pour CE relevé (mise à jour atomique, committée). Faux si un autre l'a pris."""
    seuil = _seuil(maintenant)
    res = await db.execute(
        update(DossierThematique)
        .where(DossierThematique.id == dossier_id, DossierThematique.releve_auto.is_(True),
               or_(DossierThematique.veille_auto_le.is_(None), DossierThematique.veille_auto_le < seuil))
        .values(veille_auto_le=maintenant)
        .execution_options(synchronize_session=False))
    await db.commit()
    return (res.rowcount or 0) == 1


async def passe(db: AsyncSession, maintenant: datetime | None = None,
                _transport: httpx.AsyncBaseTransport | None = None,
                maintenant_local: datetime | None = None) -> list[dict]:
    """
    Un tour : relève chaque dossier dû et réservé, puis prévient ses abonnés s'il y a du nouveau (étape 3).
    Rend un récapitulatif par dossier relevé. Interrupteur éteint → rien, sans même regarder les dossiers.
    """
    if not active():
        return []
    maintenant = maintenant or datetime.now(timezone.utc)
    releves: list[dict] = []
    for did in await dossiers_dus(db, maintenant):
        if not await reserver(db, did, maintenant):
            continue
        try:
            recap = await rafraichir_dossier(db, did, origine="auto", _transport=_transport)
        except Exception as e:  # noqa: BLE001 — un dossier en échec n'arrête pas les autres
            await db.rollback()
            log.warning("Veille : relevé automatique d'un dossier échoué", dossier=str(did),
                        erreur=str(e) or type(e).__name__)
            continue
        recap["prevenus"] = 0
        if recap.get("ids_nouveaux"):
            try:   # le relevé est déjà enregistré : une notification en échec ne le défait pas
                recap["prevenus"] = await veille_notifications.prevenir_abonnes(
                    db, did, recap["ids_nouveaux"], maintenant_local=maintenant_local)
                await db.commit()
            except Exception as e:  # noqa: BLE001
                await db.rollback()
                log.warning("Veille : abonnés non prévenus", dossier=str(did), erreur=str(e) or type(e).__name__)
        releves.append({"dossier_id": str(did), **recap})
    return releves


async def etat(db: AsyncSession) -> dict:
    """
    Ce qui sort, et vers où (D2) : réglages, et chaque dossier coché avec ses flux (adresse, dernier relevé,
    état, pause). Lu par *Paramètres › Demandes Mise à jour internet*.
    """
    dossiers = (await db.execute(
        select(DossierThematique).where(DossierThematique.releve_auto.is_(True))
        .order_by(DossierThematique.titre))).scalars().all()
    ids = [d.id for d in dossiers]
    flux = (await db.execute(
        select(FluxRss).where(FluxRss.dossier_id.in_(ids)).order_by(FluxRss.created_at)
    )).scalars().all() if ids else []
    par_dossier: dict[uuid.UUID, list[dict]] = {}
    for f in flux:
        par_dossier.setdefault(f.dossier_id, []).append({
            "id": str(f.id), "url": f.url, "titre": f.titre, "actif": f.actif,
            "dernier_fetch": f.dernier_fetch.isoformat() if f.dernier_fetch else None,
            "dernier_etat": f.dernier_etat, "erreurs_suivies": f.erreurs_suivies or 0,
            "en_pause": (f.erreurs_suivies or 0) >= PAUSE_APRES,
        })
    return {
        "active": active(), "heures": heures(),
        "dossiers": [{
            "id": str(d.id), "slug": d.slug, "titre": d.titre,
            "veille_auto_le": d.veille_auto_le.isoformat() if d.veille_auto_le else None,
            "flux": par_dossier.get(d.id, []),
        } for d in dossiers],
    }


async def planificateur() -> None:
    """Boucle de fond : un tour toutes les 15 min ; une erreur n'arrête jamais le cycle."""
    from database import AsyncSessionLocal

    await asyncio.sleep(DEMARRAGE_S)
    while True:
        try:
            await runtime_config.rafraichir_si_perime()   # interrupteur basculé depuis un autre processus
            async with AsyncSessionLocal() as db:
                releves = await passe(db)
            if releves:
                log.info("Veille : relevé automatique", dossiers=len(releves),
                         nouveaux=sum(r["nouveaux"] for r in releves))
        except Exception as e:  # noqa: BLE001
            log.error("Relevé automatique de la veille échoué", erreur=str(e) or type(e).__name__)
        await asyncio.sleep(TOUR_S)
