#!/usr/bin/env bash
# Banc de bout en bout RANGEMENT + MAILS (étape 19, docs/plan-integration-rangement-mails.md).
# Pile JETABLE, préfixe propre (sessions concurrentes) : PostgreSQL éphémère, GreenMail (IMAP/SMTP
# en TLS auto-signé), backend du code de la branche (2 processus, comme la prod) + worker séparé
# (seul lui relève les boîtes), bac à sable de fichiers dans un volume docker. Pas d'IA : Ollama et
# Tika pointent nulle part, l'IA est en pause.
# Ne touche ni la base de dev ni la prod. Usage (Git Bash, depuis la racine du dépôt) :
#   bash scripts/e2e-modules/lancer.sh                  # les deux parcours, puis ménage
#   SEUL=rangement bash scripts/e2e-modules/lancer.sh   # (ou SEUL=mails)
#   GARDER=1 bash scripts/e2e-modules/lancer.sh         # laisse la pile en place pour inspection
set -euo pipefail
export MSYS_NO_PATHCONV=1

P=${PREFIXE:-verif-e19}
IMG_BACK=${IMG_BACK:-git.agesti.fr/agestitc/docflow-backend:latest}
IMG_MAIL=${IMG_MAIL:-greenmail/standalone:2.1.2}
SEUL=${SEUL:-}
RACINE=$(cd "$(dirname "$0")/../.." && pwd -W 2>/dev/null || pwd)
BASE_URL="postgresql+asyncpg://docflow:e2e@$P-pg:5432/docflow"

menage() {
  [ "${GARDER:-0}" = "1" ] && { echo "Pile conservée (préfixe $P)."; return; }
  docker rm -f "$P-client" "$P-worker" "$P-api" "$P-mail" "$P-pg" >/dev/null 2>&1 || true
  docker volume rm "$P-media" "$P-docs" >/dev/null 2>&1 || true
  docker network rm "$P" >/dev/null 2>&1 || true
}
attendre() {   # attendre <description> <commande…>
  local quoi=$1; shift
  for _ in $(seq 1 90); do "$@" >/dev/null 2>&1 && return 0; sleep 1; done
  echo "[ÉCHEC] $quoi : délai dépassé"; exit 1
}
sql() { docker exec "$P-pg" psql -U docflow -d docflow -tAq -v ON_ERROR_STOP=1 -c "$1"; }

# Réseau propre à CE banc : s'il existe déjà, c'est la pile d'un autre — on s'arrête.
docker network create "$P" >/dev/null || { echo "Réseau $P déjà présent : pile d'une autre session ?"; exit 1; }
trap menage EXIT

# Bac à sable du rangement (même jeu que tests/test_rangement_lots.py) + racine documents, uid 10001.
docker volume create "$P-media" >/dev/null
docker volume create "$P-docs" >/dev/null
docker run --rm --user 0 -v "$P-media:/mnt/media" -v "$P-docs:/docs" --entrypoint sh "$IMG_BACK" -c '
  set -e; cd /mnt/media; mkdir -p "media/Films/Le Film (2020)" media/Series/Autre media/Ebook
  head -c 500 /dev/zero > "media/Films/Le Film (2020)/film.mkv"
  head -c 300 /dev/zero > media/Films/Dark.S01E01.mkv
  head -c 300 /dev/zero > media/Series/Autre/e.mkv
  head -c 50  /dev/zero > media/Ebook/livre.epub
  head -c 40  /dev/zero > media/roman.epub
  head -c 70  /dev/zero > media/setup.exe
  mkdir -p /docs/mails; chown -R 10001 /mnt/media /docs'

docker run -d --name "$P-pg" --network "$P" --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_DB=docflow -e POSTGRES_USER=docflow -e POSTGRES_PASSWORD=e2e \
  -v "$RACINE/scripts/init-db.sql:/docker-entrypoint-initdb.d/01-init.sql:ro" pgvector/pgvector:pg16 >/dev/null
docker run -d --name "$P-mail" --network "$P" --network-alias greenmail \
  -e GREENMAIL_OPTS="-Dgreenmail.setup.test.all -Dgreenmail.hostname=0.0.0.0 -Dgreenmail.users=e2e:secret-e2e@mato.test,bob:secret-e2e@mato.test" \
  "$IMG_MAIL" >/dev/null
