"""
Migrations de schéma numérotées — remplacent le gros bloc de `database.init_db` et Alembic.

Un fichier = une migration : `backend/migrations/NNNN_description.py`, qui expose
    NOM                 — le nom du fichier, sans `.py` (clé dans la table `schema_migrations`) ;
    DESCRIPTION         — une ligne ;
    POSTGRES_SEULEMENT  — True : ignorée (et NON enregistrée) sous SQLite ;
    async def appliquer(ctx) — `ctx` est un `migrations._contexte.Contexte`.

Le lanceur (`appliquer_migrations`) joue, dans l'ordre lexicographique, celles qui ne sont pas encore dans
`schema_migrations`, sous un verrou d'avis de SESSION tenu sur une connexion dédiée (un seul processus à la
fois : 2 API + le worker démarrent ensemble). Une migration qui réussit est enregistrée. Une qui échoue —
`MigrationReportee` (verrou non obtenu, timeout) ou toute autre exception — n'est PAS enregistrée : elle est
journalisée, on passe à la suivante, et elle est rejouée au démarrage suivant. Chaque migration doit donc
être idempotente et lire le catalogue avant d'agir (aucun verrou exclusif inutile sur les tables chaudes).

Les migrations sont INDÉPENDANTES : une qui échoue n'empêche pas les suivantes ; une migration qui dépend
d'une précédente teste son prérequis.

Pour changer le schéma : ajouter un fichier `NNNN_….py` ; ne JAMAIS modifier une migration déjà jouée.
`scripts/init-db.sql` ne crée plus que les extensions (étape 14 bis) : tables, index, déclencheurs et CHECK viennent
de `create_all` et de ce dossier (0015 reprend ce que seul l'ancien script créait).
"""
import asyncio
import importlib
import pkgutil
import re
import time
from pathlib import Path

from sqlalchemy import text

from logger import get_logger

log = get_logger(__name__)

CLE_VERROU_MIGRATIONS = 461203880   # verrou d'avis de session (461203878 = create_all ; 771038/9 = worker)
ATTENTE_VERROU_S = 150.0   # sous le start_period de 180 s du backend (docker-compose)
PAS_VERROU_S = 1.0
_NOM_VALIDE = re.compile(r"^\d{4}_[a-z0-9_]+$")


class MigrationReportee(Exception):
    """La migration n'a pas pu s'appliquer maintenant (verrou, timeout…) : elle sera retentée au prochain démarrage."""


def lister() -> list:
    """Modules de migration, triés par nom (donc par numéro). Une ImportError dans un module de migration fait
    échouer `init_db` : échec rapide voulu, mieux qu'un schéma à moitié migré."""
    dossier = str(Path(__file__).resolve().parent)
    noms = sorted(m.name for m in pkgutil.iter_modules([dossier]) if _NOM_VALIDE.match(m.name))
    return [importlib.import_module(f"migrations.{nom}") for nom in noms]


async def _prendre_verrou(conn) -> bool:
    """`pg_try_advisory_lock` en boucle (1 s) jusqu'à `ATTENTE_VERROU_S` : un processus coincé ne bloque pas
    les autres indéfiniment. Rend False si le verrou n'est pas obtenu à temps."""
    fin = time.monotonic() + ATTENTE_VERROU_S
    while True:
        if (await conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": CLE_VERROU_MIGRATIONS})).scalar():
            return True
        if time.monotonic() >= fin:
            return False
        await asyncio.sleep(PAS_VERROU_S)


async def appliquer_migrations(moteur, fabrique) -> list[str]:
    """Joue les migrations en attente ; rend les noms de celles qui ont été appliquées et enregistrées.
    Rend [] sans rien jouer si le verrou global reste tenu par un autre processus au-delà de
    `ATTENTE_VERROU_S` (l'application démarre quand même : la base est à jour, ou le sera au démarrage suivant)."""
    from config import get_settings
    from migrations._contexte import Contexte

    postgres = moteur.dialect.name.startswith("postgres")
    ctx = Contexte(moteur, fabrique, postgres)
    appliquees: list[str] = []
    verrou = None          # connexion dédiée qui porte le verrou de session (hors pool, de bout en bout)
    verrou_pris = False
    try:
        if postgres:
            verrou = await moteur.execution_options(isolation_level="AUTOCOMMIT").connect()
            verrou_pris = await _prendre_verrou(verrou)
            if not verrou_pris:
                log.warning("Migrations sautées, verrou tenu par un autre processus", delai_s=ATTENTE_VERROU_S)
                return []
        async with fabrique() as db:
            deja = {n for (n,) in await db.execute(text("SELECT nom FROM schema_migrations"))}
        for module in lister():
            if module.NOM in deja or (module.POSTGRES_SEULEMENT and not postgres):
                continue
            await ctx.catalogue()
            debut = time.monotonic()
            try:
                await module.appliquer(ctx)
            except Exception as e:  # noqa: BLE001 — jamais bloquant : rejouée au prochain démarrage
                log.warning("Migration reportée", migration=module.NOM,
                            raison=("verrou/timeout" if isinstance(e, MigrationReportee) else "erreur"),
                            erreur=str(e) or type(e).__name__)
                continue
            duree_ms = int((time.monotonic() - debut) * 1000)
            try:
                async with fabrique() as db:
                    await db.execute(text(
                        "INSERT INTO schema_migrations (nom, duree_ms, version_app) "
                        "VALUES (:n, :d, :v) ON CONFLICT (nom) DO NOTHING"),
                        {"n": module.NOM, "d": duree_ms, "v": get_settings().app_version})
                    await db.commit()
            except Exception as e:  # noqa: BLE001 — appliquée mais non enregistrée : simplement rejouée (idempotente)
                log.warning("Migration appliquée mais non enregistrée", migration=module.NOM,
                            erreur=str(e) or type(e).__name__)
                continue
            appliquees.append(module.NOM)
            log.info("Migration appliquée", migration=module.NOM, duree_ms=duree_ms)
    finally:
        if verrou is not None:
            try:
                if verrou_pris:
                    # Le déverrouillage doit se faire sur la MÊME connexion que le verrou.
                    await verrou.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CLE_VERROU_MIGRATIONS})
            except Exception:  # noqa: BLE001 — jamais rendre au pool une connexion qui tient encore le verrou
                await verrou.invalidate()
            finally:
                await verrou.close()
    return appliquees
