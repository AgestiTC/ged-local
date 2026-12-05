# Plan — Dossiers : importer dans un sous-dossier thématique + analyse d'import ouverte à l'IA GECO
> **État :** terminé (v1.242.0) — sous-dossiers thématiques et analyse d'import ouverte à l'IA GECO.

> 25/11/2026 · demande de Thomas (page `/dossiers/mon-bebe-0-1-an`).
> Branche à créer depuis `main` dans un worktree (jamais dans le dépôt partagé).

## Constat (code lu)

- La création de sous-dossiers **existe déjà** (`DossierDetailPage.tsx` §« Sous-dossiers »,
  `dossiersApi.create({ titre, parent })`). Ce qui manque : **choisir où vont les nouvelles
  entrées**. Le panneau « Importer (IA / CSV) » et « Ajouter une ressource » écrivent toujours
  dans le dossier courant (`importRessources(dossier.slug, …)`), d'où des sections à plat
  (« Enfant sourd », « Signes avec bébé entendant »…) au lieu d'un sous-dossier « Langue des signes ».
- `POST /dossiers/{ref}/ressources/import` déduplique et **complète** (URL manquante) uniquement
  dans `ref`. Importer directement dans un enfant perdrait la complétion des ressources du parent.
- `POST /dossiers/importer/parse` → `dossier_import.parser_ressources` appelle
  `runtime_config.model_for("enrichissement")` : usage **de fond**, donc exclu de GECO
  (`ollama_service.USAGES_DE_FOND`), sans `sortie_geco_autorisee` ni garde `refusEnvoiIa` côté écran.
  Le bouton est libellé « Analyser (IA locale) » en dur. C'est pourtant un geste **interactif**.

## Étape 1 — Backend : import vers un sous-dossier de destination

Ajouter au corps de `POST /dossiers/{ref}/ressources/import` un champ optionnel `destination`
(slug d'un **descendant** de `ref`, même contrôle que `cibles-deplacement`). Dédoublonnage et
complétion portent sur `ref` **et** la destination ; les ressources **nouvelles** sont créées dans
la destination (position en fin). Destination hors famille → 422. Sans `destination`, comportement
inchangé. Réponse : ajoute `destination: {slug, titre}`.

Acceptation : tests pytest (ajout dans l'enfant ; complétion d'une ressource sans URL du parent
quand la destination est un enfant ; 422 hors famille ; rétrocompatibilité sans champ).

## Étape 2 — Frontend : choisir / créer le sous-dossier de destination

Dans le panneau « Importer (IA / CSV) » et le formulaire « Ajouter une ressource » : liste
« Ranger dans : ce dossier | (sous-dossiers) | + Nouveau sous-dossier… » (création en ligne via
`dossiersApi.create`, puis sélection automatique). Choix **mémorisé par dossier**
(localStorage, clé par slug) pour que toutes les nouvelles entrées y aillent. Toast :
« N ressource(s) ajoutée(s) dans « Langue des signes » ». Recharger dossier + barre latérale
(`signalerDossiersMaj`). Même sélecteur dans `IAInternetPage` au retour d'import si simple.

Acceptation : vitest (choix mémorisé et relu ; création en ligne puis import vers le nouveau slug ;
défaut = dossier courant) ; aucun `crypto.randomUUID` / `navigator.clipboard` direct.

## Étape 3 — Backend : l'analyse d'import suit le bouton IA LOCAL / IA GECO

D'abord **reproduire** le refus observé quand IA GECO est active (route, code HTTP, message).
Puis : `importer_parse` résout le modèle par `modeles_externes.resoudre_modele_interactif`
(usage interactif non de fond — à choisir, ex. `chat`) et ouvre
`sortie_geco_autorisee("/api/dossiers/importer/parse")` ; en mode local, comportement actuel
(modèle local, `format="json"`). Côté GECO, le JSON est demandé par consigne et relu avec la même
tolérance (`_nettoyer`). La consigne « extraire, jamais inventer d'URL » est conservée. Erreurs
`ErreurGeco` → leur `status_code` et message français. La barrière serveur (base relue, journal
`sortie_geco`) reste l'unique décideur.

Acceptation : tests (local → modèle local, aucune sortie GECO ; geco → modèle `geco/…` avec
contexte ouvert et ligne de journal ; GECO refusé → message clair, pas de 500).

## Étape 4 — Frontend : bouton « Analyser » selon la destination

`analyserIA` (DossierDetailPage) et l'équivalent d'`IAInternetPage` appellent `refusEnvoiIa()`
avant l'envoi ; libellé et mention sous le bouton selon `useIaDestinationStore` :
« Analyser (IA locale) » / « Analyser (IA GECO — internet) » + « le texte collé part chez GECO ».
Le bouton n'est **jamais** désactivé à cause du mode GECO (seulement texte vide / en cours).

Acceptation : vitest (libellé selon destination ; envoi bloqué si la destination vient de changer ;
bouton actif en mode GECO).

## Ajout du 25/11 — déplacer une section entière, renommer un dossier

Demande : déplacer la section « ENFANT SOURD · 4 » du dossier « 0-1 an » vers son sous-dossier
`langue-des-signes`, et pouvoir renommer un dossier / sous-dossier (le sous-dossier a été créé
avec le titre « langue-des-signes »).

Constat : une **section** = la valeur `groupe` des ressources (`dossier.groupes`). On ne peut
déplacer qu'**une** ressource à la fois (`POST /dossiers/ressources/{rid}/deplacer`, glisser-déposer
d'une carte), et cette route **ne vérifie pas** que la destination est de la même famille
(contrairement à `cibles-deplacement`). Le renommage existe côté serveur
(`PATCH /dossiers/{ref}` + `DossierPatch.titre`, `dossiersApi.update` l.1982) mais **aucun écran**
ne le propose. Le slug reste stable au renommage (liens et localStorage préservés) : voulu.

## Étape 5 — Backend : déplacer toute une section vers un autre dossier

Nouvelle route `POST /dossiers/{ref}/groupes/deplacer` `{groupe, dossier}` : déplace TOUTES les
ressources de `ref` dont `groupe` vaut la valeur donnée (actives ET archivées, « Sans groupe » =
`groupe` NULL), dans l'ordre, en fin de destination, en **conservant le nom de groupe** (la section
réapparaît telle quelle dans le sous-dossier). Destination contrôlée comme `cibles-deplacement`
(même famille, ≠ `ref`) sinon 422 ; section vide → 404. Une seule transaction. Réponse
`{deplacees, destination:{slug,titre}}`. Durcir au passage `deplacer_ressource` avec le même
contrôle de famille.