attendre "PostgreSQL" docker exec "$P-pg" pg_isready -U docflow -d docflow -h 127.0.0.1

# Même clé Fernet pour l'API et le worker (sinon le worker ne déchiffre pas le mot de passe de la boîte).
CLE=$(docker run --rm --entrypoint python "$IMG_BACK" -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
COMMUN=(--network "$P" -e DATABASE_URL="$BASE_URL" -e RUN_WORKER=false -e SECRET_KEY="$CLE"
        -e TIKA_URL=http://none:9998 -e OLLAMA_URL=http://none:11434 -e DOCUMENTS_ROOT=/docs
        --tmpfs /app/storage:uid=10001 -v "$P-docs:/docs" -v "$RACINE/backend:/app" -w /app)

docker run -d --name "$P-api" --network-alias backend "${COMMUN[@]}" --entrypoint uvicorn "$IMG_BACK" \
  main:app --host 0.0.0.0 --port 8000 --workers 2 >/dev/null
attendre "backend" docker exec "$P-api" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/version')"

# IA en pause (aucun lot GPU ne vient réécrire une pièce pendant qu'on la range), pas de relève auto.
# GreenMail est sur le réseau du banc (adresse privée) : le garde réseau des serveurs mail (06/12) le refuse
# sans la liste blanche LAN `reseau_hotes_autorises` — le même réglage que pour un serveur mail de la maison.
sql "INSERT INTO config (cle, valeur) VALUES ('ia_pause','1'), ('mail_releve_minutes','0'), ('reseau_hotes_autorises','greenmail')
     ON CONFLICT (cle) DO UPDATE SET valeur = EXCLUDED.valeur" >/dev/null

docker run -d --name "$P-worker" "${COMMUN[@]}" -v "$P-media:/mnt/media" --entrypoint python "$IMG_BACK" worker.py >/dev/null
attendre "GreenMail" docker exec "$P-api" python -c "import socket; socket.create_connection(('greenmail', 3993), 2)"

client() {   # client <script> [options docker]…
  local script=$1; shift
  docker run --rm --name "$P-client" --network "$P" "$@" -v "$P-media:/mnt/media:ro" \
    -v "$RACINE/scripts/e2e-modules:/e2e:ro" -w /e2e --entrypoint python "$IMG_BACK" -W ignore "$script"
}

if [ "$SEUL" != "mails" ]; then
  echo "== Parcours RANGEMENT (authentification éteinte, comme en prod aujourd'hui) =="
  client parcours_rangement.py || { docker logs --tail 80 "$P-worker"; exit 1; }
fi

if [ "$SEUL" != "rangement" ]; then
  echo "== Parcours MAILS (session d'un admin fictif, authentification allumée) =="
  JETON=$(docker run --rm --entrypoint python "$IMG_BACK" -c "import secrets; print(secrets.token_urlsafe(32))")
  EMPREINTE=$(printf '%s' "$JETON" | sha256sum | cut -d' ' -f1)
  UID_E2E=$(sql "INSERT INTO utilisateurs (id, emetteur, sub, identifiant, nom, role, bloque, premiere_connexion, derniere_connexion)
                 VALUES (gen_random_uuid(), '', 'sub-e2e', 'e2e', 'Compte e2e', 'admin', false, now(), now()) RETURNING id" | head -1)
  sql "INSERT INTO sessions_auth (id, utilisateur_id, creee, derniere_activite, expire_max)
       VALUES ('$EMPREINTE', '$UID_E2E', now(), now(), now() + interval '1 day')" >/dev/null
  sql "INSERT INTO config (cle, valeur) VALUES ('auth_active','true')
       ON CONFLICT (cle) DO UPDATE SET valeur = EXCLUDED.valeur" >/dev/null
  sleep 3   # chaque processus relit la config au plus toutes les 2 s
  client parcours_mails.py -e COOKIE="$JETON" || { docker logs --tail 80 "$P-worker"; docker logs --tail 40 "$P-api"; exit 1; }
fi

echo "BANC VERT."
