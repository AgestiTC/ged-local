# Plan — Cohérence, structure, sécurité et performance (audit du 05/12/2026)
> **État :** terminé — 17 étapes livrées (v1.290.0 → v1.304.0), tous les « bis » (v1.305.0, v1.306.0), 3 ter (v1.308.0) ; les restes acceptés sont listés dans la ROADMAP (épic Cohérence). Code audité : v1.289.0.

> Branche `audit/structure-2026-12` (worktree `c:/tmp/ged-audit`),
> code audité = `main` Gitea **v1.289.0**. Cinq relectures en lecture seule (frontend/menus, backend/modules,
> sécurité, plans/ROADMAP, performance) ont produit les constats ci-dessous ; chaque étape les cite
> (`fichier:ligne`). Les commandes `/orchestrate` par étape sont en fin de document.
>
> Règle de lecture : une étape = une livraison (`/orchestrate` puis `/livrer`), ROADMAP cochée à chaque fois.
> Les étapes d'un même lot sont indépendantes entre elles ; les lots se suivent dans l'ordre proposé mais
> peuvent s'entrelacer. Ce qui demande une **décision de Thomas** est marqué 🧑‍⚖️.

## Ce que l'audit a trouvé — en dix lignes

1. **Rien d'orphelin côté backend** : 60 routeurs tous montés, 62 modèles tous lus, aucun service sans importateur.
   Mais la **logique métier vit dans les routeurs** et les services la rappellent par 29 imports paresseux
   (`services → routers._helpers_privés`) ; le worker dépend de la couche HTTP.
2. **Frontend : ~900 lignes de code mort** (7 composants, 4 hooks et leurs tests, chaîne d'upload d'un store,
   `organizeApi` + 15 méthodes API), **menu plat de 15 entrées** alors que Paramètres est rangé en 7 thèmes,
   `/logs` sans entrée de menu, trois explorateurs de dossiers différents, carte document écrite trois fois.
3. **Sécurité** : conception solide (contrôle d'accès central à échec fermé, CSRF par Origin, secrets chiffrés,
   OIDC+PKCE) mais **deux trous hauts** : export PDF non assaini dans WeasyPrint (lecture de fichiers locaux
   possible), upload ZIP qui échappe à ClamAV ; plus SSRF iCal/IMAP ouverts au rôle utilisateur, en-têtes web
   absents, clé Fernet dans le volume sauvegardé, `auth_active` faux par défaut.
4. **Performance** : `length(texte_extrait)` décompresse 550 000 textes toutes les 15 s pendant les lots IA ;
   lots qui chargent les textes complets ; aucun réglage PostgreSQL ni limite mémoire ; pollings sans pause.
5. **Documentation de pilotage** : 7 plans affirment « rien n'est codé » pour des fonctions en prod ;
   ROADMAP de 3 349 lignes rangée par « Session », en-tête à v1.218.0 ; CLAUDE.md décrit l'appli d'avril
   (8 tables sur 88, 13 routeurs sur 60, n8n encore dans le flux). Le CHANGELOG, lui, est fiable.

## Fil conducteur : les 7 thèmes partout

Le seul regroupement thématique du produit est celui de Paramètres (`frontend/src/utils/themesParametres.ts`) :
**Documents · Intelligence artificielle · Communication · Personnel & foyer · Intégrations · Sécurité & accès ·
Système**. Ce plan l'étend au **menu principal**, à la **ROADMAP** et à **CLAUDE.md**, pour qu'un module soit
toujours rangé au même endroit quel que soit l'écran ou le document.

---

## Lot A — Sécurité (à livrer d'abord : constats hauts)

## Step 1 — Contenus non fiables : export PDF, ZIP antivirus, cadre des prompts

**Intent** : fermer les deux constats hauts et cadrer l'injection de prompt. Tout contenu venant d'un document,
d'un mail ou d'une page web est une donnée, jamais une instruction ni un chemin de fichier.

Constats :
- `backend/services/export_service.py:293-296` : `markdown.markdown()` laisse passer le HTML brut, puis
  `HTML(string=…).write_pdf()` sans `url_fetcher` ; titre non échappé (`:268,272-278`). Route
  `POST /api/export/pdf` (`backend/routers/export.py:56-80`) ouverte au rôle utilisateur.
- `backend/services/extraction.py:1158` (`process_zip`) n'appelle jamais `clamav_service.scan_file`, alors que
  `process_file` (`:728`) et `ia_contenu` (`:370`) le font. Entrée : `backend/routers/upload.py:206`.
- `backend/services/prompts.py` : prompts chat/RAG, `rapport`, `mail.reponse`, enrichissement sans consigne
  « contenu = donnée non fiable ».

Travaux :
- WeasyPrint : `url_fetcher` qui refuse tout schéma sauf `data:` ; assainir le HTML issu du Markdown (nh3) ;
  `html.escape` sur le titre (HTML et CSS).
- ZIP : scan ClamAV de l'archive avant Tika ; une archive `non_scanne` est refusée (pas indexée en silence).
- Prompts : un cadre commun (délimiteurs + consigne) injecté par `prompts.py` pour chaque contenu externe.

**Acceptance** :
1. Test : un Markdown contenant `<img src="file:///etc/hostname">` et `<link rel="attachment" href="file:///…">`
   produit un PDF sans la ressource et sans exception non gérée ; test : titre `<script>` échappé.
2. Test : un ZIP passé à `process_zip` déclenche `scan_file` ; un résultat infecté ou `non_scanne` lève et
   n'indexe rien.
3. Test : les prompts `rapport`, `chat`, `mail.reponse`, `enrich` contiennent le cadre « donnée non fiable ».

## Step 2 — Sorties réseau sous garde et authentification qui échoue fermé

**Intent** : un simple utilisateur ne doit pas pouvoir faire sonder le LAN par le serveur, ni bloquer la
connexion de tous ; l'application doit crier quand l'authentification est éteinte.

Constats :
- `backend/services/agenda/synchro.py:62-66` : GET libre de l'URL iCal, `follow_redirects=True`, sans
  `destination_publique` (appliqué pourtant à RSS `rss_service.py:217` et mail `routers/mail.py:678`).
- `backend/routers/mail.py:109,140` + `services/mail/connexion.py:40-47` : testeur IMAP/SMTP sur hôte:port
  libres, messages qui distinguent refusé/introuvable/délai = scanneur de ports ; même profil DAV
  (`services/dav/client.py:164`).
- `backend/routers/auth.py:109,157-161` : 200 appels anonymes à `/api/auth/login` bloquent la connexion
  10 min pour tout le monde.
- `backend/services/runtime_config.py:43` : `auth_active` = faux par défaut ; `services/acces.py:431` laisse
  tout passer dans ce cas, sans trace.
- `backend/routers/auth.py:273-276` : rôle relu seulement au login.

Travaux :
- `destination_publique.crochet_requete` sur iCal et sur les testeurs IMAP/SMTP/DAV ; message d'erreur
  uniforme (« connexion impossible ») pour un hôte non public ; 🧑‍⚖️ exceptions LAN « au cas par cas »
  (le NAS lui-même héberge IMAP/CalDAV : liste blanche en base, admin).
- Limite par IP sur `/api/auth/login` (fenêtre glissante en base, pas en mémoire : 2 workers).
- `auth_active` faux hors suspension explicite → bandeau rouge dans l'UI + ligne de log au démarrage +
  notification admin ; 🧑‍⚖️ inverser le défaut à `true` à la prochaine version majeure.
- Rôle relu depuis la table utilisateurs à chaque requête (déjà une requête par appel : jointure).

**Acceptance** :
1. Test : URL iCal `http://192.168.42.130:11434/` refusée avec le même message qu'un hôte inexistant ;
   hôte en liste blanche accepté.
2. Test : la 21ᵉ tentative de login d'une même IP en 1 min reçoit 429 ; une autre IP passe.
3. Test : `auth_active=false` sans suspension → `/api/auth/me` porte `alerte: "authentification éteinte"`
   et le journal contient l'avertissement.

## Step 3 — Durcissement infra : en-têtes web, clé Fernet, dépendances

**Intent** : poser les protections périphériques qui manquent et tenir les dépendances qui traitent du
contenu non fiable.

Constats :
- `frontend/nginx.conf:16` : seul `X-Content-Type-Options` ; pas de CSP, `frame-ancestors`, `Referrer-Policy`,
  `Permissions-Policy` ; HSTS à poser côté NPMplus.
- `backend/services/crypto.py:30-53` : clé `storage/.secret.key` écrite sans `chmod 600` ; dans
  `docker-compose.proxmox.yml:115-117` la clé et les dumps (`BACKUP_DIR`) partagent le volume sauvegardé.
  `decrypt()` rend `""` en silence (`:84`) et accepte le clair sans préfixe (`:80`).
