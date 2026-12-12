# Plan — Accès par dossier et par catégorie (rang 4, « Partage & permissions »)

> **État :** plan écrit le 12/12/2026, décisions D1 à D7 prises par Thomas le même jour.
> ROADMAP : item « Partage & permissions » (reste : accès par dossier ou catégorie, liens de partage internes).

## Pourquoi

Aujourd'hui, Matothèque n'a qu'un compte (`tclement`, administrateur), et un compte « utilisateur »
verrait **toute** la GED : la recherche, les documents, les réponses de l'IA, les Dossiers, les exports…
Marie-Laure et les enfants doivent pouvoir se connecter et ne voir **que ce qui leur est ouvert**.

## Décisions — ✅ prises le 12/12/2026

| # | Question | Décision |
|---|---|---|
| D1 | Pour qui | **Marie-Laure** (rôle utilisateur) et **les enfants** |
| D2 | Règle par défaut d'un non-administrateur | **Rien, sauf ce qui est ouvert** (liste blanche : un oubli cache, il n'expose pas) |
| D3 | Sur quoi on ouvre | **Dossiers** (partage ou sous-dossier du NAS) **et catégories IA** |
| D4 | Comment le faire respecter | **Dans la base** : sécurité au niveau des lignes de PostgreSQL (RLS) |
| D5 | Les enfants | **Un rôle « enfant »**, lu d'un groupe DSM : GED, recherche, Créer, wiki ; modules du foyer fermés |
| D6 | À qui on ouvre | **À chaque personne** (Paramètres), pas aux groupes du SSO |
| D7 | Combinaison | Un document est visible si **son dossier OU sa catégorie** est ouvert |

## Ce que la base fait respecter

```
documents, metadonnees_ia, embeddings, versions, faits_documents, document_links
        ▲  politique RLS « visible par la personne de la requête »
        │
requête d'un administrateur, tâche de fond, script ─→ rôle actuel (docflow) : TOUT, inchangé
requête d'un utilisateur ou d'un enfant ────────────→ SET LOCAL ROLE matotheque_lecteur
                                                      + matotheque.utilisateur = <son id>
```

- Le compte de l'application est **superutilisateur** (image Postgres) : un superutilisateur ignore
  toute politique RLS. D'où le **rôle restreint** `matotheque_lecteur` (sans connexion, sans
  `BYPASSRLS`), endossé pour la durée de chaque transaction d'une requête non administrateur.
  Les administrateurs, le worker et les automates ne changent pas de chemin : zéro risque de
  régression pour eux.
- La visibilité est calculée par UNE fonction SQL `matotheque_doc_visible(document_id)`
  (`SECURITY DEFINER`, propriétaire = le compte de l'appli, donc elle lit les ouvertures et les
  catégories sans boucler sur les politiques) : chemin du document sous un dossier ouvert, ou
  catégorie IA ouverte, ou document ouvert un par un (liens de partage internes, étape 6).
- Une route oubliée, aujourd'hui ou demain, **ne peut pas** montrer un document fermé : la base ne
  le rend pas. C'est la raison de D4.

## Étapes

### Étape 1 — Rôle « enfant »
- Réglage `oidc_groupe_enfant` (Paramètres › Authentification), lu comme `oidc_groupe_admin` ;
  `role_depuis_groupes` rend `enfant` pour un membre de ce groupe (admin l'emporte).
- `acces.REGLES` : `enfant` a les droits `utilisateur`, **sauf** une liste fermée explicite —
  impôts, emploi à domicile, maison, congés, mails, agenda, contacts, tâches, rappels, CalDAV.
- Menu : les entrées fermées disparaissent pour un enfant.
- **Tests** : rôle lu du groupe, chaque module fermé répond 403, la GED reste ouverte.

### Étape 2 — Ouvertures par personne (dossiers, catégories)
- Table `acces_ouvertures` (personne, type `dossier | categorie | document`, valeur, qui l'a ouverte,
  quand) ; créée au démarrage par `database.py`.
- API admin sous `/api/auth/utilisateurs/{id}/acces` : lister, ouvrir, fermer, **aperçu** (nombre de
  documents visibles, par dossier).
- Écran : Paramètres › Authentification › personne › « Ce qu'elle voit » — dossiers choisis dans
  l'explorateur (maquette A), catégories dans la liste des catégories, aperçu chiffré.
- Sans effet sur la sécurité tant que l'étape 3 n'est pas livrée (voir « Ordre de mise en service »).

### Étape 3 — Le filtre dans la base (RLS)
- Au démarrage : rôle `matotheque_lecteur`, droits sur les tables, fonction
  `matotheque_doc_visible`, politiques sur les six tables, `ENABLE ROW LEVEL SECURITY`.
- `database.py` : à chaque début de transaction (`after_begin`), si la requête vient d'un
  utilisateur ou d'un enfant, `SET LOCAL ROLE matotheque_lecteur` et `set_config(...)`.
  Le middleware d'accès pose la personne dans un `ContextVar`.
- Recherche sémantique : la politique filtre APRÈS l'index HNSW ; on élargit le nombre de voisins
  demandés pour un non-administrateur, pour garder des résultats.
- **Tests sur vrai PostgreSQL** (`PG_TEST_DATABASE_URL`) : un utilisateur sans ouverture ne voit
  rien (liste, fiche, texte, recherche plein texte et sémantique, versions, faits) ; dossier
  ouvert → ses documents seulement ; catégorie ouverte → où qu'ils soient ; admin et worker → tout.
  Mesure des temps sur une base de la taille de la prod.

### Étape 4 — Tâches de fond lancées par un non-administrateur
- Rapports, questions à l'IA, comparatifs, exports, présentations : la tâche porte la personne
  (`parametres.perimetre`) et le worker endosse le même rôle restreint pour ses lectures de
  documents. Sinon une question à l'IA posée par un enfant chercherait dans toute la GED.

### Étape 5 — Ce qui a été produit à partir des documents
- Historique des rapports, journal des questions, présentations, projets, regroupements :
  chacun voit **les siens** (l'administrateur, tout). Les Dossiers (« Devenir parent »…) restent
  communs aux utilisateurs et fermés aux enfants.

### Étape 6 — Liens de partage internes
- Sur la fiche d'un document : « Partager avec… » une personne → ouverture de type `document`.

### Étape 7 — Recette, aide, livraison
- Recette par Thomas avec le compte de Marie-Laure, puis un compte enfant ; aide BookStack.

## Ordre de mise en service — à respecter

Tant que les étapes 3, 4 et 5 ne sont pas en production, **un compte non administrateur voit tout**
(comme aujourd'hui). **Ne pas ajouter Marie-Laure ni les enfants au groupe DSM de Matothèque avant.**

## Assumé

- Les jetons d'automates gardent leur rôle actuel et voient tout (ils sont créés par un administrateur).
- Une catégorie IA mal devinée ouvre ou cache un document : c'est le prix de D3 ; l'aperçu de
  l'étape 2 montre ce qu'une ouverture par catégorie donne réellement.
- Les fichiers du NAS eux-mêmes restent protégés par les droits du NAS : ce plan ne règle que ce que
  Matothèque montre.
