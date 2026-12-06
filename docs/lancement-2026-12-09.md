> **État :** à lancer le mercredi 09/12/2026, au signal de Thomas (demande du 06/12/2026).

# Plan-Orchestrate : 3 plans, 16 étapes

**Les trois plans existent déjà**, donc rien à réécrire :

| | Plan | Étapes | Gain |
|---|---|---|---|
| A | `docs/plan-livres-audio.md` | 6 | 23 112 pistes rangées par auteur et titre |
| B | `docs/plan-renommage-noms-parlants.md` | 5 | `Zootopie.2016.MULTI…iso` → `Zootopie (2016).iso` |
| C | `docs/plan-ged-dossiers.md` | 5 (3 lots, les lots 1 et 2 coupés en deux) | tes podcasts sortent dans la recherche |

**Ordre conseillé : A, B, C**, avec une livraison après chaque plan (après chaque lot pour C).

- **Commande :** `/orchestrate` du projet, car `/ecc:orchestrate` n'existe pas dans ta version.
- **Où les lancer :** dans `c:\tmp\ged-musique`, car le plan A n'est que là et ton dossier GED-LOCAL est trop ancien.
- **Langage :** Python pour le serveur, TypeScript pour les écrans.

## Vue d'ensemble

| # | Étape | Type | Chaîne d'agents (préfixe `ecc:`) |
|---|---|---|---|
| A1 | Reconnaître un livre d'après son chemin | impl | tdd-guide, python-reviewer |
| A2 | Enregistrer et accepter les propositions | impl, db, security | tdd-guide, database-reviewer, python-reviewer, security-reviewer |
| A3 | IA locale pour les cas douteux | impl, security | tdd-guide, python-reviewer, security-reviewer |
| A4 | Numéroter les pistes | impl | tdd-guide, python-reviewer |
| A5 | Écran « Livres audio » | impl | tdd-guide, typescript-reviewer |
| A6 | Vérifier et documenter | test, docs | tdd-guide, e2e-runner, doc-updater |
| B1 | Une seule liste d'étiquettes | refactor, impl | tdd-guide, refactor-cleaner, python-reviewer |
| B2 | Proposer les renommages | impl | tdd-guide, python-reviewer |
| B3 | Titre officiel par Plex | impl, security | tdd-guide, python-reviewer, security-reviewer |
| B4 | Écran des renommages | impl | tdd-guide, typescript-reviewer |
| B5 | Documenter | docs | doc-updater |
| C1a | Ressources trouvables, serveur | impl, db | tdd-guide, database-reviewer, python-reviewer |
| C1b | Ressources trouvables, écran | impl | tdd-guide, typescript-reviewer |
| C2a | Épisodes, serveur | impl, db, security | tdd-guide, database-reviewer, python-reviewer, security-reviewer |
| C2b | Épisodes, écran | impl | tdd-guide, typescript-reviewer |
| C3 | Suggestions | impl | tdd-guide, python-reviewer, typescript-reviewer |

Les chaînes qui écrivent du code finissent par une relecture. La sécurité relit ce qui touche aux droits, au jeton Plex, au réseau ou à l'IA.

## A. Livres audio

