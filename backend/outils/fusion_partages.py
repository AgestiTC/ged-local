"""
Fusion `home` → `homes/<compte>` — `python -m outils.fusion_partages` (plan partages NAS, étape 5)
==================================================================================================
À lancer SUR LE LXC, jamais par l'API (aucune route ne l'offre) :

    docker compose exec -T backend python -m outils.fusion_partages --hote 192.168.42.10
        → SIMULATION (défaut) : lecture seule, compteurs en JSON.

    docker compose exec -T backend python -m outils.fusion_partages --hote 192.168.42.10 \\
        --appliquer --attendu 69899 [--limite 400] [--lot 200]
        → APPLICATION par lots (une transaction par lot), reprise possible après interruption.

Garde-fous :
  - `--appliquer` exige `--attendu N` = le nombre de paires annoncé par la simulation : si la base
    a bougé entre les deux (ou si les paramètres sont faux), rien n'est fait ;
  - `--limite` traite seulement les N premières paires : essai sur un ou deux lots, contrôle dans
    l'appli, puis passage complet (`--attendu` = ce qui reste, que redonne la simulation) ;
  - AVANT d'appliquer, une sauvegarde de la base (c'est le seul retour arrière complet) :
        docker compose exec -T postgres pg_dump -U docflow -Fc docflow > /opt/docflow/backups/avant-fusion.dump
  - chaque fiche retirée laisse une ligne dans `fusion_fiches` ; l'opération entière, une ligne
    dans le journal d'audit (acteur « cli »).
"""

import argparse
import asyncio
import json
import sys

from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.audit import AuditEvent
from services.fusion_partages import LOT_DEFAUT, fusionner

log = get_logger(__name__)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m outils.fusion_partages",
                                description="Fusionne les fiches d'un partage dans un autre (simulation par défaut).")
    p.add_argument("--hote", required=True, help="hôte SMB, tel qu'il apparaît dans les adresses smb://")
    p.add_argument("--de", default="home", help="partage à vider (défaut : home)")
    p.add_argument("--vers", default="homes/Tom", help="partage (et sous-dossier) gardé (défaut : homes/Tom)")
    p.add_argument("--appliquer", action="store_true", help="applique pour de bon (sinon : simulation)")
    p.add_argument("--attendu", type=int, help="nombre de paires annoncé par la simulation (exigé pour appliquer)")
    p.add_argument("--lot", type=int, default=LOT_DEFAUT, help=f"fiches par transaction (défaut : {LOT_DEFAUT})")
    p.add_argument("--limite", type=int, help="ne traiter que les N premières paires (essai)")
    return p


async def executer(argv: list[str], db: AsyncSession) -> str:
    a = _parser().parse_args(argv)
    if a.appliquer:
        if a.attendu is None:
            raise SystemExit("--appliquer exige --attendu N (le nombre de paires annoncé par la simulation).")
        essai = await fusionner(db, a.hote, a.de, a.vers, appliquer=False, lot=a.lot)
        await db.rollback()
        if essai.paires != a.attendu:
            raise SystemExit(f"Refusé : {essai.paires} paires trouvées, {a.attendu} attendues. "
                             "Relancer la simulation et vérifier les paramètres.")
    bilan = await fusionner(db, a.hote, a.de, a.vers, appliquer=a.appliquer, lot=a.lot, limite=a.limite)
    if a.appliquer:
        db.add(AuditEvent(acteur="cli", action="fusion_partages", cible=bilan.operation, statut="info",
                          message=f"Fusion {bilan.operation} : {bilan.retirees} fiches retirées, "
                                  f"{bilan.reecrites} adresses réécrites", detail=bilan.dict()))
        await db.commit()
        log.warning("Fusion de partages appliquée", operation=bilan.operation, retirees=bilan.retirees,
                    reecrites=bilan.reecrites, lots=bilan.lots)
    else:
        await db.rollback()
    return json.dumps(bilan.dict(), ensure_ascii=False, indent=2)


async def _main(argv: list[str]) -> str:
    from database import AsyncSessionLocal, engine
    try:
        async with AsyncSessionLocal() as db:
            return await executer(argv, db)
    finally:
        await engine.dispose()


def main() -> None:
    print(asyncio.run(_main(sys.argv[1:])))


if __name__ == "__main__":
    main()
