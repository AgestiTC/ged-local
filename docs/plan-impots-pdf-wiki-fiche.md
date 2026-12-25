# Plan — Impôts : récapitulatif en PDF · Wiki : publier depuis la fiche d'un document

> **État :** terminé (v1.404.0, 25/12/2026) — accord de Thomas le 25/12/2026 (« GO »), codé d'un bloc sur sa demande.
> ⚠️ Constat en codant : l'export PDF/DOCX et le bandeau de saison existaient déjà (commit 98cf7dee) ; les étapes 1 et
> 2 se réduisent au rappel dans la cloche. Le contenu publié depuis une fiche n'est pas modifiable dans la fenêtre
> (hypothèse 2 réduite) : le texte extrait part tel quel, on le retouche ensuite dans BookStack. Deux options restées ouvertes dans
> [plan-aide-declaration-impots.md](plan-aide-declaration-impots.md) (lot 4) et
> [plan-bookstack-socle.md](plan-bookstack-socle.md) (lot 2). Format prêt pour `/orchestrate`.

## Ce qui existe déjà (relevé du 25/12/2026)

- **Impôts** : `GET /api/fiscalite/recapitulatif` (`routers/fiscalite.py`, `services/fiscalite/recapitulatif.py`)
  rend le récapitulatif de l'année ; l'écran est `components/admin/AideDeclaration.tsx`.
- **PDF** : `services/export.py` sait produire un PDF depuis du Markdown (weasyprint, présent dans l'image
  Docker, **absent du poste Windows** : un test qui l'importe pour de vrai échoue en local).
- **Wiki** : `POST /api/bookstack/publish` et `GET /api/bookstack/targets` (`routers/bookstack.py`), fenêtre
  `components/common/PublishBookStackModal.tsx`, utilisée par les rapports et la page Wiki.
- **Fiche document** : `components/ged/FicheDocument.tsx`.

## Hypothèses prises (à corriger si Thomas le demande)

1. Le PDF reprend **exactement** ce que l'écran montre pour l'année choisie (cases, montants, règle appliquée,
   pièces rassemblées). Aucune IA, aucune sortie réseau.
2. Depuis une fiche, ce qui est publié est le **texte extrait** du document (modifiable dans la fenêtre avant
   l'envoi), avec le nom du document comme titre proposé.
3. L'alerte de doublon **avertit, elle n'interdit pas** : « Une page porte déjà ce titre » avec son lien, puis
   « Publier quand même » ou changer le titre.
4. Le **rappel annuel** est une notification de la cloche (pas un mail), une fois par an au printemps, coupable
   dans Paramètres › Alertes.

## Étapes

## Étape 1 — Impôts : le récapitulatif en PDF (backend) — ✅ déjà livré (commit 98cf7dee)

`GET /api/fiscalite/recapitulatif.pdf?annee=AAAA` : met en page le récapitulatif existant (même source que
l'écran, pas de second calcul) et rend un PDF nommé `declaration-AAAA.pdf`. Mêmes droits que la route JSON.

- Recette : le PDF porte l'année, chaque case avec son montant et la règle appliquée, la liste des pièces ;
  une année sans donnée rend un PDF qui le dit (pas une erreur 500) ; le test tourne **sans weasyprint**
  (rendu HTML testé, conversion remplacée).
- Hors périmètre : le lot 3 (contributeur emploi à domicile), toute IA.

## Étape 2 — Impôts : bouton « Exporter en PDF » et rappel annuel — ✅ bouton déjà là ; rappel en v1.404.0

Bouton dans `AideDeclaration.tsx` pour l'année affichée (téléchargement, état d'attente, erreur en clair).
Rappel : une notification par an et par adulte, au printemps, « La déclaration AAAA approche : votre
récapitulatif est prêt », avec le lien vers l'écran ; état gardé en base (deux processus, jamais deux rappels).

- Recette : le bouton télécharge le PDF de l'année affichée ; le rappel n'est émis qu'une fois par an et par
  personne (test) ; il se coupe dans Paramètres › Alertes.
- Hors périmètre : envoi par mail.

## Étape 3 — Wiki : savoir si un titre existe déjà (backend) — ✅ v1.404.0

`GET /api/bookstack/titre-existe?titre=…` : cherche dans BookStack une page de **titre identique** (casse et
espaces ignorés) et rend `{existe, pages: [{id, titre, livre, url}]}`. BookStack injoignable : la réponse le
dit, elle ne bloque pas la publication.

- Recette : titre identique trouvé, titre voisin non signalé, BookStack non configuré ou injoignable rendus
  sans erreur 500 (tests avec httpx simulé) ; la route compte dans `test_nombre_de_routes_fige`.
- Hors périmètre : la table `publications` et la republication (autre case du backlog).

## Étape 4 — Wiki : « Publier sur le wiki » depuis la fiche d'un document — ✅ v1.404.0

Bouton dans `FicheDocument.tsx`, visible pour qui a déjà le droit de publier, qui ouvre
`PublishBookStackModal` pré-rempli (titre = nom du document, contenu = texte extrait). La fenêtre interroge
l'étape 3 quand le titre change et affiche l'alerte avec le lien de la page existante ; « Publier quand même »
reste possible. L'alerte vaut aussi pour les rapports et la page Wiki, qui partagent la fenêtre.

- Recette : le bouton n'apparaît pas pour un document sans texte ni pour qui n'a pas le droit ; l'alerte
  s'affiche sur un titre existant et disparaît quand il change ; types et tests frontend verts.
- Hors périmètre : mise en forme selon le gabarit « Modèle de tuto ».

## Étape 5 — Recette, aide, livraison — ✅ v1.404.0 (aide : [aide/publier-un-document-au-wiki.md](aide/publier-un-document-au-wiki.md))

CHANGELOG, ROADMAP, cases cochées dans les deux plans d'origine, paragraphe d'aide (page wiki des impôts et
page du wiki « publier »), puis `/verify` et `/livrer`.

- Recette : suites backend et frontend vertes, `tsc` sans erreur, étapes applicatives listées.
