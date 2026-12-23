"""
Tâche du worker « Proposer » (plan Partages & droits, étape 4) : les règles, puis l'IA locale.

- `partages_proposer` : règles + IA (classe GPU, interactive : elle part au clic, jamais la nuit d'elle-même) ;
- `partages_regles`   : règles seules (classe io : aucun appel à Ollama, part tout de suite).

Un seul calcul à la fois (verrou d'avis PostgreSQL ; sans effet sous SQLite). Les règles sont écrites AVANT
l'appel à l'IA : si la carte graphique est occupée (`CarteOccupee`), leur résultat est gardé et la tâche se
termine « partielle », avec le message qui le dit — on ne relance pas, on ne reporte pas, l'écran l'affiche.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Awaitable, Callable

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from services import job_worker
from services.carte_occupee import CarteOccupee
from services.netsight import releves
from services.partages import proposer, regles

log = get_logger(__name__)

TYPE_IA = "partages_proposer"
TYPE_REGLES = "partages_regles"
TYPES = (TYPE_IA, TYPE_REGLES)
CLE_VERROU = "partages_cible"


class SansReleve(RuntimeError):
    """Aucun relevé NetSight en base : rien à proposer."""


@asynccontextmanager
async def verrou():
    """Un seul calcul de la cible à la fois (règles ou IA) : les deux écrivent les mêmes tables."""
    from database import engine
    if not engine.dialect.name.startswith("postgres"):
        yield
        return
    async with engine.connect() as conn:
        await conn.execute(text("SELECT pg_advisory_lock(hashtext(:k))"), {"k": CLE_VERROU})
        try:
            yield
        finally:
            await conn.execute(text("SELECT pg_advisory_unlock(hashtext(:k))"), {"k": CLE_VERROU})


async def dossiers_par_partage() -> dict[str, list[str]]:
    """Les grands dossiers de chaque partage, d'après la Carte (emplacements SMB du Rangement). Vide sans dépôt."""
    try:
        from services.rangement import service as rangement
        depot = rangement.fabrique()
    except Exception:  # noqa: BLE001 — le Rangement n'est pas une condition de la proposition
        return {}
    if depot is None:
        return {}
    resultat: dict[str, list[str]] = {}
    try:
        for emp in await depot.emplacements(actifs_seulement=True):
            partage = getattr(emp, "partage", None)
            if not partage or (getattr(emp, "sous_dossier", None) or "/").strip("/"):
                continue
            enfants, _total = await depot.enfants_tries(emp.id, "", 12)
            noms = [e.nom for e in enfants if e.est_dossier]
            if noms:
                resultat[partage] = noms
    except Exception as exc:  # noqa: BLE001
        log.info("partages_carte_indisponible", erreur=str(exc)[:200])
    return resultat


Progres = Callable[[int, str], Awaitable[None]]


async def executer(db: AsyncSession, *, ia: bool, modele: proposer.Modele = proposer.proposer_par_ia,
                   carte: Callable[[], Awaitable[dict[str, list[str]]]] = dossiers_par_partage,
                   progres: Progres | None = None) -> dict:
    """Le corps de la tâche : règles sur le dernier relevé, puis l'IA si demandée. Rend le résultat à garder."""
    async def dire(pct: int, message: str) -> None:
        if progres:
            await progres(pct, message)

    dernier = await releves.dernier(db)
    if dernier is None:
        raise SansReleve("Aucun relevé NetSight : relever d'abord (Paramètres › Intégrations › NetSight), ou déposer un relevé JSON.")
    donnees = dernier.donnees
    await dire(5, "Lecture de la Carte")
    dossiers = await carte()
    await dire(15, "Règles")
    bilan_regles = await regles.appliquer(db, donnees, regles.Contexte(dossiers_par_partage=dossiers))
    await db.commit()
    resultat = {"statut": "ok", "regles": bilan_regles, "ia": None, "message": None, "releve_id": str(dernier.id),
                "calcule_le": datetime.now(timezone.utc).isoformat()}
    if not ia:
        await dire(100, "Règles appliquées")
        return resultat
    await dire(40, "IA locale : proposition en cours")
    ctx = await proposer.contexte_depuis_base(db)
    ctx.dossiers_par_partage = dossiers
    try:
        r = await proposer.executer(db, donnees, modele, ctx)
    except (CarteOccupee, proposer.ReponseIllisible) as exc:
        await db.rollback()
        resultat.update(statut="partiel", message=str(exc))
        occupee = isinstance(exc, CarteOccupee)
        log.warning("partages_ia_carte_occupee" if occupee else "partages_ia_reponse_illisible", message=str(exc))
        await dire(100, "Règles appliquées ; IA non jointe (carte occupée)" if occupee else "Règles appliquées ; réponse de l'IA illisible")
        return resultat
    await db.commit()
    resultat["ia"] = {"bilan": r.bilan, "retenues": r.retenues, "rejets": r.rejets}
    await dire(100, f"Proposition terminée : {r.retenues} lignes de l'IA retenues, {len(r.rejets)} rejetées")
    return resultat


@job_worker.register(TYPE_IA)
@job_worker.register(TYPE_REGLES)
async def _handler(ctx: job_worker.JobContext) -> dict:
    from database import AsyncSessionLocal
    ia = ctx.type == TYPE_IA and bool(ctx.parametres.get("ia", True))
    async with verrou():
        async with AsyncSessionLocal() as db:
            try:
                return await executer(db, ia=ia, progres=ctx.report)
            except SansReleve as exc:
                return {"statut": "echec", "message": str(exc)}
