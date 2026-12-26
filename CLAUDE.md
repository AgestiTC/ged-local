# CLAUDE.md — Projet Matothèque (repo AgestiTC/ged-local · ex-« DocFlow AI »)

> **Nommage** : marque produit = **Matothèque** · repo Git = `AgestiTC/ged-local` ·
> identifiants techniques (base, images `docflow-*` du registre Gitea) restés `docflow-*`. Aligné sur le modèle
> docker AgestiTC. Plan & avancement : [ROADMAP.md](ROADMAP.md).

## 🎯 Vue d'ensemble du projet

**Matothèque** est une application **locale** de gestion documentaire et d'assistance du foyer : GED et
recherche hybride (plein texte + sémantique), rapports rédigés par une IA locale (Ollama), sources NAS/SMB,
doublons, antivirus, mails, agendas, contacts, tâches et dossiers du foyer. Elle tourne sur le LXC « docker ».

Le menu, Paramètres et la ROADMAP partagent les mêmes **thèmes** (`frontend/src/utils/themes.ts`). Les modules
ci-dessous suivent le menu de la v1.290.0 (`frontend/src/components/layout/menuDefinition.ts`). `*` = administrateur.
Le renvoi « §n » désigne la section n de l'index [docs/README.md](docs/README.md), qui recense les plans par thème.

### Créer
- **Créer** (`/`) : rapports rédigés, remplissage de modèle .docx, courrier, classement, tableau comparatif (Excel),
  tuto wiki, « Créer une musique », « Créer une vidéo » (modes de `components/reports/OutputMode.tsx`). Présentations
  (`routers/presentations.py`, visionneuse `/presentation/:id`) et projets (`routers/projets.py`) s'y rattachent. §1

### Documents
- **GED** (`/ged`) : recherche hybride, navigation, fiches, versions. §2
- **Scans** (`/scans`), **Regroupements** (`/regroupements`), **Liens** (`/liens`). §2
- **Doublons\*** (`/doublons`) : détection et quarantaine ; une copie est une fiche liée (`doublon_de`). §2
- **Rangement\*** (`/rangement`) : inventaire du NAS et plans de rangement, exécutés depuis l'application et l'agent de
  poste (`agent/`, Go). §4

### Communication
- **Mails** (`/mails`, `/mails/boites`) : boîtes, relève, réponse, pièces jointes rangées en GED. §5
- **Agenda** (`/agenda`) : agendas CalDAV et iCal, jalons. §5
- **Tâches** (`/taches`), **Contacts** (`/contacts`). §5

### Personnel & foyer
- **Dossiers** (`/dossiers`, `/dossiers/:slug`) : « Devenir parent », « Mon bébé », « Employer chez soi » (emploi à
  domicile, profils CESU), congés (`services/conges/`), fiscalité (`services/fiscalite/`), maison et Home Assistant
  (`routers/maison.py`), briefing du jour (`routers/briefing.py`), podcasts (ressources de type `podcast`). §6

### Intégrations
- **Wiki** (`/wiki/livres`, `/wiki`) : livres BookStack, publication. §7
- **Réception des docs** (`/doc-applications`) : docs déposées par les applications. §7
- **HuggingFace\*** (`/huggingface`, si un jeton est présent). §7
- **Connecteurs cloud** (Google Drive, WebDAV, Synology : `routers/connectors.py`) et **reMarkable** : comptes réglés
  dans Paramètres. §7
- **PLAUD\*** (`/plaud`, `services/plaud/`) : réunions lues dans OpenPlaud, un document GED par enregistrement. Banc
  `scripts/e2e-plaud/lancer.sh`. §7

### Administration
- **Administration** (`/admin`) : liens d'administration et aide à la déclaration (visible au rôle utilisateur). §9
- **Journaux\*** (`/logs`) : journal de l'application. §9
- **Paramètres\*** (`/settings`) : réglages par thème. §9

> **Une seule sortie de contenu vers Internet existe : l'IA GECO** *(v1.168.0)*. Bouton
> « IA LOCAL / IA GECO » de l'en-tête, **éteint par défaut**, réservé à l'**administrateur**
> (authentification active), pour les demandes **interactives** seulement. Les utilisateurs, les
> automates et tous les traitements de fond restent 100 % locaux. Toute route qui parle à l'IA
> passe par `modeles_externes.resoudre_modele_interactif` ; ne jamais appeler `OllamaService` avec
> un nom venu du client sans cette résolution. Conception et barrières :
> [docs/plan-liste-modeles.md](docs/plan-liste-modeles.md), étape 5.

---


## 🏗️ Stack technique

### Infrastructure existante (déjà installée)

| Composant | Rôle | URL par défaut |
|-----------|------|----------------|
| **Ollama** | Serveur LLM local | `http://localhost:11434` |
| **Apache Tika** | Extraction de texte/métadonnées de tous formats | `http://localhost:9998` |

### Modèles Ollama disponibles

> **MAJ 15/09/2026** — Parc **mesuré** sur PC-GAME (RTX 4080 SUPER, 16 Go de VRAM). OCR =
> **Tesseract via Tika** (`apache/tika:*-full`, fra+eng). Modèle **par défaut** = `llama3.1:latest`,
> rapports = `ministral-3:14b`, vision = `qwen2.5vl:7b`. Détail matériel, réglages Ollama, mesures
> et pièges : **[docs/ia-locale-pc-game.md](docs/ia-locale-pc-game.md)**.

| Modèle | Usage dans le projet | Statut |
|--------|---------------------|--------|
| `ministral-3:14b` (13.9B, `mistral3`, Q4_K_M, 9,1 Go) | **Rapports** — bonne écriture FR ; vision + tools. **72,3 tok/s, 100 % GPU** : le seul gros modèle qui tient entièrement en VRAM. | ✅ |
| `llama3.1:latest` (8B, 4,9 Go) | **Modèle par défaut** : chat, enrichissement, résumés. **Plus épinglé depuis le 09/10/2026** (`ollama_pinned_model` vide) : JARVIS est passé sur `ministral-3:14b` le 01/10, et l'épinglage évinçait son vrai modèle. | ✅ |
| `qwen2.5vl:7b` (6,0 Go) | **Vision** (`vision_model`) : description d'images, OCR de secours. Supprimé par erreur le 15/09 → **vision en panne, sans message** ; réinstallé. | ✅ |
| `qwen3-embedding:8b` (4,7 Go, 4096d) | **Embeddings GED** — cœur de la recherche sémantique. | ✅ |
| `nomic-embed-text:latest` (274 Mo) | **Pas de repli des vecteurs** : `services/embedding_service.py` refuse de basculer dessus (autres dimensions, autre espace). Le réglage `OLLAMA_MODEL_EMBEDDING_FALLBACK` (`config.py` : `ollama_model_embedding_fallback`) n'est lu que par le diagnostic. À garder installé. | ✅ |
| `qwen3.6-uncensored:35b-a3b-q4` (MoE 34.7B, 8/256 experts actifs, Q4_K_M, 22 Go) | Non câblé dans Matothèque (usage direct hors app). Déborde de la VRAM mais reste à **25,3 tok/s** : un MoE n'active qu'une fraction de ses poids. | ➖ |

