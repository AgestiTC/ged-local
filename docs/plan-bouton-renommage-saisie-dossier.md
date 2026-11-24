# Plan — séries imbriquées, bouton « Renommer » depuis la Carte, saisie de dossier (Rangement)

> **État (24/11/2026)** : étapes 0 à 3 codées sur `feat/rangement-series-imbriquees` (tests verts) ;
> étape 4 = revue + vérification dans l'appli, puis livraison.

> Demande de Thomas, 24/11/2026. Constat : sur Rangement › Carte, le panneau « Noms de fichiers »
> affiche 489 mal nommés dans `Series/NCIS`, mais rien n'y mène au renommage (Plan de classement).
> Dans le Plan, le champ « Limiter au dossier » a reçu `serie/ncis` → 0 proposition, car
> (1) la comparaison est sensible à la casse et au chemin exact (`Series/NCIS`),
> (2) la liste ne propose que les dossiers qui ont DÉJÀ des propositions (`dossiersProposables`, 2 niveaux).

> **Puis (même jour)** : avec `Series/NCIS` bien saisi, toujours 0. Cause réelle : NCIS est rangé en
> `Series/NCIS/{NCIS, NCIS Origins, Tony&Ziva}/NCIS.S17…` — un niveau de trop, et des saisons au nom de
> téléchargement. La règle des séries ne regardait que `Series/<Série>/<saison|pack>` : ni « Calculer », ni
> « Titres des épisodes (Plex) » (qui n'accepte que `Series/<Série>/S17`) n'y voyaient rien. Option 2 retenue
> par Thomas : la règle des séries apprend ce cas (étape 0).

Fichiers concernés (sur `main`) :
`frontend/src/components/rangement/NomsFichiers.tsx`, `CarteInventaire.tsx`, `PlanClassement.tsx`,
`choixRangement.ts`, `frontend/src/pages/RangementPage.tsx`, `frontend/src/api/inventaire.ts`
(`inventaireApi.carte(emplacementId, chemin)` rend déjà les sous-dossiers d'un chemin).

## Step 0 — Règle des séries : séries imbriquées [x]

`backend/services/rangement/plan.py` (`unites_series` → `_sous_serie`). Dans un dossier de série, un dossier
qui n'est ni une saison ni un pack mais CONTIENT des saisons, packs ou épisodes :
- il répète la série (`NCIS/NCIS`, casse/accents/ponctuation ignorés) → ses saisons remontent :
  `Series/NCIS/NCIS/NCIS.S17` → vidé dans `Series/NCIS/S17` ;
- sinon c'est une autre série → elle remonte entière dans la rubrique (`Series/NCIS Origins`), ses saisons
  sont proposées au calcul qui suit le rangement ; nom déjà pris dans la rubrique → rien (ce serait une fusion) ;
- sans saison reconnue dedans (`22.11.63/1`, `Bonus`) → pas touché.
Propositions ordinaires (`par = regle`) : validation, lot, annulation. Ensuite « Titres des épisodes (Plex) »
trouve des `Series/NCIS/S17` et propose `NCIS - S17E01 - Titre.mkv`.

Acceptation : tests `test_series_imbriquees_*` (propositions, rangement, saisons de la sous-série au calcul
suivant, annulation) ; suite Rangement inchangée.

## Step 1 — Lien profond vers le Plan de classement [x]

Le Plan lit dans l'adresse l'emplacement et le dossier : `/rangement?onglet=plan&emplacement=<id>&sous=<chemin>`.
`PlanClassement` initialise `choisi` et `sous` depuis ces paramètres (au lieu de remettre `sous` à vide au
changement d'emplacement quand il vient de l'adresse). Lu une seule fois : changer d'emplacement à la main vide
le dossier, comme avant. Un emplacement sans plan (ex. Home-TOM) ouvre le premier emplacement, sans dossier.

Acceptation : ouvrir l'URL avec `emplacement` + `sous=Series/NCIS` sélectionne l'emplacement et filtre la
liste ; changer d'emplacement à la main vide toujours le dossier ; test vitest de la lecture des paramètres.

## Step 2 — Bouton « Renommer ces fichiers » sur la Carte [x]

Dans `NomsFichiers`, quand `mal_nommes > 0`, ajouter un bouton/lien « Renommer ces fichiers → » qui mène
au lien profond du Step 1 avec l'emplacement et le chemin affichés par la Carte. Libellé d'aide : rien n'est
renommé sans validation ni « Ranger ce lot ». Pas de bouton quand tout est bien nommé.

Acceptation : bouton visible seulement si `mal_nommes > 0` ; il pointe vers
`/rangement?onglet=plan&emplacement=<id>&sous=<chemin>` ; test vitest du rendu conditionnel.

## Step 3 — Saisie « Limiter au dossier » dynamique, insensible à la casse [x]

Remplacer le `<datalist>` par une saisie avec suggestions à la frappe :
- suggestions = vrais sous-dossiers de l'inventaire (`inventaireApi.carte(emp.id, parent)`), niveau par
  niveau : taper `Series/` liste les séries, `Series/nc` filtre sur « NCIS », « NCIS Origins » ;
- filtre insensible à la casse et aux accents (`serie/ncis` propose `Series/NCIS`) ; choisir une
  suggestion écrit le chemin EXACT ;
- clavier : flèches, Entrée, Échap ; `aria-activedescendant`, rôle `combobox`/`listbox` ;
- frappe anti-rebond (~200 ms), un appel par dossier parent mis en cache ;
- si le texte saisi ne correspond exactement à aucun dossier mais qu'un dossier correspond sans tenir compte
  de la casse, utiliser le chemin exact (fonction PURE dans `choixRangement.ts`, testée) ; sinon afficher
  « Dossier introuvable dans l'inventaire » au lieu de « 0 proposition ».

Acceptation : `serie/ncis` suggère et retient `Series/NCIS` ; navigation clavier testée ; fonctions pures
de normalisation/correspondance couvertes par vitest.

Out of scope : modifier le backend ou la règle `plan.dans_le_dossier` (reste exacte, le frontend envoie
le chemin exact).

## Step 4 — Revue, aide et vérification [~]

Revue TypeScript/React (accessibilité du combobox, hooks), mise à jour de l'aide wiki Rangement
(« Renommer en masse les épisodes ») et du CHANGELOG, puis `/verify` sur la pile jetable et test par la
route HTTP (`http://192.168.42.83:3003`).

Acceptation : vitest + tsc verts ; parcours Carte → bouton → Plan filtré sur `Series/NCIS` vérifié dans l'appli.