```bash
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer" "[Plan: docs/plan-livres-audio.md#step-1] Créer backend/services/rangement/livres.py, fonctions pures (modèle musique.py) : un chemin donne auteur, cycle, numéro, titre, CD ; nettoyer étiquettes, auteur répété, dossiers MP3 et doublés. Acceptance: CD1, Disc 16 et 1 regroupés sous leur livre ; « 14 - Lumière morte » donne numéro et titre ; deux exemplaires différents ne se mélangent pas. Out of scope: aucune lecture ni écriture en base, aucun réseau."
/orchestrate custom "ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-livres-audio.md#step-2] Créer livres_plan.py (modèle musique_plan.py) : table plan_albums avec type livre, copies de musique.copies, acceptation vers PlanProposition validée, tâche plan_livres (io), routes /api/inventaire/plan/livres. Acceptance: musique et livres ne s'effacent pas l'un l'autre ; plan.calculer garde les livres acceptés ; routes refusées à un non-administrateur. Out of scope: déplacer un fichier en dehors d'un lot."
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-livres-audio.md#step-3] Tâche plan_livres_ia (gpu, la nuit) et consigne rangement.livres dans prompts.py : corriger l'orthographe des auteurs et lire les titres douteux avec l'IA locale. Acceptance: numéro inconnu, confiance trop basse ou nom de dossier interdit rejeté ; les noms lus sont encadrés comme des données, jamais des consignes ; une IA indisponible n'efface aucune proposition."
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer" "[Plan: docs/plan-livres-audio.md#step-4] Pour les livres rangés seulement, proposer 001.mp3, 002.mp3… par CD via PlanProposition.nouveau_nom (modèle musique_plex.proposer_titres). Acceptance: tri naturel, 2 avant 10 ; ordre ambigu ou nom déjà pris = aucune proposition pour ce dossier ; un livre non rangé n'est jamais numéroté. Out of scope: modifier les étiquettes des fichiers."
/orchestrate custom "ecc:tdd-guide,ecc:typescript-reviewer" "[Plan: docs/plan-livres-audio.md#step-5] Encart « Livres audio » dans Rangement › Plan de classement, à côté de Musique, en réutilisant MusiqueAlbums.tsx : auteurs dépliables, chercher, accepter, corriger (auteur, cycle, numéro, titre), ignorer, reprendre. Acceptance: visible même sans plan de classement du partage ; la correction est renvoyée au serveur et affichée ; vitest et tsc verts."
/orchestrate custom "ecc:tdd-guide,ecc:e2e-runner,ecc:doc-updater" "[Plan: docs/plan-livres-audio.md#step-6] Vérifier sur une pile jetable (/verify, préfixe propre) avec des données fictives : chercher, accepter, ranger, annuler un lot, numéroter ; puis mettre à jour docs/aide/rangement.md, CHANGELOG et ROADMAP. Acceptance: parcours complet sans erreur ; annuler un lot remet chaque fichier à sa place ; essai à blanc sur les chemins réels sans aucune écriture."
```

## B. Noms parlants

```bash
/orchestrate custom "ecc:tdd-guide,ecc:refactor-cleaner,ecc:python-reviewer" "[Plan: docs/plan-renommage-noms-parlants.md#step-1] Fonction pure titre_parlant(nom) qui rend (titre, année ou None), dans un module partagé ; une seule liste d'étiquettes remplace series._MARQUEURS et nommage._ETIQUETTES, enrichie (fullbluray, dts-hd, truehd, atmos, custom…). Acceptance: Zootopie.2016.MULTI… donne Zootopie et 2016 ; 22.11.63 et 1917 restent intacts ; un nom déjà propre ne change pas."
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer" "[Plan: docs/plan-renommage-noms-parlants.md#step-2] Dans plan.py, pour films, dessins animés et spectacles, proposer nouveau_nom = Titre (Année).ext, même si l'élément est déjà rangé, et renommer aussi le dossier du film (modèle : dossier de série). Acceptance: décision humaine gardée ; dossier contenant plusieurs œuvres jamais renommé ; titre vide ou année douteuse = aucune proposition. Out of scope: renommer sans validation ; convertir les .iso."
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-renommage-noms-parlants.md#step-3] Prendre le titre et l'année de Plex (réseau local, plex.py) en priorité pour les renommages, sinon le nettoyage de l'étape 1. Acceptance: avec un Plex simulé, accents et majuscules viennent de Plex ; Plex indisponible = repli sans erreur ; le jeton n'apparaît dans aucun journal ni trace. Out of scope: interroger une base en ligne (TMDB…)."
/orchestrate custom "ecc:tdd-guide,ecc:typescript-reviewer" "[Plan: docs/plan-renommage-noms-parlants.md#step-4] Dans Rangement › Plan : afficher « Renommer en Zootopie (2016).iso » sur la ligne, ajouter un filtre « Renommages » et une validation en bloc par rubrique, comme pour les séries. Acceptance: ligne grisée avec la raison quand aucun nom sûr n'existe ; la validation en bloc ne touche que la rubrique choisie ; vitest et tsc verts."
/orchestrate custom "ecc:doc-updater" "[Plan: docs/plan-renommage-noms-parlants.md#step-5] Documenter les noms parlants des films, dessins animés et spectacles : CHANGELOG, ROADMAP et page d'aide docs/aide/rangement.md, section renommages, en français simple. Acceptance: l'aide explique comment voir, valider et annuler un renommage ; la ligne de la ROADMAP est cochée ; l'état en tête du plan est à jour."
```

