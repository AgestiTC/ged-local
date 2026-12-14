# Plan — Menu « REMARKABLE » : notes manuscrites dans Matothèque
> **État :** étapes 0 à 7 livrées en v1.323.0 (13/12/2026). Étape 8 (envoi d'un document) livrée en v1.332.0
> (14/12/2026), premier envoi réel réussi le jour même (PDF) ; EPUB pas encore essayé sur la vraie tablette.

## Tranché (13/12/2026)

- **R1** : reMarkable 2. **R2** : A + C (SSH en Wi-Fi, dépôt à la main). **R3** : lecture seule. **R4** : bouton et essai
  toutes les 30 minutes. **R5** : MyScript ignoré.
- **Écarts avec le plan** : code dans `backend/services/remarkable/` ; lecture par `tar` sur SSH (pas de SFTP) ; rendu
  maison avec `pymupdf` (pas de `rmc`) ; « Ranger » passe par la boîte à scans, qui propose et attend la validation ;
  gabarit non dessiné ; PDF de la tablette copiés à la demande, EPUB ignorés.
- **v1.324.0 — « à vérifier »** : un second modèle local contrôle chaque page (`services/remarkable/relecture.py`, seuil 0,80
  mesuré sur des polices manuscrites déformées ; à recaler sur la vraie écriture).
- **À valider sur la vraie tablette** : calage du fond des PDF annotés, qualité de lecture sur la vraie écriture
  (les essais ont été faits avec des polices manuscrites).

## Besoin (mots de l'utilisateur, reformulés)

Thomas utilise une tablette **reMarkable**. Il veut :

1. un **menu « REMARKABLE »** dans Matothèque qui montre ses notes ;
2. la **transcription** du manuscrit en texte (indexé dans la GED, donc cherchable) ;
3. la **correction de la note**, c'est-à-dire de la transcription (avec une aide de l'IA, validée par lui) ;
4. **ranger** le fichier dans un dossier grâce au module **Rangement**, avec une **proposition de l'IA**.

## Décisions à trancher AVANT de coder (étape 0)

