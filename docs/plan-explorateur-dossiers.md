# Plan — Un seul explorateur de dossiers (maquette A)

> **Statut : ✅ étapes 1 à 5 livrées en v1.272.0 (29/11/2026)** — maquettes B, C et Doublons pour plus tard. *(Avant : plan écrit, rien n'est codé)* (demande de Thomas le 28/11/2026 : « unifier la navigation
> des dossiers… dans Rangement j'aime bien le rendu visuel de la colonne de droite, à garder »).
> Maquettes : <https://claude.ai/artifact/NgXTuya5kQLHYnvPeoVWFg> — **Thomas a choisi la maquette A**.
> Format pensé pour `/ecc:plan-orchestrate docs/plan-explorateur-dossiers.md` : une étape = un
> objectif, des fichiers, des tests, un critère de fin.
>
> ⚠️ **Partir de `main`** : le module Rangement (`CarteInventaire.tsx`) n'existe pas sur `feat/ia-geco`.

## Constat (relevé du 28/11/2026)

On parcourt les dossiers de **sept façons** selon l'écran :

| Composant | Écran | Forme | Sélection |
|---|---|---|---|
| `components/rangement/CarteInventaire.tsx` | Rangement › Carte | emplacements + tableau, fil d'Ariane | aucune |
| `components/files/IndexedDocsTree.tsx` | Créer › Parcourir | arbre dépliable | multiple |
| `components/ged/IndexedFolders.tsx` | Sources (désindexer) | arbre, cases | multiple |
| `components/ged/AllDocumentsView.tsx` | GED › Tout afficher | liste plate ou groupée | aucune |
| `components/ged/SmbFolderPicker.tsx` | Doublons, Liens, Réorganiser, Paramètres | partages puis liste | un dossier |
| `components/files/FolderSelector.tsx` | Dossiers surveillés | liste disque système | un dossier |
| `components/rangement/ChoixDossier.tsx` | Rangement › Plan de classement | saisie + suggestions | un dossier |

## Cible : la maquette A

Un composant **`ExplorateurDossiers`** tiré de la Carte Rangement, et **réglé par écran** :

- **à gauche**, les emplacements en cartes (nom, adresse, total, barre de part, état) ;
- **à droite**, la descente dossier par dossier : fil d'Ariane cliquable, bandeau de totaux,
  tableau trié par poids (dossiers puis fichiers du niveau), **barre de part avec le pourcentage
  écrit à côté** (`Barre.tsx`), colonnes chiffrées ;
- **ce qui varie** : la source de données, les colonnes, le mode de sélection (aucune / multiple),
  l'action principale de la barre d'outils.

| Écran | Part mesurée en | Colonnes | Sélection | Action |
|---|---|---|---|---|
| Rangement › Carte | octets | Taille · Fichiers · Évolution | aucune | Scanner (inchangé) |
| GED › vue « Dossiers » (nouvelle) | **documents** | Documents · Sans texte · État | aucune | — |
| Sources | documents | Documents · Fréquence | multiple | Retirer de l'index |

## Décisions (étape 0) — ✅ prises le 28/11/2026

- **D1 — Forme** : maquette **A** (Thomas, « go A »). Arbre + tableau et colonnes façon macOS écartés.
- **D2 — Part en GED** : en **nombre de documents** (la GED le connaît sans scan disque ; les octets
  restent propres à Rangement, qui a son inventaire).
- **D3 — Périmètre** : A seulement. Les maquettes **B** (panneau étroit de Créer) et **C** (fenêtre
  « Choisir un dossier ») et le passage de Doublons sont **pour plus tard**, une fois A en prod.

## Étape 1 — Extraire `ExplorateurDossiers` de la Carte Rangement

Refactor **sans changement visible** : Rangement › Carte doit rester identique à l'œil.

- Nouveaux fichiers `frontend/src/components/explorateur/` : `ExplorateurDossiers.tsx` (assemblage),
  `CartesEmplacements.tsx`, `FilAriane.tsx`, `TableauDossiers.tsx` (colonnes passées en props :
  `{ cle, titre, alignement, rendu(ligne) }`), `types.ts` (`LigneDossier`, `Emplacement`, `Colonne`,
  `ModeSelection`). `Barre.tsx` déménage dans ce dossier (réexport depuis `rangement/` le temps de la migration).
- `CarteInventaire.tsx` ne garde que la récupération de données (`api/inventaire.ts`) et ses colonnes.
- **Tests** (vitest) : fil d'Ariane (remonter d'un niveau), tri par poids, case à moitié cochée en
  mode multiple, rendu des colonnes fournies. Les tests `__tests__/rangement/*` existants restent verts.