> **Un dense de 27B et plus ne tient pas** sur 16 Go (~16,5 Gio de poids) : viser un MoE, ou du
> dense ≤ 14B. Et **jamais de Q8_0 sur un gros modèle** : mesuré −58 % de débit face au Q4_K_M,
> pour une perte de qualité faible.
>
> **Avant tout ménage de modèles**, lancer *Paramètres › Demandes Mise à jour internet ›
> **Analyser*** : Ollama est partagé, et un usage qui pointe vers un modèle supprimé échoue en
> silence. *Paramètres › Services & modèles IA › **Mettre à jour le tableau*** recalcule le
> tableau comparatif et les recommandations par usage depuis les modèles réellement installés.

> **🔀 Passerelle IA locale (partagée)** — Ollama est **mutualisé** avec d'autres projets
> (ex. FOULEE, cf. [[ollama-partage-foulee-convention]]). Plutôt que chaque app réimplémente routage /
> fallback / keep-alive / file GPU, une **passerelle IA locale** centralisera « quel modèle, pourquoi »,
> la **priorité GPU** (interactif > batch) et l'**observabilité** — tout en **garantissant le 100 % local**
> (elle ne parle qu'à Ollama/Voxtral en local ; les MAJ de modèles restent une action Internet confirmée
> à part). Les apps n'appellent plus qu'une **intention** (`usage`), pas un nom de modèle. Matothèque, dont
> la logique de routage (`runtime_config.model_for` + fallback famille) sert de **blueprint**, en sera le
> **1ᵉʳ client**. Conception détaillée : **[docs/passerelle-ia-locale.md](docs/passerelle-ia-locale.md)**.
>
> **Pas de nom de modèle en dur (v1.369.0, 23/12/2026)** : un usage réglé sur « Choisi par l'AIGUILLEUR »
> (Paramètres › Services & modèles IA) vaut `usage:<intention>` dans `usage_models` ; `model_for` rend cet
> alias, le client Ollama l'envoie tel quel et la passerelle le remplace par le modèle de SA table
> (`services/intentions.py`). Pour changer le modèle d'un usage confié, on change la table de l'AIGUILLEUR,
> pas Matothèque. Jamais pour les embeddings ni la vision. Le vrai nom se lit dans la réponse
> (`intentions.modele_repondu`) : ne pas écrire l'alias sur une fiche.

### Stack en place

| Composant | Rôle |
|-----------|------|
| **PostgreSQL 16 + pgvector** (`pgvector/pgvector:pg16`) | Base : documents, métadonnées, embeddings, file de jobs, configuration |
| **FastAPI 0.111 (Python 3.11) + SQLAlchemy 2.0 async** | API (`uvicorn --workers 2`) et worker dédié (`worker.py`) |
| **React 18 + TypeScript + Vite 5** | Interface web (`frontend/`) |
| **TailwindCSS 3, Zustand 4, TanStack Query 5** | Style, état, appels API |
| **Apache Tika 4.0.0-full** | Extraction de texte, OCR fra+eng |
| **ClamAV** | Antivirus à l'indexation |
| **Docker Compose** | Déploiement (cf. section Services) |

---

## 📐 Architecture globale

```
┌──────────────────────────────────────────────────────────┐
│              Interface Web (React + TypeScript)           │
│                                                          │
│  ┌─────────────┐ ┌──────────┐ ┌──────────┐ ┌─────────┐  │
│  │ Navigateur  │ │ Éditeur  │ │ Mode     │ │ GED     │  │
│  │ fichiers +  │ │ prompt + │ │ sortie + │ │ Recherche│  │
│  │ drag & drop │ │ presets  │ │ template │ │ + browse│  │
│  └─────────────┘ └──────────┘ └──────────┘ └─────────┘  │
│                                                          │
│  ⬆ Drag & Drop : fichiers, dossiers, ZIP                │
└──────────────────────┬───────────────────────────────────┘
                       │ REST API
              ┌────────▼────────┐
              │   FastAPI       │
              │   Backend       │
              │                 │
              │ /api/extract    │ → appelle Tika
              │ /api/generate   │ → appelle Ollama
              │ /api/documents  │ → CRUD PostgreSQL
              │ /api/search     │ → full-text + vectoriel
              │ /api/export     │ → génère PDF/DOCX
              │ /api/folders    │ → listing dossiers
              │ /api/templates  │ → gestion templates
              │ /api/upload     │ → upload + drag & drop
              └──┬────┬────┬───┘
                 │    │    │
     ┌───────────▼┐ ┌─▼──┐ ┌▼──────────────────┐
     │   Tika     │ │Olla│ │  PostgreSQL        │
     │   Server   │ │ ma │ │  + pgvector        │
     │            │ │    │ │                    │
     │ Extraction │ │LLM │ │ documents          │
     │ texte +    │ │API │ │ metadonnees_ia     │
     │ métadonnées│ │    │ │ embeddings         │
     │ tous       │ │    │ │ versions           │
     │ formats    │ │    │ │ templates          │
     └────────────┘ └────┘ │ jobs               │
                           └────────────────────┘
              ┌──────────────────────────┐
              │   Worker (job_worker)     │
              │ • Synchro des Sources     │ → détecte nouveaux fichiers (NAS/SMB, local)
              │ • Rattrapage de nuit      │ → erreurs, analyse IA, vecteurs manquants
              │ • Tournée du Rangement    │ → inventaire du NAS
              └──────────────────────────┘
```

---
## 📁 Structure du projet

**Source de vérité : le dépôt**, pas cette liste. Comptes relevés sur le code v1.290.0 (05/12/2026) :
69 routeurs, 96 modules de services au premier niveau (176 fichiers sous-paquets compris), 48 fichiers de
modèles, 26 pages.