| # | Question | Options | Recommandation |
|---|---|---|---|
| R1 | Quel modèle de tablette ? | reMarkable 2 · Paper Pro · Paper Pro Move | À demander. Il décide de R2 : sur la **Paper Pro**, le SSH exige le **mode développeur**, qui **efface la tablette** à l'activation. |
| R2 | Comment récupérer les notes ? | **A** SSH en Wi-Fi (local) · **B** API cloud reMarkable (`rmapi`) · **C** dépôt manuel (export PDF via l'interface USB `http://10.11.99.1`, ou dossier surveillé) | **A + C** : 100 % local. **B** seulement si A est impossible, comme **sortie Internet déclarée et confirmée** dans *Demandes Mise à jour internet*. |
| R3 | Sens de la synchro | lecture seule · aller-retour (envoyer un PDF vers la tablette) | **Lecture seule en v1.** L'envoi vers la tablette est une étape à part (étape 8). |
| R4 | Quand synchroniser ? | à la demande · périodique · les deux | **Les deux** : bouton « Synchroniser », plus un essai périodique qui échoue sans bruit quand la tablette est en veille (elle l'est la plupart du temps). |
| R5 | Transcription intégrée de reMarkable (MyScript) | l'utiliser · l'ignorer | **L'ignorer** : elle passe par le cloud, avec abonnement Connect. On transcrit en local avec le modèle de vision. |

## Ce qui existe déjà et qu'on réutilise

- **Boîte à scans** (`docs/plan-scan-vers-ged.md`, phase 1) : même logique de *boîte d'arrivée*,
  puis profil, puis rangement validé. Le menu REMARKABLE en est le pendant pour les notes.
- **Vision** : `runtime_config.model_for("vision")` (qwen2.5vl:7b, ministral-3:14b), avec repli
  de la famille. Tesseract via Tika est **mauvais sur le manuscrit** : on ne s'en sert pas ici.
- **Contrôle croisé OCR + vision** (mémoire `ocr-vision-scan-quality`) : utile pour les notes qui
  mêlent texte tapé et manuscrit.
- **Rangement** (épic, `docs/plan-integration-rangement-mails.md`) : **un seul exécutant** des
  déplacements (`services/deplacements.py`), **un seul journal** (`reorg_moves`, colonne `origine`
  = `remarkable`), usage IA `classement_plan`, **validation humaine**.
- **Worker durable** (`job_worker`) : synchro, rendu et transcription y passent. L'état est **en
  base, jamais en mémoire** (uvicorn `--workers 2`).
- **Secrets chiffrés** (`services/crypto.py`, Fernet) pour le mot de passe SSH ou le jeton cloud.

## Format des notes reMarkable (repère technique)

- Sur la tablette : `/home/root/.local/share/remarkable/xochitl/` → `<uuid>.metadata` (nom, dossier
  parent, date), `<uuid>.content` (ordre des pages, gabarit), `<uuid>/<page>.rm` (traits).
- Logiciel 3.x : format **`.rm` v6**. Lecture en Python avec **`rmscene`**, rendu SVG/PDF avec **`rmc`**.
  Les PDF annotés gardent le PDF d'origine à côté : on fusionne PDF et calque de traits.
- ⚠️ Le format change avec les versions du logiciel de la tablette : **épingler** `rmscene` et
  tenir un jeu de notes témoins (comme pour Tika 3 → 4, cf. CLAUDE.md).

## Étapes

### Étape 0 — Cadrage (décisions R1 à R5)
- **Objectif** : trancher R1 à R5 avec Thomas, et consigner les choix dans ce fichier.
- **Fait quand** : le tableau des décisions porte une colonne « Tranché ».

### Étape 1 — Modèle de données et réglages
- **Objectif** : tables `remarkable_appareils` (adresse, mode d'accès, secret chiffré, dernière
  synchro) et `remarkable_notes` (uuid tablette, nom, dossier tablette, nb de pages, date de modif
  tablette, `document_id` vers la fiche GED, statut `nouvelle | rendue | transcrite | corrigee |
  rangee | erreur`). Migrations à chaud dans `database.py`.
- **Paramètres** : section « reMarkable » dans le thème **Intégrations** (`groupe` + `mots`),
  avec un bouton « Tester » (comme les scanners).
- **Fichiers** : `backend/models/remarkable.py`, `backend/database.py`, `frontend/src/pages/SettingsPage.tsx`.
- **Tests** : pytest des modèles (SQLite **et** PostgreSQL via `/verify`) ; vitest « chaque section a un thème connu ».

### Étape 2 — Client de la tablette (récupération)
- **Objectif** : `services/remarkable_client.py` avec un **transport injectable** (SSH/SFTP,
  dépôt manuel, cloud plus tard), testé contre une **fausse tablette** (arborescence `xochitl` témoin).
  Liste les notes, détecte les nouvelles et les modifiées (date + empreinte), copie les fichiers
  dans `storage/remarkable/<uuid>/`.
- **Garde-fous** : lecture seule sur la tablette ; délai court ; tablette injoignable = « en veille »,
  pas une erreur ; aucun appel Internet en mode A ou C.
- **Tests** : pytest sur la fausse tablette (nouvelle note, page ajoutée, note supprimée, tablette injoignable).

### Étape 3 — Rendu des pages
- **Objectif** : job `remarkable_rendu` : `.rm` → **PDF** (le document gardé dans la GED, fidèle
  au manuscrit) et **PNG par page** (ce qu'on donne au modèle de vision). Fusion PDF + traits pour
  les PDF annotés. Création ou mise à jour de la fiche GED (`source = 'remarkable'`), versionnée si
  la note change sur la tablette.
- **Fichiers** : `backend/services/remarkable_rendu.py`, `backend/services/job_worker.py`.
- **Tests** : rendu des notes témoins (une page, plusieurs pages, PDF annoté, gabarit ligné).

### Étape 4 — Transcription du manuscrit (IA locale)
- **Objectif** : job `remarkable_transcription`, page par page, avec l'usage **`transcription_manuscrit`**
  (par défaut le modèle de vision). Le prompt demande du **Markdown** (titres, listes, cases à cocher)
  et marque les mots illisibles `[?]`. Le texte va dans `texte_extrait`, puis enrichissement et
  embeddings comme tout document.
- **Classe de tâche** : lot (priorité basse), le GPU étant partagé (`concurrence_gpu`).
- **Tests** : faux client Ollama ; une page vide ne fait pas d'appel ; `num_ctx` toujours envoyé ; pas d'appel `/v1/*`.

### Étape 5 — Menu REMARKABLE (écran)
- **Objectif** : entrée de menu **« REMARKABLE »** et page `RemarkablePage.tsx` : arborescence des
  dossiers de la tablette, liste des notes avec leur statut (pastilles comme la GED), bouton
  « Synchroniser », et la fiche d'une note en **vue côte à côte** : la page manuscrite à gauche, la
  transcription à droite, page par page.
- **Fichiers** : `frontend/src/pages/RemarkablePage.tsx`, `frontend/src/components/remarkable/*`, `frontend/src/api/index.ts`, `backend/routers/remarkable.py`.
- **Règles** : `copierTexte()` et `uuid()`, jamais `navigator.clipboard` ni `crypto.randomUUID` ;
  tester par la route HTTP `http://192.168.42.83:3003`.
- **Tests** : vitest de la page et de la vue côte à côte.

### Étape 6 — Correction de la note
- **Objectif** : édition de la transcription dans la vue côte à côte, en **enregistrement
  automatique** (comme les titres de Dossiers). Bouton **« Proposer une correction (IA) »** :
  orthographe, mots `[?]` et mise en forme, présentés en **différences à accepter ou refuser** ;
  rien n'est appliqué sans clic. La version corrigée remplace `texte_extrait` (réindexation,
  embeddings refaits) ; la transcription brute est gardée pour revenir en arrière.
- **Usage IA** : `correction_note` (modèle de rapport par défaut, bonne écriture FR).
- **Bonus** : les corrections de Thomas alimentent les corrections apprises du chantier prompts + RAG (B7), si c'est utile.
- **Tests** : pytest de l'API d'édition (version brute conservée, réindexation déclenchée) ; vitest des différences.

### Étape 7 — Ranger la note (avec Rangement et l'IA)
- **Objectif** : bouton **« Ranger »** sur une note : l'IA propose un **dossier de destination**
  (usage `classement_plan`, à partir de la transcription corrigée et du plan de classement), un
  **nom de fichier** et des **tags** ; Thomas valide ou change, puis le déplacement passe par
  **`services/deplacements.py`** (journal `reorg_moves`, `origine = 'remarkable'`, annulable).
- **⚠️ Dépendance** : épic Rangement, **étapes 8 à 10**. D'ici là, version réduite : l'IA propose
  dossier et tags, on applique **les tags seulement**, et **aucun fichier n'est déplacé**
  (mémoire : seul Rangement déplace).
- **Tests** : proposition IA avec un faux modèle ; aucun déplacement sans validation ; annulation.

### Étape 8 — (option) Envoyer un document vers la tablette
- **Objectif** : depuis une fiche GED, « Envoyer sur la reMarkable » (PDF/EPUB) ; seulement si R3
  dit aller-retour. Écriture sur la tablette = action **confirmée**, jamais automatique.
- **Fait (v1.332.0)** : `services/remarkable/envoi.py`, tâche `remarkable_envoi`. On ajoute un document neuf (fichier
  préparé à côté, empreinte contrôlée, `.metadata` posé en dernier), puis `systemctl restart xochitl`. L'identifiant
  vient du contenu : renvoyer le même fichier ne touche pas aux annotations. `reset-failed` avant chaque relance,
  sinon systemd met le service en échec après quelques relances rapprochées.
- **À savoir** : une tablette reliée à un compte reMarkable envoie elle-même le document dans son cloud ; la
  confirmation le dit.
- **Validé sur la vraie tablette (14/12/2026)** : un PDF apparaît après la relance et s'ouvre. Reste à essayer un EPUB.

### Étape 9 — Recette et documentation
- **Objectif** : `/verify` sur une pile jetable avec la fausse tablette ; essai réel sur la tablette
  de Thomas ; page d'aide utilisateur ; ROADMAP et CHANGELOG à jour ; livraison par `scripts/deployer.ps1`.
- **Étapes applicatives à lister à la livraison** : saisir la tablette dans Paramètres › Intégrations,
  activer le SSH (ou le mode développeur sur la Paper Pro), lancer une première synchro.

## Hors champ (v1)

- La transcription cloud de reMarkable (MyScript), et toute sortie Internet non déclarée.
- La reconnaissance des schémas et dessins : on garde l'image, on ne la transcrit pas.
- L'écriture sur la tablette en dehors de l'étape 8.
