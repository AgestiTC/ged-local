# ============================================================
# DocFlow AI / Matothèque — Backend Dockerfile (multi-stage, non-root)
# ============================================================
# AUCUNE donnée applicative dans l'image : tout est monté via volumes.
# Conventions modèle docker AgestiTC : multi-stage + USER non-root + HEALTHCHECK.
# ============================================================

# ----------------------------------------------------------
# Stage 1 — builder : compile les dépendances Python dans un venv isolé
# ----------------------------------------------------------
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Dépendances de BUILD uniquement (compilation de wheels)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --upgrade pip "setuptools>=84.1.0" && \
    pip install --no-cache-dir -r requirements.txt


# ----------------------------------------------------------
# Stage 1 bis — changelog : le CHANGELOG.md du dépôt, pour l'écran « Nouveautés ».
#   Il vit à la RACINE du dépôt, hors du contexte ./backend : deployer.ps1 et build-push.ps1 le
#   passent par `--build-context changelog=<dossier ne contenant que lui>`. Sans ce contexte, ce
#   stage fournit un fichier vide et l'écran affiche « aucune note » — le build ne casse pas.
# ----------------------------------------------------------
FROM python:3.11-slim AS changelog
RUN touch /CHANGELOG.md


# ----------------------------------------------------------
# Stage 2 — runtime : image finale légère, non-root
# ----------------------------------------------------------
FROM python:3.11-slim AS runtime

LABEL maintainer="Matothèque (AgestiTC)"
LABEL description="Backend FastAPI — Matothèque (DocFlow AI)"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PATH="/opt/venv/bin:$PATH"

# Version injectée au build par la CI (source de vérité : fichier VERSION racine).
# Lue par config.py via la variable d'env APP_VERSION → endpoint /api/version.
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION}

# Dépendances de RUNTIME uniquement
# - weasyprint : pango, cairo, gdk-pixbuf, fonts
# - python-magic : libmagic1
# - psycopg : libpq5
# - curl : healthcheck
# - postgresql-client-16 : MÊME version majeure que le serveur (pgvector/pgvector:pg16). Le
#   `postgresql-client` de Debian trixie est en v17 : ses dumps (format custom 1.16) n'étaient PAS
#   relisibles par le pg_restore v16 du conteneur postgres (piège de la restauration du 17/07/2026).
#   Dépôt officiel PGDG, clé de signature rangée à part ; à monter EN MÊME TEMPS que le serveur le
#   jour d'un passage en pg17.
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
         https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    && . /etc/os-release \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" \
         > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    postgresql-client-16 \
    libmagic1 \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libpangocairo-1.0-0 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    shared-mime-info \
    fonts-dejavu-core \
    fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/*
# fonts-noto-color-emoji : les rapports « visuels » (🎯 📊 ✅ 🔴…, 11/10/2026) s'exportaient en PDF
# avec des carrés vides — DejaVu couvre les jauges ▰▱, pas les emojis.

# Utilisateur non-root
RUN useradd --create-home --uid 10001 appuser

WORKDIR /app

# venv pré-construit depuis le builder
COPY --from=builder /opt/venv /opt/venv

# Code source
COPY . .
COPY --from=changelog /CHANGELOG.md /app/CHANGELOG.md

# Dossiers de stockage (montés depuis l'hôte au runtime), possédés par appuser
RUN mkdir -p /app/storage/uploads \
             /app/storage/exports \
             /app/storage/templates \
             /app/logs \
             /app/documents \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# Healthcheck aligné sur le liveness probe /healthz
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -sf http://localhost:8000/healthz || exit 1

# --timeout-worker-healthcheck : uvicorn tue un process qui ne répond pas à son ping. À 5 s
# (défaut), une simple saturation du LXC (2 cœurs) a abattu les deux process puis leurs
# remplaçants en plein démarrage : ~70 s de panne totale le 01/10/2026.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--timeout-worker-healthcheck", "30"]

# ----------------------------------------------------------
# Stage 3 — test : runtime + outils de test/dev (pytest, ruff, mypy…), JAMAIS publié.
#   docker build --target test -t docflow-backend-test backend
#   docker run --rm -e DATABASE_URL=sqlite+aiosqlite:///:memory: docflow-backend-test python -m pytest -q tests
# ----------------------------------------------------------
FROM runtime AS test
USER root
RUN pip install --no-cache-dir -r /app/requirements-dev.txt
USER appuser

# ----------------------------------------------------------
# Stage 4 — production : stage FINAL (cible par défaut), sans outils de dev.
# ----------------------------------------------------------
FROM runtime AS production