Acceptation : pytest (4 ressources dont une archivée déplacées, ordre conservé, groupe conservé ;
422 hors famille ou destination = source ; 404 section inconnue ; « Sans groupe » géré).

## Étape 6 — Frontend : « Déplacer la section » + glisser une section sur un sous-dossier

Sur l'en-tête de chaque section (ex. « ENFANT SOURD · 4 ») : menu « Déplacer la section vers… »
listant `cibles` (déjà chargées), et en-tête **déplaçable** par glisser-déposer sur une carte de
sous-dossier ou le parent du fil d'Ariane (réutiliser `dropProps`, avec un type de glissé distinct
d'une ressource). Confirmation « Déplacer les 4 ressources de « Enfant sourd » vers
« Langue des signes » ? », toast, `charger()` + `signalerDossiersMaj()`.

Acceptation : vitest (le menu appelle la route avec groupe + slug ; un glissé de section n'est pas
pris pour un glissé de ressource ; liste des cibles sans le dossier courant).

## Étape 7 — Frontend : renommer un dossier / sous-dossier

Crayon à côté du titre du dossier (en-tête de `DossierDetailPage`) et sur chaque carte de
sous-dossier : édition en ligne (Entrée = valider, Échap = annuler, vide refusé) via
`dossiersApi.update(ref, { titre })`. Le slug ne change pas (dit en infobulle). Rafraîchir la page,
la barre latérale (`signalerDossiersMaj`) et le fil d'Ariane. Description modifiable au même endroit
si trivial.

Acceptation : vitest (validation, annulation, titre vide refusé ; barre latérale notifiée) ;
pytest confirmant que `PATCH titre` ne touche pas au slug.

## Livraison

`/verify` (pile jetable, routes HTTP **et** HTTPS), CHANGELOG + ROADMAP, puis `/livrer`
(déploiement vérifié). Aucune étape applicative : Thomas crée « Langue des signes » et le choisit.