- `backend/requirements.txt` : `fastapi==0.111.0` (Starlette 0.37, CVE-2024-47874), `python-multipart==0.0.9`
  (CVE-2024-53981), `cryptography==42.0.8` ; `httpx` listé deux fois (`:21,:53`) ; outils de dev dans l'image.
- `docker-compose.yml:72,113` : PostgreSQL et Tika publiés sur toutes les interfaces (dev seulement, à confirmer).

Travaux :
- nginx : CSP stricte compatible avec Vite (`script-src 'self'`, `connect-src 'self'` + SSE), `frame-ancestors
  'none'`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` minimale.
- `SECRET_KEY` fournie par `secrets/` Docker (déjà un dossier `secrets/` dans le dépôt) ; repli fichier en
  `0600` ; `decrypt` journalise un avertissement sur clé changée ou secret en clair.
- Monter FastAPI/Starlette, python-multipart, cryptography, weasyprint, pymupdf ; `requirements-dev.txt`
  séparé ; `pip-audit` + `npm audit --omit=dev` dans `.github/workflows/security-audit.yml`.
- Lier PostgreSQL/Tika à `127.0.0.1` dans le compose de dev.

**Acceptance** :
1. Suite backend + frontend verte après montée de versions ; `tsc` vert.
2. Test nginx (fichier de conf) : en-têtes présents dans la réponse de `/` (test d'intégration de la pile
   jetable `/verify`).
3. `pip-audit` en CI sans vulnérabilité haute ; démarrage sans `SECRET_KEY` écrit la clé en `0600`.

Hors périmètre : HSTS (côté NPMplus, à faire par Thomas), publication de `backend:8000` (choix d'infra prod).

---

## Lot B — Vérité documentaire (avant de toucher au reste : c'est ce qu'on lit en premier)

## Step 4 — Plans : clore, corriger, fusionner

**Intent** : qu'aucun plan ne dise le contraire du code. Un plan terminé porte un bandeau « clos, voir
CHANGELOG vX » ; les doublons sont fusionnés.

Constats (audit documentaire) :
- En-tête faux : `docs/plan-partages-nas.md` (« étapes 1-2, rien codé » vs v1.289.0 et étape 8 faite dans son
  corps), `plan-mails-agenda-contacts-taches.md` (« D0, rien codé » vs v1.231→v1.284), `plan-sagas-films.md`,
  `plan-catalogue-huggingface.md`, `plan-connecteur-huggingface.md`, `plan-observabilite-logs.md`,
  `plan-page-creer-rendu.md`.
- Sans aucun état : connecteurs-cloud, dossiers-import-sous-dossier-geco, logs-historique, mails-tri-pj,
  parametres-regroupement, perf-2026-09, audit-2026-09.
- Doublons : HF ×2 → un ; Logs ×2 → une note d'archive ; BookStack ×5 (dont `PLAN-bookstak.md` à la racine)
  → `plan-passerelle-wiki-multiprojets.md` (socle) + `plan-doc-applis-vers-bookstack.md` (usage) ; mails ×3
  à numérotations croisées → un index en tête de `plan-mails-agenda-contacts-taches.md` qui renvoie aux deux
  autres ; `plan-reorganisation-nas-mato.md` → noter ce que partages-nas a réalisé (homes/Tom, svc-ged).
- `README.md` et `MEMORY.md` racine encore « DocFlow AI » (mixtral, ports 3001/8000, clone `tclement/docflow`).

Travaux : bandeau d'état normalisé en tête de chaque plan (`État : terminé vX / en cours / dormant /
abandonné`), fichiers fusionnés avec renvoi, `PLAN-bookstak.md` déplacé sous `docs/` et clos, README réécrit
court (Matothèque, ports, renvoi README-UTILISATEUR + wiki), `docs/README.md` = index des plans par thème.

**Acceptance** :
1. Chaque `docs/plan-*.md` commence par une ligne `> **État :** …` (script de contrôle dans `scripts/`).
2. Aucun plan ne contient « rien n'est codé » pour une fonction présente dans CHANGELOG.
3. `README.md` ne mentionne plus DocFlow, mixtral ni n8n.

## Step 5 — ROADMAP rangée par thème, archive des « Sessions »

**Intent** : une ROADMAP lisible en une page par thème, quatre blocs fixes (Fait / En cours / À faire /
Idées), les sessions historiques intactes mais déplacées.

Constats : `ROADMAP.md` 3 349 lignes, ~45 sous-sections « Session AAAA-MM-JJ » non chronologiques (25/11 ×3,
06/09 ×7), en-tête « 1.218.0 », « Statut général » qui annonce les connecteurs cloud (dormants depuis
juillet), 9 `[ ]` SMTP livrés (Session 13/09), « `[~]` reste étape 19 » (l.3126) vs « étape 19 `[x]` »
(l.66), « Regroupement par dossier source » `[ ]` (l.2932) couvert par GED › Dossiers v1.272.0, Acquis citant
n8n (l.30). Orphelins de ROADMAP : projets-creer, passerelle-wiki, parametres-regroupement,
reorganisation-nas-mato ; modules sans aucune doc : Musique, Vidéo, Liens, Publications.

Structure cible :
```
# ROADMAP — Matothèque   (en-tête : version du code lue depuis VERSION, version prod notée à chaque /livrer)
## 0. Comment lire (légende, « un item = un renvoi plan § ou CHANGELOG vX », pas de « Session » ici)
## 1. Créer (rapports, comparatif, présentations, projets, musique, vidéo)
## 2. Documents & GED (indexation, partages NAS, explorateur, recherche, scans, doublons, regroupements, liens)
## 3. Intelligence artificielle (routage, modèles, lots, prompts & RAG, HuggingFace)
## 4. Rangement (intégration, SMB, séries, sagas, noms parlants, inventaire/agent de poste)
## 5. Communication (mails, agenda, contacts, tâches, notifications)
## 6. Personnel & foyer (Dossiers, Nounou, congés, fiscalité, maison/HA, briefing, podcasts)
## 7. Intégrations (wiki BookStack, doc des applis, reMarkable, connecteurs cloud, AIGUILLEUR)
## 8. Sécurité & accès (authentification, cohérence-structure lot A)
## 9. Système (déploiement, sauvegardes, journaux, performance, paramètres)
   — dans chaque section : ### Fait · ### En cours · ### À faire · ### Idées
