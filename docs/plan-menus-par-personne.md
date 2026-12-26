# Plan — Menus et outils par personne

> **État :** plan écrit le 25/12/2026, à la demande de Thomas (« comment gérer les menus et outils
> auxquels les utilisateurs ont accès ? »). **D1 à D7 validées par Thomas le 26/12/2026, telles que
> recommandées.** Format prêt pour `/ecc:plan-orchestrate`. **Un déploiement par étape.**
> **Étape 1 FAITE le 26/12/2026** : `services/modules_acces.py` (12 modules + `FOYER` + `COMMUNES`),
> `FERME_AUX_ENFANTS` déduit du catalogue (inchangé), `tests/test_modules_acces.py`. Rien de visible.
> **Étape 2 FAITE le 26/12/2026** : table `acces_modules_fermes`, refus 403 `module_ferme`, routes
> `GET/PUT /api/auth/utilisateurs/{id}/modules`, `modules_fermes` dans `/api/auth/me`, cloche et briefing
> (Home Assistant compris) ; `tests/test_modules_fermes.py`. Pas encore d'écran : rien de visible.
> **Étape 3 FAITE le 26/12/2026** : onglet « Menus et outils », menu, pages, boutons du haut et blocs croisés
> suivent `modules_fermes` ; « N menus fermés » dans la liste.
> **Étape 4 FAITE côté code le 26/12/2026** : aide (section de la page wiki 292), lien depuis l'onglet, banc
> serveur. **Recette validée par Thomas le 26/12/2026** (point 12 de [recette-en-attente.md](recette-en-attente.md)) :
> **PLAN TERMINÉ.**

## 0. Le besoin, en une phrase

