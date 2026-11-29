# Plan — Rangement : regrouper les sagas de films

> **Statut : plan écrit, décisions prises le 28/11/2026 (« ok recommandations »), rien n'est codé.**
> Demande de Thomas : « Rangement doit pouvoir me proposer de regrouper les films comportant des
> suites dans un même répertoire, aide de l'IA et de PLEX. Exemple DUNE, Astérix, Avatar, James Bond 007… ».
> Format pensé pour `/ecc:plan-orchestrate docs/plan-sagas-films.md`.

## Cible

```
Films/Dune/Dune (2021)
Films/Dune/Dune - Deuxième partie (2024)
Films/James Bond 007/…
Dessins Animes/Astérix/…        ← les animés d'une saga mixte restent dans leur rubrique
```

Rangement **propose** ; Thomas **accepte** une saga (le dossier est créé dans le plan) ; les films
apparaissent alors « proposés » dans la colonne **« Ranger dans »** de la Carte ; **un lot** déplace,
avec aperçu et annulation. Rien n'est renommé : seul le dossier parent change, Plex suit.

## Décisions — ✅ prises le 28/11/2026 (recommandations validées)

| # | Question | Décision |
|---|---|---|
| D1 | Nom du dossier | **Nom court sans « Collection »** (« Dune », « James Bond 007 »), modifiable avant création |
| D2 | Saga mixte films + animés (Astérix, Spider-Man…) | **Un dossier par rubrique** : `Films/Astérix` et `Dessins Animes/Astérix` |
| D3 | Portée | **Films et Dessins Animes** |
| D4 | L'IA en complément de Plex | **Oui, la nuit**, comme le reste du plan (usage `classement_plan`) |

## Sources

1. **Plex d'abord** (réseau local, lecture seule, client existant `services/rangement/plex.py`) : les
   bibliothèques de **films** (`type == "movie"`), leurs films (`/library/sections/{clé}/all?type=1`)
   avec la balise `Collection` (« Dune Collection ») et le chemin de chaque fichier. Les collections
   automatiques de Plex viennent de ses données de films : fiables, aucune sortie Internet.
2. **IA locale ensuite**, la nuit : les films sans collection Plex (non identifiés, ou hors collection),
   par leur **nom de dossier** seulement. Elle ne choisit que parmi les films présents, groupes d'au moins
   2 films, confiance affichée. Jamais d'Internet (règle « 100 % local »).

## Garde-fous

- Saga d'un seul film : jamais proposée. Film déjà rangé dans une saga : « bien placé », jamais déplacé
  vers une autre sans accord explicite.
- « Ignorer » une saga est **mémorisé** : elle n'est plus reproposée.
- Plex injoignable (session de Thomas fermée, jeton refusé) : bandeau qui le dit, IA seule ; nouvel
  essai la nuit. Le jeton ne sort jamais du client Plex (ni journal, ni message).

## Étape 1 — Lire les collections Plex et les relier aux films de l'inventaire

- `plex.py` : `bibliotheques_films(url, jeton)` → bibliothèques de films avec, par film : chemin du
  fichier, titre, année, collections. Même gestion d'erreurs que `bibliotheques_series`.
- `services/rangement/sagas.py` : `sagas_plex(...)` relie chaque fichier Plex à l'élément de 1er niveau
  de la rubrique (le **dossier du film** `Films/Dune (2021)`, ou le fichier s'il est posé seul) grâce à
  `plex.relatif` ; regroupe par collection et par rubrique (D2) ; nom court (D1 : « Collection »,
  « Saga », « - Collection » retirés) ; écarte les groupes de moins de 2 et ce qui est déjà rangé.
- **Tests** (réponses Plex simulées, comme `test_titres_episodes.py`) : Dune à 3 films dont 1 déjà rangé,
  Astérix mixte → 2 sagas, collection d'un seul film écartée, Plex injoignable → erreur propre.
- **Fin** : une fonction pure rend la liste des sagas proposées pour la Médiathèque, sans rien écrire.

## Étape 2 — Proposer : table des sagas, Plex puis IA de nuit, « Ignorer » mémorisé

- Table `plan_sagas` (créée au démarrage par `database.py`) : `emplacement_id, rubrique, nom, source
  (plex | ia), confiance, membres (JSON des chemins), statut (proposee | acceptee | ignoree), cle`
  (rubrique + nom normalisé, unique par emplacement), dates. Un recalcul garde « ignorée » et « acceptée ».
- Tâche `plan_sagas` dans le worker (classe « fond ») : Plex à toute heure, l'IA seulement dans la
  plage de nuit du plan ; enfilée par le bouton « Chercher les sagas » et après un scan.
- `/api/inventaire/plan/sagas` : lister, lancer, ignorer, renommer.
- **Tests** : recalcul idempotent, « ignorée » conservée, IA hors plage non appelée, réponse IA hors des
  films présents écartée.

## Étape 3 — Accepter une saga : dossier dans le plan, propositions dans « Ranger dans »

- « Créer le dossier » : nœud enfant `Films/Dune` (de la rubrique), puis propositions **proposées**
  `destination = Films/Dune`, `par = plex | ia`, raison « Saga Dune (Plex) » pour chaque membre pas
  encore rangé. Elles apparaissent dans la colonne « Ranger dans » et dans l'onglet Plan.
- `plan.calculer` ne les écrase pas (une proposition de saga d'un élément inchangé est gardée).
- Écran : encart **« Sagas »** dans *Plan de classement* — nom (modifiable), source, nombre de films
  (dont déjà rangés), rubrique ; boutons « Créer le dossier » et « Ignorer » ; bandeau Plex indisponible.
- **Tests** : vitest (encart, renommer avant création), pytest (création du nœud, propositions, calcul
  qui ne les efface pas).

## Étape 4 — Recette sur la Médiathèque, aide, livraison

- Recette réelle : chercher les sagas, accepter **Dune**, ranger par un lot, vérifier dans Plex, annuler
  si besoin. Aide intégrée du Rangement, CHANGELOG, ROADMAP, `/livrer`.
- **Fin** : la prod propose les sagas de la Médiathèque, et un lot Dune est rangé (par Thomas).

## Hors périmètre

- Renommer les fichiers de films. Toucher aux autres rubriques (DVD, Documentaires…) : D3.
- Créer ou modifier des collections **dans Plex** : Matothèque ne fait que lire Plex.
