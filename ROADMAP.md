# ROADMAP — Matothèque

> **Version du code** : 1.291.0 (lue dans `VERSION`) · **Version prod** : voir `/api/version` sur le LXC « docker » (192.168.42.83) · **Date** : 05/12/2026.
> Le numéro affiché sous « Matothèque » en haut à gauche de l'appli se compare à `VERSION` : un écart signifie que la prod est en retard.
> Historique (séances d'usage, anciennes phases, chantiers cadrés en détail) : [docs/roadmap-archive.md](docs/roadmap-archive.md). Le [CHANGELOG](CHANGELOG.md) fait foi pour les versions.

---

## 0. Comment lire

- Légende : `[x]` fait · `[~]` en cours (partiel, avec « reste : … ») · `[ ]` à faire, validé · `[-]` abandonné ou sans objet.
- Un item = un renvoi vers `docs/plan-*.md` (section §) ou vers `CHANGELOG vX.Y.Z`. Aucune séance datée ici : le détail des séances est dans l'archive.
- Un plan terminé = une ligne « Fait » dans son thème. Un plan en cours = une ligne « En cours » avec « reste : … » et son responsable (code, ou **Thomas** pour ce qui relève de lui).
- Les blocs « En cours » et « À faire » ne répètent pas une case déjà archivée : ils renvoient à la ligne d'origine. Une case n'est comptée qu'une fois.
- Les thèmes suivent le menu cible du plan de cohérence (étape 7 : menu par thèmes). Une nouvelle fonctionnalité prend un thème, sinon on en propose un.
- Chaque thème a quatre blocs : Fait, En cours, À faire, Idées. Un élément d'Idées ne se code pas sans validation.

---

## 1. Créer

Rapports, comparatif, présentations, projets, musique, vidéo.

### Fait

- v1.88.0 — Rapports libres, remplissage de templates, tableau comparatif multi-groupes et synthèse IA des écarts.
- v1.10.0 — Présentations : sélection dans la GED, diaporama IA, export PPTX, visionneuse reveal.js (détail : archive, épic « Sélection multiple GED + Présentations »).
- v1.129.0 — Grille d'analyse des offres (RAO) remplie depuis Créer ([docs/plan-comparatif-rao.md](docs/plan-comparatif-rao.md)).
- v1.135.0 → v1.135.4 — Créer une musique (style, traduction, rendu).
- v1.136.0 — Projets : commencer, mettre en brouillon, reprendre ([docs/plan-projets-creer.md](docs/plan-projets-creer.md)).
- v1.137.0 → v1.137.1 — Créer une vidéo : un dessin scanné qui s'anime.
- v1.222.0 — « Remplir un modèle » suivi dans le panneau Résultat.
- v1.151.0 — La pause IA ne bloque plus Créer.
- v1.227.0 — Tuile « Courrier / mail » dans Créer (suite en 5).

### En cours

- Aucun item ouvert.

### À faire

- Présentations, options restantes (archive, épic « Sélection multiple GED + Présentations », Inc. 1 et 2) : **réordonner, retoucher et supprimer les diapos : fait le 24/12/2026 (v1.390.0)** ; **images dans les diapos : fait le 25/12/2026 (v1.391.0)** ; **entrée « depuis une liste » dans l'assistant : fait le 25/12/2026 (v1.392.0)**. Épic clos ; restent dans l'archive « Surprends-moi » et des extraits de texte dans les diapos, sur demande.

### Idées

- Aucune idée ouverte à ce jour.

---

## 2. Documents & GED

Indexation, partages NAS, explorateur, recherche, scans, doublons, regroupements, liens.

### Fait

- v1.8.0 — Sources SMB (NAS-MATO) : parcourir un partage, cocher, indexer la sélection, identifiants chiffrés ; catalogue universel (médias catalogués sans téléchargement).
- v1.23.0 — Un déplacement sur le NAS met à jour le chemin, sans créer de doublon.
- v1.32.0 — Doublons avancés : scan, quarantaine `DOUBLON-MATOTEQUE`, photos floues ; v1.174.0 — dédup en trois passes et logique unique (Rangement).
- v1.33.0 — Liens documentaires BC ↔ facture ; v1.81.0 — Matothèque complète ses propres liens.
- v1.11.0 — OCR de repli (vision puis Tesseract via Tika full) ([docs/plan-ocr-qualite.md](docs/plan-ocr-qualite.md)).
- v1.133.0 — Surveiller un dossier, pas tout le NAS.
- v1.205.0 — Recherche hybride : fusion RRF validée par la mesure B0 ([docs/plan-recherche-pertinence-seuil.md](docs/plan-recherche-pertinence-seuil.md)).
- v1.212.0 — Un dossier fermé sur le NAS n'arrête plus l'indexation ; v1.225.0 — indexation d'un partage au fil du parcours.
- v1.236.0 — Scans : l'IA propose le nom et le dossier ([docs/plan-scan-vers-ged.md](docs/plan-scan-vers-ged.md)).
- v1.272.0 — Un seul explorateur de dossiers : GED › Dossiers, Sources, Rangement ([docs/plan-explorateur-dossiers.md](docs/plan-explorateur-dossiers.md)). Regroupement par dossier source NAS livré ici (requalifié le 05/12).
- v1.272.1 — Retirer un dossier de l'index en une à deux secondes.
- v1.285.0 — Synchro du NAS partage par partage ; v1.288.0 — partages un par un dans Paramètres › Sources ; v1.289.0 — un traitement par partage (tout, texte sans IA, catalogue seul).
- v1.286.0 — Un fichier déplacé sur le NAS garde sa fiche.
- v1.287.0 — Outil de fusion `home` → `homes/Tom`, fusion faite en prod le 04/12/2026 ([docs/plan-partages-nas.md](docs/plan-partages-nas.md)). *(Depuis v1.365.0, la cible du NAS — partages, groupes, matrice, lecteurs — vit dans **Rangement › Partages & droits** (§ 4 ci-dessous), relevé NetSight à l'appui ; [docs/plan-reorganisation-nas-mato.md](docs/plan-reorganisation-nas-mato.md) reste le relevé d'origine.)*
- Plan partages NAS terminé le 05/12/2026 : étape 8, le NAS est lu avec le compte `svc-ged`.

#### 🗂️ Épic — Un seul explorateur de dossiers (maquette A) — **✅ LIVRÉ en v1.272.0** (B et C en v1.300.0, Doublons en v1.330.0)

Plan : [docs/plan-explorateur-dossiers.md](docs/plan-explorateur-dossiers.md). Sept navigateurs de
dossiers différents ; cible = la colonne de droite de Rangement › Carte, généralisée. **Partir de `main`.**

- [x] **Étape 0 — Cadrage** *(28/11, Thomas : « go A »)* : D1 maquette A · D2 part en documents dans la GED · D3 B, C et Doublons pour plus tard
- [x] *(v1.272.0 : `components/explorateur/` — cartes, fil d'Ariane, tableau trié par poids, sélection multiple ; la Carte n'en garde que ses données et colonnes ; ordre identique (taille décroissante puis nom, côté serveur). Contrôle à l'œil AVEC données à faire en prod : la pile jetable n'a pas d'inventaire.)* **Étape 1 — Extraire `ExplorateurDossiers`** de `CarteInventaire` (Rangement inchangé à l'œil)
- [x] *(v1.272.0 : `services/dossiers_ged.py`, index `chemin text_pattern_ops` (base en en_US.utf8) ; PostgreSQL jetable à 300 000 documents : 160-250 ms à la racine, 78 ms en profondeur. Mesure sur la vraie base de prod à faire après déploiement : refusée en lecture par le garde-fou, à faire avec l'accord de Thomas.)* **Étape 2 — API `/api/documents/dossiers`** agrégée en SQL (< 500 ms à la racine de NAS-MATO)
- [x] *(v1.272.0 : bouton « Dossiers » à côté de « Tout afficher », `?vue=dossiers&chemin=` dans l'URL, fiche au clic sur un fichier.)* **Étape 3 — GED › vue « Dossiers »**
- [x] *(v1.272.0 : même composant, nouveau rendu ; dossiers de tête seulement envoyés (le serveur retire déjà tout le dessous) ; LIKE de la désindexation échappé au passage.)* **Étape 4 — Sources** : l'explorateur remplace `IndexedFolders` (désindexation inchangée)
- [x] *(v1.272.0 : aide `docs/aide/explorateur-dossiers.md`, à publier par Thomas dans Matothèque › Utilisation.)* **Étape 5 — Recette, aide, livraison**
- [x] *(v1.272.1, 30/11 : `services/desindexation.py`, cinq DELETE par dossier ; PostgreSQL jetable : 42 857 documents (+ métadonnées, embeddings, jobs) en 1,7 s au lieu de ~50 s, aucun job orphelin.)* **Désindexation lente** *(constat du 29/11)* : la route supprime document par document par l'ORM — ~50 s pour 42 857 documents. Piste : un `DELETE` SQL par dossier (les clés étrangères sont en `ON DELETE CASCADE`), en tâche de fond pour un très gros dossier.

#### Détail des livraisons du backlog (cases à jour)

- [x] *(audit 24/11 : livré v1.11.0 (_ocr_fallback par la vision) + OCR Tesseract de Tika full.)* **OCR des scans** : fallback `glm-ocr`/Tesseract quand Tika ne sort pas de texte (PDF images, photos de documents)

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

### En cours

- Aucun item ouvert côté partages NAS. Les accès par dossier et les liens de partage sont en 8.

### À faire

- [~] **Factures des tiers — EDF, Foncia, Free, CDC, Veolia, Amazon…** ([docs/plan-factures-tiers.md](docs/plan-factures-tiers.md)) : déclarer les tiers dans **Paramètres › Intégrations › Tiers et factures**, puis récupérer leurs factures dans la GED par trois voies, dans l'ordre — mail (reconnaître l'expéditeur, ranger la PJ), dépôt (glisser les PDF téléchargés), portail (espace client, un connecteur à la fois, autorisation éteinte par défaut) — et signaler les mois manquants. Demande de Thomas le 26/12/2026 ; plan écrit le 26/12 ; **D1 à D6 et D8 validées par Thomas le 26/12** ; D7 ouverte (qui est « CDC »). Étape 1 (registre des Tiers dans Paramètres) faite en v1.416.0 ; règle commune « jamais deux fois la même facture » ajoutée (§ 2 bis, demande de Thomas) ; suivante : étape 2 (voie mail).

#### 🔍 Épic — Rendre les Dossiers trouvables depuis la GED (3 lots livrés, v1.313.0 à v1.315.0)

**Plan détaillé : [docs/plan-ged-dossiers.md](docs/plan-ged-dossiers.md)** — demandé le 06/09/2026.

Aujourd'hui la GED et les Dossiers sont deux catalogues qui ne se parlent pas : chercher
« sommeil du nourrisson » rend les PDF et **rien** des 25 podcasts de « Devenir parent ».

- [x] *(v1.313.0 : encadré « Dans vos dossiers » dans la GED, bouton « Indexer ce dossier » ; table
      `vecteurs_dossiers` à part plutôt qu'une colonne d'`embeddings`.)* **Lot 1 — les ressources trouvables.**
      Indexation du texte déjà en base (titre, note, résumé IA, tags), résultats typés dans la recherche.
      Aucune sortie réseau : seul Ollama local travaille. *Utile seul.*
- [x] *(v1.314.0 : bouton « Lire les flux et indexer les épisodes », encadré « Épisodes de podcast »
      avec Diffuser ; vecteurs dans `vecteurs_episodes`.)* **Lot 2 — les épisodes de podcast.** Table `episodes_podcast` (dédup par `guid`), le
      endpoint `episodes` persiste au lieu d'oublier, file d'attente pour ~12 000 embeddings
      **respectant la Pause IA** (Ollama partagé avec FOULÉE). Résultat « épisode » avec son
      bouton Diffuser. ⚠️ Lecture des flux = **action groupée confirmée**, jamais un cron.
- [x] *(v1.315.0 : « Sur le même sujet » dans la fiche d'un document, « Des épisodes ou ressources sur ce
      sujet ? » dans la fiche d'un jalon ; filtre relatif mesuré.)* **Lot 3 — la proposition.** Depuis un document ou un jalon du planning, suggérer les
      ressources qui en parlent. Reste une **proposition** : rien ne se lance tout seul.

**Trois refus inscrits au plan** (pour ne pas les redécouvrir) : ne pas transformer les
ressources en `documents` (la table est bâtie autour d'un fichier — chemin, hash, extension —
qu'un épisode n'a pas) ; ne pas rafraîchir les flux automatiquement (sortie réseau sans clic,
contraire à l'invariant du projet) ; ne pas indexer les descriptions complètes d'épisodes
d'emblée (pavés de sponsors identiques d'un épisode à l'autre → bruit).

- [x] **Suite reportée par D3** : maquettes B (Créer › Parcourir) et C (« Choisir un dossier ») livrées en v1.300.0 ; Doublons › Copies sur disque « Par dossier » en v1.330.0.

### Idées

- Pistes archivées, à ne pas coder sans validation : miniatures et aperçu des doublons, facettes combinables (extension × thème × date).

---

## 3. Intelligence artificielle

Routage, modèles, lots, prompts et RAG, HuggingFace, Q&R.

### Fait

- v1.8.0 — Administration des modèles IA : détection des mises à jour et téléchargement depuis l'interface.
- v1.51.0 — Assistant Questions → Réponse ancrée, phase 1 ([docs/plan-assistant-questions-reponses.md](docs/plan-assistant-questions-reponses.md)).
- v1.59.6 — HuggingFace : test de connexion fiabilisé ([docs/plan-catalogue-huggingface.md](docs/plan-catalogue-huggingface.md)).
- v1.108.0 — Le tableau des modèles se met à jour seul ; v1.108.1 — la vision retrouve son modèle dédié.
- v1.109.1 — « Relancer l'IA » ne tourne plus à vide (1 220 documents).
- v1.116.0 — Mise à jour des modèles refonctionne derrière la passerelle AIGUILLEUR.
- v1.125.0 et v1.127.0 — Voyant IA via la passerelle ; échecs IA visibles par modèle.
- v1.163.0 — L'IA dit à la passerelle ce qu'elle fait (en-têtes X-AI).
- v1.165.0 — Le traitement de fond travaille un modèle à la fois ; v1.166.0 — listes de modèles groupées par origine ; v1.169.0 — une IA indisponible ne déclenche plus de tempête de relances.
- v1.175.1 — Registre unique des prompts ; v1.200.1 à v1.203.0 — prompts système dans Paramètres, consignes essentielles protégées ([docs/plan-prompts-et-rag-apprenant.md](docs/plan-prompts-et-rag-apprenant.md)).
- v1.205.0 → v1.211.0 — Prompts et RAG qui apprend : mesures B0 à B7 (journal, retours, faits, corrections).
- v1.254.0 — Les lots IA cèdent la carte aux transcriptions Voxtral ([docs/plan-lots-ia-par-modele.md](docs/plan-lots-ia-par-modele.md)).
- v1.369.0 — Un usage peut être confié à l'AIGUILLEUR (« Choisi par l'AIGUILLEUR ») : Matothèque envoie l'intention, plus un nom de modèle ; l'enrichissement est le premier usage confié (23/12/2026).
- v1.371.0 — Le plan de classement (Rangement, scans) peut lui aussi être confié à l'AIGUILLEUR (intention « plan ») (23/12/2026).
- v1.372.0 — Paramètres : lycostorrent et SeedMover réunis dans une seule section « Téléchargements » (23/12/2026).
- v1.373.0 — Onglet « Téléchargements » dans la barre du haut : « Chercher un média — lycostorrent » et « Transferts — SeedMover » (23/12/2026) ; **remis sous Intégrations en v1.380.1** (24/12, demande de Thomas), mêmes adresses.
- v1.394.0 → v1.397.0 — RAG de la GED ouvert aux autres applis locales (piste C, 25/12/2026) : jeton `mato_…` avec un périmètre de documents (sources, partages, catégories ; refus par défaut), `POST /api/rag/passages` et `POST /api/rag/question` (réponse ancrée par l'IA locale, jamais GECO), écran « Périmètre GED » dans Paramètres › Utilisateurs › Jetons, Journaux (origine « Autres applis »), contrat [docs/api-rag-applis.md](docs/api-rag-applis.md), banc `scripts/banc-rag-applis`. Plan : [docs/plan-rag-applis.md](docs/plan-rag-applis.md). Reste à Thomas : créer le jeton « NetSight MATO », cocher son périmètre, transmettre le contrat à la session NetSight.

### En cours

- Prompts et RAG : les pistes A, B et C sont finies (C = RAG ouvert aux applis, v1.394.0 → v1.397.0, 25/12/2026) ; B8 reste conditionnel à une preuve ([docs/plan-prompts-et-rag-apprenant.md](docs/plan-prompts-et-rag-apprenant.md)). Responsable : code pour B8 ; **Thomas** pour le jeton « NetSight MATO » et son périmètre.

### À faire

- Administration des modèles IA, option restante : **fait le 24/12/2026 (v1.389.0)** — supprimer un modèle (nom recopié, refus tant qu'un réglage le désigne, journal) et saisir librement un modèle Ollama ou `usage:<intention>`. Détail : archive, « Administration des modèles IA ».

### Idées

- Passe vision à la demande sur les photos (seuil de taille) et reconnaissance faciale : archive, Besoins prioritaires, Phase 2. La reconnaissance faciale est une donnée biométrique : usage local et personnel seulement, à cadrer avant tout code.

---

## 4. Rangement

Intégration, SMB, séries, sagas, noms parlants, inventaire et agent de poste. Décision du 10/11/2026 : Rangement est un module de Matothèque, et Thomas range depuis l'application.

### Fait

- v1.141.1 — Le déplacement physique est confié à Rangement (décision du 13/10) ; v1.177.1 — l'écran Réorganiser est retiré.
- v1.162.0 — Authentification : règles et jetons de portée agent (étape 2) ; activée en prod le 11/11/2026.
- v1.172.0 à v1.175.0 — Inventaire (étape 4), agent de poste Go (étape 5), une seule logique de doublons (étape 6), écrans Carte, Postes et Doublons (étape 7).
- v1.176.0 → v1.194.1 — Plan de classement : règles, IA la nuit, validation humaine, renommages de séries ([docs/conception-plan-classement.md](docs/conception-plan-classement.md)).
- v1.177.0 — Ranger par lots, avec annulation (étape 10) ; v1.186.0 — retirer les dossiers vidés par un lot.
- v1.178.0 — Cloche du rangement (étape 11).
- v1.179.0 → v1.184.1 — Rangement sur les Sources SMB, étapes 1 à 8 ([docs/plan-rangement-sources-smb.md](docs/plan-rangement-sources-smb.md)).
- v1.213.0 — Choisir ce qu'on range : limiter au dossier, cases à cocher dans l'aperçu.
- v1.216.0 — Séries imbriquées, « Renommer ces fichiers », saisie du dossier ([docs/plan-bouton-renommage-saisie-dossier.md](docs/plan-bouton-renommage-saisie-dossier.md)).
- v1.217.0 — Aperçu du futur nom des épisodes ; v1.218.0 — notification de fin de lot, et notifications dans Windows.
- v1.263.0 — « Ranger dans » sur la Carte ; v1.264.0 — supprimer vers la corbeille du NAS.
- v1.269.0 — Sagas de films, étapes 1 à 3 ([docs/plan-sagas-films.md](docs/plan-sagas-films.md)) ; la recette Dune reste à Thomas.
- v1.277.0 — Banc de bout en bout Rangement et Mails (étape 19 des deux épics).

### En cours

- [~] **Partages & droits — l'IA propose l'arborescence cible, les lecteurs réseau et les droits par groupe (avec NetSight MATO)** *(demande de Thomas, 21/12/2026 ; plan écrit le 21/12 ; D1 à D8 validées par Thomas le 21/12 ; **étape 1 livrée dans NetSight v0.4.217** (promue en prod le 21/12 sur demande de Thomas) ; **étape 2 en prod en v1.358.0** (connecteur NetSight : Paramètres › Intégrations › NetSight (MATO), relevé stocké, repli JSON) ; **étape 3 en prod en v1.360.0** (cible du NAS : partages, dossiers, groupes, matrice É/L, lecteurs ; gabarit du 13/11 idempotent ; décision signée, correction, remise à zéro — routes `/api/rangement/partages*`) ; **étape 4 en prod en v1.362.0** (règles R1–R7 sur le relevé NetSight puis IA locale, tâche « Proposer » du worker, noms inventés rejetés, jamais GECO, jamais sans clic) ; **étape 5 en prod en v1.364.0** (onglet Rangement › Partages & droits : Arborescence actuel | cible dans l'explorateur commun, matrice groupe × partage É/L/— avec membres « Tom — Thomas », lecteurs déclarés, écarts par volet ; Relever / Proposer / gabarit / Tout valider ce volet ; route `valider-tout`) ; **étape 6 en prod en v1.365.0** (volet Sorties : feuille de route DSM ordonnée `.md`/`.pdf` par phases du § 10 du plan NAS, référence NetSight `.json` au format `acces_nas_reference`, script `net use` par personne ; lignes validées seules, rien d'exécuté ; routes `GET /rangement/partages/sorties*`) ; **étape 7 faite le 22/12** (aide « Rangement › Partages & droits » publiée dans BookStack, docs et plans à jour ; recette sur les VRAIES données du NAS en pile jetable le 22/12 : relevé réel de MATOHOME, gabarit, règles, 76 gestes, PDF, référence, script) ; **recette en prod commencée par Thomas le 23/12** (seul lui peut la faire : routes fermées aux automates) : clé générée sur NetSight prod (`netsightmato.tclement.fr`, site 1), connecteur OK, **premier vrai relevé** à 11 h 24 (18 comptes, 10 groupes, 20 partages, 20/20 ACL lues), gabarit chargé, Proposer terminé à 11 h 54 (règles + IA locale : 18 lignes, dont 4 partages doublons, 2 lecteurs vers `\\NAS` et le T: du gabarit réécrit → trois garde-fous **livrés en v1.367.3**, référence épurée des propositions ouvertes de l'IA en **v1.367.4**, réponse IA coupée = tâche partielle et **« Voir l'arbre »** (arborescence cible en grand, page floutée, ✕, PDF — demande de Thomas du 23/12) en **v1.368.0**, R5 sans second préfixe sur `FAM-COMMUN` en **v1.368.1**, 5ᵉ garde-fou IA — préfixe obligatoire, pas de découpage d'un partage gardé — en **v1.370.0**, lien « Conseils d'autorisations des dossiers dans NetSight » en **v1.374.0**) ; 6ᵉ passage réel à 16 h 30 en 1.370.0 : cible propre (21 partages / 8 groupes / 33 droits / 8 lecteurs, 1 ligne IA), PDF de l'arbre vérifié en heure du foyer à 17 h 15 (0 validé, 23 à décider) ; **reste** : Thomas décide volet par volet, puis Sorties ; côté NetSight (autre dépôt) : route pour charger le fichier de référence (D5) **en production dans NetSight v0.4.221** (promue par Thomas le 23/12 à 22 h UTC, les deux cibles la servent ; reste à charger la référence depuis NetSight))* : onglet Rangement › Partages & droits, relevé des comptes / groupes / ACL par une clé de lecture dédiée côté NetSight (étape 1 dans le dépôt NetSight), gabarit = plan NAS du 13/11, règles puis IA locale seule, validation ligne par ligne, sorties = feuille de route DSM + référence NetSight + scripts `net use` ; Matothèque n'écrit jamais dans DSM — [docs/plan-rangement-partages-droits.md](docs/plan-rangement-partages-droits.md).

#### 🗂️ Épic — Rangement intégré à Matothèque (ex-appli « rangement ») (en cours — en production)

- [~] *(audit 24/11 : étapes 1-8, 11 faites, SMB v1.179 → v1.184, puis v1.213 → v1.218 ; reste : homes/Tom ; étape 12 faite le 11/12/2026.)* *(11/12/2026 : le 1er lot homes/Tom est BLOQUÉ — aucune rubrique pour le partage `homes`, et C10 vise un autre partage, ce que `deplacements.py` refuse ; Thomas a choisi A le 12/12/2026 : v1.318.0 = « Reprendre les dossiers actuels comme plan » + dossier « à trier » traité comme une file d'attente ; reste : Thomas charge le modèle sur Home-TOM, calcule limité à `@@@-trier URGENT`, valide et range le 1er lot — [docs/decision-rangement-homes-tom.md](docs/decision-rangement-homes-tom.md).)* **Chantier complet** (étapes 1 à 12) — étapes 3 à 8 et 11 faites, 9 et 10 en usage réel sur `media`, reste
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
- [~] *(audit 24/11 : v1.176.0 → v1.217.0 ; reste : homes/Tom, renommages à valider par Thomas. Étiquettes musique faites en v1.309.0 ; règles par catégorie GED et fin de `reorg_plan` en v1.331.0, 14/12.)* **Étape 9 — Plan de classement : implémentation** *(13/11/2026, v1.176.0 — fait pour `media` ; règle de nommage des séries `Series/<Titre>/S01` le 15/11, v1.185.0 ; titre des épisodes d'après Plex (LAN) le 15/11, v1.187.0 ; renommage proposé d'un dossier de série au nom de téléchargement le 16/11, v1.190.0)* : onglet *Rangement › Plan de classement*, règles puis IA locale (`classement_plan`), validation humaine, « irait dans » sur la Carte. Depuis : renommages validables par série (v1.188.0), règles de nommage par catégorie + « Noms de fichiers » mémorisé (v1.189.x), « Règles seules » à toute heure et sans effacer les propositions IA (v1.190.1 / v1.190.2), nouveautés d'un scan placées **par les règles dans les secondes qui suivent**, l'IA la nuit sur le reste (v1.194.1). Reste : `homes/Tom` (compte `svc-rangement`), renommages de séries à valider par Thomas (Quantum Leap, The Sinner…)
- [x] *(23/12/2026 : 1er vrai lot `homes/Tom` rangé et validé par Thomas — reprise des dossiers actuels comme plan, « Limiter au dossier », rangement des fichiers isolés, contrôle sur le NAS, « Annuler » essayé.)* *(audit 24/11 : v1.177.0, v1.186.0, v1.213.0, v1.218.0.)* **Étape 10 — Ranger par lots, avec annulation** *(13/11/2026, v1.177.0 ; écriture DSM de `svc-rangement` donnée et testée le 15/11)* : exécutant unique `deplacements.py`, lots + aperçu + annulation sans supprimer de ligne, `/organize/apply|undo` retirés. **Séries rangées pour de vrai** (2 lots, 685 éléments) + 65 dossiers vidés retirés (« Retirer les dossiers vidés », v1.186.0). Reste : 1er vrai lot `homes/Tom`
- [x] **Étape 11 — Cloche du rangement** *(14/11/2026, v1.178.0)* : `services/notifier.py` seul point d'entrée (destinataires, préférences par personne, heures de silence, une seule non lue par clé), alertes hors plan (le jour même, avec la proposition), place disque, croissance anormale, nouvelles copies, fin de tâches ; bouton « Ouvrir » ; *Paramètres › Notifications › Mes alertes*
- [x] **Brancher le Rangement sur les Sources SMB** *(demande de Thomas, 14/11/2026 — étapes 1 à 7 faites : mesure, session SMB, emplacement SMB + Source « Rangement » (v1.179.0), scan par SMB (v1.180.0), copies par SMB (v1.181.0), ranger et annuler par SMB (v1.182.0, essayé sur un Samba jetable, pas encore sur le NAS : écriture DSM de `svc-rangement` à donner), écran de déclaration (v1.183.0), outil de bascule sur place `outils.rangement_smb` (v1.184.0) ; étape 8 faite le 15/11 : les 3 emplacements de la prod en SMB, montages retirés — `mp1`/`mp2` en attente du prochain redémarrage du LXC 102 ; correctif « @… » v1.184.1)* : déclarer depuis l'interface (Source + partage + dossier) au lieu d'un montage par partage dans le PVE et le compose ; 8 étapes, mesure d'abord — [docs/plan-rangement-sources-smb.md](docs/plan-rangement-sources-smb.md). S1 (tout en SMB, `media` compris) et S2 (Source dédiée `svc-rangement`, créée par Thomas) tranchés le 14/11/2026 ; S3-S4 restent ouvertes.
- [x] **GED — un dossier SMB illisible fait échouer toute l'indexation** *(✅ v1.212.0 : sauté, nommé en fin de tâche et dans le récap de synchro, jamais « absent » ; racine refusée = échec franc)* *(constaté le 14/11/2026, accord de Thomas pour le noter)* : `smb_service._walk_files_sync` s'arrête sur la première erreur « Unable to open directory » (cas réel : `homes/Tom/Rapport-PDF` fermé au compte `svc-rangement`) et l'indexation entière échoue, sans aucune fiche créée. Attendu : passer le dossier refusé, continuer, et signaler en fin de tâche la liste des dossiers non lus (journal + résultat du job). Un partage injoignable dès la racine reste, lui, un échec franc.
- [x] **Choisir ce qu'on range** *(demande de Thomas, 14/11/2026 — LIVRÉ v1.213.0, 21/11 : les deux pistes, champ « Limiter au dossier » sur liste + calcul + lot, et cases à cocher dans l'aperçu)* : aujourd'hui « Ranger ce qui est validé » prend TOUTES les propositions validées de l'emplacement. Pistes : cocher les éléments dans l'aperçu du lot, et/ou limiter le plan et le lot à un dossier source (ex. `homes/Tom/…`, pour commencer petit — C10).
- [x] **Séries imbriquées + « Renommer ces fichiers » + saisie du dossier** *(demande de Thomas, 24/11/2026 — LIVRÉ v1.216.0)* : NCIS rangé en `Series/NCIS/{NCIS, NCIS Origins, Tony&Ziva}/NCIS.S17` n'avait aucune proposition. La règle des séries fait remonter les saisons d'un dossier qui répète la série et les sous-séries dans la rubrique ; bouton « Renommer ces fichiers » sur la Carte (lien direct vers le Plan, limité au dossier) ; « Limiter au dossier » propose les vrais dossiers à la frappe, casse ignorée — [docs/plan-bouton-renommage-saisie-dossier.md](docs/plan-bouton-renommage-saisie-dossier.md).
- [x] **Aperçu du futur nom des épisodes** *(demande de Thomas, 24/11/2026 — option A, v1.217.0)* : sous chaque proposition de la règle des séries et dans l'aperçu du lot, le nom que « Titres des épisodes (Plex) » donnera (sans titre au calcul, avec le titre Plex ensuite). Option B (ranger ET renommer dans le même lot) écartée pour l'instant : à rouvrir si les titres Plex se révèlent fiables.
- [x] **Notification de fin de lot (quoi, d'où, vers où) + notifications Windows** *(demande de Thomas, 24/11/2026 — v1.218.0)* : résumé « Depuis / Vers » en une ligne chacun ; option « Afficher aussi dans Windows » dans la cloche (API Notification, HTTPS seulement, onglet ouvert). Plus tard, si besoin : Web Push + service worker pour recevoir même navigateur fermé.
- [x] **« Ranger dans » sur la Carte** *(demande de Thomas, 28/11/2026 — v1.263.0)* : Zootopie « bien placé » dans DVD alors que c'est un dessin animé. Un menu par élément qui a une proposition : un dossier du plan valide la destination, « Laisser ici » la refuse ; le lot fait ensuite le déplacement. Correctif : une correction reste dans le plan du partage de l'emplacement. Thomas réorganise lui-même ses dossiers (pas de rubrique DVD voulue).
- [x] **Supprimer vers la corbeille du NAS** *(demande de Thomas, 28/11/2026 — option A, v1.264.0)* : « 🗑 Supprimer » dans « Ranger dans » ; le lot range dans `#recycle/<dossier d'origine>` (annulable, restaurable depuis DSM) ; refusé pour une rubrique, un emplacement de sous-dossier ou une corbeille désactivée ; nom à retaper au-delà de 10 Go ; journal d'activité `rangement_suppression`.
- [~] **Regrouper les sagas de films** *(demande de Thomas, 28/11/2026 — plan écrit, D1-D4 validés ; étapes 1-3 livrées en v1.269.0)* : proposer de réunir dans un même dossier les films d'une suite (Dune, Astérix, Avatar, James Bond 007…), collections Plex d'abord, IA locale la nuit pour le reste — [docs/plan-sagas-films.md](docs/plan-sagas-films.md). Étapes : [x] 1 lire Plex · [x] 2 proposer (table, nuit, « Ignorer ») · [x] 3 accepter → « Ranger dans » · [ ] 4 recette Dune par Thomas. [x] relance automatique après un scan qui trouve un film nouveau (v1.319.0, 12/12/2026).
- [x] *(11/12/2026 : `rangement_app` arrêté (aucun appelant, bases vides, archive `/root/archives/rangement-avant-arret-20261211.tgz`), dépôt GitHub archivé après push du dernier commit local — [docs/decision-rangement-homes-tom.md](docs/decision-rangement-homes-tom.md).)* **Étape 12 — Bascule de la prod** : arrêt de `/opt/rangement`, archivage du dépôt `AgestiTC/rangement`

- Note du 05/12/2026 : la fusion `home` → `homes/Tom` est faite (v1.287.0). Le reste des étapes 9 et 10 est dans le détail ci-dessus (1er lot `homes/Tom`, renommages). Responsable : **Thomas**.
- Note du 23/12/2026 : le 1er lot `homes/Tom` est rangé et validé par Thomas (étape 10 close). Restent, par **Thomas** depuis l'application : la suite de `homes/Tom` (le dossier IMB de 515 Go gardé pour la fin) et les renommages à valider (étape 9).
- [x] **Ranger la musique par artiste / album** *(06/12/2026, v1.309.0 : albums d'après les étiquettes, copies mises de côté, IA la nuit pour le reste ; v1.310.0 : Plex pour les albums et le nom des morceaux ; l'acceptation et les lots sont à Thomas)*. Plan : [docs/plan-rangement-musique.md](docs/plan-rangement-musique.md).
- [x] **Ranger les livres audio par auteur et titre** *(09/12/2026, v1.311.0 — choix D1 à D5 validés par Thomas : auteur = dossier de 1er niveau à l'orthographe unifiée, titre = nom du dossier nettoyé, IA locale la nuit pour les cas douteux, pistes numérotées 001… dans l'ordre d'écoute, copies dans `_Copies musique`, recueils et archives laissés)* : encart « Livres audio » dans Rangement › Plan, étapes 1 à 6 livrées ; l'acceptation et les lots sont à Thomas. Plan : [docs/plan-livres-audio.md](docs/plan-livres-audio.md).

### À faire

- Étape 12 du chantier (bascule de la prod, archivage du dépôt `rangement`) : dans le détail ci-dessus. Responsable : **Thomas**, pour la bascule.
- [x] **Cartouche « Métadonnées » et remplissage en masse** *(demande de Thomas, 21/12/2026 — D1 à D6 validés ; étapes 1 et 2 livrées en v1.351.1, étape 3 en v1.352.0, étape 4 en v1.353.0, étape 5 en v1.355.0, étape 6 en v1.356.0, étape 8 en v1.356.1 ; étape 7 abandonnée)* : année, lieu, évènement, étiquettes, pour un dossier entier, avec aperçu et annulation ; d'abord lire l'en-tête des photos (8 % lues aujourd'hui). Plan en 8 étapes : [docs/plan-metadonnees-en-masse.md](docs/plan-metadonnees-en-masse.md).
- [x] **Photos : lien vers Synology Photos et rangement** *(demande de Thomas, 21/12/2026 — P1 à P6 validés ; étape 1, le lien, en v1.359.0 ; étape 2, la liste des photos à ranger, en v1.361.0 ; étape 3, à qui sont les photos et leur rangement dans son propre dossier, en v1.363.0 ; étape 4, d'un compte ou d'un partage à l'autre — copie, contrôle de l'empreinte, original en quarantaine —, en v1.366.0 ; étape 5, l'aide, en v1.367.0)* : communes dans `photo`, celles de Thomas et de Marie-Laure dans leurs dossiers `Photos` ; rien ne bouge sans un lot validé. Plan en 5 étapes : [docs/plan-photos-synology.md](docs/plan-photos-synology.md).

### Idées

Pistes retenues, à prioriser/chiffrer avant d'en faire des phases :

- [x] **Noms parlants pour les médias** *(demande de Thomas, 24/11/2026 — livré v1.312.0, 09/12/2026)* : plus de
      « MULTI », « TRUEFRENCH », « FullBlu-Ray », « x264 », « DTS-HD » ni de points — seulement le nom de
      l'œuvre (`Zootopie.2016.MULTI…iso` → `Zootopie (2016).iso`) pour films, dessins animés, spectacles
      (les épisodes le sont déjà depuis v1.187), **dossier du film compris** (décision du 24/11). Proposé, validé et rangé par Thomas. Plan en 5 étapes :
      [docs/plan-renommage-noms-parlants.md](docs/plan-renommage-noms-parlants.md).

- [x] **Renommage automatique** des fichiers selon une convention (date, émetteur, objet lus par l'IA locale) — proposition + validation, jamais en écrasant l'original *(rang 6, livré v1.322.1, 13/12/2026 : documents au nom qui ne dit rien ; décisions N1 à N5 dans [docs/plan-noms-documents.md](docs/plan-noms-documents.md))*. Reste, si l'usage le montre utile : une lecture automatique la nuit des nouveaux documents mal nommés.

---

## 5. Communication

Mails, agenda, contacts, tâches, notifications.

### Fait

- v1.227.0 — Tuile « Courrier / mail » dans Créer.
- v1.232.0 et v1.233.0 — Boîtes mail (IMAP et SMTP), préréglages fournisseurs, OAuth Microsoft, jetons chiffrés par boîte ([docs/plan-integration-rangement-mails.md](docs/plan-integration-rangement-mails.md)).
- v1.234.0 — Relève IMAP toutes les cinq minutes ; v1.241.0 — volets réglables et pastille des non-lus ; v1.246.0 — dossier Spam relevé.
- v1.238.0 — Lecture sécurisée : HTML assaini, iframe sandbox, pièces jointes passées par ClamAV.
- v1.244.0 — Contacts : carnets CardDAV, copie locale, création et modification écrites sur le serveur ([docs/plan-mails-agenda-contacts-taches.md](docs/plan-mails-agenda-contacts-taches.md)).
- v1.249.0 — Agenda : jalons des dossiers et anniversaires ; v1.270.0 — interrupteur par agenda ; v1.274.0 — renommer un agenda.
- v1.273.1 — L'agenda CalDAV lent passe seul en lecture « par liste ».
- v1.400.0 — Agenda : un agenda CalDAV peut être ouvert aux rendez-vous (« Rendez-vous possibles »), et le formulaire propose alors dans quel agenda poser le rendez-vous (25/12/2026).
- v1.253.0 — Tri des mails ; v1.260.0 — pièces jointes rangées dans la GED ([docs/plan-mails-tri-pj.md](docs/plan-mails-tri-pj.md)).
- v1.258.0 — Rappels vocaux ; v1.259.0 — briefing « tasse de café » ; v1.267.0 — chaque élément du briefing dit à qui il se rapporte.
- v1.262.0 — Réponse, brouillon IA et envoi SMTP journalisé, sans envoi sans clic. Les neuf cases SMTP de la séance du 13/09 sont à jour (requalifiées le 05/12).
- v1.271.0 — Répondre à tous, transférer, nouveau mail, pièces jointes et modèles ; v1.271.1 — « Mes boîtes » ouvert à tous.
- v1.278.0 — ✉ prioritaires ; v1.279.0 — rendez-vous ou tâche depuis un mail ; v1.280.0 — expéditeur relié à un contact ; v1.283.0 — contacts, Nounou et mails reliés.
- v1.277.0 — Banc de bout en bout Mails (GreenMail) : boîte, relève, lecture, brouillon, envoi, pièces jointes.

### En cours

#### ✉️ Épic — Gestion des mails dans Matothèque (en cours — en production depuis v1.232.0)

- [x] *(requalifié 05/12/2026 : étape 19 faite en v1.277.0)* *(29/11 : étapes 2, 13 à 18 faites (v1.232.0 → v1.271.0) ; reste : étape 19 (tests de bout en bout et documentation).)* **Chantier complet** (étapes 2 et 13 à 19).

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
- [x] **Traitement automatique des mails** (demande de Thomas, 23/12/2026) : une « suite prévue » par catégorie (ranger la pièce jointe sûre, créer la tâche ou le rendez-vous proposé, préparer le brouillon, marquer traité), seuil de confiance, file « À décider », journal annulable, résumé du matin ; mode à blanc d'abord. Plan en 7 étapes : [docs/plan-mails-traitement-automatique.md](docs/plan-mails-traitement-automatique.md). Étape 0 (A1 à A4 tranchées par Thomas), **étape 1 livrée en v1.375.0** (suite prévue à blanc, réglages, tuile « À décider », interrupteur par boîte) **étape 2 livrée en v1.376.0** (en mode actif : « marquer traité » et pièce jointe d'un expéditeur déjà validé vers ce dossier sont FAITS, chacun annulable — le fichier part en quarantaine, jamais supprimé) **étape 3 livrée en v1.377.0** (la tâche ou le rendez-vous annoncé par le mail est créé par l'IA locale sur l'agenda / la liste CalDAV, marqué « proposé », refusable — supprimé du téléphone ; date douteuse ou absente = « à décider ») **étape 4 livrée en v1.378.0** (le brouillon de réponse d'un mail « à répondre » est rédigé par l'IA locale et gardé dans Matothèque seulement — jamais déposé ni envoyé ; « Ouvrir » le met dans la fenêtre Répondre, « dépassé » si le fil a bougé, « Oublier » le retire) et **étape 5 livrée en v1.379.0** (un résumé par jour dans la cloche « N reçus, N traités seuls, N à décider », lien vers la file À décider ; « Faire quand même » / « Ne rien faire » sur chaque suite à décider) et **étape 6 livrée en v1.380.0** (banc de bout en bout dans la suite pytest — à blanc → actif → jobs → résumé → décisions → rejeu ; page d'aide « Comment Matothèque traite vos mails toute seule » reliée depuis la suite prévue) : **plan terminé côté code**. Action Thomas : passer le mode « À blanc » et ouvrir sa boîte, relire les suites une semaine, puis ouvrir une catégorie (Lettres d'info d'abord) en mode « Actif ».
- [x] **Étape 18 — Brouillon de réponse IA** validé par un humain, aucun envoi sans clic — fait le 27/11 (v1.262.0) : « ✨ Rédiger » avec consigne, IA locale (usage `rapport`, consigne `mail.reponse`), jamais GECO
- [x] *(03/12, v1.277.0 : banc `scripts/e2e-modules/lancer.sh` sur pile jetable — Rangement 40 contrôles (carte → plan sans IA → lot rangé → annulé, vérifié sur le disque), Mails 40 contrôles (GreenMail TLS : boîte → relève → lecture → brouillon → envoi + copie Envoyés → PJ vers la GED). Il a trouvé un défaut réel, corrigé : la structure IMAP n'était pas lue quand le serveur donne l'UID après BODYSTRUCTURE, PJ jamais inventoriées. Aides `docs/aide/mails-ecrire.md` et `docs/aide/rangement.md` (nouvelle, lien « Comment ça marche ? » dans Rangement), à publier par Thomas. Samba non utilisé : le rangement SMB a ses tests dédiés et le banc vise le chemin local ; README-UTILISATEUR inchangé (guide d'installation, la doc utilisateur vit dans le wiki).)* **Étape 19 — Tests de bout en bout et documentation** des deux modules

- Mailjet : service et section présents ; compte à ouvrir par **Thomas** (renvoi : archive, séances du 25/11/2026, case requalifiée en `[~]`).
- Boîte commune (D2) : attend le compte de Mlb et le choix des droits par **Thomas**.
- Événement « famille » sur tous les agendas : décidé le 04/12/2026, agenda partagé « Famille » dans Synology Calendar (renvoi : archive, séances du 25/11/2026).

### À faire

- [x] **Boîte mail commune** (demande de Thomas, 25/12/2026 ; C-1 à C-3 tranchées le jour même) : le propriétaire ouvre sa boîte à un adulte du foyer avec un droit (lecture < traitement < envoi) ; messages, statut « traité · par qui » et dossiers communs ; règles, modèles et contacts personnels ; tri automatique une fois par boîte, aux réglages du propriétaire. **Étapes 1 à 3 livrées en v1.401.0** (membres, lecture, traitement, envoi). **Étape 4 livrée en v1.402.0** (boutons hors droit masqués, alerte « boîte déjà connectée », page d'aide). Reste à Thomas : publier l'aide dans le wiki, essai réel à deux comptes. Plan : [docs/plan-boite-commune.md](docs/plan-boite-commune.md).
- [x] **Mails : écrire dans la boîte** — **PLAN TERMINÉ côté code le 24/12/2026 (v1.381.0 → v1.387.0)** ; reste à Thomas le contrôle sur le téléphone et l'essai réel, à blanc puis actif (bonus demandé par Thomas, 24/12/2026 ; B1-B7 tranchées le 24/12 ; **étape 2 « Archiver dans la GED » livrée en v1.381.0, étape 1 « dossiers du serveur en lecture » en v1.382.0, étape 3 « déplacer un mail, gérer les dossiers » en v1.383.0, étape 4 « corbeille et suppression définitive à la main » en v1.384.0, étape 5 « suites automatiques qui écrivent : archiver, classer, corbeille, purge » en v1.385.0, étape 6 « désabonnement proposé, lot confirmé, mailto envoyé depuis la boîte » en v1.386.0, étape 7 « aide du wiki, liens, banc complet » en v1.387.0**) : classement dans les **dossiers du serveur** (mêmes que le téléphone ; créer / renommer / supprimer un dossier), **suppression définitive** (corbeille du serveur puis vidage, confirmé par texte ; indésirables et vieilles lettres d'info en automatique, à blanc d'abord), **désabonnement proposé** (lettres jamais ouvertes, lot avec une confirmation, `mailto:` envoyé depuis la boîte), **archivage d'un mail (`.eml`) dans la GED** sur le NAS (même chaîne que les pièces jointes, `.eml` à ajouter aux formats). Plan en 7 étapes, décisions B1 à B7 tranchées (racine d'archivage à nommer plus tard dans Paramètres) : [docs/plan-mails-ecrire-boite.md](docs/plan-mails-ecrire-boite.md).
- Aucun autre item validé hors de l'épic ci-dessus.

### Idées

- Envoi de mails : marqueurs d'image (texte brut seulement) et modèles partagés entre personnes, à trancher (épic Mails, étape 16).

---

## 6. Personnel & foyer

Dossiers, Nounou, congés, fiscalité, podcasts, briefing du foyer.

### Fait

- v1.74.0 — Dossiers : rétroplanning, vue calendrier (« Devenir parent »).
- v1.62.0 à v1.64.0 — Dossiers thématiques, hiérarchiques, « Mon bébé » par tranche d'âge.
- v1.66.0 — Veille RSS (flux → nouveautés → ressource) ; v1.68.0 — assistant IA internet (boucle prompt, IA web, import, 100 % local).
- v1.84.0 → v1.85.0 — Podcasts : écouter sur une enceinte de la maison, retrouver le flux d'un podcast ([docs/plan-podcast-diffusion.md](docs/plan-podcast-diffusion.md)).
- v1.91.0 — Aide à la déclaration d'impôts : case par case ; v1.101.0 → v1.102.0 — le journal mensuel alimente la déclaration ([docs/plan-aide-declaration-impots.md](docs/plan-aide-declaration-impots.md)). Récapitulatif PDF/DOCX et bandeau de saison déjà livrés (commit 98cf7dee) ; v1.404.0 — rappel de la déclaration dans la cloche, une fois par an au printemps ([docs/plan-impots-pdf-wiki-fiche.md](docs/plan-impots-pdf-wiki-fiche.md)).
- v1.109.0 — Congés de naissance, simulés puis posés dans l'agenda ; v1.112.0 — congés pathologiques et frise ; v1.113.0 — règles vérifiées seules ; v1.224.0 — « Employeur prévenu » ; v1.225.1 — sept règles de plus.
- v1.229.0 et v1.230.0 — Fiche nounou : place, vacances, grille d'horaires ; le contrat reprend les heures de la grille.
- v1.242.0 — Dossiers : sous-dossiers thématiques, sections déplaçables ; v1.245.0 — le nom s'enregistre seul.
- v1.267.0 et v1.268.0 — Jalons « Concerne » ; v1.284.0 — briefing du foyer pour Home Assistant (en 7).
- v1.334.0 — Réponses de l'IA lues à voix haute sur un assistant vocal ou une enceinte (chat, GED, rapports) ; reste l'essai de Thomas sur HA-JABRA et HA-GOOGLEHOME.
- v1.335.0 — 🔊 dans l'aperçu d'un document (texte extrait, 3 min 30 au plus).
- v1.334.1 — « La carte graphique est occupée » : dit en 90 s pour la correction d'une note, en clair pour les autres tâches IA.
- v1.398.0 — Congés de naissance au prénom du parent (compte Matothèque ou saisie) et sur toute leur durée dans l'agenda Synology (`jalons.date_fin`, `.ics` et publication CalDAV) (25/12/2026).
- Carte des intervenants et abonnement au calendrier : refusés (voir 10).

#### Épic « Nounou » (livré, détail)

#### 👶 Épic — Onglet « Nounou » : du parent au particulier employeur (✅ livré v1.92.0 → v1.105.0)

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

### En cours

- Aucun item ouvert côté Dossiers. L'événement « famille » est en 5.

### À faire

- [x] **Renseigner les URL de flux RSS des 8 podcasts** de « Devenir parent ». Elles se
      saisissent désormais depuis le panneau « Diffuser » de chaque fiche. ⚠️ Ne pas les
      inventer : une URL de flux plausible mais fausse donne un échec silencieux.
      *(Fait le 21/12/2026 par Thomas : 15 podcasts, tous avec un flux vérifié, 4 026 épisodes
      indexés depuis v1.362.1 ; constaté en base le 23/12. Le dossier « Mon bébé » n'a qu'un flux
      sur 11 podcasts : à faire de la même façon si on veut ses épisodes.)*

### Idées

- [x] **Congés de naissance dans l'agenda Synology, au nom du parent** *(demande de Thomas, 25/12/2026 ; trois recommandations validées le soir même : période entière, prénom depuis les comptes Matothèque, planning complet dans l'agenda de chaque parent ; **livré en v1.398.0**)* : « qui est la mère, qui est le co-parent » dans le panneau Congés (compte et/ou prénom), titres des jalons au prénom, `concerne` rempli pour le briefing, `jalons.date_fin` posé par la validation → `.ics` et publication CalDAV sur toute la durée du congé. Reste à Thomas : choisir les comptes puis revalider les congés, et cocher le dossier dans Paramètres › Agendas sur chaque agenda.
- Les pistes « trouver des flux » et « abonnement calendrier » sont closes (voir 10).

---

## 7. Intégrations

Wiki BookStack, doc des applis, reMarkable, connecteurs cloud, AIGUILLEUR, publication.

### Fait

- v1.31.0 — Connecteur Google Drive (OAuth, lecture) ; v1.34.0 — WebDAV générique ; v1.39.0 — connecteur reMarkable (lecture). Ces connecteurs cloud sont dormants depuis juillet.
- v1.57.0 → v1.57.3 — Passerelle wiki : étagères, « Wiki › Publier » (publication, publieur). Le design est dans [docs/plan-passerelle-wiki-multiprojets.md](docs/plan-passerelle-wiki-multiprojets.md).
- v1.58.0 et v1.59.0 — Administration de la passerelle (projets et jetons) ; gérer le wiki depuis Matothèque (déplacer, renommer).
- v1.399.0 — Passerelle wiki : les livres autorisés d'un projet se cochent parmi ceux que BookStack contient, à la création comme à la modification (25/12/2026).
- v1.404.0 — « Wiki » depuis la fiche d'un document (publie son texte extrait) ; la fenêtre de publication avertit quand une page porte déjà ce titre ([docs/plan-impots-pdf-wiki-fiche.md](docs/plan-impots-pdf-wiki-fiche.md)).
- v1.405.0 — Republier un document met à jour SA page du wiki (ou en crée une seconde sur demande) ; la fiche montre « Publié » ; la fenêtre reprend le dernier emplacement utilisé ([docs/plan-bookstack-socle.md](docs/plan-bookstack-socle.md), lot 2).
- v1.409.0 — Tutos au format du « Modèle de tuto » du wiki : consigne de rédaction `wiki.tuto` et case « Mettre en forme » à la publication ([docs/plan-bookstack-socle.md](docs/plan-bookstack-socle.md), lot 2 terminé).
- v1.64.0 — AIGUILLEUR : Matothèque déclare son intention ; v1.142.1 — la passerelle est nommée dans Paramètres ([docs/passerelle-ia-locale.md](docs/passerelle-ia-locale.md)).
- v1.192.0 — La doc du cockpit publiée dans BookStack ; v1.193.0 → v1.195.0 — proposer une modification d'une page du wiki.
- v1.276.0 — Wiki réindexé chaque nuit.
- v1.281.0 et v1.282.0 — La doc des applications se lit dans le wiki (étapes 1 à 3 du chantier ci-dessous).

### En cours

#### 📚 Épic — « Doc des applis » → BookStack, un seul lieu de lecture — **étapes 1-2 en v1.281.0, étape 3 en v1.282.0**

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

- Sources Google et Microsoft (connecteurs cloud, D4) : en attente de **Thomas** (DSM et comptes). Dormant depuis juillet.

### À faire

- Passerelle wiki multi-projets : **codée et en prod depuis la v1.57.0** (lots 1 à 3 et 1b ; constat corrigé le 13/12/2026). Reste hors de ce dépôt : la convention dans `_modele` (lot 4) et le branchement de Sapyn (lot 5). [docs/plan-passerelle-wiki-multiprojets.md](docs/plan-passerelle-wiki-multiprojets.md).

### Idées

#### 🔀 Bascule automatique sur IA GECO quand PC-GAME est arrêté (v1.348.0)

- [x] **Étapes 1 à 5** du plan [docs/plan-bascule-auto-geco.md](docs/plan-bascule-auto-geco.md) : relevés du worker (2 × « indisponible » ⇒ GECO, 2 × « disponible » ⇒ retour), bouton « IA GECO auto », pastille « IA GECO » dans le voyant au lieu du rouge, réglage dans Paramètres, notification.
- [x] **Étape 6** : contrôle en prod, PC-GAME éteint ⇒ aucun rouge, réponse du chat par GECO, retour à l'IA locale au rallumage. **Validé par Thomas le 23/12/2026.** Page d'aide du wiki publiée le 20/12/2026 : « IA GECO : l'IA de secours quand PC-GAME est arrêté » (Matothèque › Utilisation, page 297, source [docs/aide/ia-geco.md](docs/aide/ia-geco.md)) ; page 267 « IA locale » mise à jour (adresse AIGUILLEUR .67, renvoi vers la 297).

#### 🎙️ Épic — Connecteur « PLAUD » : réunions enregistrées → GED (v1.327.0)

- [x] **Chantier**, par OpenPlaud : [docs/plan-connecteur-plaud.md](docs/plan-connecteur-plaud.md), 7 étapes livrées en v1.326.0, première synchronisation réelle réussie. **Validé par Thomas le 23/12/2026.**
- [x] **Transcription par IA GECO** à la demande (v1.327.0) ; `ged-local` autorisé dans l'AIGUILLEUR le 21/12 ; le premier essai a fini en **504** (parts de 10 min, le proxy de GECO coupe vers 90 s) → parts de **2 min** vers GECO en v1.350.0. **Validé par Thomas le 23/12/2026.**
- [x] **Fiche de réunion « à la Plaud »** (v1.350.0, demande de Thomas du 21/12) : **nommer les interlocuteurs** (noms repris partout, sans nouvelle version du document), **synthèse IA** (accroche, chiffres clés en tuiles, thèmes, décisions, renvois numérotés vers la transcription, chiffres non sourcés marqués « à vérifier », lecture par parties des longues réunions, dépassée si la transcription change) et **fiche PDF**. Suit le bouton IA LOCAL | IA GECO. **Validé par Thomas le 23/12/2026.**
- [x] **Son jugé mauvais à l'écoute** (Thomas, 13/12/2026, à reprendre avec lui) : fichiers de Riffado sans trou ni saturation, restitués à l'identique par Chrome, mais presque sans aigus et parfois très faibles. Comparer d'abord avec l'appli Plaud ; bouton « Voix plus claire » livré en v1.328.0. **Validé par Thomas le 23/12/2026.**
- [-] Pilotage du boîtier en Bluetooth : [docs/plan-menu-plaud.md](docs/plan-menu-plaud.md), en pause depuis le 27/11/2026. **Fermé par Thomas le 25/12/2026** : la récupération par le cloud de Plaud (Riffado) lui suffit.
- [-] **Veille « PLAUD sans le cloud »** (19/12/2026) : vérifié qu'OpenPlaud/Riffado lit le **cloud de Plaud** (`api.plaud.ai`, aucun Bluetooth) ; projets libres qui lisent le Note Pro en Bluetooth (`plaude-hla` sous Linux, `plaude-archiver`), clé initiale via le compte Plaud ; pas d'API officielle pour son propre compte. Flux à suivre et décision dans [docs/veille-plaud-local.md](docs/veille-plaud-local.md). ~~Prochain pas : essai `plaude-hla` sur un PC Linux.~~ **Fermé par Thomas le 25/12/2026** : la récupération par le cloud de Plaud (Riffado) lui suffit.

#### 📓 Épic — Menu « REMARKABLE » : notes manuscrites (v1.323.0, essai sur la vraie tablette validé par Thomas le 23/12/2026)

- [x] **Chantier** : étapes 0 à 7 livrées en v1.323.0 (13/12/2026) ; première synchronisation réelle réussie le 14/12/2026 (126 lectures, aucune erreur) ; lecture jugée sur l'écriture de Thomas. **Validé par Thomas le 23/12/2026.**

Plan : [docs/plan-remarkable.md](docs/plan-remarkable.md) (format prêt pour `/ecc:plan-orchestrate`).
Récupérer les notes de la tablette **en local** (SSH en Wi-Fi ou dépôt manuel ; le cloud seulement en
repli, comme sortie Internet confirmée), les **transcrire** avec le modèle de vision local, les
**corriger** (proposition IA, validée par Thomas), puis les **ranger** via le module Rangement avec
une proposition de dossier par l'IA. Réglage dans Paramètres › **Intégrations**.

- [x] **Étape 0 — Cadrage** : modèle de tablette (Paper Pro : SSH = mode développeur, qui efface la tablette), mode d'accès, sens de synchro
- [x] **Étape 1 — Données et réglages** (`remarkable_appareils`, `remarkable_notes`, section Intégrations)
- [x] **Étape 2 — Client de la tablette** (transport injectable, fausse tablette pour les tests, lecture seule)
- [x] **Étape 3 — Rendu des pages** (`.rm` v6 → PDF pour la GED + PNG pour la vision, `rmscene`/`rmc` épinglés)
- [x] **Étape 4 — Transcription manuscrite** (usage `transcription_manuscrit`, Markdown, `[?]` sur l'illisible)
- [x] **Pages « à vérifier »** (v1.324.0) : contrôle par un second modèle local, l'utilisateur tranche
- [x] **Étape 5 — Menu REMARKABLE** (arborescence, statuts, vue côte à côte manuscrit | transcription)
- [x] **Étape 6 — Correction de la note** (enregistrement auto, différences IA à accepter, brut conservé)
- [x] **Étape 7 — Ranger la note** (IA propose dossier, nom et tags ; déplacement par `deplacements.py`) — fait par la boîte à scans
- [x] **Étape 8 — Envoyer un document vers la tablette** (action confirmée) : v1.332.0, PDF validé sur la vraie tablette le 14/12/2026
- [x] **Étape 9 — Recette, aide utilisateur, livraison** : essai réel fait (transcription sur la vraie écriture, passages « à vérifier », correction et rangement, calage du fond des PDF annotés, envoi vers la tablette). **Validé par Thomas le 23/12/2026.**

- Connecteurs cloud (Google Drive, Dropbox, WebDAV) : à reprendre seulement sur demande ([docs/plan-connecteurs-cloud-multicomptes.md](docs/plan-connecteurs-cloud-multicomptes.md)).
- **Piloter SeedMover et lycostorrent depuis Matothèque** ([docs/plan-integration-lycostorrent-seedmover.md](docs/plan-integration-lycostorrent-seedmover.md)) — décisions D1 à D7 validées le 16/12/2026, **Matothèque cliente** de leur API (D1), SeedMover d'abord. Reprend l’envoi de listes de films et séries (note du 16/11/2026).
  - [x] **Étape 1 — Cadrage** (16/12/2026)
  - [x] **Étape 2 — SeedMover : connexion** (réglages chiffrés, session + CSRF gardée en base, Tester)
  - [x] **Étape 3 — SeedMover : écran Téléchargements (lecture)**
  - [x] **Étape 4 — SeedMover : actions** (pause, annuler, règles, lancer maintenant confirmé)
  - [x] **Étape 5 — SeedMover : relève et cloche**
  - [x] **Étape 6 — lycostorrent : connexion et recherche** (16/12/2026, v1.344.0 : clé d'API `X-Api-Key`, onglet Recherche, adulte bloqué, « Déjà dans Plex » par cache de titres rafraîchi par le worker ; attend `LYCO_API_KEY` côté lycostorrent + saisie dans Paramètres par Thomas)
  - [x] **Étape 7 — lycostorrent : envoi, Nouveautés, Veille** (7a envoi v1.345.0 ; 7b Nouveautés/Découvrir/Veille v1.347.0, 19/12/2026, après lycostorrent 0.74.0)
  - [x] **Étape 8 — Recette et aide** (16/12/2026, v1.346.0 : banc `scripts/e2e-telechargements` 56 contrôles verts, aide publiée au wiki ; **essai réel validé par Thomas le 23/12/2026** : recherche, envoi au client, confirmation de sortie Internet)

---

## 8. Sécurité & accès

Authentification, rôles, jetons, journaux, sorties Internet confirmées.

### Fait

- v1.8.0 — Antivirus ClamAV à l'indexation (fichier infecté non indexé) ; v1.79.0 → v1.82.0 — « pas pu être scanné » n'est plus « sain », tableau de bord honnête.
- v1.145.0 → v1.162.0 — Authentification en cinq étapes : SSO du NAS, API protégée, écran de connexion, jetons d'automates, règles par type d'accès ([docs/plan-authentification.md](docs/plan-authentification.md)). **Activée en prod le 11/11/2026.**
- v1.309.0 — Clés d'accès (passkeys) : connexion sans la fenêtre du NAS, qui reste la source des droits.
- v1.325.0 — Connexion de secours par un lien reçu par mail (éteinte par défaut) ; nouvel essai automatique quand le SSO du NAS refuse l'échange. Reste à Thomas : choisir la boîte d'envoi, activer, enregistrer son adresse.
- v1.147.0 — Espaces du foyer ouverts au rôle utilisateur ; flux RSS du LAN refusés (SSRF).
- v1.153.0 — Qui a fait quoi : auteur au journal, propriétaire des tâches ; v1.159.1 — journaux sans noms de candidats.
- v1.162.0 — Jetons API : portée agent limitée à `/api/agent/*` ; `/api/mail/*` et `/api/rangement/*` réservés aux bons rôles.
- Sorties Internet : 100 % local, toute sortie est confirmée et centralisée dans « Demandes Mise à jour internet » (règle, voir 10).

### En cours

- [x] **Partage & permissions** ([docs/plan-acces-par-dossier.md](docs/plan-acces-par-dossier.md)) : code livré en v1.321.0 (filtre dans la base, rôle enfant, ouvertures par personne, partage d'un document) ; recette avec le compte de Marie-Laure puis d'un enfant **validée par Thomas le 23/12/2026**.

- Lot A de l'épic « Cohérence » (contenus non fiables, sorties réseau sous garde, en-têtes web) : **livré** (v1.294.0 → v1.308.0), détail en 9.

### À faire

- Aucun item ouvert (Lot A de l'épic « Cohérence » livré, voir 9).
- [x] **Menus et outils par personne** ([docs/plan-menus-par-personne.md](docs/plan-menus-par-personne.md)) : fermer des modules (Mails, GED, Scans…) à une personne précise, sans toucher aux groupes du NAS ; barrière côté serveur, réglage dans la fenêtre « Ce qu'elle voit ». D1 à D7 validées le 26/12/2026. Étape 1 (catalogue des modules, rien de visible) faite le 26/12 ; étape 2 (table, refus serveur 403 `module_ferme`, routes admin, cloche, briefing) faite le 26/12 ; étape 3 (onglet « Menus et outils », menu, pages, boutons du haut, blocs croisés, « N menus fermés ») faite le 26/12 ; étape 4 (aide page wiki 292 + lien, banc serveur) faite le 26/12. Recette validée par Thomas le 26/12/2026 (point 12) : **terminé**.
- [~] **Veille thématique — informatique, eau et assainissement** ([docs/plan-veille-thematique.md](docs/plan-veille-thematique.md)) : relevé automatique des flux (autorisation permanente, éteinte par défaut, interrupteur général), abonnements et « lu » par personne, notification résumée aux abonnés, onglet « Ma veille ». Sortie seule, rien n'entre depuis internet. Plan écrit le 26/12/2026 ; D1 à D7 validées le 26/12. Étape 1 (suivre une veille, « lu » par personne) faite en v1.407.0 ; étape 2 (relevé automatique, interrupteur coupé par défaut, case par dossier, plafond 5 Mo, pause après 10 erreurs, journal) faite en v1.412.0 ; étape 3 (une notification résumée par veille suivie, après chaque relevé automatique) faite en v1.414.0 ; étape 4 (onglet « Ma veille » dans la page Dossiers, filtre par veille, la notification y mène) faite en v1.415.0 ; suivante : étape 5 (les deux veilles, flux choisis par Thomas, aide wiki, recette).

### Idées

- Aucune idée ouverte à ce jour.

---

## 9. Système

Déploiement, sauvegardes, journaux, performance, paramètres, cohérence du code et de la documentation.

### Fait

- v1.8.0 — Docker de dev complet (`docker-compose.dev.yml`, rechargement à chaud) ; services et modèles IA configurables en base.
- v1.15.0 et v1.16.0 — Mise en production sur le LXC 102 (14/07 et 17/07) ; registre Gitea. GHCR est abandonné (voir 10).
- v1.27.0 — Journal de traçabilité ; v1.128.0 — une panne de 70 s ne fait plus tomber les process uvicorn.
- v1.110.0 et v1.111.0 — L'état des tâches vit en base (plusieurs process uvicorn).
- v1.134.0 — Tika principal sur PC-GAME, repli sur le LXC ([docs/ia-locale-pc-game.md](docs/ia-locale-pc-game.md)).
- v1.413.0 — Écran « Nouveautés » : un clic sur le numéro de version ouvre le CHANGELOG, version par version (embarqué dans l'image backend).
- v1.213.1, v1.213.2 et v1.214.0 — Secrets « défini » visibles, commandes non masquées, sections pliables retrouvées par Ctrl+F.
- v1.218.0 — Notifications dans Windows (cloche).
- v1.228.0 — Sauvegardes restaurables directement (client PostgreSQL 16) ; v1.262.1 — plus jamais de sauvegarde tronquée.
- v1.239.0 — Paramètres rangés par thème.

#### ⚠️ Ne plus masquer une commande faute de donnée (leçon v1.84.3)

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

- [x] *(audit 24/11 : livré v1.27.0 (Journaux › Traçabilité) + v1.153.0 (auteur, écritures, exports) ; chat depuis v1.215.0.)* **Système de log / audit** : « qui a fait quoi » — journal des actions (indexation,
      déplacement doublons, ajout/suppression source, désindexation…) avec date + acteur,
      consultable dans l'UI (et lié aux rôles une fois l'auth en place)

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

### En cours

- [x] *(cloche v1.178.0, notifications Windows v1.218.0, « nouveau document » + « échec d'indexation » v1.320.0, résumé quotidien par mail v1.329.0, éteint tant que chacun ne l'allume pas ; webhook n8n sans objet.)* **Alertes / notifications** : nouveau document, doublon détecté, échec d'indexation (mail + webhook n8n/Discord, cf. modèle)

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
    - [x] *(v1.316.0, 11/12/2026 : phrase jamais stockée — clé publique pour le worker, clé privée chiffrée par la phrase dans chaque fichier ; outil `outils.dechiffrer_sauvegarde`.)* **1 — Chiffrer la sauvegarde** : option « sauvegarde chiffrée » → **demander une passphrase**
      (dump `pg_dump | gpg -c` ou équivalent). La passphrase n'est PAS stockée en clair ; restauration =
      re-saisie. À câbler avec le manuel ET l'auto.
    - [x] *(v1.316.0, 11/12/2026 : la même phrase que le chiffrement sert de garde-fou.)* **2 — Suppression d'une sauvegarde protégée par mot de passe** : bouton « Supprimer » par ligne
      du tableau, **garde-fou = mot de passe** (créer d'abord un **mot de passe de protection des backups**
      dédié). Empêche une suppression accidentelle/malveillante d'un dump.
    - [-] *(SANS OBJET, 02/12/2026 : Proxmox Backup Server sauvegarde chaque nuit le LXC 102 ENTIER, dumps compris, sur le NAS — confirmé par Thomas.)* **3 — Sauvegarder sur le NAS / emplacement réseau** : au-delà de `BACKUP_DIR` (montage LXC),
      prévoir une **connexion réseau configurable** (SMB/NFS/…) depuis l'UI pour écrire les dumps sur le
      NAS ou un autre stockage — recoupe « Montage NAS externe » ci-dessus, mais **piloté depuis l'appli**.
      *(⚠️ 100 % local : cette connexion réseau reste sur le LAN — pas de sortie Internet.)*

### À faire

#### 🎨 Barre de navigation en haut et thèmes des saisons — **décisions T1 à T6 validées le 15/12/2026, étapes 1 à 8 faites**

> Plan : [docs/plan-navbar-themes-saisons.md](docs/plan-navbar-themes-saisons.md)

- [x] **Étape 1 — Cadrage : valider T1 à T6** (15/12/2026 : recommandations retenues)
- [x] **Étape 2 — Couleurs en variables** (15/12/2026 : l'accent réel est `blue` — ≈1 000 emplois — passé en variables `--accent-*`, palettes des 10 thèmes dans `src/themes/palettes.js`, contrastes testés ; rien de visible)
- [x] **Étape 3 — Barre de navigation en haut** (15/12/2026 : `BarreNavigation.tsx`, en-tête en capsule à droite, bascule ▯ menu latéral, tiroir gardé sur téléphone, clavier ; vu sur pile jetable à 390, 1024 et 1440 px, clair et sombre)
- [x] **Étape 4 — Catalogue des thèmes et frises** (15/12/2026 : 9 frises SVG embarquées, neige/confettis en option et coupés si « réduire les animations », thème du jour appliqué sans flash — empreinte CSP du script de index.html mise à jour)
- [x] **Étape 5 — Calendrier des fêtes** (15/12/2026 : `src/themes/calendrier.ts`, Pâques 2024-2035 testées, plages modifiables, la plus courte gagne en cas de chevauchement)
- [x] **Étape 6 — Réglages Apparence** (15/12/2026 : préférences par personne en base, défaut de la maison par l'admin, Paramètres › Système › Apparence et page `/apparence`)
- [x] **Étape 7 — Choix du thème par l’IA** (15/12/2026 : lot de nuit `theme_saison` à 23:30, liste courte, aucun appel quand un seul thème est possible, repli calendrier)
- [x] **Étape 8 — Recette et aide** (15/12/2026 : dates simulées, téléphone, aide `docs/aide/apparence.md` à publier au wiki)
- [x] **Étape 9 — Barre plus festive** (16/12/2026, v1.340.0 : guirlandes qui pendent sur la barre, neige dans la barre, scènes animées aléatoires — traîneau, boules de neige…, zone droite sans fond blanc en 11 px, bonnet de Noël sur l'avatar ; aspect à juger par Thomas)

#### 🧭 Épic — Cohérence, structure, sécurité et performance (audit du 05/12/2026) — **17 étapes livrées (v1.290.0 → v1.304.0), tous les « bis » livrés (v1.305.0, v1.306.0), 3 ter livré (v1.308.0)**

> Plan : [docs/plan-coherence-structure-2026-12.md](docs/plan-coherence-structure-2026-12.md) — cinq relectures
> en lecture seule de v1.289.0 (frontend/menus, backend/modules, sécurité, plans/ROADMAP, performance),
> 17 étapes en 5 lots, une commande `/orchestrate` par étape en fin de plan. Décisions 🧑‍⚖️ listées en fin de plan
> (menu cible, liste blanche LAN, défaut `auth_active`, migrations numérotées ou Alembic, RAM du LXC).

**Lot A — Sécurité**
- [x] 1. Contenus non fiables : export PDF (WeasyPrint `url_fetcher`, HTML assaini), ZIP passé à ClamAV, cadre « donnée non fiable » dans les prompts — **v1.292.0**
- [x] 2. Sorties réseau sous garde (iCal, testeurs IMAP/SMTP/DAV), limite de tentatives de login, alerte si `auth_active` est faux — **v1.294.0**
  - [x] 2 bis — **v1.305.0** : liste blanche `hôte:port`, IP validée épinglée (httpx + IMAP/SMTP), NAT64/6to4/Teredo, garde sur WebDAV, Synology, vérificateur de liens des congés, RSS, désinscription. Écarté : ne plus publier `backend:8008` (clients directs non inventoriés). Reste : vérificateur de liens d'administration (`system_internet.py`), connecteurs gdrive/remarkable
- [x] 3. En-têtes web (CSP en observation, frame-ancestors…), `SECRET_KEY_FILE`, dépendances montées + `pip-audit` en CI — **v1.295.0**
  - [x] 3 bis — **v1.305.0** : secret Docker `secret_key` en prod, `report-uri` CSP, `img-src` réglable (`CSP_IMG_SRC`, wiki seul en prod), `CleChangee` explicite
  - [x] 3 ter — **v1.308.0** : CSP bloquante, HSTS (nginx de l'application, route HTTPS seule), `storage/.secret.key` retiré du stockage en prod

**Lot B — Vérité documentaire**
- [x] 4. Plans : bandeau d'état sur les 49 plans, 7 en-têtes faux corrigés, doublons fusionnés (HF, Logs, BookStack), README réécrit — **v1.291.0**
- [x] 5. ROADMAP rangée par thème (Fait / En cours / À faire / Idées), « Sessions » déplacées dans `docs/roadmap-archive.md` — **v1.291.0**
- [x] 6. CLAUDE.md remis au niveau du code (modules par thème, sources de vérité, flux sans n8n, règles de mémoire) — **v1.291.0**

**Lot C — Frontend : navigation et modèles de vue**
- [x] 7. Menu principal par thèmes (comme Paramètres), Journaux visibles, un seul nom par page — **v1.290.0** (menu cible du plan appliqué ; Administration reste ouverte aux utilisateurs)
- [x] 8. Un seul explorateur de dossiers (SmbFolderPicker, IndexedDocsTree, PartagesSource, IndexedFolders, ExplorerSource → maquette A) — **v1.300.0**
  - [x] 8 bis — **v1.306.0** : arbre agrégé en SQL (`services/arbre_documents.py`), voisins de préfixe corrigés, plafonds 2 000 / 20 000, méta de sélection juste. Reste : sélections restaurées d'un projet sans méta (estimation « approx. ») — était : `/api/documents/tree` agrège encore tout en Python (passer Créer › Parcourir sur `/documents/dossiers` quand il portera taille et longueur de texte) ; cases de sélection d'un autre niveau conservées mais non indexées (Explorer)
- [x] 9. Une carte document, une modale, une fonction de taille, un helper glisser-déposer — **v1.301.0**
  - [x] 9 bis — **v1.305.0** : 21 fenêtres sur `Modale`, 3 `fixed inset-0` justifiés figés par un test ; carte résultat sans boutons imbriqués. Reste : `metaSelection` alimenté par IndexedDocsTree seulement (estimation de taille approximative ailleurs)
- [x] 10. Code mort (7 composants, 4 hooks, chaîne d'upload, `organizeApi` + 14 méthodes), `models/__init__` complet, 2 endpoints sans client — **v1.293.0**
  - [x] 10 bis — **v1.305.0** (store, exports, relance d'extraction, e2e, docs/api.md) — était : `documentStore.fetchDocuments/documents/total/page/loading/error` sans appelant ; 11 exports superflus et 8 types jamais importés (`scripts/exports_inutilises.py --types`) ; `try/catch` sur « Relancer l'extraction » ; commentaires e2e périmés (DropZone, FileExplorer, mixtral) ; routes backend sans client UI à documenter dans docs/api.md (upload/zip, jobs/demo, links POST, generate/status, extract/jobs, extract/status, folders POST)

**Lot D — Backend : architecture en couches**
- [x] 11. Le métier sort des routeurs (27 imports `services → routers`, 23 `routers → routers`), test d'architecture à exceptions vides — **v1.302.0**
  - [x] 11 bis — **v1.305.0** (`_marquer_job_echoue` n'existait pas : tous les chemins d'échec journalisent déjà) — était : `HTTPException` levées depuis des services (proprietaire, originaux, dossiers_thematiques, acces) → exceptions métier ; `_progression` lu par job_handlers → `lire_progression()` ; `_marquer_job_echoue` avale sans journal ; reste de métier dans documents.py (`_calcul_purge`), sources.py (`_resoudre_perimetre`), auth.py (`_login`, `_callback`), dossiers.py (sérialiseurs) → étape 14
- [x] 12. L'extraction passe par le worker durable ; verrou Tika partagé entre processus ; une seule liste de handlers — **v1.303.0** (limite écrite : un seul processus worker pour la reprise des orphelins)
- [x] 13. Une seule source de configuration (`settings.ollama_*`, `os.environ`, `whisper-1` en dur, champs morts) — **v1.296.0** (bug du barème corrigé ; constante `_OCR_MODEL` retirée le 24/12/2026 (v1.388.1, défaut vision = qwen2.5vl:7b), garde « modèle de vision absent du parc » dans le diagnostic)
- [x] 14. Monolithes découpés : `init_db` → migrations numérotées (`backend/migrations/`, Alembic retiré), `job_worker` → `scheduler/` + `job_politique` + `purges`, `system.py` ×6, `documents.py` ×3, `dossiers.py` ×3, 4 fonctions longues — **v1.304.0**
  - [x] 14 bis — **v1.306.0** : `TOLERES_FICHIERS` vide, `init-db.sql` réduit aux extensions (migration 0015) — était : 6 fichiers encore > 800 l. sous cliquet (`services/extraction.py` 1 336 → mixin `extraction_ia.py` proposé, `ollama_service.py`, `grille_analyse.py`, `job_handlers.py`, `routers/inventaire.py`, `routers/emploi_domicile_visites.py`) ; `scripts/init-db.sql` à réduire aux extensions quand un test « base vide sans init-db » sera vert ; reprise des orphelins = un seul worker (documenté)

**Lot E — Performance**
- [x] 15. Requêtes : plus de `length(texte_extrait)`, lots sans texte, index `date_import`/jobs/embeddings, `LIKE` échappés, `ef_search` — **v1.298.0**
  - [x] 15 bis — **v1.305.0** : `texte_len` rempli en prod (229 124 lignes) puis `VACUUM (ANALYZE)`, `idx_documents_fts` retiré (migration 0014), « ≈ » affiché. Reste : réclamation des jobs par type (sur mesure de lenteur seulement)
- [x] 16. Infra : healthcheck du worker, session en cache, httpx partagé, pool réglable, nginx gzip/buffering, autovacuum par table — **v1.299.0**
  - [x] 16 bis — **v1.305.0** : LXC 102 = 6 Go / 2 cœurs / SSD → shared_buffers 256 Mo, work_mem 16 Mo, random_page_cost 1.1, plafonds Postgres 3 Go / backend 1,5 Go / worker 2 Go, appliqués en prod le 06/12. Reste : ~35 `httpx.AsyncClient` vers `http_partage` (gain faible) ; swap du LXC plein (RAM à décider côté Proxmox)
- [x] 17. Frontend : `usePolling` (pause onglet caché), `/api/jobs/summary`, `SettingsPage` < 500 lignes — **v1.297.0**
  - [x] 17 bis — **v1.305.0** — était : Paramètres › Vos coordonnées et Barème enregistrés mais non relus au chargement (`useParametres.ts` ne reprend pas `profil_*` / `bareme_*`) ; afficher « ≈ » quand `total_approx` est vrai ; menu du badge : 10 derniers renvoyés, 5 affichés

### Idées

#### 💭 Réflexion pour plus tard (idées non planifiées — NE PAS CODER sans validation)

> Pistes à mûrir. Rien ici ne doit être implémenté tant que l'utilisateur ne l'a pas explicitement
> sorti de cette section.

- [~] **Petit écran (smartphone)** — **rouvert par Thomas le 23/12/2026** (anomalies vues sur téléphone, à lister ; ou étudier une application) : état et contrôle du 23/12 dans [docs/recette-en-attente.md](docs/recette-en-attente.md), point 11. **Passe du 24/12/2026 (v1.388.0)** : en-tête sur une ligne (libellé des pannes masqué, bascule IA dans le menu du compte), volet Dossiers des mails fermé par défaut, liens / cases / curseurs / textes au doigt ; contrôle sur pile remplie, 27 routes vertes ; reste la liste des anomalies de Thomas. Validé par Thomas le 14/12/2026, livré en v1.333.0. Relevé de 27 pages et
  25 sections de Paramètres à 360 px, puis corrections : Mails, Contacts et fiche GED en plein écran avec retour,
  Agenda (mois en points, semaine en liste), en-tête sur une ligne, Wiki empilé, fenêtres et trois sections de
  Paramètres. Boutons, listes et champs à 40 px au doigt depuis v1.333.3
  (règle unique dans `index.css`).
  Le geste « retour » ferme ce qui est ouvert avant de quitter la page (v1.333.1, `hooks/useRetourFerme.ts`).

---

## 10. Décisions tranchées et refus

- **Carte des intervenants** : refusée (09/09/2026).
- **Abonnement au calendrier** (flux vers l'extérieur) : refusé (06/09/2026).
- **Fiche de paie** : pas de logiciel de paie, pas de bulletin fait maison (10/09/2026).
- **Réorganisation physique** des fichiers : confiée à Rangement (13/10/2026) ; `/organize/apply` reste coupé hors du module.
- **Rangement** : module de Matothèque (10/11/2026) ; Thomas range et valide lui-même depuis l'application.
- **Mails** : aucun envoi sans clic de confirmation ; l'IA ne fait que proposer (épic Mails, étape 18).
- **Passerelle wiki** : pas de « lot 0 » ; rien ne se publie avant la passerelle ([docs/plan-passerelle-wiki-multiprojets.md](docs/plan-passerelle-wiki-multiprojets.md)).
- **Composeur Yealink** : suspendu le 03/12/2026 (non déclaré dans la passerelle, livre 186 gardé).
- **lycostorrent** : envoi de listes non codé, reporté (note du 16/11/2026).
- **n8n** : retiré en v1.197.0 (18/11/2026). Le scan incrémental est dans le worker.
- **GHCR** : abandonné. Le registre réel est Gitea ; pousser un tag git ne construit aucune image.
- **NAS Synology** : pas la cible de déploiement (le LXC 102 l'est) ; le NAS est une source SMB.
- **Montage NAS externe pour les sauvegardes** : abandonné (28/11/2026) : Proxmox Backup Server copie le LXC chaque nuit.
- **Sorties Internet** : 100 % local ; toute sortie est confirmée et centralisée dans « Demandes Mise à jour internet ».

---

## 11. Archive

Les séances d'usage datées (par date décroissante), le statut général historique, les Acquis (≤ v1.7.2), Cosmétique, Besoins prioritaires (Phases 1-3), Phase 4, l'intro des chantiers cadrés et le Changelog versionné sont dans [docs/roadmap-archive.md](docs/roadmap-archive.md). Le [CHANGELOG](CHANGELOG.md) fait foi pour les versions.