Aujourd'hui, ce qu'une personne peut **ouvrir** dépend seulement de son **rôle**, lu du NAS (admin,
utilisateur, enfant). Ce qu'elle **voit des documents** se règle déjà personne par personne
(« Ce qu'elle voit »). Il manque le réglage du milieu : **« MLB : Mails oui, Scans non »**, sans toucher
aux groupes du NAS.

## 1. Ce qui existe (code au 25/12/2026, v1.404.0)

| Brique | Fichier | Réemploi |
|---|---|---|
| Menu = **donnée pure** : groupes (thèmes) → entrées (`id`, `to`, `admin`, `adulte`, `condition`) ; `entreesVisibles(groupe, ctx)` filtre | `frontend/src/components/layout/menuDefinition.ts` | ajouter `ctx.modulesFermes` au filtre ; l'`id` d'entrée sert d'identifiant de module |
| Barre latérale (tiroir) et barre du haut dessinent `MENU` ; un groupe vide disparaît | `Sidebar.tsx`, `BarreNavigation.tsx`, `hooks/useContexteMenu.ts` | rien à changer hors du contexte |
| Garde des pages : `cheminReserveAdmin`, `cheminFermeEnfant` → page « réservée » | `frontend/src/utils/acces.ts`, `components/layout/MainLayout.tsx` l.31-33 | 3ᵉ garde : `cheminFerme(pathname, modulesFermes)` |
| Boutons de la barre du haut déjà masqués pour l'enfant : relevé des mails, briefing, mails | `components/layout/Header.tsx` l.168-173 | même condition, étendue aux modules fermés |
| **Barrière serveur par rôle** : `REGLES` (route → rôle), puis `FERME_AUX_ENFANTS` (préfixes d'API refusés au rôle enfant, 403 « Réservé aux adultes du foyer ») | `backend/services/acces.py` l.113-331, l.334-348, l.709 | **le patron exact** : une liste de préfixes par module, refusée à la personne qui l'a fermé |
| Ouvertures de documents par personne : table `acces_ouvertures`, routes `GET/POST/DELETE /api/auth/utilisateurs/{id}/acces` | `models/acces.py`, `routers/acces_ouvertures.py` | même emplacement d'API, même journal de qui a changé quoi |
| Fenêtre « Ce qu'elle voit » (dossiers + catégories) | `components/settings/CeQuElleVoit.tsx`, `UtilisateursAdmin.tsx` | y ajouter un onglet « Menus et outils » |
| `/api/auth/me` : identité et rôle lus par l'écran | `routers/auth.py` l.152 | y ajouter `modules_fermes` |
| Tests figés : routes ouvertes au rôle utilisateur, alignement menu ↔ `CHEMINS_ADMIN`, menu ↔ routes de `App.tsx` | `tests/data/routes_utilisateur.txt`, `tests/test_auth_protection.py`, tests de `menuDefinition` | nouveau test : **chaque route ouverte au rôle utilisateur appartient à un module ou est déclarée commune** |

### Les modules concernés

Ceux qu'un non-administrateur peut ouvrir aujourd'hui. Les entrées `admin` (REMARKABLE, PLAUD, Doublons,
Rangement, HuggingFace, lycostorrent, SeedMover, Journaux, Paramètres) restent hors sujet : elles sont
déjà fermées à tout non-administrateur.

| Thème | Module (`id` du menu) | Fermé à l'enfant aujourd'hui |
|---|---|---|
| Créer | `creer` (Créer, discussion IA, rapports) | non |
| Documents | `ged`, `scans`, `regroupements`, `liens` | non |
| Communication | `mails`, `agenda`, `taches`, `contacts` | oui |
| Personnel & foyer | `dossiers` | oui |
| Intégrations | `wiki` (livres, Publier, Réception des docs) | non |
| Administration | `admin` (aide à la déclaration) | oui |

Soit **12 cases** au plus pour un utilisateur, **6** pour un enfant.

## 2. À trancher (recommandations)

- **D1 Granularité.** Une case **par entrée du menu** (les 12 ci-dessus). Pas par groupe (trop grossier :
  Documents mêle GED et Liens), pas par bouton dans une page (trop fin, ingérable).
  *Recommandé : par entrée.*
- **D2 Défaut.** On enregistre ce qui est **fermé**, pas ce qui est ouvert : une personne sans réglage
  garde exactement ce qu'elle a aujourd'hui, et une nouvelle personne arrive avec tout ce que son rôle
  permet. *Recommandé : tout ouvert par défaut, on décoche.* (L'inverse, « rien par défaut », bloquerait
  toute nouvelle personne jusqu'à ce qu'on pense à elle.)
- **D3 Plafond = le rôle.** Les cases **ferment** seulement. On ne peut jamais ouvrir à un utilisateur une
  page d'administration, ni à un enfant un module du foyer : pour donner plus, on change le groupe sur le
  NAS. Les **administrateurs** n'ont pas de cases (aucun risque de s'enfermer dehors).
  *Recommandé : oui.*
- **D4 Barrière serveur, pas seulement un menu masqué.** Chaque module déclare ses préfixes d'API (comme
  `FERME_AUX_ENFANTS`) ; une route d'un module fermé répond **403 « Ce module n'est pas ouvert pour
  vous »**. Les API **communes** (documents, recherche, notifications, apparence…) restent ouvertes, car
  plusieurs modules s'en servent : ce qu'elles montrent reste filtré par « Ce qu'elle voit ».
  ⚠️ Conséquence à accepter : **fermer la GED ne cache aucun document** (Créer peut toujours en citer).
  Pour cacher des documents, c'est l'onglet Documents. *Recommandé : oui, avec ce message dans l'écran.*
- **D5 Outils de la barre du haut.** Ils suivent leur module : relevé des mails et compteur → `mails` ;
  `Tâches` → `taches` ; **briefing** → visible seulement si `mails`, `agenda` **et** `taches` sont
  ouverts (il les résume tous les trois : plus simple et sûr qu'un briefing à trous). Cloche, tâches de
  fond, IA LOCAL/GECO : inchangés. *Recommandé : oui.*
- **D6 Où le régler.** La fenêtre « Ce qu'elle voit » gagne deux onglets : **Documents** (l'actuel) et
  **Menus et outils** (cases groupées par thème ; les modules hors rôle sont grisés avec leur raison). La
  liste des personnes montre « 3 modules fermés » sous l'état. *Recommandé : oui.*
- **D7 Prise d'effet.** Serveur : **immédiate** (relu à chaque requête). Écran de la personne : au
  prochain chargement de page ; « Déconnecter partout » reste disponible pour forcer. Pas de profils
  réutilisables (« Enfant 10 ans ») dans cette version : à reprendre si plus de trois personnes ont des
  réglages proches. *Recommandé : oui.*

## 3. Étapes

### Étape 1 — Catalogue des modules (aucun changement visible) — ✅ FAITE le 26/12/2026

- `backend/services/modules_acces.py` : `MODULES` = `id` (celui de l'entrée du menu), libellé, thème,
  `adulte`, préfixes d'API propres. `FOYER` = routes réservées aux adultes sans menu propre (lecture à
  voix haute, DAV, briefing, corbeille). `COMMUNES` = documents, recherche, envoi, extraction, export,
  tâches de fond, notifications, apparence, ses clés, état de l'IA, RAG des applis, questions à l'IA.
