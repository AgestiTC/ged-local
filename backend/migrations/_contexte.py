"""
Contexte passé à chaque migration : moteur, fabrique de sessions, catalogue lu avant d'agir, et les
quelques gestes de DDL « sûrs » (verrou court, report au lieu de blocage, filtre de l'existant).

⚠️ Chaque `ALTER TABLE … ADD COLUMN/CONSTRAINT`, MÊME quand c'est un no-op (déjà là), prend un verrou
ACCESS EXCLUSIVE. Si le WORKER est chargé (écritures continues sur jobs/documents), ce verrou n'est jamais
accordé → le DÉMARRAGE se bloquerait indéfiniment (incident déploiement 1.56.0). Parade : `lock_timeout`
court + transaction ISOLÉE → si le verrou n'est pas obtenu, on LÈVE `MigrationReportee` (rien n'est
enregistré, la migration repassera à un démarrage moins chargé) au lieu de bloquer l'application.
"""
import re

from sqlalchemy import text

from database import deja_applique, garantir_colonnes
from logger import get_logger
from migrations import MigrationReportee

log = get_logger(__name__)


class Contexte:
    """Moteur, fabrique de sessions, catalogue lu avant d'agir et gestes de DDL sûrs (cf. docstring du module)."""

    def __init__(self, moteur, fabrique, postgres: bool) -> None:
        self.moteur = moteur
        self.fabrique = fabrique
        self.postgres = postgres
        self.colonnes: set[tuple[str, str]] = set()   # (table, colonne) existantes
        self.index: set[str] = set()                  # noms d'index existants
        self.lisible = True                           # False si la dernière lecture du catalogue a échoué

    async def catalogue(self) -> None:
        """Relit ce qui existe DÉJÀ (aucun verrou) : sans ce filtre, ~60 `ADD COLUMN IF NOT EXISTS` — tous des
        no-op depuis longtemps — demandaient chacun un verrou exclusif (backend > 30 s à démarrer, 09/10/2026)."""
        self.colonnes, self.index = set(), set()
        self.lisible = True
        if not self.postgres:
            return
        try:
            async with self.moteur.connect() as conn:
                self.colonnes = {(t, c) for t, c in await conn.execute(text(
                    "SELECT table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema()"))}
                self.index = {r[0] for r in await conn.execute(text(
                    "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"))}
        except Exception as e:  # noqa: BLE001 — catalogue illisible : on rejoue tout, comme avant
            self.lisible = False
            log.warning("Catalogue illisible — migrations rejouées sans filtre", erreur=str(e) or type(e).__name__)

    async def ddl(self, sqls: list[str], *, timeout: str = "4s") -> None:
        """Les instructions NON déjà appliquées, dans UNE transaction sous `lock_timeout`. Lève `MigrationReportee`."""
        if not re.fullmatch(r"\d+(ms|s)", timeout):
            raise ValueError(f"délai de verrou invalide : {timeout!r}")
        sqls = [s for s in sqls if not deja_applique(s, self.colonnes, self.index)]
        if not sqls:
            return
        try:
            async with self.moteur.begin() as conn:
                await conn.execute(text(f"SET LOCAL lock_timeout = '{timeout}'"))
                for sql in sqls:
                    await conn.execute(text(sql))
        except Exception as e:  # noqa: BLE001
            raise MigrationReportee(f"{str(e) or type(e).__name__} (ddl : {sqls[0][:70]})") from e

    async def ddl_unitaires(self, sqls: list[str], *, timeout: str = "4s") -> None:
        """Une transaction PAR instruction : le report de l'une n'empêche pas les autres. Les échecs sont
        collectés puis levés ensemble à la fin."""
        echecs: list[str] = []
        for sql in sqls:
            try:
                await self.ddl([sql], timeout=timeout)
            except MigrationReportee as e:
                echecs.append(str(e))
        if echecs:
            raise MigrationReportee(f"{len(echecs)} instruction(s) reportée(s) : {echecs[0]}")

    async def check_conforme(self, table: str, nom: str, valeurs: tuple[str, ...]) -> bool:
        """La contrainte CHECK `nom` existe-t-elle avec EXACTEMENT ces valeurs ? (sinon on la refait)"""
        try:
            async with self.moteur.connect() as conn:
                definition = (await conn.execute(text(
                    "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                    "JOIN pg_class t ON t.oid = c.conrelid "
                    "WHERE c.conname = :n AND t.relname = :t AND t.relnamespace = current_schema()::regnamespace"
                ), {"n": nom, "t": table})).scalar()
        except Exception:  # noqa: BLE001 — catalogue illisible (autre moteur) : on rejoue
            return False
        return definition is not None and set(re.findall(r"'([^']+)'", definition)) == set(valeurs)

    async def garantir(self, table: str, colonnes: dict[str, str]) -> None:
        """`database.garantir_colonnes` (catalogue, un seul ALTER, nouveaux essais) ; lève si les colonnes manquent encore."""
        if not await garantir_colonnes(table, colonnes, moteur=self.moteur):
            raise MigrationReportee(f"colonnes non ajoutées à {table} : {sorted(colonnes)}")