```
matothèque/   (repo AgestiTC/ged-local · marque « Matothèque » · images docflow-* sur le registre Gitea)
├── VERSION                       # version de l'application (→ /api/version)
├── docker-compose.yml            # compose de référence : init, postgres, tika, clamav, backend, worker, frontend
├── docker-compose.proxmox.yml    # PROD (LXC « docker ») : images Gitea, worker dédié, mot de passe DB en fichier
├── docker-compose.dev.yml        # DEV « tout en conteneurs » (hot-reload)
├── docker-compose.nas.yml        # déploiement NAS
├── CLAUDE.md · MEMORY.md · README.md · README-UTILISATEUR.md · DEVELOPMENT.md · ROADMAP.md · CHANGELOG.md
├── .claude/                      # commandes, skills, hooks (session-start-pull, security-check, session-end-warn)
├── .github/                      # workflows GitHub : vestige, le registre est Gitea (cf. Déploiement)
├── agent/                        # agent de poste (Go) du Rangement : inventaire, empreintes, service Windows
├── scripts/                      # deployer, verifier-deploiement, release, validate, security-audit, e2e-modules/, e2e-auth/
├── docs/                         # plans (index : docs/README.md), roadmap-archive.md, api.md
├── storage/ · secrets/ · data/ · logs/   # exécution : contenus ignorés par git (storage/, secrets/)
│
├── backend/                      # API FastAPI + worker
│   ├── main.py · worker.py · config.py · database.py · logger.py
│   ├── models/                   # 48 fichiers SQLAlchemy (document, metadonnees, embedding, job, source, config, mail, rangement…)
│   ├── services/                 # logique métier : 96 modules + sous-paquets
│   │   ├── acces.py · jetons_api.py            # contrôle d'accès, jetons d'automates
│   │   ├── job_worker.py · job_handlers.py     # file de jobs en base, handlers
│   │   ├── extraction.py · tika_service.py · clamav_service.py · embedding_service.py · ollama_service.py
│   │   ├── sync_service.py · sources_partages.py · runtime_config.py
│   │   └── agenda/ conges/ connectors/ contacts/ dav/ emploi_domicile/ fiscalite/ mail/ rangement/ taches/
│   ├── routers/                  # 69 routeurs, préfixe /api (liste exacte : ce dossier et /api/docs)
│   ├── utils/                    # chunker, hash_utils, vectors, json_ia… · outils/ (CLI : auth, fusion_partages, rangement_smb)
│   ├── migrations/               # migrations de schéma numérotées NNNN_*.py (cf. Schéma) · tests/ (pytest)
│
└── frontend/src/                 # React 18 + TypeScript + Vite + Tailwind
    ├── App.tsx (routes) · components/layout/menuDefinition.ts (menu par thèmes)
    ├── api/ · hooks/ (8) · stores/ (Zustand, 13) · types/ · __tests__/ (vitest)
    ├── pages/                    # 26 pages
    ├── components/               # 20 dossiers : admin, agenda, auth, briefing, common, contacts, dossiers, explorateur,
    │                             # files, ged, ia, layout, logs, mails, rangement, reports, settings, taches, wiki
    └── utils/                    # 41 modules : themes, acces, uuid, clipboard, commandeIndisponible…
```

---

## 🗄️ Schéma de base de données