## C. Dossiers et podcasts dans la GED

```bash
/orchestrate custom "ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer" "[Plan: docs/plan-ged-dossiers.md#step-1] Lot 1, serveur : embeddings.ressource_id (migration à chaud dans database.py, une seule référence renseignée), ged_service.indexer_ressource, ressources dans la recherche plein texte et sémantique avec type_resultat. Acceptance: chercher « matrescence » rend la ressource ; les résultats de documents ne changent pas ; tests verts sur SQLite et PostgreSQL. Out of scope: transformer les ressources en documents."
/orchestrate custom "ecc:tdd-guide,ecc:typescript-reviewer" "[Plan: docs/plan-ged-dossiers.md#step-1] Lot 1, écran, une fois le serveur fait : carte de résultat distincte pour une ressource (icône du type, dossier d'origine, lien) et bouton « Indexer ce dossier » sur la page d'un dossier. Acceptance: cliquer sur la carte ouvre le bon dossier ; le bouton montre l'avancement et le résultat ; vitest et tsc verts, aucune sortie Internet."
/orchestrate custom "ecc:tdd-guide,ecc:database-reviewer,ecc:python-reviewer,ecc:security-reviewer" "[Plan: docs/plan-ged-dossiers.md#step-2] Lot 2, serveur : table episodes_podcast, embeddings.episode_id, POST /dossiers/ressources/{id}/episodes qui enregistre ce qu'il lit, tâche durable d'indexation des titres. Acceptance: relire un flux ne crée aucun doublon (ressource_id, guid) ; la tâche respecte la Pause IA et s'arrête proprement ; une URL de flux interne est refusée. Out of scope: relecture automatique des flux ; descriptions complètes."
/orchestrate custom "ecc:tdd-guide,ecc:typescript-reviewer" "[Plan: docs/plan-ged-dossiers.md#step-2] Lot 2, écran : bouton « Lire les flux et indexer les épisodes » confirmé par netConfirm (va contacter N éditeurs, seules les URL sortent), et résultat « épisode » avec émission, date, durée et bouton Diffuser. Acceptance: aucun appel réseau avant confirmation ; un podcast sans flux est signalé ; Diffuser ouvre le choix d'enceinte existant."
/orchestrate custom "ecc:tdd-guide,ecc:python-reviewer,ecc:typescript-reviewer" "[Plan: docs/plan-ged-dossiers.md#step-3] Lot 3 : sur la fiche d'un document, proposer les ressources des dossiers qui parlent du même sujet ; sur un jalon du planning, proposer les épisodes utiles, par recherche sémantique locale. Acceptance: rien d'affiché sous le seuil de pertinence ; aucune lecture ni diffusion sans clic ; la fiche reste utilisable si l'IA est indisponible."
```

Le lot 2 du plan C ne montrera des épisodes que pour les podcasts dont l'adresse de flux est remplie. La ROADMAP en signale encore **8 à renseigner** dans « Devenir parent ».
