#!/usr/bin/env bash
# Banc de bout en bout du RAG ouvert aux applis (étape 4, docs/plan-rag-applis.md ; contrat docs/api-rag-applis.md).
# Pile JETABLE à préfixe propre (sessions concurrentes) : PostgreSQL éphémère + backend du code de la branche
# (2 processus, comme la prod), authentification ACTIVE, trois jetons préparés par preparer.py. Vérifie :
# 401 sans jeton · 403 perimetre_vide · étanchéité des périmètres sur /rag/passages et /rag/question ·
# /rag/perimetre · 422 hors bornes · /rag/question rend 502 sans IA (ou une réponse ancrée avec OLLAMA_URL).
# Ne touche ni la base de dev ni la prod. Usage (Git Bash, depuis la racine du dépôt) :
#   bash scripts/banc-rag-applis/lancer.sh
#   OLLAMA_URL=http://192.168.42.130:11434 bash scripts/banc-rag-applis/lancer.sh   # avec l'IA locale de PC-GAME
#   GARDER=1 bash scripts/banc-rag-applis/lancer.sh                                  # laisse la pile en place
set -euo pipefail
export MSYS_NO_PATHCONV=1

P=${PREFIXE:-verif-rag}
IMG_BACK=${IMG_BACK:-git.agesti.fr/agestitc/docflow-backend:latest}
OLLAMA=${OLLAMA_URL:-http://none:11434}
RACINE=$(cd "$(dirname "$0")/../.." && pwd -W 2>/dev/null || pwd)
BASE_URL="postgresql+asyncpg://docflow:banc@$P-pg:5432/docflow"

menage() {
  [ "${GARDER:-0}" = "1" ] && { echo "Pile conservée (préfixe $P)."; return; }
  docker rm -f "$P-api" "$P-pg" >/dev/null 2>&1 || true
  docker network rm "$P" >/dev/null 2>&1 || true
}
attendre() {   # attendre <description> <commande…>
  local quoi=$1; shift
  for _ in $(seq 1 90); do "$@" >/dev/null 2>&1 && return 0; sleep 1; done
  echo "[ÉCHEC] $quoi : délai dépassé"; exit 1
}
api() {   # api <méthode> <chemin> [jeton] [corps-json]  → écrit le corps, imprime le code HTTP
  local m=$1 c=$2 j=${3:-} d=${4:-}
  local args=(-s -o /tmp/rep.json -w '%{http_code}' -X "$m" "http://127.0.0.1:8000$c" -H 'Content-Type: application/json')
  [ -n "$j" ] && args+=(-H "Authorization: Bearer $j")
  [ -n "$d" ] && args+=(-d "$d")
  docker exec "$P-api" curl "${args[@]}"
}
ok() { echo "  [OK] $1"; }
ko() { echo "  [ÉCHEC] $1"; docker exec "$P-api" cat /tmp/rep.json 2>/dev/null | head -c 600; echo; exit 1; }
corps() { docker exec "$P-api" cat /tmp/rep.json; }

docker network create "$P" >/dev/null || { echo "Réseau $P déjà présent : pile d'une autre session ?"; exit 1; }
trap menage EXIT

docker run -d --name "$P-pg" --network "$P" --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_DB=docflow -e POSTGRES_USER=docflow -e POSTGRES_PASSWORD=banc \
  -v "$RACINE/scripts/init-db.sql:/docker-entrypoint-initdb.d/01-init.sql:ro" pgvector/pgvector:pg16 >/dev/null
attendre "PostgreSQL" docker exec "$P-pg" pg_isready -U docflow -d docflow -h 127.0.0.1

docker run -d --name "$P-api" --network "$P" --user 0 \
  -e DATABASE_URL="$BASE_URL" -e RUN_WORKER=false -e TIKA_URL=http://none:9998 -e OLLAMA_URL="$OLLAMA" \
  --tmpfs /app/storage -v "$RACINE/backend:/app" -v "$RACINE/scripts/banc-rag-applis:/banc:ro" -w /app --entrypoint uvicorn "$IMG_BACK" \
  main:app --host 0.0.0.0 --port 8000 --workers 2 >/dev/null
attendre "backend" docker exec "$P-api" curl -sf http://127.0.0.1:8000/api/version

echo "== Préparation (auth active, source, documents, jetons) =="
eval "$(docker exec -e DATABASE_URL="$BASE_URL" "$P-api" python -W ignore /banc/preparer.py)"
[ -n "${JETON_A:-}" ] && [ -n "${JETON_B:-}" ] && [ -n "${JETON_C:-}" ] || { echo "[ÉCHEC] jetons non produits"; exit 1; }
sleep 3   # les deux processus relisent les réglages toutes les 2 s
Q='{"question":"quel service publie le port 8008 ?","nb":5}'

echo "== Contrôles =="
[ "$(api POST /api/rag/passages '' "$Q")" = 401 ] && ok "sans jeton : 401" || ko "sans jeton"
code=$(api POST /api/rag/passages "$JETON_C" "$Q")
[ "$code" = 403 ] && corps | grep -q perimetre_vide && ok "jeton sans périmètre : 403 perimetre_vide" || ko "jeton C"
[ "$(api GET /api/rag/perimetre "$JETON_C")" = 200 ] && corps | grep -q '"vide": *true' && ok "GET /rag/perimetre du jeton C : vide, rendu quand même" || ko "perimetre C"
[ "$(api GET /api/rag/perimetre "$JETON_A")" = 200 ] && corps | grep -q '"partage": *1' && ok "GET /rag/perimetre du jeton A : 1 partage" || ko "perimetre A"

[ "$(api POST /api/rag/passages "$JETON_A" "$Q")" = 200 ] || ko "passages A"
corps | grep -q compose.yml && ok "A (docker) : compose.yml ressort" || ko "A : compose.yml attendu"
corps | grep -q paie-novembre && ko "A : la paie du home est SORTIE" || ok "A : rien du partage homes"
[ "$(api POST /api/rag/passages "$JETON_B" "$Q")" = 200 ] || ko "passages B"
corps | grep -q compose.yml && ko "B : compose.yml est sorti du périmètre homes/tom" || ok "B (homes/tom) : rien du partage docker"
[ "$(api POST /api/rag/passages "$JETON_A" '{"question":"ab"}')" = 422 ] && ok "question trop courte : 422" || ko "422 attendu"
[ "$(api POST /api/rag/question "$JETON_A" '{"question":"quel service publie le port 8008 ?","nb":9}')" = 422 ] && ok "nb 9 sur /rag/question : 422" || ko "422 attendu (nb)"

code=$(api POST /api/rag/question "$JETON_A" "$Q")
if [ "$OLLAMA" = "http://none:11434" ]; then
  [ "$code" = 502 ] && corps | grep -q passages && ok "/rag/question sans IA : 502, renvoi vers /rag/passages" || ko "502 attendu (code $code)"
else
  [ "$code" = 200 ] && corps | grep -q '"ancree": *true' && ok "/rag/question avec IA : réponse ancrée" || ko "200 ancrée attendu (code $code)"
  corps | grep -q paie-novembre && ko "/rag/question A : source hors périmètre" || ok "/rag/question A : sources dans le périmètre"
fi
code=$(api POST /api/rag/question "$JETON_B" '{"question":"quel est le port de Foulée ?","nb":3}')
[ "$code" = 200 ] && corps | grep -q '"ancree": *false' && ok "B : question hors de son périmètre → ancree false, sans appel IA" || ko "ancree false attendu (code $code)"

n=$(docker exec "$P-pg" psql -U docflow -d docflow -tAq -c "SELECT count(*) FROM rag_questions WHERE origine='rag_applis' AND auteur LIKE 'jeton:%'")
[ "${n:-0}" -ge 4 ] && ok "journal : $n questions d'origine rag_applis signées jeton:<nom>" || ko "journal attendu"
echo "BANC VERT."
