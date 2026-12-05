# ROADMAP — Matothèque

> GED locale intelligente (extraction Tika + IA Ollama + recherche sémantique
> pgvector), 100 % locale. Repo `AgestiTC/ged-local` · prod sur le **LXC « docker »**
> (Proxmox, 192.168.42.83) · version publiée **1.218.0** (24/11/2026) — la version servie se lit sous
> « Matothèque » en haut à gauche de l'appli, et `scripts/verifier-deploiement.ps1` fait foi.

## Statut général

🟢 **Projet avancé** — socle technique complet et fonctionnel (extraction,
indexation, recherche hybride, GED, rapports, comparatif). La suite consiste à
couvrir les besoins métier prioritaires et à brancher les connecteurs cloud.

> **Déploiement prod** *(historique, 14/07/2026)* : **v1.15.0 en production** sur le **LXC « docker »
> (Proxmox, 192.168.42.83)**, images tirées du **registre Gitea** `git.agesti.fr/agestitc/docflow-*`
> (build+push manuel depuis Windows). Base d'indexation migrée (~56 k docs). Déploiement :
> `/opt/docflow/docker-compose.yml` + secrets Docker + `.env` (`DOCFLOW_VERSION`).
>
> **Légende des états** : `[ ]` à faire · `[~]` en cours / partiel · `[x]` fait.
>
> **Audit d'avancement du 24/11/2026** : chaque case ouverte relue contre le code et le CHANGELOG.
> 114 corrigées, repérables à la note *(audit 24/11 : …)* qui cite la preuve (version, fichier) ;
> *SANS OBJET* = rendu caduc par une décision ou un changement (n8n retiré, GHCR abandonné, sujet tranché).

---

## ✅ Acquis (déjà livré, ≤ v1.7.2)

- [x] Pipeline extraction tous formats (Tika) + enrichissement IA (Ollama)
- [x] Indexation de **dossiers surveillés** (`/api/folders`, scan, browse) + workflow n8n `folder-watcher`
- [x] **Recherche hybride** full-text (pg_trgm/tsvector) + sémantique (pondération 40/60)
- [x] Détection de **doublons exacts** (SHA256) à l'ingestion + `POST /documents/purge-duplicates`
- [x] GED : catégories, tags, résumés IA · filtres par catégorie
- [x] Rapports libres + remplissage de templates + **tableau comparatif multi-groupes**
      (template Excel **facultatif** · sortie xlsx/pdf/docx/md · synthèse IA des écarts — v1.88.0)
- [x] Alignement modèle AgestiTC : VERSION, `/api/version` `/healthz` `/api/logs/tail`,
      Dockerfile non-root, CI build+verify, Dependabot, audit hebdo, hooks `.claude`

### Livré en v1.8.0 (taggé · CI → images GHCR)

- [x] **Docker de dev complet** « tout en conteneurs » (pattern NetSight) :
      `Dockerfile.dev` backend+frontend, `docker-compose.dev.yml` autonome, HMR, coexiste avec NetSight
- [x] **Doublons** : page dédiée + quarantaine `DOUBLON-MATOTEQUE` (cf. Phase 2)
- [x] **Paramètres — Services & modèles IA** : URLs Tika/Ollama/n8n **configurables en base**
      (éditables à chaud) + test connexion + statut live ; **liste des modèles dynamique**
      depuis Ollama + bouton rafraîchir (fin du hard-code)
- [x] **Administration des modèles IA** : détection MAJ (⚠️ digest vs registre) + mise à jour
      (`ollama pull` en streaming) depuis l'UI
- [x] **Sources de fichiers (local + SMB NAS)** : déclarer un serveur, lister ses partages SMB,
      parcourir avec **cases à cocher** (tout cocher/décocher), **indexer la sélection** ;
      identifiants **chiffrés (Fernet)** en base. ✅ validé sur le vrai NAS-MATO.
- [x] **Antivirus ClamAV** : scan des fichiers à l'indexation, fichier infecté **non indexé**
      (testé EICAR) ; statut dans le Header + Paramètres
- [x] Page **Doublons** simplifiée + section Sources unifiée (fin de la saisie manuelle / encart docker-compose)
- [x] **Catalogue universel** : extensions élargies (images, audio, vidéo, doc/ppt/xls, rar/7z…)
      et **configurables en base** (ajout perso) ; exclusion fichiers temp `~$` ; logs pysmb réduits
- [x] *(SANS OBJET, audit 24/11 : remplacée par l'épic Rangement ; écran Réorganiser retiré en v1.177.1.)* **Réorganisation d'arborescence par IA** *(plan phasé :
      [docs/plan-reorganisation-arborescence.md](docs/plan-reorganisation-arborescence.md))* — **REMPLACÉE par le Rangement
      (déplacement confié à Rangement en v1.141.1, écran retiré en v1.177.1)**. Phasage :
  - [x] **Phase 1 — Proposition + aperçu (virtuel, lecture seule)** : `POST /organize/propose`
        (IA → arbo + mapping + critères) + page « Réorganiser ». Aucun fichier déplacé, aucune écriture DB.
  - [x] **Phase 2 — Plan éditable + vue VIRTUELLE — livré (core)** : table `reorg_plan`
        {document_id, dossier_cible} ; `propose` **persiste** le plan ; `GET /organize/plan` +
        `POST /organize/plan/move` ; page Réorganiser **éditable en drag & drop** (glisser un doc
        vers un dossier, zone « nouveau dossier », reprise du plan au montage). **Aucun fichier
        déplacé** (100% réversible). Validé e2e (522 docs). Restes possibles : renommer/fusionner un
        dossier, navigation GED selon la vue virtuelle.
  - [x] **Phase 3 — Application PHYSIQUE (NAS/SMB) + undo — livré (dry-run validé)** : table
        `reorg_moves` (journal). `POST /organize/apply/dry-run` (simulation, rien déplacé) ;
        `POST /organize/apply` (job `reorg_apply` : `ensure_dir` + collisions `_(n)` + `move_file`
        + MAJ `chemin` + journal) ; `POST /organize/undo` (job `reorg_undo` : remet chaque fichier).
        Jamais de suppression ; **confirmation UI** ; page Réorganiser : Simuler · Appliquer au NAS ·
        Annuler la dernière. Dry-run validé (515/7). ⚠️ **Déplacement réel à tester sur un petit
        périmètre** (destructif mais réversible via Annuler).
  - [x] **Décision du 13/10/2026 — phase physique confiée à « Rangement »** (AgestiTC/rangement,
        `Gestion-des-dossiers/PLAN.md` § 2 et § 4) : seule cette application déplace des fichiers
        sur le NAS (deux outils = deux journaux d'annulation incompatibles). Matothèque garde les
        phases 1-2 (proposition + plan éditable, virtuel) et devient **source de propositions**
        (`/organize/propose`, `/organize/plan`). `/organize/apply` refusé par défaut
        (`reorg_application_physique`), simulation et **annulation** conservées : 5 fichiers
        déplacés le 02/07/2026 (1 lot) restent annulables.
        ⚠️ **10/11/2026 : Rangement devient un module de Matothèque** (voir l'épic « Rangement intégré
        à Matothèque » plus bas). `/organize/apply` reste coupé hors de ce module.
  - [ ] **Plus tard (phase 6 de Rangement)** : s'abonner aux événements de ses agents (« ajouté /
        modifié / déplacé ») pour n'indexer que le fichier changé, et passer la synchro auto de 1 h à 24 h.
        → reprise par l'épic « Rangement intégré à Matothèque », après l'étape 12.
  - [x] *(SANS OBJET, audit 24/11 : écran Réorganiser retiré en v1.177.1 ; lots, aperçu et annulation repris par le Rangement (étape 10, v1.177.0).)* **Phase 4 — Polish** : dry-run + rapport (n fichiers/conflits/volume), **tâche durable** (job,
        progression, reprise sur erreur) visible dans « Tâches »/Logs. Contrainte : conserver au
        minimum le **dossier parent** (cf. section dédiée plus bas).

---

## 🔎 Retours d'usage (suivi vivant)

### Session 2026-11-25 — Dossiers : classer par thème dans des sous-dossiers — **✅ LIVRÉ en v1.242.0**

*Constat : dans « 0-1 an — Nourrisson », les ressources sur la langue des signes s'empilaient en
sections à plat ; impossible d'y ranger les nouvelles entrées, de déplacer une section entière ou
de renommer le sous-dossier créé « langue-des-signes ». Et « Analyser (IA locale) » ignorait le
bouton IA GECO.* Plan : [docs/plan-dossiers-import-sous-dossier-geco.md](docs/plan-dossiers-import-sous-dossier-geco.md).

- [x] « Ranger les nouvelles entrées dans » (import + ajout), choix mémorisé par dossier, création
  d'un sous-dossier sur place.
- [x] Déplacer une section entière (menu ou glisser-déposer), archivées comprises.
- [x] Renommer un dossier / sous-dossier (slug inchangé).
- [x] Renommage enregistré automatiquement (frappe + sortie du champ, Échap annule), échec expliqué — v1.245.0 (26/11).
- [x] Analyse d'import qui suit IA LOCAL / IA GECO (admin seulement chez GECO, journalisé).
- [x] Déplacement d'une ressource limité à la même famille de dossiers (route jusque-là sans contrôle).

### Session 2026-11-19 — Fichiers du NAS remplis de zéros — **✅ LIVRÉ en v1.204.0**

> Relevé du stock « extracted » sans texte : 353 fichiers du NAS (factures, relevés, docx…) ne
> contiennent plus que des octets nuls, à leur taille d'origine. Tika ne disait rien : perte invisible.

- [x] Signalement : un fichier fait uniquement de zéros passe en **erreur** avec un message clair
  (« Fichier vide : il ne contient que des zéros… Restaurez-le depuis une sauvegarde »), sans appel à
  Tika ni à l'IA — à l'indexation comme à la relecture (`ia_contenu`).
- [x] Stock existant relu une fois après le déploiement (422 fichiers « format non reconnu »).
- [x] **Écran « Documents en erreur »** *(v1.266.0, 29/11/2026)* — *Paramètres › Maintenance* : erreurs par
  cause (fichier nul, délai, refus de Tika…) puis par dossier, liste, export CSV, « Relancer » un groupe.
  La liste des fichiers nuls n'est plus à refaire à la main. *Recompte du 28/11 : 352 toujours nuls +
  1 à 0 octet (`Documents\fichiers-nas-nuls-2026-11-28.txt`) ; restauration par Hyper Backup / USB.*
- [ ] Restauration des 353 fichiers depuis les sauvegardes du NAS — **Thomas** (liste :
  `Documents\fichiers-nas-vides-2026-11-19.csv`). Le rattrapage de nuit relit les erreurs chaque
  semaine : un fichier restauré revient tout seul.

### Session 2026-11-18 — n8n retiré, rattrapage de nuit — **✅ LIVRÉ en v1.197.0**

> Constat : depuis l'activation de l'authentification (11/11), n8n n'avait plus fait un seul appel accepté,
> sans que rien ne manque. Décision de Thomas : retirer n8n plutôt que le réparer, et confier la seule
> tâche encore utile (le rattrapage de nuit) au worker.

- [x] n8n retiré : voyant, réglage, test, workflows, script d'import, `N8N_URL` des compose.
- [x] Rattrapage de nuit (`services/rattrapage_nuit.py`) : erreurs → `ia_contenu`, texte sans analyse →
  `ia_enrich`, sans vecteurs → `ia_embed` ; 100 par volet, recul de 7 jours, 02:00 heure de Paris.
- [x] Trois jetons n8n révoqués en prod.
- [x] **Thomas** : les trois workflows désactivés dans n8n (18/11).
- [~] *(audit 24/11 : 1er passage relevé le 19/11 : erreurs 336 → 241, sans vecteurs 1 220 → 1 113 ; reste : passages suivants, plafond à décider.)* Suivre les premiers passages : 336 erreurs et 1 220 documents sans vecteurs au 18/11 → environ
  4 et 13 nuits au plafond actuel ; relever le plafond si la file se vide vite.

### Session 2026-11-16 — Recevoir la documentation des autres applications — **✅ LIVRÉ en v1.191.0 → v1.195.0** (réglages faits)

> Décision de Thomas : « on arrête de multiplier les interconnexions entre applications ». Une application
> **dépose** sa doc dans `\\NAS-MATO\Partage-Nas-Mato\[GED]\Docs-applications\<appli>\` (copie de fichier,
> session Windows, **aucun secret**) ; la Matothèque la ramasse (Source SMB), la classe et la versionne.
> Plan : [docs/plan-reception-doc-applications.md](docs/plan-reception-doc-applications.md) · convention pour
> les autres projets : [docs/reception-doc-applications.md](docs/reception-doc-applications.md).

- [x] Étape 1 — **Règles de classement par emplacement** (`regles_classement`, Paramètres › Sources & indexation) :
  catégorie, tags, tag tiré du sous-dossier ; « fixe » = l'IA ne reclasse pas, même aux nouvelles versions.
- [x] Étape 2 — **Versions** : classement conservé ; texte des 5 dernières versions remplacées archivé
  (`storage/versions`) et relisible.
- [x] Étape 3 — **En-tête Markdown** `appli / version / titre` (lecteur strict, sans YAML).
- [x] Étape 4 — Page **« Doc des applis »** (tous les utilisateurs) : version, dernier dépôt, alerte > 90 jours, historique.
- [x] Étape 0 — **Réglages** (Thomas, faits le 16/11, constatés en prod le 18/11) : droit DSM lecture `svc-ged` sur le dossier ; **Source SMB**
  « Docs des applications » (hôte `192.168.42.200`, identifiant `svc-ged`, mot de passe saisi dans l'écran =
  chiffré) ; **règle de classement** (même hôte que la Source !). Détail : `docs/reception-doc-applications.md` §4.
- [x] Étape 5 — Composeur Yealink : publie par dépôt (`doc/deposer-doc.ps1`), plus de BookStack.
- [x] Étape 6 — **Docs du cockpit → BookStack** *(v1.192.0, correctif v1.192.1 : Source trouvée par son compte
  `svc-ged`, hôte nettoyé d'un chemin UNC collé)* : `manifeste.json` (cockpit-docs/1) relevé toutes les 15 min, publié
  par la passerelle, `resultat.json` / `erreur.json`, manifeste archivé puis retiré. §6 de la convention. **Premier
  dépôt publié le 16/11** : 14 pages, livre « Cockpit Projets ».
- [x] Étape 6c — **Compte rendu du cockpit** sur une proposition *(v1.195.0)* : `propositions/decisions/*.json`
  (cockpit-docs-decision/1) clôt la proposition « Transmise » en « Appliquée » / « Refusée ». § 7 ter.
- [x] Étape 6d — **Cockpit** : écrit ce compte rendu à « Appliquer » / « Refuser » *(cockpit 0.8.40, 17/11)*. Premier
  compte rendu (README) relu et retiré le 17/11 — résultat « inconnue », normal : proposition antérieure à v1.194.0.
- [ ] Étape 6e — **Essai de bout en bout** (Thomas) : une NOUVELLE proposition sur une page « Cockpit Projets »,
  refusée dans le cockpit → doit passer « Refusée — décidé par svc-cockpit (cockpit) » au relevé suivant.
- [x] Étape 6b — **Réglages** (Thomas, 16/11) : droit DSM **suppression** pour `svc-ged`, Source de l'étape 0, projet
  `gestion-projet-appli` **déclaré** dans *Paramètres › Wiki BookStack › Passerelle* (livre `Cockpit Projets`).
- [x] *(CORRIGÉ v1.214.1, 24/11 : le test datait ses jobs avec l'heure réelle face à une horloge figée au 12/11 —
  bombe à retardement du TEST, pas du worker ; suite backend verte, 3 716 tests.)* Constat au passage :
  `test_reprises_differees.py::…pending_fantomes_ne_touche_pas_un_reporte` échoue **déjà sur
  `main` depuis v1.190.1**, toujours en v1.195.0 (sans lien avec ce chantier) — à regarder.

### Session 2026-11-16 — Corriger une page du wiki : « Proposer une modification » — **✅ LIVRÉ en v1.193.0 → v1.195.0**

> Demande de Thomas : corriger depuis *GED › Wiki › Liste des livres*, tous les utilisateurs peuvent proposer, et
> on doit savoir **qui** a proposé (session SSO). Décisions du 16/11 : les **administrateurs** valident ; une page
> écrite à l'éditeur visuel est **convertie en Markdown**. Convention : `docs/reception-doc-applications.md` § 7.

- [x] **Pages du cockpit** *(v1.193.0 / v1.193.1)* : la proposition est déposée pour le cockpit
  (`<projet>/propositions/*.json`, cockpit-docs-proposition/1, auteur SSO) — il l'applique dans le `.md` du projet.
- [x] **Toutes les pages, livres existants et futurs** *(v1.194.0)* : table `propositions_wiki`, écran
  *Wiki › Propositions* (admins : avant / après, Appliquer avec garde si la page a changé, Refuser avec motif,
  « Reportée » pour les projets à jeton), étiquette BookStack « Modifiée via la Matothèque ». Essayé par Thomas le
  16/11 : proposer, appliquer, revenir en arrière — OK. Les 214 pages du wiki sont en Markdown.
- [x] **Compte rendu du cockpit** *(v1.195.0)* : « Transmise » → « Appliquée » / « Refusée » (voir étape 6c ci-dessus).
- [ ] **Nom complet dans DSM** (Thomas) : sans lui, l'auteur s'affiche « tclement » au lieu de « Thomas Clément ».

### Session 2026-11-16 — Envoyer une liste de films et de séries à lycostorrent — **note pour plus tard, PAS codé**

Demande de Thomas (16/11) : depuis Matothèque, **envoyer une liste de films et de séries** à
**lycostorrent** (dépôt `code-claude-/lycostorrent-sf`, app Flask maison) pour qu'il les traite.
Repéré dans son code (lecture seule, 16/11) :
- « traiter » = créer une **veille** : `POST /api/lyco/veille` (titre, type, année, `tmdb_id`, client
  de téléchargement, catégorie, étiquettes ; `silent_first_scan` possible) — lycostorrent cherche
  ensuite sur ses indexeurs et envoie au client (qBittorrent/Transmission) ;
- lycostorrent sait déjà parler **service à service** : en-tête `X-Api-Key` = `LYCO_API_KEY`
  (`app/lyco/api_auth.py`, décorateur `api_or_token`) — **mais la route de création de veille est
  encore en session seule** (`@login_required`) : à ouvrir au jeton côté lycostorrent (sa session) ;
- il a déjà un `tmdb_id` par élément et une synchro Plex (`lyco_plex_item`) : de quoi éviter de
  demander ce qui est déjà dans la bibliothèque.

À faire :
- [ ] Côté lycostorrent : `api_or_token` sur `POST /api/lyco/veille` (+ une route « lot » si utile).
- [ ] Côté Matothèque : réglage URL + jeton (chiffré, comme les Sources), écran « Envoyer à
  lycostorrent » (sélection de films/séries — manquants d'une saga, saisons absentes d'une série,
  ou saisie libre), aperçu, puis envoi **confirmé** ; compte rendu (créées / déjà suivies / refusées).
- [ ] 100 % local : lycostorrent est sur le LAN, mais c'est LUI qui sort sur Internet → l'envoi reste
  une action confirmée, rattachée à « Demandes Mise à jour internet ».

### Session 2026-11-13 — Gestion des prompts et RAG qui apprend

Plan : `docs/plan-prompts-et-rag-apprenant.md` (branche `docs/plans-nas-prompts-rag`) — demande de
Thomas relayée par l'AIGUILLEUR ; décisions Q1 à Q7 tranchées le 13/11.

- [x] **A1** — registre `services/prompts.py` (clé, usage, format de sortie, texte d'origine) ;
  6 prompts migrés à l'octet près (enrichissement, vision, `qa.comprendre`, `qa.extraire`,
  `chat.ged.extraits`, `chat.ged.vide`) ; `qa.*` déclarés « chat » à l'AIGUILLEUR (avant :
  « autre »). ⚠️ Un usage de fond (enrichissement, embeddings, vision) est REFUSÉ à GECO : un
  prompt interactif ne doit jamais le porter.
- [x] **A2** — lecteur JSON unique `utils/json_ia.lire_objet` (v1.175.2 : remplace 6 parseurs
  + 2 réutilisations) · assembleur unique `utils/contexte_ia.assembler_documents` (v1.175.3 :
  remplace 4 boucles, sorties identiques à l'octet ; présentation et chat GED restent à part)
- [x] **A3** — *v1.199.0 (18/11)* : **liste fermée de 24 catégories** (+ « autre ») validée par Thomas,
  `services/categories.py` ; réponse de l'IA ramenée à la liste, catégories des règles de classement et
  corrections à la main préservées ; regroupement des fiches existantes simulé / appliqué / annulable
  (Paramètres › Maintenance). Inventaire au 18/11 : **26 prompts** encore hors registre, dont **25
  partent en usage « autre »**. *v1.200.0* : **A3b fait** —
  plus aucun appel en « autre » (décorateur `avec_usage`, 21 fonctions + 3 routes). **A3c fait** : les
  26 prompts migrés dans le registre (`prompts.rendre`, gabarits à variables contrôlées), texte envoyé
  identique à l'octet près (`tests/test_prompts_a3c.py` rejoue la capture d'avant migration). Non fait :
  consignes communes (reportées à A4) → **faites le 19/11 (v1.203.0) en garde-fous, pas en fragments** :
  texte envoyé inchangé, une version modifiée doit garder « JSON seul », « ne rien inventer », « en français »
  quand son origine les porte (`prompts.GARDE_FOUS`). **Piste A terminée.**
- [x] **A6 prompts du frontend** *(18/11, branche `feat/prompts-a6`)* : plus aucun texte de prompt dans
  `frontend/src` (hors exemples à copier d'AideDossiersPage) — consignes « documents de référence » au
  registre (`reference.analyse/corrigee`, versionnées par le modal « Consignes de base », rendu final par
  `POST /api/consignes/{cle}/rendu`, identique à l'octet près à la capture d'avant ; garde-fou de
  structure côté serveur), chat IA internet par clé (`consigne_systeme: internet.formulation`), presets
  versionnés (`prompts_presets_versions`, Historique / Restaurer dans Paramètres), seed sans modèle absent
- [x] **A4-A5 écran Paramètres › Prompts** *(18/11, branche `feat/prompts-a4a5`)* : liste par usage,
  version active, historique, différence ligne à ligne, enregistrer / revenir à l'origine / restaurer
  (table `prompts_versions`, jamais d'écrasement), contrat vérifié à l'enregistrement (422), version
  servie à chaud aux 2 processus (cache relu toutes les 2 s, ~10 s dans le worker), « Essayer » et
  « Faire relire par l'IA » sur l'IA locale ; routes `/api/system/prompts*` réservées à l'administrateur
- [x] **B0 point zéro** *(19/11, sans jeton : mesure EN PROCESSUS, `python -m utils.mesure_rag_processus`)* :
  rappel@5 46,7 %, rappel@10 46,7 %, MRR 0,362 (`matotheque-mesures/2026-11-19-reference.json`, hors dépôt).
  Constat au passage : l'embedding d'une question met 0,2 à 10 s selon la carte → au-delà de 8 s la GED
  retombe sans le dire sur le texte seul (`moteur_semantique: indisponible`) — à suivre (AIGUILLEUR / GPU).
- [x] **B1** *(19/11, v1.205.0)* : une seule recherche hybride (`routers/search.recherche_hybride`, GED +
  assistant + mode Question), `absent` exclus, fusion **RRF** (texte strict + nom de fichier approché +
  métadonnées « au moins un mot » + sens), cosinus du gate sur le préfixe 1024-d (même mesure que le sens,
  4× moins de calcul), chat = passage le plus proche pour un document long. B0 : rappel@5 53,3 %,
  rappel@10 56,7 %, MRR 0,417 ; 0,1 à 0,3 s par recherche. Jeu à affiner avec Thomas : q17 `ss.pdf`, q22/q24/q25
  (un chapitre précis parmi 40 — tout chapitre devrait compter), images q26-q28.
- [x] **B2** *(19/11, v1.206.0)* : journal des questions côté serveur (`rag_questions` : question, réglages,
  sources + passages, modèle, clés/versions de prompt, réponse, durée) — chat (GED Auto/Toujours) et mode
  Question ; « Mes questions à l'IA » dans le chat, section admin dans Journaux ; conservation 180 j.
- [x] **B3** *(20/11, v1.207.0)* : retours 👍/👎, réponse corrigée et pertinence de chaque source
  (`rag_retours`, un par question, celui de son auteur) — chat, mode Question, détail du journal ; bilan et
  filtre par retour dans Journaux.
- [x] **B6** *(20/11, v1.208.0)* : faits du mode Question gardés en base (`faits_documents`), repris
  tant que le texte envoyé et le prompt n'ont pas changé — plus de relecture IA après un redémarrage.
- [x] **B7** *(20/11, v1.209.0)* : corrections de la fiche marquées (`champs_manuels`), jamais réécrites
  par l'IA (réanalyse, nouvelle version, règle) ; catégorie corrigeable dans la fiche ; « Rendre à
  l'IA » ; corrections proches montrées en exemples à l'enrichissement.
- [x] **B4** *(20/11, v1.210.0)* : le classement apprend des sources jugées sur des questions proches
  (cosinus ≥ 0,80, ±30 % au plus) — **éteint par défaut**, à allumer dans Journaux si la mesure B0
  `--apprentissage` montre un gain une fois des retours donnés.
- [x] **B5** *(20/11, v1.211.0)* : réponse 👍 ou corrigée = réponse validée, proposée en tête pour une
  question proche (cosinus ≥ 0,90), retirée d'elle-même quand une source change (empreintes) — chat et
  mode Question ; case dans Journaux.
- [ ] B8 sur preuve (seulement si B0 montre que B1 à B4 ne suffisent pas)
- [ ] **Piste C — RAG de la GED locale ouvert aux autres applis locales, entre autres NetSight MATO**
  *(demandé le 25/11, cadrage seul : `docs/plan-prompts-et-rag-apprenant.md` §7)* — route stable
  `POST /api/rag/question` (réponse + sources, ou passages seuls), un jeton `mato_…` en lecture par appli,
  périmètre de documents par jeton (refus par défaut des papiers personnels), génération 100 % locale via
  l'AIGUILLEUR. **À trancher avec Thomas avant de coder** : sens (NetSight interroge la GED, ou la GED
  indexe NetSight ?), documents visibles, autres applis clientes. NetSight-GECO exclu.

### Session 2026-11-13 — Gestion des partages NAS : une entrée par partage, plus « tout le NAS »

Plan : `docs/plan-partages-nas.md` (relevé de l'index, cible, reprise de l'existant, 8 étapes).
**Rien n'est codé.** Aujourd'hui une seule source couvre tout le NAS : 283 394 fiches, 9 partages,
16 % de synchronisations en échec, et `home` indexé une seconde fois sous `homes/Tom` (69 891
fiches en double). Décisions P1 à P6 tranchées par Thomas le 13/11/2026 : liste de partages sous
la source, `home` fusionné dans `homes`, musique en catalogue seul, images décrites à la demande,
fiches absentes à regarder avant toute purge. Compte NAS dédié **`SVR-GED`** en lecture (P8).

- [x] **Étape 1 — Relevé contradictoire, index face au NAS réel** *(lecture seule)*. Fait le
  13/11 puis **complété le 04/12** (plan § 5 bis) : 7 dossiers et 13 PDF de racine jamais découverts
  (`Partage-Nas-Mato`, `music`, `Scan`), `Scans_Epson` disparu du NAS, toutes les synchros en échec
  dues à 2 causes (racine de `photo`, `Scans_Epson`), compte `svc-ged` trouvé et ses droits relevés.
- [x] **Droits du compte `svc-ged`** *(Thomas, dans DSM, faits le 05/12/2026 ; `docker` refusé par un « Pas d'accès » explicite, qui l'emporte sur les droits « everyone » du partage)* *(Thomas, dans DSM — le compte existe déjà, nommé `svc-ged` et non
  `SVR-GED`)* : lecture sur `homes` (avec `Tom`, `tclement`, `MLB`, `admin`, `julie`), `music`, `photo`,
  `Scan`, `Formation` ; **retirer** la lecture sur `docker` ; écriture limitée à `Scan` et à la corbeille.
  Ne basculer NAS-MATO dessus qu'**après** l'étape 5.
- [x] **Étape 2 — Conception du partage suivi** (04/12, plan § 6 étape 2) : table `source_partages`,
  une source lectrice par partage (`source_lectrice`, remplace 7 recherches par hôte), découverte depuis la
  racine sans casse, panne signalée une fois, déplacement en deux temps fusionné, Rangement indépendant.
- [x] **Étape 3 — Schéma et rétro-remplissage depuis l'index** (aucune fiche modifiée). *(v1.284.1, 04/12 : table `source_partages`, remplie au démarrage, 9 partages en prod ; rien ne la lit avant l'étape 4.)*
- [x] **Étape 4 — Synchronisation par partage** : découverte depuis la racine, fichiers de racine,
  compte rendu par partage, partage en panne signalé une fois. *(4a v1.285.0, 04/12 : tout cela, plus la
  découverte coupée pour `homes`/`home` ; 4b + 4c v1.286.0 : une source lectrice par partage, déplacement
  en deux temps recollé au lieu d'« absente + nouvelle ».)*
- [x] **Étape 5 — Fusion de `home` dans `homes/Tom`** *(faite en prod le 04/12/2026, GO de Thomas : sauvegarde
  `/opt/docflow/backups/avant-fusion-2026-12-04.dump`, essai 400 puis 69 500 ; 69 900 fiches retirées,
  0 texte / fiche IA / vecteur perdu sur 132 656 fichiers, 0 copie orpheline ; 298 632 → 229 118 fiches ;
  `home` n'est plus suivi. Outil v1.287.0.)*
- [x] **Étape 6 — Paramètres › Sources : un bloc par partage.** *(v1.288.0, 04/12 : tableau par partage sous chaque source, suivi / fréquence / synchroniser un partage, pannes en rouge.)*
- [x] **Étape 7 — Profil de traitement par partage** (tout traiter, catalogue seul, sans IA) *(05/12/2026, v1.289.0)* : colonne « Traitement » du tableau des partages ; lu par la synchro, le pipeline et les rattrapages d'IA (« Relancer l'IA », nuit) ; changer de profil ne retraite rien. `music` en « Texte sans IA » (P4).
- [x] **Étape 8 — Vérification, bascule, documentation** *(05/12/2026)* : contrôle à blanc avant bascule, `svc-ged` voit
  exactement les mêmes fichiers que `Tom` sur les 7 partages (546 000 fichiers, dont 502 119 dans `homes`, aucun
  dossier illisible), écrit dans `Scan`, est refusé sur `docker` ; source GED NAS-MATO basculée sur `svc-ged`
  (retour arrière : `/app/storage/retour-arriere-svc-ged.json`) ; synchro de contrôle : 31 dossiers, 228 606
  inchangés, **0 disparu, 0 échec**, 5 nouveaux ; synchros sur 24 h : 0 % de tâches en échec (16 % avant).
- [x] **Purger 193 fiches absentes de `Partage-Nas-Mato`** *(accord de Thomas, faite le 04/12 : 193 retirées de l'index, aucun fichier touché)* :
  tranché sur les chiffres le 04/12, les 191 de `[MaTo]/Dossier mariage` sont des doublons périmés (les
  photos ont été déplacées dans `Photos-Mathilde/qualité Google/` et y sont déjà indexées, rien n'est
  perdu) ; 2 de `[MaTo]/MLB` introuvables depuis le 12/10.
- [ ] **Pour le Rangement** *(étape 8 de son plan)* : renommer fichiers et dossiers de musique
  d'après les albums, l'IA proposant l'album quand les étiquettes manquent — demande de Thomas du
  13/11 (P4).

### Session 2026-11-13 — Le wiki BookStack dans les questions : le garder à jour — **✅ LIVRÉ en v1.276.0** (réindexation chaque nuit)

Question de Thomas : « BookStack est-il bien consulté par les questions posées dans Matothèque ? »
**Réponse : oui.** Les pages du wiki sont indexées dans la GED (handler `index_wiki`, 1 document
par page, `wiki://<id>`, catégorie « livre », avec embeddings), et `qa_service` ne les écarte pas.
Elles remontent donc dans *Assistant › Poser une question* et dans le *Chat* en mode GED
« auto »/« toujours ». **Le seul trou, c'est la fraîcheur** : l'indexation ne part que par le
bouton admin « Indexer le wiki » (`POST /api/wiki/index`). Une page créée ou modifiée dans
BookStack reste invisible pour les questions jusqu'au clic suivant.

- [ ] **Vérifier la prod** : une recherche GED filtrée sur la catégorie « livre » renvoie-t-elle
      des pages ? Sinon, lancer « Indexer le wiki » une fois.
- [x] *(v1.276.0, 03/12 : `services/wiki_auto.py`, chaque nuit à 03:30 heure de Paris, verrou consultatif, pas de doublon si une indexation attend, lot soumis à la pause IA et à la plage horaire.)* **Réindexation automatique du wiki** : planifier `index_wiki` (p. ex. une fois par nuit),
      **dans la plage horaire des tâches de fond** (Paramètres › Maintenance). Prévoir un verrou d'avis
      Postgres (un seul process planifie, comme `_planifier_syncs`) et ne pas en ajouter une 2ᵉ
      si une est déjà en attente ou en cours. Coût faible : le handler saute les pages au hash
      inchangé et supprime les pages disparues.
- [x] *(v1.276.0 : sur Wiki › Liste des livres — « chaque nuit » + heure pour l'admin, dernière indexation pour tous ; une fois par nuit, pas d'autre périodicité.)* **Réglage** : activer ou couper la réindexation automatique, et choisir sa périodicité
      (Paramètres › Wiki BookStack). Afficher la date de la dernière indexation.

### Session 2026-11-12 — Listes de modèles groupées par origine (GECO / MATO)

Plan : [docs/plan-liste-modeles.md](docs/plan-liste-modeles.md) · branche `feat/liste-modeles`.

- [x] Étape 1 — Backend : origine de chaque modèle, liste GECO en lecture seule
  (`modeles_externes_url`), refus côté serveur d'un modèle absent d'Ollama.
- [x] Étape 2 — Frontend : `grouperModeles` et `OptionsModeles`, seuls porteurs du groupement.
- [x] Étape 3 — Dix emplacements groupés et triés (les échecs IA restent triés par nombre d'échecs).
- [x] Étape 4 — Vérifié sur pile jetable (faux Ollama, faux fournisseur de liste GECO).
- [x] **Livraison** — fusionnée dans `main` et déployée en **v1.166.0** (12/11/2026).
- [ ] **Après déploiement (action de Thomas)** — la route de liste de l'AIGUILLEUR est en service
  depuis le 12/11 (version 0.10.0). Saisir
  `http://192.168.42.105:21450/modeles/externes` dans *Paramètres › Services & modèles IA ›
  Modèles GECO / AIGUILLEUR*.
- [x] **Étape 5 — Utiliser un modèle GECO** *(12/11/2026, branche `feat/ia-geco`)* — par le bouton
  ci-dessous, et seulement par lui. Destination décidée côté serveur
  (`resoudre_modele_interactif`), envoi `/v1/chat/completions` via l'AIGUILLEUR avec
  `X-AI-Sortie: geco`, plafond 32 Mio, journal de chaque envoi sans contenu. Dans le doute, refus.
- [x] **Bouton « IA LOCAL / IA GECO »** *(12/11/2026)* — réglage global, **réservé à
  l'administrateur** (décision de Thomas : les utilisateurs restent en 100 % local), demandes
  interactives seulement, confirmation à la bascule, bandeau permanent. Vérifié sur pile jetable
  avec une fausse passerelle (API puis navigateur, sessions administrateur et utilisateur).
  Choix pris par défaut, **à confirmer par Thomas** : activer IA GECO exige l'authentification
  active ; les automates (jetons n8n) ne sortent jamais.
  **Non vérifié en réel** : un envoi vers le vrai GECO (ses modèles ne se chargeaient pas le 12/11).
- [x] **Relecture de sécurité de l'étape 5** *(12/11/2026)* — aucun constat critique ni élevé.
  Trois écarts corrigés avant livraison : rien ne sort pendant une suspension de secours ni
  authentification éteinte (y compris une tâche déjà en file), pas d'activation du bouton pendant
  une suspension, modèle d'un regroupement et modèle préféré d'un prompt refusés s'ils sont GECO.
- [ ] **À décider par Thomas — `ollama_url` pendant une suspension de secours** : c'est l'adresse
  où part le contenu en mode GECO, et une suspension laisse toute personne du réseau la modifier
  (comme tous les réglages, hors authentification). Proposition : la protéger, avec
  `modeles_externes_url`, comme les réglages d'authentification.
- [x] **Adresse de la liste GECO enregistrée seule + bouton « Tester »** *(13/11/2026, v1.171.0)* —
  elle se perdait à l'enregistrement global des Paramètres (cause non établie).
- [ ] **Limites connues de l'IA GECO** (détail : fin de `docs/plan-liste-modeles.md`) : pas de
  filtre de confidentialité sur ce qui part ; une tâche GECO est rejouée après un plantage du
  worker ; le journal d'activité garde le texte complet des rapports (antérieur à l'étape 5).
- [x] **Journal d'activité du chat** — *(FAIT v1.215.0, 24/11 : décision de Thomas = **une ligne par
  message, sans le contenu**. Action `chat` dans `audit_events` : auteur, modèle, durée, issue, tailles,
  mode GED, GECO ou non — jamais la question ni la réponse.)* Avant : trois lignes techniques dans le
  fichier de log, rien dans le journal d'activité, conversation non conservée.
- [~] *(25/11 : contrôlés sur pile jetable — Regroupements, modèle préféré d'un prompt, page Hugging Face,
  diagnostic IA : 2 défauts corrigés en v1.224.2 (« Ollama injoignable : » vide, adresse AIGUILLEUR périmée
  dans l'aide). Reste : le CONTENU d'un tableau comparatif, qui demande une IA qui répond.)* **Écrans non contrôlés à l'œil** lors de la vérification : Regroupements, modèle préféré
  d'un prompt, page Hugging Face, diagnostic IA, contenu du tableau comparatif (structure vue).
- [~] *(audit 24/11 : 5 constats refermés (étape 5 et v1.216.1) ; 25/11 : état GECO en retard corrigé (v1.224.1), intertitres laissés tels quels (choix de Thomas) ; reste : tests de rendu des écrans.)* **Constats mineurs des relectures, non traités** :
  - ~~pas de longueur maximale sur les champs « modèle » des requêtes~~ — fait v1.216.1 (200 caractères,
    refus 422 avant toute lecture de liste) ;
  - ~~le nom contrôlé est nettoyé de ses espaces, mais c'est le nom brut qui part vers Ollama~~ — fait
    v1.216.1 (Question, présentations, regroupements transmettent le nom validé ; espaces seuls = « Auto ») ;
  - ~~un nom inconnu envoyé par un utilisateur connecté déclenche une lecture de la liste GECO~~ — déjà
    refermé par l'étape 5a ; prouvé par un test le 24/11 (v1.216.1) ;
  - ~~Ollama ET liste GECO muets : un nom GECO passe le contrôle~~ — refermé à l'étape 5 (refus) ;
  - ~~le worker ne recontrôle pas le modèle d'un job déjà en file ; réglages de modèle non
    validés à l'écriture~~ — fait à l'étape 5 (défaut, par usage, vision, modèle préféré d'un
    prompt, modèle d'un regroupement) ;
  - pas de test de rendu des écrans eux-mêmes (seuls l'utilitaire et le composant sont testés) ;
  - ~~intertitres de groupe peu lisibles par un lecteur d'écran~~ — *laissé tel quel le 25/11 : les
    `<optgroup>` « GECO » / « MATO » sont un choix de Thomas (« l'utilisateur veut voir MATO ») ;
    l'option GECO dit déjà « · internet ». À rouvrir seulement s'il veut un libellé plus long.* ;
  - ~~après enregistrement de l'adresse GECO, l'état affiché peut rester l'ancien quelques
    secondes (propagation du réglage entre les deux processus du backend)~~ — fait v1.224.1 :
    l'enregistrement seul de l'adresse attendait déjà 2,5 s ; le bouton « Enregistrer » global
    rechargeait tout de suite, il recharge maintenant une seconde fois après 2,5 s (liste + voyants).
- [x] **Documentation** — `README-UTILISATEUR.md` (§ 7) et `CLAUDE.md` mis à jour avec l'étape 5.
- [x] *(FAIT v1.214.1, 24/11 : route, ses tests et le faux e2e supprimés.)* **Ménage** — `GET /api/generate/models` n'a plus d'appelant dans l'interface (seulement
  `frontend/e2e/fixtures.ts`, dont le commentaire est périmé) : à supprimer ou à aligner.
- Écart assumé : la liste des échecs IA reste triée par nombre d'échecs, pas par nom.

### Session 2026-11-12 — Lots IA groupés par modèle (la carte graphique saturée par le traitement de fond)

Plan : [docs/plan-lots-ia-par-modele.md](docs/plan-lots-ia-par-modele.md). Le traitement de fond
enchaîne trois modèles par document alors que deux seulement tiennent en mémoire vidéo : ~1 840
chargements de modèle par jour, poste de travail ralenti.

- [x] *(SANS OBJET, audit 24/11 : palliatif rendu inutile par les lots par modèle (étape 3, v1.165.0) et la plage horaire (étape 4, v1.170.0).)* **Étape 0** — en attendant : « Pause IA » en journée, tâches IA simultanées à 1 (action de Thomas)
- [x] **Étape 1** — usage déclaré à la passerelle (`X-AI-Usage`) + relevé de référence — **v1.163.0**
- [x] **Étape 2** — moins d'appels : embeddings par paquets, lecture d'images en une passe — **v1.164.0**
- [x] **Étape 3** — pipeline en trois jobs chaînés, le worker reste sur la même étape (la vraie correction) — **v1.165.0**
- [x] **Étape 4** — plage horaire des lots *(13/11/2026)* : réglage « Tâches de fond : plage horaire »
  (Paramètres › Maintenance), heure de Paris, plage à cheval sur minuit gérée. Hors plage, les lots
  attendent comme en pause IA ; « Créer », la discussion et la recherche restent servis ; un voyant
  le dit dans l'en-tête. **Écart avec le plan** : livré VIDE par défaut (à toute heure) au lieu de
  22h00 → 06h00, pour ne pas arrêter l'indexation de jour à la mise en production sans décision ;
  le bouton « Nuit (22 h → 6 h) » pose la plage en un clic. **Action de Thomas** : choisir la plage.
- [x] **Étape 5** — échecs propres *(12/11/2026)* : une tâche de la chaîne IA en incident passager
  (délai dépassé, 504, passerelle indisponible) est **reportée** (2, 5, 15, 30, 60 min, cinq reports)
  au lieu d'être rejouée tout de suite ; on ne change de modèle que si le modèle demandé est
  absent ; les embeddings n'ont plus de modèle de secours (768 dimensions contre 4096). Faite
  avant l'étape 4. Vérifié sur PostgreSQL jetable (migration des colonnes, prise de tâche, report).
  **Non vérifié** : un vrai 504 de bout en bout, et le gain en prod (étape 6).
- [x] **Étape 6** — relevé après, comparaison, documentation *(13/11/2026, close le 19/11)* : relevé fait sur les
  9 heures de charge qui ont suivi l'étape 3 ([docs/mesures/lots-ia-apres-2026-11-13.md](docs/mesures/lots-ia-apres-2026-11-13.md)) :
  64 chargements de modèle au lieu de 1 888 la veille (÷ 8 à nombre d'appels égal) ; les délais
  dépassés baissent sans disparaître (51 appels coupés à 300 s par la passerelle l'après-midi du
  12/11). Documentation à jour. **18/11** : second relevé ([docs/mesures/lots-ia-2026-11-18.md](docs/mesures/lots-ia-2026-11-18.md)) —
  aucune charge du pipeline depuis le 12/11, donc pas de relevé 24 h possible ; sur la plus grosse charge
  de la période (Rangement, 16/11) : 1,7 chargement pour 1 000 appels, 0 erreur 500. Il a révélé un calcul
  IA du Rangement lancé 4 fois (corrigé en v1.198.0). **19/11** : premier rattrapage de nuit relevé — 204
  documents en file à 2 h 02, tout écoulé à 3 h 59, 4 échecs sur 404 tâches ; erreurs 336 → 241, sans
  vecteurs 1 220 → 1 113 ; 2 rechargements dus à des modèles d'un autre client via l'AIGUILLEUR. Le 24 h
  attend une grosse indexation. **Proposé** : ne pas regrouper les embeddings
  entre documents (gain de quelques dizaines de secondes par nuit) — à rouvrir sur une grosse indexation.

> Consigné **au fil des questions/retours** pendant l'utilisation réelle, pour un suivi
> fiable des deux côtés. On coche/déplace au fur et à mesure.

### Session 2026-09-18 — Analyse du projet (4 relecteurs : backend, frontend, sécurité, base)

*Constats vérifiés dans le code ou en prod avant d'être retenus.*

- [~] *(audit 24/11 : active en prod depuis le 11/11 (v1.145 → v1.162) ; jetons n8n sans objet depuis v1.197.0 ; reste : échec intermittent du banc e2e (« non_configure »).)* **Authentification de l'API** — *décidé le 31/10/2026* : un identifiant par personne via le
      **SSO Server du NAS** (OpenID Connect, groupes DSM `matotheque-admin` / `matotheque-utilisateurs`),
      plan `docs/plan-authentification.md`. Étape 0 (SSO sur `https://sso.tclement.fr`, application,
      groupes, comptes `tclement` et `MLB`) faite. *v1.145.0* : étape 1, connexion OIDC côté backend,
      livrée **éteinte**. *v1.146.0* : étape 2, toute l'API protégée + rôles + CSRF + secours, éteinte.
      *v1.147.0* : espaces du foyer ouverts au rôle utilisateur, flux RSS du LAN refusés (SSRF).
      *v1.148.0* : étape 3, écran de connexion, menu utilisateur, Paramètres › Utilisateurs
      (Bloquer / Déconnecter partout), éléments admin masqués au rôle utilisateur.
      *v1.149.0* : étape 4, jetons d'automates (n8n) plafonnés aux dossiers surveillés, liés à leur
      créateur ; workflows n8n mis à jour.
      *02/11/2026* : étape 5, auteur de chaque écriture / export au journal, propriétaire des
      tâches (Arrêter / Continuer : son auteur ou un admin).
      *04/11/2026* : étape 6, banc de bout en bout `scripts/e2e-auth/lancer.sh` (SSO simulé en
      HTTPS, 2 processus, vrai nginx, deux routes) — 46 contrôles verts + sortie de secours.
      Aide : écran de connexion + page wiki « Se connecter à Matothèque ». Journal conservé 1 an
      (réglé en prod le 04/11). *v1.162.0 (11/11/2026)* : section **Paramètres › Authentification
      (SSO)** (réglages OIDC, première connexion admin, activer / éteindre) ; NPMplus ouvert au réseau
      Docker du LXC (le backend joint le SSO, 200). *11/11/2026* : réglages saisis par Thomas, première
      connexion admin (`tclement`), banc e2e (3 passages verts sur 4), **authentification ACTIVÉE en
      prod** — vérifié sur les deux routes : API sans session = 401, `/api/version` = 200.
      ~~Reste : créer les 3 jetons n8n~~ → **sans objet : n8n retiré le 18/11/2026 (v1.197.0)**, jetons
      révoqués. Reste : investiguer l'échec
      intermittent du banc (compte hors groupes → « non_configure » au lieu de « acces_refuse »,
      1 passage sur 4, accès refusé quand même).
- [x] **File IA pilotable** — *planifié le 02/11/2026 ; v1.149.2 : la pause se dit ; v1.151.0 : pause = lots seulement ; v1.152.0 : file lisible, Continuer / Laisser / Annuler, X-AI-Priority ; 02/11 : panneau aussi dans rapport / présentation / regroupement ; v1.196.0 (18/11) : aide « Pourquoi ma tâche attend ? » (wiki, page 287) reliée depuis le panneau — chantier clos* : `docs/plan-file-ia-priorites.md`. La pause IA
      bloquait un comparatif avec un message faux (« d'autres tâches passent avant ») ; « Créer »
      prioritaire, Continuer / Laisser en file / Annuler, repère temporel, `X-AI-Priority` vers AIGUILLEUR.
- [x] **Appels IA sans `format=json`** — *02/11/2026* : `_deduire_colonnes` était déjà corrigé (JSON
      imposé + 2 essais) ; `grille_analyse.evaluer_critere` l'est à son tour (même défaut).
- [x] **Comparatif en multi-process** — *v1.110.0* : job durable `comparatif`, état en base.
- [x] **« N/A » silencieux du comparatif** — *v1.110.0* : « ⚠ Échec de l'IA », journalisé.
- [x] **Index `jobs`** — *v1.110.0* : `(document_id, type, statut)` et `(statut, type, created_at)`.
- [x] **Priorité interactif > lots dans le worker** — *v1.110.0* (conséquence du passage du
      comparatif dans la file GPU).
- [x] **Comparatif « analyse d'offres »** — *v1.138.0* (plan : docs/plan-comparatif-rao.md) :
      grilles RAO aux intitulés variés + liste de critères reconnues, fiches points forts /
      faibles par candidat, budget de contexte suivant `num_ctx`, consignes en tête, aperçu et
      téléchargement des modèles, cause du refus affichée.
- [x] **Comparatif : notation chiffrée, total pondéré et classement calculés par le code** — *v1.142.0*
      (plan, step 5) — avec formules visibles dans l'Excel.
- [x] **Comparatif : barème lu dans la grille** — *v1.139.0* : échelle lue dans l'en-tête
      (« Note sur 20 »), total provisoire en formule. *v1.143.0* : **libellés du barème lus**
      (« 0 = Absent… », en ligne ou en tableau) et appliqués par l'IA, affichés dans l'aperçu.
      *v1.144.0* : **grille détectée corrigeable avant lancement** (critères retenus / noms /
      points, échelle, barème) — plan, step 2.
- [x] **« Faire relire par l'IA »** les prompts (Créer + Paramètres) — *v1.139.0*.
- [x] **Comparatif : « Documents du marché »** — *v1.140.0* : exigences par critère confrontées aux
      offres ; analyse et version corrigée du CCTP ; consignes de base versionnées.
- [x] **Comparatif : cause lisible de chaque échec** — *v1.157.0* : boucle / délai / injoignable /
      réponse rédigée ou coupée ; titre en ligne 1 refusé comme critère ; second essai anti-boucle.
- [x] **Grilles inconnues apprises par l'IA locale, puis mémorisées** — *v1.159.0* (autonomie : vérification sur le classeur, empreinte de forme).
- [x] **Grille RAO en sections reconnue et remplie par nom** — *v1.158.0* (forme MA26049/50, échelle par critère).
- [x] **Fenêtre de confirmation de l'application partout** — *v1.156.0* : plus aucune boîte du
      navigateur (31 `confirm`/`prompt` remplacés, test anti-retour) ; comparatif : temps restant
      estimé, échec total qui dit la vraie cause (IA injoignable ≠ réponse illisible).
- [ ] **Enregistrement d'un prompt « cassé »** (signalé 04/11) — non reproduit sur pile jetable ; en attente du symptôme exact.
- [x] **Comparatif : préparer un appel d'offres en cochant son dossier** — *v1.155.0* : candidats
      par sous-dossier, CCTP du dossier parent au marché, grille `*RAO*A*REMPLIR*` en template,
      variables `[DOSSIER PARENT]` / `[*fichier*]` dans les instructions ; arbre relu après synchro.
- [x] **Cloche des notifications** — *v1.140.0* : bilan « idées d'évolution » mensuel / trimestriel.
- [x] **Rapport libre : même défaut multi-process** — *v1.111.0* : job durable `rapport`
      (`services/rapport_jobs.py`), texte partiel en base, interactif prioritaire.
- [x] **Erreurs réseau avalées dans Dossiers** — *v1.111.0* : 8 actions, toast avec le motif.
- [x] **Impossible de vider un réglage** — *v1.111.0* : champ non secret vide = surcharge retirée
      (`runtime_config.unset_many`) ; secret vide = conservé.
- [x] Mineurs — *v1.111.0* : `defer(texte_extrait)` dans la liste (⚠️ `tika_metadata` gardé :
      il donne la date de création — l'audit se trompait sur ce point) ; `catch (e: any)` →
      `extractApiError` ; composant `Fraicheur` ; CLAUDE.md.
- [ ] Non retenus de l'audit frontend (faible gain) : cast `as Document` partiel dans GEDPage,
      fonctions de rendu non mémoïsées (`carteResultat`…).

### Session 2026-09-16 — « Relancer l'IA » bloqué à 1 220 — **✅ LIVRÉ en v1.109.1 + v1.109.2**

*Question du 16/09 : « le compteur est toujours à 1220 ? » (Paramètres › Maintenance).*

- [x] **Diagnostic** : les 1 220 docs sont tous longs (médiane 31 000 caractères). Ollama, alors
      en contexte 4096, coupait le **début** du prompt (les consignes) ; le modèle rendait un JSON
      vide, accepté comme un succès → doc « enrichi » sans catégorie, tâche « terminée ».
- [x] **Enrichissement sans catégorie refusé** (nouvel essai, puis modèle suivant) et **job
      `enrich` en échec visible** dans « Tâches ». (`extraction.py`, `job_handlers.py`)
- [x] **`num_ctx` explicite** (`OLLAMA_NUM_CTX`, 16384) à chaque génération et au
      pré-chargement, aligné sur le serveur. (`ollama_service.py`, `config.py`)
- [x] **Étape applicative** : relance faite le 16/09 — **1 220/1 220 enrichis**, zéro échec
      (constaté en base le 18/09).
- [x] **Échecs chroniques** (audit) — *v1.109.2* : au-delà de 3 échecs `enrich`, le lot ne
      relance plus le doc ; compteur « dont N en échec répété » + « Réessayer quand même »
      (`inclure_echecs`). (`routers/documents.py`, `SettingsPage.tsx`)
  - [x] *v1.109.3* — **journalisés avec nom + chemin** : au 3ᵉ échec (`handler_enrich`) et à
        chaque lot (liste des écartés, 50 par ligne). Demandé le 18/09.
- [x] **Job `analyze`** (audit) — *v1.109.2* : échoue sur « texte mais pas de catégorie » et
      sur fichier infecté ; reste « terminé » sans texte (photo, vidéo). (`job_handlers.py`)
- [x] **Dérive `num_ctx`** (audit) — *v1.109.2* : règle du diagnostic IA (contexte chargé ≠
      `OLLAMA_NUM_CTX`) + avertissement au journal si le modèle épinglé est rechargé en
      génération (`load_duration` ≥ 2 s). (`diagnostic_ia.py`, `ollama_service.py`)

### Session 2026-09-15 — Congés liés à la naissance, par parent — **✅ LIVRÉ en v1.109.0**

*Demandé le 15/09 : mettre en place les congés légaux de naissance, congé paternité et congé
de naissance, **paramétrables par parent — la mère et le co-parent**. Puis, capture à l'appui :
le bouton « simuler / valider » vit **dans le planning**, à côté de « Ajouter un événement ».*

**Livré le 15/09 en v1.109.0** — tout ce qui suit est fait, sauf mention contraire. Les durées
et délais ont été **relevés le jour même** sur service-public.gouv.fr, ameli.fr et Légifrance
(décret n° 2026-419 du 30 mai 2026 pour le congé supplémentaire), et vivent dans
`services/conges/regles.py`, daté et sourcé. Le calcul est en fonctions pures
(`services/conges/calcul.py`), 47 tests dédiés.

**Deux choses que la note initiale n'avait pas vues, et que la demande a corrigées** : l'entrée
n'est pas un onglet mais un **bouton du planning** — c'est là qu'on regarde son temps ; et la
validation devait être **par groupe** (un parent × un type), parce que les décisions ne se
prennent pas au même moment.

Ça tombe bien : le dossier « Devenir parent » est déjà **ancré sur la date du terme**, et le
rétroplanning sait poser des jalons avant et après elle (`jalons.mois`, négatif avant). Les
congés sont exactement ce que cette ancre permet de calculer — c'est leur place naturelle,
pas un écran de plus.

#### Trois congés qu'on confond, et c'est là que se perd du temps

- [x] *(audit 24/11 : livré v1.109.0, services/conges/regles.py.)* **Congé de naissance** — quelques jours, à la charge de l'employeur, pris à l'arrivée de
      l'enfant.
- [x] *(audit 24/11 : livré v1.109.0, regles.py + calcul.py.)* **Congé de paternité et d'accueil de l'enfant** — bien plus long, indemnisé par la
      Sécurité sociale, avec une **part obligatoire** accolée au congé de naissance et un
      **solde fractionnable** à prendre dans un délai limité.
- [x] *(audit 24/11 : livré v1.109.0, selon le rang et les naissances multiples.)* **Congé de maternité** — prénatal et postnatal, dont la durée **dépend du rang de
      l'enfant et d'une naissance multiple**.

Ces trois-là **se cumulent** et ne se demandent pas au même guichet. Les afficher comme une
seule ligne « congé » serait la faute à ne pas commettre : c'est précisément la confusion qui
fait perdre des jours auxquels on avait droit.

#### Par parent, et sans présumer qui est qui

- [x] *(audit 24/11 : livré v1.109.0, ParamsMere / ParamsCoparent + CongesNaissance.tsx.)* **Deux profils paramétrables** : le **parent qui accouche** et le **second parent**. Le
      vocabulaire compte et n'est pas une coquetterie — le congé de paternité **et d'accueil de
      l'enfant** est ouvert au conjoint ou partenaire de la personne qui accouche, quel que soit
      son genre. Un écran qui dit « le père » se trompe pour une partie de ses utilisateurs, et
      leur laisse croire qu'ils n'y ont pas droit.
- [x] *(FAIT v1.224.0, 25/11 : case « Employeur prévenu » sur chaque préavis = `fait` du jalon posé (même case que le planning, coupe les alertes) ; reprise et fractionnement en v1.109.0.)* Par parent : **date de reprise souhaitée**, **fractionnement** envisagé, **employeur
      prévenu ou non**. C'est le dernier point qui a une échéance dure — la demande se dépose
      **avec un préavis**, et l'oublier coûte le congé lui-même, pas un rappel à l'ordre.
- [x] *(audit 24/11 : livré v1.109.0 : simuler puis valider par groupe, échéances de préavis.)* **Les jalons sortent dans le planning** du dossier, aux dates calculées : début et fin de
      chaque congé, et surtout la **date limite pour prévenir l'employeur**.

#### La règle du contenu s'applique, sans exception

- [x] *(audit 24/11 : livré v1.109.0 : regles.py daté (VERIFIE_LE) et contrôlé (verification.py).)* **Aucune durée écrite en dur dans le code d'un écran.** Les durées de congés changent — le
      congé de paternité a plus que doublé en 2021. Elles vivront dans un module **daté et
      sourcé**, sur le modèle de `services/fiscalite/millesime.py` : une constante `VERIFIE_LE`,
      affichée à l'écran, qui **vieillit visiblement** au-delà d'un an. Une durée juste l'an
      dernier et fausse cette année serait recopiée sans hésiter.
- [x] *(audit 24/11 : livré v1.109.0 : calcul en fonctions pures, aucune IA.)* **Et rien de tout ça ne sort de l'IA.** Un modèle local qui invente un nombre de jours est
      indétectable — même refus que pour le socle du contrat de travail.

#### Le piège de calcul, à traiter dès la conception

- [x] *(audit 24/11 : livré v1.109.0 : calculer(terme, naissance), recalcul à la naissance.)* **Le terme n'est pas la naissance.** Tout se calcule d'abord depuis la date prévue, mais
      les droits courent depuis l'**accouchement réel** : une naissance prématurée décale tout,
      et allonge même certains droits. Il faut donc **deux dates** — le terme (prévisionnel) et
      la naissance (fait) — et un **recalcul des jalons** le jour où la seconde est saisie. Un
      planning qui resterait sur le prévisionnel afficherait des dates fausses précisément au
      moment où l'on s'en sert.

#### Ce qu'on ne fera pas

- **Aucun calcul d'indemnités journalières**, ni de simulation de revenu pendant le congé :
  mêmes raisons que le refus du simulateur « brut → net » (cf. phase 4 du module emploi à
  domicile). Un montant faux qu'on croit est pire que pas de montant.
- **Aucune démarche en ligne, aucun dépôt de demande.** Matothèque prépare et rappelle ; les
  liens vers l'Assurance Maladie et service-public.fr s'ouvrent après confirmation, comme le
  reste.

#### Suite du 27/09 — congés pathologiques et frise — **✅ LIVRÉ en v1.112.0**

*Demandé le 27/09, capture à l'appui : « ajoute les congés pathologiques » et « une vue
timeline des congés des co-parents ».*

- [x] **Congé pathologique prénatal** (≤ 14 j, posé avant le prénatal, coupé par une naissance
      précoce) et **postnatal** (≤ 28 j, accolé au postnatal, repousse CSN et reprise). Sur
      prescription : « aucun » par défaut. Groupe **« pathologique »** validable à part.
- [x] **Frise des congés** des deux parents sur un même axe, avec la ligne « Ensemble » (jours
      de congé communs). Dérivée du plan, rien à enregistrer.
- [x] **Relever les durées pathologiques sur les sources officielles** — fait le 28/09 : 2
      semaines avant / 4 après confirmées mot pour mot (F2265, ameli). **L'indemnisation, elle,
      n'y figure pas** : l'affirmation de v1.112.0 a été retirée. `VERIFIE_LE` = 28/09/2026.
- [x] **Repère naissance/terme de la frise lisible en thème sombre** (v1.113.0).
- [x] **Vérification automatique des règles** (v1.113.0) — « Vérifier en ligne » : 16 phrases
      témoins construites depuis les constantes, cherchées sur 4 pages officielles. Sur
      confirmation, jamais planifiée ; constate sans corriger.
- [x] *(25/11, v1.225.1 : 23 phrases sur 5 pages — préavis 1 mois / 15 jours et régime transitoire du CSN sur ameli, fériés mobiles de l'année en cours sur F2405 ; `VERIFIE_LE` = 25/11/2026.)* **Étendre le contrôle aux règles encore non couvertes** : préavis du congé
      supplémentaire (15 jours / 1 mois), régime transitoire du 1ᵉʳ semestre 2026, jours
      fériés. Légifrance n'est pas contrôlée (pages peu stables pour une phrase témoin).

### Session 2026-09-13 — Fiche nounou : places, grille d'horaires, vacances scolaires — **note pour plus tard, PAS codé**

*Demandé le 13/09, capture à l'appui : la présentation « Disponibilités et horaires » d'une
fiche d'assistante maternelle en ligne (type monenfant.fr) — places disponibles, horaires par
jour de la semaine, travail pendant les vacances scolaires.*

Ce qui manque à la fiche aujourd'hui : v1.106.0 a posé **une date** (« disponible à partir du »)
et **un texte libre** (« jours et horaires proposés »). La capture montre qu'on peut faire
mieux que le texte libre sans le perdre.

- [x] *(v1.229.0, 25/11 : `place_dispo` oui | a_partir_du | non | NULL.)* **Les places, en trois états — pas deux.** « Place disponible » · « disponible à partir du
      [date] » (déjà là) · **« pas de place sur les prochains mois »**. Et un quatrième implicite,
      **non renseigné**, qui ne doit surtout pas se lire comme « pas de place » : une fiche
      remplie à moitié au premier appel écarterait sinon quelqu'un qu'on n'a pas encore
      interrogé. C'est la même règle que le journal mensuel — un vide n'est pas un zéro.
- [x] *(v1.229.0 : `horaires` JSONB, 4 plages/jour au plus, validée par `services/emploi_domicile/horaires.py`, jour vide hachuré, total h/semaine.)* **La grille d'horaires**, lundi → dimanche, **plusieurs plages par jour** (9 h–12 h puis
      14 h–18 h est courant — une seule plage par jour forcerait à mentir sur la pause). Stockée
      en JSONB sur l'intervenant (`horaires: {lundi: [{debut, fin}], …}`), comme les réponses
      d'entretien : lue et écrite en bloc, jamais cherchée. Jour sans plage = ne travaille pas,
      affiché **hachuré** comme sur la capture — le trou doit se voir.
- [x] *(v1.229.0.)* **Vacances scolaires** : oui · non · **non renseigné**. Pas un booléen, pour la même raison
      que les places : « je n'ai pas demandé » n'est pas « non ».
- [x] *(v1.229.0 : « Exceptions et précisions », sous la grille.)* **Le texte libre reste**, sous la grille : « sauf le mercredi pendant les vacances »,
      « souplesse le vendredi » n'entrent dans aucune case. La grille dit la règle, le texte les
      exceptions.

#### Là où la grille rapporte vraiment

- [~] *(v1.229.0 : place, heures/semaine et vacances ajoutées à la comparaison ; reste : grilles côte à côte jour par jour et besoins du foyer.)* **Comparer deux candidates jour par jour** : mettre les grilles côte à côte — et, si les
      besoins du foyer sont saisis, **montrer les jours non couverts**. Un mercredi hachuré chez
      l'une et pas chez l'autre départage plus sûrement qu'un tarif.
- [x] *(v1.230.0, 25/11 : `horaires.champs_contrat` — pré-remplissage à la création + bouton « Reprendre la grille de la fiche », refusé si signé ou sans grille.)* **Pré-remplir le contrat** : les heures par semaine se **déduisent** de la grille retenue,
      au lieu d'être recalculées de tête et recopiées. C'est le chiffre qui fonde la
      mensualisation — une erreur ici se propage au salaire de toute l'année. Le contrat reste
      corrigeable : la grille annoncée n'est pas forcément la grille négociée.

#### Ce qu'on ne fera pas

- **Pas d'import automatique depuis le site** où la fiche est publiée : ce serait une sortie
  Internet pour lire la page d'une tierce personne, contraire à la règle « 100 % local » — et
  fragile, une mise en page change sans prévenir. Saisie à la main, pendant ou après l'appel :
  la grille se remplit en une minute.

### Session 2026-11-25 — Mails, agenda unique, contacts, tâches, assistant vocal — **en cours (v1.231.0 → v1.271.0)** ; reste D2 (boîte commune), Mailjet

Plan : [docs/plan-mails-agenda-contacts-taches.md](docs/plan-mails-agenda-contacts-taches.md) — COMPLÈTE la
phase C (étapes 13-19) de `plan-integration-rangement-mails.md`. Ordre : D0 → D1 → 13 → 14 → 15+D2 → D3 →
D4 → D5 → D6 → D7 → D8 → D9 → 16 → 17 → 18 → 19.

- [x] *(25/11 : base commune = Synology Calendar + Contacts (Radicale en repli et pour les tests), route HTTPS, tâches DAV, jalons publiés ; reste la liste des boîtes et agendas.)* **D0 — Décisions de Thomas** : Radicale (CalDAV/CardDAV local) comme base commune agenda / tâches /
  contacts ; DAVx⁵ → Business Calendar ; exposition hors maison (route HTTPS ou VPN) ; agendas
  fournisseurs en lecture en v1 ; tâches VTODO + HA via CalDAV ; présence décidée par HA ; boîte commune ;
  IA locale (`mail_tri`, `mail_extraction`, `briefing`, refusés à GECO) ; liste fermée des catégories ;
  **réouverture** de la décision du 06/09 (abonnement au calendrier).
- [x] *(v1.231.0, 25/11 : `dav_comptes` par utilisateur, `services/dav/client.py` (découverte PROPFIND), Paramètres › Agendas et contacts + guide DAVx⁵ ; vérifié contre un Radicale jetable ; reste : brancher le vrai compte Synology.)* D1 — Socle DAV : connexion au CalDAV/CardDAV du Synology (réglages, test, collections), guide DAVx⁵.
- [x] *(v1.232.0, 25/11 : `mail_comptes`, préréglages (Gmail, Yahoo, iCloud, Orange, Free, SFR, La Poste, OVH, Gandi, Synology, IMAP ; Microsoft = OAuth à venir), « Tester et connecter » (imaplib/smtplib), Paramètres › Boîtes mail ; **Mailjet** (clés + test, offre gratuite).)* Étape 13 — Comptes mail (phase C).
- [x] *(v1.233.0, 25/11 : `services/mail/oauth_microsoft.py`, XOAUTH2 IMAP/SMTP, state signé, jeton chiffré par boîte, chaque utilisateur connecte la sienne ; reste à Thomas : déclarer l'application dans Entra.)* Étape 13 bis — **OAuth Microsoft** (365 / Exchange / Outlook.com).
- [ ] Mailjet — envoi d'une campagne (avec l'étape 16, rédaction).
- [x] *(v1.234.0, 25/11 : `services/mail/releve.py` — en-têtes de la boîte de réception, fenêtre N jours, incrémentale (UID/UIDVALIDITY), lecture seule, job `mail_releve` toutes les 5 min + « Relever maintenant », `mail_messages`.)* Étape 14 — Relève IMAP.
- [x] *(v1.238.0, 25/11 : `services/mail/lecture.py` — corps relu à l'ouverture, jamais stocké ; HTML nettoyé + CSP `default-src 'none'` + iframe sandbox ; Seen posé à l'ouverture seulement.)* Étape 15 — Lecture sécurisée.
- [~] *(v1.279.0 : Tâche / RDV depuis un mail faits, D5c / D6c.)* *(v1.238.0, 25/11 : menu Mails, liste unifiée + filtre boîte + recherche, tuiles de compteurs, statut à traiter / à répondre / traité PAR QUI, marquer la liste lue / traitée, boîte en erreur signalée ; reste : boîte commune ; puces de catégories faites avec M6 ; expéditeur ↔ contact fait en v1.280.0.)* D2 — Écran « Mes mails » unifié (compteurs, puces, traité par qui, Tâche / RDV depuis un mail).
- [x] D3 — Tri IA et règles (règles d'abord, liste fermée, corrections apprises).
      **Détaillé le 25/11/2026** avec l'étape 17 dans [docs/plan-mails-tri-pj.md](docs/plan-mails-tri-pj.md) :
      M1 relève enrichie (en-têtes de liste/spam, PJ par BODYSTRUCTURE, dossier Spam en lecture) ·
      M2 indésirables · M3 abonnements (« Se désinscrire » confirmé) · M4 catégorie + statut proposés ·
      M5 PJ rangées dans l'arborescence de référence (contrat des scans réutilisé) · M6 vue remplie ·
      M7 aide. **T-1 à T-5 retenues (« go » de Thomas, 25/11).** M1 fait le 25/11 (en-têtes de tri + vraies PJ) ;
      M1b fait le 26/11 (dossier Spam relevé en lecture, hors de la vue) ; M3 fait le 26/11 (abonnements reconnus sans IA, « Mes abonnements », désinscription confirmée) ; M2 fait le 26/11 (indésirables : règles d'abord, IA locale pour les douteux, listes blanche/noire, tuile « Indésirables ») ; M4 fait le 27/11 (tri : catégorie de la liste fermée et statut proposé, règles d'abord puis IA locale, corrections figées en exemples, tuile « Proposés ») ; M6 fait le 27/11 (tuile « Prioritaires », puces de catégories et filtre, lettres d'info masquables, nombre de PJ) ; M5 fait le 27/11 (PJ rangées : proposition de l'IA locale au contrat des scans, copie exacte liée, ClamAV, rangement au clic, tuile « PJ à ranger ») ; M7 fait le 27/11 (page d'aide docs/aide/mails-tri-pj.md à publier dans le wiki, lien « Comment ça marche ? ») — **plan mails-tri-pj terminé** ; suivant : fenêtre « Répondre » (étapes 16 et 18, R-1 à R-3 tranchées).
- [~] *(v1.244.0, 25/11 : menu Contacts — carnets CardDAV des comptes DAV, copie `contacts_cache`, synchro 15 min + « Synchroniser », création / modification / suppression écrites sur le serveur (ETag : jamais d'écrasement ; photo et champs Android gardés), doublons e-mail / téléphone proposés + fusion décidée, route « qui est cet expéditeur ? » ; vérifié contre un Radicale jetable ; expéditeur connu affiché dans Mes mails (v1.280.0) ; liens intervenants Nounou (et leur dossier) et derniers mails sur la fiche, « Dans vos contacts / Ajouter aux contacts » sur la fiche d'un intervenant (v1.283.0, calculés par e-mail / téléphone, rien de stocké) ; reste : sources Google / Microsoft — sortie Internet confirmée + comptes, attend Thomas.)* D4 — Contacts : base commune, sources, dédoublonnage, liens mails / nounou / dossiers.
- [x] *(v1.279.0, 03/12 : D5c — « Rendez-vous » dans le volet d'un mail : l'IA locale (usage rapport, ministral-3:14b) propose titre, date, heures, lieu, note ; la personne corrige et enregistre dans l'agenda Matothèque ; lien gardé (`mail_liens`, par UID) et note « Depuis le mail … » lisible sur le téléphone ; jour de semaine contradictoire signalé (vérifié en code). Vérifié sur pile jetable avec le vrai Ollama, GreenMail et Radicale.)* *(v1.252.0, 27/11 : participants ↔ contacts — organisateur / invités lus à la synchro et reliés aux contacts par e-mail (« Créer le contact » pré-rempli pour un inconnu), RDV d'un contact dans sa fiche ; vérifié contre un Radicale jetable (CalDAV + CardDAV). Reste D5c RDV depuis un mail (IA, avec la session mails).)* *(v1.251.0, 27/11 : modification d'un RDV de l'agenda Matothèque (champs du formulaire seulement, rappels / participants du téléphone gardés, ETag → refus si modifié ailleurs), vérifiée contre un Radicale jetable ; jalons publiés protégés de la suppression depuis l'agenda. Reste D5c RDV depuis un mail (IA, avec la session mails), participants ↔ contacts.)* *(v1.249.0, 26/11 : D5b — jalons à date précise des dossiers COCHÉS publiés dans l'agenda Matothèque (Synology → téléphone), réécrits / retirés à chaque synchro, vérifié contre un Radicale jetable ; anniversaires des contacts dans la vue (calculés, non publiés). Reste D5c RDV depuis un mail (IA, avec la session mails), participants ↔ contacts, modification d'un RDV.)* *(v1.247.0, 26/11 : D5a — menu Agenda (mois / semaine, couleurs, filtre), sources CalDAV (Synology) + abonnements iCal (Gmail, sortie Internet confirmée, adresse chiffrée), répétitions dépliées (dateutil), agenda Matothèque en écriture (RDV créés / supprimés sur le Synology), synchro 15 min / intervalle ; vérifié contre un Radicale jetable ; reste D5b jalons + anniversaires, D5c RDV depuis un mail (IA), modification d'un RDV.)* D5 — Agenda unique : sources en lecture, agenda Matothèque, RDV depuis un mail, jalons publiés.
- [x] D6 — Tâches : VTODO, écran, tâche depuis un mail, reprise de la liste de courses HA. **D6a fait (v1.255.0)** : listes VTODO du Synology, écran Tâches (ajout, coche, modification, suppression écrits sur le serveur), rappels quotidiens dans la cloche. **D6b fait (v1.256.0)** : reprise unique d'une liste HA (lecture seule, sans doublon) + guide de branchement CalDAV de HA. **D6c fait (v1.279.0)** : « Tâche » dans le volet d'un mail — titre à l'infinitif, échéance, priorité et note proposés par l'IA locale, lien vers le mail gardé.
- [x] D7 — Home Assistant : rappels vocaux seulement si `person = home`, blueprint, « Tester ». **Fait (v1.258.0)** : Agenda › Rappels vocaux (réglages par personne, annonce d'essai, automatisation générée à coller — plutôt qu'un blueprint à importer : une seule étape côté HA). Acceptation « annoncé à la maison / pas annoncé absent » = côté HA, à constater par Thomas.
- [x] D8 — Briefing « tasse de café » (IA locale, 6 h + à la demande, lu par HA). **Fait (v1.259.0)** : ☕ dans l'en-tête, éléments cités sous le texte, liste sans IA si l'IA est absente ou invente une heure ; HA lit le texte par un jeton personnel (premier mouvement du matin ou heure fixe, seulement à la maison). Écoute réelle côté HA à constater par Thomas.
  - [x] *(v1.267.0, 29/11/2026, demande de la session HA)* Personne de chaque élément : jalons du foyer = « personne non précisée », jamais tutoyés (réponse IA refusée sinon) ; météo inventée refusée ; `elements` [{concerne, personne, date, source}] dans `/briefing/voix`.
  - [x] **Personne d'un jalon** *(v1.268.0, 29/11/2026)* : champ « Concerne » sur chaque jalon (vide = tout le foyer) ; le briefing dit « Pour Mlb : … » et refuse un tutoiement pour l'élément d'une autre personne. Le titulaire est reconnu par le nom de son COMPTE (`tclement`), pas par son prénom.
  - [x] **Briefing du foyer** *(v1.284.0, 04/12/2026, demande de la session HA : compte HA « famille »)* : `GET /api/briefing/foyer`, avec le jeton personnel de n'importe quel membre → SEULEMENT les échéances des dossiers des 7 jours (« Pour la famille : … », « Pour Mlb : … »), sans IA ni tutoiement, jamais d'agenda/tâche/mail. L'agenda « famille », HA le lit lui-même.
  - [~] **Événement « famille » sur tous les agendas** *(idée de Thomas, 04/12/2026 — ex. « sortie ciné »)* — **décidé : un agenda PARTAGÉ « Famille » dans Synology Calendar** (pas d'étiquette recopiée : les copies divergeraient). Thomas le crée et le partage (Mlb + compte de HA, lecture/écriture) ; chacun l'ajoute dans Matothèque › Agenda depuis son compte DAV (écriture cochée) ; HA remplace son calendrier LOCAL « Famille » (vide) par l'intégration CalDAV. Rien à coder a priori (doublons perso/partagé déjà fusionnés dans le briefing) — reste à constater que la découverte DAV de Mlb voit l'agenda partagé.
  - [ ] **Compte de Mlb** (briefing séparé) : Thomas ajoute son compte NAS au groupe DSM `matotheque-utilisateurs` ; Mlb se connecte une fois par le SSO (`https://ged.tclement.fr`), puis ☕ › créer son jeton pour HA.
- [x] *(v1.278.0, 03/12 : le ✉ existant porte une pastille ROUGE des mails prioritaires non traités (catégorie « Prioritaire », statut affiché ≠ traité, vue principale) et ouvre Mes mails filtré ; sans prioritaire, pastille bleue des non-lus comme avant. Compteurs servis AVEC la cloche (`/notifications`, clé `mails`) : le ✉ n'interroge plus rien seul ; Mes mails relit l'en-tête après chaque changement. Vérifié sur pile jetable. Boîtes partagées : quand la boîte commune de D2 existera.)* D9 — Icône boîte aux lettres dans l'en-tête (prioritaires non traités).

### Session 2026-11-25 — Créer : tuile « Courrier / mail » — **✅ LIVRÉ en v1.227.0**

*Demandé le 25/11 (capture : un courrier tenté dans « Rapport rédigé », bouton bloqué sur
« Sélectionnez des documents », IA GECO active alors que la demande contenait une donnée de santé).*

- [x] Tuile « Courrier / mail » : genre, destinataire, objet, ton, demande ; documents facultatifs ;
  job `rapport` existant (`mode=courrier`, consignes `courrier.systeme` / `courrier.consigne` au
  registre, `services/courrier.py`) ; pas de bloc « Sources » au bas d'une lettre.
- [x] « Auto » reste en IA LOCALE même en mode GECO (`routers/generate._resoudre_courrier`).
- [x] Expéditeur depuis « Vos coordonnées » — dont l'enregistrement était CASSÉ (clés `profil_*`
  absentes de `runtime_config._DEFAULTS`, ignorées par `set_many`) : corrigé.
- [x] Mail : « Messagerie » ouvre un `mailto:` prérempli (objet sorti de la ligne « Objet : »).
- [ ] Plus tard, avec l'épic Mails étape 16 : envoi SMTP depuis Matothèque (cadrage ci-dessous).
- [ ] À voir à l'usage : modèles de courriers enregistrés (prompts pré-enregistrés le permettent déjà).

### Session 2026-09-13 — Envoyer des mails depuis Matothèque — **note pour plus tard, PAS codé** → *absorbé par l'épic Mails, étape 16 (10/11/2026)*

*Demandé le 13/09 : « voir si compatible de mettre en place l'envoi par mail, peut-être via
l'AIGUILLEUR ? » + une section de paramétrage « Paramètres → SNMP - MAIL ».*

**Nommage à corriger avant de coder** : c'est **SMTP** (le protocole d'envoi de mail), pas
SNMP (supervision réseau). La section s'appellera **« Paramètres → Mail (SMTP) »** — un libellé
faux se recopie ensuite dans les réglages, la doc et les messages d'erreur.

#### Via l'AIGUILLEUR ? → **Non, et pas pour une raison de goût**

L'AIGUILLEUR est la passerelle **IA** locale partagée (Ollama/Voxtral), conçue **structurellement
sans route Internet** : c'est la garantie « 100 % local » qu'il porte pour tous les projets
(Matothèque, FOULEE, JARVIS). Lui faire relayer du mail lui donnerait sa première sortie
Internet — et casserait cette garantie **pour tous ses clients à la fois**, pas seulement pour
Matothèque. La conception de l'AIGUILLEUR prévoit d'ailleurs que l'IA cloud, le jour où elle
existera, passera par **une passerelle séparée**. Le mail relève de la même logique.

Et il n'y a rien à gagner : SMTP est un protocole simple, que Python sait parler sans
dépendance (`smtplib`, ou `aiosmtplib` en async). Un relais intermédiaire n'ajouterait qu'un
point de panne.

**Piste retenue** : Matothèque parle **SMTP directement** à un serveur d'envoi — celui de la
messagerie de l'utilisateur, ou un relais du réseau local s'il en existe un (à vérifier : un
Postfix/relais sur le Proxmox changerait l'équation, le mot de passe du compte ne quittant alors
plus le LAN).

#### ⚠️ Le vrai sujet : le mail est la première fonctionnalité dont le BUT est de sortir des données

Toutes les sorties Internet existantes suivent la règle « **zéro fuite** » : elles n'envoient
que le strict nécessaire (un nom de modèle public), **jamais** de contenu de document. Un mail,
par définition, **transporte du contenu** — un contrat, un récapitulatif fiscal, une annexe. On
ne peut pas l'aligner sur cette règle en l'état : il faut **décider** ce qui a le droit de
partir, plutôt que de le découvrir à l'usage.

À trancher avant la première ligne de code :

- [ ] **Quoi** peut être envoyé ? Proposition : uniquement ce que l'utilisateur **joint lui-même,
      pièce par pièce**, depuis un écran — jamais d'envoi automatique, jamais de document choisi
      par l'application.
- [ ] **À qui** ? Un carnet d'adresses fermé (les contacts déjà présents : intervenants, etc.)
      ou saisie libre ? Une faute de frappe dans une adresse envoie un contrat avec un n° de
      sécurité sociale à un inconnu, et un mail ne se rappelle pas.
- [ ] **Les données chiffrées** (n° de sécu, IBAN) : exclues d'office de tout envoi ? Elles sont
      chiffrées au repos précisément pour ne pas circuler.
- [ ] **Confirmation** : chaque envoi passe par une modale qui montre **destinataire, objet et
      pièces jointes**, au même titre que les autres sorties Internet — et l'envoi s'inscrit dans
      le journal d'audit (qui, quand, à qui, quelles pièces — **pas** le contenu).

#### Ce que devra contenir « Paramètres → Mail (SMTP) »

- [ ] Serveur, port, chiffrement (**STARTTLS** sur 587 ou **TLS implicite** sur 465 — et refuser
      le clair : un mot de passe SMTP en clair sur le réseau, c'est le compte de messagerie offert).
- [ ] Identifiant, **mot de passe chiffré en base** (Fernet, comme les secrets des sources SMB) —
      jamais renvoyé à l'écran, jamais en log.
- [ ] Adresse d'expédition et nom affiché.
- [ ] Bouton **« Envoyer un mail de test »** à sa propre adresse — sous confirmation, comme toute
      sortie Internet. Sans lui, la configuration se découvre fausse le jour où l'on en a besoin.
- [ ] Rattachement à la carte **« Demandes Mise à jour internet »**, qui centralise toutes les
      actions réseau : le mail doit y figurer comme les autres, pas vivre à part.

#### Notes

- Mot de passe : les fournisseurs grand public (Gmail, Outlook) exigent désormais un **mot de
  passe d'application** ou OAuth, pas le mot de passe du compte. À documenter dans l'écran, sinon
  le test échoue avec une erreur d'authentification qui ne dit pas pourquoi.
- Utilisateurs potentiels déjà identifiés dans l'appli : envoi d'un **contrat ou d'une annexe** à
  l'intervenant, du **récapitulatif fiscal** à soi-même, d'un **rappel** d'échéance.

### Session 2026-09-11 — Scanner directement dans la GED (Canon G3570 + Brother ADS-1200) — **phases 0→2 codées, à brancher sur le matériel**

📄 **Plan détaillé : [docs/plan-scan-vers-ged.md](docs/plan-scan-vers-ged.md)** · demandé le 11/09/2026.

Question : *« scanner et déposer les scans directement dans le bon répertoire, avec les bons
tags et déjà indexés »*. **Faisable, 100 % local.** Le pipeline (OCR Tesseract → tags IA →
embeddings) fait déjà les trois quarts du travail ; il manque la notion de **profil de scan**
(où ranger, quels tags, quel nom) et une **boîte à scans**. Le matériel impose deux mécaniques :
le **Canon est en réseau** (protocole eSCL, pilotable par le backend sans pilote) ; le **Brother
ADS-1200 est USB seulement** et passe par le PC (bouton Start → dossier surveillé, ou partage
eSCL par NAPS2).

- [x] **Phase 0 — dossier `Scans/` surveillé** *(guide écrit le 11/09 : [docs/setup-scanners.md](docs/setup-scanners.md))* :
      source SMB synchronisée + profils iPrint&Scan / IJ Scan Utility → indexé, OCR, tags IA.
      **Reste à faire côté NAS/PC** : créer `Scans/`, régler iPrint&Scan, saisir la boîte dans Paramètres.
- [x] **Phase 1 — Boîte à scans + profils** *(codée le 11/09)* : tables `scanners` / `scan_profils` / `scans`,
      page **Scans** (boîte), section Paramètres « Scanners & profils », rangement par profil (local ↔ SMB,
      journal `reorg_moves`, tags fusionnés sans écraser ceux de l'IA), proposition de profil déterministe
      par mots-clés (mode `ia_confirme`). 32 tests dédiés.
- [x] **Phase 2 — Canon G3570 piloté en eSCL** *(codée le 11/09)* : `services/escl_client.py` (capacités,
      statut, ScanJobs/NextDocument, transport injectable → testé contre un faux scanner), jobs `scan_capture` /
      `scan_finaliser` / `scan_ranger`, modale « Scanner » (vitre : Ajouter une page / Terminer ; chargeur :
      d'un coup). **À VÉRIFIER avec l'appareil** : `curl http://<ip>/eSCL/ScannerCapabilities`, puis
      Paramètres → Scanners → Tester.
- [~] *(audit 24/11 : code prêt (client eSCL, boîte à scans, v1.103.0) ; reste : iPrint&Scan + NAPS2 sur le PC hôte, puis « Tester » (Thomas).)* **Phase 3 — Brother ADS-1200** : **3B** bouton physique → boîte = couvert par la phase 1 (config
      iPrint&Scan à faire) ; **3A** NAPS2 « partage de scanner » = même client eSCL, zéro code backend
      (à installer sur le PC hôte, puis Tester).
- [ ] **Plus tard — Brother branché sur le Proxmox** *(documenté le 11/09, pas planifié)* :
      serveur USB/IP près du scanner (Pi + usbipd, VirtualHere ou Silex ; **pas** un serveur
      d'impression type PM1115U2) → LXC x86 dédié (pilote Brother, x86 seulement) → AirSane →
      eSCL → même client que la phase 2. Plus de PC allumé.
- [~] **Phase 4 — Confort** *(25/11 : nommage IA fait (phase 5) ; doublon de re-scan fait en v1.240.0)* : reste séparation de liasse,
      contrôle croisé OCR+vision.
- [~] *(25/11 : 5.1, 5.1b et 5.2 codées — contrat, par utilisateur, nom par l'IA, proposition locale automatique (arrivée + ouverture de la boîte), seuil réglable côté serveur ; 5.3 second avis GECO (admin, avertissement + consentement journalisé) ; 5.4 écran /scans + seuil dans Paramètres + profils « à moi » ; v1.236.0 EN PROD ; 5.5 apprendre des corrections + « Créer ce profil », 5.6 guide setup-scanners.md ; aide rédigée (docs/aide/scans-proposition-ia.md) + lien dans Scans ; page publiée dans Matothèque › Utilisation le 03/12/2026, page 291)* **Phase 5 — Proposition de rangement par l'IA** *(demandée le 25/11/2026, plan §6 phase 5)* :
      reconnaissance du scan (type, émetteur, date, objet) → profil + sous-dossier (liste fermée) +
      nom + tags + confiance ; IA **locale** automatique, **GECO** en second avis sur clic
      (administrateur ; scan sensible = consentement explicite) ; modèles inchangés (`classement_plan`), consigne
      `scan.rangement` au registre ; rien ne bouge sans clic. Étapes 5.1 → 5.6.
      **Tranché le 25/11** : seuil 0,8 réglable ; GECO sur scan sensible = avertissement + consentement ;
      chaque scan, validé par l'utilisateur ; l'IA nomme le fichier ; dossier selon l'utilisateur connecté
      (profils à moi / partagés, `{utilisateur}` dans la destination, scan anonyme attribué au 1er qui l'ouvre).
- [x] ❌ **Tranché** : pas de scan « depuis le navigateur » (aucune API), pas de pilote Brother
      dans le conteneur, pas d'app cloud constructeur, pas de rangement sans confirmation.

### Session 2026-09-09 — Dossiers : onglet « Nounou » (mode de garde) — **✅ LIVRÉ (v1.92.0 → v1.105.0)**

📄 **Plan détaillé : [docs/plan-nounou.md](docs/plan-nounou.md)** · branche `Nounou` · demandé le 09/09/2026.

Le dossier « Devenir parent » sait **lire** (Ressources) et **se situer dans le temps**
(Planning). Le mode de garde demande un troisième geste qu'aucun des deux ne rend :
**produire un document opposable**. Un contrat d'assistante maternelle n'est ni une
ressource ni une case à cocher — il se calcule (la mensualisation est une formule), s'édite,
s'exporte et se signe. C'est le moment où un parent devient **particulier employeur**.

- [x] **Phase 1 — Savoir** *(codée le 09/09, branche `feat/emploi-domicile-fiches`)* : onglet
      **« Nounou »** à côté de Planning ; fiches **« Quel guichet ? »** (en premier — c'est
      l'erreur qui coûte), **« Qui doit quoi »** (cinq vis-à-vis employeur / salarié : avant,
      quotidien, paie, absences, fin) et **« Comparer les modes de garde »** ; **checklist
      d'entretien** de 9 groupes, chaque question portant **son pourquoi**. Contenu dans
      `services/emploi_domicile/` (patron `jalon_seed`), servi par
      `GET /api/emploi-domicile/fiches?profil=…`. Lecture seule.
  - [x] **La capacité déclarée sur le dossier est en place** : colonne `dossiers_thematiques.modules`
        (JSONB, migration à chaud) — `{"emploi-domicile": {"profil": "assmat"}}`. **Aucun test sur
        le slug.** Déclarable sur n'importe quel dossier via `PATCH /dossiers/{ref}`, et le seed
        l'applique **aussi à un dossier déjà installé** — sans quoi la fonctionnalité aurait été
        livrée invisible pour qui a déjà « Devenir parent ». Une capacité réglée à la main n'est
        jamais écrasée par une réinstallation.
  - [x] **Le rendu est générique** : le backend envoie des blocs typés (`texte`, `vis_a_vis`,
        `tableau`, `points`), le front les rend sans connaître leur sujet. Ajouter une fiche ne
        touche aucune ligne d'écran.
  - [x] **Aucun montant dans le contenu, et un test le vérifie** : les barèmes changent chaque
        année ; les fiches décrivent les MÉCANISMES et renvoient au barème officiel. Une fiche
        qui annoncerait « indemnité d'entretien : X € » serait fausse en janvier sans que rien
        ne le signale. `verifie_le` affiché, et la pastille vieillit au-delà d'un an.
  - [x] **La checklist n'a PAS de cases à cocher** : elle s'imprime et se remplit au stylo. Des
        cases qui oublient tout au changement de page seraient pires que rien — la saisie par
        candidate arrive en phase 2, avec sa table.
  - [x] ⚠️ **Étape applicative — FAITE le 09/09, autrement que prévu.** Le plan disait de
        réinstaller le pré-rempli ; on ne l'a **pas** fait, parce que le seed rajoute les
        ressources manquantes et aurait pu **ramener des ressources supprimées** d'un dossier
        curé à 95 entrées. La capacité a été posée par un `PATCH` ciblé sur `modules` — vérifié
        après coup : capacité en place, 95 ressources intactes. *(Un dossier créé après la mise
        à jour l'a d'emblée.)*
- [x] **Phase 2 — Visites et entretiens** *(codée le 09/09, branche `feat/emploi-domicile-visites`)* :
      section **« Visites et entretiens »** dans l'onglet Nounou — liste des personnes suivies
      (statut, prochain RDV, **agrément expiré** en rouge), création par le **nom seul**, fiche
      éditable en place, historique des entretiens, et la **checklist remplie** avec avis
      *ça va / à revoir / non* + texte libre.
  - [x] ⚠️ **Correction du plan : la checklist appartient à l'ENTRETIEN, pas à la personne.**
        Le plan initial mettait les réponses sur la candidate ; c'est faux, et ça se voit dès le
        **deuxième rendez-vous** — on revient chez la même assmat, certaines réponses ont changé,
        et les écraser ferait disparaître l'information la plus utile : **ce qui a bougé**.
        Modèle retenu : `emploi_domicile_intervenants` → N `emploi_domicile_entretiens`, chacun
        avec son RDV, son statut, **ses** réponses et son impression. *(Demandé par l'utilisateur,
        qui avait raison.)*
  - [x] **Un second entretien peut REPRENDRE les réponses du précédent** (`reprendre_de`) : on ne
        repose pas quarante questions, on met à jour ce qui a changé. L'entretien d'origine n'est
        jamais modifié, donc l'écart reste lisible — et l'écran marque « a changé » sur les avis
        qui ont bougé.
  - [x] **Clés stables sur les questions de la checklist** : ce sont elles qui indexent les
        réponses. Une clé dérivée du texte se perdrait à la première reformulation, une clé
        dérivée du rang se décalerait à la première insertion — les deux effaceraient
        silencieusement des réponses. Un test vérifie qu'elles existent et sont uniques.
  - [x] **Une réponse part seule, au fil de la saisie** — pas de bouton « Enregistrer » : l'écran
        se remplit debout, pendant la visite, au bout d'un VPN sur données mobiles. Le texte libre
        part au `blur` (une requête par caractère ne tiendrait pas).
  - [x] **L'impression générale (1-5) est séparée de la grille** : une checklist parfaitement
        remplie ne fait pas une bonne rencontre.
  - [x] **Suppression explicite des entretiens** avec la fiche : la cascade dépend des clés
        étrangères, désactivées sous SQLite — le comportement aurait différé entre les tests et la
        production. Trouvé par un test.
  - [x] **Poser le RDV dans le planning du dossier** *(v1.105.0)* — jalon `garde` + créneau,
        donc l'export `.ics` existant le suit. Le geste est **idempotent** : `jalon_id` garde
        le lien, rappuyer **déplace** le rendez-vous au lieu d'en semer un second. Un planning
        qui accumule trois fois la même visite parce qu'on a cliqué trois fois est un planning
        qu'on cesse de regarder. Le suivi du jalon (fait, note perso) n'est jamais réécrit :
        un reposage ne doit pas décocher un rendez-vous déjà honoré.
  - [x] **Comparer deux personnes côte à côte** *(v1.105.0)* : une colonne par candidate.
        **Aucun classement** — ce qui décide (le courant qui passe, le lieu, le trajet un
        matin de pluie) n'entre dans aucune grille, et un ordre produit par l'application
        serait suivi parce qu'il a l'air objectif. L'écran met en regard et **signale ce qui
        diffère** : c'est le seul travail qu'une machine fait mieux qu'une relecture.
        Trois natures d'écart, et une seule qui ne parle pas des personnes : la **lacune**
        (question posée à une seule des deux) est un trou dans l'entretien, pas un désaccord.
        Les confondre ferait écarter quelqu'un à qui on a simplement oublié de demander.
- [x] **Phase 3 — Contracter** *(codée le 09/09, branche `feat/emploi-domicile-contrat`)* :
      onglet **Contrat** dans la fiche d'un intervenant — formulaire **qui calcule**, contrat
      **éditable**, export **PDF et DOCX**.
  - [x] **Le formulaire calcule, il ne fait pas saisir.** Le salaire est *mensualisé* (lissé sur
        douze mois) : demander le montant mensuel reviendrait à faire faire le calcul par
        l'utilisateur, là où les contrats se trompent le plus. Chaque montant sort **avec sa
        formule en toutes lettres**, vérifiable sans faire confiance.
  - [x] **Les deux régimes ne sont jamais devinés** : année complète (52 semaines, congés
        compris) vs incomplète (semaines réelles, congés **en plus**). Un test montre l'écart —
        mêmes entrées, **140 € par mois** de différence.
  - [x] **Les heures au-delà de 45 h entrent dans le lissé à leur taux majoré**, sinon le salaire
        est sous-évalué toute l'année sans que rien ne le signale.
  - [x] **Les indemnités ne sont PAS mensualisées** : dues par jour d'accueil réel, elles sortent
        en *estimation* et le disent. Les confondre promettrait un montant fixe là où il varie.
  - [x] **Le barème (SMIC, minimum garanti) est saisi et DATÉ par l'utilisateur** dans les
        Paramètres — rien n'est livré en dur : ces montants changent chaque année et un chiffre
        périmé aurait l'air juste. Sans barème, les calculs fonctionnent et **seuls les
        contrôles sont désactivés** — l'écran rend alors une alerte disant que le contrôle
        **n'a pas eu lieu**, plutôt que de se taire.
  - [x] **Contrôles de plancher** : salaire horaire (SMIC × 0,281, art. D. 423-9 CASF — un
        RATIO légal, pas un prix, donc écrit en dur avec sa source), plafond journalier, minimum
        d'entretien. Les manquements bloquants se distinguent des avertissements.
  - [x] **Le texte généré est un brouillon, pas un verdict** : relu et corrigé à l'écran, et
        **régénérer refuse d'écraser** une version amendée sans confirmation. Le moment où l'on
        régénère sans y penser est celui qui suit un ajustement de chiffre. Un contrat **signé**
        est protégé de la régénération.
  - [x] **Champs manquants rendus `[À COMPLÉTER]`**, jamais devinés ni omis : un trou visible se
        remplit, un trou invisible se signe.
  - [x] **Export PDF/DOCX par les briques existantes** (Markdown → `/api/export/*`) : aucun
        gabarit à maintenir, aucune dépendance nouvelle. Le contrat est **pré-rempli depuis la
        fiche** (agrément, adresse) — retaper ce que l'application sait déjà est le meilleur
        moyen d'y glisser une coquille.
  - [x] **Tests** : 23 dédiés, dont toute l'arithmétique. Suite backend **589 au vert**.
  - [x] **Dépôt du contrat en GED** *(v1.105.0)* : c'est le **texte relu** qui est déposé,
        jamais une régénération — déposer autre chose que ce qui a été signé serait pire que
        ne rien déposer. Idempotent par `document_id` **et** par chemin, au cas où ce lien
        aurait été perdu : deux versions d'un contrat dans une GED, on ne sait plus laquelle
        fait foi.
  - [x] **Annexes** *(v1.105.0)* : autorisations, **personnes autorisées à venir chercher
        l'enfant**, fiche de renseignements. Ce sont des **documents séparés**, pas des
        articles : une autorisation se retire du jour au lendemain, une clause se renégocie,
        et les mêler rendrait chaque changement d'habitude solennel — donc jamais fait.
        Rendues à la volée, jamais stockées : elles reprennent ce que le contrat sait déjà.
        *(« Engagement réciproque » remplacé par la liste des personnes autorisées : c'est
        celle dont l'absence a une conséquence immédiate et irréversible.)*
- [x] **Phase 4 — Déclarer et suivre** *(v1.105.0)*. **Écart assumé** : pas de simulateur
      « brut → net → cotisations ». Ces taux changent chaque année et dépendent de la
      situation ; un simulateur faux produit un chiffre **qu'on croit**, et sur lequel on
      engage un budget — c'est le même refus que celui tenu sur les bulletins de salaire, et
      il ne peut pas s'appliquer là sans s'appliquer ici.
      Livré à la place : le **reste à charge**, arithmétique sur des montants que
      l'utilisateur a sous les yeux (salaire et indemnités depuis son contrat, CMG depuis sa
      notification CAF, avance immédiate et cotisations depuis son relevé). Chaque poste dit
      **d'où vient son chiffre**, et un poste non saisi n'est pas un poste à zéro : le total
      se dit incomplet en nommant ce qui manque **et le sens de l'erreur**.
      Les **jalons `garde`** sont posés : déclaration mensuelle (le seul oubli qui coûte
      directement de l'argent), régularisation annuelle, renouvellement d'agrément deux mois
      avant l'échéance. Trois mois d'avance seulement — un planning rempli sur cinq ans cesse
      d'être lu.
- [x] **Phase 5 — Profil `aide_domicile` (CESU)** *(v1.105.0)*. **Le test de l'architecture
      est passé** : zéro ligne de routeur, zéro migration, zéro modèle. Une fiche, un seed, un
      drapeau `documente` — exactement ce que le plan annonçait comme condition de réussite.
      La fiche traite la question qui précède toutes les autres : **emploi direct, mandataire
      ou prestataire ?** Les trois se disent « aide à domicile » et ne donnent ni le même
      employeur, ni les mêmes obligations, ni le même recours. Le prestataire coûte plus cher
      **parce qu'il porte le risque** — l'absence, le remplacement, le conflit.
      Le **filtrage par profil** a été ajouté au passage (il n'existait pas), **inclusif par
      défaut** : une fiche sans `profils` vaut partout. L'inverse serait piégeux — une fiche
      ajoutée sans y penser disparaîtrait de tous les profils sans que rien ne le signale.
      Dossier hôte **« Employer chez soi »** livré, volontairement maigre en ressources : il
      porte une capacité, il n'est pas une bibliothèque.

**La règle qui tient tout le contenu** : *tout chiffre affiché porte sa date et sa source, ou
n'est pas affiché.* Les barèmes vivent dans **une seule constante datée** (`verifie_le` + lien
officiel par ligne), l'écran affiche « Barème vérifié le … » et **vieillit visiblement** au-delà
de 12 mois (comme l'agenda affiche déjà l'âge de ses données, v1.74.1), le contrat exporté
imprime cette date. Un contrat bâti sur un chiffre périmé est pire qu'un contrat vide : il a
l'air juste. ⚠️ Cela **rend enfin mesurable** le point resté ouvert plus bas — *« vérifier le
contenu réglementaire à chaque rentrée »*.

**Le piège nommé d'emblée** *(la question posée l'était déjà à moitié)* : une **assistante
maternelle agréée** garde l'enfant **chez elle** → **Pajemploi** (URSSAF), **pas le CESU**, qui
couvre l'emploi **à domicile**. Se tromper de guichet fait perdre le **CMG**. La fiche énonce ce
contraste **en premier**, et tranche selon **le lieu de garde et l'âge**, pas selon le mot « nounou ».

**Mais le CESU n'est pas qu'un piège — c'est le bon guichet d'un autre besoin** *(retour du
09/09)* : aide ménagère, ménage, jardinage, soutien scolaire, aide à l'autonomie. Le fait qui
décide de l'architecture : **même convention collective** (deux socles — salariés du particulier
employeur / assistants maternels), donc **même contrat, mêmes obligations** ; ne changent que le
**guichet**, le **barème**, l'**aide** et quelques clauses. Écrire deux modules dupliquerait 70 %
du travail et condamnerait l'un des deux à vieillir seul. D'où **trois décisions** :

- [x] **Le module se nomme `emploi-domicile`, pas `nounou`** — « Nounou » n'est que le **libellé
      du profil** affiché dans « Devenir parent ». Renommer une table, une route et un composant
      plus tard coûte bien plus qu'un bon nom tout de suite.
- [x] **Le `profil` est une donnée, pas un écran** : `assmat` (chez elle → Pajemploi/CMG) ·
      `garde_domicile` (chez vous, < 6 ans → Pajemploi/CMG) · `aide_domicile` (chez vous → CESU /
      crédit d'impôt SAP) · `autre_sap`. Cette table pilote guichet, barème, gabarit de contrat et
      clauses optionnelles. Ajouter un profil = ajouter une ligne.
- [x] **La fiche « Quel guichet ? » est générique dès la phase 1** — c'est le meilleur endroit et
      il ne coûte rien : la question se pose **dans les deux sens** (un foyer qui prend une nounou
      prend souvent aussi une aide ménagère) et au moment exact où on lit la fiche.

**À ne pas oublier pour `aide_domicile`** : **emploi direct / mandataire / prestataire** est *la*
décision qui précède tout (on n'est particulier employeur qu'en direct ou mandataire — beaucoup
croient employer alors qu'ils sont clients d'une société, ou l'inverse) · crédit d'impôt SAP 50 %
avec **avance immédiate** · **CESU déclaratif ≠ CESU préfinancé** (deux choses sous un sigle) ·
APA/PCH/caisse de retraite quand il s'agit d'autonomie · cumul d'employeurs à anticiper au contrat.

**Refus inscrits au plan** (pour ne pas les redécouvrir) : aucun appel à Pajemploi/CAF (les liens
sortent par `netConfirm`, comme partout) · aucune signature électronique · **aucun socle
réglementaire généré par l'IA** — un LLM local qui invente un préavis est indétectable ; l'IA
n'aide qu'à rédiger une clause particulière ou résumer une fiche · pas de paie (les bulletins
sont émis par Pajemploi, les refaire serait faux).

- [x] **Où vit l'onglet — TRANCHÉ le 09/09 : capacité déclarée sur le dossier.**
      `dossiers_thematiques.modules` (`['planning', 'emploi-domicile']`) + le profil retenu ; une
      colonne, une migration. Écartés : le `if slug === 'devenir-parent'` (il faudrait y revenir
      dès le **deuxième** dossier concerné — et la phase 5 *est* ce deuxième dossier, la dette
      serait donc contractée en sachant déjà quand on la paierait) et le sous-dossier « Mode de
      garde » (cohérent avec la hiérarchie, mais incapable de produire un contrat). Même raison
      qui a fait du planning un mécanisme générique plutôt qu'un écran « Devenir parent ».

### Session 2026-09-10 — Fiche de paie : ❌ **PAS de logiciel de paie, et pas de bulletin fait maison**

Demandé : *« une aide de saisie de fiche de paie, ou me conseiller un logiciel open source »*.
La réponse honnête est qu'**il ne faut ni l'un ni l'autre** — et ça évite un chantier entier.

**Le bulletin de salaire n'est pas à votre charge.** En particulier employeur :

- assistante maternelle agréée → **Pajemploi** édite le bulletin après la déclaration mensuelle ;
- aide à domicile → le **CESU** édite l'attestation d'emploi qui en tient lieu.

Dans les deux cas, le document est produit par l'URSSAF, à partir de ce que vous déclarez, et
c'est **lui qui fait foi**. Un bulletin fabriqué à côté serait au mieux inutile, au pire
divergent du document officiel — avec un salarié qui aurait deux versions de sa paie.

Un logiciel de paie généraliste (Odoo & consorts) ne connaît de toute façon **pas** la
convention des particuliers employeurs : mensualisation, indemnité d'entretien, année
incomplète. L'y forcer coûterait plus cher que la saisie qu'il prétend éviter.

**Ce qui manque vraiment, en revanche : de quoi REMPLIR la déclaration mensuelle.**

- [x] **Journal mensuel d'un contrat** — heures réellement faites, jours d'accueil, absences,
      repas, kilomètres. C'est exactement ce que Pajemploi demande chaque mois, et c'est ce
      qu'on cherche dans un carnet ou dans sa mémoire au moment de déclarer. *(v1.101.0 —
      grille de douze mois sous la rémunération du contrat.)*
- [x] **Le total annuel tombe alors tout seul** — et c'est la réponse à la question laissée
      ouverte plus haut : la déclaration fiscale veut le **réalisé**, pas le prévisionnel du
      contrat. Un journal mensuel donne les deux, sans inventer un chiffre qu'on ne pourrait
      pas justifier. *(v1.101.0 — et le total se dit **partiel** tant qu'il manque un mois :
      un mois vide n'est pas un mois à zéro.)*
- [x] **Écart au contrat visible** : heures mensualisées prévues vs heures faites → c'est la
      matière de la **régularisation annuelle**, aujourd'hui décrite dans le contrat mais que
      rien n'aide à calculer. *(v1.101.0 — estimation au taux du contrat, annoncée comme telle.)*
- [x] **Ne PAS produire de bulletin**, ni de net à payer « officiel ». Matothèque prépare la
      saisie ; l'URSSAF édite le document. *(Refus tenu — écrit dans le code, dans les tests
      et dans l'écran.)*

*Livré le 10/09 en v1.101.0, branché sur l'aide à la déclaration en v1.102.0* : le total annuel
réalisé alimente désormais les cases 7GA/7DB directement.

### Session 2026-09-10 — Aide à la déclaration : la nourrir avec ce qu'on SAIT déjà — **✅ LIVRÉ (v1.101.0 → v1.102.0)**

*Demandé le 10/09, explicitement remis à plus tard : « on codera et réfléchira plus tard ».*

Aujourd'hui le contributeur `ged-pieces` ne sait que **retrouver des pièces** dans la GED. Or
Matothèque connaît déjà, en clair et en chiffres, ce qui remplit vraiment une déclaration :

- **le contrat** d'une assistante maternelle ou d'une aide ménagère (`emploi_domicile_contrats`)
  porte le taux horaire, la mensualisation, les indemnités et le **profil** — donc le guichet ;
- le **profil** décide déjà de la case : `assmat`/`garde_domicile` → frais de garde
  (7GA/7GB/7GC), `aide_domicile`/`autre_sap` → services à la personne (7DB, aides en 7DR).

C'est exactement le **lot 3** du plan fiscal, resté en attente de la phase 3 — qui est
maintenant livrée. La matière existe ; c'est le contributeur qui manque.

- [x] **Contributeur `emploi-domicile`** : lire les contrats, en déduire les montants annuels
      et la case, avec leurs **sources cliquables** (le contrat, la fiche). Reste soumis aux
      règles du registre : aucun montant sans source, la confiance affichée, et **les aides
      perçues déduites** (CMG, avance immédiate) — l'erreur la plus fréquente du dispositif.
      *(v1.102.0. C'est le `lieu` du profil qui décide de la case — 7GA chez elle, 7DB chez
      vous — et cette information existait dans `profils.py` sans que personne s'en serve.)*
- [x] **Question tranchée : d'où viennent les montants réellement versés ?** **Du journal
      mensuel**, livré en v1.101.0 : heures × taux du contrat, indemnités au réel. Les deux
      autres pistes sont écartées — une saisie annuelle serait un second endroit où saisir la
      même chose, et lire un montant dans un relevé PDF est précisément ce que l'onglet
      s'interdit. Garde-fou : **aucun montant tant que les douze mois ne sont pas saisis**,
      parce qu'onze mois ressemblent à une année. Et le total annoncé n'est pas le montant à
      déclarer : les aides s'en déduisent, et l'attestation fiscale annuelle fait foi — ce
      total sert à la **contrôler**.
- [x] **Faut-il un dossier dédié ? Non** *(question posée par l'utilisateur, tranchée en
      v1.102.0)*. L'aide à la déclaration est **transverse** (garde d'enfant, aide ménagère,
      dons, travaux…) et sa place est dans Administration, alors qu'un dossier thématique
      regroupe un *sujet*. C'est le **lien inverse** qui a été livré : depuis le journal du
      contrat, « ce journal alimente votre aide à la déclaration », et depuis la déclaration,
      un retour vers l'écran du contrat. À reconsidérer si un troisième module fiscal apparaît.

### Session 2026-09-09 — Fiche intervenant : saisie complète + photo (et le VPN n'est pas HTTPS)

Demandé le 09/09 : un formulaire de fiche personnelle d'assistante maternelle, avec photo/logo
en **glisser-déposer, import classique ou prise de photo sur smartphone**. NB de l'utilisateur :
**l'application est accessible en VPN**. Détail dans [docs/plan-nounou.md](docs/plan-nounou.md),
phase 2 — l'essentiel :

- [x] **Table `emploi_domicile_intervenants`, pas « candidats »** : c'est **la même ligne** du
      premier appel jusqu'à la fin du contrat, seul le `statut` change. Deux tables obligeraient
      à ressaisir une identité déjà connue au moment où l'on signe.
- [x] **Fiche complète** — *champs chiffrés livrés en v1.105.0 ; photo en v1.97.0* :
      identité/contact · agrément (n°, PMI, **échéance**, places, âges) ·
      professionnel (formations, PSC1, références) · accueil (horaires, domicile, animaux,
      transport) · conditions annoncées · assurances (RC pro, auto **avec transport d'enfants**) ·
      **déclaratif chiffré** · photo · suivi. Seuls **nom** et **statut** obligatoires : une fiche
      à moitié remplie pendant un premier appel vaut mieux qu'un formulaire qu'on renonce à valider.
- [x] 🔒 **N° de sécurité sociale et IBAN chiffrés** *(v1.105.0)* avec le Fernet déjà en place
      (`services/crypto.py`, celui des identifiants SMB) — jamais en clair, jamais en log.
      L'API ne rend qu'un **aperçu masqué** (`•••• 0189`) : pas un booléen, parce que les
      derniers caractères permettent de reconnaître la bonne valeur sans la divulguer —
      sinon il faudrait ouvrir le clair juste pour vérifier qu'on n'a pas saisi deux fois la
      même chose au mauvais endroit. La révélation passe par un **POST** dédié : un GET se
      met en cache, entre dans l'historique et se rejoue en rechargeant la page.
      *(L'identifiant Pajemploi n'est pas chiffré : c'est un identifiant de compte, pas un
      secret, et il ne permet rien seul.)*
- [x] **Photo : trois entrées, un seul chemin de code** *(livré v1.97.0)* — glisser-déposer sur la vignette,
      import au clic, et `<input type="file" accept="image/*" capture="environment">` qui ouvre
      l'appareil photo **du système** sur téléphone et retombe sur le sélecteur ailleurs.

**🔴 Le point qui décide, et qui répond au NB sur le VPN** : `navigator.mediaDevices` /
`getUserMedia()` n'existe **que dans un contexte sécurisé**. **Un VPN chiffre le tunnel, il ne
rend pas le contexte sécurisé** — le navigateur regarde le **schéma de l'URL**, et
`http://192.168.42.83:3003` reste non sécurisé dans un tunnel. Un aperçu caméra intégré
planterait donc exactement comme `crypto.randomUUID` et `navigator.clipboard`, **invisible en
développement** (localhost est sécurisé) et révélé en prod, sur le téléphone, chez l'assmat.
L'attribut `capture` n'a pas cette limite. ✅ **`CLAUDE.md` mis à jour** : `mediaDevices` rejoint
la liste des API à ne pas appeler directement, avec la mise en garde VPN.

- [x] **Quatre pièges photo, traités** *(v1.97.0)* : redimensionner **côté client** avant envoi
      (5 Mo → ~150 Ko : la fiche se remplit au bout d'un VPN, sur données mobiles) · **orientation
      EXIF** perdue par un canvas → portraits couchés · **HEIC iPhone** (converti *le plus
      souvent*, pas toujours) · **Pillow n'est pas épinglé** dans `requirements.txt` — elle
      n'arrive que transitivement via WeasyPrint, à déclarer si on fabrique des vignettes serveur.
- [x] **Photo stockée hors GED** *(v1.97.0, vérifié par un test)* (`storage/intervenants/<uuid>.jpg`) : un portrait n'est pas un
      document à retrouver ; l'indexer ferait remonter un visage dans la recherche et
      l'enverrait en extraction, enrichissement IA et embeddings pour rien. Donnée personnelle :
      elle part avec la fiche, et la fiche porte une case « ajoutée avec son accord ».
- [x] **Cet écran est mobile-first — l'exception au « desktop-first » de CLAUDE.md** *(fait)* : il se
      remplit **debout, pendant la visite**. Une colonne, bons claviers (`tel`, `email`, `date`,
      `inputmode`), **brouillon `localStorage` à la frappe** (perdre vingt champs sur une coupure
      de VPN est le scénario le plus probable), **photo envoyée séparément** avec reprise — un
      envoi d'image qui échoue ne doit jamais emporter la saisie.

### Session 2026-09-09 — Administration › « Aide à la déclaration d'impôts » (✅ livré v1.91.0)

📄 **Plan détaillé : [docs/plan-aide-declaration-impots.md](docs/plan-aide-declaration-impots.md)** —
demandé le 09/09, en conséquence directe du module emploi à domicile (employer quelqu'un ouvre un
crédit d'impôt, et Matothèque détient déjà de quoi le justifier).

**La question à laquelle il répond** *(précisée le 09/09)* : **« j'ai payé ça — dans quelle case
je le mets ? »**. Personne ne bloque sur le montant versé à la nounou, il est sur les relevés
Pajemploi ; on bloque sur **7GA ou 7GB**, sur le fait que l'aide perçue se reporte en **7DR** et
non en déduction de 7DB, et sur le fait que ces cases ne sont **pas sur la 2042** mais sur une
**annexe (2042-RICI)** dont beaucoup ignorent l'existence.

- [x] **L'écran est donc groupé par formulaire puis par case, pas par module** : on remplit une
      déclaration en la descendant, pas en parcourant ses propres modules. Le module devient une
      **provenance** sur la ligne. `LigneFiscale` porte donc `formulaire` en plus de `case` — le
      numéro seul ne suffit pas à retrouver où écrire.
- [x] **Résolution de case par questions déterministes** *(livré v1.91.0)* : 7GA/7GB/7GC dépendent du **rang de
      l'enfant**, la résidence alternée bascule ailleurs, l'âge à la date de référence conditionne
      l'éligibilité. Un contributeur peut rendre `case = None` + une **question codée** dont la
      réponse tranche, est mémorisée pour l'année, et laisse la règle visible (« 2 enfants → 7GA
      et 7GB »). **C'est ce qui transforme « voici vos montants » en « voici où les mettre ».**
- [x] **Millésime des cases = contenu daté** *(livré v1.91.0)*, comme les barèmes : les numéros bougent peu mais
      bougent. Même constante datée, lien vers la notice de l'année, mention « cases du millésime
      2026 » à l'écran. Une case juste l'an dernier et fausse cette année serait la pire erreur
      possible ici — elle serait recopiée sans hésiter.

**« Aucun conseil fiscal » était trop large** *(corrigé le 09/09 après retour utilisateur)* — ça
visait le mauvais risque. Le danger n'est pas de conseiller, c'est d'**affirmer sans source**. La
ligne de partage est **sourcé et déterministe / pas sourcé**. Donc l'onglet **oriente vers la
bonne case**, **explique les mécanismes** (le CMG se déduit de l'assiette, l'avance immédiate se
retire — les deux erreurs les plus fréquentes), **signale les incohérences de vos propres pièces**
(« 3 attestations de dons indexées, aucune ligne de dons »), **compare quand l'arithmétique
tranche seule** en montrant la formule, et **rappelle les délais**. Il ne recommande jamais une
optimisation qui dépend de données qu'il n'a pas, et ne parle jamais à l'impératif : *« d'après
vos pièces, X semble relever de 7GA — voici pourquoi, voici la notice, vérifiez »*.

Il **ne fait pas** la déclaration : aucun calcul d'impôt, aucune transmission. Un montant est
**une proposition sourcée à vérifier**.

**Le vrai sujet est le mot « dynamiquement »**, et c'est le seul choix d'architecture : un onglet
écrit en dur obligerait à rouvrir la page Administration à chaque nouveau module touchant à
l'argent ; un jour on oublierait, et l'écran deviendrait **faux par omission** — le pire état pour
un écran fiscal, puisque rien n'y signale ce qui manque.

- [x] **Lot 1 — Le registre + la vue par case** *(codé le 09/09, branche `Nounou`)* :
      `services/fiscalite/registre.py` (protocole `ContributeurFiscal` : `cle`, `annees()`,
      `contributions(annee, reponses) → [LigneFiscale]`), `services/fiscalite/millesime.py`
      (**cases datées**, `VERIFIE_LE`, avertissement — tout le réglementaire au même endroit,
      relisable une fois par an), `GET /api/fiscalite/synthese`, onglet dans Administration
      **groupé par formulaire puis par case**, bouton copier (`utils/clipboard`, l'app est en
      HTTP), lien notice, pastille de fraîcheur qui vieillit au-delà de 12 mois.
      **L'onglet ne connaît aucun module** : ajouter un module fiscal = enregistrer un
      contributeur, **zéro ligne d'interface**.
  - [x] **La règle n°1 est tenue par la structure, pas par la discipline** : `LigneFiscale`
        **refuse à la construction** un `montant` sans `sources`. Un chiffre non traçable ne peut
        pas atteindre l'écran, donc ne peut pas être recopié dans une déclaration.
  - [x] **Un contributeur en échec ne vide pas l'écran** (capturé, signalé, les autres restent) ;
        **un contributeur sans donnée reste affiché** (« rien pour 2026 ») — les deux façons de
        rendre l'onglet faux par omission.
  - [x] **Enregistrement explicite au démarrage** (`installer_tous()` dans le `lifespan`), pas par
        effet de bord d'un import : l'ordre des imports ne doit pas décider de ce qu'affiche un
        écran fiscal.
- [x] **Lot 1 bis — Questions de résolution de case** *(codé)* : une ligne peut sortir
      `case=None` + une **question codée** (rang de l'enfant → 7GA/7GB/7GC ; type d'organisme →
      7UD/7UF). Réponse mémorisée **par année** dans `config.fiscalite_reponses` (pas de table
      dédiée : une poignée de valeurs par an, sans relation ni cycle de vie propre). Effacer la
      réponse fait revenir la question. Les lignes à trancher **remontent en tête** de leur
      formulaire : c'est là qu'il y a quelque chose à faire.
- [x] **Lot 2 — Contributeur `ged-pieces`** *(codé)* : reconnaît garde d'enfant, services à la
      personne et dons dans les documents de l'année (nom de fichier + catégorie/tags/mots-clés
      posés par l'enrichissement), **détection déterministe, aucun appel à Ollama** — un modèle
      indisponible ne doit pas vider l'onglet. Ajoute d'office la **ligne compagne 7DR** (aides
      perçues), dont l'oubli fausse la déclaration au premier euro.
  - [x] **Aucun montant lu dans un document** — ni par l'IA, ni par une expression régulière :
        toutes les lignes sortent en `a_saisir`, pièces à portée de clic. L'écran dit **où**,
        l'utilisateur saisit **combien**.
  - [x] **Le rattachement à l'année se CORRIGE** *(codé le 09/09, suite au retour utilisateur)* :
        bouton **« Dater »** sur chaque pièce → `services/fiscalite/datation` propose les années
        trouvées **dans le texte déjà extrait par Tika**, chacune avec **l'extrait qui la
        justifie** (voir *pourquoi* on propose 2025 est ce qui sépare une aide d'une devinette).
        L'année confirmée vit dans `documents.annee_fiscale` (migration à chaud) et **prime
        définitivement** — une pièce datée à la main ne se fait pas re-déduire au prochain scan.
        La pastille dit son statut : `2026 ✓` (fait) vs `2026 ?` (déduit du fichier). **Se
        relâche** : une confirmation erronée qu'on ne peut pas retirer serait pire que
        l'approximation de départ.
  - [x] **Pas de sortie réseau pour la datation, et ce n'est pas un oubli** *(question posée le
        09/09 : « ça respecte la route vers l'accès Internet ? »)*. **La date d'une attestation
        est dans l'attestation** — Tika l'a extraite à l'indexation. Il n'y a rien à demander à
        Internet. Poser une fenêtre de confirmation devant une lecture purement locale
        apprendrait à l'utilisateur que ces confirmations ne veulent rien dire : on garde la
        fenêtre pour ce qui sort vraiment.
  - [x] **Ni IA pour la datation** : repérer « 2025 » derrière « au titre de l'année » est un
        travail d'expression régulière. Un LLM y ajouterait une chance d'erreur, un délai et une
        dépendance à un modèle chargé. Deux bornes trouvées **par un test qui a échoué** : la
        fenêtre s'arrête en fin de phrase, et une seule année est créditée par déclencheur —
        sans quoi « au titre de l'année 2025. Imprimé le 14/02/2026 » créditait aussi 2026.
- [x] **Le piège d'intégration est traité** : la barre latérale affiche Administration si
      `adminCount > 0 || fiscaliteDispo` (`GET /fiscalite/disponible`). Sans ça, l'onglet était
      livré et **invisible** pour un utilisateur sans lien externe.
- [x] **Tests** : 17 tests dédiés (`backend/tests/test_fiscalite.py`) — garantie « pas de montant
      sans source », regroupement, lignes à trancher en tête, résolution puis effacement d'une
      réponse, contributeur vide, contributeur en échec, année par défaut = N-1.
      **Suite complète : 481 tests au vert.**
- [x] **Lot 3 — Contributeur `emploi-domicile`** *(v1.102.0)* : crédit d'impôt garde d'enfant
      (7GA/7GB/7GC) et services à la personne (7DB, aides en 7DR), **nets des aides déjà perçues**
      — le CMG et l'avance immédiate se déduisent de l'assiette, et l'oublier est l'erreur la plus
      fréquente. Le passage des 6 ans de l'enfant **change de case en cours d'année** : la ligne
      le signale au lieu de choisir. 15 tests dédiés.
- [x] **Lot 4 — Export récapitulatif** (PDF **et** DOCX, via la chaîne d'export déjà en place)
      + rappel de campagne *(v1.104.0)*. Le récapitulatif est construit **depuis la synthèse
      elle-même** : l'écran et le papier ne peuvent pas diverger. Y figurent obligatoirement
      l'avertissement, la date de vérification des cases, la **confiance en toutes lettres**
      (l'infobulle n'existe plus sur papier), les cases **non tranchées**, et les modules qui
      n'ont **rien** trouvé — sur un écran une omission se rattrape, sur un papier elle est
      définitive.
      ⚠️ **Écart assumé avec le plan : pas de jalon.** Un jalon s'ancre sur la date de terme
      d'un *dossier thématique* (cf. `models/jalon`) ; une déclaration de revenus n'appartient
      à aucun dossier, et l'y forcer demanderait d'inventer un dossier et une ancre. Le rappel
      est donc **calculé à l'affichage** depuis la date du jour — rien à stocker, rien à semer,
      rien qui puisse se désynchroniser. Et **aucune date limite n'est affirmée** : elles
      varient par département et changent chaque année.

**Trois règles inscrites** : aucun montant sans **source cliquable** (sinon la ligne devient « à
saisir », avec sa raison) · la **confiance** est affichée (« calculé sur 11 déclarations » ne se
recopie pas comme « estimé sur un contrat ») · **ce qui manque s'affiche** (« rien pour 2026, voici
pourquoi »).

**Refus** : aucun appel à impots.gouv / DGFiP / FranceConnect · aucun calcul d'impôt (un simulateur
faux est pire que pas de simulateur) · aucun pré-remplissage · **aucun montant produit par l'IA**,
et **aucune règle de case produite par l'IA** — un LLM local qui se trompe d'un chiffre sur une
attestation, ou de numéro de case, produit une erreur **indétectable**, recopiée telle quelle dans
une déclaration. L'IA classe et retrouve des pièces ; elle ne chiffre pas et ne dit pas où reporter.

- [x] ⚠️ **Piège d'intégration — CORRIGÉ dès la livraison** : `AdminPage` n'était **qu'une liste
      de liens**, et la barre latérale ne l'affiche que si `adminCount > 0`. En l'état, un
      utilisateur **sans aucun lien** n'aurait jamais accès à l'onglet fiscal — livré, invisible,
      pour une raison sans rapport. Condition à passer en `adminCount > 0 || fiscaliteDisponible`.
      **C'est mot pour mot la leçon v1.84.3** déjà inscrite plus bas dans ce fichier.

### Session 2026-09-09 — Ce que « Discuter avec l'IA » sait faire, et ce qu'elle ne sait pas

Question posée : *l'IA du chat peut-elle créer un Dossier ou compléter « Devenir parent » ?*
**Non — et ce n'est pas un manque, c'est le choix en vigueur.** `POST /generate/chat` diffuse
un flux Ollama ; sa **seule** augmentation est l'interrupteur GED (RAG en lecture :
`_contexte_ged` injecte des extraits en message système). Aucun outil n'est branché
(`chat_stream(..., think=False)`, pas de `tools`) : le chat ne peut rien écrire en base.

Partout où l'IA touche à des données dans Matothèque, le même patron tient : **l'IA propose,
l'humain valide** — `assistant/pieces` (déduit les pièces, ne crée rien), l'import d'un tableau
markdown en ressources (parse, l'utilisateur valide), « Ajouter un événement » (l'IA remplit le
formulaire, la validation reste humaine), `organize/propose` (plan virtuel). La seule écriture
directe est `resume_ia`, **délibérément dans un champ séparé** de la note curatée.

- [x] **Chat : GED « Auto » + sources + anti-invention** — *v1.160.0* (plan :
      docs/plan-amelioration-discussion-ia.md) : sélecteur Auto / Toujours / Jamais, bandeau
      des documents utilisés, « pas trouvé dans la GED » au lieu d'inventer ; étiquette
      « Élevée » quand tous les mots d'une recherche multi-mots sont trouvés.
- [x] **Chat : actions sur les sources** — *v1.161.0* : Aperçu, Fiche, Télécharger, Copier le
      chemin sous chaque document cité (composant `SourcesGed`).
- [ ] **Chat outillé (« l'IA range pour moi ») — à cadrer, ne pas coder sans validation.** Ce
      serait un vrai chantier : définir des outils sûrs (créer un dossier, ajouter une ressource),
      un **aperçu avant écriture**, une trace dans l'audit, et un modèle local qui tienne le
      *tool calling* (`ministral-3` et `Qwen3.6-35B` annoncent `tools`). L'intérêt réel est à
      peser : les gestes concernés sont déjà à un clic dans l'UI.

### Session 2026-09-06 — Navigation : arborescence des dossiers dans la barre latérale

- [x] **Sous-dossiers dans le menu de gauche** *(v1.75.0)* : deux niveaux dépliables, racines au
  montage et enfants à la demande, état mémorisé. Mise à jour dynamique par événement
  (`utils/evenements`) — création, suppression, installation d'un pré-rempli.
- [ ] **Plus de deux niveaux ?** L'API le permet (un sous-dossier peut avoir des enfants), la
  barre latérale s'arrête à deux. Au-delà, 208 px de large ne suffisent plus : il faudrait un
  vrai panneau d'arborescence, pas un menu.

### Session 2026-09-06 — Dossiers : rétroplanning mensuel (« Devenir parent »)

- [x] **Onglet « Planning » à cartes cliquables** *(v1.74.0)* : un mois = une section, un jalon =
  une carte ; le clic ouvre la fiche (cocher, annoter, modifier, lien, retirer). Table `jalons`
  (migration `0004_jalons`), repérage du temps par **un seul entier signé** (`-9…-1` = mois de
  grossesse, `0…36` = âge de l'enfant) — même formule de fenêtre des deux côtés de la naissance.
- [x] **67 jalons livrés** pour « Devenir parent » (41 avant la naissance, 26 sur 0-3 ans, 28
  obligatoires) : médical, administratif, congés, mode de garde, matériel, préparation, repères.
- [x] **Date du terme dans Paramètres › Dossiers — Parents** (`parents_date_terme`) = l'ancre.
  Sans elle le planning reste consultable, par rangs de mois.
- [x] **Vue calendrier** *(v1.74.0)* : grille mensuelle façon agenda, bascule Cartes/Calendrier.
  Un jalon portant des **SA** est daté au jour près (terme = 41 SA) ; les autres sont posés au
  début de leur période, **pastille creuse** — on ne fait pas passer une fenêtre pour un
  rendez-vous.
- [x] **L'agenda dit son âge et sait se relire** *(v1.74.1)* : bouton « Actualiser », âge des
  données affiché et vieillissant, relecture au retour sur l'onglet, rechargement silencieux
  (la fiche ouverte ne se ferme plus). Le planning n'a qu'UNE source (`GET …/planning`) : le
  bouton relit les jalons, leur suivi et la date du terme.
- [ ] **Agenda multi-sources ?** *(à cadrer — demandé le 06/09, pas fait)* : si le besoin est
  d'agréger des calendriers EXTERNES (rendez-vous réels pris par l'utilisateur, agenda Google,
  CalDAV, ICS d'une maternité), c'est un chantier distinct — connecteur + sortie réseau
  confirmée + rapprochement entre un jalon théorique et un rendez-vous réel. Rien de tel
  n'existe aujourd'hui, et le bouton actuel ne le simule pas.
- [~] *(audit 24/11 : date réelle et créneau livrés en v1.89.0 ; reste : étaler les jalons empilés au 1er jour de leur fenêtre.)* **Donner une date propre aux jalons non médicaux ?** Traité pour ce qui compte : un
  jalon peut porter une **date réelle** et un créneau *(v1.89.0)*, saisis à la main ou tirés
  d'une phrase par l'IA locale. Reste entier pour les jalons LIVRÉS, qui tombent toujours le
  1ᵉʳ jour de leur fenêtre et empilent leurs pastilles creuses sur une case — un étalement
  automatique reste à voir à l'usage.
- [ ] **Vérifier le contenu réglementaire à chaque rentrée** : durées de congé, calendrier
  vaccinal et délais de déclaration changent. Le contenu porte sa date (septembre 2026) et son
  avertissement, mais rien ne le relit tout seul. Candidat à un rappel annuel.
- [ ] **Autres dossiers** : le mécanisme est générique (n'importe quel dossier peut avoir un
  rétroplanning), seul « Devenir parent » en a un. À voir si un autre sujet le mérite.
- [x] *(FAIT v1.219.0, 24/11 : la cloche existe depuis v1.178.0 — services/alertes_jalons.py, contrôle horaire, « Dans N jours » puis « Demain / Aujourd'hui » pour un jalon daté, « À faire à partir du … » pour un obligatoire, une fois par palier, coupable dans « Mes alertes ».)* **Notifications d'échéance** ? Rien n'alerte aujourd'hui à l'approche d'une date
  obligatoire — le planning se consulte, il ne rappelle pas. À trancher avant d'y toucher :
  Matothèque n'a aucun canal de notification.

### Session 2026-09-07 — Planning : inscrire un vrai rendez-vous

- [x] **« Ajouter un événement »** *(v1.89.0)* : bouton en tête du planning, visible dans les
  deux vues, ouvrant une modale complète (date, créneau, catégorie, détail, échéance, lien).
  L'ajout existait, mais derrière un `+` gris invisible, limité au titre et absent de la vue
  Calendrier.
- [x] **Saisie assistée par l'IA locale** *(v1.89.0)* : une phrase → titre, catégorie, date et
  créneau, qui **remplissent le formulaire** (`POST …/jalons/analyser`, aucune écriture).
  Repêchage par expressions régulières des dates et créneaux que le modèle oublie ; heure
  jetée si aucun jour n'est reconnu. Second point d'entrée : **« Dater depuis ma note »**
  dans la fiche, qui sort une date restée prisonnière du texte d'une note.
- [x] **`jalons.date_reelle` + `heure_debut`/`heure_fin`** *(migration `0008_jalon_date_reelle`)* :
  le REPÈRE (période, estompé) et le RENDEZ-VOUS PRIS (jour + heure) cessent d'être confondus.
  Le mois se déduit de la date ; l'export .ics sort horodaté et `OPAQUE` pour un créneau,
  journée entière et transparent pour un repère.
- [ ] **Rapprocher un rendez-vous pris et le jalon théorique correspondant** : on peut
  maintenant dater « 2ᵉ échographie » au 25/09, mais rien ne signale qu'un jalon SA voisin
  dit la même chose autrement. À voir quand des plannings réels auront tourné.

### Session 2026-09-08 — Remettre la suite de tests au vert

- [x] **Backend : 464 tests verts** *(0 rouge)*. `test_podcast_index` remplaçait `httpx.AsyncClient.get`
  par une fonction ORDINAIRE, que le service ne pouvait pas `await` ; `test_documents_router` exigeait
  encore un 404 là où le routeur crée désormais la ligne de métadonnées à la volée (contrat changé,
  test jamais suivi).
- [x] **Frontend : 129 tests verts** *(0 rouge, contre 23 rouges et 2 suites qui ne chargeaient plus)*.
  Trois causes distinctes : `vi.mock` **remonté** au-dessus des constantes qu'il utilisait (→ `vi.hoisted`) ;
  Zustand lisant le store par le shim `use-sync-external-store`, hors de portée du mock de React
  (→ mock du shim + `deps.inline`, et `default` réécrit dans le mock de React) ; et `useDropZone`
  testé sur une option `accept` MIME qu'il ne passe plus, alors qu'il valide **l'extension**.
- [x] *(audit 24/11 : constat, pas une tâche : le travail est porté par les deux cases au-dessus.)* **Ce que ça change** : la suite protège de nouveau. Elle ne le faisait plus — l'échec était
  devenu du bruit de fond, et deux suites entières ne s'exécutaient même pas.

### Session 2026-09-07 — Emporter le planning dans son agenda habituel

- [x] **Export proposé à l'ajout** *(v1.90.0)* : la modale confirme puis propose le `.ics` de
  l'événement — le seul moment où le geste a du sens. Nouvel endpoint
  `GET /dossiers/jalons/{id}.ics`, **même UID** que l'export complet (réimporter met à jour,
  ne duplique pas).
- [x] **Bandeau « N changements non exportés »** *(v1.90.0)* : l'agenda de l'utilisateur est
  une COPIE, elle ne bouge que s'il réimporte. Suivi des identifiants (pas d'un horodatage),
  persisté en `localStorage` ; cocher un jalon ou écrire une note ne compte pas — rien de
  tout cela ne sort dans le `.ics`. **Les suppressions sont comptées à part et annoncées
  comme non propageables** : un `.ics` ajoute et met à jour, il n'efface jamais.
- [x] **Décision : `.ics` seulement** — pas de lien « Ajouter à Google Agenda » (le titre et
  la date transiteraient par une URL Google), pas d'abonnement webcal (il faudrait exposer
  Matothèque sur Internet). Cohérent avec le 100 % local.
- [ ] **Retirer un événement de l'agenda extérieur** : seul un `METHOD:CANCEL` le ferait, et
  il n'est pas honoré partout. Aujourd'hui on prévient, on ne répare pas.

### Session 2026-09-06 — Écouter un podcast depuis un dossier — **✅ LIVRÉ en v1.84.0 → v1.85.0** (reste : URL du seed)

**Le vrai problème n'est pas le lien, c'est l'URL manquante.** Sur « Devenir parent », **73 des
95 ressources n'ont pas d'URL** (17 podcasts, 21 livres, 7 chaînes…) : `lienSource()` fabrique
alors une recherche. Tant que l'URL manque, aucun lien ne mènera « au site », seulement à une
recherche mieux ciblée.

- [x] **Podcast → Deezer au lieu de Google** *(v1.78.4)* : on cherche à écouter, pas à lire des
  pages. Correctif d'urgence, pas la solution.
- [~] *(audit 24/11 : outil « Chercher le flux pour moi » livré en v1.85.0 ; reste : les URL du seed (dossier_seed.py), à vérifier en ligne une par une.)* **Renseigner les URLs réelles du seed** — demande une vérification en ligne de chaque lien
  (sortie réseau confirmée). C'est ça, la vraie réparation.

**🔴 RECOMMANDATION (06/09) : ne PAS construire de lecteur intégré du tout.** Ni Deezer, ni
`<audio>`. La raison n'est pas technique, elle est d'usage : **on n'écoute pas un podcast devant
sa GED.** On écoute en voiture, en cuisinant, en marchant — téléphone en poche, écran éteint. Un
onglet servi en **HTTP**, derrière un **VPN**, sur une machine de bureau, est le pire contexte
d'écoute possible. Et une balise `<audio>` nue n'a ni reprise de lecture, ni vitesse variable, ni
file d'attente, ni lecture en arrière-plan fiable sur mobile, ni hors-ligne. Le construire
reviendrait à écrire une application de podcast — moins bonne que celles qui existent, pour un
usage qui n'aura pas lieu.

**Ce qui vaut le coup, par rapport valeur/effort décroissant :**

1. [~] *(audit 24/11 : même reste que l'item « Renseigner les URLs réelles du seed » ci-dessus.)* **Renseigner les URLs réelles** (73/95 manquantes). Sert quel que soit le reste.
2. [x] *(audit 24/11 : livré v1.84.0 (lot 1), models/dossier.py `flux_url`.)* **Stocker l'URL du FLUX RSS** sur les ressources podcast. C'est l'actif réel : il donne
   les épisodes, l'URL audio exacte, et dit si l'émission est encore active. Utile **même sans
   lecteur** — et prérequis de tout le reste.
3. [x] **Ouvrir la plateforme** *(v1.78.4)* : c'est là que vivent l'abonnement, la file et
   l'historique de l'utilisateur. Matothèque catalogue, elle ne rejoue pas.
4. [x] *(audit 24/11 : livré v1.84.0 (lot 3) : services/maison_service.py, DiffuserPodcast.tsx, jeton HA chiffré.)* **« Envoyer sur une enceinte » via Home Assistant** — la seule idée qui apporte ce que ni
   Deezer ni un `<audio>` n'apportent. **HA est joignable** (`http://homeassistant.local:8123`
   répond 200, vérifié le 06/09). Un appel `media_player.play_media` avec l'URL de
   l'`<enclosure>`, et l'épisode part sur l'enceinte de la cuisine depuis la fiche.
   - Reste local : HA est sur le LAN, comme Ollama. Un **jeton HA de longue durée** à stocker
     **chiffré** (`services/crypto.py` existe déjà pour ça).
   - L'enceinte récupère l'audio elle-même : elle a besoin d'Internet. Incompressible pour
     écouter quoi que ce soit, et sans rapport avec Matothèque.
   - **Dépend du point 2** : sans URL de flux, pas d'URL d'épisode à envoyer.

**Et pourquoi pas l'API Deezer, si l'on revenait sur la recommandation ci-dessus :**

- il faut un **compte** et des **identifiants d'application** à stocker, alors que le reste du
  module ne demande rien ;
- la lecture complète exige un abonnement et un SDK propriétaire ;
- l'historique d'écoute part chez Deezer — pour un dossier « Devenir parent », ce n'est pas rien.

**Un podcast EST un flux RSS**, avec l'audio en `<enclosure>`. Matothèque sait déjà lire du RSS
(module Veille). Le lecteur naturel est donc :

- [x] *(audit 24/11 : livré v1.84.0.)* stocker l'**URL du flux** sur la ressource podcast (un champ, pas une intégration) ;
- [x] *(audit 24/11 : livré v1.84.0 (lot 2), POST …/episodes, sortie confirmée.)* lister les épisodes **à la demande** (sortie réseau confirmée, comme la veille) ;
- [x] *(SANS OBJET, audit 24/11 : pas de lecteur intégré, décision appliquée en v1.84.0 (diffusion sur enceinte à la place).)* jouer l'`<enclosure>` avec une balise `<audio>` — **aucun SDK, aucun compte, aucun jeton**.
  L'audio vient du CDN de l'éditeur : c'est le minimum incompressible pour écouter quoi que ce
  soit, et c'est très en deçà de ce qu'une plateforme observerait.
- [x] *(SANS OBJET, audit 24/11 : tombe avec l'item précédent : aucun `<audio>`.)* ⚠️ Vérifier en **HTTP** : la page est servie sans TLS, un `<audio>` pointant du HTTPS
  fonctionne, l'inverse non. À tester avant de promettre quoi que ce soit.

### Session 2026-09-06 — Trouver des flux : ce qui est fait, et ce qui reste à trancher

- [x] **Sortie depuis le panneau de veille vide** *(v1.78.0)* : « Trouver des flux avec l'IA »
  ouvre la page IA internet avec le **besoin pré-rempli** (thème du dossier, exigence d'URL de
  flux exacte et vérifiée). Pré-rempli, **pas envoyé** : on relit et on corrige avant.
- [ ] **Flux proposés d'office pour « Devenir parent »** — *délibérément NON fait*. « Mon bébé »
  en a quatre, **vérifiés en ligne** avant d'être écrits dans le seed. Je ne peux pas les
  vérifier sans sortie réseau, et livrer des URLs non vérifiées produirait des flux morts dès
  la première utilisation. À faire sur confirmation explicite : je vérifie, puis je les ajoute.

**Pourquoi le 100 % local tient déjà ici, sans AIGUILLEUR.** La page IA internet n'appelle
**rien** : l'IA **locale** rédige un prompt, l'humain le copie où il veut, et rapporte la réponse
par Import IA. Aucune donnée ne peut fuir parce que **rien n'est envoyé** — la garantie est
structurelle, pas déclarative. Cf. [[dossiers-veille-internet-architecture]].

**Le jour où AIGUILLEUR aura sa passerelle Internet** (séparée, opt-in, seule à porter des
jetons — c'est sa conception, pas une supposition), Matothèque pourrait envoyer ce prompt
directement. Trois points à trancher AVANT, et aucun n'est du transport :

- [x] **INVARIANT VERROUILLÉ (Thomas, 06/09/2026) : le prompt n'est jamais envoyé seul.**
  Relecture → modification si besoin → **validation explicite de l'utilisateur**, à chaque fois.
  Ce n'est pas un réglage qu'on pourra désactiver « pour aller plus vite » : c'est la raison
  pour laquelle rien ne peut fuir à son insu. Toute évolution qui automatiserait l'envoi
  (rafraîchissement de fond, chaîne d'agents, bouton « relancer » silencieux) **casse la
  garantie** et doit être refusée, quelle que soit la commodité qu'elle apporte.
- [ ] **Le risque se déplace vers le CONTENU du prompt.** Chiffrer le transport ne protège de
  rien si le prompt contient un nom, une date de terme ou un extrait de document. La règle doit
  être posée à la composition : **le prompt ne porte que le thème**, jamais les données du
  dossier. L'invariant ci-dessus rend la fuite *visible* avant l'envoi ; celui-ci évite d'avoir
  à compter sur la vigilance à chaque relecture.
- [ ] **Confirmation avec APERÇU du texte exact qui part**, pas une case « autoriser Internet ».
  Une confirmation qui ne montre pas ce qu'elle envoie ne confirme rien.
- [ ] **Journal des envois** (quoi, quand, vers quel fournisseur), consultable et purgeable.
  AIGUILLEUR prévoit déjà un journal d'egress côté passerelle : ne pas le dupliquer, l'afficher.

### Session 2026-09-09 — Carte des intervenants — ❌ TRANCHÉ : on n'en fait pas

Demandé le 09/09 (un onglet « Carte » positionnant les assistantes maternelles autour de chez
soi), **retiré le jour même par l'utilisateur** : *« oublie la carte, trop de données perso qui
fuient »*. La raison est juste, et elle mérite d'être écrite — c'est une idée qui reviendra.

**Ce qu'une carte aurait envoyé dehors, et à qui :**

- **Le géocodage** transforme une adresse en coordonnées, et il n'existe pas de façon locale de
  le faire : chaque résolution envoie **l'adresse du domicile d'une personne identifiée** à un
  service tiers. Ce ne sont pas des données de l'utilisateur, ce sont celles de quelqu'un
  d'autre, confiées pour un entretien.
- **Les tuiles** ne sont pas *une* requête confirmée mais un **flux continu** tant que la carte
  est ouverte, qui révèle la zone regardée, le niveau de zoom et le rythme de consultation.

Aucun garde-fou n'y changeait grand-chose : une confirmation d'accès Internet couvre une action
ponctuelle, pas un flux ; et un cache de géocodage réduit le nombre d'envois sans supprimer le
premier — celui qui contient l'adresse.

**Ce qui reste, et qui suffit :** le bouton **« Y aller »** de la fiche passe l'adresse à
l'application de navigation **du téléphone** (`geo:`), sur un clic explicite. Rien ne part de
Matothèque : c'est le système qui ouvre l'application de l'utilisateur, comme lorsqu'il tape
l'adresse lui-même.

- [x] **Repli poste fixe retiré** *(même session)* : la version initiale renvoyait vers
      `openstreetmap.org` quand `geo:` n'est pas supporté — c'est-à-dire qu'elle envoyait
      l'adresse à un site tiers. Remplacé par une **copie de l'adresse** dans le
      presse-papiers : le même service rendu, sans rien divulguer. Le besoin exprimé visait de
      toute façon le **smartphone**.
- [x] *(SANS OBJET, audit 24/11 : section « ❌ TRANCHÉ : on n'en fait pas » — condition hypothétique.)* **Si la carte revenait un jour**, la seule forme acceptable serait **hors-ligne** : fond
      de carte servi localement et géocodage sur des données ouvertes installées à côté
      (adresses France). C'est un chantier d'infrastructure à part entière, sans rapport avec le
      module Nounou — à ne pas rouvrir par la petite porte.

**Ce qui a survécu du chantier — et c'est assumé** : la section **« Vos coordonnées »** des
Paramètres (adresse, code postal, ville, téléphone, email). Née pour la carte, **conservée
volontairement** *(confirmé par l'utilisateur le 09/09)* pour **renseigner des documents** :
en-tête du contrat de travail (phase 3), courriers, formulaires, déclarations. Aucun écran ne
la consomme encore — c'est une donnée saisie une fois pour éviter de la retaper à chaque
document, pas une fonctionnalité en attente.

### Session 2026-09-06 — Abonnement au calendrier — ❌ TRANCHÉ : on n'en fait pas

> ✅ **ROUVERT puis LIVRÉ (v1.249.0, 26/11/2026)** — D0 a rouvert le sujet ; D5b publie les jalons
> datés des dossiers cochés dans l'agenda Matothèque (Synology, donc Android), sans ré-import.
> L'export `.ics` reste disponible pour un agenda hors Synology.
>
> **Décision de Thomas, 06/09/2026 : sujet clos.** On reste sur l'export `.ics` (livré en
> v1.77.0). À ne rouvrir que si le ré-import devient une corvée — l'analyse ci-dessous reste
> valable telle quelle, elle n'a pas à être refaite.

> Demande : pouvoir s'abonner au rétroplanning depuis un autre agenda, plutôt que de
> réimporter un fichier. **L'export `.ics` est livré (v1.77.0) et couvre déjà l'essentiel** :
> l'`UID` est stable, donc réimporter met à jour au lieu de dupliquer.

**⚠️ Deux corrections au cadrage initial, avant d'y toucher :**

- **AIGUILLEUR n'a rien à voir ici.** C'est une passerelle d'**inférence IA** : elle relaie
  des appels Ollama, elle ne sert pas de données applicatives et n'a aucune raison de connaître
  nos dossiers. Faire passer un calendrier par elle lui donnerait un rôle qu'elle refuse par
  conception. La brique adéquate est le **reverse proxy déjà en place (NPMplus)**, pas elle.
- **Le risque n'est pas « le reste de Matothèque », c'est le calendrier lui-même.** Une URL
  d'abonnement est **lue en boucle, sans interaction, pendant des mois** : elle finit dans
  l'historique, les sauvegardes et les journaux de l'agenda client. Or il s'agit ici d'un
  suivi de grossesse — dates d'examens, dépistages, congés. Un jeton qui « protège le reste
  de l'application » ne protège pas ce qui compte : le contenu exposé.

**Si l'on décide de le faire, la forme qui tient :**

- [x] *(SANS OBJET, audit 24/11 : section « ❌ TRANCHÉ » (06/09) : on reste sur l'export .ics.)* Jeton **par calendrier**, révocable depuis l'UI, lié à UN dossier, **lecture seule**,
  sur une route dédiée (`/api/public/calendrier/<jeton>.ics`) qui n'ouvre **aucune** autre
  surface — pas de session, pas d'accès aux documents, pas d'écriture.
- [x] *(SANS OBJET, audit 24/11 : même décision.)* Jeton **long et aléatoire** (32+ octets), stocké **haché** en base comme un mot de passe,
  jamais journalisé en clair (ni dans les logs nginx : `access_log` doit masquer le chemin).
- [x] *(SANS OBJET, audit 24/11 : même décision.)* **Péremption + compteur de lectures** affichés dans l'UI : savoir qu'une URL n'est plus
  lue depuis trois mois est ce qui permet de la révoquer sans crainte.
- [x] *(SANS OBJET, audit 24/11 : même décision.)* **Limitation de débit** et réponse identique (404) pour jeton inconnu ou révoqué — ne
  pas distinguer les deux, sinon l'URL devient énumérable.

**Cible tranchée par Thomas (06/09) : son Google Agenda personnel.** Cela ferme une porte que
j'avais laissée ouverte à tort :

- 🔴 **Le VPN ne sert à rien ici.** Ce n'est pas le navigateur de Thomas qui lit l'URL, c'est un
  **serveur Google**. Un abonnement n'est donc possible **que si l'URL est joignable depuis
  l'Internet public** : « on n'expose rien, on reste sur le LAN » était une réponse à une autre
  question que la sienne.
- 🔴 **Et le contenu finit chez Google de toute façon.** Que ce soit par abonnement ou par
  import de fichier, le calendrier — un suivi de grossesse — est copié dans l'infrastructure
  Google. C'est un choix qui lui revient, mais il se prend en le sachant : le jeton protège
  l'accès à Matothèque, pas la confidentialité du calendrier une fois arrivé.
- ⚠️ **Le gain réel d'un abonnement est faible ici.** Google ne relit une URL ICS que toutes
  les quelques heures (souvent 8 à 24 h, parfois plus, sans moyen de forcer). Or ce
  rétroplanning ne bouge presque jamais — il change quand la date du terme change. **Un
  ré-import du `.ics` (déjà livré, `UID` stable donc mise à jour et non duplication) donne un
  résultat à jour PLUS VITE qu'un abonnement**, sans rien publier.

**Recommandation** : rester sur l'export `.ics` tant que le planning ne change pas plusieurs
fois par semaine. N'ouvrir l'abonnement que si le ré-import devient une corvée — et alors avec
la forme ci-dessus, en sachant que l'URL sera publique et le contenu chez Google.

### Session 2026-10-01 — Remplir une grille d'analyse des offres (RAO) — **✅ LIVRÉ en v1.129.0**

Besoin : `MA26001_RAO_Lot1.xlsx` (3 critères × 2 candidats) à remplir depuis les offres CES et OTV.

- [x] Droits `storage/templates` + `storage/exports` corrigés sur le LXC (erreur d'envoi de modèle).
- [x] *v1.129.1* : la base refusait le type `xlsx` (CHECK d'init-db.sql) — migré au démarrage.
- [x] *v1.130.0* : avis de l'IA rejetés (retours à la ligne bruts dans le JSON) — lecture tolérante.
- [x] *v1.130.0* : grille choisie en « Remplir un modèle » → bandeau + bascule en comparatif, groupes par dossier.
- [x] *v1.131.0* : comparatif — arborescence pour cocher les dossiers, répartition par dossier, ajout des cochés.
- [x] *v1.131.1* : grille — prompt borné (24 000 car.) + `num_predict` : fin des générations sans fin qui bouchaient Ollama.
- [x] *(FAIT v1.219.2, 24/11 : critères 1 000, valeurs d'un candidat 2 000 + 150 par critère, écarts 1 500, rapport 4 096 tokens — aussi transmis à GECO en `max_tokens`.)* Plafonner aussi `num_predict` dans les autres appels longs (comparatif classique, rapports) : même risque si le prompt remplit le contexte.
- [x] *(CORRIGÉ v1.219.3, 24/11 : `utils/contexte_ia.budget_documents` — contexte − cadre − réponse − consigne ; rapport libre ≈ 34 700 car., aussi l'analyse des regroupements et le remplissage de modèle ; GECO garde son plafond.)* **Le prompt d'un rapport déborde du contexte** (relevé le 24/11) : `_construire_contexte` réserve
  80 000 caractères aux documents (≈ 27 000 tokens) pour un `num_ctx` de 16 384. Ollama coupe alors le
  DÉBUT du prompt en silence — les premiers documents — au lieu du découpage équitable par document
  (« [... document tronqué ...] »). Aligner le budget sur le contexte (≈ 30 000 caractères, en gardant
  la place de la réponse), sauf pour un modèle GECO à grand contexte.
- [x] *(FAIT v1.221.0, 25/11 : `RechercheDocumentsGroupe`, recherche par nom côté serveur dès 2 lettres ; la liste « des 500 » n'avait jamais chargé — 422, `page_size` plafonné à 100 —, d'où aussi le retrait de « Charger les groupes depuis les dossiers importés ».)* Recherche d'un groupe du comparatif : interroger le serveur au lieu de la liste des 500 premiers documents.
- [x] *(audit 24/11 : forme voisine livrée v1.141.0 (« Créer le candidat » au nom du dossier, renommable) puis v1.155.0 (un candidat par sous-dossier).)* **Nom du groupe proposé d'après le dossier** (demande du 01/10/2026) : quand on ajoute des
  documents cochés à un groupe **sans nom**, pré-remplir le nom avec celui du dossier de ces
  documents (même règle que « Répartir par dossier » : premier dossier sous le dossier commun,
  préfixe commun retiré). Le nom reste **modifiable** ; ne jamais écraser un nom déjà saisi.
- [x] *(FAIT v1.223.0, 25/11 : avancement par critère (`pas`/`pas_total`, `ctx.report` par critère), étape en cours et critères cochés avec leur note, estimation dès le 1er critère. L'attente du GPU = attente du job avant démarrage, déjà dite par `FileIA` (affichée seulement tant que rien n'a démarré).)* **Vraie progression visuelle du comparatif** (demande du 01/10/2026, capture à l'appui) :
  - la barre reste à **0 %** pendant tout le 1ᵉʳ candidat : `ctx.report` n'avance qu'au
    changement de groupe (`100*(idx-1)/(total+1)`) → la faire avancer **par critère**
    (grille : critères × candidats + nouveaux essais + synthèse = étapes connues d'avance) ;
  - « En file d'attente — d'autres tâches IA passent avant… » **reste affiché** une fois
    l'analyse commencée → le remplacer dès le 1ᵉʳ événement `running` ;
  - afficher l'étape en cours (`message` des événements : « CES — 2.1-Délais… », « (nouvel
    essai) ») et cocher chaque critère terminé, avec sa note ; temps écoulé / estimé.
  - **temps de traitement estimé** (redemandé le 01/10/2026) : « ~6 min restantes ».
    Calcul : étapes restantes × durée moyenne d'une étape. Avant la 1ʳᵉ étape, partir de
    l'historique (`jobs` comparatif terminés : ~1,5 min par évaluation mesuré le 01/10 —
    9,7 min pour 6 critères + synthèse) ; ensuite, moyenne glissante des étapes de CE job.
    Afficher aussi l'attente en file GPU à part (« en attente du GPU ») : elle n'est pas
    prévisible et ne doit pas fausser l'estimation.
- [x] Comparatif : grille reconnue, un appel IA par critère et par candidat, passages choisis
  par recherche sémantique, classeur fourni rendu rempli (formules intactes).
- [~] **Compose de prod sans service `init`** : les droits des bind-mounts n'y sont pas garantis.
  Réaligner `/opt/docflow/docker-compose.yml` sur celui du dépôt.
  *(25/11/2026, relevé en lecture seule : AUCUN problème actif — `logs`, `uploads`, `exports`,
  `templates`, `backups` en 10001:10001 755, `.secret.key` en 600. « Réaligner » n'a pas de sens tel
  quel : le compose du dépôt CONSTRUIT les images (ports 8000/3001), celui de prod les TIRE du registre
  (8008/3003, secrets en fichier, `extra_hosts`). Reste, si Thomas le veut : ajouter le seul service
  `init` (busybox, chown 10001) + `depends_on: init: service_completed_successfully` au compose de
  prod — une précaution pour un dossier recréé à la main, pas un correctif. Faible gain, NON fait.)*
- [x] *(CORRIGÉ v1.218.1, 24/11 : la détection des champs d'un tableur admet une espace dans le nom ; le DOCX reste en `\w+`, Jinja refusant l'espace.)* « Remplir un modèle » XLSX : `{{NOM_SOCIETE 2 }}` (espace dans le nom) n'est pas reconnu.

### Session 2026-10-01 — Panne de ~70 s : uvicorn abat ses process sur un ralentissement — **✅ LIVRÉ en v1.128.0**

Constat : 18 h 10, voyants tous rouges et « Chargement de l'arborescence impossible ». Les deux
process uvicorn ont été tués (ping sans réponse en 5 s), puis leurs remplaçants en plein
démarrage. Le reste du LXC répondait : ni disque (27 %), ni mémoire (pas de coupure pour manque de mémoire), ni service externe.

- [x] Délai du ping porté à 30 s (uvicorn 0.30.1 → 0.47.0, `--timeout-worker-healthcheck`).
- [x] Vigie de boucle : gel > 2 s journalisé, pile des threads au-delà de 10 s.
- [~] **Cause du gel** — *diagnostic du 25/11/2026, lecture seule en prod* :
  - **Les gros gels viennent d'un manque de mémoire du LXC entier, pas du code.** Nuit du 22/11
    (UTC) : LXC figé ~40 min deux fois (04:06→04:53, 05:10→06:08 : backend ET worker, deux
    conteneurs, muets aux mêmes minutes ; journald lui-même silencieux), swap 2 Go plein,
    **OOM killer** de 01:12 à 06:08 (docflow_tika d'abord, puis lycostorrent-sf, seedmover, dashfav,
    postfix). Vigie : retards de 2 125 s et 3 014 s.
  - **Déclencheur probable** : le Tika du PC-GAME était injoignable (21/11 22 h → 23/11 01 h, UTC ;
    l'AIGUILLEUR répondait aussi « backend local injoignable ») → tout le travail de fond (rattrapage
    de 02:00, synchros) **est retombé sur le Tika de repli du LXC** (OCR Tesseract, JVM) — et ni Tika
    ni ClamAV (760 Mo résidents) n'ont de limite mémoire, ni dans le compose de prod ni dans celui
    du dépôt. Le même repli a tourné le 22/11 après-midi sans OOM : facteur aggravant, pas cause
    unique (le LXC de 6 Go porte aussi netbox ~900 Mo en swap, crowdsec, netsight, foulée…).
  - **Les petits gels (2–5 s, ~240/semaine)** tombent souvent dans les deux process à la même
    seconde : saturation CPU du LXC (2 cœurs, charge 3 à 3,5, PSI CPU « some » 17–38 %).
  - Les piles de la vigie partent sur stderr → perdues à la recréation du conteneur ; elles
    restent dans journald du LXC tant qu'il n'est pas tourné.
  - **Décidé par Thomas le 25/11, fait en v1.226.0** : (1) Tika et ClamAV plafonnés à 2 Go sans swap
    (`-XX:MaxRAMPercentage=35` pour les JVM de Tika), composes du dépôt ET de prod (copie
    `docker-compose.yml.avant-plafonds-memoire`) ; (2) Tika principal absent → le worker ne démarre
    plus `sync_source` / `indexation` / `index_connector` / `ia_contenu` (`TIKA_FOND_TYPES`), qui
    attendent en file ; l'interactif bascule toujours. **Reste à Thomas** : (3) côté Proxmox, RAM du
    LXC 102 / déplacer netbox ; et suivre si les petits gels de 2–5 s (CPU) persistent.
  - **Suivi du 28/11/2026 (lecture seule)** : aucun OOM depuis le 25/11 ; vigie : 3 gels en 72 h
    (max 9,8 s) contre ~240/semaine avant. Mais le swap reste **plein** (2 046/2 048 Mo), dont
    **1,3 Go pour les 4 workers de netbox** ; et le **runner Gitea Actions de NetSight** exécute ses
    jobs de CI (`go vet`…) **sur ce même LXC, sans plafond mémoire** — pic imprévisible à côté de la
    prod. Pistes Thomas : déplacer netbox et le runner, ou plafonner le runner ; +RAM du LXC.
  - **Suivi du 02/12/2026 (lecture seule)** : **aucun OOM depuis le 25/11** ; gels de la vigie (journal
    système, les journaux Docker étant effacés à chaque déploiement) : 20 le 25/11, puis 7, 4, 9, 6, 1 le 30/11,
    **0 les 01-02/12** — contre ~240/semaine avant les plafonds. Un seul au-delà de 10 s : 27,4 s le 26/11 à
    01 h 06 (nuit). Charge au calme 3 à 4,8 sur 2 cœurs, pression CPU 4-20 %. **Le risque restant est la
    marge** : swap toujours plein (2 047/2 048 Mo), dont 1,3 Go pour les 4 workers de **netbox**, qui
    n'appartient pas à Matothèque — le prochain pic n'a plus de réserve. Décision Thomas (Proxmox) : RAM du
    LXC 102 (6 → 8 Go), et/ou 2 cœurs de plus, et/ou netbox ailleurs.
- [x] *(audit 24/11 : livré v1.178.0 : verrou consultatif autour de create_all (database.py).)* Course au démarrage sur base VIDE (les deux process créent le schéma en même temps,
  l'un meurt puis repart) — bénin en prod, à sérialiser (verrou consultatif) un jour.

### Session 2026-09-29 — Plan de performance (`docs/plan-perf-2026-09.md`)

> Mesurer d'abord : l'appli répond en 3-34 ms côté serveur ; les ~500 ms ressenties venaient du
> réseau de PC-GAME (suspect : le switch, à changer — diagnostic à reprendre ensuite).

- [x] Sondes de `/api/system/services` en parallèle : 2,6 s → ~0,8 s *(v1.124.0)*
- [x] Bibliothèques du front en fichiers séparés et en cache : 568 → 136 Ko par livraison *(v1.124.0)*
- [x] `Server-Timing` sur chaque réponse *(v1.125.0)*
- [x] Conservation du journal d'audit réglable (défaut : tout garder) *(v1.125.0)*
- [x] Vecteurs en `halfvec` : table `embeddings` 2,5 → 1,26 Go, aucune perte mesurée *(v1.126.0,
  migration jouée en prod le 29/09)*
- [x] Hors code : rapports sur `ministral-3:14b` (au lieu du 35B), prewarm coupé → 0 éviction GPU
- [ ] Choisir une durée de conservation du journal d'audit (Journaux › Traçabilité)
- [ ] Latence PC-GAME ↔ LAN (~266 ms) : à reprendre après le changement de switch

### Session 2026-09-06 — Pastille « IA joignable » (contrat `/status` d'AIGUILLEUR)

> Demande de Thomas relayée par AIGUILLEUR : chaque application affiche si l'IA est joignable.
> **Pas actionnable tant que la passerelle n'a pas d'adresse** (elle ira sur Proxmox).
> Contrat de référence : `AIGUILLEUR/docs/contrat-status.md`.

> ✅ **Livré en v1.125.0 (29/09)** sous une forme plus simple qu'une pastille de plus : le voyant
> « Ollama » de l'en-tête LIT `/status` quand le réglage **Voyant IA** (`aiguilleur_url`) est
> renseigné — il l'est en prod (`http://192.168.42.105:21450`). Réglage distinct d'`ollama_url`
> pour que le retour arrière de l'inférence ne dégrade pas le voyant.

- [x] **Ajouter la pastille à l'en-tête**, à côté de Tika / Ollama / n8n / Antivirus /
  Transcription. Source : `GET /status` de la passerelle (public, sans authentification).
- [x] **TROIS états, jamais deux.** Le contrat rend un **mot** — `etat: "disponible" |
  "indisponible" | "inconnu"` — et non un booléen plus `null` : `if (data.disponible)`
  traitait le gris comme du rouge. Notre `StatutDot` devra donc gérer un état gris.
- [x] **Gris ≠ rouge, et c'est le point** : si l'appel à la passerelle échoue, ce n'est pas
  l'IA qui est en panne, c'est la passerelle. Afficher rouge enverrait chercher la panne sur
  la mauvaise machine. Un état trop vieux se déclare lui-même « inconnu » côté passerelle —
  ne pas réinventer un seuil de péremption côté client.
- [x] **Ne pas confondre avec `/system/ia/status`**, qui existe déjà chez nous : celui-là dit
  l'état de NOTRE file (pause, en cours), pas la joignabilité de PC-GAME. Les deux coexistent.
- [ ] **`/admin/usage?min_status=400` de la passerelle** répond en une requête à « qu'est-ce
  qui échoue en ce moment sans que personne ne le voie ». À brancher dans la page Logs — ça
  ne la remplace pas, ça la nourrit. Cf. l'entrée « personne ne regarde les codes de retour ».

### Session 2026-09-05 — AIGUILLEUR (passerelle IA locale) : Matothèque = 1er client

> Dépôt séparé `Documents/code-claude-/AIGUILLEUR`. La conception y fait foi
> (`docs/conception.md`), la conduite du chantier est son `docs/plan-migration.md` (E0 → E7).
> Matothèque est le **banc d'essai** : E4 (connexion sans bascule) puis E5 (test).

- [x] **Déclarer l'intention à chaque appel IA** *(v1.64.0)* : en-têtes `X-AI-Project` /
  `X-AI-Usage` posés dans `OllamaService._headers()`, usage propagé à tous les appelants. Sans
  effet tant que `ollama_url` vise Ollama en direct.
- [x] **`keep_alive: "-1"` — 488 refus HTTP 400 en 7 h 30 (9,5 % du trafic)** *(v1.64.1)* :
  trouvé par la capture E0 d'AIGUILLEUR sur la **prod**, pas par nous. Normalisation dans
  `_keep_alive()` + test de régression. **Reste à faire en prod** : remettre
  `OLLAMA_KEEP_ALIVE=30m` dans `/opt/docflow/.env` — `-1` désormais *valide* veut dire *épingler
  indéfiniment*, ce qu'on ne veut pas sur un GPU partagé.
- [x] **Personne ne regarde les codes de retour d'Ollama.** → *v1.127.0* : table `ia_echecs`,
  témoin posé dans `OllamaService` (generate / stream / chat / embed) et dans le repli
  d'enrichissement, section **Journaux › Échecs IA — par modèle**. `/admin/usage` de la
  passerelle non branché : il exige une session d'administration. C'est ça, le vrai défaut : le repli
  « même famille » de `extraction.py` absorbe un 400 comme un modèle absent, journalise en
  `warning` et continue. Une fonction entière peut échouer des heures sans que rien ne le dise.
  À traiter avec la page Logs (chantier ④) : remonter un compteur d'échecs IA par modèle.
- [ ] **Ne plus diagnostiquer depuis la machine de dev seule** : le 05/09 j'ai conclu « ce n'est
  pas Matothèque » parce qu'aucun conteneur ne tournait ici — en oubliant la prod sur le LXC.
  Un profil plausible n'est pas une identification.

- [x] *(audit 24/11 : retour arrière JOUÉ le 20/11 avec l'accord de Thomas : direct .130:11434 puis retour sur l'AIGUILLEUR .67:21450, 0 erreur, confirmé par le journal d'AIGUILLEUR (E4 close de son côté, commit 173e49e). Les adresses .105 ci-dessous sont périmées.)* **E4 — bascule réversible** : pointer `ollama_url` sur AIGUILLEUR depuis les Paramètres,
  **d'abord pour l'enrichissement batch seulement**, puis faire et refaire le retour arrière
  (la sortie d'E4 exige un rollback *effectué*, pas supposé).
  → **Bascule faite le 28/09** (toute l'inférence, `ollama_url = http://192.168.42.105:21450`),
  valeur de retour arrière notée : `https://ollama.tclement.fr`. Depuis le 29/09 la passerelle
  filtre les sources (`.83` et `.130` admis).
  **Retour arrière rejoué le 29/09 à 15:05 UTC → IMPOSSIBLE** : `ollama.tclement.fr` ne résout
  plus, et la règle de pare-feu « Ollama HA » de PC-GAME (posée vers 10:42) n'admet sur `:11434`
  que `.202` (HA) et `.105` (passerelle). La passerelle est devenue un point de défaillance
  unique sans secours — **à arbitrer** (admettre `.83`, ou assumer et prévoir un secours).
  Aucune tâche n'a échoué pendant l'essai (23 min en direct).
- [~] *(audit 24/11 : /api/ps, /api/pull et keep_alive par modèle réglés ; reste : « qui route, Matothèque envoie toujours `model` » et le vocabulaire `resume_modele`.)* **Divergences à trancher avant E5** *(relevé le 05/09 en lisant `app/main.py` d'AIGUILLEUR)* :
  - ~~**`GET /api/ps` n'est pas relayé**~~ → **sans objet depuis le 29/09** : le prewarm est
    COUPÉ en prod (`prewarm_enabled=0`). C'était lui qui rechargeait le modèle de rapport toutes
    les 20 min et provoquait 5 à 8 évictions/heure sur le GPU partagé → 0 depuis la coupure.
  - ~~**`POST /api/pull` n'est pas relayé**~~ → **tranché (v1.12x)** : réglage `ollama_direct_url`
    (« MAJ modèles », Ollama en direct `192.168.42.130:11434`). ⚠️ Si ce port est un jour réservé
    à la passerelle, y admettre `.83` pour `/api/pull`.
  - **Matothèque envoie TOUJOURS `model`** → la table `usage → modèle` d'AIGUILLEUR ne
    s'appliquera jamais (elle n'injecte que si `model` est absent). Question de fond : qui route,
    Matothèque (avec son fallback « même famille » et ses réglages Paramètres) ou la passerelle ?
  - **`keep_alive: 30m` sur chaque appel** : d'après la conception, le dernier appelant écrase le
    verrou de chargement. Matothèque est donc un de ceux qui délogent le `llama3.1` épinglé de
    JARVIS. À arbitrer avec l'admission VRAM (Phase 2).
  - **Vocabulaire** : Matothèque dit `resume_modele`, la conception liste `resume`. Sans gravité
    (usage inconnu = rien d'imposé, et le `model` est de toute façon fourni), mais à aligner.

### Session 2026-08-04 — Assistant « Questions → Réponse ancrée » (Q&R) — **Phase 1 MVP livrée (v1.51.0)**

> Demande user : poser une **question** (« Où travaillait Thomas en juillet 2018 ? ») et obtenir une
> **réponse textuelle synthétique** + les documents, avec raisonnement sur **entités + dates**. Question
> **inverse** aussi (« Combien de temps Thomas a travaillé chez LApp Muller ? » → 1ʳᵉ et dernière paie →
> durée). Zone de réponse sous la barre `Simple | Assistant IA | …`.
> **Plan complet : [docs/plan-assistant-questions-reponses.md](docs/plan-assistant-questions-reponses.md).**
> Épic proposé : **E8 — Recherche conversationnelle / Q&R**.

- [~] *(audit 24/11 : Phase 1 v1.51.0, faits lus mémorisés (`faits_documents`) v1.208.0 ; reste : Phase 2 (`faits_emploi`, frise) et Phase 3.)* **🧠 Nouveau mode « Question »** — **Phase 1 MVP livré (v1.51.0)** (RAG agentique local, 100 % Ollama) : ① comprendre la question
      (intent + personnes + organisations + période + type de pièce, LLM `format=json`) → ② récupérer par
      ces **signaux** (pas la phrase brute : c'est ce qui fait échouer l'Hybride aujourd'hui — gate de
      pertinence) + **filtre temporel** + filtre par catégorie → ③ **extraire les faits** de chaque document
      (employeur/salarié/période, ancrage) → ④ agréger (fonctions pures : employeur-à-une-date, durée =
      min/max période) → ⑤ **synthèse ancrée** (« n'invente rien », sources obligatoires, « je ne sais pas »).
- [x] *(audit 24/11 : livré v1.51.0, components/ged/AnswerCard.tsx.)* **Zone de rendu textuelle** sous la barre de modes : carte « **Chez [Entreprise], du … au …** — X
      documents » + justificatifs (cartes Aperçu/Fiche existantes) + **repli honnête** si aucun fait ancré.
- [~] *(audit 24/11 : Phase 1 v1.51.0 + cache en base v1.208.0 ; Phases 2 et 3 non faites.)* **Phasage** : **Phase 1 MVP** « emploi » (extraction à la volée + cache, sans schéma) → **Phase 2**
      index structuré `faits_emploi` (extraction à l'enrichissement des paies + frise d'emploi) → **Phase 3**
      généralisation (montants, échéances, questions de suivi conversationnelles).
- [x] *(audit 24/11 : livré v1.51.0 : routers/assistant.py, services/qa_service.py, qa_temporal.py.)* **API** : `POST /api/assistant/question` (+ SSE optionnel). Modules neufs `services/qa_service.py` +
      `services/qa_temporal.py` (parsing dates FR, pur/testable).
- **✅ Décisions (04/08)** : **A** (extraction à la volée + cache, sans schéma) · périmètre **emploi**
      (paies/contrats) · **sous-mode d'Assistant IA** (sélecteur explicite `📁 Constituer un dossier` |
      `❓ Poser une question`, pas de 3ᵉ onglet, pas d'auto-détection d'intention).

### Session 2026-07-17 — Réindexation, indexation continue, observabilité

> Retours user du 17/07, numérotés comme dans la conversation.
> Plans : **[docs/plan-indexation-continue.md](docs/plan-indexation-continue.md)** (1 & 2) ·
> **[docs/plan-observabilite-logs.md](docs/plan-observabilite-logs.md)** (3 & 4).

- **⑤ Arbres à cases à cocher — ergonomie** *(livré 17/07)* :
  - [x] **🔴 « il a tout pris »** : l'Explorer **pré-cochait TOUS les dossiers** à chaque navigation
        (`cocherTout` auto) → indexer un partage entier alors qu'on voulait un dossier. **Défaut = rien
        de coché** ; l'utilisateur choisit. *(Constaté en direct : le partage était de toute façon déjà
        indexé — idempotence par hash, pas de doublon créé.)*
  - [x] **Cases devant les partages** *(idée user)* : cocher un partage l'indexe **en entier** d'un clic
        (sélection grossière), affinage ensuite via « Indexés → Gérer » (retrait). Bouton « Indexer N
        partage(s) entier(s) ».
  - [x] **Cascade parent → enfants** sur les arbres récursifs : cocher un dossier coche/décoche tout son
        contenu ; **case indéterminée** si sélection partielle. `IndexedFolders` (Gérer, arbre en mémoire)
        et `IndexedDocsTree` (Créer, cascade paresseuse via `treeFlat` + `flatCache` ; store `deselectMany`).
  - [x] **Position conservée au rafraîchissement** (`IndexedFolders`) : `charger(preserver)` garde
        sélection + dépliages + `scrollTop` au lieu de tout réinitialiser. **« Rafraîchir » honnête**
        (title : « relit l'index, ne rescanne PAS le NAS »).
  - [x] *(audit 24/11 : livré v1.31.1 : « Synchroniser » et « Réindexer » dans SourcesManager.)* **Vrai bouton « Réindexer source »** (rescan NAS d'un clic) = **Phase 1 du chantier ② indexation
        continue**. En attendant, le rescan d'un dossier se fait déjà par Explorer → dossier →
        « Indexer ce dossier » (propre maintenant que rien n'est pré-coché).

- **⑦ Page « Créer » — panneau de résultat Aperçu / Rendu / Source / Éditer** — ✅ **LIVRÉ 23/07
  (v1.24.7)** · plan [docs/plan-page-creer-rendu.md](docs/plan-page-creer-rendu.md). Répond à
  « je le vois où ? à quoi sert *Votre rapport* ? ». Corrige aussi ④ (onglets affichés trop tôt).
  - [x] **Aperçu = préparation + avancement** : check-list « Votre rapport » **figée** au lancement
        (`prepSnapshot`) + bloc **réflexion/avancement** vivant (« ⏳ le modèle réfléchit… » pendant
        le silence `think:false`, puis « ✍️ rédaction — N car. » + chrono, enfin « ✅ prêt »).
  - [x] **Onglet « Rendu »** → `Aperçu | Rendu | Source | Éditer` : document rendu en streaming +
        barre **PDF · DOCX · Markdown `.md` 🆕 · Wiki**. **Bascule auto sur Rendu** au lancement.
  - [x] **Onglets conditionnels** : Rendu/Source/Éditer masqués tant qu'aucune génération n'a démarré.
  - [x] **Export Markdown `.md`** : téléchargement direct côté front (Blob), aucun appel backend.
  - *Reste à surveiller* : streaming jusqu'à l'écran → `proxy_buffering off;` sur l'hôte
    `ged.tclement.fr` (NPMplus) ; mode Template produit un `.docx` (barre d'export à adapter si besoin).

- **⑥ Corrections UX (retours user 18/07)** :
  - [x] *(audit 24/11 puis 25/11 : ③ SANS OBJET — le total n'est plus une estimation : `_prog_total(len(fichiers))` après la liste COMPLÈTE, local comme SMB (`routers/sources.py`) ; ② progression par job et ④ phase « Énumération des fichiers… » déjà en place.)* **🐞 % de progression faux dans le widget « Tâches »** — **① garde-fou livré (v1.57.4)** :
        l'endpoint `/sources/{id}/progression` borne désormais `fait ≤ total` + renvoie un `pct` clampé
        [0,100] ; `IndexedSourcesSummary` l'utilise (plus de « 40047/34290 » ni > 100 %). Le message JOB
        (`job_handlers`) était déjà borné. **Reste ②③④** (progression PAR job) = chantier de fond séparé.
        Constat d'origine : affiche `100 %` avec un compteur
        **`40047 / 34290 fichiers`** (fait **> total** → dépassement). Cause probable : (a) le **total**
        est l'estimation d'énumération SMB (sous-évaluée / figée), tandis que le **fait** additionne des
        fichiers de **plusieurs jobs/scopes** qui se chevauchent (mêmes dossiers re-walkés) sur un compteur
        de progression **partagé par source** (`_progression[source_id]`) ; (b) pas de borne `min(fait,total)`.
    - **Plan** : ① borner l'affichage à `min(fait, total)` et clamp le % à 100 (garde-fou immédiat) ;
      ② **progression par JOB** et non par source (chaque job a son propre total/fait) → le widget montre
      l'avancement réel de chaque scope au lieu d'un agrégat faussé ; ③ recompter le `total` en fin
      d'énumération (le walk découvre parfois plus de fichiers que l'estimation initiale) ; ④ afficher
      « énumération… » tant que le total n'est pas stabilisé (déjà partiellement fait via `phase`).
      Fichiers : `services/job_handlers.py` (miroir progression), `routers/sources.py` (`_progression`,
      `_prog_*`), `stores/jobsStore.ts` + `layout/JobsIndicator.tsx` (calcul/affichage du %).
  - [x] **🎯 Navigation persistante en vue détail des Paramètres** — **DÉJÀ EN PLACE** (`SettingsPage`,
        bloc « En-tête PERSISTANT ») : le fil d'Ariane « ‹ Tous les paramètres / <section> » ET la barre
        de recherche restent au-dessus de la section ouverte ; taper une recherche en vue détail ramène
        au tableau de bord filtré. (Item historique, résolu dans une session antérieure, coché le 26/08.)
    - **Plan** : dans `SettingsPage` (mode master-détail `active`/`sectionsVisibles`), sortir l'en-tête
      (breadcrumb + `<input recherche>`) du tableau de bord pour qu'il soit **rendu aussi en vue détail**,
      au-dessus de la `CollapsibleSection` active. Taper une recherche en vue détail → **revient au tableau
      de bord filtré** (ou filtre en place). Garder le bouton « ‹ Tous les paramètres » (retour). Composant :
      `pages/SettingsPage.tsx` (bloc en-tête recherche + `secProps`/`active`).

- **① Réindexation manuelle utilisable** — voir aussi « Indexation dynamique » plus bas.
  - [x] **1a — « Rafraîchir » ne fait rien** *(livré 17/07)* : le bouton relit les **compteurs** depuis
        l'index, il ne relance **aucun scan** → sans changement en base, rien ne bouge. Renommé
        **« Rafraîchir les compteurs »** + `title` explicite. Le vrai besoin (bouton **« Réindexer »**)
        = Phase 1 du plan.
  - [x] **1b — « Aucun partage » sur une source déjà montée** *(livré 17/07)* : le frontend **jetait le
        message du backend** (`catch { toast.error('Exploration impossible') }`) → l'utilisateur voyait un
        « Aucun partage (ou identifiants requis) » qui n'apprend rien, alors que la garde `_secret_clair`
        renvoyait déjà un HTTP 400 explicite. Fix : `extractApiError` exporté depuis `api/index.ts`, utilisé
        par **tous** les `catch` de `SourcesManager` ; cause affichée **dans le panneau** + lien
        **« Modifier la source (re-saisir le mot de passe) »**. ⚠️ **Action prod** : clé Fernet rotée →
        re-saisir une fois le mot de passe du NAS.
- [x] *(audit 24/11 : phases 1, 2 et 4 livrées (v1.23.0, v1.24.0, purge des absents v1.28.0).)* **② Indexation continue** — **PHASES 1 & 2 LIVRÉES 21/07 (v1.23.0)** : bouton **« Synchroniser »**
      par source → job durable `sync_source` qui **compare** la source à l'index et ne traite que les
      **écarts** (nouveaux / modifiés / **déplacés** / disparus / revenus).
      **Mesuré sur le NAS réel** : `/[03-W]` → 24 636 inchangés · 2 443 nouveaux ; `/[02-données]` →
      26 274 inchangés · 8 016 nouveaux. **50 910 fichiers reconnus inchangés sans un octet transféré**
      ni un appel Tika/Ollama — là où « Réindexer » rapatriait les 27 079 fichiers en SMB pour découvrir
      qu'ils étaient identiques. Les **10 459 nouveaux** sont exactement ceux qui n'apparaissaient jamais.
      **Détails** : un **déplacement** = simple UPDATE du chemin (ni transfert, ni doublon, historique
      conservé) · un disparu passe en `statut='absent'`, **jamais supprimé** · **garde-fou** : un walk qui
      ne renvoie rien alors que l'index est peuplé (partage démonté, droits perdus) **abandonne** la
      synchro au lieu de tout marquer absent · dates héritées des ex-temporaires SMB **ignorées**
      (sinon tout le corpus serait reclassé « modifié » — vérifié : `modifies=0`) · jokers SQL `_`/`%`
      **échappés** dans le préfixe (sans quoi `01_bebe` déborderait sur ses voisins). 13 tests sur le diff.
      **Corrigé au passage** : `process_file(chemin_logique=…)` — un fichier NAS **modifié** créait une
      **2ᵉ ligne** au même chemin au lieu d'une version (la détection comparait au chemin du temporaire).
      **Phase 3 LIVRÉE 21/07 (v1.24.0)** — l'indexation est désormais **vraiment continue** :
      sélecteur **« Synchro auto »** par source (désactivée / 1 h / 6 h / 24 h) + « dernière : il y a … »
      + récap du dernier diff consigné en base (`dernier_sync_recap`, une entrée par périmètre, écrit
      en un seul UPDATE JSONB car deux périmètres peuvent finir simultanément). Tick worker toutes les
      5 min ; une source déjà occupée (synchro **ou** indexation en cours) passe son tour ;
      `dernier_sync` daté **à l'enfilement** pour qu'un scan long ne déclenche pas de rafale.
      **Reste** : Phase 4 = purge assistée des `absent`.
- [x] **②quater 🔴 Bugs bloquants découverts en développant la Phase 3 (21/07, corrigés)** :
      1. **`statut='absent'` violait la contrainte `CHECK`** de `documents` — la synchro aurait
         **planté en production à la première suppression de fichier sur le NAS**. Invisible en dev
         (`absents=0` au premier passage). Contrainte élargie (init-db.sql + garde-fou idempotent).
      2. **Verrou d'avis Postgres qui FUYAIT** : `pg_try_advisory_lock` puis `commit()` **rend la
         connexion au pool** — l'`unlock` du `finally` s'exécutait sur une **autre** connexion et ne
         libérait rien. Le verrou restait pris à vie (`pg_locks` : tenu par une session `idle`).
         Conséquences : la planification renonçait **en silence** à chaque tick, et surtout la
         **reprise des jobs orphelins était sautée depuis toujours** (« déléguée à un autre worker »
         alors qu'il n'y en avait aucun) — d'où les jobs fantômes du 2 juillet. Corrigé par un verrou
         **transactionnel** (`pg_try_advisory_xact_lock`), libéré par le commit. Vérifié : la reprise
         signale enfin « nb=1 ».
- [x] **②bis 🔴 « Annuler » est INOPÉRANT sur un job en cours (découvert 21/07)** — **RÉSOLU (v1.57.6)** :
      le drapeau passe **par la base** (colonne `jobs.annulation_demandee`, posée par l'API via
      `request_cancel`, relue à chaque tick du worker par `_relire_annulations` → `ctx.cancelled`).
      Câblage complet (modèle + migration `ADD COLUMN IF NOT EXISTS` + endpoint). L'indexation
      (`sync_source`) gérait déjà l'arrêt ; **ajout de la vérif `ctx.cancelled` aux autres boucles
      longues** : `reorg_apply`, `reorg_undo`, `index_connector`, `index_wiki` (arrêt propre entre 2
      éléments, ce qui est fait est committé, résultat `annule:true`). *(Cause d'origine : `_cancel_requested`
      était un `set` en mémoire du process API → invisible au conteneur worker dédié en prod.)*
- [x] *(audit 24/11 : livré v1.26.0 : MAX_REPRISES + purge des pending fantômes (job_worker.py).)* **②ter File FIFO bouchée par des jobs fantômes (découvert 21/07)** : en dev, 18 jobs `indexation`
      du **2 juillet** (2 `running` + 16 `pending`) monopolisaient les 2 slots et repartaient de zéro à
      **chaque redémarrage** du worker → aucun job récent ne pouvait passer. → prévoir un **âge maximum**
      (job `pending` trop vieux = périmé) et un **compteur de reprises** (3 échecs de reprise = `failed`).
- [x] *(audit 24/11 : livré v1.26.0 : l'échec de l'analyse en lot est journalisé.)* **③ « Ré-analyser » : erreur affichée mais RIEN dans les logs** : l'endpoint `analyze-batch` ne logue
      **qu'en cas de succès**. **Écarté par la mesure** : la requête de sélection prend **72 ms** (pas un
      timeout SQL). ⚠️ **Diagnostic bloqué tant que ④ n'est pas fait** — et il manque le **texte exact** de
      l'erreur. → Phase 1 du plan observabilité.
- [x] *(audit 24/11 : phase 2 livrée aussi (v1.27.0 : audit_events + correlation_id, Journaux › Traçabilité).)* **④ Une vraie page Logs (debug réel et rapide)** — **PHASE 1 LIVRÉE 21/07 (v1.22.0)** :
      la prod n'est **plus aveugle**. Cause trouvée en 2 s grâce au nouveau diagnostic :
      `/opt/docflow/logs` appartenait à **root** → conteneur uid 10001 → `Errno 13 Permission denied`
      → bascule silencieuse sur stdout. Fix : `chown -R 10001:10001 logs` + restart.
      **Livré** : `logger.etat_fichier_log()` (actif/chemin/erreur) · `/logs/tail` renvoie un
      `diagnostic` (existe / taille / lisible / **aveugle** / erreur_handler / **conseil**) et
      distingue absent≠illisible≠vide · **RotatingFileHandler 10 Mo × 3** (le log montait à 261 Mo,
      778 Mo en dev = 3e « disque plein » évité) · tail **par la fin** (0,02 s vs 261 Mo en RAM) ·
      **erreurs 4xx enfin journalisées** (`StarletteHTTPException`) · **bandeau rouge** dans la page
      Logs nommant la cause. **Reste (Phase 2)** : table `audit_events` + `correlation_id`.
      *(Constat initial ci-dessous, conservé pour l'historique.)*
- [x] *(audit 24/11 : livré v1.22.0 (journal fichier, erreurs 4xx) puis v1.27.0.)* **④ (constat d'origine)** — **la prod est AVEUGLE, mesuré le 17/07** :
      `GET /api/logs/tail` → `{"lines":[],"count":0}` : **zéro log applicatif**.
      **⚠️ RECONFIRMÉ EN PROD 17/07 (soir)** : panneau *Paramètres → Logs → « Debug — log applicatif »* affiche
      **« Aucune ligne de log (fichier non configuré ?) »** — le symptôme est visible pour l'utilisateur.
      Trois causes empilées :
  - `logger.py` **bascule en silence sur stdout** si le fichier n'est pas écrivable (son propre commentaire
    prévoit le cas « conteneur non-root sur bind-mount non chown'é » — le LXC tourne en UID 10001) ;
  - `_tail()` renvoie `[]` si le fichier est **absent** → **indistinguable** de « vide » : la page Logs est
    **incapable de signaler qu'elle est cassée** (même anti-pattern que `crypto.decrypt` → retour vide muet) ;
  - les **`HTTPException` (4xx) ne sont JAMAIS loguées** (le handler global ne capte que les 500).
  - **Cible** : table **`audit_events`** (`acteur`, `action`, `cible`, `statut`, `duree_ms`, `message`,
    `detail` JSONB, **`correlation_id`** reliant UI → API → job worker) + onglet **Activité** (filtres,
    détail, timeline, « copier le rapport ») + onglet **Debug** (santé : log écrivable ? worker ? services).
    Préfigure l'auth (`acteur`). Détail + phasage : plan observabilité.

### Session 2026-07-17 — Q&R : la page « Créer » (trace demandée par l'user)

> **Q2a — « L'Aperçu, c'est pour avoir le rendu avant la création du document final ? »**
>
> **R : OUI — l'intuition de l'user était juste.** (Ma 1ʳᵉ réponse « Non » était trompeuse : on ne parlait
> pas du même « final ». **Il y a DEUX créations**, et l'Aperçu se place entre les deux.)
>
> ```text
> 1. Configurer ①②③            → panneau droit = CHECK-LIST (pas un aperçu)
> 2. Cliquer « Générer »        → l'IA rédige LE CONTENU
> 3. Le rapport s'affiche       → Aperçu · Source · Éditer
> 4. Cliquer PDF / DOCX / Wiki  → LE FICHIER FINAL est créé
> ```
>
> - « document final » = **contenu rédigé par l'IA** (étape 2) → l'Aperçu **ne peut pas** le montrer avant :
>   il n'existe pas encore.
> - « document final » = **fichier PDF/DOCX exporté** (étape 4) → **oui** : l'Aperçu montre le rendu
>   **entre 3 et 4**, pour vérifier (et corriger via « Éditer ») **avant** de produire le fichier.
>
> Le panneau a donc **deux vies** : **à vide** = check-list (`Documents : 0 sélectionné` · `Mode` ·
> `Instruction : à renseigner` + « Prochaine étape ») ; **après génération** = le résultat, avec 3 onglets —
> **Aperçu** (Markdown *rendu*, tel qu'il sortira en PDF) · **Source** (Markdown brut) · **Éditer**
> (modifiable avant export).
>
> ⚠️ **Défaut identifié** : les onglets **Aperçu/Source/Éditer s'affichent TROP TÔT** — dès l'étape 1, alors
> qu'ils ne servent qu'après génération. D'où l'attente légitime que « Aperçu » montre quelque chose tout de
> suite. → masquer les onglets tant qu'il n'y a pas de contenu **et** renommer l'état vide (cf. « À corriger »).
>
> **Q2b — « Il me faut une doc complète de la page Créer : quel bouton fait quoi, comment fonctionnent
> les sections 1/2/3 »**
>
> **R — Le principe central : la page est un parcours guidé DYNAMIQUE.** L'étape ① commande tout le reste,
> et **la numérotation est recalculée** (`num()`) selon la destination choisie. **C'est la cause n°1 de
> confusion : « la section ② » ne désigne pas la même chose d'un mode à l'autre.**
>
> **① « Que veux-tu produire ? »** — barre pleine largeur, 5 destinations (`OutputMode`) :
> `Rapport rédigé` · `Remplir un modèle` (Word .docx à trous) · `Classement / tri` ·
> `Tableau comparatif` (Excel · PDF · Word · Markdown) · `Tuto wiki`.
>
> **Puis la colonne de gauche s'adapte :**
>
> | Mode | ② | ③ | ④ |
> |------|---|---|---|
> | Rapport rédigé · Classement · Remplir un modèle · Tuto wiki | **Quels documents ?** | **Instructions** | — |
> | **Tableau comparatif** | **Candidats / Sociétés** (1 groupe = 1 candidat/contrat) | **Critères de comparaison** *(facultatifs — IA · saisie · template Excel)* | Instructions *(optionnel)* |
>
> **Depuis la v1.88.0, le template Excel n'est plus obligatoire** et le **format de sortie se
> choisit APRÈS génération** (les valeurs sont déjà extraites : changer de format ne relance pas
> l'IA). Les groupes passent AVANT les critères, parce que c'est d'eux que l'IA les déduit.
>
> **Étape « Quels documents ? » — 2 onglets** : **Parcourir** (arborescence des documents indexés, on coche
> les fichiers) · **Assistant IA** (on décrit le besoin → l'IA déduit les *pièces* et **propose** des
> documents, qui s'affichent **à droite** sous l'onglet « Proposés »).
>
> **Panneau de droite — titre adaptatif** : `Documents proposés` (retour Assistant) · `Aperçu` (check-list) ·
> `Génération en cours…` · `Résultat` · `Comparatif — progression`. La bascule **Proposés ⇄ Aperçu**
> n'apparaît **que** si l'Assistant a répondu **et** qu'aucun rapport n'est encore généré.
>
> **Boutons du résultat** (visibles **seulement** une fois le contenu généré) : **Copier** · **PDF** ·
> **DOCX** · **Wiki** (publier sur BookStack) · **Régénérer** (relance avec la sélection + le prompt
> courants) · **Effacer** (↺).
>
> **Spécificités** : en **Tuto wiki** les documents sont **optionnels** (rédaction *from scratch* possible)
> et la **publication reste manuelle**. Le bouton **Générer** est en bas de la colonne de gauche.
>
> **🔴 BUG CRITIQUE trouvé en répondant (capture étape ③/④ du 17/07) — « Modèle IA (mixtral) »** :
> **la génération échoue par défaut**. Chaîne complète :
> 1. `stores/reportStore.ts:55` → état initial **codé en dur** `model: 'mixtral:latest'` ;
> 2. `pages/ReportsPage.tsx:158` → le libellé affiche cette valeur (« Modèle IA (**mixtral**) ») ;
> 3. `pages/ReportsPage.tsx:161` → `{showModele && <ModelSelector/>}` : or **`ModelSelector` SAIT
>    s'auto-corriger** (l.29-31 : si le modèle courant n'est pas installé → bascule sur le défaut)…
>    mais il n'est **monté que si l'utilisateur déplie** le bloc, **replié par défaut** → le correctif
>    ne s'exécute jamais ;
> 4. `routers/generate.py:204` → `model = request.model or runtime_config.model_for("rapport")` :
>    la valeur envoyée par le front **écrase** la config (usage `rapport` = `Qwen3.6-35B:latest`).
>
> **Vérifié en prod le 17/07** : `default_model = llama3.1:latest`, usage `rapport` = `Qwen3.6-35B:latest`,
> et **mixtral n'est PAS dans les modèles installés** (Qwen3.6-35B · Qwythos-9B · llama3.1 · ministral-3 ·
> nomic-embed-text · qwen2.5vl · qwen3-embedding). → page fraîche + « Générer » sans toucher au réglage
> = appel Ollama sur un modèle **supprimé**. Contournement actuel : **déplier « Modèle IA »** (répare le store).
> - [x] **CORRIGÉ (17/07)** — plan : [docs/plan-fix-modele-defaut-generation.md](docs/plan-fix-modele-defaut-generation.md).
>   - **Ph.1** `reportStore.model: ''` = **« Auto »** → falsy → le backend applique `model_for('rapport')`.
>     Réaligne « Créer » sur la sémantique **déjà** en place dans Paramètres (« routage dynamique,
>     Auto = défaut ») — aucun concept nouveau.
>   - **Ph.2** *(cause racine)* : l'auto-réparation vivait dans un composant **monté conditionnellement**
>     → extraite dans **`hooks/useModeles.ts`**, appelé au montage de la **PAGE**. `ModelSelector` reçoit
>     la liste en props (une seule source) + **option « Auto »** (impossible jusqu'ici de revenir au
>     routage par usage après un choix manuel). Libellé : « Modèle IA (**Auto : Qwen3.6-35B**) ».
>   - **Ph.4** purge : table des fenêtres de contexte limitée aux modèles installés · « lourd » déduit de
>     la **taille réelle** (>20 Go) et non du NOM · placeholder · 2 docstrings · **et surtout
>     `config.py::ollama_model_default` qui pointait `mixtral`** (piège latent : install neuve sans config
>     en base → modèle inexistant) → `llama3.1:latest`.
>   - **Ph.3** garde backend **`_resoudre_modele()`** sur `/generate/report` **et** `/fill-template` via
>     `model_candidates('rapport')`. ⚠️ `/generate` **streame** → le motif *try/except → modèle suivant*
>     d'`extraction.py` **ne transpose pas** : on **valide AVANT d'ouvrir le flux**. Tolère Ollama injoignable.
>   - **Testé live** (dev, corpus réel) : `''`→Qwen3.6-35B · `None`→Qwen3.6-35B · `mixtral` (mort)→
>     Qwen3.6-35B **+ warning loggé** · `llama3.1`→respecté. Front : 18/18 sur les tests touchés
>     (leurs fixtures figeaient `mixtral` = elles encodaient le bug) ; 23 échecs restants **pré-existants**.
>
> **À corriger (issu de ces questions)** :
> - [x] **Masquer les onglets Rendu/Source/Éditer tant qu'aucun contenu n'est généré** — **DÉJÀ FAIT**
>       (`ReportPreview.ongletsDispo` : à vide seuls « Récapitulatif » + « Historique »).
> - [x] **Renommer « Aperçu » à vide** → **« Récapitulatif »** — **fait (v1.58.2)** : l'onglet et le titre du
>       panneau affichent « Récapitulatif » tant qu'aucun contenu n'a été généré (redeviennent « Aperçu »
>       une fois le rapport prêt). `ReportPreview` + `ResultPanel`.
> - [x] **Numérotation dynamique déroutante** — **fait (v1.59.4)** : plus de numéro sur les étapes
>       (le titre porte le nom, la pastille devient un repère neutre) → « ② » ne désigne plus tantôt
>       les documents tantôt un template. `Step` + `ReportsPage`.
> - [x] **Doc utilisateur de la page « Créer »** *(livré 17/07)* — **choix user : BookStack**. Publiée via
>       l'API (`POST /api/bookstack/publish`) dans **Matotheque - Guide d'utilisation → Utilisation**
>       (livre 162, chapitre 163) → **page 171** : <https://wiki.agesti.fr/link/171>. Couvre le principe
>       des étapes dynamiques, le déroulé en 4 temps (config → générer → Aperçu/Source/Éditer → export),
>       le réglage « Auto » du modèle, tous les boutons, et une FAQ reprenant les questions posées ici.

### Session 2026-07-16 — Sources : renommer, explorer, annuler l'indexation

- [x] **✏️ Renommer / modifier une source** *(retour user : « je ne peux pas renommer nas-mato TOM »)* :
      le backend savait déjà le faire (`PUT /sources/{id}` + `sourcesApi.update`) mais **l'UI n'avait pas
      de bouton** — seulement Explorer/Indexés/Supprimer. Ajouté : bouton **✏️ Modifier** sur chaque source
      → formulaire pré-rempli (mot de passe vide = inchangé), `SourcesManager` gère création **et** édition.
- [x] **🔒 « Aucun partage » alors que les identifiants sont bons** *(retour user : « je ne peux pas explorer
      le partage »)* : cause = le mot de passe SMB stocké **ne se déchiffrait plus** (clé Fernet différente de
      l'enregistrement, cf. déploiement prod avec index migré) et `crypto.decrypt` **retourne `""` sans lever**
      → connexion avec **mot de passe vide** → le NAS n'expose aucun partage, **en silence**. Fix : garde
      `_secret_clair` (routers/sources) qui **détecte** le secret illisible et renvoie un **message clair**
      (« re-saisis le mot de passe ») sur `shares`/`browse` ; même garde dans `handler_indexation` (le job
      échoue proprement au lieu d'indexer à vide). **Correction utilisateur = re-saisir le mot de passe** via
      le nouveau bouton Modifier. *(En dev les identifiants se déchiffrent → 20 partages listés, code OK.)*
- [x] **⏹️ Arrêter une indexation en cours** *(retour user)* : l'indexation tournait comme tâche durable
      annulable, mais `handler_indexation` **ne regardait jamais `ctx.cancelled`** → « Annuler » passait le job
      `cancelled` sans stopper la boucle. Fix : la boucle miroir teste `ctx.cancelled` → `task.cancel()` + coupe
      la barre ; `_index_*` rend déjà la main entre chaque fichier donc l'annulation s'y propage. Testé (arrêt
      à 10/100). ⚠️ l'**énumération initiale** de l'arbre (thread `walk_files`) reste non interruptible.

### Session 2026-07-14 — Wiki lisible/indexé + GED par pertinence

- [x] **🐞 Worker — cache runtime_config périmé après un changement UI** *(constaté 14/07 · corrigé v1.14.0)* : la config
      (URLs, tokens) est mise en cache **par processus** ; `set_many` (API) ne mettait à jour QUE le cache du
      backend, pas celui du **worker** → les jobs du worker (index_wiki, indexation, enrich…) utilisaient
      l'ancienne valeur jusqu'à `docker compose restart worker`. **Fix livré** : le worker **recharge
      `runtime_config.load()` avant chaque job** (`job_worker._run`, best-effort) → plus besoin de redémarrer
      le worker après une modif de config dans l'UI.
- [x] **Une sonde lente ne met plus tous les voyants au rouge** *(v1.132.0 · 09/10)* : Voxtral arrêté →
      sonde de transcription de 30 s (3 chemins × 10 s) = délai du client web → en-tête tout rouge.
      Sonde raccourcie (abandon au premier refus) et plafond de 6 s par sonde dans `/system/services`.
- [x] **Clic droit sur un dossier de « Parcourir » → synchroniser / réindexer CE dossier** *(v1.132.0 ·
      09/10)* : `POST /sources/perimetre` retrouve la source d'après le chemin et enfile UN job
      (anti-doublon).
- [x] **Tika 4 : texte lu, charge maîtrisée, version épinglée** *(v1.132.1 – v1.132.2 · 09/10)* : clé
      `tk:content` lue, 473 documents rattrapés depuis leurs métadonnées ; une extraction à la fois,
      10 min de délai, pas de renvoi sur délai dépassé ; `apache/tika:4.0.0-full`.
- [x] **Surveiller un dossier plutôt que tout le NAS** *(v1.133.0 · 09/10)* : `sources.sync_dossiers`,
      case « Surveiller » + fréquence dans « Dossiers indexés », repère vert commun aux arbres.
- [x] **Les copies de fichiers sont reconnues une fois pour toutes** *(v1.133.0 · 09/10 · plan :
      [docs/plan-copies-reconnues.md](docs/plan-copies-reconnues.md))* : fiche liée par
      `documents.doublon_de`, sans Tika ni IA ni embeddings ; recherche et « Relancer l'IA » les
      ignorent ; texte plafonné à 800 000 caractères. Fin des 6 692 « nouveaux » et des 58 échecs
      par synchro.
- [ ] **Zone de dépôt `[GED]`** (déposer, « Supprimer les données », « Classer les données ») — plan
      émis le 09/10, en attente de trois réponses (emplacement des boutons, indexation immédiate).
- [ ] **Connecteur OpenPlaud + tuile « Transcription audio »** — API de lecture d'OpenPlaud vérifiée
      le 09/10 (mp3, clé personnelle) ; en attente de la clé et du choix reprise / retranscription.
- [x] *(audit 24/11 : livré v1.164.0 : paquets de 32 via /api/embed (embedding_service.py).)* **Embeddings par lots** : un morceau à la fois coûte ~11 s quand le GPU est partagé (40 min
      pour un rapport de 200 pages). À mesurer avec `/api/embed` avant de changer.
- [x] *(audit 24/11 : livré v1.133.1 : contrôle toutes les minutes (useMiseAJour.ts).)* **Bandeau de mise à jour** : contrôle toutes les 5 min → 1 min (demandé le 09/10, non tranché).
- [x] **🟢🟠🔴 Voyant services 3 états (occupé vs éteint)** *(livré v1.14.0 · 14/07)* : le Header distingue
      **🟢 disponible** · **🟠 occupé** (joignable mais lent = Ollama/n8n en pleine tâche) · **🔴 injoignable**
      (PC/conteneur éteint). Backend `system._etat_service` (connect-error→down, timeout→busy, <400→ok) ;
      `services()` renvoie `etat` pour ollama/n8n, `StatusDot` colore vert/ambre/gris/rouge.
- [x] **☁️ Connecteurs cloud — champs OAuth dans Paramètres** *(livré v1.14.0 · 14/07)* : nouvelle section
      **« Connecteurs cloud (Drive / Dropbox) »** — saisie `client_id`/`client_secret` (Google Drive) et
      `app_key`/`app_secret` (Dropbox), **secrets chiffrés en base** (`SECRET_KEYS`). Prépare le branchement
      du flux OAuth + des connecteurs (cf. « Connecteurs de sources externes » plus bas). ⚠️ rien n'est encore
      envoyé — seule la saisie des identifiants est livrée.
  - [x] **Rapatrié dans « Sources & indexation »** *(17/07 · retour user)* : la section autonome est
        supprimée. **Raison** : un compte connecteur = une ligne `Source` côté backend (déjà le cas du
        connecteur Synology) → sa place est avec les autres sources. La page était rangée par
        **intégration** (Wiki, HuggingFace, Connecteurs) au lieu de la **tâche utilisateur**
        (« d'où viennent mes fichiers ? »). Les 4 sous-blocs de Sources & indexation (Import direct ·
        Sources de fichiers · Connecteurs cloud · Dossiers indexés) sont désormais des
        `CollapsibleSection` en **accordéon — un seul bloc ouvert à la fois** (chacun porte un
        formulaire différent → lisibilité). `SETTINGS_SECTIONS` gagne un champ `mots` et
        `sectionMatch` cherche titre **+** mots-clés → « drive »/« dropbox »/« oauth » restent
        trouvables par la recherche de sections malgré la disparition du titre.


> Plan détaillé : [docs/plan-wiki-livres-ged-pertinence.md](docs/plan-wiki-livres-ged-pertinence.md).
> Décisions (Q/R) : ouverture livre = **lecture intégrée + BookStack** · indexation = **1 doc/page** ·
> maquette GED = **Livres épinglés + tranches repliables** (validée) · ordre **①→②→③**.

- [x] **① Wiki — Liste des livres (page + couvertures)** *(livré v1.12.0 · 14/07)* : nouvelle page `/wiki/livres` (grille +
      miniatures de couverture **proxifiées**) + lecture intégrée `/wiki/livres/:id` (sommaire + rendu de
      page + bouton « Ouvrir dans BookStack ↗ »). Backend `routers/wiki.py` (books/pages/cover) + extension
      de `bookstack_service`. Sidebar : sous-menu **« Liste des livres »**.
- [x] **② Wiki — Indexation des livres (cherchables)** *(livré v1.12.0 · 14/07)* : handler `index_wiki` — **1 document par page**,
      `categorie='livre'` forcée, embeddings ; **idempotent** (`updated_at` BookStack), supprime les pages
      retirées. Bouton **« Indexer le wiki »**. Les pages remontent dans la GED sous la section Livres.
- [x] **③ GED — refonte par pertinence (sections repliables)** *(livré v1.13.0 · 14/07)* : « Grouper par : **Pertinence** » →
      📚 **Livres épinglés** · 🟢 100-80 · 🟡 80-50 · 🟠 50-30 · 🔴 30-0 · 📄 **Tous**. ⚠️ tranches sur
      **cosinus absolu** (pas le % normalisé-par-max, qui vaut toujours ~100 pour le top) → **recoupe** le
      « seuil de pertinence » (Session 02/07) : livrer idéalement avec la même normalisation.
  - [x] **Carte « livre » distincte** *(v1.14.0 · 14/07)* : un résultat wiki (`chemin=wiki://…`) porte un `wiki_url` →
        la carte affiche **« Ouvrir dans le wiki ↗ »** (au lieu d'Aperçu/Download du fichier) + Fiche.
  - [x] **Aperçu des documents proposés (Assistant « Créer »)** *(v1.14.1 · 14/07)* : bouton **👁 Aperçu**
        sur chaque proposition (même modale que la GED) → ouvrir le fichier avant de le cocher.
- [x] **④ Recherche « Assistant IA » dans la GED** *(livré v1.15.0 · 14/07 · retour user « la recherche IA de Créer devrait être aussi dans la GED »)* :
      bascule **Simple / Assistant IA** dans la barre GED. En mode Assistant, la phrase en langage naturel
      (« trouve les factures EDF ») passe par `assistantApi.pieces` (même moteur que Créer) → **pièces déduites +
      fichiers regroupés par pièce**, cartes avec **Aperçu / Fiche IA / Télécharger** + sélection. La GED devient
      le **hub unique** (recherche hybride *ou* assistant). Réutilise `DocumentPreview`/`DocumentCard`.

### Session 2026-07-02 — pertinence de la recherche

- [x] **🔎 Recherche : seuil de pertinence + « aucun document / afficher quand même »** *(livré &
      validé sur le corpus NAS le 16/07 · plan : [docs/plan-recherche-pertinence-seuil.md](docs/plan-recherche-pertinence-seuil.md))* :
      répond au retour user « les résultats ne me semblent pas pertinents ; en cas de doute je préférerais
      "pas de document" + un bouton pour afficher tout de même les fichiers proposés ».
  - **Cause** : le score affiché (%) est **normalisé par le meilleur du lot** → le top vaut toujours
    ~100 %, même mauvais. Mesure absolue = **similarité cosinus brute** (`1 - distance`, avant `/max`).
  - **Livré** : nouveau `services/pertinence.py` — gate à DEUX niveaux `pertinent = (cos ≥ HAUT) OU
    (cos ≥ BAS ET match full-text)`, partagé par `GET /api/search` **et** l'Assistant (`assistant.py`).
    La réponse expose `nb_pertinents`/`nb_masques`/`seuils` + par doc `pertinence`(cosinus 0-100)/
    `pertinent`/`etiquette`. **Pertinents triés en tête** (sinon la page 1 filtrée pouvait être vide).
    Front (`GEDPage`) : **état vide « Aucun document pertinent » + bouton « Afficher quand même »**
    (aucun re-fetch), bandeau d'avertissement, **étiquette Élevée/Moyenne/Faible** à la place du %.
    Bypass `inclure_non_pertinents=true` (filet). 43 tests backend (dont les 8 requêtes témoins).
  - **⚠️ Re-calibration NAS (16/07) — le point clé** : sur le vrai corpus (**56 k docs**) le plancher
    cosinus de `qwen3-embedding:8b` est **bien plus haut** que sur les 520 docs dev (icônes/zips ~0.62-0.65
    sur n'importe quelle requête, vs ~0.51 en dev). Deux corrections mesurées : (a) on **mesure** le
    cosinus des candidats trouvés lexicalement mais hors du top sémantique (au lieu de les accepter sur
    le seul match de mots — ce qui faisait remonter thèses/guides sur « dossier de mariage ») ;
    (b) **`SEUIL_BAS` monté 0.60 → 0.65**. Résultat : « recette »/« mariage » → **0 pertinent** (état vide) ;
    « facture »/« contrat »/« attestation » gardent leurs bons résultats. Seuils **configurables en base**
    (`search_cos_haut`/`search_cos_bas`) — testé live. 100 % local.
  - [x] **Phase 3 — curseur « Exigence : souple ↔ stricte »** *(livré 16/07)* : Paramètres →
        section « Recherche & pertinence » → curseur à 5 crans (Très souple → Très stricte) mappant
        sur les 2 seuils cosinus (`search_cos_haut`/`search_cos_bas`). Cran « Équilibré » = calibration
        NAS par défaut ; détection « Personnalisé » si les seuils en base sortent des crans ; bouton
        « Rétablir l'équilibré ». Auto-enregistrement immédiat (effet recherche + Assistant).
  - [x] *(audit 24/11 : livré v1.38.0 (embedding_small 1024d + HNSW, 41 s → 4 ms) et v1.40.0 (index GIN).)* **Reste optionnel** : **perf** — la recherche sémantique reste lente (~20 s sur 56 k docs, dominée
        par le scan pgvector) → recoupe l'optim Assistant + un cache d'embedding de requête est déjà en place.
  - Recoupe `[ref] Fonctionnement de la recherche` (ci-dessous) et Phase 1 « Valider la recherche
    hybride ; ajuster la pondération si besoin ».

### Session 2026-07-01 — retours sur l'usage post-tâches durables

- [x] **Barre de sélection collée en haut** : la barre d'actions de masse (GED) passe de
      flottante en bas (`fixed bottom-4`) à **`sticky top-0` pleine largeur** dans la liste —
      reste visible au défilement, sans recouvrir la recherche. (`GEDPage.tsx`)
- [x] **Mini-barre de progression dans le Header** : le widget « Tâches » affiche une fine
      barre + % de la tâche en cours **sans ouvrir le menu**. (`JobsIndicator.tsx`)
- [x] **Bouton IA sur les médias + action groupée** : fiche média → **« Forcer l'analyse »**
      (re-extraction Tika + IA, durable ; message clair si fichier distant). Paramètres →
      Maintenance → **« Relancer l'IA (N) »** en lot sur les documents extraits mais non
      enrichis (`POST /documents/reenrich-batch`). (`DocumentCard.tsx`, `SettingsPage.tsx`)
- [x] **Sections Paramètres indépendantes repliables** : la carte fourre-tout « Système & IA »
      est éclatée en 5 cartes autonomes (Statistiques · Maintenance · Services & modèles IA ·
      Wiki BookStack · À propos), chacune pliable/dépliable. (`SettingsPage.tsx`)
- [x] **Wiki BookStack — 2 actions distinctes dans la sidebar** :
      1. **« Publier »** (ex-« Wiki », route interne `/wiki`) = créer/publier un document vers le
         wiki **depuis Matothèque** (renommé + icône Upload pour lever la confusion).
      2. **« WIKI ↗ »** 🆕 = lien **externe** qui ouvre l'**UI BookStack dans un nouvel onglet**
         (`<a target="_blank">`, URL = `bookstack_url` de la config). Si non configuré → renvoi
         vers Paramètres. 100 % frontend (`Sidebar.tsx`). (NOTE utilisateur 01/07)
- [x] *(audit 24/11 : phases 1 et 2 livrées (job analyze, _ocr_fallback, compteurs de maintenance).)* **« Forcer l'analyse » d'un média/doc sans texte — fetch SMB SANS doublon** *(planifié,
      plan détaillé : [docs/plan-analyse-media-smb.md](docs/plan-analyse-media-smb.md))* :
      un mécanisme durable **« Analyser le contenu »** qui, pour un média catalogué ou un doc
      extrait **au texte vide** (local ou SMB), récupère le fichier (**fetch SMB → temporaire
      éphémère**), extrait (Tika ; OCR/vision en phase 2), **met à jour le document EXISTANT**
      (⚠️ **aucune nouvelle entrée, aucun fichier conservé → zéro doublon**) puis **supprime le
      tmp**. Inclut : `analyze_existing`, résolution local/SMB, job `analyze`, endpoints
      unitaire + batch (`scope=media|empty|all`), reformulation Maintenance (« Ré-analyser les
      documents sans texte » vs « Relancer l'IA »), et **correctif barre de progression sur
      gros lots** (widget Tâches aveugle au-delà de 20 jobs → agrégat + priorité aux `running`).
      Phase 1 = Tika ; Phase 2 = OCR glm-ocr / vision llava (rejoint le connecteur Scanner).
  - [x] **Phase 1 (Tika) — livrée & validée e2e** : `analyze_existing`, handler `analyze`,
        `_resoudre_fichier` (local | `smb://` → `fetch_to_temp`), endpoints unitaire + batch +
        `GET /documents/maintenance/counts`, UI (fiche « Forcer l'analyse » ; Paramètres
        « Ré-analyser sans texte (N) » + compteur « Relancer l'IA » corrigé ; mini-barre priorise
        les `running`). **Test réel** : média SMB `catalogued→extracted`, **total docs inchangé
        (zéro doublon)**, vrai hash, **tmp nettoyé**. (`ok:false` sur une image sans texte = normal, cf. Phase 2.)
  - [x] **Phase 2 (OCR/vision) — livrée & validée e2e** : quand Tika ne rend aucun texte,
        `_ocr_fallback` envoie l'**image** (ou chaque page **PDF rastérisée** via pymupdf,
        plafond 10 p.) au modèle vision **glm-ocr** (`ollama.generate(images=[…])`). Filtre
        anti-bruit robuste (sentinelle « (aucun texte) » répétée → vide). **Test réel** :
        scan `AttestationassurCBC.pdf` → texte OCR extrait + `enriched` ; photo → vide (plus de
        faux enrichissement) ; PDF corrompu → échec gracieux ; **zéro doublon** ; tmp nettoyé.
        ⚠️ Nécessite `pymupdf` (ajouté à requirements → **rebuild image** pour la prod ; en dev
        installé à chaud). Qualité OCR variable selon le scan (glm-ocr léger). llava (description)
        non branché pour l'instant.
- [x] **🔒 Confidentialité 100% local — garde-fou sorties Internet** *(règle stricte : toute
      sortie réseau = confirmation + zéro fuite de données)* : (1) **aucun appel réseau au
      chargement** (Paramètres ne sonde plus le registre à l'ouverture) ; (2) **modal de
      confirmation** avant chaque action réseau (vérif MAJ modèles, téléchargement/MAJ modèle),
      rappelant qu'**aucun document/tag/résumé/nom de fichier** n'est envoyé ; (3) **section
      repliable « Demandes Mise à jour internet »** qui **centralise** toutes les actions à accès
      Internet. **Audit code** : seul appel web public = `registry.ollama.ai` avec le **nom du
      modèle** uniquement ; `ollama pull` = téléchargement entrant ; ClamAV = base virale (auto,
      hors UI). **Aucune donnée utilisateur ne sort.** (`SettingsPage.tsx`)
- [~] *(audit 24/11 : identifiants, catalogue et installation livrés ; reste : pull des modèles gated.)* **Connecteur HuggingFace** *(plan : [docs/plan-connecteur-huggingface.md](docs/plan-connecteur-huggingface.md))* :
  - [x] **Stockage des identifiants (livré)** : section « HuggingFace 🤗 » dans Paramètres —
        **token API** + **identifiant** + **mot de passe**, secrets **chiffrés (Fernet)** et
        **masqués** en lecture (pattern BookStack). **Stockage local**, aucune requête réseau.
        Validé : token → `enc::` en base, masqué en lecture. (`runtime_config`, `system.py`,
        `SettingsPage.tsx`)
  - [~] *(audit 24/11 : recherche avec jeton faite (après confirmation) ; reste : `ollama pull hf.co/…` d'un modèle gated part sans jeton.)* **Usage réseau HF (à cadrer)** : recherche/pull de modèles gated via l'API HF côté
        backend. ⚠️ Ollama tourne sur l'hôte → le token stocké ne suffit pas seul au pull gated.
        Toute requête HF devra passer par « Demandes Mise à jour internet » + confirmation.
  - [x] *(audit 24/11 : livré : page /huggingface (HuggingFacePage.tsx, routers/huggingface.py).)* **Page « Catalogue HuggingFace » (tuiles)** *(plan :
        [docs/plan-catalogue-huggingface.md](docs/plan-catalogue-huggingface.md))* : nouvelle page
        explorant le hub HF en **cartes**, modèles **≤ 2 ans ET maintenus**, **regroupés par
        catégorie/fonction** (LLM · embeddings · vision/OCR · audio), avec **date de mise en ligne**
        + **dernière MAJ**, badge **« maintenu »**, **😈/officiel** (heuristique), gated, popularité,
        bouton **« Installer »** (gguf → `ollama pull`). ⚠️ Sortie Internet → **confirmation** +
        rattachée à « Demandes Mise à jour internet », **zéro donnée doc envoyée**. Phasage :
        (1) backend catalogue+filtres, (2) page+tuiles+badges, (3) installation via Ollama.
- [x] **Catalogue HuggingFace (page tuiles) — livré** : page `/huggingface` (garde-fou d'entrée,
      onglets catégorie, filtres officiel/😈/**installé**, tri) ; clic carte → modal (résumé **FR
      généré par l'IA locale**, licence, badges) ; **bouton Installer** (`ollama pull hf.co/<id>`,
      barre de progression + confirmation) + **commande PowerShell** copiable. Backend
      `routers/huggingface.py` (catalogue + détail, cache, token). (Phases 1-3)
- [x] **Routage dynamique du LLM par usage — livré & validé** *(plan :
      [docs/plan-routage-llm-usage.md](docs/plan-routage-llm-usage.md))* : config `usage_models`
      (JSON) + `runtime_config.model_for(usage)` (override par usage > défaut runtime, remplace le
      défaut env → corrige l'appel à un modèle supprimé) ; câblé sur rapport/enrichissement/
      embeddings/vision/résumé-HF ; UI « 💡 Modèle par usage » (sélecteurs éditables + reco locale).
      Validé : enrichissement routé vers le modèle configuré (logs `modele=ministral-3:14b`).
- [x] **Page Administration — liens externes (Médical / Gouv…) — livré** : page `/admin`, **sections
      pliables** par catégorie (Médical → Doctolib, Mon espace santé ; Gouv → Impôts, ANTS…), liens
      en nouvel onglet ; **gestion dynamique** dans Paramètres → « Administration — liens »
      (ajouter/retirer). Stockage config JSON `admin_links` (pas de nouvelle table). Sidebar + route.
  - [x] **Catalogue de services publics à activer (interrupteur)** *(livré 16/07)* : sous l'éditeur,
        une liste repliable de ~19 services officiels (*.gouv.fr : Service-Public, Impôts, ANTS,
        FranceConnect, Légifrance, Mon Compte Formation, ANTAI, Géoportail, Cadastre… + Ameli / Mon
        espace santé). Chaque ligne = un **interrupteur** : activer ajoute le lien, désactiver le retire.
        Détection par **hôte normalisé** → un service déjà présent (ex. Impôts) s'affiche activé.
  - [x] **Catalogue piloté par config + vérification des liens** *(livré 16/07)* : le catalogue vient
        désormais de la config backend `admin_catalogue` (`GET /system/admin-catalogue`) → **rechargeable /
        extensible sans rebuild** (bouton « Recharger », repli local si hors-ligne). Bouton **« Vérifier
        les liens »** (`POST /system/admin-links/verifier`) : sonde chaque site (HEAD, GET en secours) et
        classe **OK / Déplacé (→ « Appliquer » la nouvelle URL) / Supprimé / Injoignable**. C'est une
        **sortie réseau** → passe par la confirmation « Demandes Mise à jour internet » et **n'envoie que
        les URLs**. Découverte auto de *nouveaux* sites non faisable hors-ligne ; les redirections
        cross-domaine (ex. Pôle emploi → France Travail) et domaines morts sont bien détectés.
- [x] **Classification modèles officiel/😈 PERSISTÉE — livré** : table `model_meta` {name, classe} ;
      la vérif registre (check_updates) enregistre `officiel`/`uncensored` (update=null = hors
      registre → uncensored), garde anti-erreur-réseau ; `/system/models` renvoie `classe`
      (persistée, sinon fallback nom). Badge liste + sélecteur basés sur `classe` (plus d'heuristique
      client). *« On a déjà l'info » — validé : Qwen3.6-35B → uncensored persisté.*
- [x] *(audit 24/11 : livré : purge des tâches (/jobs/purge, 365 j), page Journaux (Activité, Traçabilité, Debug).)* **Historique des tâches + purge + page « Logs »** *(NOTE utilisateur 01/07 ; plan :
      [docs/plan-logs-historique.md](docs/plan-logs-historique.md))* : conserver l'historique des
      tâches (`jobs`) ; **purge sur demande** via **fenêtre de confirmation** (tout / **> 365 jours**,
      jamais les pending/running). **Section « Logs » dans Paramètres** → **page `/logs`** avec
      **sections pliables** : **Activité** (qui fait quoi — jobs), **Journal** (que s'est-il passé),
      **Debug** (tail `GET /api/logs/tail`). Phasage : (1) purge + Activité + Debug ; (2) journal métier.
- [x] *(audit 24/11 : livré v1.33.0 (page Liens, document_links) et v1.36.0 (« Documents liés » dans la fiche).)* **Lier des documents entre eux (ex. bon de commande ↔ facture)** *(NOTE utilisateur 01/07)* :
      « retrouver le BC et la facture qui correspondent et les lier ». **Approche recommandée =
      HYBRIDE** :
  1. **Extraire une référence** (n° de commande/dossier, + montant, fournisseur, dates) à
     l'enrichissement → stockée sur le doc (champ dédié / metadonnees_ia).
  2. **Section « Documents liés » dans la fiche** : affiche les docs partageant la **même référence**
     + des **suggestions de rapprochement** (même n° / même montant / dates proches / même
     fournisseur) **à confirmer** (validation humaine → évite les faux liens).
  3. Stockage des liens validés en base (table `document_liens` : source, cible, type
     « facture-de / commande-de », score). Recherche « trouve le doc lié » via ces liens.
      À cadrer dans un plan dédié.
- [x] *(audit 24/11 : livré v1.39.0 (services/connectors/remarkable.py) — jamais validé sur un vrai compte.)* **Connecteur reMarkable** *(NOTE utilisateur 01/07 — pour plus tard)* → **repris et
      développé le 27/11/2026** dans l'épic « Menu REMARKABLE » (chantiers cadrés) :
      [docs/plan-remarkable.md](docs/plan-remarkable.md). Le cloud n'y est plus qu'un repli.
- [x] *(audit 24/11 : livré autrement en v1.37.0 : transcription par un serveur compatible OpenAI (Voxtral via le proxy 8012).)* **Connecteur openplaud (transcription audio via Voxtral)** : ajouter dans Paramètres une
      **URL openplaud** (service de transcription audio existant) pour que Matothèque envoie les
      **fichiers audio** à transcrire via **Voxtral** — évite de recréer une connexion Voxtral
      côté Matothèque. Flux cible : média audio catalogué → « Transcrire » → openplaud → texte
      → indexation/enrichissement GED. À cadrer comme un **service configurable** (comme Tika/n8n),
      secret chiffré si besoin. *(NOTE utilisateur 01/07)*
- [x] *(audit 24/11 : livré v1.103.0 : page « Scans » (boîte à scans, profils), docs/setup-scanners.md.)* **Import depuis le scanner (Epson) → GED** : ouvrir le dossier de scan
      (`Scans_Epson` sur le NAS `\\192.168.42.200`), afficher un **aperçu** de chaque scan,
      puis **importer dans la GED avec des tags**. Flux : lister le répertoire scanner →
      prévisualiser (image/PDF) → valider + tagger → indexation GED. À cadrer comme un
      **connecteur « Scanner »** (source dédiée ou action d'import). *(NOTE utilisateur 01/07)*
- [x] *(audit 24/11 : livré v1.57.7 / v1.59.5 ; la fiche document recharge à chaque ouverture (DocumentCard.tsx).)* **Rafraîchir la page/les données à l'ouverture d'un menu** — **widget « Tâches » (v1.57.7)** :
      `poll()` immédiat à l'ouverture ; **GED (v1.59.5)** : liste rafraîchie au retour de focus
      (page 1 / groupes), + rechargement au montage à la navigation. **Reste éventuel** : fiche
      document → refetch à l'ouverture. *(NOTE utilisateur 01/07)*
- [x] **« Indexations actives » → « Dossiers indexés »** : section renommée, liste les **racines
      indexées par source** (compteur de docs) avec bouton **« Gérer »** qui déplie l'arbre inline
      (cases à cocher + retirer de l'index, réutilise `IndexedFolders`). La surveillance auto
      (dossiers scannés) reste affichée **seulement si** des dossiers sont surveillés.
      (`IndexedSourcesSummary.tsx`)
- [x] **🔴→✅ Indexation média raisonnée (corrigé)** : les **médias (images/audio/vidéo)** sont
      désormais **catalogués par métadonnées** (nom/taille, `statut='catalogued'`) **sans
      téléchargement ni Tika/IA/embeddings** ; les **documents** gardent le pipeline complet.
      `MEDIA_EXTENSIONS`, `ExtractionService.catalogue_media`, `walk_files` renvoie la taille,
      contrainte `documents_statut_check` étendue (garde-fou au démarrage + init-db.sql).
      Validé en conditions réelles : ré-index `home` → **3576 médias `catalogued`** (texte vide,
      sans fetch) + **143 docs `enriched`** (pipeline complet). Dossiers système Synology
      (`#recycle`/`@eaDir`/`#snapshot`) exclus du parcours SMB.
  - [x] **Nettoyage de l'existant** : purge des 9318 docs SMB ingérés en lourd + ré-indexation
        propre de `home` (médias re-catalogués léger). Fait.
  - [x] *(25/11 : v1.225.0 — `smb_service.FluxFichiersSMB` : l'indexation traite chaque fichier dès que le parcours le voit ; barre « N traité(s) sur M trouvé(s) » puis % ; la synchro garde la liste complète, voulu.)* **Indexation incrémentale / progression** : la walk SMB est **monolithique** (énumère
        tout l'arbre avant d'insérer → plusieurs minutes sans feedback sur un gros `home`).
        À streamer (insérer au fil du parcours) + barre de progression.
  - [x] **Barre de progression d'indexation dans Paramètres → Dossiers indexés** — ✅ livré :
        `GET /sources/{id}/progression` (tracker mémoire : phase `enumeration`→`indexation`,
        total + fait) sondé toutes les 2,5 s par `IndexedSourcesSummary` → **barre + « X / Y »**
        par source (indéterminée pendant l'énumération, % ensuite). La source en cours apparaît
        même à 0 doc ; le compteur se rafraîchit à la fin. Validé (en_cours/phase/total/fait).
- [x] **GED parcourable par défaut** : la page ouvre directement sur la **liste des documents**
      (mode parcourir) ; les clics **catégorie/tag** du rail **filtrent la liste sans requête**
      (bandeau « Filtré : … ✕ ») ; la recherche bascule en mode résultats, « Tout afficher »/✕
      reviennent à la liste. (`quickFilter` dans GEDPage + prop `filter` d'AllDocumentsView)
- [x] **Page Rapports — écarts vs cahier des charges comblés** :
  - [x] **multi-sélection Shift+clic** (sélection de plage) dans le picker (`selectMany`)
  - [x] indicateur **tokens / temps estimés** (`GenerationEstimate`) + alerte troncature si > fenêtre modèle
  - [x] bouton **« Régénérer »** dans la barre d'outils du résultat
  - [x] picker Rapports **n'affiche plus les médias catalogués** (filtre backend `texte=true`)
  - [x] colonne gauche en **liste plate** : re-scopée et **clôturée** — le picker plat (+ « Sources »)
        remplace l'« arborescence de dossiers surveillés » du plan initial (décision validée).
- Clarifications (pas un bug) : l'**arbre des dossiers indexés** = bouton **« Indexés »** sur la
  source ; l'indexation SMB est un **traitement one-shot** qui alimente la GED + cet arbre.

### Session 2026-06-27 — idées UI GED — **presque tout livré** (reste : statut de « Remplir un modèle »)
- [x] **Rapports — RÉSULTAT dynamique** (retour user) : la colonne RÉSULTAT affiche, avant
      génération, un **récap « Votre rapport »** (✅/⬜ Documents N · Mode · Instruction) + une
      **« Prochaine étape »** contextuelle, au lieu d'un placeholder statique. Fait.
- [x] **Rapports — colonne « Documents du rapport » clarifiée** (retour user « je ne comprends pas
      l'intérêt ») : renommée + sous-titre « Cochez les fichiers à analyser, ou laissez l'Assistant
      les proposer ». Reste optionnel (c) : repenser le flux (sélection GED → « Utiliser dans un
      rapport » → la colonne devient un récap repliable). **À trancher si on va plus loin.**
- [x] **Rapports — refonte complète en PARCOURS GUIDÉ (stepper)** (retour user 29/06 « je ne m'y
      retrouve pas du tout, repropose la présentation ») : remplace les 3 colonnes + empilement
      d'accordéons de même poids par une **colonne d'étapes numérotées** (① Que produire ·
      ② Quels documents · ③ Instructions · ④ Générer) + **résultat en grand à droite**. Améliorations :
  - [x] le **Mode** (libre/template/classement/comparatif) devient la **1ʳᵉ décision**, la suite s'adapte ;
  - [x] **fusion** des 2 façons de choisir les documents (ancienne colonne gauche + Assistant central)
        en **une seule étape « Quels documents ? »** à 2 onglets : **Parcourir** / **Assistant IA** ;
  - [x] **Modèle IA** rétrogradé en **réglage avancé replié** (sous les Instructions) au lieu d'être en avant ;
  - [x] étapes **conditionnelles au mode** (ex : Template Excel + Candidats en Comparatif), numérotées
        dynamiquement ; nouveau composant réutilisable `components/reports/Step.tsx` (pastille + trait de liaison).
  - [x] **Étape ① — libellés explicites** (retour user « les boutons ne sont pas explicites ») :
        `Rapport rédigé` (synthèse/analyse libre), `Remplir un modèle` (Word .docx à trous),
        `Classement / tri`, `Tableau comparatif` (candidats/sociétés Excel) — descriptions reformulées.
  - [x] **Étape ② — picker documents DYNAMIQUE** (retour user « il n'y a pas tous les fichiers indexés ! ») :
        le picker chargeait `page_size=50` et filtrait seulement ces 50 → **seuls 50 docs visibles sur 3752**.
        Corrigé : **recherche débouncée côté serveur** (param `q` backend, ilike sur le nom) sur **tous** les
        indexés porteurs de texte, `page_size=100` (plafond backend), + **compteur « X sur N »** et invite à
        affiner quand la liste est tronquée. `documentStore.fetchDocuments` accepte désormais `page_size`.
  - [x] **Étape ② — « Parcourir » en ARBORESCENCE** *(retour user 16/07 · **livré 16/07** · plan :
        [docs/plan-picker-arborescence-creer.md](docs/plan-picker-arborescence-creer.md))* : la **liste plate**
        (`FileExplorer`) est remplacée par un **arbre de dossiers** dont les **feuilles sont les fichiers
        cochables** (→ `documentStore.selectedIds`). Backend `GET /documents/tree` (lazy par dossier ;
        `flat=true` = tous les fichiers sous un préfixe → « tout cocher le dossier ») testé sur le corpus NAS
        (56 k docs). Front `IndexedDocsTree` (dépliage paresseux, filtre → recherche plate transverse en repli).
        **⤺ revient sur** la décision « colonne gauche en liste plate » (Session 27/06). Reste optionnel :
        shift-clic de plage, mémorisation des nœuds dépliés.
- [x] *(audit 24/11 puis v1.222.0 : tout livré, « Remplir un modèle » compris.)* **Rapports — panneau « Résultat » = sortie DYNAMIQUE UNIFIÉE** (retour user 29/06, capture +
      précision « il faut que TOUS les résultats arrivent dans la section Résultat ; il faut que Résultat
      soit dynamique ») : aujourd'hui les sorties sont éparpillées (propositions de l'Assistant tassées
      dans la colonne d'étapes à gauche ; progression comparatif vs rapport gérées séparément) alors que
      le grand panneau de droite reste souvent vide.
  - **Cible** : **un seul panneau « Résultat » à droite**, dont **le contenu ET le titre s'adaptent à
    l'action en cours** — tout ce que produit l'IA y atterrit. ✅ **Livré (29/06)** — sauf le statut « Remplir
    un modèle » (reporté, lié aux tâches durables).
  - **Plan** (machine à états du panneau, titre adaptatif) :
    - [x] **Propositions Assistant** → l'onglet **Assistant IA** (étape ②) ne contient plus que l'**input** ;
          les pièces s'affichent **en grand à droite** (titre « Documents proposés »), cochables → sélection.
          État **remonté** dans `stores/reportAssistantStore.ts` ; split `AssistantInput` / `AssistantProposals`.
    - [x] **Avant génération, sans assistant** → **récap « Votre rapport »** — titre « Aperçu ».
    - [x] **Génération en cours** → **stream du rapport** — titre « Génération en cours… ».
    - [x] **Comparatif** → **progression** dans le **même** panneau — titre « Comparatif — progression ».
    - [x] *(FAIT v1.222.0, 25/11 : `RemplissageProgress` dans `ResultPanel` — attente (FileIA), avancement, lien « Télécharger le .docx » qui reste ; téléchargement auto gardé.)* **Remplir un modèle** → **statut + lien de téléchargement** du DOCX (aujourd'hui téléchargement
          direct, aucun retour visuel) — **reporté** (cf. « Tâches IA durables »).
    - [x] **Terminé** → **rapport** + barre d'actions (export, wiki, régénérer).
    - [x] technique : composant **`ResultPanel`** (titre + contenu dérivés de l'état : comparatif /
          propositions / génération / résultat / aperçu) ; **bascule Proposés ⇄ Aperçu** quand pertinent.
- [x] *(audit 24/11 : les 4 sous-items faits ; restent des options (cache des libellés, arrêt anticipé).)* **Assistant « Trouver des documents » — LENTEUR** *(02/07 : débloqué + accéléré — le modèle de
      déduction pointait sur `mistral:latest` SUPPRIMÉ (502/lenteur) → re-routé `runtime_config` ;
      `keep_alive` Ollama (fin du swap VRAM) ; embedding de requête routé via `usage_model`. Reste
      optionnel : cache d'embeddings des libellés, early-stop)* (retour user 29/06 « Matothèque le trouvait plus
      vite avant la mise en place de l'aperçu »).
  - **Diagnostic** : l'aperçu (`ResultPanel`) **n'ajoute aucune latence** (même appel `/assistant/pieces`) —
    il rend l'attente **visible** (grand panneau + spinner). **Vraie cause** : `assistant.py` fait, **en
    séquentiel**, 1 appel LLM (déduction des pièces) **+ jusqu'à 8 recherches hybrides**, chacune avec une
    **génération d'embedding Ollama** (qwen3-embedding) → plusieurs secondes. (La recherche **Parcourir/GED**
    full-text reste instantanée.)
  - **Plan d'optimisation** :
    - [x] *(audit 24/11 : livré : asyncio.gather, une session DB par pièce (routers/assistant.py).)* **Paralléliser les recherches par pièce** (`asyncio.gather`, **1 session DB par tâche** —
          l'`AsyncSession` n'est pas concurrente) → somme→max sur la partie DB/full-text.
    - [x] *(audit 24/11 : livré : MAX_PIECES = 5.)* **Réduire `MAX_PIECES`** (8 → 5) et/ou s'arrêter dès assez de résultats.
    - [x] *(audit 24/11 : livré : keep_alive par modèle (_keep_alive_for) et modèle par usage.)* **Limiter le swap de modèle Ollama** (mistral ↔ embedding) : garder les modèles chargés
          (`keep_alive`) ou déduire les pièces avec un modèle déjà chaud.
    - [x] *(audit 24/11 : livré : compteur + « Déduction… » puis « Recherche… » (AssistantProposals.tsx).)* **Feedback d'attente explicite** côté front : étapes « déduction… → recherche… » + compteur de
          secondes (l'attente paraît intentionnelle, pas bloquée).
- [x] **🔴 BUG — l'indexation GÈLE tout le backend** *(02/07 RÉSOLU : (1) dernier blocage event-loop supprimé
      (lecture Tika en `asyncio.to_thread`) ; (2) **worker isolé dans un process/conteneur DÉDIÉ** (flag
      `RUN_WORKER`, service `worker` dans les 3 compose) → l'API n'ENFILE que des jobs, plus aucun handler dans
      sa boucle → une indexation ne peut plus geler les routes ; (3) garde double-worker (verrou d'avis Postgres
      sur la reprise) ; (4) upload Tika en **flux** (blocs 1 Mo) → **pic RAM borné** sur gros fichiers. Testé en
      dev. Les `stat()` locaux sont laissés tels quels (envelopper dans `to_thread` coûterait plus que le stat, et
      le worker isolé ne peut plus geler l'API))* (découvert 29/06 en testant) : pendant une indexation
      NAS/locale, **toutes** les routes API (y compris `/api/version`) **timeout pendant plusieurs minutes**
      (mesuré : un appel resté bloqué **73 min** ; après `restart backend`, `/api/version` répond en 6 ms et
      l'Assistant en 5 s). **Cause** : du **travail synchrone/bloquant dans le pipeline d'indexation** (hash,
      Tika, ClamAV, chunking/embeddings, écritures) tourne **dans l'event loop async** sans être déporté →
      il **affame** toutes les autres requêtes. **Impact** : appli perçue comme figée, IA/génération qui
      « hangent » alors que tout va bien hors indexation.
  - **Plan** :
    - [x] **Déporter les appels bloquants en threadpool** (`asyncio.to_thread`) — **fait & mesuré (30/06)**.
          Audit : Tika (`AsyncClient`), Ollama (`AsyncClient`), ClamAV (`to_thread`) et SMB (`to_thread`)
          étaient **déjà** OK. Corrigé : **`compute_sha256`** (`process_file`), **`chunk_text`**
          (`embed_document`) et la **construction de la liste de fichiers** locale (`rglob`) dans `_index_local`.
          **Preuve** : hash d'un fichier de 250 Mo → blocage event loop **115 ms → 3 ms**.
    - [x] **Rendre la main à l'event loop entre fichiers** (`await asyncio.sleep(0)` dans `_index_local`
          et `_index_smb`).
    - [x] *(audit 24/11 : livré : conteneur worker dédié (RUN_WORKER).)* **Isoler l'indexation du serveur d'API** : la confier au **worker de tâches durables** (process/
          worker séparé) → rattaché au chantier **« Tâches IA durables »**. *(Le gel aigu est résolu par
          l'offload ci-dessus ; cette isolation reste un + d'architecture.)*
- [x] **Dates des fichiers — fiche GED + résultat « Créer »** (demande user 29/06) — **livré & testé** :
  - [x] **Fiche document** : **Créé le** (extrait des `tika_metadata` : `dcterms:created` / `Creation-Date`
        / `meta:creation-date` / `pdf:docinfo:created`) et **Modifié le** (`date_modification_fichier`),
        en plus de « Importé le ». *(« Dernière ouverture »/atime non tracé → création + modification.)*
  - [x] **Backend** : `_doc_to_dict` expose `date_creation` (helper `creation_date_from_tika` dans
        `utils/file_utils.py`) ; type front `Document` étendu (`date_creation`, `date_derniere_extraction`).
        Vérifié : l'API renvoie bien `date_creation` (ex. `2025-11-23T…` issu de Tika).
  - [x] **Résultat « Créer »** : dates injectées dans le **contexte LLM** — en-tête
        `--- Document : nom (créé le X · modifié le Y) ---` (`generate.py / _construire_contexte`).
  - *Note data : pour les fichiers récupérés via SMB, `date_modification_fichier` ≈ date d'import (mtime du
    fichier temporaire) → la date de création Tika reste la plus fiable. À améliorer si besoin.*
- [x] **Mode « Tuto wiki » — ergonomie « où lancer la demande ? »** (retour user 29/06 : « le bouton Tuto
      wiki ne fonctionne pas ? je pensais lancer la demande depuis l'étape ② mais non ! ») — **livré & testé** :
  - **Constat** : en mode wiki, la demande (prompt) était en étape ③ « Sujet / consignes », l'étape ②
    n'étant que les documents (optionnels) → on ne voyait pas **où décrire le tuto**. (Le bouton « marche »,
    mais Générer reste désactivé tant qu'aucun sujet n'est saisi.)
  - [x] **Réordonné en mode wiki** : « **Sujet / consignes du tuto** » = **étape ②**, « Documents sources
        (optionnel) » = **étape ③** (sous-rendus `renderPromptStep`/`renderDocsStep`, numérotation préservée).
  - [x] **Bandeau d'aide** en mode wiki (décrire le tuto → Générer → **publication MANUELLE**).
  - [x] **Publication déjà 100 % manuelle** (point 2 user) : aucune publication auto — bouton « Publier sur
        le wiki » → `PublishBookStackModal` (choix livre/chapitre + clic « Publier »). **Rien à changer**,
        confirmé.
- [x] *(audit 24/11 : livré (lot 1c, 29/06) : navigation « Créer ».)* **Atelier de création unifié — Wiki = destination de l'étape ① + renommage de la page** (décision
      user 29/06 : « le Wiki doit intégrer l'IA pour aider à créer les docs ; en fait c'est un **bouton de
      l'étape ① dans Rapport**, et il faut changer le nom de la page »). La page « Rapports » est déjà un
      stepper produisant plusieurs sorties (rapport / modèle / classement / comparatif) → le nom est trop
      étroit et le **Wiki n'est pas une page à part** mais une **5ᵉ destination**. La `WikiPage` standalone
      (livrée en Lot 1a) doit **fusionner** dans cet atelier (composition dans l'atelier ; vue arbre du wiki
      conservée en consultation). **Spéc détaillée + maquette : [PLAN-bookstak.md](PLAN-bookstak.md) → Lot 1c.**
  - [x] renommé « Rapports » → **« Créer »** (nav `Sidebar`, icône `PenSquare` ; `/` reste l'index ;
        MAJ CLAUDE.md/README reportée) ;
  - [x] étape ① en **barre horizontale pleine largeur** + destination **`wiki`** (📖 « Tuto wiki ») ;
  - [x] mode `wiki` : ② Documents **optionnel**, ③ **zone de prompt** → l'IA rédige le Markdown (pipeline
        existant) ; backend `/generate/report` accepte un **`document_ids` vide** (tuto « from scratch ») ;
  - [x] `ResultPanel`/`ReportPreview` mode `wiki` : Markdown **éditable** (onglet « Éditer ») + **« Publier
        sur le wiki »** (réutilise `PublishBookStackModal`) ; **`WikiPage` gardée en consultation**.
  - ✅ **Lot 1c livré (29/06)** — `tsc`/`ast` OK ; parcours générer→publier à valider en usage.
- [x] *(audit 24/11 : livré : v1.23.0 (synchro par écarts), v1.24.0 (synchro auto), v1.28.0 (absents), v1.133.0 (surveillance par dossier).)* **Indexation dynamique / automatique ?** (question user 29/06 : « si j'ajoute un fichier dans un
      dossier indexé, sera-t-il indexé automatiquement ? » · **re-remonté le 17/07** : « les nouveaux
      dossiers/fichiers ou ceux modifiés n'apparaissent pas dans les arborescences »).
  > **📋 PLAN DÉTAILLÉ (17/07) : [docs/plan-indexation-continue.md](docs/plan-indexation-continue.md)** —
  > **décision d'archi : scan incrémental dans le WORKER, pas n8n** (n8n ajouterait une dépendance
  > externe au chemin critique, dupliquerait la logique d'indexation et ne connaît ni les secrets
  > SMB chiffrés ni les extensions configurables ; le worker durable existe déjà et sait tout faire).
  > Principe = **diff NAS ↔ index** : nouveau / modifié / supprimé / **déplacé** (hash identique +
  > chemin différent → simple UPDATE du chemin, zéro re-extraction). Perf : comparer d'abord
  > `(taille, date_modif)`, **ne hasher que les candidats**. Phasage 1→4 dans le plan.
  > **Mesuré le 17/07** : `[MaTo]/01-bebe` (modifié le 16/07 = après le dernier scan) → **0 doc en base**.
  - [x] **1a — bouton « Rafraîchir » trompeur** *(livré 17/07)* : il relit les **compteurs** depuis
        l'index et ne relance **aucun scan** → « rien ne se passe ». Renommé **« Rafraîchir les
        compteurs »** + `title` explicite. (Le vrai besoin = bouton « Réindexer » → Phase 1 du plan.)
  - [x] **1b — « Aucun partage » à l'exploration d'une source montée** *(livré 17/07)* : **deux** bugs
        superposés. (i) backend : `crypto.decrypt()` renvoie `""` **sans lever** si la clé Fernet diffère
        → connexion mot de passe VIDE → 0 partage en silence (garde `_secret_clair` → HTTP 400 explicite,
        livrée plus tôt) ; (ii) **frontend** : `catch { toast.error('Exploration impossible') }` **jetait
        le message du backend** → l'utilisateur voyait « Aucun partage (ou identifiants requis) », qui
        n'apprend rien. Fix : helper **`extractApiError`** exporté depuis `api/index.ts` + utilisé par tous
        les `catch` de `SourcesManager` ; la cause s'affiche **dans le panneau** avec un lien
        **« Modifier la source (re-saisir le mot de passe) »**. ⚠️ **Action prod** : la clé Fernet ayant été
        rotée, re-saisir une fois le mot de passe du NAS.
  - **Réponse : NON, pas aujourd'hui.** Les **sources NAS/SMB** s'indexent via un **scan one-shot manuel**
    (bouton « Indexer ») → un fichier ajouté **n'est pas** pris automatiquement ; il faut **relancer
    l'indexation** (idempotente : dédup par `hash_sha256`, les inchangés sont sautés). Le service
    `FolderWatcher` (boucle 60 s sur la table `dossiers_surveilles` **locaux**) existe **en code mais
    n'est pas démarré au startup**, et ne couvre **pas** les sources SMB.
  - **n8n était bien prévu pour ça** (retour user « on n'avait pas mis n8n en place pour ça ? ») : les
    workflows **`n8n/workflows/folder-watcher.json`** + **`indexer.json`** existent déjà (créés le 25/06),
    mais **ne sont pas activés/importés** dans l'instance n8n de l'hôte. → **n8n = mécanisme privilégié**
    pour l'indexation continue (l'archi CLAUDE.md le désigne : Watch Folder · Cron · Webhook).
  - **Plan** (n8n d'abord, watcher backend en repli) :
    - [x] *(SANS OBJET, audit 24/11 : n8n retiré en v1.197.0 ; besoin couvert par la synchro par écarts (v1.23.0).)* **Phase 1 — activer le workflow n8n `folder-watcher`** : détecte nouveaux/modifiés dans un dossier
          **accessible à n8n** (local/monté) → appelle l'API d'ingestion (réutilise `process_file`, idempotent
          par `hash_sha256`). **Exposer/figer un endpoint webhook** côté backend pour n8n. **Cron de
          ré-indexation** (`indexer.json`) pour rattraper.
    - [x] *(SANS OBJET, audit 24/11 : n8n retiré en v1.197.0 ; besoin couvert par la synchro auto par source (v1.24.0).)* **Phase 2 — couvrir les sources SMB** : n8n ne « watch » pas nativement un partage SMB → soit
          **monter le partage** côté n8n/hôte, soit un **workflow Cron** qui appelle `POST /sources/{id}/index`
          à intervalle. **Nécessite identifiants stockés chiffrés** (`crypto.py`) → **impossible** pour les
          sources à **creds transitoires** (re-saisie requise).
    - [x] *(audit 24/11 : livré autrement : synchro auto par source dans le worker (v1.24.0) ; FolderWatcher sans objet.)* **Phase 3 — repli/alternative interne** : démarrer le `FolderWatcher` backend au startup (local,
          option watchdog/inotify temps réel) si on veut s'affranchir de n8n. **Intervalle configurable par
          source** ; **scan incrémental** (`date_modification` + hash) ; **chaque scan = un Job** (→ chantier
          **« Tâches IA durables »**). UI : indicateur « dernière synchro » + bouton « synchro maintenant ».
- [~] *(audit 24/11 : socle + Synology (v1.11.0), Google Drive (v1.31.0), WebDAV (v1.34.0), reMarkable (v1.39.0) ; reste : OneDrive, Dropbox, Box, pCloud/Mega/S3.)* **Connecteurs de sources externes en LECTURE — section dédiée dans Paramètres** *(P0 socle LIVRÉ 12/07 :
      interface `SourceConnector` + registre + **connecteur Synology** (QuickConnect/DSM Auth/FileStation, porté
      de `acces-syno`) + API `/connectors` (créer/tester/parcourir) — **testé en réel** contre le NAS (14 partages,
      navigation+walk). Reste : indexation via le pipeline durable (bloquée tant que `job_handlers.py` = WIP autre
      session), UI Paramètres (multi-comptes), plomberie OAuth pour Drive/Dropbox/OneDrive)* (question user 29/06 :
      « peut-on prévoir une connexion Drive ? en lecture » + « prévoir les connecteurs / section dans
      Paramètres »).
  - **⭐ Multi-comptes dynamique** (demande user 12/07) : **plusieurs comptes par fournisseur** (ex. 2 Google
    Drive perso+pro, plusieurs Dropbox), **1 compte connecté = 1 `Source`**, ajout/retrait **à chaud**, chacun
    **indexé** comme une source SMB. **Synology** : WebDAV ou API DSM FileStation, atteignable en LAN, DDNS
    **ou QuickConnect** (relais Synology, sans ouvrir de port). → **Plan détaillé :
    [docs/plan-connecteurs-cloud-multicomptes.md](docs/plan-connecteurs-cloud-multicomptes.md).**
  - **Réponse : oui, faisable** — le modèle `Source` abstrait déjà le type (`local | smb`) ; on ajoute des
    **connecteurs** implémentant la même interface **test / browse / fetch** que `smb_service.py`, puis le
    pipeline d'indexation existant (`process_file`) traite les fichiers récupérés en local temporaire.
    **Toujours en LECTURE SEULE** (corbeille/quarantaine désactivées pour ces sources).
  - **UI — nouvelle section « Connecteurs » dans Paramètres** (à côté de « Sources NAS/SMB ») : liste des
    connecteurs disponibles, bouton **« Connecter »** (OAuth) par fournisseur, état (connecté / expiré),
    sélection des dossiers à indexer, **déconnexion**. Jetons OAuth **chiffrés en base** (`crypto.py` + refresh).
  - **Liste (non exhaustive) de fournisseurs Drive envisageables** :
    - [x] *(audit 24/11 : livré v1.31.0 (services/connectors/gdrive.py).)* **Google Drive** — *prioritaire, le plus simple* : OAuth2 `drive.readonly` (MCP déjà connecté côté
          session pour prototyper).
    - [ ] **Microsoft OneDrive / SharePoint** — Microsoft Graph API (OAuth2, `Files.Read.All`).
    - [ ] **Dropbox** — API v2 (OAuth2, scope `files.content.read`).
    - [ ] **Box** — Box API (OAuth2).
    - [x] *(audit 24/11 : livré v1.34.0 via WebDAV.)* **Nextcloud / ownCloud** — **WebDAV** (souvent en place chez les TPE/collectivités) — *simple*.
    - [x] *(audit 24/11 : livré : connecteur Synology (v1.11.0) + WebDAV (v1.34.0).)* **Synology Drive / NAS** — **WebDAV** ou **API DSM FileStation** ; transport **LAN / DDNS / QuickConnect**
          (relais Synology, sans ouvrir de port). *Démarrer WebDAV en LAN.*
    - [x] *(audit 24/11 : livré v1.34.0.)* **WebDAV générique** — couvre beaucoup de NAS/clouds auto-hébergés (kDrive Infomaniak, etc.).
    - [ ] **pCloud**, **Mega**, **Amazon S3 / compatible (MinIO)** — *selon besoin réel*.
    - [x] *(SANS OBJET, audit 24/11 : écartés par décision.)* (à écarter pour l'instant : **iCloud Drive**, **Proton Drive** — pas d'API publique exploitable.)
  - **Plan technique** :
    - [x] *(audit 24/11 : livré : services/connectors/base.py + registre, flux OAuth (v1.31.0).)* **Généraliser le modèle de connecteurs** : interface commune `SourceConnector` (test/browse/fetch),
          `Source.type` étendu, secrets/jetons chiffrés en base, **flux OAuth** (callback) côté backend.
    - [~] *(audit 24/11 : Google Drive (v1.31.0) puis WebDAV (v1.34.0) faits ; reste : les autres.)* **Connecteur Google Drive** en premier (référence), puis WebDAV (couverture large), puis les autres.
    - [x] *(audit 24/11 : livré v1.34.0 (services/connector_jobs.py, synchro périodique).)* **Cohérence** avec « Indexation dynamique » (synchro périodique/polling) et « Tâches IA durables »
          (chaque synchro = un Job).
- [ ] **Digiposte (coffre-fort numérique La Poste) — à part, lecture** (demande user : « laisse Digiposte
      à part ») : **faisabilité à valider en priorité** — API existante mais **accès partenaire/restreint**
      (programme dev La Poste à demander) ; **pas de repli** propre (ni SMB ni WebDAV public). **Risque :
      accès API non garanti.** → **Étape 0 = vérifier l'éligibilité/les conditions** avant tout dev ; si OK,
      même mécanique de connecteur lecture seule que ci-dessus.
- [~] *(audit 24/11 : phases 1-3 + rapport en tâche durable (v1.111.0) ; reste : reconnexion du flux côté client, job_id en localStorage.)* **⭐ Tâches IA durables — survivre au changement de page ET à la fermeture du navigateur**
      (retour user 29/06 « les actions IA ou autre doivent pouvoir se faire même si on change de page
      ou qu'on sort du navigateur pour faire autre chose sur l'ordinateur ») — **chantier architecture**.
  - **Constat (audit 29/06)** : seuls `/generate/report` et `/compare` créent un `Job` + tournent en
    `BackgroundTasks` ; **enrich, fill-template, présentations sont SYNCHRONES bloquants** (annulés si on
    quitte) ; l'état de progression vit **en mémoire** (`_rapports_cache`, `_progression` → perdu au reboot
    backend) ; le suivi UI dépend d'un **flux SSE non reconnectable lié à l'onglet** (timeout 5 min) ; **aucun
    indicateur global « tâches en cours »** entre les pages.
  - **Cible** : *toute* action longue → **crée un Job en base immédiatement** → tourne **côté serveur** →
    écrit **progression + contenu partiel + résultat en base** → le frontend s'y **re-raccroche de partout**.
  - **Phase 1 — File de tâches durable (backend)** — ✅ **LIVRÉ & TESTÉ (01/07)** :
    - [x] **worker asyncio unique** (`services/job_worker.py`) démarré au `startup` : consomme les `jobs`
          `pending` (FIFO, `CONCURRENCE=2`, claim atomique `FOR UPDATE SKIP LOCKED`), met
          `running`→`completed/failed/cancelled`, écrit `resultat` + `progress`/`progress_message` **en base**.
          Registre de **handlers par type** (`@register`), `enqueue()`, `JobContext.report()`/`.cancelled`.
    - [x] **reprise au démarrage** : jobs restés `running` après un crash → remis `pending` (testé : log
          « Jobs orphelins remis en attente nb=1 » + re-exécution).
    - [x] **endpoints jobs unifiés** (`routers/jobs.py`) : `GET /api/jobs?statut=&type=&limit=`,
          `GET /api/jobs/{id}` (statut + progression + résultat), `POST /api/jobs/{id}/cancel`,
          `POST /api/jobs/demo` (validation). Colonnes `jobs.progress`/`progress_message` + statut `cancelled`
          + retrait du CHECK `type` (types applicatifs évolutifs) via ALTER idempotents (`database.py`).
    - **Testé bout-en-bout** : `pending→running (25→50→75→100%)→completed` avec résultat en base ; annulation
      (`running`→`cancelled`) ; reprise après restart. *(Handler `demo` fourni ; migration des vraies actions = Phase 2.)*
  - **Phase 2 — Convertir les actions bloquantes en jobs** :
    - [x] **`enrich` migré (pilote, 01/07)** : `POST /documents/{id}/enrich` **enqueue** un job `enrich`
          (`services/job_handlers.py`) et renvoie un **`job_id` immédiatement** (plus de requête bloquante) ;
          front `DocumentCard` « Relancer l'IA » **suit le job** (`jobsApi` + `suivreJob`). Testé :
          `pending→running(30%)→completed {ok:true, statut:'enriched'}`. Ajout `jobsApi` (list/get/cancel/demo).
    - [x] **`présentations` migré (01/07)** : `POST /presentations` enqueue un job `presentation` →
          `job_id` immédiat ; front `GEDPage` suit le job puis ouvre la visionneuse
          (`resultat.presentation_id`). Testé : `completed {presentation_id, nb_slides:5}`. **Gain majeur** :
          avant, l'endpoint bloquait 1–3 min (mixtral) → timeout navigateur probable.
    - [x] **`fill-template` migré (01/07) + câblé UI (16/07)** : `POST /generate/fill-template` enqueue un job
          `fill_template` (→ `job_id`) ; `GET /generate/fill-template/download/{job_id}` sert le DOCX une fois
          `completed`. **UI** : étape « Générer » du mode « Remplir un modèle » → bouton dédié qui suit le job puis
          télécharge le .docx (`generateApi.fillTemplate`). Le mode ne retombe plus sur la génération SSE.
    - [x] **indexation migrée (01/07)** : `POST /sources/{id}/index` **enqueue** un job `indexation`
          (`handler_indexation`) — secret SMB **déchiffré depuis la source** (jamais dans le job) ; réutilise
          `_index_local`/`_index_smb` (barre UI `/progression` inchangée) et **miroir** la progression mémoire
          → job (progress + message). Testé : `completed {total:0, indexes:0}` + `/progression` OK simultanément.
          Robuste au reboot (le handler ré-arme `_prog_demarrer`). *(Progression fine encore en mémoire ; la
          bascule UI → jobs viendra en Phase 3.)*
    - [x] **génération** (`/generate/report`) : **décision user 01/07 = garder le SSE live**. **Garde-fou UI
          livré** (`GenerationGuard`, monté dans `MainLayout`) : pendant `isGenerating`, bandeau « Rapport en
          cours d'écriture — ne fermez pas l'onglet » (toutes pages) + `beforeunload` (confirmation navigateur).
          Migration worker/progression-en-base **non requise** (le stream live est conservé).
    - [~] *(audit 24/11 : flux relu en base, délai 3 600 s, battement 15 s (v1.111.0) ; reste : le client ne se reconnecte pas (pas d'offset / Last-Event-ID).)* streaming rapport : SSE **reconnectable et sans timeout** (reprise à l'offset depuis la base)
          **ou** bascule en **polling** du contenu partiel — au choix techniquement.
  - **Phase 3 — Frontend « tâches en cours » global** — ✅ **cœur livré (01/07)** :
    - [x] **store jobs global** (`stores/jobsStore.ts`) + widget **« Tâches en cours »** (`JobsIndicator`)
          dans le `Header`, monté sur **toutes** les pages : polling `GET /api/jobs` toutes les 2,5 s → badge
          (compteur actifs) + liste déroulante (progression, message, **annulation**) + récents (OK/échec/annulé).
    - [x] **re-raccrochage (base)** : les jobs vivant en base, revenir sur l'appli / **rouvrir le navigateur**
          fait réapparaître les tâches en cours (le widget les repolle). *(Persistance `localStorage` par flux
          — optionnel — non fait.)*
    - [x] **notification de fin** : **toast** à la complétion (succès/échec) même sur une autre page (détection
          de transition actif→terminé). *(Option **Web Notifications** OS — optionnel — non fait.)*
    - [~] *(audit 24/11 : notifications Windows livrées en v1.218.0 ; reste : job_id en localStorage, Web Push navigateur fermé.)* *(reste optionnel)* : persistance `localStorage` des job_id actifs par flux + notifications OS ; option
          **Web Notifications API** (notif OS) pour le cas « j'ai quitté le navigateur ».
  - **Note** : ne couvre pas le cas « PC éteint » (le worker tourne dans le conteneur backend, qui doit
    rester up) — c'est déjà le comportement attendu d'un service local.
- [x] **Page Doublons — refonte (2 retours user)** — ✅ **complet** :
  - [x] **3a — Choix du dossier à scanner** *(livré 02/07)* : `SmbFolderPicker` dans l'onglet
        « Fichiers indexés » scope la détection par préfixe de chemin (`/duplicates/indexed?prefixe=`).
        *(Le scan DISQUE legacy reste un scan global — l'approche indexée l'a supplanté.)*
  - [x] **3b — Doublons des fichiers INDEXÉS (hash + IA)** *(livré 02/07)* : `GET /duplicates/indexed`
        — exacts (`hash_sha256`) **et** quasi-doublons sémantiques (embeddings, seuil réglable) ;
        proposés dans `IndexedDuplicates` → flux corbeille/quarantaine.
  - [x] **3c — Bouton « Tester la présence » (dry-run) avant « Purger »** *(livré 16/07)* : Paramètres ›
        Maintenance → bouton **« Tester la présence »** → `POST /documents/purge-duplicates?dry_run=true`
        **simule** (groupes, nb, volume, aperçu garde/retire) SANS rien supprimer. Logique factorisée
        (`_calcul_purge`) partagée avec la purge réelle. Testé (253 doublons / 127 groupes).
- [x] *(audit 24/11 : les 4 plans sont inscrits ; reste à coder le menu horizontal (item plus bas).)* **Gros chantiers « à planifier » (demande user — plans inscrits)** : les 4 ont désormais un
      plan dans la ROADMAP :
  - **Réorganisation incrément 2** → section dédiée « Réorganisation d'arborescence par IA » +
    `docs/plan-reorganisation-arborescence.md` (drag&drop + appliquer au NAS via écriture SMB +
    undo ; garde le dossier parent). Plomberie SMB-write prête (corbeille).
  - **Vision images (llava) + OCR (glm-ocr)** → item « Reconnaissance d'images par IA locale »
    (passe vision en option/par lot sur les médias catalogués ; conversion HEIC→jpg ; seuil de taille).
  - **Menu horizontal (norme `_modele`)** → plan détaillé ci-dessous (section Cosmétique).
  - **Extraction ZIP** → item « Extraction des ZIP — détail (A/B) » (A : liste interne dans la fiche +
    bonus stats/résumé IA ; B : extraction du contenu interne via `process_zip`, lourd).
- [x] **Vue cartes (vs lignes) dans la GED** : **bascule cartes ⇄ liste** (toggle en haut, vue
      liste compacte avec actions par ligne) ; **résultats de recherche** dotés des mêmes actions
      (Aperçu / Fiche / Télécharger / Copier ; `chemin_copie` ajouté à la réponse `/search`).
      Actions factorisées dans `DocActions`.
- [x] **Tags éditables** : accessibles via le bouton **✨ Fiche** des cartes → tiroir `DocumentCard`
      (résumé éditable, catégorie, entités, **tags ajout/retrait** via `TagManager`).
      Reste optionnel : édition des tags **directement** sur la carte (sans ouvrir la fiche).
- [x] **Rationaliser la colonne de gauche de la GED** — fait :
  - **MODE** (Hybride/Texte/Sémantique) déplacé **sous la barre de recherche** (« Recherche : … »).
  - **CATÉGORIES / TAGS** masqués quand une **vue groupée** est active (doublon avec « Grouper
    par ») + indice dans le rail.
  - **IMPORTER (déposer/cliquer)** retiré de la GED (l'ajout passe par **Paramètres → Sources** ;
    le drag&drop reste dans **Rapports**).
- [ref] **Fonctionnement de la recherche** (réponse consignée) :
  - **Texte (full-text PostgreSQL fr)** : cherche les **mots** dans le **texte extrait**
    (corps + titres de paragraphes tels qu'extraits par Tika) **+ le nom du fichier** ;
    gère pluriels/conjugaisons (racines) mais reste **mot-à-mot**.
  - **Sémantique (embeddings)** : cherche par **sens/idée** → trouve des docs proches **sans les
    mêmes mots** (« voiture » ≈ « véhicule »). C'est « l'idée du document d'après l'IA ».
  - **Hybride** (défaut) : fusion **40 % texte / 60 % sémantique** (scores normalisés).
  - **Pas** cherchés par la requête : **catégorie / tags / résumé IA** (ce sont des **filtres**,
    pas du plein-texte). → **Décidé : on ne les ajoute PAS au plein-texte** — redondant (le
    sémantique trouve déjà par le sens, catégories/tags = filtres, le résumé reprend le texte
    déjà indexé). « Si inutile, on n'ajoute pas. »

### Cosmétique (pour plus tard)
- [x] **Retirer le titre « Matothèque »** redondant du top bar (déjà présent dans la barre
      latérale) — fait (Header n'affiche plus que les statuts services).
- [ ] **Menu en barre horizontale (haut)** au lieu de la **colonne verticale gauche**, en suivant
      la **norme du `_modele`** (modèle docker AgestiTC). **Plan** : (1) lire le layout du `_modele`
      (header + nav horizontale) ; (2) transformer `Sidebar.tsx` → barre de nav horizontale dans le
      `Header` (mêmes liens Rapports/GED/Doublons/Réorganiser/Paramètres + ←/→ + statuts services) ;
      (3) `MainLayout` : passer de `flex` (sidebar+contenu) à `flex-col` (header pleine largeur +
      contenu) ; (4) retirer la sidebar verticale ; vérif responsive. Pur layout, zéro logique métier.
- [x] **Navigation ← / →** : boutons précédent/suivant dans le **Header** (historique du
      navigateur via react-router) → fait. ⚠️ **Niveau page** (GED↔Rapports↔…) ; l'historique
      **interne fin** (filtre/recherche/fiche/aperçu non dans l'URL) reste un raffinement futur.
- [x] **Refonte page Paramètres — regroupée par fonction en accordéons** : 3 groupes pliables
      (`CollapsibleSection`, état mémorisé) — **Sources & indexation** (ouvert), **Génération**
      (prompts+templates, plié), **Système & IA** (stats+maintenance+services+à propos, plié).
      « v1.7.2 » codé en dur retiré de « À propos ». (détail plan ci-dessous)
      aujourd'hui 9 sections en **un seul long scroll** (Import direct · Sources · Dossiers indexés ·
      Prompts · Templates · Statistiques · Maintenance · Services & modèles IA · À propos).
      **Plan proposé** :
  - Composant réutilisable `CollapsibleSection` (titre + icône + chevron, ouvert/fermé,
    état mémorisé en `localStorage`). Option : mini sous-menu d'ancres en haut pour sauter à un groupe.
  - **Regroupement par fonction** (4 accordéons) :
    1. **📁 Sources & indexation** : Sources de fichiers · Dossiers indexés (+ surveillance auto) · Import direct
    2. **🤖 IA & services** : Services & modèles IA (URLs Tika/Ollama/n8n, test, statut, modèles, MAJ)
    3. **📝 Génération** : Prompts pré-enregistrés · Templates
    4. **⚙️ Système** : Statistiques · Maintenance · À propos
  - Par défaut : **Sources & indexation** ouvert, le reste plié (réduit le scroll).
  - Étapes : créer `CollapsibleSection` → envelopper chaque section existante (aucune logique
    métier modifiée, pur réagencement) → vérif visuelle.
- [ ] **Stats & boutons « rafraîchir » — fiabilité/fraîcheur** (Q/R consignée) :
      **Q : les statistiques sont-elles justes et dynamiques, ou faut-il un bouton rafraîchir ?
      Les boutons rafraîchir du projet sont-ils utiles ?**
      **R (constat)** : les **stats** sont **justes mais figées** — chargées **au montage** de la
      page Paramètres (`getDocumentStats`), re-fetchées après un upload/import sur la même page,
      mais **pas pendant une indexation en arrière-plan** ; **aucun bouton rafraîchir** sur la
      section Statistiques. Les **boutons rafraîchir** existent dans ~10 composants (liste docs,
      dossiers indexés, sources, modèles, services, doublons) → **utiles** là où la donnée change
      en tâche de fond.
      **Plan d'action** :
  - Ajouter un **bouton rafraîchir** (↻) sur la section **Statistiques** (réutilise `getDocumentStats`).
  - Optionnel : **auto-refresh** des stats toutes les N s **uniquement si une indexation est en
    cours** (lié à l'item « barre de progression d'indexation »).
  - **Audit** des boutons rafraîchir : garder ceux sur données dynamiques ; remplacer par
    **auto-refresh ciblé** là où c'est pertinent (ex. liste docs pendant indexation) pour éviter
    le clic manuel ; supprimer les éventuels redondants.
- [x] **Statut « en cours d'analyse »** lisible *(livré — badge ⏳ « Analyse IA en cours »)* : pour un doc pas encore enrichi par l'IA
      (`pending`/`extracted`), afficher un libellé clair type « ⏳ en cours d'analyse » au lieu de
      « pas de tags » (qui ressemble à un bug).
- [x] **Bouton « 🤖 Relancer l'IA » dans la fiche** (`DocumentCard`) *(livré 02/07/2026 — aiguillage auto texte→`enrich` / média→`analyze` (OCR/description) + fallback modèle même famille + message d'erreur honnête)* : forcer/relancer
      l'**enrichissement IA** d'un document à la demande (résumé, idée/thème, catégorie, tags,
      entités). Utile pour les fiches **pauvres** — ex. constaté sur **`L1-P.4 DPGF.xlsx`** : fiche
      quasi vide (pas d'idée/thème). Maintenant fiable grâce au fix `format=json`. Mise en œuvre :
      endpoint dédié `POST /documents/{id}/enrich` (ré-exécute `_enrich` sur le texte déjà extrait,
      sans re-télécharger) **ou** réutiliser `POST /extract/{id}` (relance pipeline complet) ;
      bouton avec état « en cours » (spinner) + rafraîchissement de la fiche au retour.
- [x] **Déplacer un fichier vers une corbeille « À supprimer »** *(livré — `A-SUPPRIMER-MATOTEQUE/` à la racine du partage, journal + restauration, écriture SMB)* (depuis n'importe quel fichier
      de la GED) : **icône discret mais sans équivoque** sur la carte + **confirmation** avant
      déplacement (2 boutons **Annuler / Confirmer**). Étend la **quarantaine des doublons**
      (`DOUBLON-MATOTEQUE`) à **tous** les fichiers. Dossier cible type `A-SUPPRIMER-MATOTEQUE/`
      à la racine du partage ; retirer aussi de l'index ; idéalement **journal + annulation**.
      ⚠️ **Prérequis : écriture SMB** (déplacer un fichier sur le NAS) — capacité nouvelle
      (`pysmb` rename/createDirectory/deleteFiles), aujourd'hui on ne fait que **lire**.
      **Destructif** → garde-fous. Mutualisable avec **Réorganisation incrément 2** (même
      plomberie SMB-write + undo).
- [x] **🐞 Fiabilité enrichissement IA — `enriched` sans `metadonnees_ia`** *(soldé le 12/11/2026, v1.169.1 : un document n'est « enrichi » que si l'IA a rendu une catégorie — v1.109.1 — et un document qui réapparaît après une absence ne redevient « enrichi » que s'il a une fiche IA ; historique — 02/07 : en grande partie traité — lot « ré-analyser » élargi aux `enriched`-vides, **nom de fichier** dans le prompt, **description** image/PDF, borne `niveau_confidentialite`, fix octet NUL ; reste : ne pas marquer `enriched` si la méta a échoué)* : ~51 docs ont du
      texte (>500 car) mais **aucune fiche IA**. Cause : le modèle rapide renvoie parfois une
      réponse **non-JSON** → `JSONDecodeError` attrapé (extraction.py:394), méta **ignorée
      silencieusement**, mais le doc reste marqué `enriched`. Fix : forcer **`format=json`**
      côté Ollama + **1 retry**, et **ne pas marquer `enriched`** si la méta a échoué (statut
      distinct / re-enrichissable). Concerne **toutes** extensions (pas spécifique XLSX/TXT/ZIP).
- [~] *(audit 24/11 : option A livrée (contenu_archive) ; reste option B : ZIP des sources SMB.)* **Extraction des ZIP — détail** *(Option A LIVRÉE 13/07 : `GET /documents/{id}` expose `contenu_archive`
      (parse best-effort du texte Tika) + section « 📦 Contenu de l'archive » repliable dans `DocumentCard`.
      Reste Option B = extraction interne réelle, plus lourde)* : `process_zip` (Tika `/rmeta`,
      1 doc par fichier interne) **existe déjà mais seulement pour les ZIP UPLOADÉS** ; les ZIP
      **indexés via SMB** passent par `process_file` → uniquement la **liste des noms**. Deux options :
  - **A. Liste des fichiers dans la fiche IA** (léger, = la demande) ← **recommandé en premier**.
    **Plan** : (1) backend — helper qui parse le `texte_extrait` du ZIP en liste propre de
    chemins internes (lignes non vides), exposé dans le détail du doc (`contenu_archive: [...]`)
    quand `extension == zip/rar/7z` ; (2) frontend — dans `DocumentCard`, si ZIP, section
    **« 📦 Contenu de l'archive (N fichiers) »** (liste, voire petit arbre repliable). Aucune
    décompression, zéro risque, le ZIP reste 1 entrée.
    **🎁 Bonus « contexte »** (toujours léger, sur les seuls **noms**) :
    - **Stats d'archive** : répartition par type (`12 PDF · 4 XLSX · 30 images…`), **dossiers de
      1er niveau**, nombre total de fichiers → aperçu immédiat du contenu.
    - **Résumé IA de l'archive** (optionnel) : 1 appel LLM **sur la liste des noms** (pas le
      contenu) → « cette archive contient surtout… » + quelques tags. Corrige le cas actuel où
      un ZIP n'a ni résumé ni tags. Coût négligeable (1 petit appel, pas N).
  - **B. Extraction du contenu interne** (lourd) : router les ZIP SMB vers `process_zip` →
    chaque fichier interne devient cherchable (texte + IA). **Que deviennent les fichiers ?**
    **Rien n'est décompressé** : Tika ne lit que le **texte** de chaque fichier interne, stocké
    comme `Document` **virtuel** (`chemin = …zip::nom_interne`, `taille` = taille du texte). Le ZIP
    reste intact (juste téléchargé en temp le temps de l'analyse). Conséquences : **1 ZIP = N docs**
    (explosion), **gros coût IA**, et sous-fichiers **non ouvrables** tels quels (Aperçu/Téléch. ne
    gèrent pas `zip::` → faudrait extraire à la volée). Garde-fous : taille max, médias internes
    catalogués léger. À faire seulement si on veut chercher **dans** les zips.

---

## 🎯 Besoins prioritaires (le « pourquoi » du projet)

### Phase 1 — Retrouver facilement les fichiers du NAS (v1.8.x)
*Besoin n°1. Le moteur existe ; il faut le brancher sur le vrai volume NAS-MATO et fiabiliser l'usage quotidien.*

- [x] **🔁 Refonte « Dossiers surveillés » → Sources SMB configurables** : ✅ fait — choix du
      serveur (NAS-MATO), **partages SMB listés**, navigation + **cases à cocher**, indexer la
      sélection ; source générique `{type, hôte, chemin, identifiants chiffrés}` en base
      (ajouter un autre serveur sans toucher au compose). Validé sur le vrai NAS.
- [x] *(audit 24/11 : livré v1.23.0 → v1.28.0.)* **Indexation continue** → **entrée unique : cf. « ② Indexation continue » (Session 17/07)** +
      plan [docs/plan-indexation-continue.md](docs/plan-indexation-continue.md). *(Fusionne 4 doublons
      qui traînaient ici : « indexation continue/planifiée », « watcher n8n en continu », et 2× « première
      indexation complète ». ⚠️ Ils disaient « watcher n8n ou cron » — **la décision du 17/07 écarte n8n**
      au profit d'un scan incrémental dans le worker.)*
- [x] **Première indexation complète** du volume NAS *(faite — 81 536 doc. sur `nas-mato TOM`,
      56 k+ documents indexés ; barre de progression X/Y livrée)*.
- [x] *(audit 24/11 : fait : mesure B0 sur 30 questions, fusion RRF en v1.205.0.)* Valider la **recherche hybride** sur le vrai corpus (pertinence, vitesse) ; ajuster la pondération si besoin
- [x] *(audit 24/11 : fait, adapté : aperçu + copier le chemin UNC ; « ouvrir l'emplacement » impossible depuis un navigateur.)* Barre de recherche : aperçu du document + **chemin NAS** + bouton « ouvrir l'emplacement »

### Phase 2 — Identifier et gérer les doublons (v1.9.x) — 🟢 en grande partie livré
*Besoin n°2. Détection disque + déplacement vers DOUBLON-MATOTEQUE (pas de suppression).*

- [x] **Scan disque des doublons** (groupe par taille → SHA256), endpoint `GET /api/duplicates`
- [x] **Écran « Doublons »** : groupes + **case à cocher** par fichier (pré-cochées sauf le « à garder »)
- [x] **Déplacement** (`POST /api/duplicates/quarantine`) vers `DOUBLON-MATOTEQUE/` + **modal de confirmation**
- [x] Garde-fous : jamais de suppression (déplacement réversible), anti path-traversal, exclu de l'indexation
- [x] *(audit 24/11 : livré v1.32.0, puis copies cherchées la nuit en 3 passes (v1.174.0).)* **Dédup en 3 passes** (repris d'`ant-tool`) : taille → hash partiel 4 Ko → hash complet,
      pour accélérer le scan sur gros fichiers réseau (NAS)
      → absorbé par l'étape 6 de l'épic « Rangement intégré à Matothèque » (10/11/2026).
- [x] *(audit 24/11 : livré : /duplicates/indexed, seuil cosinus réglable.)* **Quasi-doublons** : détection par similarité sémantique des embeddings (seuil réglable)
- [~] *(audit 24/11 : aperçu par ligne livré ; reste : copier le chemin / l'emplacement dans la ligne.)* Bouton « ouvrir l'emplacement » + aperçu du fichier dans chaque ligne
- [ ] **Miniatures / aperçu** des fichiers en double pour faciliter la comparaison visuelle
- [x] *(audit 24/11 : livré v1.32.0 (/duplicates/blurry).)* **Photos** : détection des images **floues** (ex. variance du Laplacien) → proposer
      de garder la plus nette et éliminer les floues
- [~] *(audit 24/11 : « Décrire les images (IA vision) » livré en v1.43.0 ; reste : HEIC/RAW, seuil de taille.)* **Reconnaissance d'images par IA locale** (Q/R consignée) :
      **Q : existe-t-il une IA locale pour reconnaître les photos/images (tout type) ?**
      **R : oui, déjà installées via Ollama** — `llava:latest` (vision : décrit le contenu d'une
      image → description + tags) et `glm-ocr:latest` (OCR : texte dans l'image / scan). 100 % local.
      - Formats **standards** (jpg/png/webp/gif/bmp) lus directement par llava ; **exotiques**
        (heic/raw/cr2/nef/tiff/psd) → **conversion préalable** en jpg/png nécessaire
        (`pillow-heif` / ImageMagick) — le NAS a bcp de **HEIC** (iPhone).
      - **Intégration proposée** : passe **vision en option** (à la demande / par lot) sur les
        médias catalogués → llava = description + tags, glm-ocr = texte. **Pas en masse auto**
        (coût : 1 inférence + téléchargement par image). Étend l'« indexation média raisonnée ».
      - **Remarque utilisateur (constat)** : aujourd'hui un PNG (ex. `help.png`) **n'a aucune
        description** dans sa fiche → **normal** : les images sont cataloguées *léger* (pas d'IA).
        La description type « icône d'aide / bouée de sauvetage » viendra **avec cette passe
        vision** (pas encore codée). NB : utile surtout sur les **vraies photos** ; sur une micro
        icône 48×48 (5 Ko) la valeur est faible → prévoir un **seuil de taille** avant d'appeler llava.
      - **Exemple concret (utilisateur)** : photo avec un chien → tag **`chien`**. ✅ Faisable
        avec **llava** (description du contenu → tags d'objets/scène). C'est le cœur de cette passe.
- [ ] **Reconnaissance faciale — identifier la même personne** (Q/R consignée) :
      **Q : si je tague un visage « moi », Matothèque peut-il me reconnaître sur d'autres photos
      et me taguer d'office ?** **R : oui, faisable 100 % local, mais c'est une capacité SÉPARÉE**
      de llava (qui décrit, mais ne ré-identifie pas les personnes). Stack dédié :
      **détection de visages + embeddings faciaux** (ex. `InsightFace` / `face_recognition`/dlib,
      local, **pas via Ollama**) → on calcule un vecteur par visage, on **étiquette une fois**
      (« moi ») puis on **matche par similarité** sur les autres photos (+ clustering pour
      regrouper les visages inconnus). Chantier à part entière : détection → embeddings → galerie
      de personnes → auto-tag avec seuil de confiance + validation manuelle.
      ⚠️ **Vie privée / RGPD** : reconnaissance de personnes = données biométriques sensibles ;
      OK en usage **perso/local** sur ses propres photos, à cadrer (jamais hors NAS).

### Phase 3 — Grouper / parcourir les documents (v1.10.x)
*Besoin n°3 : grouper par extension, thème/catégorie, …*

- [x] **Liste « tout afficher »** dans la GED : voir tous les documents indexés **sans** lancer
      de recherche (bouton « Tout afficher » + grille paginée « Charger plus »)
- [x] **Ouvrir / consulter un document** depuis la liste (le navigateur ne peut PAS lancer
      l'explorateur Windows ni le logiciel associé → on fournit) :
  - [x] **Aperçu** intégré (`GET /documents/{id}/file` + modal `DocumentPreview` : PDF iframe,
        image, texte/texte extrait ; fallback download pour HEIC/formats non rendus)
  - [x] **Télécharger** l'original (`?download=true`, backend récupère depuis NAS/local)
  - [x] **Copier le chemin** (`chemin_copie` UNC `\\hote\partage\…`) à coller dans l'explorateur
- [x] **Vue groupée** de la GED : regroupement par **extension** (PDF, DOCX, XLSX…)
- [x] Regroupement par **thème / catégorie IA** (avec bucket « non classé ») et par **tags**
  - [x] `GET /documents/groups?by=…` + filtre `?categorie=` ; UI « Grouper par » dans « Tout
        afficher », groupes repliables à chargement paresseux (`AllDocumentsView.tsx`) — testé
- [ ] Regroupement par **dossier source** NAS
- [ ] Facettes combinables (extension × thème × date) + compteurs par groupe

---

### Administration des modèles IA — 🟢 livré
*Gérer les modèles Ollama directement depuis Matothèque (Paramètres).*

- [x] **⚠️ Détection des mises à jour** : digest local vs manifest registre Ollama →
      badge ⚠️ « MAJ », ✓ à jour, ? custom hors registre (`GET /api/system/models?check_updates`)
- [x] **Bouton mettre à jour** un modèle (`ollama pull`) avec progression en streaming
      (`POST /api/system/models/pull`)
- [~] *(audit 24/11 : téléchargement via la page HuggingFace (/system/models/pull) ; reste : suppression, saisie libre d'un modèle Ollama.)* (option) supprimer / télécharger un **nouveau** modèle depuis l'UI

---

### Réorganisation d'arborescence par IA — **livrée (v1.8.0) puis absorbée par l'épic Rangement** (écran retiré en v1.177.1)

📄 **Plan détaillé : [docs/plan-reorganisation-arborescence.md](docs/plan-reorganisation-arborescence.md)**

En bref : l'IA **propose** une arborescence (hybride, ajustable en drag & drop),
**aperçu virtuel** → bouton **« Appliquer au NAS »** (déplacement physique avec
garde-fous + journal d'annulation). Réutilise classification IA + déplacement
fichiers (doublons) + sources local/SMB.

**Contraintes de proposition (retours utilisateur) :**
- **Conserver au minimum le dossier parent** : ne pas tout aplatir à la racine. La
  réorganisation part **après la racine du partage** (`\\IP\partage\` ou `smb://IP/partage/`)
  et **garde le 1er niveau de dossier** comme base ; l'IA réorganise **à l'intérieur**.
- Toujours **aperçu uniquement** tant que l'utilisateur n'a pas cliqué « Appliquer au NAS ».

---

### 🎬 Épic — Sélection multiple GED + Présentations (diaporama IA) — **✅ LIVRÉ (v1.10.0, tâche durable depuis le 01/07)** ; restent des options

> Idée utilisateur (27/06). Gros chantier → découpé en **incréments**, **1 branche `feature/*` par
> incrément** (GitFlow strict). Plan d'action détaillé proposé avant de coder.

**Inc. 0 — GED : sélection multiple (cases à cocher) + barre d'actions de masse** — ✅ livré
- [x] **Case à cocher** sur chaque carte/ligne « fichier » (vue cartes ET liste ET résultats de
      recherche). Sélection persistée (`gedSelectionStore` Zustand, set d'ids).
- [x] **Barre d'actions flottante** quand ≥1 sélectionné : compteur + **Désindexer en masse** +
      **Corbeille en masse** (avec confirmation) + Tout désélectionner. Rafraîchit la liste après.
- [x] Base technique (`gedSelectionStore`) réutilisable : présentations (Inc.2c/2), autres actions de masse.

**Inc. 2c — Bouton « Créer une présentation » (dès ≥2 fichiers sélectionnés)** — ✅ livré
- [x] Bouton (icône **+ texte**, violet) dans la **barre d'actions de masse** dès **≥2 sélectionnés**
      → génère la présentation puis ouvre la visionneuse dans un **nouvel onglet**.

**Inc. 1 — Page Rapports en sections pliables ; section « Prompt IA » fixe en 1ʳᵉ** — ✅ livré
- [x] Composant réutilisable **`CollapsibleSection`** (état mémorisé en localStorage).
- [x] **Section « Assistant — Trouver des documents (IA) »** = **première**, pliable, sur Rapports.
  - [x] **1a — Trouver des documents depuis une idée** : besoin en langage naturel → l'IA déduit
        les **pièces attendues** (`POST /assistant/pieces`, mistral) → **recherche hybride** par pièce
        → fichiers proposés **cochables** (rejoignent la sélection du rapport). Validé (« dossier de
        location » → 8 pièces + fichiers).
  - [x] **1b — Synthèse d'un groupe** : couvert par le **mode « Rapport libre »** (multi-docs) —
        raccourci/indication ajouté dans l'assistant.
  - [x] **Toute la config Rapports en sections pliables** (Assistant · Mode · Modèle · Template ·
        Instructions/Candidats), état mémorisé ; section **IMPORTER retirée** de Rapports (upload
        via Paramètres → Import direct ; indexation via Sources).
  - [ ] Reste optionnel : entrée « depuis une **liste** » explicite dans l'assistant.

**Inc. 2 — Génération de présentation (diaporama) par IA locale** — ✅ livré

- [x] **2b** : l'IA (mixtral par défaut) structure le contenu en **slides JSON** (titre + points)
      à partir des docs sélectionnés (résumé/extrait) → modèle `Presentation` + `POST /presentations`.
- [x] **Export PPTX téléchargeable** (`python-pptx`, `GET /presentations/{id}/pptx`) — validé (7 diapos).
- [x] **Visionneuse intégrée** (`reveal.js`, page `/presentation/:id` hors layout) : **nouvel onglet**,
      **plein écran**, navigation **flèches ←/→ + clic**, **Lecture/Pause** (auto-slide), bouton **PPTX**.
- [x] *(audit 24/11 : fait autrement : sélection dans la GED + « Créer une présentation » (v1.10.0).)* **2a** (renvoyer sur la GED pour sélectionner) : couvert différemment — la sélection se fait
      **dans la GED** (cases à cocher) et le bouton « Créer une présentation » lance le flux. OK.
- [ ] Reste optionnel : montage/édition des slides (réordonner, éditer) ; « Surprends-moi » explicite ;
      images/extraits dans les diapos.

**Décisions prises (27/06)** : viewer = **reveal.js** ; **PPTX + visionneuse lecture seule** d'abord
(montage intégré = plus tard / outil tiers) ; bouton **icône + texte** dans la barre d'actions.
Reste à cadrer : périmètre de l'« assistant de constitution de dossier » (1a) — **Inc. 1** non démarré.

---

## 🚀 Phase 4 — Mise en production ✅ FAITE (autrement que prévu)

> **⚠️ Cette phase décrivait un déploiement qui n'a PAS eu lieu** (NAS Synology + CI GHCR).
> La prod tourne depuis le 14/07 sur le **LXC 102 « docker » de Proxmox (192.168.42.83)**, avec des
> images **buildées à la main depuis Windows** (`build-push.ps1`) et publiées sur le **registre Gitea**
> `git.agesti.fr/agestitc/docflow-{backend,frontend}`. Procédure réelle :
> [docs/proxmox-deployment.md](docs/proxmox-deployment.md).

- [x] **Mise en production — LXC Proxmox** *(v1.15.0 le 14/07 · **v1.16.0 le 17/07**)*.
- [x] *(audit 24/11 : automatisation livrée (17/07) : sauvegarde planifiée dans le worker, rétention réglable.)* **Sauvegarde** : `pg_dump` manuel livré (bouton Paramètres) ; **automatisation à faire**
      (cf. « 💾 Sauvegarde de la base de données »).
- [x] *(SANS OBJET, audit 24/11 : registre Gitea + deployer.ps1.)* ~~Release CI (`scripts/release.ps1`) → images **GHCR**~~ — **ABANDONNÉ** : GHCR/GitHub Actions =
      **vestige non utilisé** (le workflow échoue au push, sans impact : ce n'est pas le registre de la
      prod). Le registre réel est **Gitea**, et il **ne build pas** (aucun runner). `release.ps1` suppose
      encore ce rail CI → à réécrire ou supprimer si on veut un jour automatiser le build.
- [x] *(SANS OBJET, audit 24/11 : prod sur le LXC 102.)* ~~Déploiement Container Manager (Synology)~~ · ~~`.env.nas` validé~~ — **ABANDONNÉ** : le NAS
      Synology n'est **pas** la cible de déploiement (il est **source de documents** via SMB).
      `docker-compose.nas.yml` + `docs/synology-deployment.md` conservés à titre de référence.

---

### 🔍 Épic — Rendre les Dossiers trouvables depuis la GED (plan écrit, à coder)

**Plan détaillé : [docs/plan-ged-dossiers.md](docs/plan-ged-dossiers.md)** — demandé le 06/09/2026.

Aujourd'hui la GED et les Dossiers sont deux catalogues qui ne se parlent pas : chercher
« sommeil du nourrisson » rend les PDF et **rien** des 25 podcasts de « Devenir parent ».

- [ ] **Lot 1 — les ressources trouvables.** `embeddings.ressource_id` + indexation du texte
      déjà en base (titre, note, résumé IA, tags), résultats typés dans la recherche.
      Aucune sortie réseau : seul Ollama local travaille. *Utile seul.*
- [ ] **Lot 2 — les épisodes de podcast.** Table `episodes_podcast` (dédup par `guid`), le
      endpoint `episodes` persiste au lieu d'oublier, file d'attente pour ~12 000 embeddings
      **respectant la Pause IA** (Ollama partagé avec FOULÉE). Résultat « épisode » avec son
      bouton Diffuser. ⚠️ Lecture des flux = **action groupée confirmée**, jamais un cron.
- [ ] **Lot 3 — la proposition.** Depuis un document ou un jalon du planning, suggérer les
      ressources qui en parlent. Reste une **proposition** : rien ne se lance tout seul.

**Trois refus inscrits au plan** (pour ne pas les redécouvrir) : ne pas transformer les
ressources en `documents` (la table est bâtie autour d'un fichier — chemin, hash, extension —
qu'un épisode n'a pas) ; ne pas rafraîchir les flux automatiquement (sortie réseau sans clic,
contraire à l'invariant du projet) ; ne pas indexer les descriptions complètes d'épisodes
d'emblée (pavés de sponsors identiques d'un épisode à l'autre → bruit).

### 👶 Épic — Onglet « Nounou » : du parent au particulier employeur (✅ livré v1.92.0 → v1.105.0)

**Plan détaillé : [docs/plan-nounou.md](docs/plan-nounou.md)** — demandé le 09/09/2026, branche `Nounou`.

Troisième geste du dossier « Devenir parent », après lire (Ressources) et se situer (Planning) :
**produire un document opposable**. Cinq phases, chacune utile seule — Savoir (fiches + checklist)
→ Comparer (candidates + réponses JSONB) → **Contracter** (contrat calculé, éditable, DOCX/PDF,
déposé en GED) → Déclarer et suivre (coût net réel + jalons `garde`) → **profil `aide_domicile`
(CESU)** pour l'aide ménagère.

**Le module se nomme `emploi-domicile`** : « Nounou » n'est que le libellé de son premier profil.
Assmat et aide ménagère relèvent de la **même convention collective** — même contrat, mêmes
obligations, seuls changent le guichet (**Pajemploi** vs **CESU**), le barème et l'aide. L'onglet
s'affiche via une **capacité déclarée sur le dossier** (tranché le 09/09), pas via un test de slug.

Deux invariants qui décident du reste : **tout chiffre porte sa date et sa source, ou n'est pas
affiché** (barème unique daté, écran qui vieillit, date imprimée sur le contrat) ; et **le socle
réglementaire n'est jamais généré par l'IA** — elle n'aide qu'à rédiger une clause particulière.
Détail et refus assumés : voir le plan et la session du 09/09.

## 🧭 Chantiers cadrés (cadrage du 10/11/2026)

> Deux chantiers décidés le 10/11/2026 : le **Rangement est largement livré** (étapes 3 à 11, v1.167 → v1.194),
> les **mails ne sont pas codés**. Plan commun :
> [docs/plan-integration-rangement-mails.md](docs/plan-integration-rangement-mails.md).
> Le cadrage de l'étape 1 est fait ; le reste part de l'étape 2.

### 🗂️ Épic — Rangement intégré à Matothèque (ex-appli « rangement ») (en cours — en production)

- [~] *(audit 24/11 : étapes 1-8, 11 faites, SMB v1.179 → v1.184, puis v1.213 → v1.218 ; reste : homes/Tom, étape 12.)* **Chantier complet** (étapes 1 à 12) — étapes 3 à 8 et 11 faites, 9 et 10 en usage réel sur `media`, reste
  `homes/Tom` et la bascule (étape 12).

Décidé le 10/11/2026 ; **annule la décision rangement du 12/10/2026** (application séparée sur
SEVE, consignée dans le cahier de rangement § 8, dépôt `AgestiTC/rangement`). Principes : un seul
exécutant des déplacements (`services/deplacements.py`), un seul journal (`reorg_moves` + colonne
`origine`), un seul service de doublons, une seule cloche. Nom dans l'UI : **« Rangement »**, jamais
« Dossiers ».

- [x] *(audit 24/11 : fait : docs/plan-integration-rangement-mails.md, D1 tranché en v1.162.0.)* **Étape 1 — Cadrage commun et décisions consignées** (plan, schéma des modules, décisions d'architecture)
- [x] *(audit 24/11 : authentification active depuis le 11/11 ; jetons n8n révoqués en v1.197.0 — la mention NPMplus ci-dessous est périmée.)* **Étape 2 — Prérequis : activer l'authentification** — **activée en prod le 11/11/2026** ; reste les jetons n8n. Voir l'entrée « Authentification de l'API » (Retours d'usage).
      **Code livré en v1.162.0 (11/11/2026)** : D1 tranché (mails = foyer) ; règles
      `/api/mail/*` utilisateur, `/api/inventaire/*` et `/api/rangement/*` admin, interdites aux jetons ;
      portée de jeton `agent` limitée à `/api/agent/*` (ni session ni autre jeton) + dépendance
      `jetons_api.poste_authentifie`, active même auth éteinte. **Reste l'activation** (NPMplus `172.19.0.0/16` ✅ fait le 11/11 ;
      réglages OIDC à saisir par Thomas dans Paramètres › Authentification ; puis banc e2e,
      1re connexion admin, `auth_active`). Notification nullable + `cle` reportée à l'étape 11.
      — **bloquant** : NPMplus refuse `172.19.0.0/16` sur `sso.tclement.fr` (403) ; réglages OIDC vides en prod.
- [x] **Étape 3 — Schéma de l'inventaire** *(12/11/2026)* : 8 tables `inv_*` créées au démarrage (SQL brut, PostgreSQL seulement), dépôt async + double en mémoire testés par le même contrat, journal `reorg_moves` étendu, tables reconstructibles exclues de la sauvegarde. Reste à l'étape 10 : `document_id` nullable et annulation par lot.
- [x] **Étape 4 — Inventaire** *(13/11/2026, v1.172.0)* : parcours des métadonnées (async, un dossier à la fois dans un fil), exclusions verrouillées, tournée de nuit (fenêtre 1 h → 6 h par défaut), import WizTree, classe de tâche « fond » (une place, hors pause IA), `/api/inventaire` (admin, JSON). Le NAS n'est monté que dans le worker, **en lecture seule** (`/mnt/media:ro`, D4) : l'API contrôle les chemins sur le texte, le worker sur le disque. Écrans : étape 7.
- [x] **Étape 5 — API agent et agent Go** *(13/11/2026, v1.173.0)* rapatrié dans `agent/` (jeton `jetons_api` de portée `agent`, `/api/agent/*`, postes en `/api/inventaire/postes`) — doc `docs/agent-de-poste.md`
- [x] **Étape 6 — Une seule logique de doublons** *(13/11/2026, v1.174.0)* (façade `duplicate_service.py`, copies sur disque lues dans l'inventaire et cherchées la nuit en 3 passes, plus de parcours disque à chaque requête ; ranger les copies → étape 10, cloche → étape 11)
- [x] **Étape 7 — Écrans React** *(13/11/2026, v1.175.0)* : page **Rangement** (admin) — onglets Carte et Postes ; onglets Doublons (« Copies sur disque » | « Fiches en double », fait à l'étape 6)
- [x] **Étape 8 — Conception du plan de classement** *(13/11/2026, validée par Thomas)* — [docs/conception-plan-classement.md](docs/conception-plan-classement.md) : partages Synology en 1er niveau, `media` d'abord (noms Plex verrouillés), *Réorganiser* fusionné au plan, l'IA propose / Thomas valide
- [~] *(audit 24/11 : v1.176.0 → v1.217.0 ; reste : homes/Tom, règles catégorie GED, étiquettes musique, migration reorg_plan, renommages à valider par Thomas.)* **Étape 9 — Plan de classement : implémentation** *(13/11/2026, v1.176.0 — fait pour `media` ; règle de nommage des séries `Series/<Titre>/S01` le 15/11, v1.185.0 ; titre des épisodes d'après Plex (LAN) le 15/11, v1.187.0 ; renommage proposé d'un dossier de série au nom de téléchargement le 16/11, v1.190.0)* : onglet *Rangement › Plan de classement*, règles puis IA locale (`classement_plan`), validation humaine, « irait dans » sur la Carte. Depuis : renommages validables par série (v1.188.0), règles de nommage par catégorie + « Noms de fichiers » mémorisé (v1.189.x), « Règles seules » à toute heure et sans effacer les propositions IA (v1.190.1 / v1.190.2), nouveautés d'un scan placées **par les règles dans les secondes qui suivent**, l'IA la nuit sur le reste (v1.194.1). Reste : `homes/Tom` (compte `svc-rangement`), règles catégorie GED et étiquettes musique, migration de `reorg_plan`, renommages de séries à valider par Thomas (Quantum Leap, The Sinner…)
- [~] *(audit 24/11 : v1.177.0, v1.186.0, v1.213.0, v1.218.0 ; reste : 1er vrai lot homes/Tom.)* **Étape 10 — Ranger par lots, avec annulation** *(13/11/2026, v1.177.0 ; écriture DSM de `svc-rangement` donnée et testée le 15/11)* : exécutant unique `deplacements.py`, lots + aperçu + annulation sans supprimer de ligne, `/organize/apply|undo` retirés. **Séries rangées pour de vrai** (2 lots, 685 éléments) + 65 dossiers vidés retirés (« Retirer les dossiers vidés », v1.186.0). Reste : 1er vrai lot `homes/Tom`
- [x] **Étape 11 — Cloche du rangement** *(14/11/2026, v1.178.0)* : `services/notifier.py` seul point d'entrée (destinataires, préférences par personne, heures de silence, une seule non lue par clé), alertes hors plan (le jour même, avec la proposition), place disque, croissance anormale, nouvelles copies, fin de tâches ; bouton « Ouvrir » ; *Paramètres › Notifications › Mes alertes*
- [x] **Brancher le Rangement sur les Sources SMB** *(demande de Thomas, 14/11/2026 — étapes 1 à 7 faites : mesure, session SMB, emplacement SMB + Source « Rangement » (v1.179.0), scan par SMB (v1.180.0), copies par SMB (v1.181.0), ranger et annuler par SMB (v1.182.0, essayé sur un Samba jetable, pas encore sur le NAS : écriture DSM de `svc-rangement` à donner), écran de déclaration (v1.183.0), outil de bascule sur place `outils.rangement_smb` (v1.184.0) ; étape 8 faite le 15/11 : les 3 emplacements de la prod en SMB, montages retirés — `mp1`/`mp2` en attente du prochain redémarrage du LXC 102 ; correctif « @… » v1.184.1)* : déclarer depuis l'interface (Source + partage + dossier) au lieu d'un montage par partage dans le PVE et le compose ; 8 étapes, mesure d'abord — [docs/plan-rangement-sources-smb.md](docs/plan-rangement-sources-smb.md). S1 (tout en SMB, `media` compris) et S2 (Source dédiée `svc-rangement`, créée par Thomas) tranchés le 14/11/2026 ; S3-S4 restent ouvertes.
- [x] **GED — un dossier SMB illisible fait échouer toute l'indexation** *(✅ v1.212.0 : sauté, nommé en fin de tâche et dans le récap de synchro, jamais « absent » ; racine refusée = échec franc)* *(constaté le 14/11/2026, accord de Thomas pour le noter)* : `smb_service._walk_files_sync` s'arrête sur la première erreur « Unable to open directory » (cas réel : `homes/Tom/Rapport-PDF` fermé au compte `svc-rangement`) et l'indexation entière échoue, sans aucune fiche créée. Attendu : passer le dossier refusé, continuer, et signaler en fin de tâche la liste des dossiers non lus (journal + résultat du job). Un partage injoignable dès la racine reste, lui, un échec franc.
- [x] **Choisir ce qu'on range** *(demande de Thomas, 14/11/2026 — LIVRÉ v1.213.0, 21/11 : les deux pistes, champ « Limiter au dossier » sur liste + calcul + lot, et cases à cocher dans l'aperçu)* : aujourd'hui « Ranger ce qui est validé » prend TOUTES les propositions validées de l'emplacement. Pistes : cocher les éléments dans l'aperçu du lot, et/ou limiter le plan et le lot à un dossier source (ex. `homes/Tom/…`, pour commencer petit — C10).
- [x] **Séries imbriquées + « Renommer ces fichiers » + saisie du dossier** *(demande de Thomas, 24/11/2026 — LIVRÉ v1.216.0)* : NCIS rangé en `Series/NCIS/{NCIS, NCIS Origins, Tony&Ziva}/NCIS.S17` n'avait aucune proposition. La règle des séries fait remonter les saisons d'un dossier qui répète la série et les sous-séries dans la rubrique ; bouton « Renommer ces fichiers » sur la Carte (lien direct vers le Plan, limité au dossier) ; « Limiter au dossier » propose les vrais dossiers à la frappe, casse ignorée — [docs/plan-bouton-renommage-saisie-dossier.md](docs/plan-bouton-renommage-saisie-dossier.md).
- [x] **Aperçu du futur nom des épisodes** *(demande de Thomas, 24/11/2026 — option A, v1.217.0)* : sous chaque proposition de la règle des séries et dans l'aperçu du lot, le nom que « Titres des épisodes (Plex) » donnera (sans titre au calcul, avec le titre Plex ensuite). Option B (ranger ET renommer dans le même lot) écartée pour l'instant : à rouvrir si les titres Plex se révèlent fiables.
- [x] **Notification de fin de lot (quoi, d'où, vers où) + notifications Windows** *(demande de Thomas, 24/11/2026 — v1.218.0)* : résumé « Depuis / Vers » en une ligne chacun ; option « Afficher aussi dans Windows » dans la cloche (API Notification, HTTPS seulement, onglet ouvert). Plus tard, si besoin : Web Push + service worker pour recevoir même navigateur fermé.
- [x] **« Ranger dans » sur la Carte** *(demande de Thomas, 28/11/2026 — v1.263.0)* : Zootopie « bien placé » dans DVD alors que c'est un dessin animé. Un menu par élément qui a une proposition : un dossier du plan valide la destination, « Laisser ici » la refuse ; le lot fait ensuite le déplacement. Correctif : une correction reste dans le plan du partage de l'emplacement. Thomas réorganise lui-même ses dossiers (pas de rubrique DVD voulue).
- [x] **Supprimer vers la corbeille du NAS** *(demande de Thomas, 28/11/2026 — option A, v1.264.0)* : « 🗑 Supprimer » dans « Ranger dans » ; le lot range dans `#recycle/<dossier d'origine>` (annulable, restaurable depuis DSM) ; refusé pour une rubrique, un emplacement de sous-dossier ou une corbeille désactivée ; nom à retaper au-delà de 10 Go ; journal d'activité `rangement_suppression`.
- [~] **Regrouper les sagas de films** *(demande de Thomas, 28/11/2026 — plan écrit, D1-D4 validés ; étapes 1-3 livrées en v1.269.0)* : proposer de réunir dans un même dossier les films d'une suite (Dune, Astérix, Avatar, James Bond 007…), collections Plex d'abord, IA locale la nuit pour le reste — [docs/plan-sagas-films.md](docs/plan-sagas-films.md). Étapes : [x] 1 lire Plex · [x] 2 proposer (table, nuit, « Ignorer ») · [x] 3 accepter → « Ranger dans » · [ ] 4 recette Dune par Thomas. Reste aussi : relancer la recherche automatiquement après un scan.
- [ ] **Étape 12 — Bascule de la prod** : arrêt de `/opt/rangement`, archivage du dépôt `AgestiTC/rangement`

### ✉️ Épic — Gestion des mails dans Matothèque (en cours — en production depuis v1.232.0)

- [~] *(29/11 : étapes 2, 13 à 18 faites (v1.232.0 → v1.271.0) ; reste : étape 19 (tests de bout en bout et documentation).)* **Chantier complet** (étapes 2 et 13 à 19).

Plan : [docs/plan-integration-rangement-mails.md](docs/plan-integration-rangement-mails.md) ·
cahier des charges : [docs/cahier-des-charges-mails.md](docs/cahier-des-charges-mails.md).
**Client mail complet d'abord**, même pile que Matothèque. Chaque compte IMAP/SMTP est une **sortie
Internet déclarée et confirmée** (« Demandes Mise à jour internet »). **Images distantes bloquées
par défaut.** Prérequis strict : **authentification active** (sinon le module répond 409).

- [x] *(audit 24/11 : fait : authentification active, règle /api/mail/* « utilisateur » (v1.162.0).)* **Étape 2 — Prérequis : authentification** (partagée avec le rangement, voir « Authentification de l'API »)
- [x] *(v1.232.0 + v1.233.0, 25/11 : `mail_comptes`, préréglages fournisseurs, « Tester et connecter », OAuth Microsoft XOAUTH2, jetons chiffrés par boîte.)* **Étape 13 — Comptes mail et secrets** : `mail_comptes` (IMAP + SMTP), secrets chiffrés (Fernet, jamais renvoyés), `mode_auth` `mot_de_passe` | `oauth2`
- [x] *(v1.234.0, 25/11 : `services/mail/releve.py`, job `mail_releve` toutes les 5 min, en-têtes seuls, incrémentale UID/UIDVALIDITY ; Spam en lecture v1.246.0.)* **Étape 14 — Synchro IMAP** : relève périodique de 5 min réglable, pas d'IDLE en v1, en-têtes seuls, corps à la demande
- [x] *(v1.238.0, 25/11 : `services/mail/lecture.py`, corps relu à l'ouverture et jamais stocké, HTML nettoyé + CSP `default-src 'none'` + iframe sandbox ; PJ passées par ClamAV avec M5, v1.260.0.)* **Étape 15 — Lecture sécurisée** : HTML assaini (nh3), iframe `sandbox`, CSP, pièces jointes passées par ClamAV
- [x] **Étape 16 — Rédaction, réponse, modèles** — réponse le 27/11 (v1.262.0) ; **répondre à tous, transférer (PJ d'origine jointes), nouveau mail, pièces jointes ajoutées, modèles de mail** (défauts retouchables + ↺, modèles personnels, marqueurs `[[PRENOM]]`…, inconnu refusé) le 29/11 (v1.271.0) — `services/mail/modeles.py`, `routers/mail_modeles.py`, bouton *Modèles* dans *Mes mails*. Vérifié sur GreenMail jetable : réponse à tous suivie dans la conversation, transfert avec PJ, copie dans Envoyés, brouillon dans Drafts, panne SMTP visible puis rejouée. *Hors périmètre, à trancher* : marqueurs d'image (texte brut seulement), modèles partagés entre personnes.
- [x] *(v1.271.1, 29/11 : écran servi dans Mes mails › Mes boîtes, `/mails/boites`, ouvert à tous ; retour OAuth Microsoft redirigé ; encart « Application Microsoft » réservé aux admins.)* **Constat du 29/11 — « Mes boîtes » inaccessible aux non-administrateurs** : le lien *Mes boîtes* de *Mes mails* mène à *Paramètres*, réservé aux admins. Un utilisateur ne peut donc ni ajouter sa boîte ni régler sa signature, alors que les boîtes sont personnelles (décision du 25/11). Les modèles ont été placés dans *Mes mails* pour cette raison. Piste : déplacer *Boîtes mail* (et la signature) au même endroit, ou ouvrir cette seule section aux utilisateurs.
- [x] **Étape 17 — PJ vers la GED et tri automatique** (règles explicites, l'IA propose, l'humain valide) — fait le 27/11 par le plan [mails-tri-pj](docs/plan-mails-tri-pj.md) : tri M4 (v1.253.0), PJ rangées M5 (v1.260.0)
- [x] **Étape 18 — Brouillon de réponse IA** validé par un humain, aucun envoi sans clic — fait le 27/11 (v1.262.0) : « ✨ Rédiger » avec consigne, IA locale (usage `rapport`, consigne `mail.reponse`), jamais GECO
- [x] *(03/12, v1.277.0 : banc `scripts/e2e-modules/lancer.sh` sur pile jetable — Rangement 40 contrôles (carte → plan sans IA → lot rangé → annulé, vérifié sur le disque), Mails 40 contrôles (GreenMail TLS : boîte → relève → lecture → brouillon → envoi + copie Envoyés → PJ vers la GED). Il a trouvé un défaut réel, corrigé : la structure IMAP n'était pas lue quand le serveur donne l'UID après BODYSTRUCTURE, PJ jamais inventoriées. Aides `docs/aide/mails-ecrire.md` et `docs/aide/rangement.md` (nouvelle, lien « Comment ça marche ? » dans Rangement), à publier par Thomas. Samba non utilisé : le rangement SMB a ses tests dédiés et le banc vise le chemin local ; README-UTILISATEUR inchangé (guide d'installation, la doc utilisateur vit dans le wiki).)* **Étape 19 — Tests de bout en bout et documentation** des deux modules

### 📓 Épic — Menu « REMARKABLE » : notes manuscrites (plan écrit, POUR PLUS TARD)

- [ ] **Chantier complet** (étapes 0 à 9) — demandé le 27/11/2026 ; rien n'est codé.

Plan : [docs/plan-remarkable.md](docs/plan-remarkable.md) (format prêt pour `/ecc:plan-orchestrate`).
Récupérer les notes de la tablette **en local** (SSH en Wi-Fi ou dépôt manuel ; le cloud seulement en
repli, comme sortie Internet confirmée), les **transcrire** avec le modèle de vision local, les
**corriger** (proposition IA, validée par Thomas), puis les **ranger** via le module Rangement avec
une proposition de dossier par l'IA. Réglage dans Paramètres › **Intégrations**.

- [ ] **Étape 0 — Cadrage** : modèle de tablette (Paper Pro : SSH = mode développeur, qui efface la tablette), mode d'accès, sens de synchro
- [ ] **Étape 1 — Données et réglages** (`remarkable_appareils`, `remarkable_notes`, section Intégrations)
- [ ] **Étape 2 — Client de la tablette** (transport injectable, fausse tablette pour les tests, lecture seule)
- [ ] **Étape 3 — Rendu des pages** (`.rm` v6 → PDF pour la GED + PNG pour la vision, `rmscene`/`rmc` épinglés)
- [ ] **Étape 4 — Transcription manuscrite** (usage `transcription_manuscrit`, Markdown, `[?]` sur l'illisible)
- [ ] **Étape 5 — Menu REMARKABLE** (arborescence, statuts, vue côte à côte manuscrit | transcription)
- [ ] **Étape 6 — Correction de la note** (enregistrement auto, différences IA à accepter, brut conservé)
- [ ] **Étape 7 — Ranger la note** (IA propose dossier, nom et tags ; déplacement par `deplacements.py`) — **dépend de l'épic Rangement, étapes 8 à 10** ; d'ici là, tags seulement
- [ ] **Étape 8 — (option) Envoyer un document vers la tablette** (action confirmée)
- [ ] **Étape 9 — Recette, aide utilisateur, livraison**

### 📚 Épic — « Doc des applis » → BookStack, un seul lieu de lecture — **étapes 1-2 en v1.281.0, étape 3 en v1.282.0**

- [~] **Chantier complet** (étapes 0 à 4). Question de Thomas le 27/11/2026 : « pourquoi une section
      Doc des applis alors que nous avons BookStack ? ».

Plan : [docs/plan-doc-applis-vers-bookstack.md](docs/plan-doc-applis-vers-bookstack.md) (format prêt
pour `/ecc:plan-orchestrate`). Le 16/11, deux canaux sont nés le même jour : un `.md` déposé, indexé
en GED et montré par la page (le Composeur Yealink), et un `manifeste.json` publié dans BookStack
(le cockpit). Cible : déposer = publié dans BookStack, et la page devient une supervision sous Wiki.

- [x] **Étape 0 — Cadrage** *(27/11, recommandations validées)* : D1 BookStack seul pour lire · D2 dépôt `.md` gardé et publié · D3 page → supervision sous Wiki · D4 plus d'index GED une fois le wiki réindexé
- [x] *(v1.281.0, 03/12 : `docs_cockpit.traiter_depot_md`, clés `depot:`, le `.md` jamais retiré ; ⚠️ `composeur-yealink` pas encore déclaré dans la passerelle → « en attente » tant que Thomas ne le déclare pas.)* **Étape 1 — Un `.md` déposé est publié dans BookStack** (manifeste implicite, republié si l'empreinte change)
- [x] *(v1.281.0, 03/12 : table `depots_docs_etat`, « lire dans le wiki », menu Wiki › Réception des docs.)* **Étape 2 — Écran de supervision** sous Wiki › Réception des docs (état, lien BookStack, alerte à 90 j)
- [x] *(v1.282.0, 03/12 : recommandation validée par Thomas — la GED garde ces docs, les questions IA (mode Question et chat) écartent les `.md` déjà publiés dans le wiki ; PDF et `.md` en attente restent interrogeables.)* **Étape 3 — Arrêter le double index GED**, une fois le wiki réindexé dans les questions
- [ ] *(⏸️ SUSPENDUE 03/12 par Thomas : le Composeur n'est plus utilisé ; non déclaré dans la passerelle (vérifié en prod), rien publié, livre 186 gardé. Convention à jour. Reprise = déclarer `composeur-yealink`, la recette suit.)* **Étape 4 — Convention, recette, livraison** (+ suppression du livre BookStack 186, en doublon)

### 🗂️ Épic — Un seul explorateur de dossiers (maquette A) — **✅ LIVRÉ en v1.272.0** (B, C et Doublons pour plus tard)

Plan : [docs/plan-explorateur-dossiers.md](docs/plan-explorateur-dossiers.md). Sept navigateurs de
dossiers différents ; cible = la colonne de droite de Rangement › Carte, généralisée. **Partir de `main`.**

- [x] **Étape 0 — Cadrage** *(28/11, Thomas : « go A »)* : D1 maquette A · D2 part en documents dans la GED · D3 B, C et Doublons pour plus tard
- [x] *(v1.272.0 : `components/explorateur/` — cartes, fil d'Ariane, tableau trié par poids, sélection multiple ; la Carte n'en garde que ses données et colonnes ; ordre identique (taille décroissante puis nom, côté serveur). Contrôle à l'œil AVEC données à faire en prod : la pile jetable n'a pas d'inventaire.)* **Étape 1 — Extraire `ExplorateurDossiers`** de `CarteInventaire` (Rangement inchangé à l'œil)
- [x] *(v1.272.0 : `services/dossiers_ged.py`, index `chemin text_pattern_ops` (base en en_US.utf8) ; PostgreSQL jetable à 300 000 documents : 160-250 ms à la racine, 78 ms en profondeur. Mesure sur la vraie base de prod à faire après déploiement : refusée en lecture par le garde-fou, à faire avec l'accord de Thomas.)* **Étape 2 — API `/api/documents/dossiers`** agrégée en SQL (< 500 ms à la racine de NAS-MATO)
- [x] *(v1.272.0 : bouton « Dossiers » à côté de « Tout afficher », `?vue=dossiers&chemin=` dans l'URL, fiche au clic sur un fichier.)* **Étape 3 — GED › vue « Dossiers »**
- [x] *(v1.272.0 : même composant, nouveau rendu ; dossiers de tête seulement envoyés (le serveur retire déjà tout le dessous) ; LIKE de la désindexation échappé au passage.)* **Étape 4 — Sources** : l'explorateur remplace `IndexedFolders` (désindexation inchangée)
- [x] *(v1.272.0 : aide `docs/aide/explorateur-dossiers.md`, à publier par Thomas dans Matothèque › Utilisation.)* **Étape 5 — Recette, aide, livraison**
- [x] *(v1.272.1, 30/11 : `services/desindexation.py`, cinq DELETE par dossier ; PostgreSQL jetable : 42 857 documents (+ métadonnées, embeddings, jobs) en 1,7 s au lieu de ~50 s, aucun job orphelin.)* **Désindexation lente** *(constat du 29/11)* : la route supprime document par document par l'ORM — ~50 s pour 42 857 documents. Piste : un `DELETE` SQL par dossier (les clés étrangères sont en `ON DELETE CASCADE`), en tâche de fond pour un très gros dossier.
- [ ] **Pour plus tard** (décision D3) : maquette B (Créer › Parcourir), maquette C (fenêtre « Choisir un dossier »), Doublons › Copies sur disque dans l'explorateur.

### 🧭 Épic — Cohérence, structure, sécurité et performance (audit du 05/12/2026) — **plan écrit, rien codé**

> Plan : [docs/plan-coherence-structure-2026-12.md](docs/plan-coherence-structure-2026-12.md) — cinq relectures
> en lecture seule de v1.289.0 (frontend/menus, backend/modules, sécurité, plans/ROADMAP, performance),
> 17 étapes en 5 lots, une commande `/orchestrate` par étape en fin de plan. Décisions 🧑‍⚖️ listées en fin de plan
> (menu cible, liste blanche LAN, défaut `auth_active`, migrations numérotées ou Alembic, RAM du LXC).

**Lot A — Sécurité**
- [ ] 1. Contenus non fiables : export PDF (WeasyPrint `url_fetcher`, HTML assaini), ZIP passé à ClamAV, cadre « donnée non fiable » dans les prompts
- [ ] 2. Sorties réseau sous garde (iCal, testeurs IMAP/SMTP/DAV), limite de tentatives de login, alerte si `auth_active` est faux
- [ ] 3. En-têtes web (CSP, frame-ancestors…), `SECRET_KEY` hors du volume sauvegardé, dépendances montées + `pip-audit` en CI

**Lot B — Vérité documentaire**
- [ ] 4. Plans : bandeau d'état sur les 49 plans, 7 en-têtes faux corrigés, doublons fusionnés (HF, Logs, BookStack), README réécrit
- [ ] 5. ROADMAP rangée par thème (Fait / En cours / À faire / Idées), « Sessions » déplacées dans `docs/roadmap-archive.md`
- [ ] 6. CLAUDE.md remis au niveau du code (modules par thème, sources de vérité, flux sans n8n, règles de mémoire)

**Lot C — Frontend : navigation et modèles de vue**
- [x] 7. Menu principal par thèmes (comme Paramètres), Journaux visibles, un seul nom par page — **v1.290.0** (menu cible du plan appliqué ; Administration reste ouverte aux utilisateurs)
- [ ] 8. Un seul explorateur de dossiers (SmbFolderPicker, IndexedDocsTree, PartagesSource, IndexedFolders → maquette A)
- [ ] 9. Une carte document, une confirmation, une fonction de taille, un helper glisser-déposer
- [ ] 10. Code mort (7 composants, 4 hooks, chaîne d'upload, `organizeApi` + 15 méthodes), `models/__init__` complet, 2 endpoints sans client

**Lot D — Backend : architecture en couches**
- [ ] 11. Le métier sort des routeurs (29 imports `services → routers`, 12 `routers → routers`), test d'architecture
- [ ] 12. L'extraction passe par le worker durable ; verrou Tika partagé entre processus ; une seule liste de handlers
- [ ] 13. Une seule source de configuration (`settings.ollama_*`, `os.environ`, `whisper-1` en dur, champs morts)
- [ ] 14. Monolithes découpés : `init_db` 459 l. → migrations numérotées 🧑‍⚖️, `job_worker` → `scheduler/`, `system.py`, `documents.py`

**Lot E — Performance**
- [ ] 15. Requêtes : plus de `length(texte_extrait)`, lots sans texte, index `date_import`/jobs/embeddings, `LIKE` échappés, `ef_search`
- [ ] 16. Infra : PostgreSQL réglé + `mem_limit` 🧑‍⚖️ RAM du LXC, healthcheck du worker, session en cache, httpx partagé, nginx gzip
- [ ] 17. Frontend : `usePolling` (pause onglet caché), `/api/jobs/summary`, `SettingsPage` < 500 lignes


## 📝 Backlog — idées à cadrer (besoins 4+)

### ⚠️ Ne plus masquer une commande faute de donnée (leçon v1.84.3)

- [x] **Auditer les `&&` qui conditionnent un bouton à une donnée.** *(FAIT v1.213.2, 24/11 : 4 commandes
      corrigées — « Explorer un dossier » de Doublons, Liens, Paramètres › images sans source, « Valider »
      d'une proposition de rangement sans destination ; textes dans `utils/commandeIndisponible.ts` ; les
      autres `&&` relèvent de l'état d'écran ou des droits.)* Le bouton « Diffuser »
      était écrit `r.flux_url && <bouton/>` : aucune ressource du seed ne portant de flux, il
      n'est **jamais apparu**. Fonction livrée, testée, déployée — et cherchée en vain par
      l'utilisateur. Une commande absente ne s'explique pas : mieux vaut l'afficher, grisée, et
      dire ce qu'il lui manque. Passer en revue les autres conditions de ce type.
- [x] **Afficher l'état « défini » des six autres secrets** *(LIVRÉ v1.213.1, 24/11 : composant `SecretEnregistre` + `utils/secretsConfig`, les huit secrets de Paramètres)* (`bookstack_token_secret`,
      `huggingface_token`, `huggingface_password`, `gdrive_client_secret`, `dropbox_app_secret`,
      `transcription_api_key`). Le mécanisme `secretsDefinis` existe depuis v1.84.3, il n'est
      câblé que sur `ha_token`. Même défaut partout : champ vide lu comme « non enregistré ».
- [x] **`hidden="until-found"` sur `CollapsibleSection`** *(LIVRÉ v1.214.0, 24/11 : attribut posé par ref, écouteur `beforematch` natif, repli `hidden` nu si non supporté, vérifié dans Chrome par fragment `#:~:text=`)* (retour de la session `_modele`).
      Un `hidden` nu retire le contenu de la recherche du navigateur exactement comme le
      démontage — `until-found` le laisse indexable et **déplie la section** quand le Ctrl+F y
      trouve un mot. Trois pièges : React ne câble pas `beforematch` (`addEventListener` sur une
      ref), il faut resynchroniser l'état React car le navigateur retire l'attribut lui-même, et
      Firefox/Safari retombent sur un `hidden` ordinaire (pas de régression, pas de gain).
      `demonterSiReplie` reste nécessaire sur la section d'audit : `until-found` **rend** le
      contenu, donc monte ses effets.
- [ ] **Renseigner les URL de flux RSS des 8 podcasts** de « Devenir parent ». Elles se
      saisissent désormais depuis le panneau « Diffuser » de chaque fiche. ⚠️ Ne pas les
      inventer : une URL de flux plausible mais fausse donne un échec silencieux.


Pistes retenues, à prioriser/chiffrer avant d'en faire des phases :

- [ ] **Noms parlants pour les médias** *(demande de Thomas, 24/11/2026, pour plus tard)* : plus de
      « MULTI », « TRUEFRENCH », « FullBlu-Ray », « x264 », « DTS-HD » ni de points — seulement le nom de
      l'œuvre (`Zootopie.2016.MULTI…iso` → `Zootopie (2016).iso`) pour films, dessins animés, spectacles
      (les épisodes le sont déjà depuis v1.187), **dossier du film compris** (décision du 24/11). Proposé, validé et rangé par Thomas. Plan en 5 étapes :
      [docs/plan-renommage-noms-parlants.md](docs/plan-renommage-noms-parlants.md).
- [ ] **Renommage automatique** des fichiers selon une convention (date, thème, entités IA détectées) — proposition + validation, jamais en écrasant l'original sans confirmation
- [x] *(audit 24/11 : livré v1.11.0 (_ocr_fallback par la vision) + OCR Tesseract de Tika full.)* **OCR des scans** : fallback `glm-ocr`/Tesseract quand Tika ne sort pas de texte (PDF images, photos de documents)
- [~] *(audit 24/11 : authentification + rôles admin / utilisateur (v1.145 → v1.162) ; reste : accès par dossier ou catégorie, liens de partage internes.)* **Partage & permissions** : auth + rôles (utilisateur / admin / super-admin, cf. modèle), accès par dossier/catégorie, liens de partage internes
- [~] *(audit 24/11 : cloche (v1.178.0) + notifications Windows (v1.218.0) ; reste : « nouveau document », « échec d'indexation », mail ; le webhook n8n est sans objet.)* **Alertes / notifications** : nouveau document, doublon détecté, échec d'indexation (mail + webhook n8n/Discord, cf. modèle)
- [x] *(audit 24/11 : livré v1.23.0 : un déplacement (même empreinte) met à jour le chemin (sync_service._apparier_deplaces).)* **Réindexation au renommage** : si un dossier est renommé/déplacé sur le NAS, détecter
      (par hash : même contenu, nouveau chemin) et mettre à jour l'index au lieu de créer des
      doublons / laisser des entrées orphelines
- [x] **Gestion des dossiers indexés (persistante)** : après indexation, la Source **reste** et
      affiche un **arbre des dossiers indexés** (SOURCE → dossier parent déplié → sous-dossiers
      pliés) avec **cases à cocher + tout cocher/décocher** pour **ajouter/retirer** des dossiers
      de l'index (désindexer = retirer de la GED, sans toucher aux fichiers du NAS)
  - [x] Backend : `GET /api/sources/{id}/indexed` (arbre dérivé des docs) + `POST .../deindex`
        (retire de l'index) — testé (745 docs, share `home`)
  - [x] Frontend : `IndexedFolders.tsx` — bouton « Indexés » par source, arbre repliable
        (parent déplié / sous-dossiers pliés) + cases à cocher + tout cocher/décocher +
        bouton « Retirer de l'index » (modale de confirmation) — testé (745 docs)
- [x] *(audit 24/11 : livré v1.27.0 (Journaux › Traçabilité) + v1.153.0 (auteur, écritures, exports) ; chat depuis v1.215.0.)* **Système de log / audit** : « qui a fait quoi » — journal des actions (indexation,
      déplacement doublons, ajout/suppression source, désindexation…) avec date + acteur,
      consultable dans l'UI (et lié aux rôles une fois l'auth en place)
- [x] *(audit 24/11 : livré v1.8.0 : catalogue des médias sans téléchargement (statut catalogued).)* **Indexation média raisonnée** : ne pas télécharger des Go de vidéos via SMB juste pour
      cataloguer — cataloguer par métadonnées (nom/taille/EXIF) sans fetch complet pour les gros médias
- [x] **🧹 Normalisation tags/catégories (accents + casse)** — *backend LIVRÉ 12/07, **UI livrée 16/07*** :
      config `acronymes` éditable (`[{sigle, definition}]`, 31 par défaut) + `POST /api/system/normaliser-metadata`
      (fusionne variantes accent/casse ; acronyme connu → MAJUSCULES ; sauvegarde `storage/backup-normalisation.json`,
      réversible/idempotent). **UI** : Paramètres › Maintenance → bouton « Normaliser » + éditeur du dictionnaire
      d'acronymes (`AcronymesEditor`, auto-save). Testé live (975 tags + 29 catégories normalisés).
- [x] **📚 Regroupements de documents — analyses & rendus formatés** *(demande user 12/07 · backend LIVRÉ 13/07 ·
      **UI livrée 16/07**)* : table `regroupements` + CRUD `/api/regroupements` + `POST /{id}/analyser` (tâche
      durable → rendu markdown stocké, exportable). **UI** : page `/regroupements` (liste + détail : docs, consigne
      + modèle propres au groupe, « Analyser » suivi du job, rendu markdown + export PDF/DOCX) ; **création depuis
      la GED** (bouton « Regroupement » dans la barre d'actions de masse → modale de nommage). Lien sidebar. Testé.
  - Créer un **« regroupement »** nommé = ensemble de documents sélectionnés, **persistant** (réutilisable).
  - **Analyse du regroupement** avec **prompt + choix du modèle** (routage par usage) → **rendu dans un
    document PRÉ-FORMATÉ** (réutilise le pipeline Rapports/génération + export PDF/DOCX).
  - **Analyse SPÉCIFIQUE** propre à ce regroupement (prompt/consigne dédiés au groupe, **rejouable**),
    distincte d'un rapport ad hoc.
  - Base technique déjà présente : sélection multiple GED (`gedSelectionStore`), génération
    (`/generate/report`), export. Manque : **persistance du regroupement** (table + CRUD) + attache
    prompt/modèle/rendu + éventuel template de mise en forme.
- [x] **💾 Sauvegarde de la base de données — Phase 2 AUTO livrée (17/07)** :
  - **🔴 Bug racine corrigé** : ni le backend ni le worker ne montaient `storage/backups` (compose prod)
    → **toute sauvegarde, même MANUELLE, était éphémère** (perdue à chaque recréation de conteneur, donc
    à chaque déploiement) → `/system/backups` vide en prod. Compose : `storage/backups` monté sur
    init+backend+worker via **`${BACKUP_DIR:-./storage/backups}`** (pointer vers un montage **externe**
    NAS/NFS recommandé — survit à la perte du LXC ; idée user).
  - **Auto** : `job_worker._backup_scheduler` — `pg_dump` toutes les N h dans le worker + purge
    (`backup.prune`), config à chaud `backup_auto_heures` (défaut 3, 0=off) / `backup_retention`
    (défaut 8). UI Paramètres → Maintenance (intervalle + rétention). Doc `proxmox-deployment.md` +
    `.env.proxmox.example` (montage NAS). *(auto désactivé en DEV pour ne pas remplir le disque.)*
  - ⚠️ **Incident 17/07 qui l'a motivé** : la base prod a été **réinitialisée** lors du déploiement
    1.17.0 (80k docs perdus). **Restaurée dev→prod le 17/07** (dump v16, 56 081 docs + 72 923 embeddings ;
    pièges : format pg_dump v17≠serveur v16 → restaurer via conteneur backend ; disque LXC saturé →
    `pct resize +10G`). Reconfig post-restau : mot de passe NAS + URLs Ollama/n8n (config venait de dev).
  - [x] **Sauvegardes tronquées par les déploiements** *(constat prod 28/11/2026, corrigé v1.262.1)* :
    3 des 8 dumps gardés faisaient 2,2 Go au lieu de 4,3 (pg_dump tué par le redémarrage du worker),
    et chaque démarrage relançait un dump. Écriture en `.dump.partial` renommé au succès, échéance
    calculée depuis la dernière sauvegarde, verrou de fichier API/worker.
  - [x] **Copie hors du LXC — déjà assurée par Proxmox** *(vérifié 28/11/2026)* : le job vzdump « SAV de VM
    Proxmox » sauvegarde TOUT le LXC 102 (dumps compris) chaque nuit à 1:00 vers **Proxmox Backup Server
    sur le NAS** (7 j / 4 sem. / 6 mois). Le montage NAS ci-dessous devient inutile. Limite : NAS unique —
    sa perte emporte documents ET sauvegardes, sauf copie du NAS lui-même (Hyper Backup / USB).
  - [-] ~~**Montage NAS externe pour les backups**~~ *(abandonné 28/11 : couvert par PBS)* :
    monter un partage NAS (NFS/CIFS) sur le LXC et pointer **`BACKUP_DIR`** dessus (`.env`) → les dumps
    auto atterrissent **hors du LXC** (survivent à une perte du conteneur/LXC). Aujourd'hui : backups sur
    `./storage/backups` (disque LXC, persisté). CIFS → options de montage `uid=10001,gid=10001`.
  - [x] *(25/11, v1.228.0 : dépôt PGDG, client 16.16 ; dump de la nouvelle image relu par le pg_restore 16
    du conteneur postgres — vérifié sur base jetable.)* **Épingler `postgresql-client-16`** dans `backend/Dockerfile` (dépôt PGDG) → les dumps auto
    seront en **v16**, restaurables directement par le conteneur postgres (fin du piège v17/v16).
  - **Évolutions sécurité/stockage demandées (user 17/07 soir)** :
    - [ ] **1 — Chiffrer la sauvegarde** : option « sauvegarde chiffrée » → **demander une passphrase**
      (dump `pg_dump | gpg -c` ou équivalent). La passphrase n'est PAS stockée en clair ; restauration =
      re-saisie. À câbler avec le manuel ET l'auto.
    - [ ] **2 — Suppression d'une sauvegarde protégée par mot de passe** : bouton « Supprimer » par ligne
      du tableau, **garde-fou = mot de passe** (créer d'abord un **mot de passe de protection des backups**
      dédié). Empêche une suppression accidentelle/malveillante d'un dump.
    - [-] *(SANS OBJET, 02/12/2026 : Proxmox Backup Server sauvegarde chaque nuit le LXC 102 ENTIER, dumps compris, sur le NAS — confirmé par Thomas.)* **3 — Sauvegarder sur le NAS / emplacement réseau** : au-delà de `BACKUP_DIR` (montage LXC),
      prévoir une **connexion réseau configurable** (SMB/NFS/…) depuis l'UI pour écrire les dumps sur le
      NAS ou un autre stockage — recoupe « Montage NAS externe » ci-dessus, mais **piloté depuis l'appli**.
      *(⚠️ 100 % local : cette connexion réseau reste sur le LAN — pas de sortie Internet.)*
- [x] *(audit 24/11 : manuelle + bouton livrés ; l'automatique aussi (17/07).)* **💾 (Phase 1, historique)** *(manuelle livrée 12/07 + **bouton UI livré 16/07** :
      `POST /api/system/backup-db` (pg_dump `-Fc` → `storage/backups/`, ~600 Mo) + `GET /system/backups` ;
      Paramètres › Maintenance → bouton « Sauvegarder » + date/taille de la dernière. Restauration = `pg_restore`
      documentée. Phase 2 auto/planifiée = plus tard)* (donnée critique : index documents, **métadonnées IA**,
      embeddings, plans de réorganisation, journal corbeille…) — *(demande user 02/07)* :
  - **Phase 1 — manuel (d'abord)** : **dump PostgreSQL** (`pg_dump`) déclenchable depuis Paramètres
    (bouton) et/ou script documenté, + **restauration** ; sortie stockée **hors conteneur**
    (volume/host). Inclure au besoin les fichiers `storage/` (ex. `backup-accents.json`).
  - **Phase 2 — automatique (future release)** : sauvegarde **planifiée** (cron / worker durable),
    **rotation + rétention**, éventuellement **chiffrée**. **S'inspirer de `sapyn`** (mécanisme de
    backup déjà en place dans ce projet — cf. `O:\Github\sapyn`).

---

## 💭 Réflexion pour plus tard (idées non planifiées — NE PAS CODER sans validation)

> Pistes à mûrir. Rien ici ne doit être implémenté tant que l'utilisateur ne l'a pas explicitement
> sorti de cette section.

- 🅿️ **Responsive / multi-équipement (PC · tablette · smartphone)** — *⏸️ pour plus tard, ne pas
  coder sans validation* — **MAJ 23/07 : l'utilisateur veut désormais l'adaptation smartphone**
  (« Matothèque n'est pas du tout adaptée au smartphone »). Remplace la position du 01/07 (« on
  garde la nav verticale »). Chantier à cadrer :
  - **Menu burger** : la sidebar verticale (`w-52` fixe) se replie en menu hamburger dès qu'une
    largeur / un zoom franchit un seuil (breakpoint Tailwind, ex. `< md`) ;
  - **Marges automatiques** : espacements et gouttières qui s'adaptent à la largeur (padding
    responsive, pas de valeurs fixes qui débordent sur petit écran) ;
  - **Audit page par page** : Créer (3 colonnes → empilées), GED (grille adaptative), Paramètres,
    Sources, Doublons… ; grilles/tuiles fluides, tableaux qui scrollent horizontalement,
    champs & modals tactiles (zones de tap ≥ 44 px) ;
  - viser un vrai **mobile-first sur les écrans étroits** sans dégrader le desktop.

---

## Changelog versionné

Le détail des versions est tenu dans [CHANGELOG.md](CHANGELOG.md).
Chaque release passe par `scripts/release.ps1 -Version X.Y.Z -Message "…"`
(bump `VERSION` + tag `vX.Y.Z`), puis `scripts/deployer.ps1` construit les images, les pousse au registre
**Gitea** et déploie sur le LXC — le tag seul ne construit rien (GHCR abandonné).