- `services/acces.py` : `FERME_AUX_ENFANTS` **déduit** (modules `adulte` + `FOYER`) ; `_correspond`
  vient du catalogue.
- `menuDefinition.ts` : commentaire seulement (le lien avec le catalogue). La correspondance chemin →
  module côté écran est reportée à l'étape 3, où elle sert.
- `tests/test_modules_acces.py` : (a) chaque route de `tests/data/routes_utilisateur.txt` est dans
  **une seule** case ; (b) aucun motif mort ; (c) `FERME_AUX_ENFANTS` = liste de la v1.404.0 ;
  (d) modules = entrées non-admin de `menuDefinition.ts`.

**Usages croisés relevés (à traiter à l'étape 3)** — un module fermé ne doit pas laisser une erreur dans
une page ouverte : la GED appelle Liens (`DocumentLinks`), Regroupements, Scans (`ScanModal`) et
Présentations ; les Mails appellent Contacts (`ExpediteurContact`), Agenda et Tâches (`DepuisMail`) ;
Dossiers appelle Contacts (`ContactIntervenant`) ; la barre latérale lit `/api/dossiers` pour tout le
monde. Ces blocs se masquent quand leur module est fermé.

### Étape 2 — Stockage et barrière serveur — ✅ FAITE le 26/12/2026

- Table `acces_modules_fermes` (`utilisateur_id` → `utilisateurs` en cascade, `module`, `cree_par`,
  `cree_le`, unique sur le couple), créée seule au démarrage.
- `acces.py` : après le contrôle du rôle, refus 403 `module_ferme` si la route appartient à un module
  fermé pour la personne. Lecture des fermetures avec l'utilisateur de la session (pas de requête de
  plus), jamais pour les admins ni pour les jetons d'automates.
- Routes admin : `GET /api/auth/utilisateurs/{id}/modules` (catalogue + état + raison des grisés),
  `PUT` (liste des fermés ; refuse un module hors rôle et un admin). Chaque changement au journal, avec
  l'auteur.
- `/api/auth/me` rend `modules_fermes`.
- **À vérifier pendant l'étape** : les notifications et rappels issus d'un module fermé (ex. tâches)
  doivent cesser pour cette personne ; le briefing (D5) refusé si l'un de ses trois modules est fermé.
- Tests : refus 403 par module, commune toujours ouverte, admin jamais touché, enfant inchangé, journal.

**Ce qui a été fait, et les écarts assumés :**
- Les fermetures sont lues **avec la session**, puis gardées dans le cache de session de 5 s du contrôle
  d'accès (une requête de plus seulement quand ce cache est vide ; aucune pour un administrateur). Après un
  `PUT`, le processus qui l'a traité relit tout de suite ; l'autre processus API (`--workers 2`) au plus
  5 s plus tard — même délai que pour un blocage.
- Réponse du refus : `{"detail": "Ce menu n'est pas ouvert à votre compte", "code": "module_ferme",
  "module": "<id>"}` — l'écran (étape 3) s'appuie sur `code` et `module`.
- **Cloche** : chaque module déclare ses types d'alerte (`Module.notifications` : `taches_echeance`,
  `mail_traitement_resume`, `jalons_echeance`, `fiscalite_campagne`). Ils sont **masqués** à la lecture (cloche
  et mail d'alertes), pas supprimés : rouvrir le module les rend. Le compteur ✉ de l'en-tête est vide si
  Mails est fermé.
- **Briefing (D5)** : refusé dès que Mails, Agenda ou Tâches est fermé, y compris `/api/briefing/voix`
  (Home Assistant, qui passe par son propre jeton et pas par la barrière : la route applique la règle
  elle-même).
- **Non couvert** : les rappels vocaux de rendez-vous se jouent dans Home Assistant, d'après une automatisation
  collée une fois ; fermer l'Agenda ne la retire pas de HA (à dire dans l'aide, étape 4).
- **Pour l'étape 3** : la barre latérale lit `/api/dossiers` pour tout le monde. Si Dossiers est fermé, cet
  appel répond 403 : l'écran doit le prévoir, comme les blocs croisés listés plus haut.

### Étape 3 — Écran — ✅ FAITE le 26/12/2026

- Onglet « Menus et outils » dans la fenêtre de la personne (D6), enregistrement immédiat, message D4
  (« fermer un module ne cache pas de documents »).
