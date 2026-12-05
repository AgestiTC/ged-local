# Matothèque

Matothèque est une plateforme **locale** de gestion documentaire. Elle indexe vos documents (dossiers,
partages du NAS, scans), en extrait le texte, les classe avec une IA qui tourne sur votre machine et les
rend cherchables, par les mots et par le sens. **Rien ne part vers un service en ligne** : toute sortie
vers Internet est confirmée par l'utilisateur.

Les identifiants techniques (base, images `docflow-*`) gardent leur nom d'origine : voir CLAUDE.md.

## Modules

| Thème | Ce qu'on y trouve |
|---|---|
| Créer | rapports libres, tableau comparatif d'offres, remplissage de modèles, présentations, projets, musique, vidéo, tutos wiki |
| Documents & GED | recherche hybride (texte et sens), GED, scans, doublons, partages NAS, explorateur de dossiers |
| Intelligence artificielle | modèles et leurs usages, file de traitement, prompts, réponses ancrées dans les documents |
| Rangement | inventaire des disques, plan de classement, séries, rangement annulable |
| Communication | mails, agenda (CalDAV), contacts, tâches, assistant vocal |
| Personnel & foyer | dossiers, Nounou, aide à la déclaration d'impôts, podcasts, briefing du foyer |
| Intégrations | wiki BookStack, documentation reçue des autres applications, reMarkable, connecteurs cloud, passerelle IA AIGUILLEUR |
| Sécurité | connexion par personne (SSO OpenID Connect du NAS), antivirus ClamAV à l'indexation |
| Système | paramètres par thème, journaux, état des services, sauvegardes, mise à jour |

## Stack

- **Backend** : FastAPI (Python 3.11+), SQLAlchemy 2 (migrations numérotées dans `backend/migrations/`) ; un worker durable (`backend/worker.py`)
  exécute les tâches longues et de fond.
- **Frontend** : React 18, TypeScript, Vite, TailwindCSS, Zustand, TanStack Query.
- **Base** : PostgreSQL 16 avec pgvector (recherche sémantique) et index plein texte.
- **Extraction** : Apache Tika (OCR Tesseract), antivirus ClamAV à l'indexation.
- **IA** : Ollama, joint par la passerelle AIGUILLEUR (adresse `ollama_url`, intention `usage`).
  Les modèles en place et leurs mesures sont décrits dans `docs/ia-locale-pc-game.md`.
- **Conteneurs** : Docker Compose.

## Prérequis

- Docker avec Compose v2.
- Une passerelle ou un Ollama joignable depuis les conteneurs (`host.docker.internal` sous Windows).
- Pour la prod : le Tika et le NAS du foyer, et le fichier `.env` de la cible (`.env.proxmox.example`).

## Démarrage en développement

```bash
cp .env.example .env                 # puis renseigner DB_PASSWORD, DOCUMENTS_ROOT, l'adresse Ollama
docker compose -f docker-compose.dev.yml up -d --build
```

Le compose de dev démarre PostgreSQL, Tika, ClamAV, le backend, le worker et le frontend, avec rechargement
à chaud. Adresses : API sur `http://localhost:8000`, interface sur `http://localhost:5174`.
Détail des règles de développement (pas de rebuild à chaque changement, tests) : [DEVELOPMENT.md](DEVELOPMENT.md).

## Déploiement en production

La production tourne dans un LXC « docker » sur Proxmox, sous `/opt/docflow`, avec les images du registre
Gitea `git.agesti.fr/agestitc/docflow-{backend,frontend}`.

```powershell
.\scripts\deployer.ps1                    # construit, publie, déploie par SSH, puis vérifie
.\scripts\deployer.ps1 -SansCache         # si un build échoue sur des caractères « invalides »
.\scripts\deployer.ps1 -SansDeploiement   # publier sans toucher à la prod
.\scripts\verifier-deploiement.ps1        # le seul verdict : la prod sert-elle la version attendue ?
```

Ports de production : interface sur `:3003`, API sur `:8008` (variables `FRONTEND_PORT` et `BACKEND_PORT`).
Une livraison n'est terminée que lorsque la prod sert la version : voir la règle de déploiement de
[CLAUDE.md](CLAUDE.md).

## Documentation

- [README-UTILISATEUR.md](README-UTILISATEUR.md) : utiliser l'application.
- [DEVELOPMENT.md](DEVELOPMENT.md) : développer, tester (pytest, vitest), déboguer.
- [ROADMAP.md](ROADMAP.md) : ce qui est fait et ce qui reste, par thème.
- [CHANGELOG.md](CHANGELOG.md) : historique des versions.
- [docs/README.md](docs/README.md) : index des plans de chantier par thème, avec leur état.
- [CLAUDE.md](CLAUDE.md) : architecture et règles du projet.

Version courante : fichier [VERSION](VERSION). Usage interne, © 2026 Agesti.
