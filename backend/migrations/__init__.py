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

Pour changer le schéma : ajouter un fichier `NNNN_….py` ; ne JAMAIS modifier une migration déjà jouée.
"""
import importlib
import pkgutil
import re
import time
from pathlib import Path

from sqlalchemy import text

from logger import get_logger

log = get_logger(__name__)

CLE_VERROU_MIGRATIONS = 461203880   # verrou d'avis de session (461203878 = create_all ; 771038/9 = worker)
_NOM_VALIDE = re.compile(r"^\d{4}_[a-z0-9_]+$")


class MigrationReportee(Exception):
    """La migration n'a pas pu s'appliquer maintenant (verrou, timeout…) : elle sera retentée au prochain démarrage."""


def lister() -> list:
    """Modules de migration, triés par nom (donc par numéro)."""
    dossier = str(Path(__file__).resolve().parent)
    noms = sorted(m.name for m in pkgutil.iter_modules([dossier]) if _NOM_VALIDE.match(m.name))
    return [importlib.import_module(f"migrations.{nom}") for nom in noms]


async def _verrouiller(moteur):
    """Connexion dédiée (AUTOCOMMIT) portant le verrou d'avis de session (None hors PostgreSQL)."""
    if not moteur.dialect.name.startswith("postgres"):
        return None
    conn = await moteur.execution_options(isolation_level="AUTOCOMMIT").connect()
    await conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": CLE_VERROU_MIGRATIONS})   # BLOQUANT
    return conn


async def appliquer_migrations(moteur, fabrique) -> list[str]:
    """Joue les migrations en attente ; rend les noms de celles qui ont été appliquées et enregistrées."""
    from config import get_settings
    from migrations._contexte import Contexte

    postgres = moteur.dialect.name.startswith("postgres")
    ctx = Contexte(moteur, fabrique, postgres)
    appliquees: list[str] = []
    verrou = await _verrouiller(moteur)
    try:
        # Le déverrouillage doit se faire sur la MÊME connexion que le verrou (cf. job_worker, `_xact_`) :
        # elle reste donc tenue, hors pool, de bout en bout.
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
            async with fabrique() as db:
                await db.execute(text(
                    "INSERT INTO schema_migrations (nom, duree_ms, version_app) "
                    "VALUES (:n, :d, :v) ON CONFLICT (nom) DO NOTHING"),
                    {"n": module.NOM, "d": duree_ms, "v": get_settings().app_version})
                await db.commit()
            appliquees.append(module.NOM)
            log.info("Migration appliquée", migration=module.NOM, duree_ms=duree_ms)
    finally:
        if verrou is not None:
            try:
                await verrou.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CLE_VERROU_MIGRATIONS})
            finally:
                await verrou.close()
    return appliquees
