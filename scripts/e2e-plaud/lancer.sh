#!/usr/bin/env bash
# Banc de bout en bout PLAUD (étape 6, docs/plan-connecteur-plaud.md). Pile JETABLE, préfixe propre : PostgreSQL éphémère,
# faux OpenPlaud / Voxtral / CalDAV, backend de la branche (2 processus, comme la prod) + worker. Pas d'IA (en pause).
# Ne touche ni la base de dev ni la prod. Usage (Git Bash) :  bash scripts/e2e-plaud/lancer.sh   (GARDER=1 = pile conservée ; PORT_API=18340 = API joignable du poste)
set -euo pipefail
export MSYS_NO_PATHCONV=1

P=${PREFIXE:-verif-plaud-e2e}
IMG=${IMG_BACK:-git.agesti.fr/agestitc/docflow-backend:latest}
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

# Réseau propre à CE banc : s'il existe déjà, c'est la pile d'un autre — on s'arrête.
docker network create "$P" >/dev/null || { echo "Réseau $P déjà présent : pile d'une autre session ?"; exit 1; }
trap menage EXIT
docker volume create "$P-storage" >/dev/null   # partagé par l'API et le worker, comme en prod
docker run --rm --user 0 -v "$P-storage:/s" --entrypoint chown "$IMG" 10001 /s

docker run -d --name "$P-pg" --network "$P" --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_DB=docflow -e POSTGRES_USER=docflow -e POSTGRES_PASSWORD=e2e \
  -v "$RACINE/scripts/init-db.sql:/docker-entrypoint-initdb.d/01-init.sql:ro" pgvector/pgvector:pg16 >/dev/null
docker run -d --name "$P-faux" --network "$P" --network-alias faux -v "$RACINE/scripts/e2e-plaud:/e2e:ro" \
  --entrypoint python "$IMG" /e2e/faux_services.py >/dev/null
attendre "PostgreSQL" docker exec "$P-pg" pg_isready -U docflow -d docflow -h 127.0.0.1

CLE=$(py "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
COMMUN=(--network "$P" -e DATABASE_URL="postgresql+asyncpg://docflow:e2e@$P-pg:5432/docflow" -e RUN_WORKER=false
        -e SECRET_KEY="$CLE" -e TIKA_URL=http://none:9998 -e OLLAMA_URL=http://none:11434
        -v "$RACINE/backend:/app" -v "$P-storage:/app/storage" -w /app)
docker run -d --name "$P-api" ${PORT_API:+-p "$PORT_API:8000"} --network-alias backend "${COMMUN[@]}" --entrypoint uvicorn "$IMG" \
  main:app --host 0.0.0.0 --port 8000 --workers 2 >/dev/null
attendre "backend" docker exec "$P-api" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/version')"

# Session d'un administrateur fictif, avec sa liste de tâches CalDAV (créés en base).
JETON=$(py "import secrets; print(secrets.token_urlsafe(32))")
EMPREINTE=$(printf '%s' "$JETON" | sha256sum | cut -d' ' -f1)
QUI=$(sql "INSERT INTO utilisateurs (id, emetteur, sub, identifiant, nom, role, bloque, premiere_connexion, derniere_connexion)
           VALUES (gen_random_uuid(), '', 'sub-e2e', 'e2e', 'Compte e2e', 'admin', false, now(), now()) RETURNING id" | head -1)
sql "INSERT INTO sessions_auth (id, utilisateur_id, creee, derniere_activite, expire_max)
     VALUES ('$EMPREINTE', '$QUI', now(), now(), now() + interval '1 day')" >/dev/null
docker exec -i -e QUI="$QUI" "$P-api" python - <<'PY'
import asyncio, os, uuid
from database import AsyncSessionLocal
from models.dav import DavCompte
from models.taches import TacheListe

async def poser():
    async with AsyncSessionLocal() as db:
        qui = uuid.UUID(os.environ["QUI"])
        c = DavCompte(utilisateur_id=qui, libelle="Faux", url_caldav="http://faux:3002/caldav/", identifiant="e2e", collections=[])
        db.add(c)
        await db.flush()
        db.add(TacheListe(utilisateur_id=qui, dav_compte_id=c.id, url="http://faux:3002/caldav/maison/", libelle="Maison", defaut=True))
        await db.commit()
asyncio.run(poser())
PY
sql "INSERT INTO config (cle, valeur) VALUES ('ia_pause','1'), ('auth_active','true'), ('reseau_hotes_autorises','faux'),
     ('transcription_url','http://faux:3002') ON CONFLICT (cle) DO UPDATE SET valeur = EXCLUDED.valeur" >/dev/null
docker run -d --name "$P-worker" "${COMMUN[@]}" --entrypoint python "$IMG" worker.py >/dev/null
sleep 3   # chaque processus relit la config au plus toutes les 2 s

docker run --rm --name "$P-client" --network "$P" -e COOKIE="$JETON" -v "$RACINE/scripts/e2e-plaud:/e2e:ro" \
  --entrypoint python "$IMG" -W ignore /e2e/parcours_plaud.py \
  || { docker logs --tail 60 "$P-worker"; docker logs --tail 40 "$P-api"; exit 1; }
echo "BANC VERT."