- **Fin** : Rangement › Carte inchangée à l'œil (capture avant/après), vitest + `tsc` verts.

## Étape 2 — API GED « dossier par dossier », agrégée en SQL

`GET /api/documents/tree` charge **tous les chemins** sous le préfixe en Python : à la racine de
NAS-MATO, c'est 283 522 lignes par clic. Inacceptable pour une vue pleine page.

- Nouveau `GET /api/documents/dossiers?chemin=` (routeur `documents.py`, logique dans
  `services/dossiers_ged.py`) : renvoie `{fil, totaux, dossiers[], fichiers[]}`. Chaque dossier :
  `nom, chemin, documents, sans_texte, en_cours, erreurs`. Agrégat **en SQL** (`GROUP BY` sur le
  segment suivant du chemin, `split_part`/`substring`), copies (`doublon_de`) exclues comme partout.
  Sans `chemin` : les **emplacements** (racines + libellés `_libelles_sources`).
- Index si le plan d'exécution le demande (`chemin text_pattern_ops` pour le `LIKE 'préfixe%'`),
  ajouté par `database.py` (migrations à chaud).
- `/documents/tree` reste en place (Créer s'en sert jusqu'à la maquette B).
- **Tests** pytest : racines, niveau intermédiaire, fichiers du niveau, chemins avec `_`/`%`,
  copies exclues, documents sans texte comptés. Passage par `/verify` (PostgreSQL réel).
- **Fin** : réponse < 500 ms sur la racine de NAS-MATO en prod (mesurée depuis le LXC).

## Étape 3 — GED › vue « Dossiers »

- Troisième vue dans `GEDPage.tsx`, à côté de la recherche et de « Tout afficher » : l'explorateur
  alimenté par l'étape 2, colonnes Documents · Sans texte · État (pastille + texte, jamais la couleur seule).
- Clic sur un fichier → la fiche document existante. Dossier courant mémorisé dans l'URL
  (`?vue=dossiers&chemin=…`) pour le retour arrière et le partage de lien.
- **Tests** vitest (bascule de vue, navigation, ouverture de fiche) ; vérification réelle par `/verify`,
  **et par la route HTTP** `http://192.168.42.83:3003` si un bouton Copier est ajouté (`copierTexte()`).
- **Fin** : depuis la GED, on descend de NAS-MATO jusqu'à un fichier et on ouvre sa fiche.

## Étape 4 — Sources : l'explorateur remplace `IndexedFolders`

- `SourcesManager.tsx` utilise `ExplorateurDossiers` en **sélection multiple**, action
  « Retirer de l'index » branchée sur la **même API de désindexation** qu'aujourd'hui (ne touche pas
  aux fichiers du NAS). Colonnes Documents · Fréquence (fréquence par dossier conservée).
- `IndexedFolders.tsx` n'est supprimé que si plus rien ne l'importe : `IndexedDocsTree` et
  `IndexedSourcesSummary` l'importent aujourd'hui → garder ce qu'ils utilisent ou le déplacer.
- **Tests** : sélection multiple, confirmation avant retrait, appel API identique à l'existant.
- **Fin** : désindexer un dossier depuis Sources marche comme avant, avec le nouveau rendu.

## Étape 5 — Recette, aide, livraison

- Aide intégrée (GED et Sources) mise à jour ; ROADMAP cochée ; CHANGELOG.
- Livraison par `/livrer` puis `scripts/deployer.ps1` ; **verdict** `verifier-deploiement.ps1`.
- **Fin** : la prod sert la version, et la vue « Dossiers » répond sur NAS-MATO.

## Pour plus tard

- **Maquette B** — Créer › Parcourir en descente par dossier, pied « Voir la sélection ».
- **Maquette C** — fenêtre « Choisir un dossier » (remplace `SmbFolderPicker`, `FolderSelector`,
  `ChoixDossier`).
- **Doublons › Copies sur disque** dans l'explorateur (part en octets en double).
