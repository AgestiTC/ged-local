# CLAUDE.md — Projet Matothèque (repo AgestiTC/ged-local · ex-« DocFlow AI »)

> **Nommage** : marque produit = **Matothèque** · repo Git = `AgestiTC/ged-local` ·
> identifiants techniques (DB, images GHCR) restés `docflow-*`. Aligné sur le modèle
> docker AgestiTC. Plan & avancement : [ROADMAP.md](ROADMAP.md).

## 🎯 Vue d'ensemble du projet

**Matothèque** est une plateforme locale de gestion documentaire intelligente composée de deux modules principaux :

1. **Rapports** — Génération automatique de rapports/classements (libre, template, comparatif) à partir de documents (PDF, PPTX, PPSX, DOCX, XLSX, ZIP…) via IA locale
2. **GED** — Gestion Électronique de Documents locale avec recherche hybride (full-text + sémantique)

S'y ajoutent : **Sources NAS/SMB** (indexer les partages), **Doublons** (détection + quarantaine),
**Antivirus** (ClamAV à l'indexation), **Administration des modèles IA**. Le tout **local par
défaut**, IA via Ollama.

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
| **Open-WebUI** | Chat IA (usage séparé, pas dans ce projet) | `http://localhost:3000` |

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
| `nomic-embed-text:latest` (274 Mo) | **Repli** des embeddings (`OLLAMA_MODEL_EMBEDDING_FALLBACK`) — compte comme utilisé. | ✅ |
| `qwen3.6-uncensored:35b-a3b-q4` (MoE 34.7B, 8/256 experts actifs, Q4_K_M, 22 Go) | Non câblé dans Matothèque (usage direct hors app). Déborde de la VRAM mais reste à **25,3 tok/s** : un MoE n'active qu'une fraction de ses poids. | ➖ |

> **Un dense de 27B et plus ne tient pas** sur 16 Go (~16,5 Gio de poids) : viser un MoE, ou du
> dense ≤ 14B. Et **jamais de Q8_0 sur un gros modèle** : mesuré −58 % de débit face au Q4_K_M,
> pour une perte de qualité faible.
>
> **Avant tout ménage de modèles**, lancer *Paramètres › Demandes Mise à jour internet ›
> **Analyser*** : Ollama est partagé, et un usage qui pointe vers un modèle supprimé échoue en
> silence. *Paramètres › Services & modèles IA › **Mettre à jour le tableau*** recalcule le
> tableau comparatif et les recommandations par usage depuis les modèles réellement installés.

> **🔀 Passerelle IA locale (partagée, à venir)** — Ollama est **mutualisé** avec d'autres projets
> (ex. FOULEE, cf. [[ollama-partage-foulee-convention]]). Plutôt que chaque app réimplémente routage /
> fallback / keep-alive / file GPU, une **passerelle IA locale** centralisera « quel modèle, pourquoi »,
> la **priorité GPU** (interactif > batch) et l'**observabilité** — tout en **garantissant le 100 % local**
> (elle ne parle qu'à Ollama/Voxtral en local ; les MAJ de modèles restent une action Internet confirmée
> à part). Les apps n'appellent plus qu'une **intention** (`usage`), pas un nom de modèle. Matothèque, dont
> la logique de routage (`runtime_config.model_for` + fallback famille) sert de **blueprint**, en sera le
> **1ᵉʳ client**. Conception détaillée : **[docs/passerelle-ia-locale.md](docs/passerelle-ia-locale.md)**.

### Stack à mettre en place

| Composant | Rôle |
|-----------|------|
| **PostgreSQL 16 + pgvector** | Base de données : documents, métadonnées, embeddings vectoriels |
| **FastAPI (Python 3.11+)** | API backend / orchestrateur |
| **React 18 + TypeScript + Vite** | Interface web |
| **TailwindCSS** | Styling |
| **Docker Compose** | Déploiement de l'ensemble |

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

```
matothèque/   (repo AgestiTC/ged-local · marque « Matothèque » · images GHCR docflow-*)
├── VERSION                       # source de vérité version (→ /api/version)
├── docker-compose.yml            # PROD : init + postgres + tika + clamav 🆕 + backend + frontend
├── docker-compose.dev.yml        # DEV « tout en conteneurs » (Dockerfile.dev + hot-reload) 🆕
├── docker-compose.nas.yml        # déploiement NAS (images GHCR)
├── CLAUDE.md · MEMORY.md · README.md · README-UTILISATEUR.md 🆕 · DEVELOPMENT.md 🆕 · ROADMAP.md 🆕 · CHANGELOG.md
├── .claude/hooks/                # hooks versionnés : session-start-pull / security-check / end-warn 🆕
├── .github/                      # CI : build-push (tag-driven + verify) · security-audit · dependabot 🆕
├── scripts/                      # release · check-image-ready · validate · security-audit (.ps1) 🆕 · init-db.sql · seed-prompts.json
│
├── backend/                      # API FastAPI
│   ├── Dockerfile · Dockerfile.dev 🆕 · requirements.txt
│   ├── main.py · config.py · database.py · logger.py
│   ├── models/                   # SQLAlchemy : document, metadata, embedding, version, template, job, prompt, folder
│   │   ├── config.py             # 🆕 config en base (URLs services, modèle par défaut)
│   │   └── source.py             # 🆕 sources de fichiers (local | smb, identifiants chiffrés)
│   ├── services/                 # tika, ollama, extraction, embedding, search, report_generator, template_filler, export, folder_watcher, ged
│   │   ├── crypto.py             # 🆕 Fernet — chiffrement des secrets en base
│   │   ├── runtime_config.py     # 🆕 surcharge de config à chaud (base > env)
│   │   ├── smb_service.py        # 🆕 client SMB (pysmb) : partages / browse / fetch
│   │   ├── duplicate_service.py  # 🆕 détection de doublons (scan disque)
│   │   └── clamav_service.py     # 🆕 antivirus (scan à l'indexation)
│   ├── routers/                  # extract, generate, documents, search, export, folders, templates, upload, prompts, compare
│   │   ├── sources.py            # 🆕 /api/sources (CRUD, test, shares, browse, index)
│   │   ├── duplicates.py         # 🆕 /api/duplicates (scan, quarantine)
│   │   └── system.py             # 🆕 /api/version · /api/logs/tail · /api/system/{config,models,services,test}
│   ├── utils/ (chunker, file_utils, hash_utils) · tests/ · alembic/
│
├── frontend/                     # React 18 + Vite + Tailwind
│   ├── Dockerfile · Dockerfile.dev 🆕 · vite.config.ts · .env.development 🆕
│   └── src/
│       ├── api/ (client.ts · index.ts : documents, sources 🆕, duplicates 🆕, system 🆕, …)
│       ├── components/
│       │   ├── layout/ · files/ · reports/ (+ GroupBuilder, CompareProgress) · common/
│       │   └── ged/ (SearchBar, DocumentCard, TagManager, CategoryBrowser, VersionHistory, SourcesManager 🆕)
│       ├── hooks/ · stores/ (Zustand) · types/
│       └── pages/ (ReportsPage · GEDPage · SettingsPage · DuplicatesPage 🆕)
│
├── storage/ (documents, uploads, exports, templates, tika-config) · data/ (postgres, clamav 🆕)
└── ant-tool/   (gitignoré — prototype PowerShell de référence, cf. docs/plan-reorganisation-arborescence.md)
```

> 🆕 = ajouté depuis la refonte Matothèque (sources NAS/SMB, antivirus, doublons, admin modèles,
> docker de dev, alignement modèle AgestiTC). Détail des chantiers : [ROADMAP.md](ROADMAP.md).

---

## 🗄️ Schéma de base de données

### PostgreSQL + pgvector

```sql
-- Activer pgvector
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm; -- Pour la recherche full-text rapide

-- Table principale des documents
CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    chemin TEXT NOT NULL,                    -- Chemin absolu du fichier source
    nom TEXT NOT NULL,                       -- Nom du fichier
    extension TEXT NOT NULL,                 -- pdf, docx, pptx, xlsx, zip...
    type_mime TEXT,                          -- Retourné par Tika
    hash_sha256 TEXT NOT NULL,              -- Pour déduplication et versioning
    taille_octets BIGINT,
    date_import TIMESTAMPTZ DEFAULT NOW(),
    date_modification_fichier TIMESTAMPTZ,  -- Date de modif du fichier source
    date_derniere_extraction TIMESTAMPTZ,
    texte_extrait TEXT,                     -- Texte brut extrait par Tika
    tika_metadata JSONB,                    -- Métadonnées brutes Tika (JSON)
    statut TEXT DEFAULT 'pending',          -- pending, extracted, enriched, error
    erreur TEXT,                            -- Message d'erreur si échec
    source TEXT DEFAULT 'watch',            -- watch (dossier surveillé), upload, drag_drop
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_documents_hash ON documents(hash_sha256);
CREATE INDEX idx_documents_chemin ON documents(chemin);
CREATE INDEX idx_documents_statut ON documents(statut);
CREATE INDEX idx_documents_nom_trgm ON documents USING gin(nom gin_trgm_ops);
CREATE INDEX idx_documents_texte_fts ON documents USING gin(to_tsvector('french', texte_extrait));

-- Métadonnées enrichies par l'IA
CREATE TABLE metadonnees_ia (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID REFERENCES documents(id) ON DELETE CASCADE,
    categorie TEXT,                          -- Catégorie déterminée par le LLM
    sous_categorie TEXT,
    tags TEXT[],                             -- Tags extraits par le LLM
    resume TEXT,                             -- Résumé auto-généré
    langue TEXT,                             -- Langue détectée
    entites JSONB,                          -- Entités extraites : {personnes:[], dates:[], lieux:[], organisations:[]}
    mots_cles TEXT[],                       -- Mots-clés extraits
    niveau_confidentialite TEXT DEFAULT 'normal', -- normal, confidentiel, restreint
    modele_utilise TEXT,                    -- Nom du modèle Ollama utilisé
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(document_id)
);

CREATE INDEX idx_meta_categorie ON metadonnees_ia(categorie);
CREATE INDEX idx_meta_tags ON metadonnees_ia USING gin(tags);

-- Embeddings vectoriels pour la recherche sémantique
CREATE TABLE embeddings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,           -- Index du chunk dans le document
    chunk_text TEXT NOT NULL,               -- Texte du chunk
    embedding vector(4096),                 -- Vecteur (qwen3-embedding:8b = 4096 dims)
    modele_embedding TEXT DEFAULT 'qwen3-embedding:8b',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_embeddings_document ON embeddings(document_id);
-- ⚠️ pgvector n'indexe PAS au-delà de 2000 dims (HNSW comme ivfflat) : la colonne 4096d n'est pas
-- indexée. La recherche passe par `embedding_small` (préfixe Matryoshka 1024d, index HNSW créé
-- à chaud par job_worker.py), avec repli sur un scan complet 4096d tant que l'index n'est pas prêt.

-- Historique des versions de documents
CREATE TABLE versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID REFERENCES documents(id) ON DELETE CASCADE,
    numero_version INTEGER NOT NULL,
    hash_sha256 TEXT NOT NULL,
    taille_octets BIGINT,
    date_detection TIMESTAMPTZ DEFAULT NOW(),
    diff_resume TEXT,                       -- Résumé des changements par le LLM
    chemin_archive TEXT                     -- Chemin vers la version archivée si conservée
);

CREATE INDEX idx_versions_document ON versions(document_id);

-- Templates de documents (pour le remplissage)
CREATE TABLE templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nom TEXT NOT NULL,
    description TEXT,
    type TEXT NOT NULL,                     -- docx, pdf
    chemin_fichier TEXT NOT NULL,           -- Chemin vers le fichier template
    champs JSONB,                          -- Liste des champs à remplir [{nom, type, description}]
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Prompts pré-enregistrés
CREATE TABLE prompts_presets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nom TEXT NOT NULL,
    description TEXT,
    prompt_text TEXT NOT NULL,
    categorie TEXT,                         -- rapport, classement, extraction, analyse
    modele_prefere TEXT,                    -- Modèle Ollama recommandé
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- File d'attente des jobs
CREATE TABLE jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    type TEXT NOT NULL,                     -- extraction, enrichissement, rapport, embedding
    statut TEXT DEFAULT 'pending',          -- pending, running, completed, failed
    document_id UUID REFERENCES documents(id),
    parametres JSONB,                       -- Paramètres du job
    resultat JSONB,                         -- Résultat du job
    erreur TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);

CREATE INDEX idx_jobs_statut ON jobs(statut);
CREATE INDEX idx_jobs_type ON jobs(type);

-- Dossiers surveillés
CREATE TABLE dossiers_surveilles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    chemin TEXT NOT NULL UNIQUE,
    nom_affichage TEXT,
    actif BOOLEAN DEFAULT true,
    recursive BOOLEAN DEFAULT true,         -- Surveiller les sous-dossiers
    extensions_filtrees TEXT[],             -- Filtrer par extension (null = tout)
    intervalle_scan_secondes INTEGER DEFAULT 300,  -- 5 min par défaut
    dernier_scan TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

---

## 🔌 API Endpoints détaillés

### Extraction & Upload

```
POST   /api/upload                    # Upload fichier(s) — supporte multipart + drag & drop
POST   /api/upload/folder             # Upload dossier complet (drag & drop dossier)
POST   /api/upload/zip                # Upload ZIP → extraction automatique
POST   /api/extract/{document_id}     # Relancer l'extraction d'un document
GET    /api/extract/status/{job_id}   # Statut d'un job d'extraction
```

### Documents (CRUD)

```
GET    /api/documents                 # Liste documents (pagination, filtres)
GET    /api/documents/{id}            # Détail d'un document
GET    /api/documents/{id}/text       # Texte extrait
GET    /api/documents/{id}/metadata   # Métadonnées IA
GET    /api/documents/{id}/versions   # Historique versions
DELETE /api/documents/{id}            # Supprimer un document de l'index
```

### Génération de rapports

```
POST   /api/generate/report           # Générer un rapport libre
  Body: {
    document_ids: string[],           # Documents sélectionnés
    prompt: string,                   # Prompt utilisateur
    model: string,                    # Modèle Ollama (vide = « Auto » : usage_models.rapport)
    output_format: "markdown" | "text"
  }

POST   /api/generate/fill-template    # Remplir un template
  Body: {
    document_ids: string[],
    template_id: string,
    instructions: string,             # Instructions supplémentaires
    model: string
  }

GET    /api/generate/status/{job_id}  # Statut de la génération
GET    /api/generate/stream/{job_id}  # Stream SSE du rapport en cours
```

### Export

```
POST   /api/export/pdf                # Exporter en PDF
  Body: { content: string, title: string }

POST   /api/export/docx               # Exporter en DOCX
  Body: { content: string, title: string }
```

### Recherche (GED)

```
GET    /api/search?q=...&type=hybrid  # Recherche hybride (full-text + sémantique)
GET    /api/search?q=...&type=text    # Recherche full-text uniquement
GET    /api/search?q=...&type=semantic # Recherche sémantique uniquement
GET    /api/search/tags               # Liste tous les tags
GET    /api/search/categories         # Liste toutes les catégories
```

### Dossiers surveillés

```
GET    /api/folders                    # Liste dossiers surveillés
POST   /api/folders                   # Ajouter un dossier à surveiller
PUT    /api/folders/{id}              # Modifier config surveillance
DELETE /api/folders/{id}              # Retirer un dossier
POST   /api/folders/{id}/scan         # Forcer un scan immédiat
GET    /api/folders/browse?path=...   # Naviguer dans le système de fichiers
```

### Templates

```
GET    /api/templates                 # Liste templates disponibles
POST   /api/templates                 # Upload nouveau template
GET    /api/templates/{id}            # Détail template + champs détectés
DELETE /api/templates/{id}            # Supprimer template
```

### Prompts pré-enregistrés

```
GET    /api/prompts                   # Liste prompts presets
POST   /api/prompts                   # Créer un preset
PUT    /api/prompts/{id}              # Modifier
DELETE /api/prompts/{id}              # Supprimer
```

---

## 🖥️ Spécifications de l'interface web

### Page Rapports (page principale)

**Layout :** 3 colonnes responsive → sidebar gauche (fichiers) + centre (prompt + config) + droite (résultat)

**Colonne gauche — Sélection de fichiers :**
- Arborescence des dossiers surveillés avec cases à cocher
- Indicateur de statut par fichier : ● vert (indexé), ● orange (en cours), ● rouge (erreur), ● gris (non indexé)
- Barre de recherche rapide pour filtrer les fichiers
- **Zone drag & drop** en haut : glisser-déposer fichiers, dossiers entiers, ou ZIP
  - Accepte : `.pdf`, `.docx`, `.pptx`, `.ppsx`, `.xlsx`, `.zip`
  - Feedback visuel : bordure en pointillés qui s'illumine au survol
  - Barre de progression pour l'upload et l'extraction
  - Pour les ZIP : extraction automatique, affichage du contenu après extraction
  - Pour les dossiers : récursion automatique, affichage de l'arborescence
- Multi-sélection avec Ctrl+clic et Shift+clic
- Bouton "Tout sélectionner" / "Tout désélectionner"

**Colonne centrale — Configuration :**
- Sélecteur de mode : "Rapport libre" | "Remplir un template" | "Classement/Tri"
- Éditeur de prompt (textarea redimensionnable avec coloration syntaxique basique)
- Dropdown prompts pré-enregistrés avec bouton "Sauvegarder ce prompt"
- Sélecteur de modèle Ollama (dropdown avec indication de taille/vitesse)
- Si mode "Template" : zone d'upload du template DOCX/PDF + prévisualisation des champs détectés
- **Bouton "Générer"** (gros, bien visible, en bas)
- Indicateur de tokens estimés / temps estimé

**Colonne droite — Résultat :**
- Prévisualisation du rapport en markdown rendu
- Barre d'outils : "Exporter PDF" | "Exporter DOCX" | "Copier" | "Régénérer"
- Édition inline du résultat avant export
- Historique des rapports précédents (accordéon)

### Page GED

**Layout :** Barre de recherche en haut + grille de résultats

- **Barre de recherche unifiée** : texte libre → recherche hybride (full-text + sémantique)
- Filtres latéraux : par catégorie, tags, type de fichier, date, dossier source
- **Grille de résultats** : cartes de documents avec miniature, titre, catégorie, tags, score de pertinence
- **Fiche document** (panneau latéral ou modal) : prévisualisation, métadonnées complètes, résumé IA, tags éditables, historique des versions, bouton "Utiliser dans un rapport"
- **Zone drag & drop** globale pour ajouter des documents à la GED
- Statistiques : nombre de documents, répartition par catégorie, espace utilisé

### Page Paramètres

- Gestion des dossiers surveillés (ajouter/retirer/configurer)
- Configuration des modèles Ollama (modèle par défaut, paramètres)
- Gestion des prompts pré-enregistrés
- Gestion des templates
- Statistiques système (espace disque, nombre de documents, état des services)
- URLs des services (Tika, Ollama, PostgreSQL)
- Test de connexion pour chaque service

---

## 🔄 Flux de traitement des documents

### Flux d'extraction (quand un fichier est détecté ou uploadé)

```
1. Fichier détecté (synchro d'une Source par le worker) ou uploadé (API upload / drag & drop)
   │
2. Calcul hash SHA256
   │ → Si hash existe déjà → vérifier si même chemin (doublon) ou nouveau chemin (copie)
   │
3. Insertion dans `documents` (statut = 'pending')
   │
4. Création job d'extraction (table `jobs`)
   │   → L'IA est faite ensuite par TROIS jobs chaînés, un modèle chacun : `ia_contenu` (vision,
   │     seulement si Tika ne rend pas de texte), `ia_enrich` (étape 7), `ia_embed` (étape 8).
   │     Chaque job met le suivant en file ; le worker vide une étape avant de passer à l'autre.
   │
5. Appel Tika Server :
   │   PUT http://tika:9998/rmeta/text  (avec le fichier)
   │   → Récupère texte + métadonnées complètes
   │   → Si ZIP : Tika extrait chaque fichier du ZIP individuellement
   │
6. Stockage texte_extrait + tika_metadata dans `documents`
   │   → Statut = 'extracted'
   │
7. Enrichissement IA (Ollama) :
   │   → Prompt système : "Analyse ce document et retourne un JSON avec :
   │     categorie, sous_categorie, tags[], resume, langue, entites, mots_cles"
   │   → Modèle : usage « enrichissement » (llama3.1 par défaut), repli même famille ;
   │     une réponse SANS catégorie est un échec (nouvel essai, puis modèle suivant)
   │   → Stockage dans `metadonnees_ia`
   │
8. Génération embeddings :
   │   → Découpage en chunks (500 tokens, overlap 50)
   │   → Par paquets de 32 chunks : POST http://ollama:11434/api/embed
   │     avec modèle qwen3-embedding:8b (pas de modèle de secours : un document n'a jamais de
   │     vecteurs de deux modèles)
   │   → Stockage dans `embeddings`
   │
9. Statut final = 'enriched'
```

### Flux de génération de rapport

```
1. Utilisateur sélectionne des documents + écrit un prompt
   │
2. API récupère les textes extraits des documents sélectionnés
   │
3. Construction du contexte :
   │   "Voici les documents à analyser :
   │    --- Document 1 : {nom} ---
   │    {texte_extrait (tronqué si nécessaire)}
   │    --- Document 2 : {nom} ---
   │    {texte_extrait}
   │    ...
   │    --- Instruction ---
   │    {prompt utilisateur}"
   │
4. Job durable `rapport` (worker, prioritaire sur les lots) → Ollama en streaming (usage
   « rapport » ou modèle choisi), texte partiel écrit en base, relu par le flux SSE
   │   → SSE vers le frontend pour affichage progressif
   │
5. Rapport stocké en mémoire (pas en DB sauf si sauvegarde demandée)
   │
6. Export : markdown → PDF (via weasyprint) ou DOCX (via python-docx)
```

---

## ⚙️ Configuration Docker Compose

```yaml
# docker-compose.yml — Structure attendue
services:
  # PostgreSQL avec pgvector
  postgres:
    image: pgvector/pgvector:pg16
    ports: ["5432:5432"]
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./scripts/init-db.sql:/docker-entrypoint-initdb.d/init.sql
    environment:
      POSTGRES_DB: docflow
      POSTGRES_USER: docflow
      POSTGRES_PASSWORD: ${DB_PASSWORD}

  # Backend FastAPI
  backend:
    build: ./backend
    ports: ["8000:8000"]
    volumes:
      - ./storage:/app/storage
      - ${DOCUMENTS_ROOT}:/app/documents:ro  # Dossiers à surveiller (lecture seule)
    environment:
      DATABASE_URL: postgresql://docflow:${DB_PASSWORD}@postgres:5432/docflow
      TIKA_URL: http://tika:9998
      OLLAMA_URL: http://host.docker.internal:11434  # Ollama tourne sur l'hôte
    depends_on: [postgres]

  # Frontend React
  frontend:
    build: ./frontend
    ports: ["3001:80"]
    depends_on: [backend]

  # Tika (déjà existant, ajouter au compose si pas encore fait)
  tika:
    image: apache/tika:latest
    ports: ["9998:9998"]
```

**Note :** Ollama tourne déjà sur l'hôte, pas besoin de l'inclure dans le compose. Le backend y accède via `host.docker.internal` ou l'IP de l'hôte.

---

## 📝 Règles de développement

### Backend (Python / FastAPI)

- Python 3.11+ avec type hints partout
- FastAPI avec Pydantic v2 pour la validation
- SQLAlchemy 2.0 (style async) + Alembic pour les migrations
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
```

Le script fait, dans l'ordre, ce qui était enchaîné à la main — et chaque étape existe parce
que son absence a déjà coûté un incident :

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
base, elles, s'ajoutent seules au démarrage du backend (`database.py`, migrations à chaud) :
c'est ce qui rend `docker compose pull` suffisant côté schéma.

---

## 🚀 Phases de développement

### Phase 1 — Fondation (semaines 1-3)
1. `docker-compose.yml` avec PostgreSQL/pgvector
2. Backend FastAPI : squelette + modèles DB + migrations
3. Service Tika : client + tests avec chaque format
4. Service Ollama : client LLM + client embeddings
5. Pipeline d'extraction complet (fichier → texte → métadonnées → embeddings)
6. API upload avec support drag & drop (multipart)
7. ~~Workflow n8n : surveillance de dossiers~~ → synchro des Sources par le worker ; **n8n retiré le 18/11/2026** (v1.197.0), remplacé par le rattrapage de nuit

### Phase 2 — Interface & Rapports (semaines 4-6)
1. Frontend : setup Vite + React + Tailwind
2. Composant DropZone (drag & drop fichiers/dossiers/ZIP)
3. Navigateur de fichiers avec arborescence
4. Éditeur de prompt + sélecteur de modèle
5. Pipeline de génération de rapports (API + streaming SSE)
6. Prévisualisation + export PDF/DOCX
7. Gestion des templates (upload + remplissage)

### Phase 3 — GED (semaines 7-9)
1. Recherche hybride (full-text + vectorielle)
2. Interface GED : recherche + filtres + grille
3. Fiche document avec métadonnées éditables
4. Classement automatique à l'import
5. Gestion des versions
6. Détection de doublons

### Phase 4 — Polish (semaine 10)
1. Page paramètres
2. Gestion d'erreurs robuste
3. Tests end-to-end
4. Documentation utilisateur
5. Optimisations performances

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
  extraction à la fois** par processus (`tika_concurrence`), **10 min** de délai de lecture, **pas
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
