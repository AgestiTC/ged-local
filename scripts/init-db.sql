-- Amorce des bases neuves : UNIQUEMENT les extensions PostgreSQL.
--
-- Le schéma (tables, colonnes, index, déclencheurs, contraintes CHECK) n'est plus créé ici : il est tenu
-- par les modèles SQLAlchemy (`Base.metadata.create_all`) et par `backend/migrations/` (0001 à 0015),
-- que `database.init_db()` joue à chaque démarrage du backend. Une base neuve initialisée avec ce seul
-- script donne le même schéma qu'avant (vérifié par un `pg_dump --schema-only` comparé, étape 14 bis ;
-- ce que seul l'ancien script créait vit désormais dans la migration 0015). Test :
-- `backend/tests/test_migrations.py::test_postgres_base_vide_sans_init_db_sql`.
--
-- Les extensions restent ici parce que `CREATE EXTENSION` demande un rôle privilégié, ce que le rôle
-- applicatif n'est pas toujours (`init_db` les crée aussi, et s'en passe si elles existent déjà).
-- `uuid-ossp` n'est plus créée : aucun code n'appelle `uuid_generate_*` (`gen_random_uuid()` est natif).

CREATE EXTENSION IF NOT EXISTS vector;          -- pgvector : recherche sémantique
CREATE EXTENSION IF NOT EXISTS pg_trgm;         -- trigrammes : recherche par nom
