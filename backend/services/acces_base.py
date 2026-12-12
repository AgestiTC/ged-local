"""
Le filtre dans la base — plan docs/plan-acces-par-dossier.md, étape 3 (12/12/2026, décision D4)
================================================================================================
Ce qu'une personne non administratrice voit des documents est décidé par POSTGRESQL, pas par chaque
route : une route oubliée ne peut pas montrer un document fermé.

- Le compte de l'application est superutilisateur (image Postgres) et un superutilisateur ignore toute
  politique RLS. Une requête d'un utilisateur ou d'un enfant endosse donc, pour chaque transaction,
  le rôle restreint `matotheque_lecteur` (sans connexion, sans BYPASSRLS) et pose
  `matotheque.utilisateur` = son identifiant (`SET LOCAL` : la fin de la transaction efface tout).
- Administrateurs, worker, automates : aucun changement de rôle, tout reste visible, rien ne change.
- La visibilité (`TABLES_PROTEGEES`) : dossier ouvert (lui ou dessous), catégorie IA ouverte, ou
  document ouvert un par un — même règle que `services.acces_ouvertures.condition_visible`.

Fermé par défaut : tant que `installer()` n'a pas VÉRIFIÉ que chaque table est protégée (`pret()`), le
middleware refuse les personnes non administratrices (503) au lieu de les laisser passer sans filtre.
"""
from __future__ import annotations

from contextvars import ContextVar

from sqlalchemy import event, text
from sqlalchemy.orm import Session

from logger import get_logger

log = get_logger(__name__)

ROLE_LECTEUR = "matotheque_lecteur"
PARAMETRE = "matotheque.utilisateur"

_QUI = f"nullif(current_setting('{PARAMETRE}', true), '')::uuid"

#: Condition de visibilité, par table. Toutes reposent sur `matotheque_docs_visibles()` : l'ensemble des
#: documents visibles, calculé UNE fois par requête (sous-plan haché), puis sondé ligne à ligne. Mesuré le
#: 12/12 sur 500 000 fiches : une condition évaluée par ligne (fonction, ou EXISTS corrélé) coûtait de 1 à
#: 33 s par page ; ce calcul passe par l'index du chemin (`idx_documents_chemin_motif`, text_pattern_ops).
#: `acces_ouvertures` : chacun ne lit (et n'écrit) que les siennes.
_DOC_VISIBLE = "{} IN (SELECT matotheque_docs_visibles())"
TABLES_PROTEGEES: tuple[tuple[str, str], ...] = (
    ("acces_ouvertures", f"utilisateur_id = {_QUI}"),
    ("documents", _DOC_VISIBLE.format("id")),
    ("metadonnees_ia", _DOC_VISIBLE.format("document_id")),
    ("embeddings", _DOC_VISIBLE.format("document_id")),
    ("versions", _DOC_VISIBLE.format("document_id")),
    ("faits_documents", _DOC_VISIBLE.format("document_id")),
    ("document_links", " AND ".join(_DOC_VISIBLE.format(c) for c in ("source_document_id", "cible_document_id"))),
)
#: Nom VERSIONNÉ : changer une condition = changer ce suffixe ; `installer()` retire alors les anciennes.
PREFIXE_POLITIQUE = "matotheque_visibilite"
POLITIQUE = f"{PREFIXE_POLITIQUE}_v1"

#: L'identifiant de la personne de la requête en cours (None = administrateur, worker, automate).
perimetre: ContextVar[str | None] = ContextVar("matotheque_perimetre", default=None)

_pret = False


def pret() -> bool:
    """Le filtre est-il installé ET vérifié dans ce processus ?"""
    return _pret


def personnes_refusees() -> bool:
    """Faut-il refuser les personnes non administratrices ? Oui sous PostgreSQL tant que le filtre n'est
    pas vérifié — décidé d'après l'URL de la base, pas d'après `installer()` : un démarrage qui n'aurait
    jamais appelé `installer()` reste FERMÉ. (SQLite des tests : pas de RLS, rien à refuser.)"""
    from config import get_settings
    return get_settings().database_url.startswith("postgres") and not _pret