**Source de vérité** : `backend/models/` (SQLAlchemy, `create_all`) et `backend/migrations/` (0001 à 0015) ; `scripts/init-db.sql` ne crée plus que les extensions (`vector`, `pg_trgm`). Il n'y a pas
de DDL à recopier ici. Au démarrage, `database.init_db` crée les tables manquantes (`create_all`) puis joue, une
fois chacune, les **migrations numérotées** de `backend/migrations/` (`NNNN_description.py`, registre = table
`schema_migrations`, verrou d'avis global, verrou court et report plutôt que blocage). Pour changer le schéma :
**ajouter un fichier**, ne jamais modifier une migration déjà jouée. Alembic a été retiré.

Décompte : **85 tables** = 76 modèles ORM + 9 tables `inv_*` créées en SQL brut (`models/inventaire.py`).

Invariants à ne pas casser :
- **`documents`** : `hash_sha256` est **non unique** (index `idx_documents_hash`). Une copie = une fiche, liée par
  `doublon_de` (texte et métadonnées repris, pas les embeddings). Statuts : `pending`, `extracted`, `enriched`,
  `error`, `catalogued`, `absent`. Texte plafonné à `extraction.TEXTE_MAX` = 800 000 caractères : au-delà, la colonne
  `tsv` (tsvector **générée**, français, 1 Mo) fait échouer l'INSERT.
- **`embeddings`** : `embedding` = `HALFVEC(4096)` (demi-précision depuis le 29/09/2026), **non indexé** : pgvector
  n'indexe pas au-delà de 2000 dimensions. `embedding_small` = `HALFVEC(1024)`, préfixe Matryoshka : c'est lui que
  l'index HNSW `idx_embeddings_small_hnsw` indexe, créé à chaud par le worker. Tant qu'il n'existe pas, la recherche
  repasse sur un scan 4096d. Un document n'a que les vecteurs d'un seul modèle (`qwen3-embedding:8b`).
- **`jobs`** : file durable. Un worker prend un job `pending` par `SELECT … FOR UPDATE SKIP LOCKED`, FIFO par classe
  (`gpu`, `io`, `fond`) et par priorité de type (`job_worker.priorite`). Un job `running` orphelin est remis en attente.
- **`config`** : valeurs en base qui surchargent l'environnement (`services/runtime_config.py` : base > env).
- **`sources` / `source_partages`** : `usage` = `ged` ou `rangement` (une source du Rangement ne sert jamais à la GED) ;
  profil par partage (`complet`, `sans_ia`, `catalogue`, `services/sources_partages.py`).
- **`inv_*`** : SQL brut, hors ORM (`models/inventaire.py`).

---

## 🔌 API

- Toutes les routes sont sous **`/api`** (`main.py`, `API_PREFIX`). Documentation OpenAPI : **`/api/docs`** (et
  `/api/redoc`, `/api/openapi.json`), **réservée aux administrateurs**. Le détail des routes n'est pas recopié ici :
  la référence est `docs/api.md` et OpenAPI (501 décorateurs de route relevés dans `backend/routers/` le 05/12/2026).
- **Contrôle d'accès central** : `backend/services/acces.py`, middleware branché sur toute l'application.
  `REGLES` = (méthode, chemin, rôle) ; la **première** règle qui correspond gagne. Une route qu'aucune règle ne couvre
  est traitée comme admin (échec fermé) et fait échouer `tests/test_auth_protection.py`. Une erreur de lecture de
  l'identité répond 503, jamais « ouvert ». Les écritures avec cookie de session passent par le contrôle CSRF. La
  liste des routes sans session est une liste blanche de chemins **exacts**, jamais par préfixe.
- **Rôles** : `admin` et `utilisateur`. L'utilisateur atteint la GED, la recherche, Créer, Dossiers et le wiki. Sont
  réservés à l'admin : configuration, suppressions définitives, journaux, identifiants, sources, maintenance et données
  personnelles sensibles. Le contrôle est désactivé par défaut (`oidc_service.auth_active()`) : comportement historique.
- **Jetons d'automates** (en-tête `Authorization: Bearer`, `services/jetons_api.py`), chacun plafonné :
  - jeton d'automate admin (`/api/auth/jetons`) : jamais vers la fiscalité, l'emploi à domicile, les congés, la maison
    ni l'authentification (`INTERDIT_AUX_JETONS`) ;
  - jeton de **poste** (agent Go du Rangement) : n'atteint que `/api/agent/*` ;
  - jeton **personnel** du briefing (Home Assistant, `routers/briefing.py`) : ne lit que le briefing de sa personne ;
  - jeton de **projet** de la passerelle wiki (`/api/passerelle/publish`, `routers/passerelle.py`), sans cookie donc sans CSRF.

---

## 🖥️ Interface web

- **Menu par thèmes** : `components/layout/menuDefinition.ts` (donnée pure) ; `Sidebar.tsx` la dessine. Le test
  `__tests__/components/sidebarRoutes.test.ts` vérifie que chaque route de `App.tsx` a une entrée de menu, que chaque
  entrée mène à une route, et que `CHEMINS_ADMIN` (`utils/acces.ts`) = exactement les pages réservées.
- **Thèmes** : `utils/themes.ts` est la constante partagée des 7 thèmes (Documents, Intelligence artificielle,
  Communication, Personnel & foyer, Intégrations, Sécurité & accès, Système). Paramètres s'appuie dessus
  (`utils/themesParametres.ts`). **Règle** : toute nouvelle section de Paramètres porte un thème, sinon on en propose un
  (test `__tests__/utils/themesParametres.test.ts`).
- **Explorateur de dossiers unique** : `components/explorateur/ExplorateurDossiers.tsx`, maquette A (fil d'Ariane,
  part en %, colonnes). GED › Dossiers, Sources › Indexés et Rangement › Carte le réutilisent avec leurs colonnes et
  leur sélection en props. Tout nouveau parcours de dossiers le reprend : pas d'arbre de plus.
- **Helpers obligatoires** : `utils/uuid.ts` (`uuid()`) et `utils/clipboard.ts` (`copierTexte()`). Ne jamais appeler
  `crypto.randomUUID` ni `navigator.clipboard` directement (cf. Pièges : contexte HTTP).
- **Commande sans donnée** : elle reste visible et grisée, avec le texte qui dit ce qui manque
  (`utils/commandeIndisponible.ts`). Jamais masquée.
- **Confirmation** : `components/common/Confirmation.tsx` (`useConfirmation()`), à la place de `window.confirm`.

---

## 🔄 Flux de traitement des documents

### Entrées
- **Sources** (NAS/SMB, dossiers, connecteurs) : synchro par le worker (handler `sync_source`, `services/sync_service.py`).
  Chaque partage a un **profil** (`services/sources_partages.py`) : `complet` (texte, IA, vecteurs), `sans_ia` (texte par
  Tika, aucune IA), `catalogue` (nom, taille, date, sans lire le fichier). Partage non réglé : `complet`.
- **Upload et glisser-déposer** (`/api/upload`, ZIP, dossiers), **scans** (`scan_capture`, `scan_finaliser`,
  `scan_ranger`), **pièces jointes** de mails rangées (`services/mail/pieces.py`).
- **Rattrapage de nuit** (`services/rattrapage_nuit.py`, 02:00 par défaut) : reprend, par paquets bornés (100 par
  défaut), les erreurs, les analyses IA et les vecteurs manquants.

### Traitement d'un fichier
1. **Hash SHA256.** Un hash déjà connu donne une copie : nouvelle fiche liée par `doublon_de`.
2. **Antivirus** ClamAV à l'indexation (`services/clamav_service.py`) ; un fichier non scanné est marqué `non_scanne`.
3. **Extraction Tika** (`services/tika_service.py`) : principal `tika_url` (PC-GAME), repli `tika_url_repli` (LXC), **sur
   échec de connexion uniquement**. `tika_concurrence` extraction(s) à la fois **au total**, tous processus (verrou en base, `services/verrou_partage.py`). Statut `extracted`.
   Pour un ZIP, Tika extrait chaque fichier via `/rmeta`.
4. **IA en trois jobs chaînés**, un modèle par job, et chaque job met le suivant en file :
   `ia_contenu` (vision, seulement si Tika ne rend pas de texte) → `ia_enrich` (usage « enrichissement », repli même
   famille ; une réponse **sans catégorie** est un échec) → `ia_embed`.
5. **Vecteurs** : morceaux de 500 tokens, overlap 50, envoyés par paquets de 32 à `/api/embed` (`qwen3-embedding:8b`,
   aucun repli). Statut final `enriched`.
6. Incident passager (délai dépassé, 504) : `EchecPassager`, le job est **reporté**, pas rejoué tout de suite.

### Jobs durables
Le worker est un process dédié (`worker.py`, service `worker`) ; l'API tourne avec `RUN_WORKER=false` et ne fait
qu'enfiler. Les handlers s'enregistrent par `@job_worker.register("type")` (`services/job_handlers.py` et modules
métier). Concurrence par classe (`gpu`, `io`, `fond`). L'état vit en base, jamais en mémoire (`uvicorn --workers 2`).

### Génération de rapport
1. Sélection de documents et consigne ; l'API lit les textes extraits (les copies sont exclues).
2. Job durable `rapport`, prioritaire sur les lots : streaming Ollama (usage `rapport` ou modèle choisi), texte partiel
   écrit en base.
3. Le flux SSE `/api/generate/stream/{job_id}` relit la **base** : aucun état partagé entre processus.
4. Export : markdown → PDF (weasyprint) ou DOCX (python-docx).

---

## ⚙️ Services et déploiement (Docker Compose)

Services de `docker-compose.yml` (compose de référence) : `init` (busybox : crée les dossiers de stockage, uid 10001),
`postgres` (`pgvector/pgvector:pg16`, `scripts/init-db.sql` = extensions seulement, au premier démarrage), `tika` (`apache/tika:4.0.0-full`,
OCR fra+eng), `clamav` (antivirus), `backend` (FastAPI, `RUN_WORKER` réglable), `worker` (`python worker.py`) et
`frontend` (nginx). `docker-compose.proxmox.yml` reprend ces services sans `init`, avec le mot de passe DB en fichier
secret et ClamAV désactivé par défaut (profil `antivirus`).

- **Prod** : LXC « docker » (`192.168.42.83`), `/opt/docflow`, compose `docker-compose.proxmox.yml`, images
  `git.agesti.fr/agestitc/docflow-{backend,frontend}`. Ports : frontend `3003`, backend `8008` (`FRONTEND_PORT` et
  `BACKEND_PORT` du `.env` ; défauts du compose : 3003 et 8000). En déploiement, `RUN_WORKER=false` et le worker
  dédié exécute les jobs.
- **Dev** : `docker-compose.dev.yml` (tout en conteneurs, hot-reload ; backend `8000`, frontend `5174`).
- **Ollama** : hors compose. Son adresse est une valeur **en base** (`ollama_url`, Paramètres › Services & modèles IA),
  qui désigne l'AIGUILLEUR depuis la bascule du 28/09/2026. Pas de `OLLAMA_URL` à régler en prod.
- **n8n** : retiré le 18/11/2026 (v1.197.0) ; la synchro des Sources et le rattrapage de nuit l'ont remplacé.

---


## 📝 Règles de développement

### Backend (Python / FastAPI)

- Python 3.11+ avec type hints partout
- FastAPI avec Pydantic v2 pour la validation
- SQLAlchemy 2.0 (style async). Schéma par migrations numérotées (`backend/migrations/`, cf. Schéma)
- Gestion d'erreurs centralisée avec des exceptions custom
- Logging structuré (JSON) avec `structlog`
- Tous les appels à Tika et Ollama doivent être async (httpx)
- Timeout configurable pour les appels Ollama (les gros modèles sont lents)
- Chunking de texte : 500 tokens par chunk, 50 tokens d'overlap
- Les fichiers uploadés sont stockés dans `/app/storage/uploads/`
- Les exports sont stockés dans `/app/storage/exports/`

### Frontend (React / TypeScript)

- React 18 + TypeScript strict
- Vite comme bundler
- TailwindCSS pour le styling
- Zustand pour le state management
- React Query (TanStack Query) pour les appels API + cache
- react-dropzone pour le drag & drop
- Composants fonctionnels uniquement (pas de classes)
- Internationalisation : français par défaut, prévoir i18n
- Responsive : desktop-first mais utilisable sur tablette
- Le drag & drop doit accepter :
  - Fichiers individuels (PDF, DOCX, PPTX, PPSX, XLSX)
  - Dossiers entiers (via webkitdirectory)
  - Archives ZIP
  - Multi-fichiers simultanés
- Feedback visuel immédiat sur le drag & drop (bordure animée, icône, texte d'aide)
- Barre de progression pour upload + extraction

### Conventions générales

- Noms de variables/fonctions en anglais dans le code
- Commentaires en français
- Commits conventionnels : `feat:`, `fix:`, `refactor:`, `docs:`
- Un fichier = une responsabilité
- Tests : pytest pour le backend, vitest pour le frontend
- `.env` pour toute configuration (jamais de valeurs en dur)

---

## 🚢 Déploiement — une seule commande, et un verdict

> **RÈGLE DE TRAVAIL — à appliquer sans qu'on la redemande.**
> **Une modification n'est pas terminée quand elle est poussée : elle l'est quand la prod la
> sert.** À la fin de toute livraison (commit / merge / push), soit on déploie, soit on dit
> explicitement que la prod est en retard — jamais rien entre les deux. Le décalage entre
> « c'est mergé » et « c'est visible » est invisible pour l'utilisateur : la prod est restée
> en v1.73.0 pendant que `main` passait à v1.75.0, et une fonctionnalité a été cherchée dans
> une UI qui ne l'avait pas. *(Règle reprise du rail de Foulée, projet voisin sur le même LXC.)*
>
> **Repère du décalage** : le numéro affiché sous « Matothèque » en haut à gauche de l'UI,
> comparé au fichier `VERSION`.

**Cible** : le conteneur LXC « docker » (hébergé sur Proxmox), joignable **directement** en
`192.168.42.83` — c'est LUI qui sert l'application (frontend `:3003`, backend `:8008`), et son
invite est `root@docker`. Vérifié le 06/09 : `:8006` (interface Proxmox) est fermé — **`.83`
n'est donc PAS l'hôte pve**. App `docker compose` dans `/opt/docflow`, à côté de `/opt/foulee`.
**Registre d'images** : Gitea `git.agesti.fr/agestitc/docflow-{backend,frontend}` (le workflow
GHCR de `.github/` est un vestige : **pousser un tag git ne construit aucune image utilisable**).

### Le rail, à chaque livraison

```powershell
.\scripts\deployer.ps1                 # build + push + LXC + vérification
.\scripts\deployer.ps1 -SansCache      # si un build échoue sur des « Invalid character »
.\scripts\deployer.ps1 -SansDeploiement  # publier sans toucher à la prod
.\scripts\deployer.ps1 -ForcerVerrou   # reprendre le verrou d'un déploiement PLANTÉ (> 60 min)
```

Le script fait, dans l'ordre, ce qui était enchaîné à la main — et chaque étape existe parce
que son absence a déjà coûté un incident :

0. **un seul déploiement à la fois** : un verrou sur le LXC (`/opt/docflow/.verrou-deploiement`),
   pris **avant** la construction et rendu à la fin, même en cas d'échec. Un second déploiement
   est **refusé** et dit qui déploie (poste, arbre, version, heure) ; il refuse aussi si un
   `docker compose` tourne déjà. Le 26/12/2026, trois sessions ont déployé en même temps : prod
   coupée quelques minutes, et `latest` désignant une autre version que celle servie. **Sur un
   refus, on attend la fin de l'autre déploiement et on lit son verdict** — sa version contient
   souvent déjà la nôtre. `-ForcerVerrou` ne reprend qu'un verrou de plus de 60 min ;
1. **une seule construction, deux étiquettes** (`X.Y.Z` **et** `latest`). Deux passes de
   `build-push.ps1` produisent deux manifestes différents (buildx rejoint une attestation qui
   change à chaque invocation), et `latest` finit par désigner un autre build que la version ;
2. **recette de l'image** : `APP_VERSION` doit être embarquée, sinon l'UI affiche « vdev » —
   et ça ne se voit qu'une fois en prod. C'est l'équivalent local du job `verify` de Foulée ;
3. **déploiement par SSH** (`~/.ssh/id_proxmox`, la clé qui sert déjà à Foulée) :
   `docker compose pull && up -d && restart frontend`. Le `restart frontend` n'est pas
   prudentiel — sans lui, le nginx du frontend garde l'**ancienne IP du backend** et l'UI passe
   « tout rouge » (rien n'est perdu pour autant) ;
4. **vérification** par `verifier-deploiement.ps1`, avec réessais : juste après un `up -d`, le
   backend redémarre et le frontend répond **502** pendant quelques secondes.

### 🔴 Le seul verdict qui compte

```powershell
.\scripts\verifier-deploiement.ps1     # appelé par deployer.ps1, relançable seul
```

Il répond aux trois questions qui font foi : le registre porte-t-il le tag ? **`latest`
pointe-t-il sur CE build** (le piège du 06/09) ? la prod sert-elle cette version ? Il ne
modifie rien, il constate — et il **sort en erreur** tant que ce n'est pas vrai, y compris
quand la prod est injoignable : une prod qu'on n'a pas pu interroger n'est pas une prod
vérifiée *(défaut corrigé le 07/09 — il concluait au vert sur un 502)*.

> **Pourquoi un contrôle en amont alors qu'il y a un bandeau de mise à jour dans l'UI ?**
> Parce qu'un détecteur de nouvelle version **ne peut pas détecter l'absence** de nouvelle
> version : quand rien n'a été publié, le bandeau ne s'affiche pas, et son silence se lit
> « je suis à jour ». Il donne une fausse confiance exactement dans le cas où l'alerte serait
> la plus utile. *(Diagnostic structurel dû à la session FOULÉE, 06/09/2026.)*

Équivalent manuel, depuis le LXC — utile quand on soupçonne le réseau plutôt que l'appli :

```bash
ssh -i ~/.ssh/id_proxmox root@192.168.42.83 \
  "cd /opt/docflow && docker compose exec -T frontend wget -qO- http://backend:8000/api/version"
```

Puis **Ctrl+Shift+R** dans le navigateur. Pièges détaillés et restauration de base : voir la
procédure complète (cache config multi-process, disque plein, logs `chown 10001`).

### Conventions de version — trois écritures, ne pas les confondre

| Où | Forme | Exemple |
|---|---|---|
| Tag **git** | avec « v » | `v1.90.0` |
| Tag d'**image** au registre | **nu** | `docflow-backend:1.90.0` |
| `DOCFLOW_VERSION` du `.env` prod | **nu** (ou `latest`) | `DOCFLOW_VERSION=latest` |

Passer `-Version v1.90.0` publierait une image que le compose ne cherchera jamais, et le
déploiement « réussirait » sans rien changer.

### Ne pas oublier les étapes APPLICATIVES

Un déploiement réussi ne suffit pas si la fonctionnalité demande une action dans l'UI :
migration à jouer, seed à réinstaller, réglage à saisir. **Les lister explicitement** dans le
compte rendu — livrer sans elles donne une fonctionnalité déployée mais vide. Les colonnes de
base, elles, s'ajoutent seules au démarrage du backend (`backend/migrations/`, jouées au démarrage) :
c'est ce qui rend `docker compose pull` suffisant côté schéma.

---
## 🚀 Feuille de route

Les phases d'origine (plan initial en semaines) ne sont plus tenues ici : elles sont archivées dans
`docs/roadmap-archive.md`. L'avancement, rangé par thème (Fait · En cours · À faire · Idées), est dans
[ROADMAP.md](ROADMAP.md).

---


## 🐛 Points d'attention / Pièges connus

- **🔴 Contexte sécurisé : ça DÉPEND DE LA ROUTE D'ACCÈS** *(vérifié le 09/09/2026 — les deux
  répondent)*. Matothèque est joignable par **deux chemins**, et le navigateur ne juge que le
  **schéma de l'URL** :
  - **`https://ged.tclement.fr`** (proxy TLS) → **contexte sécurisé** : toutes les API ci-dessous
    sont disponibles ;
  - **`http://192.168.42.83:3003`** (accès LAN direct, toujours actif — `verifier-deploiement.ps1`
    s'en sert) → **contexte NON sécurisé** : ces API sont **absentes**.

  **Conséquence pratique : on ne peut pas se contenter de « on est en HTTPS maintenant ».** Le
  même utilisateur bascule d'une route à l'autre selon qu'il est chez lui ou en VPN. Les helpers
  ci-dessous restent donc **obligatoires** — ils tentent l'API moderne d'abord et retombent
  sinon, ce qui les rend justes sur les deux chemins sans rien savoir de l'infrastructure.
  Pour une fonctionnalité qui ne PEUT pas se replier (aperçu caméra), tester
  **`window.isSecureContext`** et proposer l'alternative — jamais supposer.

  Les API concernées :
  - `crypto.randomUUID()` → **absent** → utiliser **`frontend/src/utils/uuid.ts`** (`uuid()`).
  - `navigator.clipboard` → **absent** → utiliser **`frontend/src/utils/clipboard.ts`** (`copierTexte()`,
    repli `<textarea>` + `execCommand`). **NE JAMAIS appeler `navigator.clipboard`/`crypto.randomUUID`
    directement dans le code frontend.**
  - `navigator.mediaDevices` / `getUserMedia()` → **le seul cas sans repli possible**. Un aperçu
    caméra dans la page ne marche QUE par la route HTTPS. Deux façons de faire, et la seconde
    reste préférable :
    - `<input type="file" accept="image/*" capture="environment">` marche **partout**, y compris
      en HTTP : c'est l'appareil photo **du système** qui capture. À privilégier.
    - un aperçu intégré ne s'active que derrière `window.isSecureContext`, avec l'`input` en repli.
    ⚠️ **Un VPN n'y change rien** — seul le **schéma de l'URL** compte : `http://` reste non
    sécurisé, même dans un tunnel chiffré. C'est bien le **proxy TLS** qui change la donne, pas le VPN.
  - **Checklist à VÉRIFIER pour tout bouton « Copier » (ou id généré) ajouté/modifié** : passe par le
    helper, et **teste par la route HTTP** (`http://192.168.42.83:3003`) — en HTTPS le bug est
    invisible. Autres API à surveiller de même : `crypto.subtle`, `navigator.share`, notifications,
    géolocalisation.
- **Tika et les ZIP** : Tika peut extraire le contenu de chaque fichier dans un ZIP via `/rmeta`. Utiliser cet endpoint pour les ZIP.
- **Un contenu peut exister en PLUSIEURS fiches** *(09/10/2026)*. Une copie d'un fichier déjà
  indexé devient une fiche à part, liée par `documents.doublon_de` (texte et métadonnées IA repris,
  **pas** les embeddings). Ne jamais écrire `scalar_one_or_none()` sur `hash_sha256` : ça plante
  dès la 2ᵉ fiche. La recherche plein texte et « Relancer l'IA » **excluent** les copies. Ne pas
  passer `entites=None` à `MetadonneeIA` : SQLAlchemy écrit le JSON `null`, que le déclencheur de
  recherche refuse — visible seulement sur PostgreSQL, d'où l'intérêt de `/verify`. Le texte d'un
  document est **plafonné à 800 000 caractères** (`extraction.TEXTE_MAX`) : au-delà, la colonne
  `tsv` (1 Mo) fait échouer l'INSERT.
- **Le NAS est lu avec le compte `svc-ged`** *(05/12/2026, plan partages NAS étape 8)* : lecture sur les
  partages suivis (et dossier par dossier dans `homes`), écriture sur `Scan` seulement, `docker` refusé.
  Suivre un nouveau partage = d'abord lui donner la lecture dans DSM, sinon il passe « en panne ». Une
  fonction qui écrit ailleurs que dans `Scan` (corbeille de la GED…) échoue : les déplacements et
  suppressions de fichiers relèvent du Rangement (`svc-rangement`).
- **Requêtes sur `documents` : jamais de décompression du texte** *(étape 15, 05/12/2026)*. `documents.texte_len` (taille de `texte_extrait` en octets) est tenue à jour par un événement ORM à chaque écriture ; les compteurs et filtres « avec / sans texte » l'utilisent (`texte_len > 0`) — jamais `length(coalesce(texte_extrait,''))`. NULL = inconnue (base d'avant la colonne, remplie par le worker, `database.remplir_texte_len`) : ne pas la lire comme « vide ». Une écriture en SQL brut de `texte_extrait` doit écrire `texte_len` aussi. Les lots (`reenrich-batch`…) chargent `_select_leger()` (sans texte ni métadonnées Tika) ; supprimer en masse = `desindexation.retirer_selection`, pas `db.delete` en boucle. Tout `LIKE` de chemin passe par `utils/sql_like.py` (`commence_par`, `motif_like` : `_` et `%` échappés). Les index lourds (`database.INDEX_LOURDS`, CONCURRENTLY) sont créés par le worker, pas au démarrage. `GET /api/documents` sans filtre renvoie un total estimé (`total_approx: true`). Toute clé étrangère vers `documents` doit être indexée ; toute écriture en masse sur `documents` réécrit les deux GIN (`tsv`, `fts`) et pèse en WAL : la faire par petits lots espacés (cf. `remplir_texte_len`, réglages `texte_len_lot` / `texte_len_pause_s` / `texte_len_remplissage`). Le remplissage de `texte_len` est ARRÊTÉ par défaut (`texte_len_remplissage` = "0") : l'admin le met à "1" en base après avoir vérifié le disque ; les compteurs restent justes sans lui (repli `octet_length`).
- **Tika principal = PC-GAME, repli = LXC** *(v1.134.0, 09/10/2026)* : `tika_url` =
  `http://192.168.42.130:9997` (conteneur `matotheque-tika`, 6 cœurs / 6 Go), `tika_url_repli` =
  `http://tika:9998`. Même scan : 19 s contre 169 s. Bascule sur échec de CONNEXION uniquement.
  L'AIGUILLEUR ne relaie pas Tika (décision partagée avec sa session). Le 9998 de PC-GAME est un
  AUTRE Tika (`tender_roentgen`, arrêté, réseau `ia-maison`) : ne pas le confondre.
- **llama3.1 abîme les accents dans un JSON** *(mesuré le 03/12/2026, vrai Ollama)* : il écrit souvent
  `é` en `é`… et se trompe de code une fois sur deux (« crìhe », « dâpporter »), avec ou sans
  `format="json"`. Pour un TEXTE à relire en français (titre, note, lieu), prendre l'usage `rapport`
  (ministral-3:14b) — c'est le choix de `mail.rdv` / `mail.tache`. Rappel : une demande INTERACTIVE ne
  porte jamais un usage de fond (`enrichissement`, `embeddings`, `vision` : cf. `prompts.usage_pour`).
  Et ce qu'un modèle calcule mal (jour de la semaine d'une date), on le vérifie en code.
