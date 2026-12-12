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

### Étape 3 — Le filtre dans la base (RLS) — ✅ faite le 12/12 (branche, pas encore livrée)
- Au démarrage (`services/acces_base.installer`, fin de `init_db`) : rôle `matotheque_lecteur`
  (NOLOGIN, NOBYPASSRLS), droits sur toutes les tables, fonction `matotheque_docs_visibles()`,
  politiques **versionnées** (`matotheque_visibilite_v1` ; un changement de condition = un nouveau
  suffixe, les anciennes sont retirées seules) sur documents, metadonnees_ia, embeddings, versions,
  faits_documents, document_links — et acces_ouvertures (chacun ne lit que les siennes). Puis
  **vérification** : sans elle, les personnes non administratrices reçoivent 503 (fermé par défaut).
- `database.py` : écouteur `after_begin` ; le middleware pose la personne dans un `ContextVar`
  (utilisateur ou enfant, jamais un jeton ni un admin) → `SET LOCAL ROLE` + `set_config(…, true)`.
- **Forme des politiques, imposée par la mesure** (500 000 fiches, base jetable) : une condition
  évaluée ligne par ligne (fonction, EXISTS corrélé) coûtait **2 à 33 s** par page. La forme
  retenue — `id IN (SELECT matotheque_docs_visibles())`, ensemble calculé une fois par requête par
  l'index du chemin, `ROWS 1000` pour obtenir un sous-plan haché — donne **0,03 à 0,26 s**, comme
  l'admin ; pire cas mesuré (la moitié de la GED ouverte) : 1,3 à 1,8 s.
- Le total de la liste n'utilise plus l'estimation du planificateur pour une personne filtrée
  (`reltuples` ignore la RLS : elle annonçait toute la GED).
- Recherche sémantique : pour une personne filtrée, `hnsw.iterative_scan = relaxed_order` (pgvector
  ≥ 0.8 ; prod en 0.8.5). Mesuré : avec un ensemble visible petit, le planificateur préfère de lui-même
  un calcul exact sur les seuls vecteurs visibles (complet, ~0,1 s pour les 179 000 vecteurs de la prod).
- **Tests** : `test_acces_rls.py` (vrai PostgreSQL, `PG_TEST_DATABASE_URL` — base **séparée** de celle
  d'une appli jetable : la fixture recrée le schéma), `test_acces_perimetre.py` (middleware, ANN).
  Vérifié dans l'appli réelle (backend de la branche, PostgreSQL jetable) : liste, fiche (404 sur un
  document fermé), recherche, catégories, dossiers, modification refusée ; 71 routes GET des
  personnes balayées sans aucune erreur 500 ni refus de droits.
- **Connu, pour l'étape 4** : un dépôt de fichier par une personne non administratrice échouera
  (l'INSERT doit être visible : créer l'ouverture `document` avant).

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
