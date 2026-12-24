# Plan — Rangement : ranger les livres audio par auteur et titre
> **État :** terminé — décisions D1 à D5 validées par Thomas le 09/12/2026, livré en v1.311.0. Suite de [plan-rangement-musique.md](plan-rangement-musique.md) (v1.309.0 et v1.310.0).

## Constat (06/12/2026, lecture seule)

`music/Livres Audio` : 23 112 pistes, environ 260 Go, 758 dossiers de pistes, 123 dossiers de premier niveau.

- Plex ne reconnaît que 14 % des pistes (84 % pour la musique) ; il recopie les étiquettes pour le reste.
- Les étiquettes trompent : l'« artiste » est souvent le lecteur ou l'éditeur (« Livraphone », « Jean-Marc Galéra »).
- Les dossiers sont la meilleure source : le premier niveau est presque toujours l'auteur, parfois mal orthographié.
- Environ 3 680 fichiers sont identiques à un autre. 49 archives ZIP/RAR (24 Go).

## Cible

    Livres Audio/Henning Mankell/Le Chinois/CD 2/001.mp3
    Livres Audio/Michael Connelly/Harry Bosch/14 - Lumière morte/CD 7/001.mp3

## Décisions proposées

| # | Sujet | Choix |
|---|---|---|
| D1 | Auteur | le dossier de premier niveau, orthographe corrigée ; jamais l'artiste de l'étiquette seul |
| D2 | Titre | le nom du dossier nettoyé ; l'IA locale, la nuit, pour les cas douteux |
| D3 | Pistes | numérotées dans l'ordre d'écoute, sans deviner les titres de chapitres |
| D4 | Copies identiques | dans `_Copies musique`, jamais effacées |
| D5 | Recueils (`Radio`, `Conferences`, `les Maîtres du Mystère`) et archives ZIP/RAR | laissés en place |

Règles de toujours : des propositions seulement, rangées par lots annulables par Thomas ; noms et étiquettes déjà en base, aucun fichier relu ; 100 % local ; tests sur données fictives.

## Étape 1 — Reconnaître un livre d'après son chemin

Nouveau `backend/services/rangement/livres.py`, fonctions pures (modèle : `musique.py`). Un chemin donne auteur, cycle, numéro, titre, CD. Nettoyer « [FR.MP3.128] », « Livre Audio - », le nom de l'auteur répété, les dossiers « MP3 » et les dossiers doublés (« X/X »). Regrouper les CD (`CD1`, `Disc 16`, `1`) sous leur livre. Deux exemplaires différents d'un livre ne se mélangent pas.
Hors périmètre : aucune lecture ni écriture en base, aucun réseau.

## Étape 2 — Enregistrer les propositions et les accepter

Nouveau `livres_plan.py` (modèle : `musique_plan.py`). Réutiliser la table `plan_albums` avec `type = "livre"`, les copies de `musique.copies`, et l'acceptation vers `PlanProposition` validée. Tâche `plan_livres` (classe `io`), routes sous `/api/inventaire/plan/livres`, administrateur seulement. Le calcul de la musique et celui des livres ne s'effacent pas l'un l'autre ; `plan.calculer` garde les livres acceptés.
Hors périmètre : déplacer un fichier en dehors d'un lot.

## Étape 3 — L'IA locale pour les cas douteux

Tâche `plan_livres_ia` (classe `gpu`, la nuit), consigne `rangement.livres` dans `prompts.py`. Elle corrige l'orthographe des auteurs et lit les titres douteux ; la réponse est vérifiée (numéro connu, confiance, nom de dossier permis). Les noms lus sont des données, jamais des consignes. Une IA indisponible n'efface rien.

## Étape 4 — Numéroter les pistes dans l'ordre d'écoute

Pour les livres rangés seulement : proposer `001.mp3`, `002.mp3`… par CD (`PlanProposition.nouveau_nom`, modèle : `musique_plex.proposer_titres`). Tri naturel des noms (« 2 » avant « 10 »). Ordre ambigu ou nom déjà pris : aucune proposition pour ce dossier.
Hors périmètre : modifier les étiquettes des fichiers.

## Étape 5 — L'écran « Livres audio »

Encart dans Rangement › Plan de classement, à côté de « Musique » : auteurs dépliables, chercher, accepter, corriger (auteur, cycle, numéro, titre), ignorer, reprendre. Réutiliser `MusiqueAlbums.tsx` autant que possible. Visible même sans plan de classement du partage.

## Étape 6 — Vérifier de bout en bout et documenter

Pile jetable (`/verify`, préfixe propre) : chercher, accepter, ranger, annuler un lot, numéroter, sur données fictives. Essai à blanc sur les chemins réels, sans rien écrire. Aide `docs/aide/rangement.md`, CHANGELOG, ROADMAP.
