"""
SeedMover — la relève (étape 5 du plan lycostorrent + SeedMover) : toutes les 5 minutes, lecture seule.

Les transferts terminés ou en échec depuis la relève précédente arrivent dans la cloche, UNE fois : le connecteur
retient l'identifiant du dernier transfert signalé. À la toute première relève, rien n'est signalé (on ne déverse
pas l'historique) : on note seulement où on en est. Un transfert annulé ne l'est que par quelqu'un : pas d'alerte.

SeedMover éteint = rien, sans bruit. Identifiants refusés = on n'insiste pas (5 connexions par minute chez lui,
la relève ne doit pas verrouiller le compte) : il faut « Tester » dans les Paramètres pour reprendre.
"""
from __future__ import annotations

import asyncio
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal
from logger import get_logger
from services import notifier
from services.telechargements import client, reglages

log = get_logger(__name__)

INTERVALLE = timedelta(minutes=5)
_LOCK = 724100741
NOMS_MAX = 8


def _liste(noms: list[str]) -> str:
    reste = len(noms) - NOMS_MAX
    return "\n".join(f"• {n}" for n in noms[:NOMS_MAX]) + (f"\n… et {reste} autre{'s' if reste > 1 else ''}" if reste > 0 else "")


async def relever(db: AsyncSession) -> dict:
    """Une relève. Rend {"etat", "termines", "echecs"} ; n'engage pas la transaction."""
    c = await reglages.connecteur(db)
    if c is None or not c.secret_chiffre or c.dernier_etat == "refuse":
        return {"etat": "inactif", "termines": 0, "echecs": 0}
    try:
        async with reglages.ouvrir(db, c) as sm:
            brut = await sm.appeler("GET", "/api/history", params={"limit": 100})
    except client.ErreurSeedMover as e:
        c.dernier_etat = reglages.etat_de(e)
        if isinstance(e, client.IdentifiantsRefuses):
            reglages.oublier_session(c)
        return {"etat": c.dernier_etat.split(" :")[0], "termines": 0, "echecs": 0}
    c.dernier_etat = "ok"
    transferts = [t for t in ((brut or {}).get("transfers") or []) if isinstance(t, dict) and isinstance(t.get("id"), int)]
    plus_grand = max((t["id"] for t in transferts), default=c.dernier_transfert_signale or 0)
    if c.dernier_transfert_signale is None:          # première relève : on note, on ne déverse pas l'historique
        c.dernier_transfert_signale = plus_grand
        return {"etat": "ok", "termines": 0, "echecs": 0}
    nouveaux = sorted((t for t in transferts if t["id"] > c.dernier_transfert_signale), key=lambda t: t["id"])
    termines = [str(t.get("name") or "?")[:200] for t in nouveaux if t.get("status") == "done"]
    echecs = [f"{str(t.get('name') or '?')[:200]} — {str(t.get('error') or 'échec')[:200]}"
              for t in nouveaux if t.get("status") == "error"]
    if termines:
        n = len(termines)
        await notifier.notifier(db, notifier.Evenement(
            type="telechargements_termines", cle=f"seedmover-termines-{plus_grand}",
            titre=f"{n} téléchargement{'s' if n > 1 else ''} terminé{'s' if n > 1 else ''}",
            contenu=_liste(termines), lien="/telechargements"))
    if echecs:
        n = len(echecs)
        await notifier.notifier(db, notifier.Evenement(
            type="telechargements_echecs", cle=f"seedmover-echecs-{plus_grand}",
            titre=f"{n} téléchargement{'s' if n > 1 else ''} en échec",
            contenu=_liste(echecs), lien="/telechargements"))
    c.dernier_transfert_signale = max(plus_grand, c.dernier_transfert_signale)
    return {"etat": "ok", "termines": len(termines), "echecs": len(echecs)}


async def passe() -> None:
    """Une passe du planificateur : un seul processus à la fois (verrou PostgreSQL)."""
    async with AsyncSessionLocal() as db:
        if db.get_bind().dialect.name.startswith("postgres") and not (
                await db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK})).scalar():
            return
        r = await relever(db)
        await db.commit()
        if r["termines"] or r["echecs"]:
            log.info("SeedMover : relève", **r)


async def planificateur() -> None:
    """Boucle du worker : une relève toutes les 5 minutes ; une erreur n'arrête jamais le cycle."""
    await asyncio.sleep(200)
    while True:
        try:
            await passe()
        except Exception as e:  # noqa: BLE001
            log.error("Relève SeedMover échouée", erreur=str(e) or type(e).__name__)
        await asyncio.sleep(INTERVALLE.total_seconds())