- **Tika est ÉPINGLÉ (`apache/tika:4.0.0-full`), et on ne l'engorge pas** *(09/10/2026)*. `latest-full`
  est passé de Tika 3 à 4 en silence : le texte de `/rmeta` a changé de clé (`X-TIKA:content` →
  `tk:content`), 473 documents ont été indexés « sans texte », donc sans IA. Le code lit les deux
  clés (`extraction._contenu_tika`). Tika 4 **refuse de démarrer** avec une config XML (JSON
  désormais) : aucune config n'est montée, l'OCR français marche sans. Côté appels : **une
  extraction à la fois** au total, tous processus (`tika_concurrence`, verrou en base), **10 min** de délai de lecture, **pas
  de nouvel essai sur un délai dépassé** — à 5 envois simultanés, 60 s et 3 essais, 325 documents
  finissaient en erreur. Avant de monter Tika de version : repasser un banc (clé du contenu, OCR,
  charge) sur une pile jetable.
- **Ollama et la mémoire** : 16 Go de VRAM partagés (JARVIS, Foulée). Le worker plafonne les
  tâches GPU (`concurrence_gpu`) et sert l'interactif avant les lots. Détail : docs/ia-locale-pc-game.md.
- **Un job de fond = UN modèle** *(12/11/2026)*. Ollama ne garde que deux modèles chargés et le
  traitement de fond en emploie trois : un job qui enchaîne vision, enrichissement et embeddings
  fait recharger un modèle à chaque document (1 888 chargements le 11/11, délais dépassés en
  série ; 64 après correction). Tout nouveau traitement de fond s'ajoute comme une **étape** de la
  file (`job_worker`, étapes `contenu` / `enrich` / `embed`), jamais comme un job à plusieurs
  modèles. Un incident passager (délai dépassé, 504) lève `EchecPassager` : le job est **reporté**,
  pas rejoué tout de suite, et on ne change de modèle que si le modèle demandé est absent. Hors de
  la plage horaire réglée (Paramètres › Maintenance), les lots attendent comme en pause IA.
  Détail : docs/plan-lots-ia-par-modele.md.
