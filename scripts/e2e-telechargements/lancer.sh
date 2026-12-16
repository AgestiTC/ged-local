#!/usr/bin/env bash
# Banc de bout en bout TÉLÉCHARGEMENTS (étape 8, docs/plan-integration-lycostorrent-seedmover.md). Pile JETABLE, préfixe
# propre : PostgreSQL éphémère, faux SeedMover + faux lycostorrent (bibliothèque standard), backend de la branche
# (2 processus, comme la prod) + worker séparé (relève accélérée, worker_banc.py). Pas d'IA (en pause).
# Ne touche ni la base de dev ni la prod. Usage (Git Bash) :  bash scripts/e2e-telechargements/lancer.sh
#   (GARDER=1 = pile conservée ; PORT_API=18341 = API joignable du poste ; IMG_BACK=… autre image)
set -euo pipefail
export MSYS_NO_PATHCONV=1

P=${PREFIXE:-verif-telech-e2e}
IMG=${IMG_BACK:-git.agesti.fr/agestitc/docflow-backend:1.346.0}
RACINE=$(cd "$(dirname "$0")/../.." && pwd -W 2>/dev/null || pwd)

menage() {
  [ "${GARDER:-0}" = "1" ] && { echo "Pile conservée (préfixe $P)."; return; }
  docker rm -f "$P-client" "$P-worker" "$P-api" "$P-faux" "$P-pg" >/dev/null 2>&1 || true
  docker volume rm "$P-storage" >/dev/null 2>&1 || true
  docker network rm "$P" >/dev/null 2>&1 || true
}
attendre() {
  local quoi=$1; shift
  for _ in $(seq 1 90); do "$@" >/dev/null 2>&1 && return 0; sleep 1; done
  echo "[ÉCHEC] $quoi : délai dépassé"; docker logs --tail 40 "$P-api" 2>&1 || true; exit 1
}
sql() { docker exec "$P-pg" psql -U docflow -d docflow -tAq -v ON_ERROR_STOP=1 -c "$1"; }
py() { docker run --rm --entrypoint python "$IMG" -c "$1"; }
session() {   # session <identifiant> <rôle> → jeton du cookie (compte et session créés en base)
  local jeton empreinte qui
  jeton=$(py "import secrets; print(secrets.token_urlsafe(32))")
  empreinte=$(printf '%s' "$jeton" | sha256sum | cut -d' ' -f1)
  qui=$(sql "INSERT INTO utilisateurs (id, emetteur, sub, identifiant, nom, role, bloque, premiere_connexion, derniere_connexion)
             VALUES (gen_random_uuid(), '', 'sub-$1', '$1', 'Compte $1', '$2', false, now(), now()) RETURNING id" | head -1)
  sql "INSERT INTO sessions_auth (id, utilisateur_id, creee, derniere_activite, expire_max)
       VALUES ('$empreinte', '$qui', now(), now(), now() + interval '1 day')" >/dev/null
  echo "$jeton"
}

# Réseau propre à CE banc : s'il existe déjà, c'est la pile d'un autre — on s'arrête.
docker network create "$P" >/dev/null || { echo "Réseau $P déjà présent : pile d'une autre session ?"; exit 1; }
trap menage EXIT
docker volume create "$P-storage" >/dev/null   # partagé par l'API et le worker, comme en prod
docker run --rm --user 0 -v "$P-storage:/s" --entrypoint chown "$IMG" 10001 /s

docker run -d --name "$P-pg" --network "$P" --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_DB=docflow -e POSTGRES_USER=docflow -e POSTGRES_PASSWORD=e2e \
  -v "$RACINE/scripts/init-db.sql:/docker-entrypoint-initdb.d/01-init.sql:ro" pgvector/pgvector:pg16 >/dev/null
# Un seul processus, deux noms sur le réseau du banc (IP privée du réseau docker = « réseau local » pour Matothèque).
docker run -d --name "$P-faux" --network "$P" --network-alias seedmover --network-alias lyco \
  -v "$RACINE/scripts/e2e-telechargements:/e2e:ro" --entrypoint python "$IMG" /e2e/faux_services.py >/dev/null
attendre "PostgreSQL" docker exec "$P-pg" pg_isready -U docflow -d docflow -h 127.0.0.1

CLE=$(py "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
COMMUN=(--network "$P" -e DATABASE_URL="postgresql+asyncpg://docflow:e2e@$P-pg:5432/docflow" -e RUN_WORKER=false
        -e SECRET_KEY="$CLE" -e TIKA_URL=http://none:9998 -e OLLAMA_URL=http://none:11434
        -v "$RACINE/backend:/app" -v "$P-storage:/app/storage" -w /app)
docker run -d --name "$P-api" ${PORT_API:+-p "$PORT_API:8000"} --network-alias backend "${COMMUN[@]}" --entrypoint uvicorn "$IMG" \
  main:app --host 0.0.0.0 --port 8000 --workers 2 >/dev/null
attendre "backend" docker exec "$P-api" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/version')"
attendre "faux services" docker exec "$P-api" python -c "import urllib.request; urllib.request.urlopen('http://seedmover:8780/banc/etat'); urllib.request.urlopen('http://lyco:5002/banc/etat')"

ADMIN=$(session e2e admin)
MEMBRE=$(session e2e-membre utilisateur)
sql "INSERT INTO config (cle, valeur) VALUES ('ia_pause','1'), ('auth_active','true')
     ON CONFLICT (cle) DO UPDATE SET valeur = EXCLUDED.valeur" >/dev/null
docker run -d --name "$P-worker" "${COMMUN[@]}" -v "$RACINE/scripts/e2e-telechargements:/e2e:ro" \
  --entrypoint python "$IMG" /e2e/worker_banc.py >/dev/null
sleep 3   # chaque processus relit la config au plus toutes les 2 s

docker run --rm --name "$P-client" --network "$P" -e COOKIE="$ADMIN" -e COOKIE_MEMBRE="$MEMBRE" \
  -v "$RACINE/scripts/e2e-telechargements:/e2e:ro" --entrypoint python "$IMG" -W ignore /e2e/parcours_telechargements.py \
  || { docker logs --tail 60 "$P-worker"; docker logs --tail 40 "$P-api"; exit 1; }
echo "BANC VERT."
