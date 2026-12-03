# Plan — « Doc des applis » : un seul lieu de lecture, BookStack

> **Statut (03/12/2026) : étapes 1 et 2 faites (v1.281.0), étape 3 faite selon la recommandation validée par
> Thomas (v1.282.0), étape 4 SUSPENDUE (Composeur plus utilisé), voir son encadré.**
> Décisions D1 à D4 prises le 27/11 (question de Thomas le 27/11/2026 :
> « pourquoi une section Doc des applis alors que nous avons BookStack ? »).
> Format pensé pour `/ecc:plan-orchestrate docs/plan-doc-applis-vers-bookstack.md` : une étape = un
> objectif, des fichiers, des tests, un critère de fin.

## Pourquoi cette page existe (relevé du 27/11/2026)

Deux décisions ont été prises **le même jour, le 16/11/2026**. La seconde a rendu la première en
partie caduque, et personne n'est revenu sur la première :

1. **Le matin, « on arrête de multiplier les interconnexions »** (`docs/plan-reception-doc-applications.md`,
   v1.191.0). Le jeton BookStack d'un projet avait fuité (révoqué le 25/08). Le Composeur Yealink a donc
   **cessé de publier vers BookStack** : il dépose un `.md` sur NAS-MATO
   (`[GED]\Docs-applications\<appli>\`), et la Matothèque l'indexe dans la GED, avec un classement fixe et
   des versions. La page **« Doc des applis »** sert à voir ces dépôts : version, date, alerte à 90 jours.
2. **L'après-midi, « toute la doc des applis passe par la Matothèque pour aller dans BookStack »**
   (`backend/services/docs_cockpit.py`, v1.192.0). Le cockpit dépose un `manifeste.json` au **même
   endroit**, et la Matothèque le **publie dans BookStack** par la passerelle. L'appli n'a aucun secret.

Résultat : **deux canaux pour le même besoin**. Le canal 2, qui mène à BookStack, règle le problème
qui justifiait la page (un jeton par appli). Le Composeur Yealink est resté sur le canal 1 : son guide
(v1.5.22) n'est lisible **que** dans la Matothèque, pas dans le wiki.

## Décisions (étape 0) — ✅ TRANCHÉES le 27/11/2026

> **Thomas valide les quatre recommandations** : **D1 = A** (BookStack seul pour lire),
> **D2 = b** (le dépôt `.md` est gardé, publié par la Matothèque), **D3 = supervision** sous Wiki,
> **D4 = non à terme** (la GED garde ces docs jusqu'à la réindexation automatique du wiki).

| # | Question | Options | Recommandation |
|---|---|---|---|
| D1 | Où lit-on la doc d'une appli ? | **A** BookStack seul · **B** Matothèque seule · **C** les deux (état actuel) | **A** : un seul lieu de lecture. BookStack est fait pour ça (arborescence, recherche, droits par rôle). |
| D2 | Que devient le dépôt `.md` simple (canal 1) ? | **a** le supprimer : les applis écrivent un `manifeste.json` · **b** le garder : la Matothèque le **publie** dans BookStack comme un manifeste d'une page | **b** : déposer un `.md` reste le contrat le plus simple pour une petite appli. La Matothèque fabrique le manifeste implicite (livre = `<appli>`, page = `titre` de l'en-tête). |
| D3 | Que devient la page « Doc des applis » ? | la supprimer · la transformer en **supervision des dépôts** · la garder | **Supervision**, rangée sous le menu **Wiki** (ou Paramètres › Intégrations). Par appli : dernier dépôt, publié ou en erreur, version, lien vers la page BookStack, alerte à 90 jours. On n'y **lit** plus la doc. |
| D4 | Indexer aussi ces docs dans la GED ? | oui · non | **Non, à terme.** Le wiki BookStack va entrer dans les questions (ROADMAP du 27/11, réindexation à prévoir). Avec les deux index, chaque passage remonterait deux fois dans le RAG. On garde la GED tant que le wiki n'est pas réindexé. |

## Ce qui existe déjà et qu'on réutilise

- **Passerelle wiki** : `publication_service.publier_manifeste` (livres autorisés par projet, jetons hachés).
- **Relevé du NAS** : `docs_cockpit.py`, toutes les 15 min. Il écrit `resultat.json` ou `erreur.json` et
  retire le manifeste traité. Même Source SMB `svc-ged`, même dossier.
- **Front-matter Markdown** (`appli`, `version`, `titre`) : déjà lu à l'extraction (v1.191.0, étape 3).
- **Page actuelle** `DocApplicationsPage.tsx` + `GET /api/doc-applications` : base de l'écran de supervision.

## Étapes

### Étape 0 — Cadrage (D1 à D4)
✅ Fait le 27/11/2026 : les recommandations sont retenues telles quelles.

### Étape 1 — Publier un `.md` déposé dans BookStack (D2 b)
- Dans le relevé `docs_cockpit`, un `<appli>/*.md` **sans** `manifeste.json` devient le manifeste
  implicite d'une page. Le livre est celui que la passerelle déclare pour `<appli>`. Si l'appli n'est
  pas déclarée, refus propre avec `erreur.json`, comme aujourd'hui.
- Le `.md` n'est **pas** retiré, puisque le Composeur redépose au même nom : on publie seulement si
  l'empreinte a changé.
- Tests : `.md` nouveau → page créée ; même empreinte → rien ; empreinte changée → page mise à jour ;
  appli non déclarée → `erreur.json`.
- **Fin** : le guide du Composeur apparaît dans BookStack, sans rien changer au dépôt du Composeur.

> ✅ **Fait le 03/12/2026 (v1.281.0)** : `docs_cockpit.manifeste_implicite` + `traiter_depot_md` (clés
> `depot:<fichier>`, livre = 1ᵉʳ livre autorisé, titre de l'en-tête ; `erreur.json` réécrit seulement si le
> motif change). Relevé en prod le 03/12 (lecture seule) : seul `composeur-yealink/` contient un `.md`, le
> dossier du cockpit n'en a pas (pas de doublon possible). ⚠️ `composeur-yealink` **n'est pas déclaré**
> dans la passerelle (prod : foulée, gestion-projet-appli, sapyn) : son guide reste « en attente » tant
> que Thomas ne le déclare pas (Paramètres › Passerelle, livre au choix — l'ancien livre 186 est archivé).

### Étape 2 — Écran de supervision (D3)
- `GET /api/doc-applications` enrichi : état de publication (publié, en attente, ou erreur avec son
  motif), lien BookStack, date de publication.
- La page quitte le menu principal pour **Wiki › Réception des docs**. Le lien « ouvrir » mène à
  BookStack, et l'historique des versions reste accessible.
- Tests vitest de la page : états, lien, alerte à 90 jours.
- **Fin** : plus d'entrée « Doc des applis » dans la barre latérale, et chaque dépôt est visible avec son état.

> ✅ **Fait le 03/12/2026 (v1.281.0)** : table `depots_docs_etat` (écrite par le relevé seulement si l'état
> change) ; `GET /api/doc-applications` ajoute `publication` (par appli) et `bookstack_url` / `publie_le`
> (par `.md`) ; page renommée « Réception des docs », sous Wiki (dans le menu principal seulement si
> BookStack n'est pas configuré) ; « lire dans le wiki » pour un `.md` publié, « ouvrir » (GED) pour un PDF.

### Étape 3 — GED : arrêter le double index (D4, après la réindexation du wiki)
- Prérequis : le wiki BookStack est réindexé automatiquement dans les questions.
- Désactiver la règle de classement « Docs des applications » et la synchro GED de ce dossier.
  Les fiches existantes sont marquées archivées, pas supprimées.
- **Fin** : une question sur le Composeur cite BookStack, une seule fois.

> ⏸️ **SUSPENDUE le 03/12/2026 — telle qu'écrite, elle casserait trois choses** (relu avant de coder) :
> 1. la **Source SMB** de ce dossier est AUSSI celle du relevé `docs_cockpit` (`trouver_source`) : la
>    désactiver arrête la publication vers BookStack — étape 1 comprise ;
> 2. l'écran de **supervision** (étape 2 : versions, historique, dernier dépôt, alerte à 90 j) lit les
>    fiches GED de ce dossier ;
> 3. les **PDF** déposés n'ont pas de page de wiki : ils disparaîtraient de partout.
>
> **Recommandation — ✅ validée par Thomas le 03/12/2026, faite en v1.282.0** (elle modifie D4) : **garder** l'indexation GED, mais
> **exclure des questions IA** (RAG) les seuls `.md` publiés dans le wiki (clé `depot:` présente dans
> `publications`). Même but — « cite BookStack une seule fois » —, sans rien casser ; les PDF restent
> interrogeables.
>
> ✅ **Fait (v1.282.0)** : `routers/doc_applications.ids_publies_dans_wiki` (fiches GED des `.md` dont la
> page existe, requêtes bornées à la zone de dépôt) ; `recherche_hybride(..., exclure=)` ; utilisé par le
> mode Question (`qa_service.recuperer`) et par « Discuter avec l'IA » (`search(sans_docs_wiki=True)`,
> paramètre interne). La recherche affichée dans la GED et l'assistant de rapport ne changent pas.

### Étape 4 — Convention et recette
- Mettre à jour `docs/reception-doc-applications.md` : un seul contrat, « déposer = publié dans BookStack ».
- Recette par la route HTTP (`http://192.168.42.83:3003`) et par HTTPS ; aide utilisateur ; livraison (`/livrer`).
- Prévenir la session du Composeur : rien ne change de son côté. Le livre BookStack 186, archivé à la
  main le 16/11, peut être supprimé : il fera doublon avec le nouveau.

> ⏸️ **SUSPENDU le 03/12/2026 (Thomas) : le Composeur Yealink n'est plus utilisé pour le moment.**
> Vérifié en prod le 03/12 à 21:37 : `composeur-yealink` n'est PAS dans la passerelle (sapyn, foulée,
> gestion-projet-appli seulement) → rien n'est publié, la supervision affiche « en attente : non déclarée »
> (sans gêne : `erreur.json` écrit une fois, pas toutes les 15 min). On ne déclare rien, on ne supprime pas
> le livre 186. À la reprise du Composeur : le déclarer (ci-dessous), et la recette se fait d'elle-même.
> Le mécanisme (étapes 1-3) reste en place pour toute autre appli qui déposerait un `.md`.
>
> ⏳ **03/12/2026, nuit** : la déclaration du Composeur dans la passerelle depuis un script en prod a été
> REFUSÉE par le garde-fou de la session (écriture de configuration en prod) — à faire dans l'écran.
> Recommandation : *Paramètres › Passerelle de publication* → projet **`composeur-yealink`**, livre
> **« Composeur Yealink »** (un livre NEUF : l'ancien 186 « Composeur Yealink T54W » a deux chapitres, dont un
> « Guide administrateur » peut-être absent du `.md` actuel → comparer avant de le supprimer). Le relevé
> suivant (≤ 15 min) publie le guide ; « Réception des docs » passe à « publiée dans le wiki ».
>
> ⏳ **En partie (03/12/2026)** : convention à jour (`reception-doc-applications.md` § 5 bis). Restent, à
> Thomas : déclarer `composeur-yealink` dans la passerelle (sans quoi rien n'est publié) ; puis la recette
> en prod (le guide apparaît dans le wiki, « publiée » dans la supervision) ; supprimer ou non le livre 186
> (suppression dans le wiki : pas faite à sa place).

## Hors champ

- Toute API ou tout jeton côté application : la règle du 16/11 tient.
- Écrire dans BookStack depuis la page de supervision : les corrections passent par les propositions existantes.