- **Taille du contexte** : `num_ctx` = 16384, envoyé à CHAQUE génération (`OLLAMA_NUM_CTX`) et
  aligné sur `OLLAMA_CONTEXT_LENGTH` du PC-GAME — un écart force le rechargement du modèle
  partagé (signalé par le diagnostic IA). Au-delà, Ollama coupe le DÉBUT du prompt, donc les
  consignes : cause des 1 220 docs « enrichis » à vide (16/09/2026).
- **pgvector dimensions** : qwen3-embedding:8b = 4096 dims, au-delà de la limite d'index (2000).
  Recherche via `embedding_small` (Matryoshka 1024d, HNSW) — voir le schéma ci-dessus.
- **État d'une tâche = en base, jamais en mémoire** : le backend tourne avec `uvicorn --workers 2`.
  Un dict par process n'est vu que par la moitié des requêtes (comparatif et rapport libre,
  corrigés en v1.110/v1.111). Toute génération longue passe par le worker durable.
- **Journaux de prod : chercher dans `journalctl` du LXC, pas `docker compose logs`** *(02/12/2026)*. Le pilote
  de journaux est `journald`, et **chaque déploiement recrée les conteneurs** : `docker compose logs` ne montre
  que l'instance courante. Les gels de la vigie (« Boucle asyncio bloquée »), les synchros d'agenda, etc. se
  retrouvent sur plusieurs jours avec `journalctl --since … -o cat | grep …`.