# --------------------------------------------------------------------------- #
# Installation (au démarrage, idempotente)                                    #
# --------------------------------------------------------------------------- #
# SECURITY DEFINER : elle lit documents, métadonnées et ouvertures sans repasser par les politiques (sinon
# boucle documents → fonction → documents). `ROWS 1000` : l'estimation qui fait choisir au planificateur un
# sous-plan HACHÉ (sans elle, il relit l'ensemble pour chaque ligne). Dossier : l'intervalle
# [valeur/, valeur0) — « 0 » suit « / » dans l'ordre des octets — sert de préfixe indexable.
_FONCTIONS = (
    f"""CREATE OR REPLACE FUNCTION matotheque_docs_visibles() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public ROWS 1000 AS $$
  SELECT d.id FROM acces_ouvertures o
  JOIN documents d ON d.chemin = o.valeur
                   OR (d.chemin ~>=~ (o.valeur || '/') AND d.chemin ~<~ (o.valeur || '0'))
  WHERE o.utilisateur_id = {_QUI} AND o.type = 'dossier'
  UNION
  SELECT m.document_id FROM acces_ouvertures o
  JOIN metadonnees_ia m ON m.categorie = o.valeur
  WHERE o.utilisateur_id = {_QUI} AND o.type = 'categorie'
  UNION
  SELECT o.valeur::uuid FROM acces_ouvertures o
  WHERE o.utilisateur_id = {_QUI} AND o.type = 'document'
$$""",
    "REVOKE ALL ON FUNCTION matotheque_docs_visibles() FROM PUBLIC",
    f"GRANT EXECUTE ON FUNCTION matotheque_docs_visibles() TO {ROLE_LECTEUR}",
)

# Tables et séquences existantes : seulement celles qui n'ont pas encore les droits (une fois, au premier
# démarrage ; `has_*_privilege` à plusieurs droits répond « l'un d'eux », d'où un test par droit) — pas de GRANT rejoué sur une centaine de tables à chaque démarrage, ni deux processus qui
# s'y croisent. Les tables créées ensuite par ce compte héritent des privilèges par défaut ci-dessous.
_SANS_DROITS = f"""
SELECT format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE %I TO {ROLE_LECTEUR}', c.relname)
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm')
  AND NOT (has_table_privilege('{ROLE_LECTEUR}', c.oid, 'SELECT') AND has_table_privilege('{ROLE_LECTEUR}', c.oid, 'INSERT')
           AND has_table_privilege('{ROLE_LECTEUR}', c.oid, 'UPDATE') AND has_table_privilege('{ROLE_LECTEUR}', c.oid, 'DELETE'))
UNION ALL
SELECT format('GRANT USAGE, SELECT, UPDATE ON SEQUENCE %I TO {ROLE_LECTEUR}', c.relname)
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'S'
  AND NOT (has_sequence_privilege('{ROLE_LECTEUR}', c.oid, 'USAGE') AND has_sequence_privilege('{ROLE_LECTEUR}', c.oid, 'SELECT')
           AND has_sequence_privilege('{ROLE_LECTEUR}', c.oid, 'UPDATE'))"""
_DROITS = (
    f"GRANT USAGE ON SCHEMA public TO {ROLE_LECTEUR}",
    f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {ROLE_LECTEUR}",
    f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {ROLE_LECTEUR}",
)