## 10. Décisions tranchées et refus (une ligne chacune)
## 11. Archive → docs/roadmap-archive.md (les « Session » actuelles, intactes)
```

**Acceptance** :
1. `ROADMAP.md` < 900 lignes, aucune section « Session » ; `docs/roadmap-archive.md` contient l'intégralité des
   anciennes sessions (diff = déplacement, pas de perte : vérifier par comptage des `[x]`/`[~]`/`[ ]`).
2. Chaque module livré (dont Musique, Vidéo, Liens, Publications) a une ligne « Fait » avec sa version.
3. Les contradictions listées ci-dessus sont résolues (SMTP cochés, étape 19, regroupement par source, n8n).

## Step 6 — CLAUDE.md : décrire l'application d'aujourd'hui

**Intent** : que le fichier lu par chaque session dise vrai, et porte les règles qui vivent encore seulement
en mémoire.

Constats : vue d'ensemble « deux modules » (l.7-25) ; structure du projet 13 routeurs/60, 8 modèles/47,
4 pages/26 (l.134-183), `n8n/workflows/` listé mais absent ; GHCR « vestige » (l.659) vs « images GHCR »
(l.4,137,141) ; schéma SQL 8 tables/88 (l.184-324) ; API 8 familles/60 routeurs (l.326-421) ; UI « Page
Rapports » vs menu « Créer », pas les 7 thèmes (l.423-478) ; flux d'extraction par « watcher n8n » (l.480) ;
compose à 4 services sans `worker` (l.550-595) ; « Alembic » (l.598) vs colonnes à chaud (l.729) ; phases en
semaines (l.733-768).

Travaux : réécrire ces sections en pointant les sources de vérité (`backend/models/`, OpenAPI `/api/docs`,
`docker-compose*.yml`, `utils/themesParametres.ts`), garder les invariants (pgvector 4096d non indexé,
`embedding_small` HNSW, `TEXTE_MAX`, `tsv`), remplacer le flux d'extraction (synchro des Sources par le worker,
rattrapage de nuit, profil par partage, copies `doublon_de`), ajouter : la règle des 7 thèmes (menu, Paramètres,
ROADMAP), « jamais `/v1/*` d'Ollama », « vitest depuis PowerShell », « `str(uuid)` sous SQLite en CI »,
« rangements physiques = Thomas depuis l'appli », l'interdiction `services → routers` (Step 11). Déplacer les
phases d'avril dans `docs/roadmap-archive.md`.

**Acceptance** :
1. Aucune mention de n8n comme composant actif, ni de GHCR comme registre.
2. La liste des modules de CLAUDE.md = les entrées de menu + Wiki/Journaux/Paramètres, rangées par thème.
3. Chaque règle de la mémoire citée ci-dessus figure dans « Pièges connus ».

---

## Lot C — Frontend : navigation et modèles de vue

## Step 7 — Menu principal par thèmes, Journaux visibles, un seul nom par page

**Intent** : que le menu suive les 7 thèmes comme Paramètres, que les pages admin soient groupées, que
`/logs` ait une entrée, et qu'une page n'ait qu'un nom.

Constats : `frontend/src/components/layout/Sidebar.tsx:124-142` liste plate de 15 entrées, seul Wiki est un
groupe (`:260-321`) ; `/logs` sans entrée (seul lien `pages/SettingsPage.tsx:3256`) ; « Doc des applis »
racine sans BookStack / « Réception des docs » sous Wiki avec BookStack (`:129,297`) ; `utils/acces.ts:264`
`CHEMINS_ADMIN` cite `/reorganiser` (redirection) et oublie `/admin` ; lien dur `/dossiers/devenir-parent`
(`SettingsPage.tsx:2036`) ; icônes doublées dans Paramètres (`Database`, `CalendarDays`, `FileText`) ; pied de
menu « Ollama · Tika · pgvector » figé (`:326,336`).

Menu cible (🧑‍⚖️ à valider avant d'orchestrer ; les groupes se replient, état en `localStorage` comme Wiki ;
mode réduit : icône du groupe) :
```
Créer
Documents          GED · Scans · Regroupements · Liens · Doublons (admin) · Rangement (admin)
Communication      Mails · Agenda · Tâches · Contacts
Personnel & foyer  Dossiers (arbre dépliable actuel)
Intégrations       Wiki (Livres · Publier · Réception des docs · Ouvrir le wiki) · HuggingFace (si jeton)
Administration     Administration · Journaux (/logs) · Paramètres          (admin seulement)
```
Les libellés de thème viennent d'une constante partagée (`utils/themes.ts`, extraite de `themesParametres.ts`).
Paramètres : 🧑‍⚖️ reclasser `set-hf` → Intégrations et `set-internet` → Sécurité & accès (recommandé) ;
Notifications et Dossiers-Parents restent où ils sont.

**Acceptance** :
1. Test vitest : chaque route de `App.tsx` (hors sous-écrans `/mails/boites`, `/dossiers/*`, `/wiki/*`,
   `/presentation/:id`) a une entrée de menu ; chaque entrée a une route ; `CHEMINS_ADMIN` = exactement les
   pages réservées.
2. Test : `/logs` apparaît dans le groupe Administration pour un admin, absent pour un utilisateur.
3. Un seul libellé pour `/doc-applications` quelle que soit la configuration ; plus de lien dur vers un slug de
   données (le lien vers le dossier Parents passe par l'API des dossiers).

## Step 8 — Un seul explorateur de dossiers, partout

**Intent** : tout parcours de répertoires reprend `ExplorateurDossiers` (maquette A : cartes d'emplacements,
`FilAriane`, bandeau de totaux, `TableauDossiers` avec part en %).

Constats : modèle = `components/explorateur/ExplorateurDossiers.tsx`, repris par `rangement/CarteInventaire.tsx:192`
et `ged/DossiersGED.tsx:140` ✔. Ne le reprennent pas : `components/ged/SmbFolderPicker.tsx` (fil maison
`:100-115`, utilisé par DuplicatesPage, LinksPage, SettingsPage, DeclarerSmb), `components/files/IndexedDocsTree.tsx`
(arbre maison, page Créer), `components/ged/PartagesSource.tsx` (`<table>` maison), `components/ged/IndexedFolders.tsx`
(partiel : `:208-210`).

Travaux : `ExplorateurDossiers` reçoit une source de données injectée (NAS indexé, SMB brut, dossiers surveillés)
et un mode « sélection » (case/radio, dossier courant choisi) ; les quatre composants deviennent des
enveloppes fines ; `PartagesSource` passe par `TableauDossiers`.

**Acceptance** :
1. `grep` : plus aucun fil d'Ariane ni `<table>` de dossiers hors `components/explorateur/`.
2. Tests existants de DuplicatesPage/LinksPage/Sources verts ; nouveau test : sélection d'un dossier SMB via
   l'explorateur renvoie le même chemin qu'avant.
3. Recette `/verify` : Doublons › choisir un dossier, Créer › parcourir, Sources › Indexés affichent la même
   colonne (fil, part, colonnes).

## Step 9 — Carte document, confirmations, tailles, glisser-déposer : un composant chacun

**Intent** : une seule carte de document, une seule confirmation, une seule fonction de format de taille, un
seul helper de glisser-déposer.

Constats : carte résultat écrite dans `pages/GEDPage.tsx:380-456`, `components/ged/AllDocumentsView.tsx:397-425`
(deux variantes), et `components/ged/DocumentCard.tsx` qui est en fait la **fiche** (`GEDPage.tsx:954`) ;
confirmation maison `AllDocumentsView.tsx:19` à côté de `components/common/Confirmation.tsx` (47 usages) ;
29 modales `fixed inset-0` ; `formatBytes` recopié 9 fois (+ `tailleLisible` ×2, `fmtSize`, `fmtMo`) ; trois
glisser-déposer HTML5 indépendants (`pages/AdminPage.tsx`, `pages/WikiBooksPage.tsx`, `pages/DossierDetailPage.tsx`) ;
deux stores de sélection (`stores/documentStore.ts:31`, `stores/gedSelectionStore.ts:10-15`) ; `apiClient`
importé hors `api/` (`components/auth/EcranConnexion.tsx`, `components/settings/AuthentificationAdmin.tsx`,
`stores/authStore.ts`).

Travaux : `components/ged/CarteDocument.tsx` (grille/liste) + renommer `DocumentCard` → `FicheDocument` ;
`utils/format.ts` (`formatOctets`) ; `hooks/useGlisserDeposer.ts` ; `components/common/Modale.tsx` adoptée
par les modales les plus simples (GEDPage, AllDocumentsView, NotificationsBell) ; `authApi` dans `api/index.ts`.

**Acceptance** :
1. `grep -c "function formatBytes\|const formatBytes"` = 0 hors `utils/format.ts` ; un seul helper `draggable`.
2. Tests de rendu de `CarteDocument` (grille et liste) ; GEDPage et AllDocumentsView l'utilisent.
3. `apiClient` n'est importé que sous `src/api/`.

Hors périmètre : fusion des deux stores de sélection (Créer et GED ont des cycles de vie différents ; à
documenter dans le store, pas à fusionner).

## Step 10 — Code mort frontend et backend, API sans client

**Intent** : retirer ce qui n'est appelé par personne, et décider du sort des quelques endpoints sans client.

Constats frontend : composants jamais importés `components/files/DropZone.tsx`, `FileCard.tsx`,
`FileExplorer.tsx`, `FolderSelector.tsx`, `components/ged/CategoryBrowser.tsx`, `components/ged/SearchBar.tsx`,
`components/reports/PromptPresets.tsx`, réexport `components/rangement/Barre.tsx` ; hooks `useDocuments`,
`useDropZone`, `useReport`, `useSearch` et leurs tests (`__tests__/hooks/*`) ; `stores/documentStore.ts:36-57`
chaîne d'upload morte (`uploadFiles`, `pollJobStatus`, `uploadJobs`, `clearUploadJobs`, `deleteDocument`,
`selectAll`) ; `api/index.ts` : `organizeApi` (l.1608) et 15 méthodes (`jobsApi.get/demo`, `linksApi.createManual`,
`uploadApi.uploadZip`, `extractApi.listJobs`, `generateApi.getStatus`, `rapportsApi.remove`, `foldersApi.add`,
`templatesApi.get`, `corbeilleApi.liste`, `emploiDomicileApi.profils`, `visitesApi.supprimerEntretien`,
`contratExtrasApi.retirerDeGed`, `scanApi.detail/proposer`).
Constats backend : `utils/mesure_rag_processus.py` + `utils/mesure_rag.py` orphelins (→ `outils/`) ;
`FusionFiche` écrit jamais lu (`models/fusion.py:24`, à documenter comme journal) ; `models/__init__.py`
oublie `Regroupement`, `MailLien`, `DepotDocEtat` et `__all__` incomplet ; endpoints sans client
`GET /api/connectors/{source_id}/browse` (`routers/connectors.py:269`), `POST /api/rapports/purge`
(`routers/rapports.py:111`) ; 🧑‍⚖️ `POST /api/taches/listes/{lid}/synchroniser` (`routers/taches.py:249`,
tests seulement) ; alias de jobs `enrich`/`analyze` (`job_handlers.py:324,636`) à dater.

**Acceptance** :
1. `knip`/`ts-prune` (ou le script équivalent) : zéro export inutilisé dans `src/components`, `src/hooks`,
   `src/api/index.ts` ; `vitest` et `tsc` verts ; bundle non alourdi.
2. `models/__init__.py` exporte tous les modèles (test pytest : `Base.metadata.tables` == tables des modules).
3. Les endpoints sans client sont soit retirés, soit documentés dans `docs/api.md` avec leur client externe.

Hors périmètre : `GET /api/briefing/*`, `/api/agent/*`, `/api/documents/maintenance/*` (clients externes
HA, agent de poste, curl de maintenance : à garder).

---

## Lot D — Backend : une architecture en couches

## Step 11 — Le métier sort des routeurs : services de recherche, d'extraction, d'accès, de comparatif

**Intent** : plus aucun import `services → routers` ni `routers → routers` ; le worker ne dépend plus de la
couche HTTP ; un test d'architecture l'interdit.

Constats : 29 imports paresseux `services → routers._helpers` : `compare_jobs.py:40,60,97,282 →
routers.compare._en_cellule/_construire_markdown`, `rapport_jobs.py:67 → routers.generate`,
`regroupement_jobs.py:30 → routers.generate._construire_contexte`, `qa_service.py:117 →
routers.search.recherche_hybride`, `apprentissage_rag.py:136 / grille_analyse.py:632 / passages.py:29 /
reponses_validees.py:145 → routers.search._embed_query`, `job_handlers.py:306,392,604 / connector_jobs.py:27 /
wiki_jobs.py:41 / sync_service.py:561 → routers.upload._get_extraction_service`, `job_worker.py:1121 →
routers.sources._scopes_indexes`, `desindexation.py:35 / dossiers_ged.py:86-113 / rattrapage_nuit.py:92 →
routers.documents._motif_like/_label_noeud/_a_reenrichir`, `agenda/jalons.py:64 / alertes_jalons.py:100 →
routers.dossiers._vevent`, `acces.py:450 → routers.auth`, `briefing.py:302 → routers.mail.vue_principale`.
12 imports `routers → routers` (`exiger_utilisateur` de `routers/dav.py`, helpers `_message_a_moi` de
`routers/mail.py`, `_bareme` de `emploi_domicile_contrats`, `admin_identifie` de `auth`). SQL direct :
`routers/documents.py` 42 `execute`, `routers/search.py` 15 blocs `text()`.

Travaux (par ordre, une PR par groupe si besoin) : `services/search_service.py` (`embed_query`,
`recherche_hybride`, filtres SQL) ; `services/extraction_factory.py` ; `services/acces.exiger_utilisateur` ;
`services/compare_service.py` (métier du comparatif, `routers/compare.py` ne garde que HTTP) ;
`services/generation_contexte.py` ; `services/documents_maintenance.py` (`_motif_like`, `_a_reenrichir`…) ;
`services/agenda/vevent.py`. Test `tests/test_architecture.py` : aucun module de `services/` n'importe
`routers`, aucun routeur n'importe un autre routeur (sauf `routers/__init__`).

**Acceptance** :
1. `tests/test_architecture.py` vert et `grep -r "from routers\|import routers" backend/services` = 0.
2. Suite backend verte sans changement de comportement (mêmes réponses sur les routes touchées : tests
   existants de search/compare/generate/upload).
3. Les 10 fonctions les plus grosses ne dépassent plus 150 lignes dans les fichiers touchés.

## Step 12 — L'extraction dans le worker durable ; Tika borné globalement

**Intent** : appliquer la règle « toute tâche longue passe par le worker, état en base » au seul pipeline qui
y échappe encore, et borner Tika pour l'ensemble des processus.

Constats : `Job(type="extraction")` créé par `routers/upload.py:179,227` et `routers/extract.py:90`, exécuté
en `BackgroundTasks` dans le process API (`upload.py:81`), sans handler → pas de reprise, purgé en échec par
`job_worker.py:1000` après redémarrage. `services/tika_service.py:62,85` : verrous et « santé » Tika **par
process** → `tika_concurrence` réelle ×3 (2 API + 1 worker) ; idem `transcription_service.py:52`. Handlers
enregistrés par effet de bord dans trois listes divergentes (`main.py:154-165`, `worker.py:40-61`,
`job_worker.start()` :1331-1417).

Travaux : handler `extraction` dans `job_handlers.py`, routes upload/extract qui enfilent (`enqueue`) et
renvoient le `job_id` (le frontend suit déjà les jobs) ; verrou Tika partagé = ligne d'état en base avec
`FOR UPDATE SKIP LOCKED` (même mécanisme que la file GPU `job_worker.py:560-577`) ; un module
`services/jobs_registry.py` qui importe tous les handlers, appelé par `main.py` et `worker.py`.

**Acceptance** :
1. Test : un upload crée un job `extraction` `pending` ; le worker le traite ; un worker redémarré reprend un
   job `running` orphelin au lieu de le purger.
2. Test : deux processus demandant Tika avec `tika_concurrence=1` sont sérialisés (verrou en base).
3. `grep "register(" backend/services/job_worker.py backend/main.py backend/worker.py` : une seule liste.

## Step 13 — Une seule source de configuration

**Intent** : « base > env » partout ; plus de lecture directe de `settings.*` pour une clé qui a un
équivalent runtime ; plus d'`os.environ` dispersé ; plus de nom de modèle en dur.

Constats : `services/ollama_service.py:446,505,558` (`settings.ollama_model_default`), `:851,929`
(`ollama_model_embedding`), `:347,382` (`ollama_pinned_model`), `:370-371` (`ollama_num_ctx`) ;
`routers/system.py:1081,1111-1173`, `routers/compare.py:224` ; `main.py:92-93,136-147` journalise les URL
`settings` et non les URL effectives ; `prewarm_enabled` en double (settings + runtime) ; `os.environ` dans
`services/acces.py:307`, `connectors/synology.py:55`, `ollama_service.py:57`, `rangement/service.py:116`,
`rattrapage_nuit.py:58` ; `"whisper-1"` en dur (`transcription_service.py:115`, `video_jobs.py:259`) malgré
`transcription_model` ; champs `Settings` jamais lus (`ollama_model_fast`, `ollama_model_ocr`,
`bookstack_timeout_ms`, `db_host/port/user/name/password_file`).

**Acceptance** :
1. Test : `grep -rn "settings\.ollama_" backend/services backend/routers` = 0 hors `runtime_config.py`.
2. Test : changer `default_model` en base change le modèle utilisé par `ollama_service.generate` sans
   redémarrage ; le log de démarrage affiche les URL effectives.
3. `config.py` ne porte plus de champ sans lecteur (test par introspection).

## Step 14 — Découper les monolithes backend : migrations, planificateurs, system, documents

**Intent** : des fichiers qu'on peut relire ; un seul mécanisme de schéma.

Constats : `database.py:114 init_db` **459 lignes** de migrations à chaud à côté d'un dossier `alembic/`
inutilisé ; `services/job_worker.py` 1 478 lignes (boucle + 14 planificateurs + reprises + purges) ;
`routers/system.py` 1 482 (config + modèles + services + diagnostic + logs + MAJ internet) ;
`routers/documents.py` 1 328 (CRUD + explorateur + maintenance IA + compteurs) ; `routers/dossiers.py` 1 460 ;
fonctions > 150 l. : `emploi_domicile/contrat.py:141 generer` 253, `extraction.py:574 process_file` 240,
`compare_jobs.py:91` 179, `system.py:1228 test_service` 165.

Travaux : 🧑‍⚖️ trancher **migrations à chaud numérotées** (`backend/migrations/0001_….py`, appliquées par
`init_db` avec table `schema_migrations`) **ou** Alembic ; recommandé : fichiers numérotés (déjà le modèle
mental du projet, pas d'outil en plus), et supprimer `alembic/`. `services/scheduler/` (un fichier par
planificateur, registre) ; `routers/system_*.py` par thème (config, modeles, services, diagnostic, logs,
internet) ; `routers/documents_*.py` (crud, explorateur, maintenance).

**Acceptance** :
1. Aucun fichier Python > 800 lignes dans `routers/` et `services/` (hors `prompts.py`, contenu) ;
   aucune fonction > 150 lignes dans les fichiers touchés.
2. `init_db` < 60 lignes ; les migrations sont dans des fichiers numérotés et rejouables ; test : base vide →
   schéma complet ; base v1.289.0 → aucune migration refaite.
3. Suite backend verte ; les préfixes d'API ne changent pas (compatibilité frontend et clients externes).

Hors périmètre : renommage des racines d'API (`/dossiers` vs `/folders`, FR/EN) — à décider séparément,
cassant pour l'agent de poste et HA.

---

## Lot E — Performance

## Step 15 — Requêtes : plus de décompression inutile, lots sans texte, index manquants

**Intent** : supprimer les scans qui décompressent `texte_extrait`, ne charger le texte que quand on l'affiche,
ajouter les index qui manquent, échapper les `LIKE`.

Constats : `length(coalesce(texte_extrait,''))` dans `routers/documents.py:350,720,788,824,906,993-994`
(`compteurs_maintenance` ≈ 8 scans complets, rafraîchi toutes les 15 s par `SettingsPage.tsx:499-503`) ;
`select(Document)` complet pour n'utiliser que l'id dans `documents.py:729-765,798-810,960`,
`services/rattrapage_nuit.py:94`, `services/wiki_jobs.py:125`, `routers/duplicates.py:115-125`,
`routers/sources.py` (`purge_absents`), `routers/folders.py:228` ; `GET /api/documents` : `COUNT(*)` complet
(`documents.py:183-184`, `ged_service.py:52`) et tri `date_import DESC` sans index ; boîte à scans :
`scan_service.py:391` `ilike` non indexable appelé à chaque `GET /scan/inbox` (`routers/scan.py:378`) toutes
les 4 s ; `routers/search.py:447` `hnsw.ef_search=200` pour une sonde `LIMIT 400` ; backfill Matryoshka
`job_worker.py:1249-1256` sans index partiel ; tri de réclamation des jobs non indexé (`job_worker.py:646,721`) ;
`LIKE` non échappés `folders.py:228`, `duplicates.py:117`, `organize.py:124` ; `idx_documents_nom_trgm`
seulement dans `init-db.sql:39`.

Travaux : colonne `texte_len INT` alimentée à l'écriture (migration + remplissage par lot) ou `texte_extrait
<> ''` ; `defer(texte_extrait, tika_metadata)` / `select(Document.id, …)` ; `delete()` SQL au lieu des boucles ;
index `documents(date_import DESC)`, index partiel `jobs` pour l'ordre de réclamation, index partiel
`embeddings WHERE embedding_small IS NULL`, `idx_documents_nom_trgm` dans les migrations ; total approché
(`reltuples`) sans filtre ; rattachement des scans déplacé dans le worker + `LIKE` sur préfixe normalisé ;
`ef_search ≥ probe` ; helper `motif_like()` unique et utilisé partout.

**Acceptance** :
1. `grep -rn "length(coalesce(texte_extrait" backend` = 0 ; `EXPLAIN` de `compteurs_maintenance` sur la pile
   `/verify` : aucun `Seq Scan` qui lit `texte_extrait`.
2. Tests : `reenrich-batch` de 10 000 documents ne charge pas `texte_extrait` (assertion sur la requête
   émise) ; `LIKE` avec `_`/`%` dans un chemin ne touche pas le dossier voisin.
3. Les index sont créés par migration (base vide et base existante) ; recherche sémantique : la 1ʳᵉ passe
   renvoie jusqu'à 400 voisins.

Reste (étape 15) : réclamation des jobs par type ou index adapté à l'ordre réel de `_claim` (un index partiel sur `coalesce(pas_avant, created_at)` n'a pas servi ce tri, retiré).

## Step 16 — Infra : PostgreSQL réglé, limites mémoire, healthcheck du worker, session en cache

**Intent** : que le LXC ne gèle plus par manque de bornes, et que le backend ne refasse pas une requête
d'authentification par appel.

Constats : `docker-compose.yml:67-90` sans `command: -c shared_buffers=…` (128 Mo par défaut, `work_mem` 4 Mo),
sans `shm_size` ; `mem_limit` seulement sur Tika et ClamAV (`:108,127`) ; pas de healthcheck `worker` ni
`tika` ni `frontend` ; `database.py:31-32` pool 10+20 par process ×3 contre `max_connections=100` ;
`routers/auth.py:72-74` + `services/acces.py:419` : jointure session+utilisateur à chaque requête ;
clients httpx recréés à chaque appel (`ollama_service.py:405`, `tika_service.py:151`, ~40 endroits) ;
`frontend/nginx.conf` : gzip sans `gzip_vary`/`min_length`/`comp_level`, `proxy_buffering off` sur tout `/api/` ;
`vite.config.ts:33` `sourcemap: true` copié dans l'image.

Travaux : paramètres PostgreSQL dimensionnés sur la RAM du LXC (🧑‍⚖️ Thomas : RAM/cœurs du LXC 102, décision
déjà ouverte) et reportés dans **le compose de prod** `/opt/docflow` ; `mem_limit` postgres/worker/backend ;
healthcheck worker (battement en table `config`) ; cache de session TTL 5-10 s en mémoire **clé = hash du
cookie, invalidé par la déconnexion** (lecture seule, 2 workers acceptables : une déconnexion coupe au plus
10 s plus tard) ; un client httpx par service ; nginx gzip complet et `proxy_buffering` coupé seulement sur
les routes SSE ; `sourcemap: 'hidden'`.

**Acceptance** :
1. `docker compose config` montre `mem_limit` et `shm_size` ; `SHOW shared_buffers` sur la pile `/verify`
   renvoie la valeur du compose.
2. Test : 50 requêtes authentifiées consécutives font ≤ 6 lectures de `sessions_auth` ; une déconnexion est
   effective à la requête suivante sur le même process.
3. `docker compose ps` : `worker` `healthy` ; un worker bloqué (test : handler qui dort) passe `unhealthy`.

Hors périmètre : HSTS et proxy TLS (NPMplus), publication de `backend:8000`.

## Step 17 — Frontend : pollings qui se taisent, un résumé des jobs, Paramètres allégé

**Intent** : moins de requêtes quand rien ne bouge ou que l'onglet est caché ; une page Paramètres découpée.

Constats : aucun `refetchInterval` TanStack, tout en `setInterval` sans `document.hidden` :
`components/layout/JobsIndicator.tsx:140` 2,5 s × 3 requêtes, `components/ged/IndexedSourcesSummary.tsx:81`
2,5 s × sources, `SettingsPage.tsx:499` 15 s sur l'endpoint le plus coûteux, `Header.tsx:77,92` 30 s ×2,
`useSuiviIaDestination.ts` 45 s, `FileIA.tsx:63` 5 s, `ModelSelector.tsx:53` 20 s, `MailsPage.tsx:158` 60 s,
`PiecesMail.tsx:280,354` 10 s ; `SettingsPage.tsx` 3 306 lignes dont 13 sections écrites en ligne (Maintenance
452 l., Services & modèles IA 384, Génération 288, Sources 252…) ; `DocumentPreview.tsx:65`, `ScanModal.tsx:179`
sans `loading="lazy"`.

Travaux : `hooks/usePolling.ts` (pause si onglet caché, intervalle ×4 quand aucun job ne tourne, reprise
immédiate au retour) adopté par tous les pollings ; `GET /api/jobs/summary` (compteurs + 5 derniers) qui
remplace les 3 appels de `JobsIndicator` ; compteurs de maintenance rafraîchis à 60 s et à la fin d'un job ;
13 sections de Paramètres déplacées dans `components/settings/*` (fichier < 500 lignes) ; images différées.

**Acceptance** :
1. Test : `usePolling` n'appelle pas la fonction quand `document.hidden` est vrai ; reprend au `visibilitychange`.
2. `JobsIndicator` émet une requête par tick (test sur le client mocké) ; `GET /api/jobs/summary` testé côté backend.
3. `SettingsPage.tsx` < 500 lignes ; le test « chaque section a un thème connu » reste vert ; `vitest` et
   `tsc` verts.

---

## Ordre recommandé et dépendances

| Ordre | Étapes | Pourquoi d'abord |
|---|---|---|
| 1 | 1, 2, 3 | constats de sécurité hauts ; indépendants du reste |
| 2 | 4, 5, 6 | la doc fausse coûte à chaque session ; 6 cite les règles de 11 |
| 3 | 7, 10 | menu (après validation 🧑‍⚖️) et code mort : courts, visibles |
| 4 | 15, 16, 17 | performance : gains immédiats en prod, surtout 15 |
| 5 | 11, 12, 13 | architecture backend : 12 dépend de 11 (`extraction_factory`) |
| 6 | 8, 9, 14 | refactors larges : à faire quand le reste est stable |

Décisions 🧑‍⚖️ à prendre avant d'orchestrer : menu cible (7), reclassement de deux sections Paramètres (7),
liste blanche LAN pour IMAP/CalDAV (2), défaut `auth_active` (2), migrations numérotées vs Alembic (14),
RAM/cœurs du LXC (16), sort de `/api/taches/listes/{lid}/synchroniser` (10).

---

## Orchestration — une commande par étape (produit par `/ecc:plan-orchestrate`, 05/12/2026)

**Plan** : `docs/plan-coherence-structure-2026-12.md` · **Lang** : `unknown` (polyglotte : Python 53 %, TypeScript
45 %, Go 2 % → relecteur choisi par étape selon les fichiers touchés) · **ECC mode** : `plugin` (préfixe `ecc:`) ·
**Steps** : 17 · **Scope** : all.

> La commande est **`/orchestrate`** (commande du dépôt, `.claude/commands/orchestrate.md`) : `/ecc:orchestrate`
> n'existe pas dans ECC 2.2.2. Elle accepte les noms d'agents préfixés `ecc:` tels quels, et lit la section
> `## Step N` du plan citée en tête de chaque description : les `fichier:ligne` y sont.

| # | Titre | Tags | Chain |
|---|---|---|---|
| 1 | Contenus non fiables : export PDF, ZIP antivirus, cadre des prompts | impl, security | `ecc:tdd-guide,ecc:python-reviewer,ecc:security-reviewer` |
| 2 | Sorties réseau sous garde et authentification qui échoue fermé | impl, security | `ecc:tdd-guide,ecc:python-reviewer,ecc:security-reviewer` |
| 3 | Durcissement infra : en-têtes web, clé Fernet, dépendances | impl, security, build | `ecc:tdd-guide,ecc:build-error-resolver,ecc:python-reviewer,ecc:security-reviewer` |
| 4 | Plans : clore, corriger, fusionner | docs | `ecc:doc-updater` |
| 5 | ROADMAP rangée par thème, archive des « Sessions » | docs | `ecc:doc-updater` |
| 6 | CLAUDE.md : décrire l'application d'aujourd'hui | docs | `ecc:doc-updater` |
| 7 | Menu principal par thèmes, Journaux visibles, un seul nom par page | impl | `ecc:tdd-guide,ecc:typescript-reviewer` |
| 8 | Un seul explorateur de dossiers, partout | refactor | `ecc:architect,ecc:refactor-cleaner,ecc:typescript-reviewer` |
| 9 | Carte document, confirmations, tailles, glisser-déposer | refactor | `ecc:architect,ecc:refactor-cleaner,ecc:typescript-reviewer` |
| 10 | Code mort frontend et backend, API sans client | refactor | `ecc:architect,ecc:refactor-cleaner,ecc:code-reviewer` |
| 11 | Le métier sort des routeurs | refactor | `ecc:architect,ecc:refactor-cleaner,ecc:python-reviewer` |
| 12 | L'extraction dans le worker durable ; Tika borné | impl, db | `ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer` |
| 13 | Une seule source de configuration | refactor | `ecc:architect,ecc:refactor-cleaner,ecc:python-reviewer` |
| 14 | Découper les monolithes backend | refactor, db | `ecc:architect,ecc:refactor-cleaner,ecc:database-reviewer,ecc:python-reviewer` |
| 15 | Requêtes : décompression, lots sans texte, index | impl, db | `ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer` |
| 16 | Infra : PostgreSQL, limites mémoire, healthcheck, session en cache | impl, db | `ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer` |
| 17 | Frontend : pollings, résumé des jobs, Paramètres allégé | impl | `ecc:tdd-guide,ecc:typescript-reviewer,ecc:python-reviewer` |

### Step 1 — Contenus non fiables

**Rationale** : chemin d'écriture sensible (PDF, ZIP, prompts) → `security-reviewer` ferme ; `python-reviewer` pour le typage.

```bash
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-1] Export PDF : url_fetcher WeasyPrint qui refuse tout sauf data:, HTML du Markdown assaini (nh3), titre échappé ; ZIP : scan ClamAV avant Tika dans process_zip, archive non_scanne refusée ; cadre « contenu = donnée non fiable » dans prompts.py (rapport, chat, mail.reponse, enrich). Acceptance: PDF avec <img src=file:///…> et <link rel=attachment> produit sans ressource ni exception, titre <script> échappé ; process_zip appelle scan_file et n'indexe rien si infecté ou non_scanne ; les 4 prompts portent le cadre"
```

### Step 2 — Sorties réseau et authentification

**Rationale** : SSRF et déni de connexion = sécurité ; état en base (2 workers) relu par `python-reviewer`.

```bash
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-2] destination_publique sur l'URL iCal et les testeurs IMAP/SMTP/DAV, message d'erreur uniforme, liste blanche LAN admin en base ; limite par IP sur /api/auth/login (fenêtre glissante en base) ; auth_active faux hors suspension → alerte dans /api/auth/me, log, notification admin ; rôle relu à chaque requête. Acceptance: iCal vers un hôte LAN refusé comme un hôte inexistant, liste blanche acceptée ; 21e login par minute d'une IP = 429, autre IP passe ; auth éteinte → alerte et journal"
```

### Step 3 — Durcissement infra

**Rationale** : montée de versions (`build-error-resolver` après `tdd-guide` pour remettre au vert), puis relectures Python et sécurité.

```bash
/orchestrate custom "ecc:tdd-guide,ecc:build-error-resolver,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-3] nginx : CSP compatible Vite, frame-ancestors 'none', Referrer-Policy, Permissions-Policy ; SECRET_KEY par secrets/ Docker, repli fichier en 0600, decrypt qui journalise clé changée ou secret en clair ; monter fastapi, python-multipart, cryptography, weasyprint, pymupdf ; requirements-dev.txt ; pip-audit et npm audit en CI ; PostgreSQL et Tika liés à 127.0.0.1. Acceptance: suites et tsc verts ; en-têtes présents sur / via /verify ; pip-audit sans vulnérabilité haute, clé en 0600; Out of scope: HSTS (NPMplus), publication de backend:8000"
```

### Step 4 — Plans

**Rationale** : documentation seule → `doc-updater`.

```bash
/orchestrate custom "ecc:doc-updater" "[Plan: docs/plan-coherence-structure-2026-12.md#step-4] Bandeau d'état normalisé en tête des 49 docs/plan-*.md ; corriger d'après le CHANGELOG les 7 en-têtes faux listés dans le plan ; fusionner HF ×2, Logs ×2, BookStack ×5 (PLAN-bookstak.md déplacé sous docs/) ; index en tête des 3 plans mails ; README.md réécrit court ; docs/README.md = index des plans par thème ; script de contrôle dans scripts/. Acceptance: chaque plan commence par la ligne État ; aucun « rien n'est codé » pour une fonction présente dans le CHANGELOG ; README sans DocFlow, mixtral ni n8n"
```

### Step 5 — ROADMAP

**Rationale** : documentation seule → `doc-updater` ; le déplacement sans perte est vérifié par comptage.

```bash
/orchestrate custom "ecc:doc-updater" "[Plan: docs/plan-coherence-structure-2026-12.md#step-5] Réécrire ROADMAP.md selon la structure cible du plan : une section par thème, blocs Fait / En cours / À faire / Idées, section Décisions tranchées, en-tête qui lit VERSION ; déplacer les sous-sections « Session » dans docs/roadmap-archive.md ; résoudre les contradictions listées (SMTP, étape 19, regroupement par source, n8n) ; une ligne Fait pour Musique, Vidéo, Liens, Publications. Acceptance: ROADMAP < 900 lignes sans « Session » ; comptage [x]/[~]/[ ] identique avant et après (ROADMAP + archive) ; contradictions résolues"
```

### Step 6 — CLAUDE.md

**Rationale** : documentation seule → `doc-updater`.

```bash
/orchestrate custom "ecc:doc-updater" "[Plan: docs/plan-coherence-structure-2026-12.md#step-6] Remettre CLAUDE.md au niveau de v1.289.0 : modules par thème, structure et schéma renvoyés aux sources de vérité, invariants gardés, flux d'extraction sans n8n, compose réel avec worker, règle des 7 thèmes, règles de mémoire (pas de /v1 Ollama, vitest PowerShell, str(uuid) SQLite, rangements = Thomas, services → routers interdit), phases d'avril archivées. Acceptance: aucun n8n actif ni GHCR comme registre ; liste des modules = entrées de menu + Wiki/Journaux/Paramètres ; chaque règle citée présente dans Pièges connus"
```

### Step 7 — Menu par thèmes

**Rationale** : implémentation frontend avec test de cohérence routes ↔ menu → `tdd-guide` puis `typescript-reviewer`. 🧑‍⚖️ valider le menu cible du plan avant de lancer.

```bash
/orchestrate custom "ecc:tdd-guide,ecc:typescript-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-7] Sidebar.tsx : groupes repliables (état localStorage) selon le menu cible du plan, libellés depuis utils/themes.ts partagé avec themesParametres.ts ; Journaux (/logs) dans le groupe Administration ; un seul libellé pour /doc-applications ; CHEMINS_ADMIN corrigé ; lien dur /dossiers/devenir-parent remplacé par l'API ; set-hf → Intégrations, set-internet → Sécurité & accès. Acceptance: test vitest routes ↔ entrées de menu et CHEMINS_ADMIN exact ; /logs visible pour l'admin, absent pour l'utilisateur ; aucun lien dur vers un slug de données"
```

### Step 8 — Un seul explorateur

**Rationale** : refactor de composants → `architect` (API de l'explorateur injectable), `refactor-cleaner`, `typescript-reviewer`.

```bash
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:typescript-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-8] ExplorateurDossiers reçoit une source de données injectée (NAS indexé, SMB brut, dossiers surveillés) et un mode sélection ; SmbFolderPicker, IndexedDocsTree, PartagesSource et IndexedFolders deviennent des enveloppes fines qui le réutilisent. Acceptance: plus aucun fil d'Ariane ni table de dossiers hors components/explorateur/ ; tests Doublons/Liens/Sources verts, la sélection SMB renvoie le même chemin qu'avant ; recette /verify : Doublons, Créer, Sources › Indexés affichent la même colonne"
```

### Step 9 — Carte, confirmation, tailles, glisser-déposer

**Rationale** : dédoublonnage → `architect`, `refactor-cleaner`, `typescript-reviewer`.

```bash
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:typescript-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-9] Créer components/ged/CarteDocument.tsx (grille et liste) pour GEDPage et AllDocumentsView, renommer DocumentCard en FicheDocument ; utils/format.ts remplace les 9 formatBytes ; hooks/useGlisserDeposer.ts pour Admin, WikiBooks, DossierDetail ; Confirmation.tsx et une Modale commune ; authApi dans api/index.ts. Acceptance: zéro formatBytes hors utils/format.ts, un seul helper draggable ; tests de rendu de CarteDocument ; apiClient importé seulement sous src/api/; Out of scope: fusion des deux stores de sélection"
```

### Step 10 — Code mort

**Rationale** : polyglotte → `code-reviewer` ; `architect` tranche le sort des endpoints sans client ; `refactor-cleaner` retire.

```bash
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:code-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-10] Retirer les 7 composants jamais importés, les 4 hooks morts et leurs tests, la chaîne d'upload morte de documentStore, organizeApi et les 15 méthodes API inutilisées ; backend : mesure_rag* vers outils/, models/__init__.py complet, FusionFiche documenté, sort de connectors browse et rapports purge. Acceptance: knip/ts-prune sans export inutilisé ; vitest et tsc verts ; test pytest Base.metadata = modules ; endpoints sans client retirés ou documentés; Out of scope: /api/briefing/*, /api/agent/*, /api/documents/maintenance/*"
```

### Step 11 — Le métier sort des routeurs

**Rationale** : refactor d'architecture → `architect` (découpage des services), `refactor-cleaner`, `python-reviewer` ; le test d'architecture verrouille.

```bash
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-11] Extraire des routeurs vers services/ : search_service, extraction_factory, acces.exiger_utilisateur, compare_service, generation_contexte, documents_maintenance, agenda/vevent ; supprimer les 29 imports services → routers et les 12 routers → routers du plan ; tests/test_architecture.py interdit ces imports. Acceptance: test_architecture vert, grep « from routers » = 0 dans backend/services ; suite verte sans changement de réponse (search, compare, generate, upload) ; aucune fonction > 150 lignes dans les fichiers touchés"
```

### Step 12 — Extraction dans le worker

**Rationale** : nouveau handler + verrou en base → `tdd-guide`, `database-reviewer` (verrou `SKIP LOCKED`), `python-reviewer`.

```bash
/orchestrate custom "ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-12] Handler extraction dans job_handlers.py ; upload et extract enfilent le job et renvoient job_id au lieu de BackgroundTasks ; verrou Tika partagé entre processus par ligne d'état en base FOR UPDATE SKIP LOCKED comme la file GPU, idem transcription ; services/jobs_registry.py unique importé par main.py et worker.py. Acceptance: un upload crée un job extraction pending traité par le worker et un job running orphelin est repris, pas purgé ; deux processus avec tika_concurrence=1 sont sérialisés ; une seule liste d'enregistrement des handlers"
```

### Step 13 — Une seule configuration

**Rationale** : refactor transversal → `architect`, `refactor-cleaner`, `python-reviewer`.

```bash
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-13] Remplacer toute lecture directe de settings.ollama_* par runtime_config.effective ou model_for ; os.environ des 5 services vers Settings ; prewarm une seule clé ; whisper-1 remplacé par transcription_model ; supprimer les champs Settings sans lecteur ; main.py journalise les URL effectives. Acceptance: grep settings.ollama_ = 0 hors runtime_config.py ; changer default_model en base change le modèle sans redémarrage et le log affiche les URL effectives ; config.py sans champ orphelin (test par introspection)"
```

### Step 14 — Découper les monolithes

**Rationale** : refactor + schéma → `architect`, `refactor-cleaner`, `database-reviewer` (migrations rejouables), `python-reviewer`. 🧑‍⚖️ trancher migrations numérotées vs Alembic avant.

```bash
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:database-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-14] Sortir les migrations de database.init_db vers backend/migrations/NNNN_*.py avec table schema_migrations (ou Alembic selon décision) ; services/scheduler/ un fichier par planificateur ; découper routers/system.py et routers/documents.py par thème sans changer les préfixes d'API ; découper les 4 fonctions > 150 lignes. Acceptance: aucun fichier > 800 lignes dans routers/ et services/ hors prompts.py ; init_db < 60 lignes, base vide → schéma complet, base v1.289.0 → rien refait ; suite verte; Out of scope: renommage des racines d'API"
```

### Step 15 — Requêtes

**Rationale** : index et requêtes → `tdd-guide`, `database-reviewer`, `python-reviewer`.

```bash
/orchestrate custom "ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-15] Supprimer length(coalesce(texte_extrait)) ; defer du texte et delete() SQL dans les lots cités ; index date_import DESC, partiel jobs, partiel embeddings sans embedding_small, nom_trgm en migration ; total approché sans filtre ; scans rattachés dans le worker avec LIKE indexable ; ef_search ≥ probe ; motif_like unique. Acceptance: grep length(coalesce(texte_extrait = 0, EXPLAIN sans Seq Scan du texte ; reenrich-batch ne charge pas le texte, LIKE avec _ ou % épargne le voisin ; index par migration, 400 voisins en 1re passe"
```

### Step 16 — Infra PostgreSQL et sessions

**Rationale** : réglages PostgreSQL et cache de session → `tdd-guide`, `database-reviewer`, `python-reviewer`. 🧑‍⚖️ RAM/cœurs du LXC 102 à connaître avant.

```bash
/orchestrate custom "ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-16] Compose : PostgreSQL réglé (shared_buffers, effective_cache_size, work_mem, shm_size) ; mem_limit postgres, worker, backend ; healthcheck worker ; cache de session TTL 5-10 s par hash de cookie ; un client httpx par service ; nginx gzip complet, proxy_buffering coupé seulement sur le SSE. Acceptance: compose config montre mem_limit et shm_size, SHOW shared_buffers via /verify = compose ; 50 requêtes authentifiées ≤ 6 lectures de sessions_auth ; worker healthy, bloqué → unhealthy; Out of scope: HSTS (NPMplus), publication de backend:8000"
```

### Step 17 — Pollings et Paramètres

**Rationale** : surtout frontend (`typescript-reviewer`), une route backend `/api/jobs/summary` (`python-reviewer`).

```bash
/orchestrate custom "ecc:tdd-guide,ecc:typescript-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-17] hooks/usePolling.ts (pause si document.hidden, intervalle ×4 sans job, reprise au visibilitychange) ; GET /api/jobs/summary remplace les 3 appels de JobsIndicator ; compteurs de maintenance à 60 s et en fin de job ; 13 sections inline de SettingsPage.tsx vers components/settings/ ; images différées. Acceptance: usePolling n'appelle rien quand document.hidden et reprend au retour ; JobsIndicator une requête par tick, /api/jobs/summary testé ; SettingsPage.tsx < 500 lignes, test des thèmes vert, vitest et tsc verts"
```

### Batch execution

```bash
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-1] Export PDF : url_fetcher WeasyPrint qui refuse tout sauf data:, HTML du Markdown assaini (nh3), titre échappé ; ZIP : scan ClamAV avant Tika dans process_zip, archive non_scanne refusée ; cadre « contenu = donnée non fiable » dans prompts.py (rapport, chat, mail.reponse, enrich). Acceptance: PDF avec <img src=file:///…> et <link rel=attachment> produit sans ressource ni exception, titre <script> échappé ; process_zip appelle scan_file et n'indexe rien si infecté ou non_scanne ; les 4 prompts portent le cadre"
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-2] destination_publique sur l'URL iCal et les testeurs IMAP/SMTP/DAV, message d'erreur uniforme, liste blanche LAN admin en base ; limite par IP sur /api/auth/login (fenêtre glissante en base) ; auth_active faux hors suspension → alerte dans /api/auth/me, log, notification admin ; rôle relu à chaque requête. Acceptance: iCal vers un hôte LAN refusé comme un hôte inexistant, liste blanche acceptée ; 21e login par minute d'une IP = 429, autre IP passe ; auth éteinte → alerte et journal"
/orchestrate custom "ecc:tdd-guide,ecc:build-error-resolver,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-3] nginx : CSP compatible Vite, frame-ancestors 'none', Referrer-Policy, Permissions-Policy ; SECRET_KEY par secrets/ Docker, repli fichier en 0600, decrypt qui journalise clé changée ou secret en clair ; monter fastapi, python-multipart, cryptography, weasyprint, pymupdf ; requirements-dev.txt ; pip-audit et npm audit en CI ; PostgreSQL et Tika liés à 127.0.0.1. Acceptance: suites et tsc verts ; en-têtes présents sur / via /verify ; pip-audit sans vulnérabilité haute, clé en 0600; Out of scope: HSTS (NPMplus), publication de backend:8000"
/orchestrate custom "ecc:doc-updater" "[Plan: docs/plan-coherence-structure-2026-12.md#step-4] Bandeau d'état normalisé en tête des 49 docs/plan-*.md ; corriger d'après le CHANGELOG les 7 en-têtes faux listés dans le plan ; fusionner HF ×2, Logs ×2, BookStack ×5 (PLAN-bookstak.md déplacé sous docs/) ; index en tête des 3 plans mails ; README.md réécrit court ; docs/README.md = index des plans par thème ; script de contrôle dans scripts/. Acceptance: chaque plan commence par la ligne État ; aucun « rien n'est codé » pour une fonction présente dans le CHANGELOG ; README sans DocFlow, mixtral ni n8n"
/orchestrate custom "ecc:doc-updater" "[Plan: docs/plan-coherence-structure-2026-12.md#step-5] Réécrire ROADMAP.md selon la structure cible du plan : une section par thème, blocs Fait / En cours / À faire / Idées, section Décisions tranchées, en-tête qui lit VERSION ; déplacer les sous-sections « Session » dans docs/roadmap-archive.md ; résoudre les contradictions listées (SMTP, étape 19, regroupement par source, n8n) ; une ligne Fait pour Musique, Vidéo, Liens, Publications. Acceptance: ROADMAP < 900 lignes sans « Session » ; comptage [x]/[~]/[ ] identique avant et après (ROADMAP + archive) ; contradictions résolues"
/orchestrate custom "ecc:doc-updater" "[Plan: docs/plan-coherence-structure-2026-12.md#step-6] Remettre CLAUDE.md au niveau de v1.289.0 : modules par thème, structure et schéma renvoyés aux sources de vérité, invariants gardés, flux d'extraction sans n8n, compose réel avec worker, règle des 7 thèmes, règles de mémoire (pas de /v1 Ollama, vitest PowerShell, str(uuid) SQLite, rangements = Thomas, services → routers interdit), phases d'avril archivées. Acceptance: aucun n8n actif ni GHCR comme registre ; liste des modules = entrées de menu + Wiki/Journaux/Paramètres ; chaque règle citée présente dans Pièges connus"
/orchestrate custom "ecc:tdd-guide,ecc:typescript-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-7] Sidebar.tsx : groupes repliables (état localStorage) selon le menu cible du plan, libellés depuis utils/themes.ts partagé avec themesParametres.ts ; Journaux (/logs) dans le groupe Administration ; un seul libellé pour /doc-applications ; CHEMINS_ADMIN corrigé ; lien dur /dossiers/devenir-parent remplacé par l'API ; set-hf → Intégrations, set-internet → Sécurité & accès. Acceptance: test vitest routes ↔ entrées de menu et CHEMINS_ADMIN exact ; /logs visible pour l'admin, absent pour l'utilisateur ; aucun lien dur vers un slug de données"
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:typescript-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-8] ExplorateurDossiers reçoit une source de données injectée (NAS indexé, SMB brut, dossiers surveillés) et un mode sélection ; SmbFolderPicker, IndexedDocsTree, PartagesSource et IndexedFolders deviennent des enveloppes fines qui le réutilisent. Acceptance: plus aucun fil d'Ariane ni table de dossiers hors components/explorateur/ ; tests Doublons/Liens/Sources verts, la sélection SMB renvoie le même chemin qu'avant ; recette /verify : Doublons, Créer, Sources › Indexés affichent la même colonne"
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:typescript-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-9] Créer components/ged/CarteDocument.tsx (grille et liste) pour GEDPage et AllDocumentsView, renommer DocumentCard en FicheDocument ; utils/format.ts remplace les 9 formatBytes ; hooks/useGlisserDeposer.ts pour Admin, WikiBooks, DossierDetail ; Confirmation.tsx et une Modale commune ; authApi dans api/index.ts. Acceptance: zéro formatBytes hors utils/format.ts, un seul helper draggable ; tests de rendu de CarteDocument ; apiClient importé seulement sous src/api/; Out of scope: fusion des deux stores de sélection"
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:code-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-10] Retirer les 7 composants jamais importés, les 4 hooks morts et leurs tests, la chaîne d'upload morte de documentStore, organizeApi et les 15 méthodes API inutilisées ; backend : mesure_rag* vers outils/, models/__init__.py complet, FusionFiche documenté, sort de connectors browse et rapports purge. Acceptance: knip/ts-prune sans export inutilisé ; vitest et tsc verts ; test pytest Base.metadata = modules ; endpoints sans client retirés ou documentés; Out of scope: /api/briefing/*, /api/agent/*, /api/documents/maintenance/*"
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-11] Extraire des routeurs vers services/ : search_service, extraction_factory, acces.exiger_utilisateur, compare_service, generation_contexte, documents_maintenance, agenda/vevent ; supprimer les 29 imports services → routers et les 12 routers → routers du plan ; tests/test_architecture.py interdit ces imports. Acceptance: test_architecture vert, grep « from routers » = 0 dans backend/services ; suite verte sans changement de réponse (search, compare, generate, upload) ; aucune fonction > 150 lignes dans les fichiers touchés"
/orchestrate custom "ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-12] Handler extraction dans job_handlers.py ; upload et extract enfilent le job et renvoient job_id au lieu de BackgroundTasks ; verrou Tika partagé entre processus par ligne d'état en base FOR UPDATE SKIP LOCKED comme la file GPU, idem transcription ; services/jobs_registry.py unique importé par main.py et worker.py. Acceptance: un upload crée un job extraction pending traité par le worker et un job running orphelin est repris, pas purgé ; deux processus avec tika_concurrence=1 sont sérialisés ; une seule liste d'enregistrement des handlers"
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-13] Remplacer toute lecture directe de settings.ollama_* par runtime_config.effective ou model_for ; os.environ des 5 services vers Settings ; prewarm une seule clé ; whisper-1 remplacé par transcription_model ; supprimer les champs Settings sans lecteur ; main.py journalise les URL effectives. Acceptance: grep settings.ollama_ = 0 hors runtime_config.py ; changer default_model en base change le modèle sans redémarrage et le log affiche les URL effectives ; config.py sans champ orphelin (test par introspection)"
/orchestrate custom "ecc:architect,ecc:refactor-cleaner,ecc:database-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-14] Sortir les migrations de database.init_db vers backend/migrations/NNNN_*.py avec table schema_migrations (ou Alembic selon décision) ; services/scheduler/ un fichier par planificateur ; découper routers/system.py et routers/documents.py par thème sans changer les préfixes d'API ; découper les 4 fonctions > 150 lignes. Acceptance: aucun fichier > 800 lignes dans routers/ et services/ hors prompts.py ; init_db < 60 lignes, base vide → schéma complet, base v1.289.0 → rien refait ; suite verte; Out of scope: renommage des racines d'API"
/orchestrate custom "ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-15] Supprimer length(coalesce(texte_extrait)) ; defer du texte et delete() SQL dans les lots cités ; index date_import DESC, partiel jobs, partiel embeddings sans embedding_small, nom_trgm en migration ; total approché sans filtre ; scans rattachés dans le worker avec LIKE indexable ; ef_search ≥ probe ; motif_like unique. Acceptance: grep length(coalesce(texte_extrait = 0, EXPLAIN sans Seq Scan du texte ; reenrich-batch ne charge pas le texte, LIKE avec _ ou % épargne le voisin ; index par migration, 400 voisins en 1re passe"
/orchestrate custom "ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-16] Compose : PostgreSQL réglé (shared_buffers, effective_cache_size, work_mem, shm_size) ; mem_limit postgres, worker, backend ; healthcheck worker ; cache de session TTL 5-10 s par hash de cookie ; un client httpx par service ; nginx gzip complet, proxy_buffering coupé seulement sur le SSE. Acceptance: compose config montre mem_limit et shm_size, SHOW shared_buffers via /verify = compose ; 50 requêtes authentifiées ≤ 6 lectures de sessions_auth ; worker healthy, bloqué → unhealthy; Out of scope: HSTS (NPMplus), publication de backend:8000"
/orchestrate custom "ecc:tdd-guide,ecc:typescript-reviewer,ecc:python-reviewer" "[Plan: docs/plan-coherence-structure-2026-12.md#step-17] hooks/usePolling.ts (pause si document.hidden, intervalle ×4 sans job, reprise au visibilitychange) ; GET /api/jobs/summary remplace les 3 appels de JobsIndicator ; compteurs de maintenance à 60 s et en fin de job ; 13 sections inline de SettingsPage.tsx vers components/settings/ ; images différées. Acceptance: usePolling n'appelle rien quand document.hidden et reprend au retour ; JobsIndicator une requête par tick, /api/jobs/summary testé ; SettingsPage.tsx < 500 lignes, test des thèmes vert, vitest et tsc verts"
```