- **Paramètres est réservé aux administrateurs** (`utils/acces.ts`, `CHEMINS_ADMIN`). Un réglage PERSONNEL
  (boîtes mail, signature, modèles de mail) vit donc ailleurs : *Mes mails › Mes boîtes* (`/mails/boites`),
  *Mes mails › Modèles*. Ne pas y renvoyer un utilisateur par un lien ou un message d'aide *(01/12/2026)*.
- **Agendas CalDAV lents** *(02/12/2026, PRO-MIS/Dolibarr)* : un serveur qui ne finit pas un `calendar-query`
  borné en dates en 60 s bascule SEUL en lecture « par liste » (`PROPFIND` puis `calendar-multiget` par paquets
  de 50, comme DAVx⁵), mémorisée (`agenda_sources.lecture_liste`). Un lien iCal peut aussi servir à la relecture
  (`url_lecture_chiffree`), l'écriture restant en CalDAV.
- **Un seul explorateur de dossiers** (`components/explorateur/`, maquette A) : GED › Dossiers, Sources ›
  Indexés, Rangement › Carte. Un nouvel écran qui parcourt des dossiers le réutilise (colonnes et sélection en
  props) au lieu d'écrire un arbre de plus. Côté serveur : `GET /api/documents/dossiers`, agrégé en SQL.