async def installer(engine) -> bool:
    """Rôle, droits, fonctions, politiques : crée ce qui manque, puis VÉRIFIE. Rend `pret()`.

    Les gestes qui verrouillent une table chaude (ENABLE RLS, CREATE POLICY) ne sont joués que s'ils
    manquent, sous un `lock_timeout` court : un échec est retenté au démarrage suivant — et, d'ici là,
    les personnes non administratrices sont refusées (fermé par défaut)."""
    global _pret
    _pret = False
    if not engine.dialect.name.startswith("postgres"):
        return False
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(461203881)"))
            await conn.execute(text("SET LOCAL lock_timeout = '5s'"))
            if not (await conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"),
                                       {"r": ROLE_LECTEUR})).first():
                await conn.execute(text(f"CREATE ROLE {ROLE_LECTEUR} NOLOGIN NOBYPASSRLS"))
            # `SET LOCAL ROLE` exige d'en être membre (inutile pour un superutilisateur, sans effet nuisible).
            await conn.execute(text(f"GRANT {ROLE_LECTEUR} TO CURRENT_USER"))
            # Droits sur TOUTES les tables (la requête d'une personne touche aussi sessions, journal, cloche…) ;
            # les tables créées plus tard par ce compte en héritent.
            manquants = (await conn.execute(text(_SANS_DROITS))).scalars().all()
            for sql in (*_DROITS, *manquants, *_FONCTIONS):
                await conn.execute(text(sql))
            for table, condition in TABLES_PROTEGEES:
                if not (await conn.execute(text(
                        "SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass(:t)"), {"t": table})).scalar():
                    await conn.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
                noms = set((await conn.execute(text(
                    "SELECT policyname FROM pg_policies WHERE tablename = :t AND policyname LIKE :p"),
                    {"t": table, "p": PREFIXE_POLITIQUE + "%"})).scalars())
                for ancienne in sorted(noms - {POLITIQUE}):      # condition d'une version précédente
                    await conn.execute(text(f'DROP POLICY "{ancienne}" ON {table}'))
                if POLITIQUE not in noms:
                    await conn.execute(text(
                        f"CREATE POLICY {POLITIQUE} ON {table} FOR ALL TO {ROLE_LECTEUR} "
                        f"USING ({condition}) WITH CHECK ({condition})"))
        _pret = await verifier(engine)
    except Exception as exc:  # noqa: BLE001 — fermé par défaut : on journalise, les non-admins sont refusés
        log.error("Filtre d'accès dans la base NON installé : personnes non administratrices refusées",
                  erreur=str(exc) or type(exc).__name__)
        _pret = False
    if _pret:
        log.info("Filtre d'accès dans la base en place", tables=len(TABLES_PROTEGEES))
    return _pret


async def verifier(engine) -> bool:
    """Chaque table protégée a la RLS active et sa politique ; le rôle existe sans BYPASSRLS ni super."""
    async with engine.connect() as conn:
        role = (await conn.execute(text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = :r"),
                                   {"r": ROLE_LECTEUR})).first()
        if role is None or role.rolsuper or role.rolbypassrls:
            return False
        for table, _ in TABLES_PROTEGEES:
            ok = (await conn.execute(text(
                "SELECT c.relrowsecurity AND EXISTS (SELECT 1 FROM pg_policies p WHERE p.tablename = :t "
                "AND p.policyname = :p) FROM pg_class c WHERE c.oid = to_regclass(:t)"),
                {"t": table, "p": POLITIQUE})).scalar()
            if not ok:
                return False
    return True


# --------------------------------------------------------------------------- #
# À chaque transaction : endosser le rôle restreint pour une personne         #
# --------------------------------------------------------------------------- #
def _apres_debut(session, transaction, connection) -> None:
    qui = perimetre.get()
    if qui is None or not connection.dialect.name.startswith("postgres"):
        return
    connection.exec_driver_sql(f"SET LOCAL ROLE {ROLE_LECTEUR}")
    connection.execute(text("SELECT set_config(:p, :v, true)"), {"p": PARAMETRE, "v": qui})


def installer_ecouteur() -> None:
    """Toute session ORM (requêtes, services) : idempotent."""
    if not event.contains(Session, "after_begin", _apres_debut):
        event.listen(Session, "after_begin", _apres_debut)
