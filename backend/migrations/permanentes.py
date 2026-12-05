"""
Gestes de démarrage rejoués À CHAQUE démarrage (contrairement aux migrations numérotées, jouées une fois) :
tables `inv_*` de l'inventaire, amorçages de données, contrôle des colonnes des modèles.
Aucun n'est bloquant : un échec est journalisé et l'application démarre quand même.
"""
from sqlalchemy import text

import database
from logger import get_logger

log = get_logger(__name__)


async def _schema_inventaire() -> None:
    """
    Tables `inv_*` de l'inventaire (module Rangement) — PostgreSQL seulement.

    Elles ne sont pas dans les modèles ORM (cf. `models/inventaire.py`) : `create_all` ne les
    crée pas, c'est ici que ça se passe. Le backend (2 process) et le worker démarrent ensemble,
    d'où le verrou d'avis ; le catalogue est relu SOUS ce verrou, donc le deuxième arrivé
    constate que tout existe et ne rejoue rien. Comme les autres migrations à chaud, un échec
    est journalisé et reporté au prochain démarrage : il ne doit jamais empêcher de démarrer.
    """
    if not database.engine.dialect.name.startswith("postgres"):
        return
    from models.inventaire import CLE_VERROU_SCHEMA, appliquer_schema

    try:
        async with database.engine.begin() as conn:
            await conn.execute(text("SET LOCAL lock_timeout = '4s'"))
            await conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": CLE_VERROU_SCHEMA})
            jouees = await appliquer_schema(conn)
        if jouees:
            log.info("Schéma de l'inventaire créé ou complété", instructions=jouees)
    except Exception as e:  # noqa: BLE001 — non bloquant : l'inventaire attendra le prochain démarrage
        log.warning("Schéma de l'inventaire reporté (verrou/timeout)", erreur=str(e) or type(e).__name__)


async def _verifier_colonnes() -> None:
    """
    Compare les colonnes DÉCLARÉES dans les modèles à celles réellement présentes en base, et
    journalise bruyamment les manquantes.

    **Pourquoi ce contrôle existe** *(incident v1.97.0)* : `create_all` ne fait que
    `CREATE TABLE`. Ajouter une colonne à un modèle dont la table existe déjà **ne l'ajoute
    pas** — il faut un `ALTER TABLE … ADD COLUMN IF NOT EXISTS` dans une migration numérotée
    (`backend/migrations/`). L'oubli ne se voit pas au démarrage : l'application démarre normalement, et
    c'est le premier `SELECT` qui échoue, des heures plus tard, sur un écran resté sur
    « Chargement… ».

    **Aucun test ne peut attraper ça** : la suite tourne sous SQLite, où toutes les tables
    sont recréées à neuf à chaque exécution — le schéma y est donc toujours juste. Ce contrôle
    est le seul endroit où l'écart devient visible, et il l'est **à l'endroit où on regarde**,
    les logs du déploiement.

    Il ne corrige rien, volontairement : ajouter une colonne à la volée masquerait l'oubli de
    migration au lieu de le signaler.
    """
    if not database.engine.dialect.name.startswith("postgres"):
        return   # `information_schema` n'existe pas sous SQLite : rien à vérifier en test

    from models import Base

    try:
        async with database.engine.connect() as conn:
            lignes = await conn.execute(text(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema()"
            ))
            reelles: dict[str, set[str]] = {}
            for table, colonne in lignes:
                reelles.setdefault(table, set()).add(colonne)

        manquantes = [
            f"{table.name}.{colonne.name}"
            for table in Base.metadata.sorted_tables
            # Table absente = create_all s'en chargera au prochain démarrage : ce n'est pas
            # le défaut qu'on traque ici.
            if (presentes := reelles.get(table.name)) is not None
            for colonne in table.columns
            if colonne.name not in presentes
        ]
    except Exception as e:  # noqa: BLE001 — un contrôle ne doit jamais empêcher de démarrer
        log.warning("Contrôle des colonnes impossible", erreur=str(e) or type(e).__name__)
        return

    if manquantes:
        log.error(
            "COLONNES DÉCLARÉES DANS LES MODÈLES MAIS ABSENTES EN BASE — les requêtes qui les "
            "lisent échoueront. Ajouter un fichier backend/migrations/NNNN_….py "
            "(`ALTER TABLE … ADD COLUMN IF NOT EXISTS`)",
            colonnes=manquantes, nombre=len(manquantes),
        )
    else:
        log.info("Schéma vérifié : toutes les colonnes des modèles existent en base")


async def amorcages_de_demarrage() -> None:
    """Remplissages idempotents rejoués à chaque démarrage (aucun n'est bloquant)."""
    # Plan partages NAS, étape 3 : une ligne par partage déjà indexé (jamais de mise à jour, aucune fiche
    # touchée). Non bloquant : sans elle, rien ne change encore (l'étape 4 la lira).
    try:
        from services.sources_partages import remplir_depuis_index
        async with database.AsyncSessionLocal() as db:
            await remplir_depuis_index(db)
            await db.commit()
    except Exception as e:  # noqa: BLE001
        log.warning("Partages suivis non remplis depuis l'index", erreur=str(e) or type(e).__name__)

    # Copies dont l'original a quitté l'index : la plus ancienne prend sa place (aussi à chaque tick du worker).
    try:
        from services.desindexation import promouvoir_copies_orphelines
        async with database.AsyncSessionLocal() as db:
            n = await promouvoir_copies_orphelines(db)
            await db.commit()
        if n:
            log.info("Copies orphelines rattachées", copies=n)
    except Exception as e:  # noqa: BLE001
        log.warning("Copies orphelines non rattachées", erreur=str(e) or type(e).__name__)