- **Bancs de bout en bout Rangement + Mails** *(03/12/2026)* : `bash scripts/e2e-modules/lancer.sh`
  (Git Bash) monte une pile JETABLE (Postgres, GreenMail, API 2 processus + `worker.py`, bac à sable en volume)
  et joue carte → plan → lot rangé → annulé, puis boîte → relève → lecture → brouillon → envoi → PJ vers GED.
  À relancer après toute modification de ces modules. Seul `worker.py` traite `mail_releve` (l'API avec
  `RUN_WORKER=true` ne l'importe pas) ; les routes mail exigent une session (409 sinon).
- **IMAP : l'ordre des attributs d'un FETCH est libre** (RFC 3501) : GreenMail rend
  `1 (BODYSTRUCTURE (…) UID 1)`. Ne jamais chercher « UID n BODYSTRUCTURE » par regex : lire la liste
  d'attributs (`services/mail/structure.structures_par_uid`). Défaut trouvé par le banc e2e : PJ jamais
  inventoriées sur un tel serveur.
- **Drag & drop de dossiers** : Le drag & drop de dossiers dans un navigateur nécessite l'API `DataTransferItem.webkitGetAsEntry()`. Ce n'est pas standard mais supporté par Chrome, Edge, Firefox. Prévoir un fallback avec `<input webkitdirectory>`.
- **Encodage** : Tika gère bien l'encodage mais vérifier les fichiers XLSX avec du contenu non-UTF8.
- **Templates DOCX** : Utiliser `docxtpl` (basé sur Jinja2). Les champs dans le template doivent être marqués avec `{{ champ }}`. Le LLM doit retourner un JSON avec les valeurs de chaque champ.

- **Ollama : jamais `/v1/*`** *(règle de mémoire)* : sur `/v1/*`, `num_ctx` et `keep_alive` sont perdus en silence.
  Rester sur `/api/*`. Seule exception : un modèle GECO (`geco/<id>`) passe par `/v1/chat/completions` de l'AIGUILLEUR
  (`services/ollama_service.py`).
- **Vitest d'un worktree : lancer depuis PowerShell** (`C:\`) ; depuis Bash, vitest échoue au hasard via la jonction
  `node_modules`. **Retirer la jonction `node_modules` avant `deployer.ps1`** (trois récidives, la dernière le 28/11/2026).
- **SQLite en CI** : un `uuid.UUID` natif n'est pas accepté au binding SQLAlchemy sous SQLite (95 tests KO). Binder
  `str(uuid)` ; `tests/conftest.py` fait déjà la conversion.
- **Rangements physiques = Thomas, depuis l'application.** Aucun script de session ne déplace ni ne range un fichier du
  NAS. `/organize/apply` est retiré (`routers/organize.py`) : seul le Rangement déplace, et c'est Thomas qui range.
- **Règle d'architecture** : aucun `import` de `services` vers `routers`, ni de `routers` vers `routers`. Mesure du
  05/12/2026 : 28 et 25 imports de ce type existent encore. Le test `tests/test_architecture.py` qui les interdira vient
  avec l'étape 11 de `docs/plan-coherence-structure-2026-12.md`.
- **Worktree GED-LOCAL principal : il peut être très en retard sur `main`.** Toujours partir de `gitea/main`
  (`git fetch gitea`), jamais de l'état local.
- **Sessions concurrentes** : plusieurs sessions écrivent dans le même dépôt. Jamais `git add -A` (ni `git add .`) ;
  relire le `VERSION` de `gitea/main` avant toute release.