- `menuDefinition.entreesVisibles` et `MainLayout` lisent `modulesFermes` : entrée absente, page fermée
  avec un message clair (« Ce module n'est pas ouvert pour vous. Demandez à un administrateur. »).
- `Header.tsx` : boutons selon D5.
- Compteur « N modules fermés » dans la liste des personnes.
- Tests vitest : menu filtré, garde de page, boutons du haut ; contrôle par la route **HTTP**
  (`http://192.168.42.83:3003`) avec le compte de MLB.

**Ce qui a été fait, et les écarts assumés :**
- La fenêtre de la personne a deux onglets, **Documents** et **Menus et outils** (`MenusEtOutils.tsx`) : une case
  par menu, groupées par thème, grisées avec leur raison hors du rôle ; chaque clic enregistre (`PUT`) et la liste
  recompte. Sous « Actif / Bloqué », **« N menus fermés »** ouvre directement l'onglet.
- `/auth/utilisateurs` rend `modules_fermes` (un nombre), lu en UNE requête pour toute la liste.
- Menu (`entreesVisibles`), page (`MainLayout` : « Ce menu n'est pas ouvert pour vous. Demandez à un
  administrateur. »), boutons du haut (D5 : relevé et ✉ → Mails ; ☕ briefing → Mails, Agenda et Tâches).
  Le module d'une page est déduit du menu (`moduleDuChemin`) : pas de seconde liste à tenir.
- **Blocs croisés masqués** (`useModuleOuvert`), parce qu'ils répondraient 403 : dans la fiche d'un document,
  « Wiki » / « Publié » (wiki), « Sur le même sujet » (dossiers), « Documents liés » (liens) ; dans la GED, le
  bouton « Regroupement » ; dans un mail, « Rendez-vous » (agenda), « Tâche » (tâches) et le contact de
  l'expéditeur (contacts) ; sur une fiche contact, ses rendez-vous (agenda) ; sur la fiche d'un intervenant
  Nounou, « Dans vos contacts » ; dans Créer, « Wiki ». La barre latérale ne lit plus `/api/dossiers` si
  Dossiers est fermé, ni l'aide à la déclaration si Administration l'est.
- **Prise d'effet sans recharger** (au-delà de D7) : un 403 `module_ferme` relance `/auth/me` (anti-rebond
  10 s), si bien que le menu se met à jour au premier refus.
- **Pas fait ici** : le contrôle par la route HTTP avec le compte de MLB — il demande la version en prod, il
  passe au banc de l'étape 4.

### Étape 4 — Aide, banc, recette — ✅ FAITE le 26/12/2026 (recette validée par Thomas le même jour)

- Aide : section ajoutée à la page wiki des utilisateurs (BookStack) — **emplacement à confirmer avec
  Thomas** ; lien depuis l'onglet.
- Banc : un compte de test avec `mails` et `ged` fermés → menu, page, 403 serveur, briefing masqué ;
  réouverture → tout revient sans reconnexion côté serveur.
- Recette par Thomas avec le compte de MLB.

**Ce qui a été fait :**
- **Aide** (emplacement choisi par Thomas le 26/12 : « wiki + lien ») : section « Fermer des menus à une
  personne » dans `docs/aide/acces-et-partage.md`, publiée dans la page wiki **292** « Qui voit quoi : accès et
  partage » (livre Matothèque › Utilisation ; révision 2, la page était identique au dépôt avant). Elle dit
  aussi que fermer l'Agenda ne retire pas les rappels vocaux installés dans Home Assistant. Lien « Aide :
  fermer des menus » dans l'onglet (par titre, `lienAideWiki` ; un test vérifie le titre).
- **Banc** : `TestEffets.test_banc_fermer_puis_rouvrir` — Mails et GED fermés → 403 `module_ferme` sur leurs
  routes et sur le briefing, `/me` les liste, les documents restent servis ; réouverture → tout revient avec la
  **même session**, journal à deux entrées. L'écran (menu, page, blocs) est couvert par les tests vitest de
  l'étape 3. Pas de banc sur la prod : il faudrait un compte du NAS de test.
- **Recette** : point 12 de `docs/recette-en-attente.md`, avec le compte de Marie-Laure, par la route HTTP.

## 4. Ce que le plan ne fait pas

- Ne remplace pas les groupes du NAS : le rôle reste la source des droits, les cases ne font que fermer.
- Ne règle pas les boutons **à l'intérieur** d'une page (ex. « Exporter » dans la GED).
- Ne concerne pas les jetons d'automates (ils ont leur propre périmètre).
