# Changelog — Matothèque (ex-DocFlow AI)

Toutes les modifications notables de ce projet sont documentées ici.
Format : [Keep a Changelog](https://keepachangelog.com/fr/1.0.0/)
Versioning : [Semantic Versioning](https://semver.org/lang/fr/)

---

## [v1.416.0] — 2026-12-26 — Factures des tiers, étape 1 : le registre des Tiers

### Ajouté
- **Paramètres › Intégrations › Tiers et factures** : la liste des fournisseurs qui envoient des factures au
  foyer (EDF, Foncia, Free, Veolia, Amazon…). Pour chacun : catégorie (énergie, eau, logement, télécom,
  achats, banque et assurance, autre), voies de récupération (mail, dépôt, portail), expéditeurs (adresses
  ou domaines), dossier de la GED où ranger ses factures, périodicité attendue, propriétaire, et une case
  **Actif**. Ajouter, modifier, désactiver, supprimer.
- **Six tiers préremplis et désactivés** : EDF, Foncia, Free, CDC, Veolia, Amazon. Leurs expéditeurs sont
  vides exprès : une adresse devinée rattacherait de faux mails quand la voie mail arrivera.
- `/api/tiers` (liste, création, modification, suppression), réservée aux administrateurs.

### Rien de récupéré pour l'instant
- Cette version ne récupère aucune facture et ne sort pas sur internet. La voie mail (étape 2), le dépôt
  (étape 3) puis les espaces clients (étape 4) s'appuieront sur ces fiches ([plan](docs/plan-factures-tiers.md)).
- Règle ajoutée au plan à la demande de Thomas : **jamais deux fois la même facture**. Une facture arrivée par
  le mail ne sera pas récupérée de nouveau sur le site du fournisseur, et l'inverse : chaque voie vérifiera
  d'abord qu'elle n'est pas déjà sur le NAS.

### Étapes applicatives
- Aucune obligatoire. Pour préparer l'étape 2 : compléter les expéditeurs et le dossier de chaque tiers, puis
  l'activer. « CDC » est rangé en « Autre » en attendant de savoir de quel organisme il s'agit.

---

## [v1.415.0] — 2026-12-26 — Veille thématique, étape 4 : l'onglet « Ma veille »

### Ajouté
- **Page Dossiers › onglet « Ma veille »** : les articles de toutes les veilles que vous suivez, du plus récent
  au plus ancien, avec le nom de la veille et du flux. Filtre par veille (avec le nombre à lire), « À lire
  seulement », **Marquer lu** / **Remettre à lire**, **Tout marquer lu** (sur le filtre en cours), **Garder**
  (l'article devient une ressource du dossier). Ouvrir un article le marque lu. Utilisable sur téléphone.
- La notification d'une veille ouvre désormais **« Ma veille » filtrée sur cette veille**.

### Règles assumées
- Le « lu » reste propre à chacun ; « Garder » vaut pour tout le monde (comme dans la veille du dossier).
- Sans veille suivie, l'onglet explique comment en suivre une.

### Étapes applicatives
- Aucune.

---

## [v1.414.0] — 2026-12-26 — Veille thématique, étape 3 : les abonnés sont prévenus

### Ajouté
- **Notification des nouveautés d'une veille** : après chaque relevé automatique qui apporte du nouveau, chaque
  personne qui **suit** la veille reçoit **une** notification dans la cloche : « Veille « … » : 3 nouveaux
  articles », avec son total à lire, et un lien vers le dossier.
- Nouvelle case dans les préférences de notification de chacun : **« Nouveaux articles dans les veilles que
  je suis »**, cochée par défaut.

### Règles assumées
- Une seule notification par veille : tant qu'elle n'est pas lue, elle est **mise à jour** au relevé suivant
  au lieu d'en ajouter une autre.
- Rien pour qui ne suit pas la veille, pour un relevé sans nouveauté, ni pour le « Rafraîchir » manuel.
- Heures de silence respectées ; personne bloquée ou à qui le menu « Dossiers » est fermé : rien.
- Le lien mène au dossier ; l'onglet « Ma veille » arrive à l'étape 4.

### Étapes applicatives
- Aucune. Pour recevoir quelque chose : suivre une veille, et que son relevé automatique soit allumé.

---

## [v1.413.0] — 2026-12-26 — Écran « Nouveautés » : le journal des versions dans l'appli

### Ajouté
- **Un clic sur le numéro de version**, sous « Matothèque » (barre latérale comme barre du haut), ouvre
  la fenêtre **Nouveautés** : le contenu de ce CHANGELOG, version par version, de la plus récente à la plus
  ancienne, avec la date et le titre de chaque version. Dix versions à la fois ; « Voir les versions
  précédentes » charge les suivantes. La version installée porte la mention **installée**.
- `GET /api/system/nouveautes?depart=&limite=` : ouverte à tout utilisateur connecté (une lecture, rien de
  sensible), alors que le reste de `/api/system/*` reste réservé aux administrateurs.

### Technique
- Le CHANGELOG est à la racine du dépôt, hors du contexte de construction `./backend` : `deployer.ps1` et
  `build-push.ps1` le passent par un contexte nommé (`--build-context changelog=…`) qui ne contient que lui.
  Sans ce contexte, l'image se construit quand même et l'écran affiche « Aucune note de version ».
- `deployer.ps1` vérifie, avant de pousser, que l'image embarque un CHANGELOG non vide.

### Étapes applicatives
- Aucune.

---

## [v1.412.0] — 2026-12-26 — Veille thématique, étape 2 : le relevé automatique, autorisé et visible

### Ajouté
- **Relevé automatique de la veille** : les flux d'un dossier autorisé sont relevés **toutes les 6 heures**,
  sans clic. Deux verrous, **coupés par défaut** :
  - l'**interrupteur général** dans *Paramètres › Demandes Mise à jour internet › Veille RSS* (l'allumer
    demande confirmation ; l'intervalle se règle à côté : 1, 3, 6, 12 ou 24 h) ;
  - la case **« Relever automatiquement »** dans la veille d'un dossier, visible et modifiable par les
    **administrateurs** seulement.
  Interrupteur coupé = **aucune requête**, quels que soient les dossiers cochés.
- **Ce qui sort, et vers où** : la rubrique Veille RSS liste chaque dossier autorisé, l'**adresse** de ses
  flux, leur dernier relevé, leur état et leur éventuelle pause.
- **Plafond de taille** : une réponse de flux est lue par morceaux et coupée au-delà de **5 Mo** (« flux trop
  volumineux ») ; un flux démesuré ou piégé ne remplit plus la mémoire.
- **Pause après 10 erreurs de suite** : le relevé automatique saute le flux (« en pause » dans la veille et
  dans les Paramètres). « Rafraîchir la veille » le retente ; un succès le relance.
- **Journal** : une ligne « Veille relevée » par relevé, manuel ou automatique (dossier, état et nouveaux par
  flux), dans les Journaux.

### Règles assumées
- Deux processus ne relèvent jamais le même dossier : il est **réservé** en base avant de sortir.
- La liste des épisodes d'un podcast garde un garde-fou de **50 Mo** (catalogues de plus de 1 000 épisodes).
- Pas encore de notification aux abonnés : c'est l'étape 3.

### Étapes applicatives
- Aucune pour livrer (migration 0032 jouée au démarrage). Pour **activer** : cocher « Relever
  automatiquement » sur un dossier, puis allumer l'interrupteur dans *Demandes Mise à jour internet*.

---

## [v1.411.0] — 2026-12-26 — Menus par personne, étape 4 : l'aide

### Ajouté
- **Aide** : la page du wiki « Qui voit quoi : accès et partage » a une nouvelle section, **« Fermer des menus à
  une personne »** : comment faire, ce qui disparaît pour la personne, pourquoi cela ne cache aucun document, et
  les rappels vocaux de Home Assistant, qui continuent tant qu'on ne les retire pas là-bas.
- Dans l'onglet **Menus et outils**, un lien **« Aide : fermer des menus »** ouvre cette page.

### Étapes applicatives
- Aucune : la page du wiki est déjà à jour.

---

## [v1.410.0] — 2026-12-26 — Menus par personne, étape 3 : l'écran

### Ajouté
- **Paramètres › Utilisateurs › « Ce qu'elle voit »** : la fenêtre a deux onglets, **Documents** (l'actuel) et
  **Menus et outils**. Une case par menu (Créer, GED, Scans, Regroupements, Liens, Mails, Agenda, Tâches,
  Contacts, Dossiers, Wiki, Administration), groupées par thème ; décocher ferme le menu à cette personne.
  Chaque clic s'enregistre tout de suite et s'inscrit au journal d'activité. Les cases hors de son rôle sont
  grisées, avec leur raison (« Déjà fermé par le rôle enfant. »).
- Dans la liste des personnes, **« N menus fermés »** sous l'état ; un clic ouvre l'onglet.
- Pour la personne : le menu fermé **disparaît du menu**, sa page affiche « Ce menu n'est pas ouvert pour
  vous. Demandez à un administrateur. », et les boutons du haut suivent (relevé et ✉ avec Mails ; ☕ briefing
  seulement si Mails, Agenda et Tâches sont ouverts).
- Les **boutons d'un menu fermé disparaissent aussi des autres pages** : Wiki et « Publié » dans la fiche
  d'un document, « Sur le même sujet » (Dossiers), « Documents liés » (Liens), « Regroupement » dans la GED,
  « Rendez-vous » et « Tâche » dans un mail, le contact de l'expéditeur, les rendez-vous d'un contact,
  « Wiki » dans Créer.

### Règles assumées
- **Fermer un menu ne cache aucun document** : c'est dit dans l'onglet ; pour cacher des documents,
  c'est l'onglet Documents.
- L'écran de la personne se met à jour à son prochain chargement de page, ou dès que le serveur lui refuse
  une première demande (le menu se relit alors tout seul).

### Étapes applicatives
- Aucune.

## [v1.409.0] — 2026-12-26 — Wiki : les tutos publiés suivent le « Modèle de tuto »

### Ajouté
- **Rédaction au format du wiki** : en mode **Créer › Tuto wiki**, l'IA reçoit une consigne dédiée
  (`wiki.tuto`, modifiable dans Paramètres › Prompts) qui reprend la page « Modèle de tuto » du wiki :
  un titre, 1 à 3 lignes d'introduction, l'encart **Prérequis**, des étapes « ## 1. », « ## 2. » séparées
  par un trait, des listes numérotées continues, une langue sur chaque bloc de code, les encarts
  💡 Astuce · ⚠️ Attention · 🔒 Sécurité · ℹ️ Info et, au besoin, « Bonnes pratiques / Maintenance ».
- **Mise en forme à la publication** : case **« Mettre en forme selon le Modèle de tuto »** dans la fenêtre
  *Publier sur le wiki*. Elle remet le titre en tête, transforme une section « Prérequis » en encart, numérote
  les sections, ajoute les séparateurs, met `text` sur un bloc de code sans langue et normalise les encarts
  (« > Note : … » → « > ℹ️ **Info** — … »).

### Règles assumées
- La mise en forme **ne rédige rien** : sans IA ni réseau, elle n'invente ni prérequis ni bonnes pratiques —
  c'est le rôle de la consigne de rédaction.
- Elle ne touche jamais au contenu d'un bloc de code ni d'un commentaire HTML, et la repasser ne change rien :
  une page republiée garde la même forme.
- Case **cochée** pour un rapport ou un tuto, **décochée** pour le texte extrait d'un document, qui n'est
  presque jamais une procédure ; elle se règle à chaque publication.

### Étapes applicatives
- Aucune (la consigne est dans le registre des prompts).

---

## [v1.408.0] — 2026-12-26 — Menus par personne, étape 2 : la barrière du serveur

### Ajouté
- **Fermer un menu à une personne**, côté serveur ([plan](docs/plan-menus-par-personne.md), étape 2) : table
  `acces_modules_fermes` (créée seule au démarrage) et routes administrateur
  `GET/PUT /api/auth/utilisateurs/{id}/modules` (catalogue, état, raison des cases grisées). Toute route d'un
  module fermé répond **403** avec `code: "module_ferme"`. Chaque changement est inscrit au journal d'audit,
  avec son auteur.
- `/api/auth/me` rend `modules_fermes`, que l'écran lira à l'étape 3.
- Les alertes d'un module fermé (tâches, résumé des mails, échéances des dossiers, campagne des impôts) quittent
  la cloche et le mail d'alertes de la personne ; rouvrir le module les rend.
- Le briefing est refusé dès que Mails, Agenda ou Tâches est fermé — y compris sa lecture par Home Assistant.

### Règles assumées
- **Rien de visible** : aucun écran ne permet encore de fermer un menu (étape 3).
- Jamais appliqué à un administrateur ni à un jeton d'automate ; rien ne se ferme au-delà du rôle (on ne
  ferme pas à un enfant ce que son rôle ferme déjà).
- Les routes communes (documents, recherche, envoi…) ne se ferment jamais : ce que la personne voit des
  documents reste réglé par « Ce qu'elle voit ».
- Délai : effet immédiat sur le processus qui enregistre, au plus 5 s sur l'autre (même cache que le blocage).

### Étapes applicatives
- Aucune (la table se crée au démarrage du backend).

---

## [v1.407.0] — 2026-12-26 — Veille thématique, étape 1 : suivre une veille, et « lu » par personne

### Ajouté
- **« Suivre cette veille »** dans le panneau Veille RSS d'un dossier : chacun choisit les veilles qu'il suit
  (personne n'est abonné d'office). C'est la base des notifications et de l'onglet « Ma veille » des étapes
  suivantes ([plan](docs/plan-veille-thematique.md), décisions D1 à D7 validées le 26/12).
- Routes `POST`/`DELETE /api/dossiers/{ref}/veille/abonnement` et `GET /api/dossiers/veille/abonnements`
  (mes veilles, avec mes articles à lire). Tables `veille_abonnements` et `veille_lectures`, créées au démarrage.

### Modifié
- **« Lu » par personne** : un article marqué lu (ou « Tout marquer lu ») ne l'est plus que pour soi ; le
  compteur « à lire » est celui de la personne connectée.

### Règles assumées
- **Aucune recopie** : ce qui était lu avant cette version reste lu pour tout le monde (l'ancien « lu » commun
  sert de valeur par défaut), et chacun peut remettre un article « à lire » pour lui seul.
- Authentification éteinte : le « lu » reste commun, comme avant, et le bouton « Suivre » n'apparaît pas.
- « Garder » (promouvoir en ressource) reste commun : la ressource appartient au dossier.
- Toujours **aucun relevé automatique** : il arrive à l'étape 2, éteint par défaut.

### Corrigé
- Test de la corbeille des mails (`test_routes_corbeille`) : sa date figée au 24/12 le faisait échouer à partir
  du 26/12 (« vider ce qui a plus d'un jour » compare avec l'heure réelle). Date désormais relative. Le code
  des mails n'est pas touché.

### Étapes applicatives
- Aucune : les tables se créent seules au démarrage.

---

## [v1.406.0] — 2026-12-26 — Menus par personne, étape 1 : le catalogue des modules

### Ajouté
- **Catalogue des modules** (`services/modules_acces.py`) : les 12 entrées du menu ouvertes aux
  non-administrateurs (Créer, GED, Scans, Regroupements, Liens, Mails, Agenda, Tâches, Contacts, Dossiers, Wiki,
  page Administration) avec les routes d'API qui leur sont propres. S'y ajoutent les routes réservées aux adultes
  sans menu propre (lecture à voix haute, comptes DAV, briefing, corbeille) et les routes **communes**
  (documents, recherche, envoi, export, notifications…). Base des étapes suivantes : fermer un module à une
  personne précise ([plan](docs/plan-menus-par-personne.md), décisions D1 à D7 validées le 26/12).
- **Garde-fou** (`tests/test_modules_acces.py`) : toute route ouverte au rôle utilisateur doit être rangée dans une
  seule case ; une route nouvelle oubliée fait échouer la vérification.

### Modifié
- La liste des modules fermés au rôle **enfant** est désormais **déduite** du catalogue — identique à avant
  (vérifié par un test).

### Règles assumées
- **Rien de visible** dans cette version : aucun réglage, aucun refus nouveau.
- Les routes communes ne se fermeront jamais avec un module : fermer la GED cachera la page, pas les documents
  (ceux-ci restent réglés par « Ce qu'elle voit »).

### Étapes applicatives
- Aucune.

---

## [v1.405.0] — 2026-12-25 — Wiki : republier un document met à jour sa page

### Ajouté
- **Republier au lieu de dupliquer** : un document de la GED déjà publié garde sa page (table `publications_wiki`).
  « Wiki » à nouveau propose de **mettre à jour cette page** (par défaut : même place, même adresse, révision gardée
  par le wiki) ou de **créer une nouvelle page**. Une page supprimée dans le wiki depuis est recréée, après choix
  d'un emplacement. L'alerte de titre existant ne compte pas la page du document comme son propre doublon.
- **« Publié »** en haut de la fiche d'un document publié : lien vers sa page du wiki.
- **Emplacement retenu** : la fenêtre de publication pré-sélectionne le dernier livre ou chapitre utilisé dans ce
  navigateur, s'il existe encore.
- Tests du client BookStack laissés au backlog : configuré, adresse d'une page, santé, existence d'une page, étagère
  idempotente.

### Règles assumées
- Seuls les **documents** sont suivis : un rapport n'a pas d'identifiant stable au moment de la publication,
  le republier crée toujours une page.
- La table `publications` de la passerelle n'est pas réutilisée : elle dit d'où vient une page (les propositions de
  modification s'en servent), et une page publiée depuis une fiche y passerait pour celle d'un projet externe.
- L'emplacement est retenu par navigateur, pas pour tout le foyer.

### Étapes applicatives
- Aucune : la table se crée au démarrage. Les documents publiés en v1.404.0 ne sont pas connus (la table n'existait
  pas) : leur prochaine publication crée une page, les suivantes la mettent à jour. La page d'aide 306 est mise à jour.

---

## [v1.404.0] — 2026-12-25 — Impôts : rappel au printemps · Wiki : publier depuis une fiche, alerte de titre existant

### Ajouté
- **Rappel de la déclaration d'impôts dans la cloche** : une notification par an, dès mars, pour les adultes du
  foyer : « Déclaration des revenus N : votre récapitulatif est prêt », avec le lien vers *Administration › Aide à la
  déclaration*. Jamais deux fois la même année, même si la notification est supprimée (l'année rappelée est gardée en
  base). Aucune date limite affirmée, comme le bandeau. Se coupe dans *Paramètres › Alertes*.
- **« Wiki » dans la fiche d'un document** : publie son texte extrait comme page du wiki, dans la fenêtre de
  publication habituelle (titre proposé = nom du fichier sans extension, emplacement, étagère, « Proposer »).
  Masqué pour un média sans texte, un document pas encore extrait et un compte enfant.
- **« Une page porte déjà ce titre »** : la fenêtre de publication (fiche, rapports) vérifie le titre pendant la
  saisie, casse et espaces ignorés, et montre le lien de la page existante. Elle avertit, elle n'interdit pas :
  le bouton devient « Publier quand même ». Wiki injoignable : « Titre non vérifié », la publication reste possible.

### Constaté
- L'**export PDF/DOCX** du récapitulatif fiscal et le **bandeau de saison** existaient déjà (commit 98cf7dee) : la
  case « lot 4 » du plan n'avait pas été cochée. Les étagères du wiki aussi étaient livrées ; cases cochées.

### Corrigé
- `test_auth_protection` était rouge depuis la v1.401.0 : les trois routes des membres d'une boîte commune
  n'avaient pas été inscrites dans la référence des routes ouvertes aux utilisateurs. Elles le sont (décision : ouvertes
  aux utilisateurs, chacun partage SES boîtes, le contrôle « propriétaire seul » est fait dans la route).
- `test_models_registre` était rouge depuis la v1.401.0 : la table des membres (`MailCompteAcces`) manquait au
  registre `models/__init__.py`. Sans effet en prod (la table y existe, vérifiée le 25/12), corrigé.

### Étapes applicatives
- Aucune. Le rappel part seul la première fois en mars 2027 ; la page d'aide « Publier un document dans le wiki » est
  publiée dans le livre *Matothèque › Utilisation*.

---

## [v1.403.0] — 2026-12-25 — Boîte commune : l'alerte « déjà connectée » aussi pour Microsoft

### Ajouté
- **Connexion Microsoft** : si l'adresse choisie sur la page de Microsoft est déjà connectée par une autre
  personne, rien n'est enregistré et Matothèque propose de lui demander le partage. « Connecter quand même »
  relance la connexion Microsoft, cette fois avec votre accord (porté par le `state` signé de la connexion).
  L'adresse n'étant connue qu'au retour de Microsoft, l'alerte arrive après la page de connexion, pas avant.

### Étapes applicatives
- Aucune. La page d'aide du wiki (305) est mise à jour avec ce paragraphe.

---

## [v1.402.0] — 2026-12-25 — Boîte mail commune : finitions

### Modifié
- **« Mes mails » n'affiche plus les boutons que votre droit ne permet pas** sur une boîte partagée : statuts,
  catégorie, indésirable, « Déplacer vers… » et corbeille demandent le *traitement* ; Répondre, Répondre à tous
  et Transférer demandent l'*envoi* ; archiver dans la GED, ranger les pièces, les suites automatiques,
  « Supprimer définitivement » et « Vider la corbeille » restent au propriétaire. Un bandeau rappelle
  « Boîte de X, partagée avec vous en … ». « Marquer la liste lue / traitée » n'agit que sur les boîtes où vous
  avez le traitement.
- **Rendez-vous et tâche d'après un mail** : possibles aussi sur une boîte partagée en lecture (ils vont dans
  VOTRE agenda et VOS tâches).

### Ajouté
- **« Cette boîte est déjà connectée par X »** : à la connexion d'une adresse qu'une autre personne a déjà
  connectée, Matothèque propose de lui demander le partage ; « Connecter quand même » reste possible.
  Connexion par mot de passe seulement — la connexion Microsoft ne montre pas encore cette alerte.
- Page d'aide `docs/aide/mails-boite-commune.md`, liée depuis « Partager cette boîte ».

### Corrigé
- Supprimer définitivement un mail d'une boîte partagée répond « réservé au propriétaire » (403) au lieu de
  « introuvable ». Le message affiché sans connexion parle du partage plutôt que d'une boîte strictement personnelle.

### Étapes applicatives
- **Publier la page d'aide** dans le wiki (livre *Matothèque › Utilisation*, titre exact « Comment partager une
  boîte mail avec quelqu’un du foyer ») : sans elle, le lien « Aide » du volet de partage ne trouve rien.
- Essai réel à deux comptes (non fait : les contrôles sont couverts par les tests automatiques seulement).

---

## [v1.401.0] — 2026-12-25 — Boîte mail commune : ouvrir sa boîte à une autre personne du foyer

### Ajouté
- **Partager une boîte** (*Mes boîtes* ou *Paramètres*, carte de la boîte › « Partager cette boîte ») : le
  propriétaire ajoute un adulte du foyer avec un droit — **lecture**, **traitement** ou **envoi**, chaque droit
  contenant le précédent — le change ou retire l'accès (table `mail_compte_acces`).
- **Chez le membre**, la boîte apparaît dans « Mes mails » avec les siennes, marquée « boîte de … » et son droit ;
  elle compte dans le ✉ de l'en-tête. Lecture : liste, dossiers, lecture d'un mail. Traitement : lu, statut,
  catégorie, indésirable, déplacement, corbeille et restauration. Envoi : répondre, transférer, nouveau mail.
- **« Traité · par qui »** : le statut posé par l'un est vu par l'autre, avec son nom.

### Règles assumées
- Seul le propriétaire règle la boîte, gère ses membres, range les pièces jointes et archive dans la GED (elles
  vont dans SON périmètre de documents), efface définitivement et se désinscrit d'une lettre.
- Le tri automatique tourne une fois par boîte, avec les réglages du propriétaire. Un membre qui corrige une
  catégorie ou signale un indésirable change le message, pas les listes ni les exemples du propriétaire.
- « Lu » est commun (il est écrit sur le serveur de messagerie). Les puces « rendez-vous » et « tâche » d'un mail
  restent personnelles. Une réponse part au nom de la personne connectée, avec la signature de la boîte.
- Une action hors de son droit est refusée avec le motif (403) ; les boutons ne sont pas encore masqués.

### Étapes applicatives
- Le propriétaire ouvre sa boîte : *Mes boîtes* › « Partager cette boîte » › choisir la personne et le droit.
- Ne pas reconnecter la même boîte dans le compte de l'autre personne : elle serait relevée et triée deux fois.

Plan : [docs/plan-boite-commune.md](docs/plan-boite-commune.md).

## [v1.400.0] — 2026-12-25 — Agenda : choisir dans quel agenda poser un rendez-vous

### Ajouté
- **Ouvrir un agenda aux rendez-vous** (*Paramètres › Agendas*) : chaque agenda CalDAV (Synology) autre que
  l'agenda Matothèque porte une case « Rendez-vous possibles ». Éteinte par défaut : un agenda reste en lecture
  seule tant qu'on ne l'ouvre pas (`agenda_sources.inscriptible`, migration 0031).
- **Choisir l'agenda à la création** : dès qu'au moins deux agendas sont ouverts, le formulaire « Nouveau
  rendez-vous » (page Agenda) et « Rendez-vous depuis ce mail » proposent une liste « Agenda ». L'agenda
  Matothèque reste le choix par défaut ; avec lui seul, les formulaires sont inchangés.
- Les rendez-vous d'un agenda ouvert se **modifient et se suppriment** depuis Matothèque, comme ceux de l'agenda
  Matothèque (mêmes garde-fous : pas les rendez-vous répétés, refus si modifié ailleurs entre-temps).

### Inchangé, à savoir
- Les agendas par lien iCal (Google, Outlook) restent en lecture seule : on ne peut pas y écrire par ce moyen.
- Les jalons des dossiers et les rendez-vous créés par le traitement automatique des mails continuent d'aller
  dans l'agenda Matothèque. Un rendez-vous ne change pas d'agenda après coup.
- Si le serveur refuse l'écriture (agenda partagé en lecture seule côté Synology), Matothèque affiche son refus.

### Étapes applicatives
- Pour un agenda commun à deux personnes : le partager en écriture dans Synology Calendar, puis chacun l'ajoute
  dans *Paramètres › Agendas* de son compte Matothèque et coche « Rendez-vous possibles ».

## [v1.399.0] — 2026-12-25 — Passerelle wiki : choisir les livres d'un projet parmi ceux de BookStack

### Modifié
- **Livres autorisés d'un projet publieur** (*Paramètres › Passerelle de publication*) : on les **coche parmi
  les livres que le wiki contient réellement**, lus par Matothèque, au lieu de retaper un nom. Vaut à la
  création d'un projet comme pour un projet existant : un clic sur ses livres (crayon) ouvre le choix sous la
  ligne, avec « Enregistrer » / « Annuler ». Le jeton du projet ne change pas.
- Un livre absent du wiki reste possible (« Autre livre ») : il est signalé « sera créé », la passerelle le
  créant à la première publication. Une saisie qui correspond à un livre existant reprend son nom exact.
- Si le wiki est illisible (BookStack non configuré ou injoignable), l'écran le dit et garde la saisie à la main.

## [v1.398.0] — 2026-12-25 — Congés de naissance : au prénom du parent et sur toute leur durée dans l'agenda Synology

### Ajouté
- **Qui est la mère, qui est le co-parent** (panneau *Congés de naissance*, cadre du haut) : un compte
  Matothèque (le prénom est alors le premier mot de son nom) et/ou un prénom saisi, qui l'emporte. Le prénom
  remplace « Mère » / « Co-parent » dans les titres des jalons, donc dans l'agenda Matothèque CalDAV (Synology)
  de chaque parent qui a coché le dossier, et dans le briefing vocal (champ « personne concernée »). Vide = le rôle.
- **Chaque congé validé porte son dernier jour** (`jalons.date_fin`, migration 0030) : l'export `.ics` et la
  publication CalDAV posent l'événement du premier au dernier jour (fin exclusive le lendemain, transparent),
  au lieu d'un point au premier jour. Les préavis et la reprise du travail restent des jalons d'un jour. Le
  planning affiche « → fin » sur ces jalons.
- Le panneau rend la liste des **adultes non bloqués** (nom seul) pour ce choix : il est ouvert à tout le foyer,
  la liste complète des personnes reste réservée à l'administrateur.

### Étapes applicatives
- Dans *Personnel & foyer › Devenir parent › Congés de naissance* : choisir le compte (ou saisir le prénom) de
  chaque parent, puis **revalider** les congés déjà posés (bouton « Tout valider dans l'agenda ») pour que les
  titres et les durées se mettent à jour ; la publication CalDAV suit à la passe suivante. Chaque parent coche
  « Devenir parent » dans *Paramètres › Agendas* sur son agenda Matothèque pour recevoir le planning sur le Synology.

## [v1.397.0] — 2026-12-25 — RAG ouvert aux applis (étape 4) : Journaux, contrat écrit, banc — plan terminé

### Ajouté
- **Journaux › Questions posées à l'IA** : les questions des autres applis apparaissent avec leur propre icône
  (prise) et un filtre d'origine **« Autres applis (RAG, par jeton) »** ; le filtre par défaut devient
  « Toutes les origines ». L'auteur affiché est `jeton:<nom>`. L'administrateur juge et corrige ces réponses
  comme les autres.
- **`docs/api-rag-applis.md`** : le contrat remis à NetSight MATO — mise en service dans Paramètres (jeton,
  périmètre, usage IA), authentification par `Bearer`, les trois routes avec exemples JSON et `curl`, les codes
  de refus (401, 403 `perimetre_vide`, 409 GECO, 422, 502), ce qui est journalisé, les refus assumés. Renvois
  depuis `docs/api.md` (section « RAG pour les applis ») et `README-UTILISATEUR.md` (§8).
- **Banc `scripts/banc-rag-applis/lancer.sh`** : pile jetable (PostgreSQL éphémère, backend du code de la
  branche en deux processus, authentification active), trois jetons préparés sans SSO ; vérifie 401, 403
  `perimetre_vide`, l'étanchéité des périmètres sur les deux routes, `GET /rag/perimetre`, les 422, le 502
  sans IA (ou une réponse ancrée avec `OLLAMA_URL`), et le journal signé `jeton:<nom>`.

### Étapes applicatives
- Créer le jeton « NetSight MATO » (portée lecture) et cocher son périmètre dans *Paramètres › Utilisateurs ›
  Jetons d'automates › Périmètre GED*. Transmettre `docs/api-rag-applis.md` à la session NetSight (le client
  est leur code). Rien d'autre : le plan RAG ouvert aux applis est terminé côté Matothèque.

## [v1.396.0] — 2026-12-25 — RAG ouvert aux applis (étape 3) : `POST /api/rag/question`, réponse ancrée par l'IA locale

### Ajouté
- **`POST /api/rag/question`** : une autre appli locale (NetSight MATO) pose une question ; Matothèque retrouve
  les extraits de la GED **dans le périmètre de son jeton** (mêmes règles que `/rag/passages`, seconde barrière
  comprise), puis l'**IA locale** rédige une réponse courte qui cite le nom des documents, ou dit « Les documents
  retrouvés ne le disent pas ». La réponse rend `reponse`, `ancree`, `sources` (document, extension, chemin
  affiché, passages), `modele`, `perimetre`, `journal_id`. Sans extrait dans le périmètre, aucun appel à l'IA.
- **Usage IA `rag_applis`** (Paramètres › Services & modèles IA › Modèle par usage : « Questions des autres
  applis (RAG, local seulement) ») : un nom de modèle ou `usage:rag_applis` confié à l'AIGUILLEUR ; sinon le
  modèle par défaut. Prompt dédié `rag.applis.reponse` dans le registre (consigne : répondre à partir des seuls
  extraits, citer, ne rien inventer), question et extraits encadrés comme contenu externe.
- Journal des questions : origine `rag_applis`, route `question`, modèle qui a vraiment répondu, statut `ok`
  ou `erreur` (l'échec de l'IA est journalisé puis rendu en **502** à l'appli, qui garde `/rag/passages`).

### Refusé
- **Jamais GECO** pour ces questions, quel que soit l'état du bouton « IA GECO » : un modèle GECO réglé par
  erreur sur l'usage `rag_applis` est refusé (**409**) avant tout envoi. Le contenu de la GED d'un périmètre
  ne quitte pas la maison.
- `nb` plafonné à 8 documents (contexte du modèle borné) ; question limitée à 500 caractères.

### Corrigé
- Texte figé du test `test_prompts_a3c` pour `presentation.slides` (rouge depuis la v1.391.0 : documents
  numérotés et champ `source` ajoutés au prompt sans recapture) : la suite backend est de nouveau verte.

### Étapes applicatives
- Rien d'obligatoire : l'usage `rag_applis` suit le modèle par défaut tant qu'il n'est pas réglé. Pour le
  confier à l'AIGUILLEUR : cocher « Choisi par l'AIGUILLEUR » sur la ligne de l'usage.

## [v1.395.0] — 2026-12-25 — RAG ouvert aux applis (étape 2) : écran « Périmètre GED » du jeton

### Ajouté
- **Paramètres › Utilisateurs › Jetons d'automates : bouton « Périmètre GED »** sur chaque jeton actif (hors
  jetons de poste). Le volet montre ce que ce jeton peut lire de la GED par `/api/rag` : les **lieux** à cocher
  (sources de la GED entières, puis les partages de chaque source SMB, lus dans l'index sans interroger le
  NAS), et les **catégories** facultatives qui restreignent ces lieux. Les partages personnels (`homes`) sont
  marqués « personnel » et jamais cochés d'eux-mêmes. « Enregistrer » remplace tout le périmètre ; le volet dit
  ensuite « Enregistré : 2 partages, 1 catégorie · 1 248 documents visibles », ou « Rien d'ouvert : ce jeton ne
  voit rien de la GED ». Une catégorie cochée sans aucun lieu prévient que l'enregistrement fermera tout.
- `GET /api/rag/perimetre` : l'appli lit son propre périmètre (même vide, pour l'afficher) ; une personne
  connectée obtient « session ». `GET /api/auth/perimetre-ged/choix` (administrateur) alimente l'écran ; le
  compte de documents visibles est rendu par `GET /api/auth/jetons/{id}/perimetre`.

### Étapes applicatives
- Pour NetSight MATO : créer le jeton (portée lecture) puis cocher son périmètre dans ce volet. Rien d'autre.

## [v1.394.0] — 2026-12-25 — RAG ouvert aux applis (étape 1) : périmètre par jeton et `POST /api/rag/passages`

### Ajouté
- **Une autre appli locale peut interroger la GED** (plan [docs/plan-rag-applis.md](docs/plan-rag-applis.md),
  D1 à D4 validées par Thomas le 25/12 ; NetSight MATO en premier) : `POST /api/rag/passages` rend, pour une
  question, les passages pertinents des documents (texte entier, passage indexé le plus proche pour un
  document long, résumé pour une image sans OCR), avec nom, chemin, catégorie, score et pertinence. **Aucune
  génération** : l'appli écrit elle-même sa réponse. Jamais de flux : du JSON. Chaque question est inscrite
  au journal des questions (origine `rag_applis`, auteur `jeton:<nom>`).
- **Périmètre par jeton** : un jeton d'automate ne voit de la GED que ce que l'administrateur a coché pour
  lui — des **lieux** (une source entière, ou un partage d'une source SMB) et, facultatives, des
  **catégories** qui restreignent encore ces lieux (une catégorie seule n'ouvre jamais un lieu). **Refus par
  défaut** : sans lieu coché, `403 perimetre_vide`. Le filtre s'applique dans la recherche (avant la limite,
  par l'index des chemins) puis une seconde fois avant tout envoi ; une source retirée, ou passée au
  Rangement, referme le périmètre d'elle-même. Routes administrateur `GET/PUT /api/auth/jetons/{id}/perimetre`
  (sous `/api/auth`, donc hors de portée de tout jeton : un automate ne peut pas s'élargir). L'écran dans
  Paramètres arrive à l'étape 2 ; d'ici là, le périmètre se règle par ces routes.
- Un jeton **lecture** est admis sur les `POST /api/rag/*` (ils ne font que lire) ; un jeton de poste reste
  confiné à `/api/agent`. Une personne connectée peut appeler la même route : son périmètre est le filtre
  d'accès par dossier, rien de plus.

### Modifié
- Les extraits de la GED du chat (mots-clés de la question, recherche pertinente, passages proches) sont
  sortis de `routers/generate.py` vers `services/rag_extraits.py`, partagés par le chat et `/api/rag` ; le
  comportement du chat ne change pas. Les listes de tags et de catégories passent dans
  `services/search_listes.py` (plafond de 800 lignes), réexportées.

### Étapes applicatives
- Pour brancher une appli dès maintenant : créer un jeton (Paramètres › Utilisateurs › jetons, portée
  lecture), puis poser son périmètre par `PUT /api/auth/jetons/{id}/perimetre` avec
  `{"entrees": [{"type": "partage", "valeur": "<id de la source SMB>:<partage>"}]}` (ou `"source"` /
  `"categorie"`). L'écran arrive à l'étape 2 (v1.395.0).

## [v1.393.0] — 2026-12-25 — Téléchargements : bouton « Ouvrir lycostorrent »

### Ajouté
- **« Ouvrir lycostorrent »** dans l'en-tête des onglets Recherche, Nouveautés, Découvrir et Veille de la
  page Téléchargements, à droite du titre, comme « Ouvrir SeedMover » sur les transferts (demande de
  Thomas du 25/12). Il ouvre l'adresse réglée dans Paramètres dans un nouvel onglet ; sur Veille, directement
  la page des veilles. Le bouton qui vivait dans l'onglet Veille seul est remplacé par celui-ci.
  Rien n'est montré tant que lycostorrent n'est pas réglé ; une adresse qui n'est pas une URL web nue
  (identifiants, paramètres, fragment) ne donne aucun lien cliquable.

### Étapes applicatives
- Aucune.

## [v1.392.0] — 2026-12-25 — Assistant Rapports : chercher les pièces « depuis une liste », sans IA

### Ajouté
- **Entrée « Depuis une liste »** dans l'assistant « Trouver des documents » (page Rapports, étape ②) :
  à côté de « Depuis une idée (IA) », un onglet où l'on **colle la liste des pièces, une par ligne**
  (puces et numéros tolérés, doublons ignorés, 20 pièces au plus). Chaque pièce passe par la même
  recherche hybride que l'assistant ; les fichiers proposés arrivent dans « Documents proposés »,
  cochables comme avant. **Aucune IA n'intervient** : la liste ne quitte pas la GED, pas de garde
  d'envoi. Route `POST /api/assistant/liste` (rôle utilisateur, comme l'assistant).

### Étapes applicatives
- Aucune.

## [v1.391.0] — 2026-12-25 — Présentations : une image par diapo, tirée des documents sources

### Ajouté
- **Illustrations dans les diapos.** À la génération, l'IA désigne pour chaque diapo le document
  source qui l'illustre le mieux (ou aucun). L'image est la **1re page du PDF** ou la **photo
  elle-même**, rendue en PNG par le serveur au premier affichage puis mise en cache
  (`storage/presentations/<présentation>/<document>.png`). Visible dans la visionneuse (texte à
  gauche, image à droite) et **dans le PPTX** (image ajustée sur la moitié droite de la diapo).
- **Dans l'éditeur** (bouton « Modifier ») : un sélecteur « Illustration » par diapo, limité aux
  documents sources dont on sait tirer une image (PDF, photos), avec un aperçu ; « Sans image »
  pour la retirer. Un document étranger à la présentation est ignoré par le serveur.
- Route `GET /api/presentations/{id}/illustrations/{document}` (PNG, documents de la présentation
  seulement, 415 pour un format sans image) ; `GET /api/presentations/{id}` renvoie désormais la
  liste des documents sources avec « illustrable ».

### Modifié
- Prompt `presentation.slides` : les documents du contexte sont numérotés et l'IA renvoie « source »
  par diapo. Les présentations déjà générées n'ont pas d'image : les ajouter depuis l'éditeur.

### Étapes applicatives
- Aucune. Le dossier de cache se crée seul sous le volume `storage` déjà monté.

## [v1.390.0] — 2026-12-24 — Présentations : réordonner, retoucher et supprimer des diapos dans la visionneuse

### Ajouté
- **Bouton « Modifier » dans la visionneuse** d'une présentation (`/presentation/:id`) : un panneau liste les
  diapos ; pour chacune, le titre et les points (une ligne par puce), des flèches pour la monter ou la
  descendre, une corbeille pour la retirer ; « Ajouter une diapo » en bas ; titre et sous-titre de la
  présentation éditables. « Enregistrer » envoie la liste complète au serveur, qui nettoie les textes
  comme ceux de l'IA (titre vide → « Diapositive N », puces vides ignorées) ; le diaporama se recharge
  et **le PPTX téléchargé ensuite reflète l'état modifié**. Fermer avec des changements non enregistrés
  demande confirmation. Route `PUT /api/presentations/{id}` (ouverte au rôle utilisateur, comme les
  autres routes des présentations ; chacun ne voit que les siennes).

### Étapes applicatives
- Aucune. Les présentations existantes se modifient telles quelles.

## [v1.389.0] — 2026-12-24 — Administration des modèles IA : supprimer un modèle, saisir un nom librement

### Ajouté
- **Supprimer un modèle Ollama** depuis Paramètres › Services & modèles IA (corbeille au bout de chaque modèle
  installé, administrateur seul). La suppression demande de **recopier le nom** du modèle, rappelle qu'Ollama est
  partagé (JARVIS, Foulée), et le serveur **refuse** tant qu'un réglage désigne encore ce modèle : modèle par
  défaut, un usage, la vision, les embeddings ou leur repli, le modèle épinglé — avec la liste de ce qu'il faut
  changer d'abord. Un usage qui pointe vers un modèle disparu échoue en silence : c'est ce que ce refus évite.
  Chaque suppression est inscrite au journal d'activité (`modele_supprime`). Comme le téléchargement, la
  suppression parle à Ollama **en direct** (réglage « MAJ modèles »), l'AIGUILLEUR ne relayant pas la gestion des
  modèles. Route `POST /api/system/models/supprimer`.
- **Saisir librement un modèle** : un bouton « Autre… » à côté du modèle par défaut et de chaque modèle par usage
  accepte un nom qui n'est pas (encore) installé (`llama3.2:3b`, `hf.co/org/modele:Q4_K_M`) ou `usage:<intention>`
  pour confier l'usage à l'AIGUILLEUR. Un nom non installé reste visible dans la liste, marqué « (non installé) »,
  au lieu d'être perdu ; le téléchargement se fait toujours depuis « Demandes Mise à jour internet ».

### Étapes applicatives
- Aucune. Avant un ménage de modèles, lancer d'abord *Demandes Mise à jour internet › Analyser* reste conseillé.

---

## [v1.388.1] — 2026-12-24 — Ménage des restes : modèle vision par défaut, plans à jour

### Modifié
- Le **modèle vision par défaut** (OCR de secours, description d'images) est `qwen2.5vl:7b`, le seul du parc, au lieu de
  `glm-ocr` (obsolète, supplanté par Tesseract dans Tika). Sans effet quand le réglage « vision » est saisi dans
  Paramètres, ce qui est le cas en prod. Le dernier nom de modèle écrit en dur dans l'extraction est retiré (reste de
  l'étape 13 du plan Cohérence) : le dernier recours est le réglage lui-même.
- Six plans de `docs/` disent enfin leur vrai état (Cohérence, performance 2026-09, livres audio, barre et thèmes,
  lycostorrent / SeedMover, scans) ; la liste de rappels de la recette remplace les décisions des mails, déjà prises,
  par l'essai à blanc puis actif des interrupteurs.

### Étapes applicatives
- Aucune.

---

## [v1.388.0] — 2026-12-24 — Matothèque sur téléphone, deuxième passe : au doigt, et sur une ligne

### Modifié
- **En-tête sur une seule ligne**, même quand un service est en panne : le libellé (« 3 services en panne ») ne
  s'affiche plus sur téléphone (la pastille rouge reste, le détail est à un toucher), et la bascule **IA LOCAL /
  IA GECO** (administrateur) passe dans le **menu du compte**, comme le thème en v1.333.0.
- **Mes mails** : le volet **Dossiers** est fermé par défaut sur téléphone (il s'empilait au-dessus de la liste et la
  repoussait sous le pli) ; ouvert ou fermé, le choix fait est gardé.
- **Au doigt** : les liens texte (« Comment ça marche ? », « Paramètres »…) ont une zone touchée de 32 px, sans rien
  changer à l'écran ; les cases à cocher hors d'une étiquette font 24 px ; les curseurs de seuil 40 px de haut ; tout
  texte sous 12 px passe à 12 px sur téléphone (sauf les pastilles rondes de compteur).

### Contrôle
- Pile jetable **remplie** (boîte mail du banc : six mails, dossiers du serveur, corbeille, une facture dans la GED),
  écran 390 × 844 tactile, 27 routes plus un mail ouvert et une fiche GED : aucune cible sous 24 px, aucun texte sous
  11,5 px, aucun débordement en largeur, aucune page en erreur, en-tête à 49 px partout.

### Reste à Thomas
- Dire quelles anomalies il a vues sur son téléphone (page, geste, ce qui se passe) : ce contrôle ne couvre ni
  l'agenda chargé ni les contacts, vides dans le banc.

---

## [v1.387.0] — 2026-12-24 — Mails : recette, aide du wiki et banc complet (plan « écrire dans la boîte », étape 7 — plan terminé)

### Ajouté
- **Page d'aide du wiki « Comment Matothèque range, archive et nettoie votre boîte mail »** (source
  `docs/aide/mails-ecrire-boite.md`, publiée dans BookStack, livre Matothèque › Utilisation, page 304) : dossiers du
  serveur et dossiers suivis, déplacer, corbeille et suppression définitive, archiver un mail dans la GED, les deux
  interrupteurs de l'automate, le désabonnement proposé, questions fréquentes (téléphone, corbeille qui ne se vide
  pas, rien de classé, SMTP). La page « Comment Matothèque traite vos mails toute seule » se termine par un renvoi
  vers elle.
- Lien **« Comment ça marche ? »** vers cette page dans le volet **Dossiers** et dans **Mes abonnements** (recherche
  du titre exact dans le wiki, seulement si un wiki est réglé — comme la suite prévue).
- Banc de bout en bout (GreenMail) complété d'une **section 12 : archiver un mail (`.eml`) dans la GED** sur le NAS
  simulé — refus sans dossier d'archivage, archivage par un profil, fiche GED de source « mail », deux fois = un seul
  fichier, rien ne bouge dans la boîte, annulation = quarantaine et fiche retirée. Les douze sections couvrent
  maintenant tout le plan : dossiers, déplacement, corbeille et vidage, suites automatiques, désabonnement, archivage.

### Reste à faire, hors code
- **Contrôle sur le téléphone de Thomas** : un dossier créé et un mail déplacé depuis Matothèque apparaissent, la
  corbeille se vide ; puis passer les interrupteurs « écrire dans la boîte » en **à blanc** une semaine, et ouvrir
  **Actif** catégorie par catégorie, boîte par boîte.

---

## [v1.386.0] — 2026-12-24 — Mails : le désabonnement proposé, jamais automatique (plan « écrire dans la boîte », étape 6)

### Ajouté
- Suite **« se désinscrire »**, **toujours à décider** (B4) : une lettre d'info reçue **au moins 5 fois en 60 jours sans
  jamais être ouverte** (le drapeau « lu » du serveur fait foi) est proposée au désabonnement, sur la lettre la plus
  récente qui porte le lien. Une lettre ouverte, ou moins de lettres : la proposition s'annule d'elle-même. « Ne rien
  faire » est gardé : l'expéditeur n'est pas reproposé. La proposition existe dès que le traitement automatique n'est
  pas éteint, à blanc comme en actif : **l'automate ne se désinscrit jamais seul**.
- Sur la suite, **« Faire quand même » est refusé** : la désinscription est une **sortie Internet**, elle se confirme
  dans **Mes abonnements** (bouton « Voir Mes abonnements » à la place). Là : badge **« jamais ouvertes — se
  désinscrire ? »**, **cases à cocher** et **« Se désinscrire de la sélection (N) »** avec **une seule confirmation**
  pour tout le lot ; un résultat par ligne (fait, page à finir ouverte dans un onglet, ou erreur avec son motif — une
  erreur n'arrête pas les autres).
- **Le `mailto:` est désormais envoyé par Matothèque depuis votre boîte** (serveur d'envoi réglé dans Mes boîtes), avec
  le sujet et le corps que demande l'expéditeur — plus besoin de votre messagerie. Le lien un clic (RFC 8058) reste
  posté par le serveur vers une adresse publique vérifiée, ligne de journal **avant** l'envoi ; un simple lien s'ouvre
  toujours chez vous.
- **« Désabonné le … »** est retenu par boîte et par expéditeur (table `mail_desabonnements`) et affiché dans Mes
  abonnements ; après une désinscription, Matothèque **propose de mettre à la corbeille** les lettres de cet expéditeur
  (corbeille du serveur, restaurable).
- Une lettre qui **revient 15 jours ou plus après** votre désinscription → suite **« marquer indésirable (liste noire) »**,
  à décider : Faire = le même geste que « Toujours indésirable » (liste noire, ses autres mails rejugés) ; Annuler le
  défait. Rien ne sort de Matothèque.

### Refusé, à dessein
- Aucune désinscription sans `confirme: true` (400) ; une désinscription **envoyée ne se défait pas** (réabonnez-vous chez
  l'expéditeur). Sans serveur d'envoi, le `mailto:` est refusé (502) avec la marche à suivre, rien n'est retenu.

### Étapes applicatives
- Aucune : la table se crée au démarrage. Pour que le `mailto:` parte, la boîte doit avoir un **serveur d'envoi (SMTP)**
  réglé dans Mes mails › Mes boîtes.

---

## [v1.385.0] — 2026-12-24 — Mails : les suites automatiques qui écrivent (plan « écrire dans la boîte », étape 5)

### Ajouté
- **Deux interrupteurs à part** dans Paramètres › Communication › Traitement automatique des mails, **éteints par
  défaut** : **« Archiver dans la GED »** (catégories à archiver : factures, banque, santé, administratif par défaut) et
  **« Écrire dans la boîte »** (catégories à classer, purge de la corbeille à N jours). Éteints, ces suites n'existent
  pas : rien n'est montré. Allumés, elles suivent le mode : **montrées à blanc, faites en actif** pour les catégories et
  les boîtes ouvertes — exactement comme les suites sans risque de v1.375 à v1.380.
- Suite **« archiver dans la GED »** (B7) : le `.eml` va **à côté de ses pièces jointes rangées**, sinon sous la racine
  d'archivage dans un dossier **que vous avez déjà utilisé pour archiver à la main** ; autrement il attend votre décision
  (« Faire quand même » vaut validation). Même job et même chaîne que le clic « Archiver » ; le verdict (fait, ou en
  échec avec le motif) revient sur la suite.
- Suite **« classer dans un dossier du serveur »** (B3) : seulement vers le **dernier dossier où vous avez classé un
  mail de cette catégorie à la main**. Sans dossier appris : à décider, avec la marche à suivre (classer un mail une
  fois, Matothèque suit). Un mail déjà déplacé par le téléphone n'est pas touché.
- Suite **« mettre à la corbeille »** (B2) : les **indésirables confirmés** (par vous ou par vos règles — jamais l'IA
  seule) depuis plus de 7 jours, les **lettres d'info traitées** depuis plus de 90 jours, les mails **archivés et
  traités** depuis plus de 90 jours. **Jamais** une facture, un relevé, un mail de santé, administratif, de famille,
  prioritaire ou un rendez-vous non archivé. Une pièce jointe pas rangée → à décider (rangez-la ou archivez le mail).
- Dans un même mail : **archiver d'abord**, puis classer ou corbeille (le classement attend que l'archivage soit fait) ;
  un aller-retour serveur par dossier cible. **Chaque geste se défait** depuis la suite du mail : Annuler ramène le
  mail d'où il venait ; annuler un archivage met le `.eml` en quarantaine et retire sa fiche.
- **Purge de la corbeille** au-delà de N jours (30 par défaut, 0 = jamais) : en mode actif, interrupteur allumé, boîte
  ouverte, et seulement s'il y a quelque chose d'assez vieux dans le cache ; même garde-fou des pièces jointes, même
  trace 30 jours que « Vider la corbeille ».
- **Résumé du matin** complété d'une ligne « Et sur la boîte : N archivés dans la GED, N classés, N mis à la corbeille,
  N supprimés définitivement » quand l'automate a écrit quelque chose.

### Refusé, à dessein
- Un mail dont **vous avez posé le statut** n'est jamais retraité ; un indésirable signalé **par l'IA seule** n'est jamais
  mis à la corbeille ; un dossier sous la racine **jamais utilisé** n'est jamais choisi seul.
- Pas de désabonnement : c'est l'étape 6.

### Étapes applicatives
- Paramètres › Communication › Traitement automatique des mails : allumer **« Archiver dans la GED »** et/ou **« Écrire
  dans la boîte »**, choisir les catégories, régler la purge ; **à blanc d'abord**, puis actif.
- Pour que l'automate classe, **classer une fois à la main** un mail de chaque catégorie vers son dossier ; pour qu'il
  archive sous la racine, **archiver une fois à la main** un mail dans ce dossier (ou laisser les pièces jointes rangées
  guider).

---

## [v1.384.0] — 2026-12-24 — Mails : corbeille et suppression définitive, à la main (plan « écrire dans la boîte », étape 4)

### Ajouté
- **« Supprimer »** sur un mail (volet de lecture) et sur une **sélection** : le mail part dans la **corbeille du serveur**
  (celle du téléphone), comme tout client mail — décision B1. C'est un déplacement : journalisé dans la suite du mail
  (« mettre à la corbeille → dossier « … » »), **« Restaurer »** le remet dans son dossier d'origine ; la corbeille devient
  suivie, le mail y reste visible dans Matothèque.
- **Vue Corbeille** (cliquer la corbeille dans l'arbre des dossiers) : « Restaurer » et **« Supprimer définitivement »**
  sur un mail ou une sélection. Définitif = `\Deleted` + `EXPUNGE`, **irréversible**, donc confiné : seulement des mails
  déjà dans la corbeille, confirmation simple pour un mail, **texte « SUPPRIMER » à taper dès deux mails**. Un mail mis à
  la corbeille par le téléphone se restaure aussi (vers la réception).
- **« Vider la corbeille… »** : tout, ou seulement les mails de plus de N jours (30 par défaut), **depuis le serveur**
  (mails mis là par les autres appareils compris) ; texte « SUPPRIMER » toujours. La fenêtre liste la **trace** des
  suppressions définitives des 30 derniers jours (quand, par qui, quel mail).
- **Garde-fou** : un mail dont une **pièce jointe n'est pas rangée** dans la GED et qui n'y est **pas archivé** n'est jamais
  supprimé définitivement — la sélection est refusée en le nommant (« Rangez la pièce jointe ou archivez le mail »), le
  vidage le garde et le dit. Une suppression définitive ne s'annule pas (Matothèque le refuse) ; sa trace est purgée après
  30 jours.
- La corbeille est reconnue par l'attribut `\Trash` du serveur, et sinon par son **nom** (Trash, Corbeille, Deleted Items,
  Éléments supprimés…) : les serveurs qui n'annoncent pas d'usage spécial (GreenMail, anciens Dovecot) ont quand même
  une corbeille. Sans corbeille connue, rien ne se supprime : Matothèque dit de créer un dossier « Corbeille ».

### Refusé, à dessein
- Pas de « supprimer définitivement » depuis la réception : deux temps, toujours (corbeille d'abord).
- Rien en automatique encore : les suites `supprimer` du traitement automatique (indésirables 7 j, lettres d'info
  90 j, purge de la corbeille à 30 j) viennent à l'étape 5, à blanc d'abord.

---

## [v1.383.0] — 2026-12-24 — Mails : déplacer un mail, gérer les dossiers du serveur (plan « écrire dans la boîte », étape 3)

### Ajouté
- **« Déplacer vers… »** dans le volet de lecture d'un mail, et pour **une sélection** (nouvelles cases dans la liste,
  bandeau « N sélectionnés ») : le mail change de dossier **sur le serveur** (le téléphone et les autres appareils le
  voient là), avec `UID MOVE` quand le serveur le sait, sinon copie puis suppression. Le dossier d'arrivée **devient
  suivi** (décision B5) : le mail reste visible dans Matothèque, sous son nouveau dossier, avec son statut, sa catégorie,
  ses pièces et ses suites (la ligne est gardée grâce à `COPYUID`).
- Le déplacement est **journalisé dans la suite du mail** (« classer dans un dossier → dossier « … » », mode manuel) et
  **« Annuler » le remet d'où il venait**, sur le serveur, avec le même `Message-ID`. Refusé si le mail a de nouveau
  bougé, si le dossier d'origine n'existe plus ou si le dossier a changé côté serveur (relever, puis recommencer).
- **Gestion des dossiers** dans le volet « Dossiers » : menu « ⋯ » d'un dossier — *Nouveau sous-dossier…* (avec le
  séparateur du serveur), *Renommer…* (jamais un dossier à usage spécial : réception, corbeille, indésirables,
  envoyés, brouillons, archives ; le cache et les sous-dossiers suivent), *Supprimer* (un dossier **vide** seulement :
  ni mails ni sous-dossiers, vérifié aussi sur le serveur) ; « Nouveau dossier » à la racine de chaque boîte. Les noms
  accentués sont écrits en UTF-7 modifié, comme le veut IMAP.

### Corrigé
- Ouvrir un mail d'un **dossier suivi** le relisait dans le dossier Spam (lecture impossible) : le dossier serveur est
  maintenant le bon.
- Une relève après un déplacement **ne double plus** le mail déplacé : un UID déjà en cache n'est pas réinséré.

### Technique
- `services/mail/deplacement.py` (déplacer, défaire, `COPYUID`, groupes par dossier et UIDVALIDITY), gestion des
  dossiers dans `services/mail/dossiers.py` (`creer`, `renommer`, `supprimer`, `encoder_utf7`, `valider_libelle`) ;
  routes `POST /api/mail/messages/deplacer`, `POST /api/mail/dossiers`, `PATCH /api/mail/dossiers/{did}` (`libelle`),
  `DELETE /api/mail/dossiers/{did}` ; action `classer_dossier` dans `mail_actions`, annulée par la route des suites.
  Un mail déplacé sans `COPYUID` est mis hors de toute vue et purgé à la relève (le dossier cible le retrouve). Banc de
  bout en bout (GreenMail) : déplacer, annuler, relève sans doublon, créer / renommer / supprimer.

## [v1.382.0] — 2026-12-24 — Mails : les dossiers du serveur, en lecture (plan « écrire dans la boîte », étape 1)

### Ajouté
- **L'arbre des dossiers de la boîte dans Mes mails** (volet gauche « Dossiers », masquable, réglage gardé) : les
  mêmes dossiers que le téléphone et le client mail, relus sur le serveur **à chaque relève** (`LIST`, attributs
  RFC 6154 : réception, corbeille, indésirables, archives, envoyés, brouillons ; sous-dossiers sous leur parent ; noms
  accentués décodés). Un clic sur un dossier **filtre la liste** sur lui (les autres filtres se combinent) ; la pastille
  « Dossier : … × » ramène à la vue principale.
- **« Suivre ce dossier » (décision B5)** : seuls les dossiers **cochés** sont relevés, chacun avec son propre suivi
  incrémental ; cocher lance une relève aussitôt. La **réception et les indésirables restent toujours relevés**, et
  rien ne change pour eux : la vue principale, les tuiles, les lots IA et les suites prévues ne regardent qu'eux — un
  dossier suivi se consulte par l'arbre. Décocher (confirmé) retire ses mails de Matothèque ; **ils restent sur le
  serveur** : rien n'est écrit dans la boîte à cette étape.
- Un dossier disparu du serveur quitte l'arbre, et son cache avec lui ; un dossier qui ne contient que des
  sous-dossiers se déplie mais ne se coche pas.

### Technique
- Table `mail_dossiers` (créée au démarrage ; l'arbre apparaît après la première relève qui suit la mise à jour),
  routes `GET /api/mail/dossiers`, `PATCH /api/mail/dossiers/{did}` ; `GET /api/mail/messages?dossier=` ; les
  mails d'un dossier suivi portent son **nom serveur** dans `mail_messages.dossier` (la réception reste `INBOX`, les
  indésirables `Spam`). Banc de bout en bout (`scripts/e2e-modules`, GreenMail) : dossiers, sous-dossier, dépôt direct
  dans « Factures », coche, relève, retrait.
- Écart assumé : la corbeille et les dossiers à usage spécial ne sont reconnus que par les **attributs** que le serveur
  annonce (GreenMail n'en annonce aucun) ; aucun nom n'est deviné, sauf celui des indésirables (déjà le cas).

---

## [v1.381.0] — 2026-12-24 — Mails : « Archiver dans la GED » (plan « écrire dans la boîte », étape 2)

### Ajouté
- **« Archiver dans la GED » sur un mail** (volet de lecture de Mes mails) : le mail d'origine (`.eml`, tel que le
  serveur le garde) est relu sur la boîte, examiné par l'antivirus, écrit sur le NAS puis indexé comme n'importe quel
  document — il se retrouve par une recherche sur un mot du message, avec les étiquettes « mail archivé » et sa
  catégorie. **Rien n'est écrit ni effacé dans la boîte.** Dossier proposé (décision B7) : **à côté des pièces jointes
  déjà rangées** de ce mail, sinon `Mails/‹Catégorie›/‹Année›` sous la **racine d'archivage** (nouveau réglage,
  Paramètres › Communication › Traitement automatique des mails) ; sans l'un ni l'autre, le dossier se choisit parmi les
  profils de rangement, comme pour une pièce jointe. Nom proposé `AAAA-MM-JJ_‹expéditeur›_‹objet›.eml`, modifiable.
  Tâche de fond `mail_archiver` ; état sous le mail (en cours, archivé → « Voir la fiche », erreur avec le motif) et
  icône dans la liste.
- **Deux fois = un seul fichier** : un mail déjà archivé ne l'est pas une seconde fois (409) ; un contenu identique déjà
  dans la GED est seulement lié, sans écriture.
- **« Annuler l'archivage »** : le fichier part en quarantaine `DOUBLON-MATOTEQUE` à côté de son dossier (journalisé
  dans `reorg_moves`), la fiche est retirée ; un fichier seulement lié est délié. On peut ré-archiver ensuite.
- **La fiche GED renvoie au mail** : « Mail archivé de … le … — « objet » · voir le mail » (à la seule personne dont
  c'est la boîte), à côté des pièces jointes reçues par mail.
- Formats : **`.eml`** ajouté aux extensions indexées (watcher, sources) — Tika lit le `message/rfc822`.

### Technique
- Table `mail_archives` (créée au démarrage), routes `GET /api/mail/messages/{mid}/archivage`,
  `POST /api/mail/messages/{mid}/archiver`, `POST /api/mail/archives/{aid}/annuler` ; réglage `mail_archive_racine`
  (validé : `smb://hote/partage/…` ou dossier local sous la racine documents).
- Écarts assumés par rapport au plan : l'état d'archivage vit dans `mail_archives` (pas un `MailLien` « document ») ;
  le bouton porte sur **un** mail (la sélection viendra avec les gestes en lot de l'étape 3).

### Étapes applicatives
- Pour que « Archiver » propose un dossier à un mail sans pièce jointe rangée : **Paramètres › Communication ›
  Traitement automatique des mails › Racine d'archivage** (ex. `smb://nas/Documents/Archives`). Facultatif.

---

## [v1.380.1] — 2026-12-24 — Menu : « Téléchargements » revient sous Intégrations

### Modifié
- Le groupe « Téléchargements » de la barre du haut (v1.373.0) disparaît ; ses deux entrées, **« Chercher un média —
  lycostorrent »** (`/medias`) et **« Téléchargements — SeedMover »** (`/telechargements`), sont de retour dans le menu
  **Intégrations**, après Wiki et HuggingFace. Demande de Thomas du 24/12. Les adresses ne changent pas.

---

## [v1.380.0] — 2026-12-24 — Mails : recette du traitement automatique — aide du wiki et banc de bout en bout (étape 6, plan terminé)

### Ajouté
- **« Comment ça marche ? » sur la suite prévue d'un mail** : ouvre la page d'aide du wiki « Comment Matothèque
  traite vos mails toute seule » (recherche par titre, comme la page du tri). La page dit la suite prévue par
  catégorie, les trois réglages et la case par boîte, ce que fait chaque action et comment la défaire, la file
  « À décider », le résumé du matin, et répond aux questions fréquentes. Texte : `docs/aide/mails-traitement-automatique.md`.
- **Banc de bout en bout dans la suite de tests** (`test_mail_traitement_bout_en_bout.py`) : une boîte fictive,
  cinq mails, IA locale et agenda simulés ; à blanc rien n'est fait, en actif les suites partent (traité, pièce de
  l'expéditeur validé, tâches, rendez-vous, brouillon ; la pièce d'un inconnu attend), les jobs créent les objets
  « proposés », un seul résumé du jour, puis « Faire quand même », « Ne rien faire », Annuler, Refuser, Oublier,
  et un rejeu qui ne refait ni ne recrée rien. Une boîte fermée n'est jamais traitée ; une catégorie ouverte ne
  fait que celle-là. Les six étapes du plan sont ainsi vérifiées ensemble à chaque livraison.

### Corrigé
- Le test des préférences de la cloche figeait la liste des alertes qu'un utilisateur peut régler : le résumé
  du traitement des mails s'y ajoute (seul échec de la suite complète de l'étape 5).

### Étapes applicatives
- **Publier la page d'aide au wiki** : livre *Matothèque › Utilisation*, titre exact « Comment Matothèque traite
  vos mails toute seule » (sinon le lien « Comment ça marche ? » n'aboutit à rien).
- **Essai réel par Thomas**, catégorie par catégorie : mode *À blanc* + boîte cochée une semaine, puis *Actif*
  avec *Lettres d'info*, puis les autres ; agenda en écriture et liste par défaut pour les tâches et rendez-vous.
- Rien en base.

---

## [v1.379.0] — 2026-12-24 — Mails : le résumé du matin dans la cloche, et « Faire quand même / Ne rien faire » (traitement automatique, étape 5)

### Ajouté
- **Un résumé par jour dans la cloche** : « ✉️ Mails : 42 reçus, 35 traités seuls, 7 à décider », écrit à la fin
  de la passe de traitement automatique, pour la personne dont c'est la boîte. Deux relèves le même jour ne font
  qu'un résumé (tant qu'il n'est pas lu, il est mis à jour ; lu, plus rien ce jour-là) ; aucun mail reçu, aucun
  résumé. Les nombres seulement, jamais un expéditeur ni un objet. Le lien ouvre la file **À décider**
  (`/mails?vue=a_decider`). Nouveau type d'alerte « Mes mails : résumé du traitement automatique », coupable dans
  Paramètres › Alertes ; heures de silence et mail récapitulatif existants respectés.
- **Faire quand même** (sur chaque suite « à décider ») : votre clic vaut validation — le seuil de confiance et la
  règle « expéditeur déjà validé » sont levés. « Marquer traité » est fait tout de suite ; la pièce jointe est
  rangée dans le dossier proposé ; la tâche, le rendez-vous ou le brouillon repartent en tâche de fond (si l'IA
  locale ne lit toujours pas de date, la suite revient « à décider » : les boutons Tâche / Rendez-vous restent le
  recours). La suite garde qui l'a demandé.
- **Ne rien faire** : la suite est annulée, rien n'est fait pour ce mail, la décision est gardée.
- `POST /api/mail/actions/{id}/faire`.

### Étapes applicatives
- Rien à jouer en base. Le résumé n'apparaît qu'en mode « À blanc » ou « Actif » (Paramètres › Communication ›
  Traitement automatique des mails), à la première passe du jour qui trouve des mails relevés.

---

## [v1.378.0] — 2026-12-24 — Mails : le brouillon de réponse est préparé, gardé dans Matothèque (traitement automatique, étape 4)

### Ajouté
- **En mode « Actif », Matothèque prépare seule le brouillon de réponse** d'un mail « à répondre » (Famille,
  Prioritaire). La suite part dans un travail de fond : le mail est relu sur la boîte (lecture seule), l'IA LOCALE
  rédige la réponse — **le même prompt que le bouton « ✨ Rédiger »**, au nom de la personne, sans consigne — et le
  texte est **gardé dans Matothèque seulement** (décision A3) : rien n'est déposé dans le dossier Brouillons de la
  boîte, rien n'est envoyé. Un test structurel garantit que ce chemin ne touche ni IMAP ni SMTP.
- **La suite montre le brouillon** (« → brouillon de réponse prêt : « Bonjour, merci pour… » ») avec **Ouvrir** : la
  fenêtre « Répondre » habituelle s'ouvre, texte pré-rempli et modifiable, bandeau « Brouillon préparé par Matothèque
  (IA locale) le … au nom de … ». Vos deux clics restent les mêmes : « Créer le brouillon » (dans la boîte) ou
  « Envoyer maintenant ».
- **Dépassé** : si un mail plus récent du même expéditeur, sur le même objet, est arrivé depuis, la fenêtre le dit
  (date et objet) — la réponse ne porte peut-être plus sur le dernier mot du fil.
- **Oublier** (à la place d'« Annuler ») : le texte est retiré, le refus gardé sur la ligne ; rien à défaire sur la
  boîte. Une suite encore prévue annulée = aucun brouillon ne sera préparé pour ce mail.
- **Rien n'est préparé quand c'est douteux** : IA muette ou GECO, mail illisible ou parti → « à décider » avec le
  motif ; statut posé à la main → ligne annulée ; une lettre d'info, une information ou une supervision n'a
  **jamais** de brouillon.
- `GET /api/mail/actions/{id}/brouillon` (texte, au nom de qui, quand, dépassé ou non).

### Étapes applicatives
- Rien à jouer en base (le brouillon vit dans la colonne `objet_lie` existante). Pour qu'un brouillon soit préparé :
  mode « Actif » + la catégorie Famille et/ou Prioritaire cochée (Paramètres › Communication › Traitement
  automatique des mails) et la boîte ouverte (Mes mails › Mes boîtes).

---

## [v1.377.0] — 2026-12-23 — Mails : la tâche et le rendez-vous proposés sont créés, et refusables (traitement automatique, étape 3)

### Ajouté
- **En mode « Actif », Matothèque crée seule la tâche ou le rendez-vous** qu'annonce un mail (Factures, Banque,
  Santé, Administratif → tâche avec l'échéance lue ; Rendez-vous → rendez-vous ; Commandes → tâche de suivi si une
  date de livraison est lue). Chaque suite part dans un travail de fond : le mail est relu sur la boîte (lecture
  seule), l'IA LOCALE en lit la date, l'heure, le lieu ou l'échéance (le même prompt que les boutons « Rendez-vous »
  et « Tâche »), puis l'objet est créé **comme vous l'auriez fait depuis la fenêtre** : sur votre agenda Matothèque
  ou votre liste de tâches par défaut (donc sur le téléphone, le Synology, Home Assistant), lié au mail, et marqué
  **« proposé par Matothèque »** — dans l'écran Agenda / Tâches comme dans la note lisible sur le téléphone.
- **Rien n'est créé quand c'est douteux** : la suite passe « à décider » avec son motif — pas de date lue, date
  **incohérente** (le mail dit « jeudi 8 décembre » alors que le 8 est un mardi), IA muette ou GECO, aucun agenda
  Matothèque / aucune liste par défaut réglé, serveur d'agenda qui refuse, mail parti de la boîte. Une tâche ou un
  rendez-vous que vous aviez déjà créé à la main depuis ce mail n'est pas doublé ; une commande sans date de
  livraison lue ne crée rien (« rien à suivre », sans alerte).
- **Refuser** (bouton sur la suite faite, à la place d'« Annuler ») : le rendez-vous ou la tâche est **supprimé de
  l'agenda et du téléphone**, le lien retiré ; le refus est gardé sur la ligne (par qui, quand) et la suite n'est
  jamais recréée, même si le mail est relevé de nouveau. La suite montre l'objet créé (« → tâche « Payer la
  crèche » pour le 15/12/2026 »).
- `POST /api/agenda/evenements` passe par le nouveau `services/agenda/creation.py`, partagé avec l'automate
  (un seul chemin d'écriture CalDAV).

### Étapes applicatives
- Rien à jouer en base (la colonne `mail_liens.propose` s'ajoute seule au démarrage, migration 0029). Pour que
  quelque chose soit créé : mode « Actif » + la catégorie cochée (Paramètres › Communication › Traitement
  automatique des mails), la boîte ouverte (Mes mails › Mes boîtes), **et** un agenda Matothèque en écriture / une
  liste de tâches par défaut (Paramètres › Agendas et contacts). Sans eux, les suites passent « à décider ».

---

## [v1.376.0] — 2026-12-23 — Mails : les suites sans risque sont faites, et annulables (traitement automatique, étape 2)

### Ajouté
- **En mode « Actif », Matothèque fait deux choses seule** — et seulement celles-là — pour une catégorie ouverte
  dans Paramètres et une boîte ouverte par sa personne : **marquer traité** (le statut PROPOSÉ passe à « Traité »,
  jamais par-dessus un statut que vous avez posé) et **ranger la pièce jointe sûre**, à la condition A2 : vous avez
  déjà rangé vous-même, d'un clic, une pièce du même expéditeur vers ce dossier. Sinon la suite passe « à décider »
  avec sa raison (« expéditeur jamais validé vers ce dossier par vous »). Le rangement passe par le même chemin que
  le clic « Ranger » (relecture sur la boîte, antivirus, indexation) ; la suite est « en cours » jusqu'au verdict.
- **Annuler** sur chaque suite faite (volet de lecture, ligne « Suite prévue ») : « marquer traité » revient au
  statut proposé d'avant ; une pièce rangée redevient « à ranger », le fichier écrit part en **quarantaine**
  `DOUBLON-MATOTEQUE` à côté de son dossier (rien n'est supprimé), sa fiche est retirée de la GED, et le déplacement
  est journalisé dans le journal commun des déplacements. Une copie qui n'avait été que liée est simplement déliée.
- Un mail dont vous posez le statut à la main n'est **jamais** retraité : ses suites encore ouvertes sont annulées.
  Quand vous passez une catégorie en « Actif », les suites déjà calculées à blanc suivent et sont faites à la
  passe suivante (relève). Rejouer une passe ne refait jamais une suite faite.

### Étapes applicatives
- Rien à jouer en base. Pour que quelque chose soit FAIT : Paramètres › Communication › Traitement automatique des
  mails → mode « Actif » + cocher une catégorie (conseil : Lettres d'info d'abord), et Mes mails › Mes boîtes →
  « Traitement automatique de cette boîte ». Tant que le mode reste « À blanc », rien ne change.

---

## [v1.375.0] — 2026-12-23 — Mails : la « suite prévue » de chaque mail, à blanc (traitement automatique, étape 1)

### Ajouté
- **Une « suite prévue » sur chaque mail trié** (volet de lecture de « Mes mails ») : ce que Matothèque ferait seule
  d'après la catégorie et le statut proposé — ranger la pièce jointe dont la proposition est sûre, créer une tâche
  (Factures, Banque, Santé, Administratif), proposer le rendez-vous (Rendez-vous), préparer un brouillon de réponse
  (mails « à répondre »), marquer traité (Commandes, Information, Lettres d'info, Supervision) — avec, pour chaque
  action, **pourquoi**, et son état : *prévue*, ou *à décider* quand la confiance est sous le seuil (pièce jointe
  douteuse, document presque identique déjà présent, tri par l'IA locale sous le seuil). **Rien n'est fait à cette
  étape** : la ligne dit « à blanc », Matothèque montre ce qu'elle ferait. Prioritaire et Famille sans question
  n'ont pas de suite automatique : la personne décide. Une tuile **« À décider »** filtre les mails qui l'attendent.
- **Paramètres › Communication › « Traitement automatique des mails »** (administrateur) : le mode (*éteint* par
  défaut — rien n'est calculé ; *à blanc* ; *actif*), les **catégories ouvertes** à l'exécution (A1) et le **seuil de
  confiance** (0,8 par défaut). Dans **Mes mails › Mes boîtes**, chaque personne ouvre **sa** boîte au traitement
  (A4) ; tant qu'une boîte n'est pas ouverte, ou qu'une catégorie est fermée, ses suites restent à blanc même en
  mode actif. Le mode *actif* ne fait pas encore plus qu'*à blanc* : l'exécution arrive aux étapes 2 à 4.
- En coulisses : journal `mail_actions` (une ligne par suite, rejouable, gardée quand le mail sort de la fenêtre de
  relève), tâche de fond `mail_traitement` enfilée après la relève, le tri par l'IA et les propositions de pièces
  jointes ; jamais d'appel à l'IA ni d'écriture sur la boîte. Plan : `docs/plan-mails-traitement-automatique.md`.

### Étapes applicatives
- Pour voir des suites prévues : **Paramètres › Communication › Traitement automatique des mails → mode « À blanc »**,
  puis attendre la relève suivante (5 min). Rien à faire en base (migration à chaud).

## [v1.374.0] — 2026-12-23 — Partages & droits : lien vers les conseils d'autorisations de NetSight ; les exports datent en heure du foyer

### Ajouté
- **« Conseils d'autorisations des dossiers dans NetSight »** (Rangement › Partages & droits, dans le texte d'en-tête, à
  côté de « Comment ça marche ? ») : ouvre dans un nouvel onglet la fiche du site dans NetSight, onglet **NAS** ; le
  panneau **Comptes et droits** (les dix critères D1 à D10 et le message rédigé pour l'administrateur) s'ouvre par
  l'icône à côté de « NAS Synology », ce que l'info-bulle du lien rappelle. L'adresse et le site viennent du connecteur
  réglé dans Paramètres › Intégrations › NetSight (MATO) ; sans connecteur, pas de lien. Matothèque n'écrit toujours rien
  dans NetSight. *(Demande de Thomas du 23/12.)*

### Corrigé
- **L'heure écrite dans les exports** était celle du conteneur, en UTC : le PDF de l'arborescence disait « généré à
  15:32 » à 16 h 32. Le bandeau « Rapport généré le … » de tous les PDF, le pied des DOCX, les horodatages des noms de
  fichiers (rapports, comparatifs, sorties de Partages & droits), la ligne « générée par Matothèque le … » de l'arbre,
  de la feuille de route et des scripts `net use` sont désormais en **heure du foyer** (fuseau `TZ` de la configuration,
  Europe/Paris par défaut). Le fuseau du conteneur lui-même n'est pas touché : ce qui s'écrit en base reste en UTC.
## [v1.373.0] — 2026-12-23 — Un onglet « Téléchargements » dans la barre du haut : lycostorrent et SeedMover à portée de clic

### Ajouté
- **Groupe « Téléchargements » dans le menu**, entre « Personnel & foyer » et « Intégrations », avec deux entrées :
  **« Chercher un média — lycostorrent »** (ouvre directement la Recherche) et **« Transferts — SeedMover »**.
  Réservé à l'administrateur, comme avant.
- Nouvelle adresse **`/medias`** : la même page que `/telechargements`, ouverte sur lycostorrent. L'entrée du menu
  qui s'allume suit l'onglet montré ; passer de la Recherche aux Transferts et revenir garde les « Envoyé à … ».

### Modifié
- L'entrée « Téléchargements » quitte le groupe **Intégrations** (on n'y trouvait pas où chercher un média).
- Trois messages d'erreur de lycostorrent citent le nouveau nom de la section de Paramètres (« Téléchargements »).
- Aide `docs/aide/telechargements.md` : le chemin du menu est à jour.

## [v1.372.0] — 2026-12-23 — Paramètres : lycostorrent et SeedMover réunis dans une seule section « Téléchargements »

### Modifié
- **Paramètres › Intégrations › « Téléchargements — lycostorrent et SeedMover »** : les deux sections séparées
  (« Recherche de médias — lycostorrent » et « Téléchargements — SeedMover ») n'en font plus qu'une, avec une
  partie par application — lycostorrent d'abord (on cherche), SeedMover ensuite (il rapatrie). Les réglages
  eux-mêmes ne changent pas : rien à ressaisir.
- Les liens « Régler » des écrans Recherche, Nouveautés, Découvrir et Veille ouvrent cette section ; un ancien
  lien `?section=set-medias` (favori, page d'aide) l'ouvre aussi.
- Aide `docs/aide/telechargements.md` : chemins des réglages mis à jour.

## [v1.371.0] — 2026-12-23 — Le plan de classement peut être confié à l'AIGUILLEUR

### Ajouté
- **Ligne « Plan de classement (Rangement, scans) »** dans Paramètres › Services & modèles IA › Modèle par
  usage, avec le choix « Choisi par l'AIGUILLEUR » (intention « plan » de la passerelle, qui rend aujourd'hui
  `ministral-3:14b`). Cet usage sert au plan de classement, aux sagas, aux livres audio, à la musique, aux noms
  des documents, à « Proposer » de Partages & droits et aux propositions de rangement des scans et des pièces
  jointes. Il n'avait pas de ligne : il suivait le modèle par défaut (`llama3.1`), et chaque passage délogeait
  de la carte le modèle de l'enrichissement et de JARVIS — c'est ce croisement qui a bloqué Ollama 20 minutes
  le 23/12. *(Demande de Thomas du 23/12.)*
- Une proposition de rangement (scan, pièce jointe de mail) garde le nom du modèle qui a vraiment répondu.

### Étapes applicatives
- Paramètres › Services & modèles IA › **Plan de classement (Rangement, scans)** : choisir « Choisi par
  l'AIGUILLEUR », puis Enregistrer (et la même chose sur la ligne Enrichissement si ce n'est pas déjà fait).

---

## [v1.370.0] — 2026-12-23 — Partages & droits : 5ᵉ garde-fou de l'IA — pas de partage sans préfixe, pas de découpage d'un partage que le plan garde

### Ajouté
- **Cinquième garde-fou sur les propositions de l'IA** (Rangement › Partages & droits › Proposer). Au passage réel de
  15 h 52, l'IA proposait `media-documents` pour media/Series, `musique-documents` pour music/Livres Audio et
  `photo-documents` pour photo/MaTo, avec leurs droits. Désormais : un partage proposé par l'IA **porte un préfixe de
  domaine** (fam-, pro-, sys-, bkp-), sauf un partage actuel gardé sous son nom ; et **aucun nouveau partage n'est
  taillé dans les dossiers d'un partage que le plan garde inchangé** (media, photo, music, docker, homes, Scan,
  TimeMachine… : tout ce que la cible marque « garder »). Les rejets sont dits avec leur raison, comme les autres. Un
  dossier d'un partage *renommé* (Partage-Geco/vrac) reste proposable. Le prompt le dit aussi à l'IA.
- **Étape applicative** : les 3 partages, 3 droits et 2 groupes IA encore « proposés » en prod ne sont pas retirés par
  la livraison : relancer *Proposer* (les lignes non redites disparaissent) ou les refuser à la main.
## [v1.369.0] — 2026-12-23 — Un usage peut être confié à l'AIGUILLEUR : plus de nom de modèle écrit dans Matothèque

### Ajouté
- **« Choisi par l'AIGUILLEUR »** dans Paramètres › Services & modèles IA › Modèle par usage. Un usage réglé
  ainsi n'envoie plus de nom de modèle : Matothèque envoie l'intention (`usage:enrichissement`) et la passerelle
  prend le modèle de sa propre table, la seule tenue à jour pour toutes les applications qui partagent la carte
  de PC-GAME. Changer de modèle d'enrichissement se fait donc à un seul endroit, dans l'AIGUILLEUR, sans toucher
  à Matothèque. *(Demande de Thomas du 23/12 : « pas de modèle en dur, c'est l'AIGUILLEUR qui donne le
  meilleur ».)* Vérifié contre la passerelle réelle : l'intention « enrichissement » rend `ministral-3:14b`.
- La fiche d'un document garde le nom du modèle qui a **vraiment** répondu (`ministral-3:14b`), pas l'alias.
- Garde-fous à l'enregistrement : refusé pour les **embeddings** (changer de modèle rendrait les vecteurs
  déjà stockés incomparables) et la **vision** (modèle choisi parmi ceux qui lisent une image) ; refusé si
  l'IA n'est pas appelée par la passerelle ou si celle-ci ne publie pas l'intention. L'option n'apparaît que
  pour les usages que l'AIGUILLEUR sait router (rapport, chat, enrichissement aujourd'hui).
- Retour arrière vers l'Ollama direct de PC-GAME : un usage confié retombe sur le modèle par défaut, avec un
  avertissement au journal, au lieu d'un « modèle introuvable ».
- Le diagnostic IA ne signale pas un usage confié comme « modèle absent ».
- Un usage confié n'a **pas** de repli sur un autre modèle installé : si la passerelle ne répond pas,
  l'enrichissement échoue et se rejoue plus tard, au lieu de charger un second modèle sur la carte partagée.

### Étapes applicatives
- Paramètres › Services & modèles IA › **Enrichissement (indexation)** : choisir « Choisi par l'AIGUILLEUR »,
  puis Enregistrer. Tant que ce n'est pas fait, l'enrichissement garde le nom écrit dans le réglage
  (`ministral-3:14b` en prod).

---

## [v1.368.1] — 2026-12-23 — Partages & droits : la règle R5 ne redouble plus le préfixe d'un partage déjà préfixé en majuscules

### Corrigé
- **Règle R5 (préfixe de domaine)** : un partage déjà préfixé mais en majuscules (`FAM-COMMUN`, apparu dans le relevé de
  15 h 23) recevait un second préfixe (`fam-fam-commun`), parce que la comparaison tenait compte de la casse. R5 propose
  désormais la casse seulement (`fam-commun`, « s'écrit en minuscules, comme les autres partages cibles », confiance 0,7),
  et ne devine un domaine que pour un nom vraiment sans préfixe.
- **Étape applicative** : refuser la ligne `fam-fam-commun` encore « proposée » (ou relancer *Règles seules* / *Proposer* :
  la ligne non redite disparaît, `fam-commun` la remplace).

## [v1.368.0] — 2026-12-23 — Partages & droits : « Voir l'arbre » (arborescence cible en grand, PDF) ; réponse IA coupée dite comme telle

### Ajouté
- **« Voir l'arbre »** (Rangement › Partages & droits › Arborescence, à droite des angles Cible / Actuel) : l'arborescence
  cible, telle que le plan du 13/11, les règles et l'IA locale la proposent, dans une fenêtre par-dessus la page
  floutée, avec un ✕ pour fermer et un bouton **« Générer le PDF »**. L'arbre : le NAS, puis les partages par domaine
  (famille, pro, système, sauvegardes, DSM) dans l'ordre de la feuille de route, puis leurs dossiers de premier
  niveau ; plein = validé, pointillé = à décider ; le refusé est compté mais hors de l'arbre. Le PDF reprend cet arbre,
  et lui seul, **dessiné avec des traits** comme la commande `tree` (`├──`, `│`, `└──`), chaque nœud avec son
  `[action · statut]` et ce qu'il reprend de l'actuel (route `GET /rangement/partages/arborescence?format=pdf`,
  Markdown disponible aussi). Rien ne se décide ni ne s'applique d'ici. *(Demande de Thomas du 23/12 : « en mode
  graphique ».)*

### Corrigé
- **Réponse de l'IA coupée** : en prod à 14 h 23, le modèle a rendu 12 800 caractères coupés au plafond de 4 000
  jetons ; faute de JSON lisible, la tâche concluait « l'IA n'a rien à ajouter », statut « ok », et retirait toutes
  ses propositions précédentes sans un mot. Désormais une réponse illisible met la tâche en « partielle » avec le
  message « Réponse de l'IA illisible (N caractères, sans doute coupée) : les propositions IA précédentes sont
  conservées, relancer plus tard » ; rien n'est retiré, les règles restent appliquées. Le plafond de la réponse passe
  à 8 000 jetons.

### Étapes applicatives
- Aucune. Relancer **Proposer** si l'écran affiche ce message.

---

## [v1.367.4] — 2026-12-23 — Partages & droits : l'IA ne se sert plus de ses propres propositions comme référence

### Corrigé
- **Référence de l'IA épurée** : en 1.367.3, les garde-fous prenaient pour « déjà connu » tout ce qui était en base,
  y compris les propositions encore ouvertes de l'IA elle-même. Résultat vu en prod à 13 h 37 : un lecteur IA vers
  `\\NAS` de la veille rendait ce serveur admissible pour ceux du jour, et `pro-documents` (ligne IA) comptait comme
  « celui qui reprend Applications » à la place de `sys-logitheque` du gabarit. Les propositions ouvertes de l'IA sont
  désormais ignorées quand on construit cette référence (elles vont être recalculées) ; le NAS du gabarit est toujours
  un serveur admis, même sans lecteur posé et sans nom d'hôte dans le relevé.

### Étapes applicatives
- Relancer **Proposer (règles + IA locale)** : les deux lecteurs `\\NAS\fam-video` et `pro-documents` doivent
  disparaître. Puis **Recharger le gabarit** pour retrouver la ligne « Tom T: » (retirée comme périmée après avoir été
  réécrite par l'IA avant la 1.367.3).

---

## [v1.367.3] — 2026-12-23 — Partages & droits : l'IA locale ne redouble plus le gabarit ni ne réécrit ses lecteurs

### Corrigé
- **Lecteurs du gabarit protégés** : lors de la première recette en prod (23/12, premier vrai relevé NetSight), l'IA
  avait réécrit la ligne « Tom T: » du gabarit vers un autre serveur. Désormais, seule la règle « plus de lecteur sur
  homes » (R6, action « retirer ») peut corriger une ligne venue d'une autre origine ; l'IA et le gabarit n'écrasent
  plus rien l'un chez l'autre. « Recharger le gabarit » remet d'aplomb une ligne déjà touchée.
- **Partages en double rejetés** : l'IA proposait quatre partages reprenant une source que le gabarit reprenait déjà
  sous un autre nom (`Applications` → `pro-documents`, par exemple). Une telle ligne est rejetée dès le contrôle, avec
  la raison « déjà repris par la cible sous le nom … ». Redire le même nom reste admis, et reprendre un seul dossier aussi.
- **Lecteurs vers un autre serveur rejetés** : deux lecteurs montaient `\\NAS\…` au lieu du NAS-MATO. Un lecteur dont
  le serveur n'est ni celui des lecteurs cibles ni le NAS du relevé est rejeté, avec le serveur attendu dans la raison.

### Non corrigé, assumé
- Un groupe doublon aux membres réels (`grp-administrateurs` à côté d'`administrators`) passe les contrôles : c'est au
  refus humain, ligne par ligne, de trancher — le moteur ne sait pas qu'un groupe « redit » un autre.

### Étapes applicatives
- Relancer **Proposer (règles + IA locale)** dans Rangement › Partages & droits : les lignes IA douteuses encore
  ouvertes disparaissent d'elles-mêmes (l'IA ne les redit plus) ; les décisions déjà prises ne bougent pas.

---

## [v1.367.2] — 2026-12-22 — Téléchargements : les consignes de clé et de jeton sont à jour

### Corrigé
- **Clé d'API de lycostorrent** : depuis lycostorrent 0.81.0, chaque appli a sa propre clé, créée dans lycostorrent
  (*Paramètres › API*) ; l'ancienne clé partagée `LYCO_API_KEY` n'existe plus. Le texte du réglage, les messages
  « clé refusée » et l'aide envoyaient encore vers cette variable : ils disent maintenant où créer et régénérer la clé.
- **Jeton d'API de SeedMover** : SeedMover 0.16.0 en propose un. Le réglage le présente comme le mode conseillé, et
  l'aide explique où le créer (il n'est affiché qu'une fois). Le mode « Compte et mot de passe » reste disponible.

### Étapes applicatives
- Aucune : les connexions déjà réglées ne changent pas.

---

## [v1.367.1] — 2026-12-22 — Rangement : les vignettes QNAP ne sont plus inventoriées

### Corrigé
- **Vignettes d'un ancien NAS QNAP** (dossiers `.@__thumb`, environ 2 600 fichiers dans le partage `photo`) : elles
  encombraient la Carte et le plan de classement. Elles sont désormais ignorées partout, comme les vignettes Synology
  (`@eaDir`), sans réglage possible. Les fichiers eux-mêmes ne sont ni déplacés ni supprimés.

### Étapes applicatives
- Elles quittent la Carte au **prochain scan** de l'emplacement (la nuit, ou *Rangement › Carte › Scanner*).

---

## [v1.367.0] — 2026-12-22 — Rangement › Photos : l'aide

### Ajouté
- **Aide « Ranger ses photos dans Synology Photos »**, nouvelle partie 6 de la page du wiki « Retrouver ses photos par date
  et par lieu » : les trois dossiers de Synology Photos, ce que montre l'onglet *Rangement › Photos*, décider à qui sont
  les photos, préparer, ranger un lot, ce qui se passe d'un compte à l'autre (copie contrôlée, original en quarantaine
  `DOUBLON-MATOTEQUE`), annuler, ce qu'il faut avant (emplacements déclarés, droit d'écriture de `svc-rangement`), et
  quatre nouvelles questions fréquentes. La page « Rangement » y renvoie.
- **« Comment ça marche ? »** dans l'onglet *Rangement › Photos*, à côté du lien vers Synology Photos : il ouvre cette
  page (quand l'adresse du wiki est réglée).

Fin du plan [docs/plan-photos-synology.md](docs/plan-photos-synology.md).

---

## [v1.366.2] — 2026-12-22 — Épisodes de podcast : un titre qui porte les mots cherchés est toujours montré

### Corrigé
- **Recherche d'épisodes** : chercher « charge mentale » trouvait 6 épisodes par les mots et n'en montrait **aucun**. Le filtre
  de pertinence repris des documents écartait ces titres, dont la proximité de sens était mesurée trop bas (un titre est un
  texte très court). Désormais, un épisode dont le titre contient **tous** les mots cherchés est gardé (pertinence « moyenne »).
  Rien ne change pour les documents ni pour les ressources.
- **Titres d'épisodes** : certains flux encodent deux fois leurs caractères spéciaux ; on lisait « Céder n&#x27;est pas
  consentir ». Le titre est maintenant remis en clair à la lecture du flux.

### Étape applicative
- Les titres déjà gardés sont corrigés à la prochaine lecture des flux : dossier › **Lire les flux et indexer les épisodes**.

## [v1.366.1] — 2026-12-22 — PLAUD : IA GECO qui limite les envois ne fait plus tout perdre

### Corrigé
- **429 d'IA GECO** (« trop de requêtes ») : la même partie repart après une pause (`Retry-After` s'il est donné, sinon
  30 s, 60 s, 120 s, au plus 5 min). Le 22/12, une réunion de 46 min s'est arrêtée net sur un 429 après 30 min et 46 envois.
- **IA GECO arrêtée en route** (429 qui dure, panne 5xx) : si plus de la moitié des parties est déjà lue, le texte est
  gardé et la fin marquée « [Passage non transcrit : IA GECO s'est arrêtée ici…] » ; la fiche propose de refaire. Sinon,
  l'erreur reste affichée et l'ancien texte est conservé, comme avant. En local, rien ne change.

## [v1.366.0] — 2026-12-22 — Rangement › Photos : vers « photo » et d'un compte à l'autre (copie contrôlée, original en quarantaine)

### Ajouté
- **Ranger les photos d'un emplacement à l'autre** (étape 4 du plan photos) : vers le partage `photo` (*Photos communes*), vers
  le dossier `Photos` d'un autre compte (`homes/tclement` → `homes/Tom/Photos`, `homes/Tom` → `homes/MLB/Photos`). Il suffit que
  le départ et l'arrivée soient des emplacements déclarés du Rangement.
- Le lot fait, photo par photo : **copie** → **relecture de la copie depuis le NAS et comparaison de son empreinte (SHA-256)**
  avec l'original → seulement alors, **l'original part en quarantaine** (`DOUBLON-MATOTEQUE/<son chemin>`, à la racine de son
  emplacement). **Rien n'est supprimé** : vider la quarantaine reste ton geste.
- Dans l'aperçu du lot, ces photos portent « (copiée puis contrôlée ; l'original en quarantaine) ».
- **Annuler** remet l'original à sa place, puis met la copie de côté (corbeille du partage d'arrivée, sinon quarantaine) — et
  seulement si l'original est bien revenu : le seul exemplaire n'est jamais retiré.
- La fiche de la GED suit la photo jusqu'à sa copie (et revient avec l'annulation). Après le lot, l'emplacement d'arrivée est
  rescanné aussi.

### Sécurité
- Copie différente de l'original, droit d'écriture manquant, NAS coupé : **l'original ne bouge pas**, la copie ratée est mise de
  côté.
- Un nom déjà pris à l'arrivée — comparé **sans casse** — donne `nom_(2)` : écrire un fichier sur le NAS écraserait sans prévenir.
- La quarantaine et la corbeille ne sont jamais reproposées dans l'onglet Photos.

### Modifié
- L'écran dit ce qui manque à une décision : « dossier dans aucun emplacement » (à déclarer au départ) ou « destination pas
  déclarée » (le partage `photo`, ou l'autre compte). Plus de « attend l'étape 4 ».

### Étapes applicatives (Thomas)
- **Déclarer le partage `photo`** est déjà fait (emplacement « Photos ») ; **donner à `svc-rangement` le droit d'écriture sur
  `photo`** dans DSM (sinon le lot s'arrête net, sans rien bouger).
- Pour les photos de `homes/tclement` ou de Marie-Laure : déclarer `homes/tclement` / `homes/MLB` comme emplacements, avec le
  droit d'écriture.
- Essayer d'abord sur un petit dossier, puis vérifier dans Synology Photos (espace partagé, ou espace de la personne).
## [v1.365.0] — 2026-12-22 — Rangement › Partages & droits : les sorties (feuille de route DSM, référence NetSight, scripts net use)

### Ajouté
- **Volet « Sorties »** dans Rangement › Partages & droits : ce que la cible **validée** devient, à télécharger et à appliquer soi-même.
  - **Feuille de route DSM** (`.md` ou `.pdf`) : les gestes dans l'ordre du § 10 du plan NAS du 13/11, par phases — protéger
    (retirer `everyone`, `docker` en premier et pile par pile), créer les groupes et y mettre les comptes, créer les partages
    nouveaux, **ajouter** les groupes et les comptes de service aux ACL sans rien retirer, puis seulement retirer les personnes
    nommées, les groupes d'application et les membres en trop (`administrators` : D7), la GED (`svc-ged` dossier par dossier,
    bascule de la source), l'ACE `Tom` de `homes` **en dernier**, les renommages sans dépendance puis ceux branchés à un service
    (Hybrid Share, licitis, Home Assistant…), les lecteurs, le bilan. Chaque geste cite la **ligne validée** qui le justifie, ses
    dépendances, et s'il est réversible. Les phases se déplient à l'écran.
  - **Référence NetSight** (`.json`) : la cible au format de la référence approuvée (`acces_nas_reference` : comptes, groupes,
    droits et ACL par partage), partages nommés comme la cible, avec date, auteur et les règles appliquées (D5 : Matothèque propose,
    NetSight surveille ensuite les écarts).
  - **Script `net use`** par personne (`.cmd`, ASCII) : détache la lettre puis la remonte sur le nouveau chemin, ou la détache
    seulement ; « Tom — Thomas » en face du compte.
- Routes `GET /api/rangement/partages/sorties`, `…/sorties/feuille-de-route?format=md|pdf`, `…/sorties/reference-netsight`,
  `…/sorties/lecteurs/{personne}`.
- **Aide** (étape 7, le 22/12 après la livraison) : page « Rangement › Partages & droits » publiée dans le wiki (livre
  *Matothèque › Utilisation*, source `docs/aide/rangement-partages.md`), ouverte par « Comment ça marche ? » dans l'onglet.

### Refus assumés
- **Rien n'est exécuté** : Matothèque n'écrit ni dans DSM, ni dans NetSight, ni sur un poste (D4). On télécharge, on relit, on applique.
- Une ligne encore **à décider** ou **refusée** n'apparaît dans aucune sortie ; le volet dit combien en restent.
- Sans relevé NetSight, la feuille ne compare pas à l'actuel : les retraits d'ACL, d'`everyone` et de membres manquent, et c'est dit.
- `administrators` garde lecture/écriture sur chaque partage dans la référence (DSM) ; `homes` n'a personne à sa racine ; un compte
  lu « dossier par dossier » (`svc-ged`) a le partage en lecture mais pas l'ACL de racine (D3). Ces règles sont écrites dans le fichier.
- NetSight n'a pas encore de chargement de fichier de référence : sa route « approuver » prend l'état lu. Charger la cible telle quelle
  est à ouvrir côté NetSight ; d'ici là, le fichier sert à comparer.

### Étapes applicatives
- Décider les lignes (ou « Tout valider ce volet »), ouvrir le volet Sorties, télécharger la feuille de route et la suivre phase par
  phase ; charger la référence dans NetSight **après** les gestes ; lancer le `.cmd` sur le poste de la personne, avec son compte.

## [v1.364.0] — 2026-12-21 — Rangement › Partages & droits : l'écran (actuel face à cible, matrice, lecteurs, écarts)

### Ajouté
- **Onglet Rangement › Partages & droits** (administrateurs) : l'**actuel** du NAS relevé par NetSight face à la **cible**
  (gabarit du 13/11, règles, IA locale, corrections), en quatre volets.
  - **Arborescence** : les partages cibles dans l'explorateur commun — domaine, action (renommer, déplacer, créer, trier,
    inchangé), propriétaire, description, dépendances à vérifier, dossiers de premier niveau, et ce que chacun **reprend** de
    l'actuel ; l'angle « Actuel » montre chaque partage du NAS, ses ACL de racine et ce qu'il devient.
  - **Droits** : la matrice **groupe × partage** (É / L / —) : une case validée est pleine, une proposée en pointillé, une
    refusée grisée et barrée mais toujours là. Un clic ouvre la case (origine, raison, Valider / Refuser, « Plutôt : É L — »).
    Chaque groupe se déplie sur ses **membres**, avec la personne Matothèque en face du compte DSM (« Tom — Thomas »), et se
    corrige. Les groupes d'application (hors de toute ACL) sont listés à part.
  - **Lecteurs réseau** : par personne, lettre, chemin, garder / monter / retirer — **déclarés**, pas relevés (D3).
  - **Écarts** : ce qui sépare le NAS de la cible, compteur par volet (partages à créer, groupes et membres, ACE à ajouter ou
    retirer dont `everyone` et les personnes nommées, lecteurs).
- Boutons **« Relever (NetSight) »**, **« Proposer (règles + IA locale) »** / **« Règles seules »** (la tâche se suit à
  l'écran, barre et message, 3 s pendant qu'elle tourne), **« Charger le gabarit du 13/11 »**, et par volet **« Tout valider ce
  volet »** et « Effacer les propositions » ; par ligne, Valider / Refuser / Corriger / Remettre en question.
- Route `POST /api/rangement/partages/{volet}/valider-tout` (toutes les propositions ouvertes du volet, ou une liste d'ids),
  signée comme une décision une à une.
- Lien direct `/rangement?onglet=partages&volet=droits` (ou `lecteurs`, `ecarts`).

### Refus assumés
- **Rien n'est appliqué au NAS** depuis cet écran, ni dans NetSight : on décide ; les sorties (feuille de route DSM ordonnée,
  référence NetSight, scripts `net use`) sont l'étape 6.
- « Proposer » reste **désactivé sans relevé NetSight** ; le gabarit, lui, se charge sans relevé.
- Pas de création de ligne à la main dans cet écran : une case vide de la matrice n'est pas cliquable ; « Proposer » ou le
  gabarit les posent, et une ligne existante se corrige (É / L / —, membres, nom, chemin…).
- Les écarts sont un **aperçu** calculé à l'écran, pas la feuille de route : l'ordre des gestes viendra à l'étape 6.
- Le lien « Comment ça marche ? » pointe vers une page BookStack qui s'écrit à l'étape 7.

### Étapes applicatives
- Dans l'onglet : « Charger le gabarit du 13/11 » (une fois), puis « Relever (NetSight) » si la connexion est réglée dans
  Paramètres › Intégrations › NetSight (MATO) — sinon y déposer le relevé JSON —, puis « Proposer ».

## [v1.363.0] — 2026-12-21 — Rangement › Photos : à qui sont les photos, et les ranger dans son dossier

### Ajouté
- **À qui sont les photos** (*Rangement › Photos*) : pour le dossier affiché, *Thomas*, *Marie-Laure*, *Photos communes* ou
  *Laisser ici*. La décision vaut pour les sous-dossiers qui n'ont pas la leur ; la colonne « À qui » la montre (en gris quand
  elle vient d'un dossier parent). Le dossier garde son nom dans `Photos/` ; « par mois » range dans `Photos/AAAA/AAAA-MM`
  (toujours le cas pour les photos posées à la racine du compte).
- **Préparer puis ranger**, pour un compte déclaré comme emplacement du Rangement (aujourd'hui `homes/Tom`) : « Préparer » fait
  des décisions des propositions validées ; « Ranger les photos préparées » est le lot habituel — aperçu à cocher, limité au
  dossier affiché, rangement, annulation d'un clic. La fiche de la GED suit son fichier.
- Un lot peut se limiter à une origine (`origine` dans l'aperçu et la création d'un lot) : celui de l'onglet Photos ne prend que
  les photos, pas les autres propositions validées du même emplacement.

### Refus assumés
- **Seules les photos bougent** (date écrite par l'appareil), une par une : documents, logos et scans du dossier restent où ils
  sont. Rien n'est supprimé ni écarté.
- **Une photo probablement déjà dans Synology Photos** (même taille, même seconde de prise de vue) **n'est pas proposée** : elle
  reste où elle est (décision P6). Le contenu sera comparé à l'étape 4, avant tout retrait.
- **D'un compte à l'autre, ou vers `photo`** (Marie-Laure depuis `homes/Tom`, photos communes, `homes/tclement`,
  `Partage-Nas-Mato`) : la décision est gardée, le rangement attend l'étape 4.
- Une décision déjà prise sur la même photo dans le Plan de classement est gardée ; une photo pas vue au dernier scan n'est pas
  préparée. Le recalcul du Plan de classement ne retire plus les propositions « photos ».

### Étapes applicatives
- Aucune pour `homes/Tom` (déjà déclaré). Pour Marie-Laure : déclarer `homes/MLB` comme emplacement (Rangement › Carte) et donner
  à `svc-rangement` le droit d'écriture sur `homes/MLB`.
- La liste se remplit avec la lecture de nuit (02:30) : décider et préparer une fois les photos lues. **Essayer d'abord sur un
  petit dossier**, et vérifier dans Synology Photos qu'il apparaît chez la bonne personne.
## [v1.362.1] — 2026-12-21 — Podcasts : tout le catalogue d'un flux, plus seulement 500 épisodes

### Corrigé
- **Un flux de podcast est lu en entier.** La lecture s'arrêtait aux 500 épisodes les plus récents, sans le dire : les plus
  anciens d'une émission longue manquaient à l'écran, dans la relève du dossier et dans la recherche de la GED (dans
  « Devenir parent » : La Matrescence, Papatriarcat — 1 206 épisodes — et Histoires de Darons — 617). Le plafond passe à
  5 000, un simple garde-fou contre un flux aberrant, et il est désormais écrit à un seul endroit
  (`rss_service.MAX_EPISODES`) pour l'écran d'un podcast et pour « Lire les flux ».

### Étape applicative
- **Relancer « Lire les flux et indexer les épisodes »** sur les dossiers concernés : les épisodes anciens n'arrivent qu'à la
  prochaine lecture (rien n'est relu automatiquement). L'indexation de leurs titres suit, comme d'habitude.

---

## [v1.362.0] — 2026-12-21 — Partages & droits : « Proposer », les règles puis l'IA locale (backend)

### Ajouté
- **Sept règles sur le relevé NetSight**, appliquées avant toute IA : une ACE nominative devient un groupe de rôle
  (R1) ; `everyone` est retiré et le groupe de rôle proposé à sa place (R2) ; les comptes de service vont dans
  `grp-services` (R3) ; `administrators` revient à `tclement` seul, sauf exception validée (R4) ; un partage sans préfixe de
  domaine reçoit son nouveau nom, celui du plan quand il y est (R5) ; un lecteur réseau sur `homes` est retiré (R6) ; un
  partage sans description en reçoit une d'après ses grands dossiers, lus dans la Carte (R7). Sur le relevé du NAS MATO :
  les 6 `everyone` de `docker` retirés, `grp-famille` à la place des ACE Tom / MLB de `Partage-Nas-Mato`, `netsight` et
  `ServiceHA` sortis de `administrators`, à confirmer.
- **L'IA locale ensuite**, sur demande (« Proposer ») : elle reçoit le relevé, les grands dossiers, les personnes et leur compte
  DSM, et les lignes déjà décidées ; elle rend partages, groupes, droits et lecteurs avec raison et confiance. **Toute ligne
  qui cite un compte, un groupe ou un partage absent du relevé est rejetée** (les rejets sont gardés, avec leur raison).
- **Une tâche du worker**, lancée par `POST /api/rangement/partages/proposer` (`ia=false` : règles seules, sans GPU, tout de
  suite). Les règles sont écrites avant l'appel à l'IA : carte graphique occupée, la tâche se termine « partielle » et le dit.
  Une demande du même type encore en attente n'est pas doublée.
- `GET /api/rangement/partages` montre la tâche en cours et la dernière terminée (`proposition`).

### Refus assumés
- **Jamais GECO** : la proposition passe par le modèle local de l'usage `classement_plan`, quel que soit le bouton de l'en-tête.
- **Jamais la nuit, jamais sans clic** : aucune planification ; seule la route « Proposer » enfile la tâche.
- Les règles et l'IA **ne touchent ni une ligne validée, refusée ou corrigée à la main, ni une proposition du gabarit** (le plan
  étudié vaut mieux qu'une règle générique) ; leurs propres propositions sont recalculées à chaque passage, et celles que le
  relevé ne justifie plus disparaissent.
- Pas d'écran encore (étape 5).

### Étapes applicatives
- Avoir un relevé NetSight (Paramètres › Intégrations › NetSight (MATO) › Relever maintenant, ou déposer un relevé JSON) ; sans
  relevé, « Proposer » répond 409.

## [v1.361.0] — 2026-12-21 — Rangement › Photos : les photos qui ne sont pas dans Synology Photos

### Ajouté
- **Rangement › Photos** (administrateurs) : les photos du NAS rangées ailleurs que dans Synology Photos, dossier par dossier,
  avec leur nombre, leurs dates, leurs lieux, et les autres images des mêmes dossiers.
- **Doublons probables** : « Déjà rangées » (la photo est aussi dans Synology Photos) et « En double » (plusieurs exemplaires,
  aucun dans Synology Photos).

### Refus assumés
- Lecture seule : rien ne se déplace depuis cet écran (étapes suivantes du plan).
- Seules les images JPEG et HEIC où un appareil a écrit la date de prise de vue sont listées. Les logos, les scans et les images
  reçues sont seulement comptés ; les vidéos ne le sont pas.
- Un doublon est dit « probable » : même taille et même seconde de prise de vue. Les contenus seront comparés avant tout déplacement.
- Les sauvegardes de téléphone (`MobileBackup`) et les partages `music` et `video` ne sont pas proposés.

### Étapes applicatives
- Aucune. La liste est vide tant que la lecture de nuit (02:30) n'est pas passée, et se complète en plusieurs nuits.

## [v1.360.0] — 2026-12-21 — Partages & droits : la cible du NAS et le gabarit du 13/11 (backend)

### Ajouté
- **La cible du NAS, ligne par ligne** : partages cibles (`fam-documents`, `pro-geco`, `sys-logitheque`, `bkp-divers`…) et
  leurs dossiers de premier niveau, groupes (`grp-famille`, `grp-pro`, `grp-medias`, `grp-logitheque`, `grp-services`,
  `administrators`, `app-photos`, `app-matotheque`) avec leurs membres, matrice des droits É / L par partage et groupe ou compte
  de service, lecteurs réseau de Tom (garder T: X: K: P: O: vers les nouveaux noms, retirer L: U: W:). Chaque ligne porte son
  statut (proposée, validée, refusée), son origine (gabarit, règle, IA, humain) et la raison qui la justifie, renvoyée au
  paragraphe du plan du 13/11.
- **Le gabarit** (`POST /api/rangement/partages/gabarit`) charge ce plan comme propositions. Il se recharge sans rien doubler,
  et **ne touche jamais une ligne validée, refusée ou corrigée à la main** : seules ses propres propositions encore ouvertes
  suivent une mise à jour du gabarit.
- **Décision par ligne** (`validee`, `refusee`, retour à `proposee`), **horodatée et signée** du compte qui décide ;
  **correction** d'un champ (nom, domaine, membres, droit, chemin, poste…) qui passe la ligne à l'origine « humain » et la
  valide ; **remise à zéro** d'un volet (les propositions seules, ou tout), un partage emportant ses dossiers et ses droits.
- `GET /api/rangement/partages` rend le tout, avec le résumé du dernier relevé NetSight et le compte par statut : c'est ce que
  l'écran Rangement › Partages & droits (étape 5) affichera.

### Refus assumés
- **Rien n'écrit dans DSM ni dans NetSight** : la cible est un plan dans Matothèque, pas un état du NAS.
- Pas d'écran encore : l'étape 3 est le modèle et ses routes (administrateur, jetons exclus). L'étape 4 proposera depuis le
  relevé (règles puis IA locale), l'étape 5 montrera et fera décider.
- Les tables sont neuves : elles se créent au démarrage du backend, sans migration numérotée.

### Étapes applicatives
- Aucune pour l'instant : le gabarit se chargera depuis l'écran de l'étape 5 (ou par `POST /api/rangement/partages/gabarit`).

## [v1.359.0] — 2026-12-21 — Photos : un lien vers Synology Photos

### Ajouté
- **« Ouvrir Synology Photos »** : dans la GED dès que la liste ou les résultats contiennent une photo rangée dans Synology
  Photos (partage `photo`, ou dossier `Photos` d'une personne), et dans le cartouche « Métadonnées » du Rangement.
- **Sur la fiche d'une photo** : son dossier dans Synology Photos (« Espace partagé › MaTo › … »), à copier, à côté du lien.
- **Paramètres › Intégrations › Synology Photos — lien** : l'adresse à ouvrir. Vide, aucun lien ne s'affiche.

### Refus assumés
- Le lien ouvre l'accueil, pas la photo : son adresse contient un numéro interne que Matothèque ne connaît pas.
- Matothèque n'appelle jamais Synology Photos et n'en garde aucun compte. Une adresse avec un mot de passe est refusée.
- **Les photos ne seront pas renommées** (étape 7 du plan des métadonnées abandonnée) : cela pourrait défaire des albums.

### Étapes applicatives
- Saisir l'adresse de Synology Photos dans *Paramètres › Intégrations › Synology Photos — lien*.

## [v1.358.1] — 2026-12-21 — PLAUD : une partie ratée ne fait plus perdre toute la transcription

### Corrigé
- **IA GECO coupait la connexion sur une partie du son (erreur 504), et toute la réunion était perdue.** La partie est
  maintenant refaite minute par minute, comme pour un texte en boucle. Une minute qui résiste devient « [Passage non
  transcrit…] » dans le texte.
- **Les parties réussies sont gardées**, sur IA LOCAL comme sur IA GECO, même si une autre est trop abîmée. La
  transcription n'est refusée que si plus de la moitié des parties est illisible.
- La fiche signale une transcription où il manque des passages et propose de la refaire.

---

## [v1.358.0] — 2026-12-21 — Partages & droits : Matothèque lit les comptes et droits du NAS dans NetSight

### Ajouté
- **Paramètres › Intégrations › NetSight (MATO) — comptes et droits du NAS** : l'adresse du serveur NetSight sur le
  réseau local, le numéro du site dont le NAS est lu, et la clé de lecture générée dans NetSight pour Matothèque
  (chiffrée en base, jamais réaffichée). Boutons **Tester**, **Relever maintenant**, **Oublier**.
- **Le relevé** (comptes, groupes avec leurs membres, partages avec leurs droits de racine, diagnostic NetSight) est
  gardé entier ; un relevé identique au précédent n'est pas réécrit. L'écran montre le dernier : date du relevé par le
  proxy, nombre de comptes, de groupes, de partages, alertes du diagnostic. C'est la matière des étapes suivantes du plan
  *Partages & droits* (arborescence proposée, lecteurs réseau, droits par groupe).
- **Déposer un relevé JSON** : quand NetSight est arrêté, le fichier téléchargé depuis sa route `export-droits` se
  dépose ici ; il est vérifié (schéma 1) avant d'être gardé.

### Refus assumés
- **Matothèque ne lit jamais DSM elle-même**, et n'écrit jamais dans NetSight : la lecture passe par une clé dédiée,
  liée à un seul site, qui n'ouvre aucune autre route de NetSight.
- La clé ne part qu'à l'adresse saisie avec elle : changer d'adresse oblige à la ressaisir. Une adresse publique est refusée.

### Étapes applicatives
- Dans **NetSight** (≥ 0.4.217) › Paramètres › Intégrations › *Lecture par Matothèque* : choisir le site MATO et **Générer**
  la clé ; noter le numéro du site affiché à côté.
- Dans **Matothèque** › Paramètres › Intégrations › NetSight (MATO) : adresse `http://192.168.42.83:8095`, numéro du
  site, clé, **Enregistrer** (l'essai de connexion suit), puis **Relever maintenant**.

---

## [v1.357.0] — 2026-12-21 — PLAUD : IA GECO finit la transcription quand PC-GAME est occupé

### Ajouté
- **Transcription PLAUD lancée depuis la fiche, bouton sur IA LOCAL** : si PC-GAME met plus de 5 minutes sur une partie du
  son, ou ne répond pas, IA GECO transcrit la suite. Les parties déjà faites sont gardées, une notification prévient, et la
  fiche indique « faite par IA GECO ».
- Si IA GECO échoue à son tour, PC-GAME reprend, sans limite de temps.

### À savoir
- Même interrupteur que la bascule automatique (*Paramètres › Services & modèles IA*). Décoché, le son reste à la maison.
- Réservé à l'administrateur. Les transcriptions automatiques et celles des fichiers de la GED restent sur PC-GAME.

## [v1.356.1] — 2026-12-21 — Aide : retrouver ses photos par date et par lieu

### Ajouté
- **Page d'aide « Retrouver ses photos par date et par lieu »** dans le wiki (*Matothèque › Utilisation*) : filtrer, valider,
  remplir un dossier entier, annuler. Le cartouche « Métadonnées » du Rangement y mène (« Comment ça marche ? »).

---

## [v1.356.0] — 2026-12-21 — GED : retrouver les photos par année et par lieu

### Ajouté
- **GED : deux filtres, « Année » et « Lieu »**, en haut de la colonne de gauche (bouton « Filtres » sur téléphone). Ils se
  combinent entre eux, avec une catégorie ou un tag, et avec la recherche. Chaque liste compte les documents qui restent avec
  le choix fait dans l'autre. Une liste filtrée suit l'ordre de prise de vue.
- **La recherche connaît le lieu et l'évènement** : « Quiberon 2019 », « photos de Saint-Malo », « mariage Léa ». Les accents
  et les tirets sont facultatifs.
- La date, le lieu et l'évènement s'affichent sur les cartes ; la fiche montre aussi les propositions, marquées « à valider »,
  et la position écrite par l'appareil.

### Corrigé
- Depuis la vue « Dossiers », cliquer une catégorie ou un tag n'affichait rien : la liste s'ouvre maintenant.

### À savoir
- Seules les valeurs **connues** comptent : écrites par l'appareil, validées ou saisies. Une proposition se valide dans
  *Rangement › Plan › Métadonnées*.
- Une recherche s'arrête aux premières photos d'un lieu ; le filtre « Lieu » les donne toutes.
- L'assistant et les questions à l'IA n'utilisent ni ces filtres, ni le lieu des photos.

## [v1.355.0] — 2026-12-21 — Rangement : le lieu des photos

### Ajouté
- **Rangement › Plan › Métadonnées : le lieu des photos.** La commune et le pays viennent, dans l'ordre :
  - de la **position GPS** : retenue d'office ;
  - des **photos voisines** : même dossier, moins de 2 heures d'écart ; à valider ;
  - du **nom du dossier** (« vacances hyeres aout 2007 ») ; à valider.
- Les lieux se valident, se refusent et se corrigent comme les dates, commune par commune, et s'annulent d'un clic.
- **Tout se calcule à la maison** : aucune position ne sort sur internet.

### À savoir
- Si deux communes sont possibles, rien n'est proposé.
- À l'étranger, la ville porte son nom d'origine (« London »), le pays est en français.
- Les photos déjà lues le sont une seconde fois la nuit suivante : il manquait leur heure de prise de vue.
- Aucun fichier n'est modifié. Rien à faire après la mise à jour : les lieux arrivent avec la lecture de nuit (02:30), ou
  tout de suite avec « Lire maintenant ».

## [v1.354.0] — 2026-12-21 — Carte de PC-GAME saturée : IA GECO prend la demande

### Ajouté
- **Relais sur saturation** : quand PC-GAME tourne mais ne peut pas prendre une demande de l'administrateur (discussion,
  rapport, comparatif, regroupement, présentation, synthèse PLAUD), elle part sur IA GECO au lieu d'échouer. La
  suivante essaie de nouveau PC-GAME d'abord ; le bouton reste sur IA LOCAL.
- Une notification le signale (une par heure au plus), et le journal d'activité en garde la raison.

### À savoir
- **Jamais relayés** : les courriers, les transcriptions, les images, un modèle local choisi à la main, les autres
  comptes, les traitements de fond.
- Même interrupteur que la bascule automatique : « Passer automatiquement sur IA GECO quand PC-GAME est arrêté ou
  saturé ». Rien à régler si un modèle GECO est déjà choisi.
- Tant que l'AIGUILLEUR ne refuse pas tout de suite une demande qu'il ne peut pas servir, l'attente avant le relais
  peut aller jusqu'à 5 minutes.

## [v1.353.1] — 2026-12-21 — PLAUD : les textes en boucle d'OpenPlaud se refont

### Corrigé
- **PLAUD** : une transcription en boucle venue d'**OpenPlaud** n'est plus acceptée. S'il existe une version lisible de
  Plaud, elle est prise ; sinon la réunion est transcrite ici, à partir du son. Celles déjà enregistrées portent le
  bouton **Refaire la transcription**, réservé jusqu'ici aux textes faits par Matothèque.
- **Transcription** (PLAUD et sons de la GED) : un morceau en boucle est repris **minute par minute** avant d'être refusé.
  Un passage qui résiste devient « [Passage non transcrit…] » ; le texte n'est refusé que si plus de la moitié du
  morceau est perdue.
- Une longue suite de « ... ... ... » est reconnue comme une boucle.

## [v1.353.0] — 2026-12-21 — Rangement : remplir les métadonnées en masse

### Ajouté
- **Rangement › Plan › Métadonnées : « Remplir en masse… »**. Donne une date (ou une année), une commune, un évènement, des
  étiquettes ou des personnes à tout un dossier, sous-dossiers compris.
- **Un aperçu avant d'écrire** : les fichiers avec leur valeur d'avant et d'après, à décocher si besoin. Le lot s'annule
  d'un clic.
- **Tu choisis ce qui peut être remplacé** : seulement les vides (par défaut), aussi les propositions, ou tout. Ce que tu as
  saisi à la main ne change que si tu coches la case prévue.
- **« Corriger… »** sur chaque ligne de « Voir » : par exemple, donner la bonne année aux seules photos datées de 1980.
- Le cartouche compte aussi les **lieux**.

### À savoir
- Étiquettes et personnes s'**ajoutent** à celles qui existent, et l'IA ne les changera plus sur ces fichiers.
- Une valeur saisie passe devant celle de l'appareil photo. L'aperçu prévient si des photos ne sont pas encore lues, ou
  portent une position GPS.
- Aucun fichier n'est modifié. Rien à faire après la mise à jour.

### Corrigé
- La lecture de nuit ne peut plus échouer si une valeur est saisie au même moment sur les mêmes fichiers.

## [v1.352.0] — 2026-12-21 — Rangement : le cartouche « Métadonnées »

### Ajouté
- **Rangement › Plan : un cartouche « Métadonnées »**, sous « Limiter au dossier ». Pour les photos et les documents du
  dossier affiché, il compte les dates et les évènements connus, proposés, à vérifier et inconnus.
- **Valider en masse** : tout d'un coup, ou dossier par dossier après « Voir ». Une proposition se refuse aussi.
  Le dernier lot s'annule d'un clic ; une valeur changée entre-temps est gardée.
- **Dates à vérifier** : la raison est affichée (« l'appareil dit 1980 : horloge jamais réglée ? »).
- **Les documents proposent une date**, tirée de leur nom, de leur texte ou de leur dossier. Une date de naissance n'est
  jamais retenue.
- « Lire maintenant » lance la lecture du dossier affiché sans attendre la nuit.

### À savoir
- **Aucun fichier n'est modifié** : tout reste dans la base de Matothèque.
- Le cartouche ne montre que les emplacements déclarés dans Rangement. Le partage `photo` n'en est pas un pour l'instant.
- Saisir une valeur à la main (étape 4) et le nom des communes (étape 5) viendront ensuite.
- Rien à faire après la mise à jour.

## [v1.351.2] — 2026-12-21 — Transcriptions : morceaux jamais confondus, boucles signalées

### Corrigé
- **Morceaux d'un long enregistrement** : tous partaient sous le même nom, et le proxy Voxtral reconnaît un envoi à
  son nom, sa taille et son modèle. Deux morceaux de même taille auraient reçu le même texte. Chaque morceau
  porte maintenant un nom tiré de son contenu.
- **Transcription en boucle** : quand l'IA répète sans fin le même passage, le texte est refusé dès le morceau
  fautif au lieu d'être enregistré. PLAUD : la fiche passe en erreur, sans nouvel essai automatique. GED : le
  document apparaît dans les documents en erreur, cause « Transcription en boucle ».

### Ajouté
- PLAUD : une transcription faite par notre IA et déjà enregistrée en boucle est signalée sur sa fiche, avec
  **Refaire la transcription**. L'ancien texte reste tant que le nouveau n'est pas prêt.

### À savoir
- Les fichiers audio de la GED transcrits en boucle avant cette version ne sont pas repris automatiquement.

## [v1.351.1] — 2026-12-21 — Les photos donnent leur date et leur position

### Ajouté
- **Lecture des photos, chaque nuit à 02:30** : la GED relève la date de prise de vue et la position GPS des JPEG et
  des HEIC, en lisant seulement le début de chaque fichier. Aucune photo n'est modifiée ; ni IA, ni carte graphique.
- La date écrite par l'appareil est retenue d'office. À défaut, une date (nom du fichier, nom du dossier) et un
  évènement (nom du dossier) sont **proposés**. Une date douteuse est marquée « à vérifier », avec la raison.
- Une valeur saisie à la main ne sera jamais écrasée. Un fichier changé ou déplacé est relu.

### À savoir
- **Rien à l'écran pour l'instant** : le cartouche « Métadonnées » (étape 3) montrera ces valeurs et les fera valider.
- Les positions sont gardées ; le nom de la commune viendra à l'étape 5, sans internet.
- Rien à faire après la mise à jour. Pour couper la lecture : réglage `photos_lecture_plafond` à 0.
- Le numéro 1.351.0 n'a jamais été mis en service (publication croisée avec la 1.350.1).

## [v1.350.1] — 2026-12-21 — Tâches : le bandeau rouge ne compte que ce qui est encore en échec

### Corrigé
- Menu **Tâches** : le bandeau rouge comptait chaque essai raté. Une seule note reMarkable relancée toutes les
  30 minutes pendant une panne affichait « 45 échecs », encore visibles une fois la note lue. Un même travail compte
  désormais **une fois**, et ne compte plus dès qu'il a **réussi**. Texte : « 1 tâche toujours en échec (24 h) ».
- Les journaux, eux, gardent tous les essais.

## [v1.350.0] — 2026-12-21 — PLAUD : la fiche de réunion, comme sur Plaud

### Ajouté
- **Nommer les interlocuteurs** d'un enregistrement PLAUD : dans la fiche, un prénom en face de chaque voix
  (« Participant 1 »…). Les noms remplacent les étiquettes partout : transcription, résumé, points clés, synthèse,
  document de la GED et PDF. Ils se vident si la transcription est refaite à la source.
- **Synthèse de réunion par l'IA**, à la manière des comptes rendus Plaud : accroche, **chiffres clés** en tuiles,
  thèmes en quelques points, **décisions et suites**. Chaque point renvoie, par un numéro cliquable, au passage de la
  transcription dont il vient ; un chiffre absent de la transcription est marqué **« à vérifier »**. Les longues
  réunions sont lues par parties. Une transcription modifiée rend la synthèse « dépassée » ; **Refaire la synthèse**
  la remplace. Suit le bouton **IA LOCAL | IA GECO** (avec GECO, la transcription entière part chez GECO).
- **Fiche PDF** : bouton **PDF** dans la fiche — titre, date, durée, synthèse, actions, interlocuteurs et transcription
  numérotée par prise de parole. Produite par Matothèque, sans ressource extérieure.
- La transcription s'affiche par **prises de parole numérotées**, les mêmes numéros que dans la synthèse et le PDF.

### Corrigé
- **Transcription par IA GECO en « 504 Gateway Time-out »** : le son partait en morceaux de 10 minutes, que le proxy de
  GECO coupe vers 90 secondes. Vers GECO, les morceaux font désormais **2 minutes** ; en local rien ne change.

### Refus assumés
- La synthèse n'est **jamais** lancée toute seule : un clic par réunion, et pas de bouton sous 200 caractères de
  transcription. Un nom d'interlocuteur ne peut pas contenir de crochets (ils délimitent les étiquettes).

## [v1.349.0] — 2026-12-21 — Dossiers : le type « Site »

### Ajouté
- **Type de ressource « Site »** pour les blogs et sites web : proposé dans le formulaire d'une ressource,
  reconnu à l'import d'un texte et par le résumé IA. Les fiches « Employer chez soi » l'utilisaient déjà
  sans qu'il existe dans la liste : elles s'affichaient « site », et le formulaire montrait « Podcast ».

## [v1.348.1] — 2026-12-21 — Un lien vers l'aide dans le réglage IA GECO

### Ajouté
- *Paramètres › Services & modèles IA*, sous « Modèle GECO utilisé » : lien **« Comment ça marche ? »** vers la
  page d'aide du wiki (bascule automatique, ce qui part chez GECO, garde-fous). Absent si aucun wiki n'est réglé.

## [v1.348.0] — 2026-12-19 — PC-GAME arrêté : IA GECO prend le relais tout seul

### Ajouté
- **Bascule automatique sur IA GECO** : quand l'IA locale (PC-GAME) ne répond plus pendant ~40 s (deux
  relevés de l'AIGUILLEUR), les demandes interactives de l'administrateur partent sur IA GECO ; retour à
  l'IA locale dès que PC-GAME répond de nouveau. Une notification à chaque bascule et à chaque retour.
- Le bouton **IA LOCAL | IA GECO** reste allumé sur IA GECO pendant la bascule, avec le repère « auto » et
  l'heure dans son infobulle. Cliquer « IA LOCAL » l'arrête jusqu'au prochain retour de PC-GAME.
- Voyant des services : Ollama et la Transcription servis par IA GECO portent une **pastille « IA GECO »**
  au lieu du rouge (« PC-GAME arrêté — relayé par IA GECO depuis HH:MM »). Le rouge reste si GECO ne
  répond pas non plus.
- Réglage *Paramètres › Services & modèles IA* : « Passer automatiquement sur IA GECO quand PC-GAME est
  arrêté » (activé par défaut).

### Inchangé (verrous)
- Administrateur seul, demandes interactives seules ; l'indexation, l'enrichissement et les embeddings
  attendent PC-GAME. La transcription automatique des enregistrements reste locale.

### Pourquoi c'était rouge malgré l'AIGUILLEUR
- Le `/status` de l'AIGUILLEUR décrit l'Ollama de PC-GAME : éteint, il dit « indisponible », à juste titre.
  La bascule vers GECO est une décision de Matothèque, désormais prise toute seule.

### Étapes applicatives (Thomas)
- Aucune si un **modèle GECO** est déjà choisi dans les Paramètres (sinon : le choisir, la bascule
  automatique en a besoin).

---

## [v1.347.0] — 2026-12-19 — Nouveautés, Découvrir et Veille de lycostorrent dans Matothèque

### Ajouté
- **Téléchargements › Nouveautés** : les rubriques de lycostorrent (films, séries, musique…), les torrents de
  chaque titre, « Déjà dans Plex », et l'envoi au client torrent.
- **Téléchargements › Découvrir** : films et séries du moment en cartes, leurs torrents, la fiche détaillée
  (après confirmation : lycostorrent interroge un site de cinéma).
- **Téléchargements › Veille** : les veilles et leurs propositions ; « Vérifier maintenant » (confirmé),
  pause et reprise, envoi d'une proposition au clic. Rien ne part tout seul (D4).

### Modifié
- L'envoi d'un torrent repose sur un identifiant calculé par Matothèque (indexeur + guid) : deux indexeurs ne
  se confondent plus, et un doute arrête l'envoi (« ambigu, relancez la lecture »). Vaut aussi pour la Recherche.
- Les pages « Voir » ne sont plus montrées si leur adresse contient un identifiant ou une clé.
- « Renvoyer malgré tout » remplace « Réessayer l'envoi » quand l'envoi a peut-être abouti.
- « Envoyé à … » reste affiché en changeant d'onglet ou en rouvrant une fiche.

### Refus assumés
- Pas d'affiches de films : le navigateur les chargerait depuis Internet.
- Créer ou modifier une veille se fait dans lycostorrent (bouton « Ouvrir lycostorrent »).

### Étapes applicatives (Thomas)
1. lycostorrent doit être en **0.74.0** ou plus (fait le 17/12/2026).
2. **Générer la clé d'API** dans lycostorrent (Paramètres › API › « Générer une clé ») et la saisir dans
   Matothèque (Paramètres › Intégrations › Recherche de médias), puis **Tester**. Sans elle, rien ne marche.

---

## [v1.346.1] — 2026-12-16 — lycostorrent : lire ses réponses telles qu'il les envoie

### Corrigé
- **Recherche et envoi lycostorrent** : lycostorrent emballe toutes ses réponses (`{"ok": true, "data": …}`), ce
  que Matothèque ne lisait pas. Avec la vraie clé, **Tester**, la recherche et l'envoi auraient tous répondu
  « Réponse de lycostorrent inattendue ». Les faux lycostorrent des tests et du banc reprennent désormais
  cette forme (sans la correction, 36 tests échouent). Une réponse non emballée reste lue.

---

## [v1.346.0] — 2026-12-16 — Recette des Téléchargements et aide

### Ajouté
- **Aide « Téléchargements : SeedMover et lycostorrent »** (`docs/aide/telechargements.md`), publiée dans le
  wiki (Matothèque › Utilisation) : suivre les transferts, les règles, la cloche, chercher, envoyer, réglages
  et messages d'erreur.
- **Banc de bout en bout** `scripts/e2e-telechargements/` : pile jetable avec un faux SeedMover et un faux
  lycostorrent, 56 contrôles (sessions et CSRF, relève vers la cloche sans doublon, recherche sans adulte,
  envoi côté serveur, expirations). Aucun défaut trouvé.

### Modifié
- Le sous-titre de l'onglet Recherche ne dit plus que l'envoi « viendra ensuite ».

### Étapes applicatives (Thomas)
- Aucune nouvelle. Reste l'**essai réel** sur SeedMover et lycostorrent (réglages de la v1.344.0).

---

## [v1.345.0] — 2026-12-16 — Envoyer un résultat au client torrent

### Ajouté
- **Téléchargements › Recherche › Envoyer** : chaque résultat s'envoie au client torrent de lycostorrent
  (choix du client, catégorie facultative). Le téléchargement sort sur Internet : Matothèque le demande
  d'abord. La ligne affiche ensuite « Envoyé à … ».
- Le lien de téléchargement ne passe jamais par le navigateur : Matothèque relit le résultat chez
  lycostorrent et le transmet elle-même (un lien d'indexeur peut contenir sa clé d'API).

### Refus assumés
- Une recherche de plus de 15 minutes a expiré chez lycostorrent : il faut la relancer avant d'envoyer.
- Si lycostorrent ne répond pas à temps pendant un envoi, l'écran dit que l'envoi a **peut-être** abouti :
  vérifier le client torrent avant de réessayer, pour éviter un doublon.
- Nouveautés, Découvrir et Veille ne sont pas encore là : lycostorrent ne les ouvre pas encore à la clé
  d'API de Matothèque.

### Étapes applicatives (Thomas)
- Aucune nouvelle : celles de la v1.344.0 suffisent (clé `LYCO_API_KEY`, réglage dans Paramètres). Au moins
  un client torrent doit être configuré et activé dans lycostorrent.

---

## [v1.344.0] — 2026-12-16 — Chercher un film ou une série depuis Matothèque

### Ajouté
- **Téléchargements › Recherche** : chercher un film, une série, de la musique, un jeu ou une application sur
  les indexeurs de **lycostorrent**, sans quitter Matothèque. Catégorie, choix des trackers, résultats triés
  par sources, taille, date, lien « Voir ». La recherche fait sortir lycostorrent sur Internet : Matothèque
  le demande d'abord (confirmation habituelle).
- **« Déjà dans Plex »** sur les films que vous avez déjà, **« Série dans Plex »** sur les séries présentes
  (la saison n'est pas vérifiée). Matothèque garde la liste des titres de Plex et la relit au plus toutes les
  6 heures, en arrière-plan.
- **Paramètres › Intégrations › Recherche de médias — lycostorrent** : adresse et clé d'API (chiffrée, jamais
  réaffichée), bouton Tester (nombre de trackers interrogeables). Réservé à l'administrateur.

### Refus assumés
- Le contenu pour adultes n'est jamais demandé ni affiché.
- Pas encore d'envoi au client torrent, ni de Nouveautés ni de Veille : c'est la prochaine étape.
- Juste après un redémarrage, le repérage Plex met quelques minutes à se préparer (une note le dit).

### Étapes applicatives (Thomas)
1. Dans **lycostorrent** : définir `LYCO_API_KEY` (une longue chaîne aléatoire) dans son environnement, puis
   le redémarrer. Sans elle, lycostorrent refuse tout appel de Matothèque.
2. Dans **Matothèque** : Paramètres › Intégrations › Recherche de médias — adresse `http://192.168.42.83:5002`
   et la même clé, puis Enregistrer.
3. Plex doit déjà être réglé dans Matothèque pour voir les badges « Déjà dans Plex ».

---

## [v1.343.3] — 2026-12-16 — Des flocons un peu plus gros

### Modifié
- **Les flocons de neige de la barre du haut sont un peu plus gros** : 6 à 9 pixels (contre 4 à 7), toujours
  de tailles variées. Les confettis ne changent pas.

---

## [v1.343.2] — 2026-12-16 — Une neige plus douce

### Modifié
- **La neige tombe plus lentement dans la barre du haut** : chaque flocon met 8 à 12 secondes à la traverser
  (contre 3 à 6 auparavant), chacun à sa vitesse. Les confettis du Jour de l'an et de Mardi gras suivent le
  même rythme.

---

## [v1.343.1] — 2026-12-16 — La neige reste dans la barre

### Modifié
- **La neige et les confettis tombent seulement dans la barre du haut**, plus par-dessus toutes les pages. Le
  réglage s'intitule désormais « Neige à Noël, confettis au Jour de l'an et à Mardi gras, dans la barre du
  haut ».

### Refus assumés
- Avec le menu sur le côté (pas de barre du haut), il n'y a plus ni neige ni confettis.

---

## [v1.343.0] — 2026-12-16 — Une scène pour chaque fête

### Ajouté
- **Les trois dernières fêtes ont leur scène dans la barre** :
  - **Épiphanie** : les trois rois mages traversent la barre, couronne en tête, guidés par une étoile qui
    scintille ;
  - **Chandeleur** : une poêle fait sauter une crêpe, qui se retourne en l'air et retombe ;
  - **rentrée** : un avion en papier traverse la barre en ondulant, suivi d'une traînée en pointillés.
- Chaque fête décorée a désormais sa scène. Mêmes règles que les autres : moment tiré au hasard, aucun clic
  capté, réglage « Scènes animées dans la barre » dans Paramètres › Apparence, et rien ne bouge si
  l'ordinateur demande de réduire les animations.

---

## [v1.342.0] — 2026-12-16 — Un char de carnaval pour Mardi gras

### Ajouté
- **À Mardi gras, un char de carnaval traverse la barre de temps en temps** : un grand masque violet et or à
  plumes, une jupe à franges, des serpentins, des roues qui tournent et une traînée de confettis. Comme les
  autres scènes : à un moment tiré au hasard, sans gêner les clics, réglage « Scènes animées dans la barre »
  dans Paramètres › Apparence, et rien ne bouge si l'ordinateur demande de réduire les animations.

---

## [v1.341.0] — 2026-12-16 — Un feu d'artifice pour le Jour de l'an

### Ajouté
- **Au Jour de l'an, un feu d'artifice éclate de temps en temps dans la barre** : trois fusées montent l'une
  après l'autre et s'ouvrent en gerbes rose, bleue et verte, piquées d'or. Comme les autres scènes : à un
  moment tiré au hasard, sans gêner les clics, réglage « Scènes animées dans la barre » dans Paramètres ›
  Apparence, et rien ne bouge si l'ordinateur demande de réduire les animations.

---

## [v1.340.1] — 2026-12-16 — Des scènes plus légères à animer

### Corrigé
- **Les scènes qui traversent la barre (traîneau, chauve-souris, cloche, avion) glissent désormais sans
  recalculer la page à chaque image** : le navigateur les anime comme une simple image qui se déplace. Le
  trajet et la durée ne changent pas ; l'ordinateur travaille moins pendant leur passage.

---

## [v1.340.0] — 2026-12-16 — Une barre plus festive

### Modifié
- **Les frises sont devenues de vraies guirlandes qui pendent sur le bas de la barre**, au lieu d'une bande
  grise en dessous : à Noël, branches de sapin en festons, nœuds rouges, boules rouges et dorées, petites
  lumières ; les huit autres thèmes sont refaits dans le même esprit (fanions, lampions, toiles d'araignée…).
  La guirlande laisse passer les clics.
- **La zone de droite de la barre n'a plus de cadre blanc** : elle se fond dans la couleur du thème, chaque
  bouton (tâches, mails, cloche, services, compte) dans un petit carré translucide, l'écriture plus petite.
  À Noël, l'avatar porte un bonnet de Père Noël. Téléphone et menu latéral : inchangés.

### Ajouté
- **Des scènes animées traversent la barre de temps en temps**, à un moment tiré au hasard : le Père Noël sur
  son traîneau, une bataille de boules de neige ; une chauve-souris à Halloween, une cloche à Pâques, un avion
  à banderole l'été. Réglage « Scènes animées dans la barre » dans Paramètres › Apparence, activé par défaut.
- Quand la neige ou les confettis sont activés, ils tombent aussi dans la barre elle-même.

### Refus assumés
- Rien ne bouge si l'ordinateur demande de réduire les animations, ni quand l'onglet est en arrière-plan.
- Pas de scène pour le Jour de l'an, l'Épiphanie, la Chandeleur, Mardi gras ni la rentrée : la guirlande suffit.

---

## [v1.339.0] — 2026-12-16 — Les téléchargements dans la cloche

### Ajouté
- **La cloche prévient quand un téléchargement de SeedMover se termine ou échoue.** Matothèque relit
  SeedMover toutes les 5 minutes (lecture seule) : une notification « 3 téléchargements terminés » avec
  les noms, une autre pour les échecs avec leur raison ; un clic ouvre la page Téléchargements. Chaque
  transfert n'est signalé qu'une fois.
- Deux alertes réglables séparément dans vos préférences de notification : « Téléchargements terminés »
  et « Téléchargements en échec » (administrateurs).

### Refus assumés
- À la première relève, l'historique existant n'est pas déversé dans la cloche : seuls les transferts qui
  finissent ensuite sont signalés.
- Un transfert annulé n'est pas signalé : quelqu'un l'a annulé.
- SeedMover éteint : rien, sans bruit. Mot de passe refusé : la relève s'arrête au lieu d'insister (SeedMover
  bloque au-delà de 5 connexions par minute) ; « Tester » dans les Paramètres la relance.

---

## [v1.338.0] — 2026-12-16 — Piloter SeedMover depuis Matothèque

### Ajouté
- **Page Téléchargements : agir sans ouvrir SeedMover.**
  - Mettre la file en pause ou la reprendre ; annuler un transfert (avec confirmation : ce qui est déjà copié reste).
  - Mettre une règle en marche ou l'arrêter d'un interrupteur.
  - **Essai à blanc** : ce que la règle prendrait aujourd'hui et où chaque élément irait, sans rien copier.
  - **Lancer maintenant** : bilan « N ajoutés à la file sur M trouvés ».
- **Créer, modifier et supprimer une règle.** La destination ne se tape plus : elle se choisit parmi les
  dossiers du **plan de classement** du Rangement visibles depuis la connexion de SeedMover choisie, et
  Matothèque calcule le chemin. Une règle créée part **arrêtée**, pour passer d'abord par l'essai à blanc.

### Refus assumés
- L'essai à blanc et « Lancer maintenant » font lister la seedbox par SeedMover : ils passent par la fenêtre
  de sortie internet de Matothèque, comme toute action qui sort.
- Un dossier du plan n'est proposé que si la racine de la connexion de SeedMover le montre vraiment (racine
  « / », « /volume1 » ou le partage lui-même) : Matothèque ne devine pas un montage.
- Supprimer une règle fait oublier à SeedMover ce qu'elle a déjà récupéré ; rien n'est effacé sur le NAS.

---

## [v1.337.0] — 2026-12-16 — Les téléchargements de SeedMover dans Matothèque

### Ajouté
- **Page Téléchargements** (menu Intégrations, administrateur) : les transferts de SeedMover (seedbox → NAS)
  en cours avec leur progression, les règles de récupération, les derniers transferts et leurs échecs, les
  connexions de SeedMover. Relue toutes les 5 secondes quand un transfert tourne, sinon chaque minute. Si
  SeedMover ne répond pas, la page le dit et garde la dernière lecture. Bouton « Ouvrir SeedMover » pour le reste.
- **Paramètres › Intégrations › Téléchargements — SeedMover** : adresse sur le réseau local, compte et mot
  de passe (chiffré, jamais réaffiché, redemandé si l'adresse ou le compte change), bouton « Tester ».
  Matothèque est **cliente** de SeedMover : elle passe par son API, comme son écran, et n'en reprend pas le code.

### Refus assumés
- Lecture seule pour l'instant : pause, annulation et règles arrivent à l'étape suivante du plan.
- Matothèque ne parle à SeedMover que sur le réseau local ; elle garde la session ouverte pour respecter sa
  limite de 5 connexions par minute.

### Étapes applicatives
- Régler SeedMover dans Paramètres › Intégrations › Téléchargements (adresse `http://192.168.42.83:8780`).
  De préférence avec un compte SeedMover créé pour Matothèque.

---

## [v1.336.1] — 2026-12-16 — Une barre du haut plus simple

### Modifié
- **La barre du haut tient sur une ligne**, même sur un écran large avec le menu en haut.
- **Un seul voyant « Services »** remplace les quatre pastilles (lecture des documents, IA, antivirus,
  transcription) : il reste discret quand tout va bien, et dit en clair ce qui ne va pas (« Ollama en
  panne », « 2 services en panne »). Un clic donne le détail de chaque service et un lien vers
  Paramètres › Services et modèles IA.
- **Un seul menu du compte** (initiale + nom) regroupe : thème sombre ou clair, Apparence, menu à gauche
  ou en haut, Mes clés d'accès, Se déconnecter.
- Avec le menu en haut, les boutons Précédent / Suivant / Actualiser et le second « relever les mails »
  disparaissent de la barre : ils doublaient ceux du navigateur et de la page Mails.

---

## [v1.336.0] — 2026-12-15 — Le menu en haut et les thèmes des saisons

### Ajouté
- **Le menu passe en haut** : une barre avec un menu déroulant par rubrique (au clavier : flèches, Échap) ;
  le bouton en forme de panneau remet l'ancien menu à gauche. Sur téléphone, le menu reste dans le tiroir ☰.
- **Thèmes des saisons et des fêtes** : couleurs et petite frise sous la barre pour Noël, le Jour de l'an,
  l'Épiphanie, la Chandeleur, Mardi gras, Pâques, l'été, la rentrée et Halloween ; le bleu habituel le reste
  du temps. Les dates de Mardi gras et de Pâques sont calculées chaque année.
- **Écran Apparence** (menu du compte › palette, ou Paramètres › Système › Apparence) : menu en haut ou à
  gauche, suivre le calendrier ou garder un thème, dates de chaque thème modifiables, frise, neige et
  confettis en option. Les réglages suivent chaque personne d'un appareil à l'autre ; un administrateur
  peut en faire le défaut de la maison.
- **Chaque nuit à 23 h 30, l'IA locale choisit le thème du lendemain** parmi une courte liste (le calendrier
  et les fêtes toutes proches). Elle ne reçoit que la date ; quand un seul thème est possible, elle n'est pas
  appelée. Si elle ne répond pas, le calendrier décide.

### Limites
- Neige et confettis sont désactivés par défaut, et jamais affichés si l'ordinateur demande moins
  d'animations. La frise ne s'affiche pas sur téléphone.
- L'IA ne peut pas « éteindre » une fête en cours : elle tranche seulement entre fêtes voisines.

### Étapes applicatives
- Aucune : la table `apparence_utilisateur` se crée au démarrage. Le thème de Noël s'affiche dès le
  déploiement. Aide à publier au wiki : `docs/aide/apparence.md`.

## [v1.335.0] — 2026-12-14 — Un document lu à voix haute

### Ajouté
- **🔊 « Lire à voix haute »** dans l'aperçu d'un document (PDF, Word, Excel, texte…), à côté de « Copier le chemin ».
  L'appareil est celui déjà choisi pour le chat ; même confirmation quand la voix n'est pas connue comme locale.
- Les phrases coupées au bord d'une page PDF sont recollées, et les mots coupés par un tiret aussi.
- Un document sans texte (photo, scan pas encore lu) le dit au lieu de se taire.

### Limites
- C'est le texte extrait qui est lu, du début, sur environ 3 min 30 (3 000 caractères) ; la voix annonce que la suite
  est à l'écran.

### Corrigé
- Dans l'aperçu, la touche Échap ferme une seule fenêtre à la fois.

## [v1.334.1] — 2026-12-14 — « La carte graphique est occupée »

### Corrigé
- **Proposer une correction** d'une note : quand la carte graphique est prise par un jeu ou une autre tâche, l'écran le
  dit au bout de **90 secondes** (« La carte graphique est occupée… Réessaie plus tard. »). Avant, il fallait attendre
  deux fois 5 minutes pour lire « échec ». Dès que l'IA commence à répondre, cette limite ne joue plus.
- Les autres tâches de l'IA (rapport, présentation…) qui finissent sans réponse affichent une phrase claire à la place
  d'une erreur technique. Leur durée d'attente ne change pas.
- Les messages d'erreur restent affichés **12 secondes** (au lieu de 4) : on a le temps de les voir.

## [v1.334.0] — 2026-12-14 — Les réponses de l'IA, à voix haute

### Ajouté
- Un bouton **🔊 « Lire à voix haute »** sous les réponses du chat, sous les réponses de la GED (« Poser une question »)
  et dans le rendu d'un rapport. Au premier clic, on choisit l'appareil parmi ceux de Home Assistant (assistant vocal
  ou enceinte) ; le choix est retenu pour chaque compte, la petite flèche permet d'en changer.
- Le texte est préparé pour l'oreille : ni dièses, ni astérisques, ni adresses épelées ; un tableau ou un extrait de
  code est annoncé « à l'écran ». Au-delà de 3 000 caractères (environ 3 min 30), la lecture s'arrête et le dit.
- « Arrêter » sur une enceinte. Home Assistant ne permet pas d'interrompre l'annonce d'un assistant vocal.

### Confidentialité
- Une voix qui n'est pas connue comme installée à la maison (Google, Nabu Casa, ou la voix d'un assistant vocal, que
  Matothèque ne peut pas connaître) demande une **confirmation à chaque lecture**, sauf si on la déclare « installée
  chez moi ». Le texte lu n'est jamais écrit dans les journaux. Bouton absent des comptes enfant.

### Corrigé
- Sur petit écran, la barre d'outils d'un rapport passe à la ligne au lieu de cacher ses onglets.

### Étapes applicatives
- Home Assistant doit être relié (Paramètres › Maison — diffusion) et connaître l'appareil ; sinon le bouton n'apparaît
  pas, ou l'appareil manque dans la liste.
- Pour une enceinte, Home Assistant a besoin d'une voix (`tts.*`) : Piper fonctionne sans Internet.

---

## [v1.333.3] — 2026-12-14 — Des boutons à la taille du doigt

### Corrigé
- Sur téléphone et tablette tactile, **boutons, listes et champs font au moins 40 px de haut** (24 à 30 avant).
  Interrupteurs et ronds des tâches gardent leur forme : seule la zone qui répond au doigt s'agrandit.
- L'en-tête reste sur une ligne à 360 px de large tant qu'aucun service n'est en panne.
- Sur ordinateur, rien ne change.

### Étapes applicatives
- Aucune.

---

## [v1.333.2] — 2026-12-14 — « Abandonner ce mail ? »

### Corrigé
- **Un mail commencé ne se perd plus d'un geste** : la croix, « Annuler », Échap, un clic à côté et le « retour » du
  téléphone demandent « Abandonner ce mail ? ». Si rien n'a été écrit, la fenêtre se ferme sans question.

### Étapes applicatives
- Aucune.

---

## [v1.333.1] — 2026-12-14 — Le geste « retour » du téléphone

### Corrigé
- Sur téléphone et tablette, **« retour » ferme ce qui est ouvert** (fenêtre, mail, contact, fiche, menu) au lieu de
  quitter la page. Il quitte la page quand il n'y a plus rien à fermer.
- Sur ordinateur, le bouton « précédent » garde son effet habituel.

### Étapes applicatives
- Aucune.

---

## [v1.333.0] — 2026-12-14 — Matothèque sur téléphone

### Modifié
- **Mails** : la liste occupe toute la page (un seul mail était visible) ; le mail ouvert prend l'écran, avec
  « ← Mes mails » pour revenir. Les compteurs défilent sur une ligne, les actions secondaires deviennent des icônes.
- **Contacts** et **fiche d'un document** : même principe, en plein écran.
- **Agenda** : le mois montre un point par rendez-vous et toucher un jour l'ouvre ; la semaine devient une liste.
- **En-tête** : une seule ligne. Thème, clés d'accès et déconnexion sont derrière l'icône du compte, et seuls les
  services en panne s'affichent. Sur tablette, les boutons de gauche ne sont plus coupés.
- **GED** : le champ de recherche prend toute la largeur. **Wiki › Publier** : le formulaire passe avant l'arborescence.
- **Paramètres** (Maintenance, Services, Wiki) : plus aucun bouton hors de l'écran.

### Corrigé
- Fenêtre « Nouveau mail » : les champs sortaient de la fenêtre sur téléphone.
- Les liens « Mes agendas » et « Agendas et contacts » ouvraient le sommaire des Paramètres au lieu de la section.

### À savoir
- Sur ordinateur, seules les marges de Mails, Contacts et Agenda changent : ces pages ne touchent plus les bords.
- Le geste « retour » du téléphone quitte la page : pour fermer un mail ou une fiche, utiliser la flèche ou la croix.

### Étapes applicatives
- Aucune.

---

## [v1.332.0] — 2026-12-14 — Envoyer un document sur la reMarkable

### Ajouté
- **Fiche d'un document (PDF ou EPUB) › « Envoyer sur la reMarkable »**, pour l'administrateur. Après confirmation, le
  document est copié par le Wi-Fi de la maison, puis l'écran de la tablette se recharge. Il arrive dans « Mes fichiers ».

### Choix assumés
- C'est la seule écriture sur la tablette : elle ajoute un document, sans jamais remplacer ni effacer, et ne part jamais
  seule. Un document déjà présent n'est pas renvoyé, ses annotations restent intactes.
- Si la tablette est reliée à un compte reMarkable, elle enverra elle-même le document dans ce cloud : la confirmation
  le dit.
- 100 Mo au plus ; un PDF protégé par un mot de passe est refusé.

### Étapes applicatives
- Aucune si la tablette est déjà réglée et testée.

---

## [v1.331.0] — 2026-12-14 — Ranger d'après la catégorie des documents

### Ajouté
- **Rangement › Plan de classement › Règles : « Catégorie GED »**. Exemple : tout ce que la GED a classé *facture* va dans
  `10-ADMINISTRATIF`. La catégorie se choisit dans la liste. Comme les autres règles, elle ne fait que proposer.

### Choix assumés
- Un dossier part entier : il suit la règle seulement si 80 % de ses documents ont cette catégorie, avec 3 documents au
  moins. Un dossier mélangé est laissé aux autres règles, à l'IA ou à vous.

### Retiré
- L'ancienne API `/api/organize/*` (écran retiré en v1.177.1) : les règles par catégorie la remplacent. La table
  `reorg_plan` et ses lignes sont gardées.

### Étapes applicatives
- Facultatif : créer les règles voulues, puis relancer un calcul.

---

## [v1.330.1] — 2026-12-14 — reMarkable : dire quand l'accès par le Wi-Fi est coupé

### Corrigé
- **« Tester »** disait de réveiller la tablette alors qu'elle était bien là et refusait la connexion : les versions
  récentes coupent l'accès SSH par le Wi-Fi. Le message donne maintenant la commande à lancer une fois en USB.
- La synchronisation automatique l'affiche aussi, et reprend seule dès que l'accès est rouvert.

### Documentation
- Aide « Les notes de la tablette reMarkable » et écran de réglage : l'étape USB est décrite.

### Étapes applicatives
- Aucune.

---

## [v1.330.0] — 2026-12-14 — Les copies sur disque, dossier par dossier

### Ajouté
- **Doublons › Copies sur disque › « Par dossier »** : quels emplacements, puis quels dossiers, concentrent des fichiers
  présents en plusieurs exemplaires. Au bout, chaque fichier dit où sont ses autres copies.

### Choix assumés
- Chaque exemplaire compte là où il se trouve : le volume affiché n'est pas la place à gagner (elle reste en haut de
  page), puisque rien ne dit quel exemplaire sera gardé.
- Lecture seule, depuis l'inventaire : rien n'est lu sur le NAS, rien n'est déplacé.

### Étapes applicatives
- Aucune.

---

## [v1.329.0] — 2026-12-14 — Être prévenu de ses alertes par mail

### Ajouté
- **« Me prévenir aussi par mail, une fois par jour »** dans cloche › Régler mes alertes : à l'heure choisie, un mail
  signale les alertes non lues apparues depuis le précédent. Rien de nouveau : pas de mail.
- Si l'envoi échoue, le motif s'affiche au même endroit ; les alertes partent dans le mail du lendemain.

### Choix assumés
- **Éteint par défaut**, et chacun ne règle que le sien. Il faut une adresse confirmée (v1.325.0).
- Ce mail sort du foyer : il dit combien d'alertes et de quel genre, **jamais** un nom de document, de dossier ou de
  rendez-vous.
- Un mail par jour au plus, même si le premier envoi a échoué. Contrôle chaque heure : « vers 8 h », pas 8 h pile.
- Pas de webhook : le mail, la cloche et les notifications Windows couvrent le besoin.

### Étapes applicatives
- Paramètres › Authentification › 4 : choisir la boîte d'envoi et activer la connexion par mail.
- Puis chacun : icône d'empreinte › Connexion par mail (confirmer son adresse), et cloche › Régler mes alertes.

---

## [v1.328.0] — 2026-12-13 — « Voix plus claire » à l'écoute d'une réunion

### Ajouté
- **Bouton « Voix plus claire »** sous le lecteur d'un enregistrement PLAUD : remonte les voix faibles ou étouffées.
  Éteint par défaut, retenu par le navigateur. Le fichier et la transcription ne changent pas.

### Choix assumés
- Le souffle des passages faibles remonte avec la voix. Les aigus absents du fichier ne peuvent pas être recréés.

### Étapes applicatives
- Aucune.

---

## [v1.327.0] — 2026-12-13 — Transcrire une réunion PLAUD avec IA GECO

### Ajouté
- **« Transcrire maintenant » suit le bouton IA LOCAL | IA GECO** de l'en-tête, et dit lequel des deux va travailler.
  Revenir sur IA LOCAL arrête l'envoi à la partie suivante. Chaque envoi est inscrit au journal d'activité.

### Corrigé
- **Réunions longues** : le son est découpé en parties de 10 minutes environ. Une réunion de 81 minutes dépassait le
  délai de 30 minutes et échouait.
- **Type du son** : les enregistrements Plaud nommés « .mp3 » sont souvent de l'Ogg ; le navigateur reçoit le vrai type.
- Une erreur dans les journaux à chaque écoute interrompue.

### Choix assumés
- La transcription automatique (au bout de 30 minutes) reste locale, même avec IA GECO activée. Si GECO échoue, l'IA
  locale reprend la main 30 minutes plus tard.
- Une transcription existante n'est jamais refaite.
- La coupe tombe à heure fixe : un mot peut être abîmé entre deux parties.

### Étapes applicatives
- AIGUILLEUR › administration : ajouter `ged-local` au réglage `projets_transcription_geco` (aujourd'hui : `ha`).

---

## [v1.326.0] — 2026-12-13 — Les réunions PLAUD arrivent dans la GED

### Ajouté
- **Page PLAUD** (menu Documents, administrateur) : les enregistrements reçus par OpenPlaud, avec résumé, points clés,
  actions, transcription, recherche et lecteur audio.
- **Un enregistrement = un document de la GED** (catégorie « réunion »), trouvable par ce qui s'y est dit. Une correction
  faite dans OpenPlaud met à jour le même document.
- **Les actions deviennent des tâches d'un clic**, dans la liste par défaut, avec le lien vers le document. Une action
  traitée ou écartée n'est plus proposée.
- **Sans transcription**, Voxtral s'en charge en local au bout de 30 minutes, ou tout de suite sur demande.

### Choix assumés
- Matothèque ne parle qu'à OpenPlaud, sur le réseau local, en lecture. Le son n'est jamais gardé dans la GED.
- Visible de l'administrateur seul : un partage par catégorie ne montre jamais un enregistrement, seul un partage du
  document lui-même le fait.
- Les tâches PLAUD n'utilisent que l'IA locale. Une question posée à la main avec IA GECO y envoie en revanche les passages
  utiles, comme pour tout document.
- Supprimé dans OpenPlaud = gardé ici, avec « supprimé à la source ».

### Étapes applicatives
- Dans OpenPlaud : créer une clé d'API en lecture seule.
- Paramètres › Intégrations › PLAUD : saisir l'adresse et la clé, **Enregistrer**, **Tester**, puis **Synchroniser** depuis
  la page PLAUD. Sans cette clé, la page reste vide.

## [v1.325.0] — 2026-12-13 — Se connecter par un lien reçu par mail

### Ajouté
- **« Recevoir un lien de connexion par mail »** sur l'écran de connexion : une entrée de secours quand le SSO du NAS
  échoue. Le lien sert une seule fois, pendant 15 minutes, et se confirme d'un clic.
- Chacun enregistre **sa propre** adresse (icône d'empreinte › Connexion par mail), confirmée par un code reçu.
- Paramètres › Authentification › 4 : l'administrateur allume l'option, choisit la boîte d'envoi parmi les siennes,
  et peut retirer l'adresse d'une personne.

### Corrigé
- **« Le service de connexion a refusé l'échange »** : le SSO du NAS refuse parfois une connexion valable (5 fois entre
  le 26/11 et le 13/12 ; l'essai suivant passait). Matothèque recommence maintenant toute seule, deux fois au plus, et
  le motif donné par le NAS est écrit dans les journaux.

### Choix assumés
- Option **éteinte par défaut**. Qui lit la boîte mail du destinataire, ou les messages envoyés de la boîte d'envoi,
  peut se servir d'un lien encore valable.
- Un administrateur ne peut pas saisir l'adresse d'un autre : il pourrait ouvrir sa session.
- Le NAS reste l'autorité : une connexion par le NAS dans les 30 derniers jours est exigée.
- La réponse est la même que l'adresse soit connue ou non ; les demandes sont limitées par adresse IP et par personne.

### Étapes applicatives
- Paramètres › Authentification › 4 : choisir la boîte d'envoi (avec un serveur SMTP réglé) et activer.
- Puis chaque personne enregistre son adresse, dans les 15 minutes qui suivent une connexion par le NAS.

## [v1.324.0] — 2026-12-13 — reMarkable : les pages « à vérifier »

### Ajouté
- **Chaque page lue est contrôlée par un second modèle local** (celui des rapports s’il voit les images, sinon un autre modèle de vision installé). Si les deux
  lectures s'accordent sur moins de 80 % des mots, ou si un nombre n'est pas lu pareil, la page est marquée
  **« à vérifier »**, avec la raison, dans la liste et dans la note.
- On voit la seconde lecture, on en reprend les bons mots un par un, puis **« C'est vérifié »** retire la marque.
- Les notes déjà lues sont contrôlées aussi, en tâche de fond.

### Pourquoi
- Mesuré le 13/12/2026 sur 21 pages fictives : devant une page illisible, `qwen2.5vl:7b` invente un texte plausible sans
  `[?]`. Deux modèles n'inventent pas la même chose : 93 % d'accord ou plus sur les pages bien lues, 48 % au plus sur
  les autres.

### Choix assumés
- La lecture n'est jamais modifiée toute seule, et corriger ne vaut pas vérifier. Une page corrigée avant le contrôle
  n'est pas contrôlée. Tout reste local : GECO n'est pas utilisée.
- Deux modèles peuvent se tromper pareil : l'absence de marque n'est pas une garantie.

## [v1.323.0] — 2026-12-13 — Les notes de la reMarkable dans Matothèque

### Ajouté
- **Page REMARKABLE** (administrateur) : les carnets de la tablette, l'écriture à gauche, le texte à droite. Copie en
  **Wi-Fi local** par SSH, en lecture seule, à la demande et toutes les 30 minutes ; une tablette en veille n'est pas
  une erreur. Sans Wi-Fi, on dépose un `.rmdoc` ou un PDF.
- **Lecture de l'écriture par l'IA locale** (modèle de vision), page par page ; une page inchangée n'est jamais relue.
  Sur un PDF annoté, l'IA ne reçoit que les annotations, et le texte imprimé est repris tel quel.
- **Correction** enregistrée toute seule, et « Proposer une correction (IA) » avec des différences à accepter une par
  une. Si la page change sur la tablette, l'ancienne correction est gardée.
- Chaque note devient un **PDF de la GED**, avec son texte en couche invisible : cherchable même hors de Matothèque.
- **Ranger** envoie la note dans la boîte à scans : l'IA propose nom, dossier et étiquettes, rien ne bouge sans
  validation. Quand la note n'écrit pas l'année, c'est celle de la tablette qui sert, pas une année inventée.
- Paramètres › Intégrations › reMarkable : adresse, mot de passe (chiffré, jamais réaffiché), rythme, test.

### Choix assumés
- Pas de cloud reMarkable, rien n'est écrit sur la tablette, adresse publique refusée. Le mot de passe n'est pas
  envoyé à un appareil dont la clé a changé.
- Le gabarit (lignes, carreaux) n'est pas dessiné ; les livres EPUB sont ignorés.

### Étapes applicatives
- Saisir l'adresse et le mot de passe de la tablette dans Paramètres › Intégrations, puis « Tester » et
  « Synchroniser », tablette réveillée.

## [v1.322.1] — 2026-12-13 — Un nom pour les documents qui n'en ont pas

> Le tag v1.322.0 est vide : posé par erreur avant la fusion, jamais déployé.

### Ajouté
- **Rangement › Plan, bouton « Noms des documents (IA) »** : `SCAN_0001.pdf` →
  `2026-11-12_EDF_facture-electricite.pdf`. L'IA locale lit la date, l'émetteur et l'objet dans le texte que la GED
  a déjà. Ce sont des propositions : valider, **corriger le nom** ou garder l'ancien, puis ranger par lot (annulable).
- Seuls les noms qui **ne disent rien** sont visés (numéro de scanner, horodatage, « document (3) ») ; un nom choisi
  à la main n'est jamais touché. 200 documents par passage, dossier au choix.
- **L'IA n'est pas crue sur parole** : une date ou un émetteur absents du texte sont retirés du nom ; sans rien de
  sûr, le document est « à nommer à la main ».
- Paramètres › Rangement : règle « Documents » et son format. Rangement › Carte compte ces documents mal nommés.

### Corrigé
- **Un fichier renommé ou déplacé par un lot garde sa fiche dans la GED** (étiquettes, corrections, partages), et la
  retrouve à l'annulation. Avant, un fichier renommé passait pour « disparu + nouveau » et repartait de zéro.

### Étapes applicatives
- Rien n'est lancé tout seul : choisir un petit dossier dans Rangement › Plan, puis « Noms des documents (IA) ».

## [v1.321.1] — 2026-12-13 — « Relancer » ré-extrait vraiment un document déposé

### Corrigé
- **Relancer l'extraction** d'un fichier déposé, en erreur puis relancé sans avoir changé (Tika éteint au
  moment du dépôt, par exemple), ne faisait rien : la garde « contenu identique » l'arrêtait et le document
  restait « en attente ». Il est maintenant ré-extrait, sans créer de version.

### Étapes applicatives
- Aucune.

## [v1.321.0] — 2026-12-13 — Chacun ne voit que ce qui lui est ouvert

### Ajouté
- **Accès par personne** (Paramètres › Utilisateurs › « Ce qu'elle voit ») : l'administrateur ouvre des
  **dossiers** (explorateur habituel) et des **catégories**, et voit aussitôt combien de documents cela donne.
  Une personne qui n'est pas administratrice ne voit **aucun document tant que rien ne lui est ouvert**.
- **Rôle « enfant »**, lu d'un groupe du NAS : GED, Créer et wiki ; mails, agenda, tâches, contacts,
  dossiers et administration fermés.
- **« Partager avec… »** sur la fiche d'un document : une personne, ce document seulement ; sa cloche la
  prévient.
- Aide : « Qui voit quoi : accès et partage ».

### Changé
- **C'est la base de données qui filtre** (sécurité au niveau des lignes de PostgreSQL), pas chaque écran : une
  page oubliée ne peut pas montrer un document fermé. Liste, recherche, IA, rapports et exports suivent la
  même règle, y compris les tâches de fond.
- Rapports, questions à l'IA, projets, présentations, regroupements et corbeille ont un propriétaire : chacun
  voit les siens, l'administrateur voit tout. L'existant reste à l'administrateur.

### Corrigé
- Un lien vers une fiche (`/ged?doc=…`, depuis la cloche, les scans ou les mails) ouvre bien la fiche ; avant,
  il n'ouvrait que la GED.

### Assumé
- Pour un administrateur, rien ne change. Les jetons d'automates gardent leur rôle.
- Si le filtre ne peut pas être posé, les personnes concernées reçoivent une erreur : jamais tout voir par
  défaut.
- Une catégorie vient de l'IA : elle peut ouvrir un document mal classé. Le nombre affiché aide à juger.

### Étapes applicatives (Thomas)
- Paramètres › Authentification : nom du **groupe des enfants**, puis ce groupe à créer sur le NAS.
- Ajouter la personne à son groupe, la faire se connecter une fois, puis ouvrir ses dossiers.

## [v1.320.0] — 2026-12-12 — La cloche signale les nouveaux documents et les échecs d'indexation

### Ajouté
- **Cloche (administrateurs)** : deux nouvelles alertes, chacune un **résumé du jour** et non un
  message par document (une synchro du NAS en amène des centaines) :
  - **« 📄 12 nouveaux documents dans la GED »**, avec les dossiers où ils sont arrivés
    (« home/Tom (8), media/Films (3), +1 dossier ») ; un clic ouvre la GED ;
  - **« ⚠️ 3 documents en échec d'indexation »**, regroupés par cause (fichier rempli de zéros, délai
    dépassé…) et par dossier ; un clic ouvre Paramètres › Maintenance, où sont l'écran « Documents en
    erreur », ses conseils et « Relancer ».
- Contrôle chaque heure : tant que le résumé n'est pas lu, il se met à jour ; une fois lu, le suivant
  ne compte que ce qui est arrivé depuis. Rien ne se perd entre la dernière passe de la veille et minuit.
- Les deux alertes se coupent, comme les autres, dans les préférences de notification.

### Assumé
- Réservées aux administrateurs, comme l'écran « Documents en erreur ».
- Les copies d'un document déjà indexé ne comptent pas : leur original est déjà compté.
- Pas d'envoi par mail ni de webhook : la cloche et les notifications Windows suffisent (le mail reste
  ouvert dans la ROADMAP).
- Un document déjà en erreur qui échoue de nouveau après « Relancer » est signalé de nouveau.

### Étapes applicatives
- Aucune : les deux alertes sont actives par défaut.

## [v1.319.0] — 2026-12-12 — Rangement : les sagas de films se cherchent seules après un scan

### Ajouté
- **Rangement › Plan de classement › Sagas de films** : quand un scan trouve un film **nouveau** dans
  « Films » ou « Dessins Animes », la recherche des sagas se **relance seule** : Plex tout de suite,
  l'IA locale la nuit, exactement comme le bouton « Chercher les sagas ». Un film ajouté à une suite
  (le prochain Dune) est donc proposé sans y penser.

### Assumé
- Sans film nouveau, aucune recherche : l'IA ne repasse pas chaque nuit sur toute la médiathèque.
- Une recherche qui attend déjà pour cet emplacement suffit : la tournée de nuit n'en empile pas.
- Si Plex n'a pas encore indexé le film au moment du scan, sa collection ne sera vue qu'à la recherche
  suivante ; l'IA de la nuit le regarde quand même par son nom de dossier.

### Étapes applicatives
- Aucune.

## [v1.318.1] — 2026-12-12 — Suite de tests verte sous Windows

### Corrigé (interne, aucun changement visible)
- Les 16 tests qui échouaient seulement sur un poste Windows sont désormais **sautés** sous Windows,
  avec leur raison : 13 vérifient des chemins Linux (`/etc`, racines absolues POSIX de l'inventaire
  et des scans), 3 ont besoin de `weasyprint` ou de PyMuPDF (`fitz`), présents dans l'image mais pas
  dans le Python du poste. Ils tournent toujours en CI et dans l'image Linux.

## [v1.318.0] — 2026-12-12 — Rangement : ton dossier personnel a enfin un plan de classement

### Ajouté
- **Rangement › Plan de classement**, pour tout partage autre que la médiathèque (ex. `homes/Tom`) :
  bouton **« Reprendre les dossiers actuels comme plan »**. Tes dossiers de 1er niveau deviennent les
  rubriques du plan, **verrouillées** (jamais renommées) : ton classement actuel est gardé tel quel.
  Jusqu'ici, seul `media` avait un modèle de départ ; `homes/Tom` n'avait aucune rubrique, donc
  aucune proposition.
- Un dossier dont le nom contient « trier » (`@@@-trier URGENT`, `00-A-TRIER`) est une **file
  d'attente** : son contenu est à placer, l'IA lui cherche une vraie place, et ce qui y resterait est
  marqué « sans place » (et non plus « déjà bien placé »). Sans dossier à trier, un `00-A-TRIER` est
  ajouté au plan.

### Assumé
- Le 1er lot reste **dans** `homes/Tom` (option A, docs/decision-rangement-homes-tom.md) : déplacer
  vers un autre partage (`fam-documents`) demanderait de copier puis effacer, ce que le rangement
  refuse par principe.
- Les rubriques sont rangées par partage : un futur emplacement `homes/MLB` verrait celles de Tom.
  À revoir le jour où on le déclare.

### Étapes applicatives (à faire par Thomas, dans l'appli)
1. Rangement › Plan de classement › emplacement **Home-TOM** › **« Reprendre les dossiers actuels
   comme plan »**.
2. **Limiter au dossier** : `@@@-trier URGENT`, puis **Calculer (règles + IA)**.
3. Valider, puis **Voir l'aperçu du lot** et ranger. Conseillé : les 9 fichiers isolés d'abord,
   `IMB` (515 Go) en dernier. Chaque lot s'annule.

### Exploitation (11/12/2026)
- Ancienne appli `rangement` arrêtée sur le LXC (aucun appelant, bases vides) et dépôt GitHub
  `AgestiTC/rangement` archivé : l'épic Rangement n'a plus qu'un seul outil.

## [v1.317.2] — 2026-12-11 — Tests indépendants de l'Ollama du poste

### Corrigé (interne, aucun changement visible)
- Les tests du backend n'interrogent plus un Ollama réel : sur un poste où Ollama tourne
  (`localhost:11434`), 4 tests qui supposent « Ollama injoignable » échouaient (relecture de prompt,
  comparatif durable). L'adresse d'Ollama est désormais imposée à une adresse muette pendant les tests.

## [v1.317.1] — 2026-12-11 — Connexion par le NAS : plus d'échec sur double clic

### Corrigé
- **« La connexion n'a pas pu être vérifiée (lien déjà utilisé ou navigateur différent) »** après un
  double clic sur « Se connecter avec le compte du NAS », ou avec deux onglets ouverts sur la page de
  connexion. Chaque tentative a maintenant son propre cookie de liaison : le 2e lancement n'écrase
  plus celui du 1er, et les deux peuvent aboutir.

### Assumé
- La protection contre la connexion forcée (login CSRF) est intacte : le retour du NAS doit toujours
  revenir dans le navigateur qui a lancé la connexion.
- L'ancien cookie unique reste lu pendant la transition (une tentative lancée juste avant la mise à
  jour aboutit quand même).

## [v1.317.0] — 2026-12-11 — IA GECO traitée comme locale à l'écran

### Modifié
- **IA GECO = service externe de confiance**, traité comme l'IA locale dans l'interface (décision
  de Thomas, 11/12/2026). Le libellé « IA GECO » reste partout où l'IA est nommée.
- **Bascule directe** : cliquer sur « IA GECO » (en-tête, Paramètres, proposition du chat) bascule
  tout de suite, sans fenêtre de confirmation.
- **Plus de bandeau** jaune « IA GECO activée » en haut des pages.
- **Plus de blocage avant envoi** : une demande n'est plus refusée parce que GECO vient d'être
  activée ou que la destination n'a pas pu être relue.
- **Badges** : « IA GECO » (bouclier) au lieu de « IA GECO — internet » (sous « Matothèque », dans la
  discussion) ; « Auto — geco/… » sans « (internet) » dans les listes de modèles ; bouton « Analyser
  (IA GECO) » dans les Dossiers.

### Assumé
- Les échanges avec GECO passent toujours par internet : seule *Paramètres › Demandes Mise à jour
  internet* le rappelle encore.
- Les verrous du serveur ne changent pas : GECO reste réservée à l'administrateur et aux demandes
  interactives (jamais l'indexation, l'enrichissement ni les traitements de nuit).
- Le « second avis GECO » d'un scan de santé ou confidentiel garde son accord à part : il porte sur
  la confidentialité du papier, pas sur la sortie internet.

---

## [v1.316.0] — 2026-12-11 — Sauvegardes chiffrées et suppression protégée

### Ajouté
- **Phrase de protection des sauvegardes** (Paramètres › Maintenance) : une seule phrase, choisie par
  vous, qui **chiffre** les sauvegardes et **autorise leur suppression**. Elle n'est enregistrée nulle
  part : notez-la dans votre gestionnaire de mots de passe.
- **Sauvegardes chiffrées** : une fois activé, chaque sauvegarde (manuelle ou automatique) est chiffrée
  pendant son écriture — la base en clair ne touche jamais le disque. Le tableau indique les
  sauvegardes chiffrées (« …-chiffree.dump »).
- **Supprimer une sauvegarde** : un bouton par ligne du tableau, qui demande la phrase.
- **Restauration** : `python -m outils.dechiffrer_sauvegarde <fichier> -o /app/storage/restauration.dump`
  dans le conteneur backend, puis `pg_restore` comme d'habitude. Le fichier et la phrase suffisent,
  même si la base est perdue.

### Assumé
- Le worker chiffre la nuit sans connaître la phrase : il n'a qu'une clé PUBLIQUE ; la clé qui relit est
  elle-même chiffrée par la phrase (et voyage dans chaque sauvegarde).
- Changer la phrase garde les sauvegardes déjà faites lisibles… avec la phrase de leur époque.
- Phrase perdue = sauvegardes chiffrées illisibles. Aucune porte dérobée, c'est le but.
- Couper le chiffrement exige la phrase ; l'activer, non.
- La purge automatique (« garder N ») supprime toujours sans phrase : c'est un réglage, pas une action.
- Les sauvegardes déjà présentes restent en clair : seules les nouvelles sont chiffrées.

### Étapes applicatives
- Dans Paramètres › Maintenance : **définir la phrase**, puis **« Chiffrer les sauvegardes »**. Tant que ce
  n'est pas fait, rien ne change (sauvegardes en clair, bouton Supprimer grisé).

## [v1.315.1] — 2026-12-09 — Relecture du plan C (Dossiers dans la GED)

### Corrigé
- **Recherche de la GED** : une panne de la recherche dans les Dossiers ou les épisodes (IA absente,
  base occupée) pouvait faire échouer TOUTE la recherche, documents compris. Chaque recherche annexe
  est désormais isolée : en cas de souci, les documents trouvés restent affichés.
- **Liens des ressources et épisodes** : seuls les liens `http(s)` sont rendus cliquables ou diffusés
  sur les enceintes ; un flux de podcast malveillant ne peut plus glisser de lien `javascript:` ni
  d'adresse démesurée.
- **Lecture des flux** : un flux qui régénère ses identifiants ne crée plus de doublons ; un flux en
  échec n'empêche plus de garder les autres ; une lecture annulée ne lance plus d'indexation, et deux
  lectures successives ne mettent plus deux indexations en file.
- **Gros contenus** : une ressource très longue (ex. page web de 1 Mo) ne fait plus échouer la recherche.
- **Propositions sans IA** : si l'IA locale ne répond pas, la proposition cherche le titre du jalon ou le
  nom du document, un seul mot commun suffisant (« Préparer la chambre de bébé » trouve « Aménager la
  chambre de bébé en sécurité »). Une erreur donne une proposition vide, plus une page en erreur.
- **Propositions d'un jalon** : le filtre « son dossier seulement » est appliqué dans la requête, avant
  la limite de résultats (un dossier très rempli à côté ne masque plus les bons).
- **Interface** : changer de dossier remet à zéro les panneaux « Indexer » et « Épisodes » ; une
  nouvelle recherche efface les ressources de la précédente ; libellés accessibles sur les liens et
  le bouton Diffuser.

### Assumé (relevé, non traité)
- Les épisodes d'un podcast désactivé restent cherchables jusqu'à sa suppression.
- `?chercher=` n'est lu qu'à l'ouverture de la page GED.
- La lecture des flux reste ouverte à tout utilisateur connecté, comme le reste des Dossiers.

### Étapes applicatives
- Aucune.

## [v1.315.0] — 2026-12-09 — Des propositions depuis un document ou un jalon

### Ajouté
- **Fiche d'un document, « Sur le même sujet »** : un bouton propose les ressources et épisodes de vos
  dossiers qui parlent du sujet du document, avec le bouton Diffuser pour les épisodes.
- **Fiche d'un jalon du planning** : « Des épisodes ou ressources sur ce sujet ? » propose ce que le
  dossier du jalon contient (« Préparer la chambre de bébé » → « Aménager la chambre de bébé en sécurité »).
- Fin du plan « Dossiers trouvables depuis la GED » (lots 1 à 3).

### Assumé
- Une proposition, jamais une action : rien n'est cherché à l'ouverture de la fiche, rien ne sort sur
  Internet, rien n'est diffusé sans votre clic.
- Filtre propre aux propositions : le meilleur résultat et ceux qui le suivent à 5 points près, au-dessus
  du seuil bas. Le seuil de la barre de recherche, fait pour une requête tapée, refusait le bon épisode.
- Un jalon ne propose que son dossier ; un document, tous les dossiers.

### Étapes applicatives
- Aucune. Les propositions par le sens supposent les dossiers indexés (« Indexer ce dossier », lot 1)
  et les épisodes lus (« Lire les flux et indexer les épisodes », lot 2).

## [v1.314.0] — 2026-12-09 — Les épisodes de podcast dans la recherche de la GED

### Ajouté
- **GED, encadré « Épisodes de podcast »** : la recherche rend jusqu'à cinq épisodes des podcasts de vos
  dossiers qui parlent du sujet (titre, émission, date, durée), chacun avec son bouton **Diffuser** vers
  une enceinte. « bébé qui dort mal » trouve « Le sommeil du nourrisson ».
- **Dossiers, bouton « Lire les flux et indexer les épisodes »** : lit les flux des podcasts du dossier et
  de ses sous-dossiers, garde les épisodes (sans doublon), puis les indexe par l'IA locale. Une
  confirmation de sortie Internet est demandée avant : seules les adresses des flux sortent.
- Les épisodes lus par le bouton « Diffuser » d'un podcast sont désormais gardés aussi.
- Le dossier signale les podcasts sans adresse de flux, qui n'auront pas d'épisodes.

### Assumé
- La lecture des flux n'est jamais automatique : un clic, une confirmation.
- L'indexation des épisodes est un lot : la plage de nuit et la Pause IA la retiennent (Ollama est
  partagé) ; interrompue, elle se remet en file et reprend sans rien refaire.
- Liste à part, plafonnée à cinq, même filtre de pertinence que les fichiers.
- Vecteurs dans une table à part (`vecteurs_episodes`).

### Étapes applicatives
- Aucune en base (les tables se créent au démarrage).
- Renseigner l'adresse de flux des podcasts (le dossier liste ceux qui n'en ont pas).
- Ouvrir « Devenir parent » et cliquer « Lire les flux et indexer les épisodes » ; l'indexation tourne
  ensuite pendant la plage de nuit.

## [v1.313.0] — 2026-12-09 — Les Dossiers dans la recherche de la GED

### Ajouté
- **GED, encadré « Dans vos dossiers »** : la recherche rend, au-dessus des fichiers, jusqu'à cinq
  ressources des Dossiers (podcast, livre, association…) qui parlent du sujet, avec leur dossier. Un
  clic ouvre le dossier filtré sur la ressource. « matrescence » trouve le podcast de « Devenir parent ».
- **Dossiers, bouton « Indexer ce dossier »** (à côté d'« Exporter en CSV ») : rend les ressources du
  dossier et de ses sous-dossiers cherchables par le sens (« faire ses nuits » trouve « Le Nid »). IA
  locale seulement ; seules les ressources modifiées sont recalculées ; « Dossier indexé » quand tout est à jour.
- Aide : `docs/aide/dossiers-ged.md`.

### Assumé
- Les ressources ne se mêlent pas au classement des fichiers : liste à part, en page 1, et absente quand on
  filtre par catégorie ou type de fichier. Les fichiers rendus ne changent pas.
- Par les mots, aucune indexation n'est nécessaire ; le bouton n'ajoute que la recherche par le sens.
- Même filtre de pertinence que les fichiers : une ressource seulement voisine du sujet n'est pas montrée.
- Vecteurs dans une table à part (`vecteurs_dossiers`) : la table des documents n'est pas touchée.

### Étapes applicatives
- Aucune en base (la table se crée au démarrage). Pour la recherche par le sens : ouvrir « Devenir
  parent » et cliquer « Indexer ce dossier » (les sous-dossiers suivent).

---

## [v1.312.0] — 2026-12-09 — Des noms parlants pour les films

### Ajouté
- **Rangement › Plan, bouton « Noms parlants (films) »** : `Zootopie.2016.MULTI.TRUEFRENCH.FullBlu-Ray.x264.DTS-HD.mkv`
  est proposé `Zootopie (2016).mkv`, dans les rubriques Films, Dessins animés, Spectacles et Film neveux. Le titre
  vient de Plex quand il connaît le film, sinon du nom du fichier nettoyé ; sous-titres et `.nfo` suivent.
- **Le dossier d'un film** au nom de téléchargement est renommé aussi, s'il ne contient qu'une œuvre. Une saga
  (`Films/Dune/…`) est parcourue un niveau plus bas.
- **Encadré « Noms parlants à décider »** : validation par rubrique ; la ligne dit « Renommer en « … » ».
- Une seule liste d'étiquettes techniques pour les séries, les films et les statistiques de nommage (elle
  connaît désormais `FullBlu-Ray`, `DTS-HD`, `TrueHD`, `H.264`…).

### Assumé
- **Deux temps** pour un dossier et sa vidéo : le dossier d'abord, la vidéo au calcul suivant (les renommer
  dans le même lot casserait le chemin de la vidéo). Relancer le bouton après le rangement.
- Un nom pas sûr, ou déjà pris à côté, n'est pas proposé : il est compté dans le compte rendu de la tâche,
  pas affiché en grisé.
- Un nom déjà propre n'est corrigé que par Plex, pour le même titre (casse, accents, année). Un `1917` ou un
  `Blade Runner 2049` restent eux-mêmes. Aucune base en ligne.
- Un déplacement proposé par le plan passe avant le nom parlant du même élément.

### Corrigé
- Le calcul du plan, les titres d'épisodes et le renommage des dossiers de séries ne retirent plus les
  renommages qui ne sont pas les leurs.

### Étapes applicatives
- Aucune en base. Pour commencer : Rangement › Plan de classement, emplacement de la médiathèque,
  **Noms parlants (films)**, puis « À décider » › **Noms parlants à décider**.

## [v1.311.0] — 2026-12-09 — Les livres audio rangés par auteur et titre

### Ajouté
- **Rangement › Plan, encart « Livres audio »** (emplacement Musique, visible sans plan de classement) : chaque
  livre est proposé dans `Livres Audio / Auteur / Titre`, ou `Auteur / Cycle / 03 - Titre` pour un tome, ses CD
  réunis dans `CD 1`, `CD 2`… Lu d'après le nom des dossiers : sur les chemins du NAS, 358 livres à ranger,
  41 déjà à leur place.
- **Une seule orthographe par auteur** : « Amelie Nothomb » et « Amélie Nothomb » deviennent un seul dossier, avec
  l'accent.
- **L'IA locale, la nuit**, relit les livres marqués « à vérifier » et corrige l'orthographe des auteurs (une
  correction qui change de personne est refusée). Un nouveau calcul garde ce qu'elle a trouvé et ne lui redemande
  rien.
- **Numéroter les pistes** : pour les livres déjà rangés, `001.mp3`, `002.mp3`… dans l'ordre d'écoute, à valider
  comme les autres renommages. Un dossier à l'ordre incertain est laissé tel quel ; les étiquettes ne changent pas.
- Corriger un livre (auteur, titre, cycle, tome) avant de l'accepter ; « Ignorer » et « Reprendre » comme pour la
  musique.

### Assumé
- Les copies identiques vont dans `_Copies musique`, jamais effacées. Les recueils (radio, conférences, Les
  Maîtres du Mystère) et les archives ZIP/RAR restent où ils sont.
- Un livre dont un dossier a bougé depuis le dernier scan n'est jamais rangé à moitié : il reste à décider.
- Rien ne bouge sans Thomas : accepter, puis ranger par lots annulables.

### Corrigé
- Le calcul de la musique ne lit plus que ses albums et ses copies : sans ce filtre, il aurait retiré les livres
  proposés à chaque passage.

### Étapes applicatives
- Aucune en base (colonnes ajoutées au démarrage, migration 0017). Pour commencer : Rangement › Plan de
  classement, emplacement Musique, encart **Livres audio** › **Chercher**.

## [v1.310.2] — 2026-12-09 — Un fichier refusé par Tika n'est plus renvoyé

### Corrigé
- **Archive refusée par Tika** (texte extrait trop volumineux, HTTP 413) : elle partait **3 fois** (jusqu'à 3 Go),
  et Tika gardait chaque envoi refusé sur son disque — 103 Go avaient rempli celui de PC-GAME. Un refus de Tika
  (réponse 4xx) n'est plus jamais retenté ; une panne passagère (5xx) l'est toujours.
- Le document en erreur affiche une raison lisible (« Tika refuse ce fichier : le texte extrait dépasse la limite
  de Tika… ») au lieu de « RetryError[…HTTPStatusError] » (80 documents ainsi en 30 jours).
- Le rattrapage de nuit ne renvoie plus chaque semaine un fichier que Tika refusera toujours. « Rejouer les
  erreurs » (Paramètres › Maintenance) les reprend encore, par exemple après une mise à jour de Tika.

### Côté PC-GAME (hors application)
- Tâches planifiées : nettoyage horaire des envois abandonnés dans le conteneur Tika, et recréation du conteneur
  chaque dimanche à 13:00 (`C:\IA\tika_nettoyer.ps1`, `C:\IA\tika_recreer.ps1`, journal `C:\IA\tika_recreer.log`).

## [v1.310.1] — 2026-12-09 — Téléphone : plus rien de coupé · un modèle GECO retiré ne bloque plus les Paramètres

### Corrigé
- **Sur téléphone**, la Discussion IA coupait sa barre après « Toujours » : « Jamais », le modèle, l'historique et la
  **corbeille** (effacer la conversation) étaient invisibles. La barre passe désormais à la ligne.
- **En-tête sur téléphone** : la cloche et les voyants sortaient de l'écran. Précédent / suivant / rafraîchir sont
  masqués (gestes du téléphone), « IA LOCAL / GECO » est abrégé, et la barre passe sur deux lignes si besoin.
- Les cartes « Que veux-tu produire ? » s'affichent en grille ; les barres d'outils d'Agenda, Mails, Dossiers et
  Wiki › Livres passent à la ligne au lieu de faire défiler la page en largeur. Rien ne change sur ordinateur.
- **« Enregistrer » dans Paramètres** échouait (« geco_modele : … n'est pas dans la liste des modèles GECO ») dès que
  le modèle GECO choisi avait disparu de la liste GECO. L'enregistrement général ne renvoie plus le bouton IA
  LOCAL/GECO ni le modèle GECO : ils ont leur propre choix, avec confirmation.
- Côté serveur, une valeur identique à celle déjà en place n'est plus revérifiée (elle bloquait aussi les comptes
  non administrateurs). Une vraie modification reste contrôlée comme avant : modèle présent dans la liste, admin seul.

### Étapes applicatives
- Paramètres › Services & modèles IA › « Modèle GECO utilisé » : choisir un modèle de la liste actuelle (il apparaît
  « absent de la liste actuelle » sinon). La liste vient de GECO via l'AIGUILLEUR ; aucun nom n'est écrit dans le code.

## [v1.310.0] — 2026-12-06 — Musique : Plex aide à ranger et à renommer

### Ajouté
- **Plex reconnaît les albums** (réseau local, lecture seule) : son artiste, son album et son année passent avant les
  étiquettes des pistes. Essai sur la bibliothèque : 768 albums au lieu de 735, 16 dossiers inconnus au lieu de 56.
- **Titres des morceaux (Plex)**, dans Rangement › Plan › Musique : pour les albums déjà rangés, propose `01 - Titre`
  (`01 - Artiste - Titre` pour une compilation). Se valide par artiste ; rien n'est renommé avant un lot.

### Corrigé
- **Deux exemplaires d'un même album** ne vont plus dans le même dossier : le second devient « Album (version 2) ».
- Une longue liste de propositions s'affiche par tranches de 300.

## [v1.309.0] — 2026-12-06 — Musique par artiste et album, clés d'accès

### Ajouté
- **Rangement › Plan › Musique** : les albums d'un emplacement proposés en `Artiste/Album (année)` d'après les étiquettes
  déjà en base ; les dossiers sans étiquettes sont reconnus la nuit par l'IA locale. Chaque ligne s'accepte, se corrige
  ou s'ignore ; les albums acceptés rejoignent « Ranger ce qui est validé ». Les copies d'un même album partent dans
  `_Copies musique`, jamais effacées. Dossiers personnels et livres audio : laissés en place.
- **Clés d'accès (passkeys)** : se connecter avec l'empreinte, le visage ou le code de l'appareil, sans la fenêtre du NAS.
  Page `/cles-acces` (icône d'empreinte, en haut). Uniquement par `https://ged.tclement.fr`.

### Sécurité
- Le compte du NAS reste la source des droits : connexion NAS de moins de 15 min pour ajouter une clé, de moins de
  30 jours pour s'en servir ; un accès retiré au NAS rend les clés inutilisables dès que le NAS refuse la personne.

### Étapes applicatives
- Musique : donner au compte `svc-rangement` la lecture/écriture sur le partage `music` (DSM), puis déclarer et scanner
  l'emplacement dans Rangement › Carte.
- Clés : se connecter une fois avec le compte du NAS, puis « Ajouter une clé ».

## [v1.308.0] — 2026-12-06 — CSP bloquante, HSTS

### Sécurité
- **La politique de contenu (CSP) bloque désormais** au lieu d'observer : scripts étrangers, `eval`, images hors
  application et wiki. Contrôlé sur l'image réelle (27 pages sans violation) et sur les images des 219 pages du wiki
  (toutes sur `wiki.agesti.fr`). Les blocages sont journalisés (`csp_violation`).
- **HSTS** (180 jours) sur la route HTTPS seulement, posé par le nginx de l'application : le proxy partagé n'est pas
  touché et la route LAN en HTTP reste utilisable. Ni sous-domaines, ni préchargement.
- **Prod** : `storage/.secret.key` retiré du stockage ; la clé ne vit plus que dans le secret Docker.

## [v1.307.0] — 2026-12-06 — Agenda : vue « Jour »

### Ajouté
- **Agenda › Jour**, à côté de Mois et Semaine : une journée heure par heure. Les rendez-vous simultanés se partagent
  la largeur, les journées entières sont en bandeau, un trait rouge marque l'heure qu'il est. ‹ › avancent d'un jour.
- **Un clic sur un créneau libre** ouvre « Nouveau rendez-vous » à cette heure (si un agenda est en écriture).

### Corrigé
- **Cliquer vite sur ‹ ›** pouvait afficher les rendez-vous d'une autre période, quand une réponse arrivait en retard.

## [v1.306.0] — 2026-12-06 — Arbre des documents en SQL, derniers monolithes découpés

### Corrigé
- **Créer › Parcourir : cocher un dossier ne prend plus ses voisins.** Cocher « Dossier 1 » sélectionnait aussi
  « Dossier 10 » à « Dossier 19 », qui partaient dans le contexte du rapport (défaut ancien, trouvé en relecture).
- **Estimation de génération** juste après navigation dans l'arbre et après avoir coché un dossier entier ; une
  longueur de texte inconnue n'est plus comptée pour zéro (repli sur la taille, mention « approx. »).

### Changé
- **L'arbre « Parcourir » est calculé par PostgreSQL** : chaque niveau est agrégé en base au lieu de rapatrier
  les 229 000 chemins dans le backend. Dossier profond : moins d'une milliseconde mesurée ; racine : environ
  0,2 s pour 200 000 documents, sans transfert.
- **Plafonds affichés** : 2 000 fichiers par niveau (« … et d'autres fichiers »), 20 000 pour « cocher tout le
  dossier » (avertissement, les 20 000 premiers sont cochés).
- **Plus aucun fichier backend au-dessus de 800 lignes** : extraction, client Ollama, grille d'analyse, handlers
  de jobs, routeurs inventaire et visites découpés à comportement identique (les 51 types de jobs et les
  507 routes sont figés par des tests).
- **`scripts/init-db.sql` ne crée plus que les extensions** : le schéma d'une base neuve vient des modèles et des
  migrations (0015 reprend fonction et déclencheurs `updated_at` et deux contraintes). Vérifié sur PostgreSQL :
  une base vide sans le script est conforme, et une base existante comme la prod n'est pas touchée.

### Après déploiement
- Rien à faire. La migration 0015 ne fait aucun DDL sur la base de prod (objets déjà présents) ; l'index
  `idx_meta_tags`, déjà présent, est vérifié par le worker sans reconstruction.

## [v1.305.0] — 2026-12-06 — Les « bis » de l'épic : sorties réseau épinglées, une seule modale, couches nettes

### Sécurité (2 bis, 3 bis)
- **Sorties réseau épinglées** : l'adresse validée (publique, ou en liste blanche) est celle à laquelle on se
  connecte, pour HTTP (DAV, iCal, WebDAV, Synology, RSS, désinscription mail, vérificateur de liens des congés)
  comme pour IMAP et SMTP. Un DNS qui change de réponse entre la vérification et la connexion n'ouvre plus le
  LAN. Les adresses IPv6 qui embarquent une IPv4 (mappée, NAT64, 6to4, Teredo) sont jugées sur cette IPv4.
- **Liste blanche par port** : `reseau_hotes_autorises` accepte `hôte:port` ; une entrée sans port vaut pour
  tous les ports (les entrées existantes ne changent pas de sens).
- **Rapports CSP** : la politique (toujours en observation) envoie ses violations à
  `POST /api/securite/csp-rapport`, journalisées (`csp_violation`, 5 champs nettoyés, 60 par minute et par
  processus). C'est la matière pour décider du passage en mode bloquant.
- **`img-src` réglable** par `CSP_IMG_SRC` dans le compose (valeur contrôlée au démarrage de nginx).
- **Clé de chiffrement changée** : un secret illisible lève une erreur explicite (409, message neutre, détail
  au journal) au lieu de passer pour vide ; un relevé mail, agenda ou contacts ne met en erreur que l'élément
  concerné.
- **Clé Fernet en secret Docker en prod** (`SECRET_KEY_FILE`), copie contrôlée de `storage/.secret.key`.

### Interface (9, 10, 17 bis)
- **Une seule fenêtre modale** : 21 fenêtres passent sur `Modale` (Échap, clic sur le fond, ✕, focus sur le
  premier champ, blocage pendant une action). Doublons de journaux, purge, fusion de doublons : Échap ferme
  désormais. Le planning mensuel perd son affichage « tiroir du bas » sur mobile.
- **Paramètres › Vos coordonnées et Barème** sont relus au chargement (ils semblaient vides après un
  rechargement, alors qu'ils étaient enregistrés).
- **« ≈ »** devant le nombre de documents quand le total est estimé ; le menu des tâches montre les 10
  dernières ; « Relancer l'extraction » signale un échec au lieu d'un faux succès.
- Carte de résultat accessible (plus de boutons imbriqués), code mort retiré.

### Architecture et performance (11, 14, 15, 16 bis)
- **Les services ne lèvent plus d'erreur HTTP** : exceptions métier traduites par un gestionnaire unique,
  même code et même message. Le flux de connexion SSO, le calcul de purge, le périmètre d'une source et les
  sérialiseurs de dossiers sortent des routeurs.
- **Index `idx_documents_fts` retiré** (132 Mo, jamais parcouru, réécrit à chaque texte ; migration 0014).
- **PostgreSQL réglé et plafonds mémoire** (LXC 102 : 6 Go, SSD) : `shared_buffers` 256 Mo,
  `random_page_cost` 1.1, plafonds Postgres 3 Go, backend 1,5 Go, worker 2 Go. `texte_len` rempli sur toute
  la base, puis `VACUUM (ANALYZE)`.

### Après déploiement
- Renseigner dans le `.env` de prod : `CSP_IMG_SRC="'self' data: blob: https://wiki.agesti.fr"` (fait au
  déploiement du 06/12). Sans lui, la valeur permissive d'avant reste en place.
- Un NAS **WebDAV ou Synology** du LAN doit figurer dans **Paramètres › Authentification › « Hôtes du réseau local autorisés »** (forme `hôte` ou `hôte:port`) (aucun en
  prod au 06/12 : 3 sources SMB et 1 Google Drive, non concernées).
- Lire les rapports `csp_violation` du journal pendant quelques jours, sur les deux routes d'accès, avant de
  passer la CSP en mode bloquant (décision humaine).

## [v1.304.0] — 2026-12-05 — Monolithes découpés, migrations numérotées

### Changé (architecture, aucun changement d'écran, aucun chemin d'API modifié)
- **Le schéma de base est tenu par des migrations numérotées** (`backend/migrations/0001_…` à `0013_…`,
  table `schema_migrations`) à la place des 494 lignes rejouées à chaque démarrage par `init_db`, et
  **Alembic est retiré** (jamais utilisé en pratique). Au premier démarrage, les 13 migrations tournent une fois
  sur la base existante : elles lisent le catalogue et ne font **aucun ALTER ni CREATE INDEX** (mesuré 0,45 s) ;
  ensuite plus rien. Un seul processus migre à la fois (verrou en base, 150 s d'attente au plus, les autres
  démarrent sans bloquer) ; une migration qui échoue n'est pas enregistrée et repart au démarrage suivant.
  Le remplissage du `tsv` des métadonnées est borné à 30 s par démarrage (résumable).
- **Le worker est découpé** : `services/scheduler/` porte les 14 planificateurs dans une liste ordonnée (une
  fabrique par fichier), `services/job_politique.py` la politique pure (classes, budgets, priorités) et
  `services/purges.py` les purges ; `job_worker.py` passe de 1 579 à 728 lignes. Correction au passage :
  l'arrêt du worker oubliait d'annuler les planificateurs mails, contacts, agendas et tâches ; il les
  annule tous désormais. Le verrou d'avis des requêtes préparées passe de 771038 à 771039
  (il partageait sa clé avec l'ancienne migration du `tsv`).
- **Routeurs découpés à plat** : `system.py` (1 485 l.) → `system.py` + `system_ia`, `system_modeles`,
  `system_services` (testeurs en table), `system_internet`, `system_logs` ; `documents.py` →
  `documents_explorateur` + `documents_maintenance` + CRUD ; `dossiers.py` → `dossiers` + `dossiers_veille` +
  `dossiers_planning`. Les 506 routes sont identiques (OpenAPI comparé avant/après).
- **Quatre fonctions de plus de 150 lignes découpées** à comportement identique : `extraction.process_file`,
  `_enrich_sans_usage`, le générateur de contrat (sortie figée octet pour octet par 5 fichiers de référence
  fictifs) et `diagnostic_ia.analyser`.
- **Deux gardes de non-régression** : `tests/test_routes_resolution.py` (chaque route résout vers elle-même,
  nombre figé) et `tests/test_longueur_fonctions.py` (plafonds 800 l./fichier, 150 l./fonction, avec cliquet
  sur les 6 fichiers encore tolérés : extraction, grille_analyse, job_handlers, ollama_service,
  routers/inventaire, routers/emploi_domicile_visites).

### Après déploiement
- Rien à faire. Contrôle possible : journaux du backend au démarrage (13 lignes « Migration appliquée »,
  aucun ALTER) et `SELECT nom, duree_ms FROM schema_migrations`. Toute future modification du schéma = un
  nouveau fichier `backend/migrations/NNNN_….py` (plus de DDL dans `database.py`).
- `scripts/init-db.sql` reste monté comme amorce des bases neuves ; le schéma courant est tenu par les migrations.

### Pour les développeurs
- Les tests patchent désormais `routers.system_modeles.*`, `routers.system_services.*`,
  `routers.documents_maintenance.*`, `services.scheduler.synchro.*`, `services.scheduler.requetes.*`,
  `services.purges.*`. `job_worker` ré-exporte la politique (`classe_tache`, `CONCURRENCE_*`, `priorite`…).
  `make migrate` lance `init_db`. Plan : étape 14, fin de l'épic (restent les « bis »).

---

## [v1.303.0] — 2026-12-05 — L'extraction passe par le worker durable

### Changé
- **Déposer un fichier, un ZIP ou « Relancer l'extraction » enfile désormais une tâche durable** (type
  `extraction`, nouvelle classe de file `depot`, 2 à la fois, servie avant les lots) traitée par le worker,
  au lieu d'une tâche d'arrière-plan du processus web qui se perdait au redémarrage. Un redémarrage pendant
  une extraction la remet en file (3 reprises au plus) ; une archive refusée par l'antivirus échoue
  proprement, sans nouvel essai. Deux clics sur « Relancer » ne créent plus deux tâches : la seconde renvoie
  la tâche déjà en file.
- **Le plafond Tika vaut pour toute l'installation**, plus par processus : les 3 processus (2 API + worker)
  se partagent `tika_concurrence` envois simultanés grâce à un verrou en base (verrou d'avis PostgreSQL,
  `services/verrou_partage.py`). Un envoi attend sa place jusqu'à 30 min, puis la tâche échoue avec
  « tika occupé » sans réessai. Même mécanisme pour la transcription (1 à la fois, 1 h). Si la base est
  injoignable, le verrou se replie sur le sémaphore du processus et le journalise ; si le pool de connexions
  est saturé, il attend comme pour une place occupée.
- **Une seule liste de modules de tâches** (`services/jobs_registry.py`), chargée par le worker au démarrage :
  l'API en mode `RUN_WORKER=true` enregistre désormais les 20 modules, et non 11 (il manquait le rattrapage
  de nuit, les mails, les synchros contacts/agenda/tâches et le briefing).
- Connexions PostgreSQL longues (verrou tenu pendant Tika ou une transcription) protégées par un
  keepalive TCP (60 s / 10 s / 5 essais).

### Après déploiement
- Les tâches `extraction` que l'ancien mode avait laissées en attente ou en cours sont reprises par le
  worker : chacune se ré-extrait (sans doublon, le hash est reconnu) ou échoue avec « Fichier introuvable »
  si le fichier déposé a disparu. Aucune action à faire.
- Limite connue, écrite dans le code : la reprise des orphelins au démarrage suppose **un seul processus
  worker** (c'est le cas de tous les compose). Deux workers démarrés à des instants différents pourraient
  reprendre une tâche réellement en cours.

### Pour les développeurs
- `EchecAttendu` (classement_echecs) : échec définitif sans reprise, attrapé avant `Exception` dans
  `job_worker._run`. `extraction_factory.extraire_fichier` remplace `executer_extraction_fichier`.
  `job_worker.reprendre_orphelins()` extrait de `start()`. Plan : étape 12.

---

## [v1.302.0] — 2026-12-05 — Le métier sort des routeurs

### Changé (architecture, aucun changement d'écran)
- La logique métier que les tâches de fond rappelaient depuis la couche HTTP vit désormais dans des
  **services** : recherche (`search_service`), extraction (`extraction_factory`, `indexation_sources`),
  session et accès (`session_auth`, `acces.exiger_utilisateur`, `admin_identifie`), mails (`mail/vues`,
  `proprietaire`, `originaux`), contexte de génération (`generation_contexte`), comparatif
  (`compare_service`), maintenance des documents (`documents_maintenance`), planning des dossiers
  (`jalons_planning`, `agenda/vevent`, `dossiers_thematiques`), calcul des contrats (`contrat_calcul`).
  27 imports `services → routers` et 23 `routers → routers` disparaissent ; les routeurs ne font plus que
  du HTTP (`routers/search.py` passe de 740 à 70 lignes).
- **`tests/test_architecture.py`** interdit tout retour en arrière : aucun import de `routers` depuis
  `services`, `utils`, `models` ou le worker ; aucun routeur n'importe un autre routeur ; graphe d'import
  vérifié dans un processus neuf ; aucune fonction de plus de 150 lignes dans les fichiers touchés.
- `handler_comparatif` découpé (179 → 125 lignes), même séquence d'événements.

### Pour les développeurs
- Déplacements purs (noms conservés, seuls `embed_query`, `sur_postgres`, `utc`, `noms_utilisateurs`,
  `message_dict`, `index_local/index_smb` perdent leur `_`). Les tests patchent désormais les services
  (`services.extraction_factory.creer_service_extraction`, `services.search_service.*`,
  `services.compare_service._*`, `services.rapport_jobs._archiver_rapport`…). Plan : étape 11.

---

## [v1.301.0] — 2026-12-05 — Une carte, une fenêtre, un format de taille

### Changé
- **Une seule carte de document** dans la GED (résultats de recherche, grille, liste) : mêmes champs, mêmes
  actions (aperçu, fiche IA, télécharger l'original, copier le chemin, corbeille), même pastille de pertinence.
  Les cartes de résultat s'ouvrent aussi au clavier.
- **Une seule fenêtre modale** (Échap, clic sur le fond, focus déplacé puis rendu, lecteur d'écran) pour les
  confirmations de la GED et de la corbeille, le nouveau regroupement, les filtres sur mobile, les alertes, la
  fiche en tiroir, les fenêtres d'agenda et de mails. Une confirmation ouverte par-dessus une fenêtre se
  ferme seule à Échap.
- **Les tailles s'écrivent partout de la même façon** : « 1,5 Ko », « 5 Mo », « 1,2 Go » (virgule, une décimale,
  base 1024 ; base 1000 pour les tailles de modèles IA, « Go » au lieu de « GB »). Un fichier vide affiche
  « 0 o » au lieu de rien.
- **Glisser-déposer** (cartes et sections d'Administration, étagères du wiki, sections d'un dossier) : un seul
  mécanisme ; dans Administration, prendre une carte ne prend plus la section avec elle et Firefox est réparé.

### Pour les développeurs
- `components/ged/CarteDocument.tsx`, `components/common/Modale.tsx` (+ `useDessus` pour les confirmations),
  `utils/format.ts` (`formatOctets`), `hooks/useGlisserDeposer.ts` ; `DocumentCard` renommé `FicheDocument` ;
  plus d'`apiClient` hors `src/api/`. Test d'architecture `architectureEtape9.test.ts`. Plan : étape 9.
## [v1.300.0] — 2026-12-05 — Un seul explorateur de dossiers, partout

### Changé
- **Tous les parcours de dossiers ont la même colonne** (fil d'Ariane, barre de part en %, colonnes), celle de
  Rangement › Carte et de GED › Dossiers : choisir un dossier pour les Doublons, les Liens, le Rangement
  (« Déclarer ») ou les images de Maintenance ; **Créer › Parcourir** ; Paramètres › Sources › **Partages**,
  **Indexés** et **Explorer**. Cinq rendus maison disparaissent.
- **Créer › Parcourir** descend dossier par dossier (plus d'arbre déplié sur plusieurs niveaux) ; les cases en
  cascade, l'état « à moitié coché », le filtre et la recherche à plat sont conservés ; le menu
  Synchroniser / Réindexer passe par le bouton de la colonne Actions (plus de clic droit).
- **Paramètres › Sources › Explorer** : cases à cocher dans le tableau, « Tout cocher » agit sur le niveau
  affiché, les cases d'un autre niveau sont conservées en mémoire.
- **Partages** : triés par nombre de fiches, part en %, en-tête « Nom » ; les mentions « en panne »,
  « absent du NAS », « disparue(s) » passent sous le nom.
- Un dossier illisible ou une source qui refuse l'accès affichent la cause dans le tableau, pas seulement
  dans un message passager ; après une descente, le focus revient sur le fil d'Ariane.

### Refus assumés
- Le tableau garde les libellés « Cocher X » pour toutes les cases (au lieu de « Indexer X » / « Sélectionner X »).

### Pour les développeurs
- `components/explorateur/useNiveaux.ts` (chargement paresseux, fil en pile, réponse périmée ignorée) et des
  adaptateurs de source (`components/ged/sourceSmb.ts`, seul endroit qui appelle `sourcesApi.browse/shares`) ;
  `ExplorateurDossiers` reste un composant d'affichage. Plan : étape 8.

---

## [v1.299.0] — 2026-12-05 — Un worker surveillé, des connexions économisées

### Changé
- **Le worker a un battement** : il écrit l'heure toutes les 30 s ; Docker le déclare `unhealthy` si le battement
  a plus de deux minutes (un handler qui bloque la boucle se voit enfin). L'écriture ne peut pas elle-même
  bloquer le worker (délai de 10 s, verrou de 3 s).
- **Contrôle d'accès** : la session est relue en base au plus toutes les 5 s par processus au lieu d'à chaque
  requête (un onglet ouvert en interroge plusieurs par seconde). Déconnexion et blocage restent immédiats sur le
  processus qui les traite ; l'autre peut servir jusqu'à 5 s de plus.
- **Un client HTTP par service** (Ollama, Tika, Home Assistant, transcription, Voxtral) au lieu d'une connexion
  neuve par appel ; fermé proprement à l'arrêt.
- **Pool de base** réglable (`DB_POOL_SIZE` 5, `DB_MAX_OVERFLOW` 10 par défaut : 3 processus × 15 = 45 pour
  100 connexions) ; autovacuum plus fréquent sur `documents` et `embeddings` (réglage par table posé au démarrage).
- **nginx** : compression complète (vary, seuil, niveau, svg/json/polices), mise en tampon activée partout sauf
  sur les quatre routes en flux (génération, comparatif, chat, pull de modèle), cartes de source non servies.

### Étapes applicatives (Thomas)
- **Réglages mémoire PostgreSQL et limites par conteneur** : laissés en blocs **commentés** dans les deux compose
  avec la règle de calcul (shared_buffers ≈ 25 % de la RAM allouée à Postgres, effective_cache_size 50-75 %,
  work_mem, maintenance_work_mem, shm_size, mem_limit, wal_compression, max_wal_size, random_page_cost si SSD).
  Relever `free -m` sur le LXC 102, chiffrer, décommenter dans `/opt/docflow`, puis `docker compose up -d postgres`
  (coupure de quelques dizaines de secondes, à planifier) et `docker compose restart backend worker frontend`.
- Contrôler ensuite `docker compose ps` : le worker doit être `healthy` après la première minute.

### Pour les développeurs
- `services/battement_worker.py`, `outils/healthcheck_worker.py`, `services/http_partage.py` (client partagé,
  `vue()` par appel), cache de session dans `services/acces.py` (TTL 5 s, coupé dans les tests par le conftest).
  Plan : `docs/plan-coherence-structure-2026-12.md`, étape 16.

---

## [v1.298.0] — 2026-12-05 — Des requêtes qui ne décompressent plus 550 000 textes

### Changé
- **Compteurs de maintenance et filtres « avec / sans texte »** : ils lisaient la longueur du texte extrait de
  chaque fiche, ce qui obligeait PostgreSQL à **décompresser tous les textes** (toutes les 15 s pendant un lot
  IA). Ils lisent désormais `texte_len`, tenue à jour à chaque écriture, avec repli sur `octet_length` (lecture
  de l'en-tête seulement) pour les fiches anciennes : mesuré de 417 ms à 2 ms pour 20 000 fiches.
- **Lots sans texte** : « Relancer l'IA », les vecteurs manquants, l'analyse en lot, le rattrapage de nuit, le
  wiki, les doublons et les purges ne chargent plus le texte des fiches qu'ils parcourent ; les suppressions en
  masse passent par une seule requête par table au lieu d'une boucle.
- **Liste GED** : sans filtre, le total est **estimé** (`total_approx`) au lieu d'un `COUNT(*)` complet ; tri
  par date servi par un index.
- **Boîte à scans** : le rattachement des nouveaux scans ne se fait plus à chaque ouverture (toutes les 4 s),
  mais en fin de synchro, de capture et au démarrage du worker ; sa requête est servie par l'index des chemins.
- **Recherche sémantique** : la première passe peut renvoyer les 400 voisins demandés (`ef_search` aligné).
- **Index** créés par le worker sans bloquer (`CONCURRENTLY`) : date d'import, trigrammes du nom, vecteurs à
  remplir, et les trois clés étrangères vers `documents` qui rendaient les suppressions en masse très lentes
  (`reorg_moves`, `document_links`, contrats emploi à domicile).
- Tout `LIKE` sur un chemin échappe `_` et `%` (`utils/sql_like.py`) : plus de dossier voisin touché.

### Étapes applicatives
- **Remplissage de `texte_len` pour les fiches existantes : ARRÊTÉ par défaut.** Il réécrit chaque ligne et
  les deux index GIN (~40 à 55 Ko de journal par fiche). L'admin le lance quand le disque le permet : clé
  `texte_len_remplissage` = `1` (lots `texte_len_lot` = 1000, pause `texte_len_pause_s` = 10 s, soit ≈ 2 h pour
  550 000 fiches), puis `VACUUM (ANALYZE) documents`. Les compteurs sont justes sans lui.
- Les index lourds se créent ~20 s après le démarrage du worker : ligne « Requêtes préparées » dans ses journaux.
- Lancer une synchro de la source qui porte la boîte à scans si des scans attendaient hors synchro.

### Refus assumés
- L'index partiel sur la file des jobs proposé à l'audit n'est pas créé : l'ordre réel de réclamation ne
  l'utiliserait pas (mesuré). La réclamation par type reste à concevoir.
- Le repli insensible à la casse de la boîte à scans (parcours complet) ne tourne qu'une fois par heure.

### Pour les développeurs
- Règle ajoutée dans CLAUDE.md : jamais de `length(texte_extrait)`, lots via `_select_leger`, suppressions via
  `desindexation.retirer_selection`, toute FK vers `documents` indexée. Plan : étape 15.

---

## [v1.297.0] — 2026-12-05 — Des écrans qui se taisent quand rien ne bouge, Paramètres allégé

### Changé
- **Moins d'appels au serveur** : tous les rafraîchissements périodiques de l'interface (badge des tâches,
  sources indexées, en-tête, file IA, mails, pièces jointes, scans, wiki, notifications, mise à jour)
  se **mettent en pause quand l'onglet est caché**, reprennent aussitôt au retour, et ralentissent par quatre
  quand rien ne tourne. Le badge des tâches ne fait plus qu'un appel par relevé (`/api/jobs/summary`) au lieu
  de trois, et se réveille immédiatement quand on lance une tâche depuis l'écran.
- **Badge des tâches** : les dix dernières tâches, les tâches en cours avec leur estimation, et une ligne
  « N échec(s) ces 24 h » qui mène aux Journaux.
- **Compteurs de maintenance** (Paramètres) relus toutes les 60 s pendant un lot IA et dès la fin du lot,
  au lieu de toutes les 15 s : cette requête parcourait toute la table.
- **Paramètres** : la page de 3 300 lignes est découpée en 16 sections indépendantes
  (`components/settings/`), sans changement d'écran ni de comportement.

### Pour les développeurs
- `hooks/usePolling.ts` (pause onglet caché, intervalle au repos, réveil, pas de recouvrement) ; `GET
  /api/jobs/summary` (rôle utilisateur, index partiel sur les échecs) ; `jobsStore.signalerNouveauJob`
  appelé par la couche API quand une route crée un job. Plan : `docs/plan-coherence-structure-2026-12.md`,
  étape 17.
## [v1.296.0] — 2026-12-05 — Une seule source de configuration

### Corrigé
- **Barème emploi à domicile** (SMIC horaire, minimum garanti, date de vérification) : saisi dans Paramètres,
  il n'était **jamais enregistré** (clés inconnues du registre de configuration, écriture ignorée en
  silence). Il est à **ressaisir une fois** ; les contrôles de contrat s'activent ensuite.

### Changé
- **« Base > env » partout** : le modèle par défaut, le modèle d'embeddings, `num_ctx`, `keep_alive`, le
  modèle épinglé, le délai Ollama et le préchauffage se lisent au moment de l'appel via le registre de
  configuration. Changer `default_model` dans Paramètres agit sans redémarrage, y compris pour les
  générations qui ne précisent pas de modèle.
- **Préchauffage (prewarm) coupé par défaut**, conformément à la décision du 29/09 (il causait les évictions
  nocturnes) ; la base peut le rallumer. Le modèle de vision prend `OLLAMA_MODEL_OCR` pour défaut ; la
  dictée vidéo utilise une clé `voxtral_modele` (défaut `whisper-1`) au lieu d'un nom en dur.
- **Journal de démarrage « Configuration effective »** : Tika, Ollama, AIGUILLEUR, modèles, chacun avec sa
  source (base ou défaut), URL sans identifiant ni paramètre.
- Variables d'environnement lues directement (`CORS_ORIGINS`, `SYNOLOGY_TLS_NON_VERIFIE`, `AI_PROJECT`, `TZ`)
  passent par la configuration typée ; `OLLAMA_MODEL_FAST` et `OLLAMA_PREWARM_ENABLED` disparaissent (sans
  effet : ignorées si encore présentes) ; les exemples remplacent `mixtral` par `llama3.1`.

### Étapes applicatives
- Ressaisir le barème dans Paramètres › Emploi à domicile.
- Vérifier dans Paramètres › Services & modèles IA que `vision_model` vaut bien `qwen2.5vl:7b` et que
  `default_model` est le modèle voulu (il est désormais suivi partout).

### Pour les développeurs
- `tests/test_config_unique.py` échoue si un champ de `Settings` n'a plus de lecteur, si `settings.ollama_*`
  ou `os.environ` réapparaît hors de `config.py`/`runtime_config.py`. `utils/fuseau.py` est le seul
  helper de fuseau. Plan : `docs/plan-coherence-structure-2026-12.md`, étape 13.

---

## [v1.295.0] — 2026-12-05 — En-têtes web, clé de chiffrement, dépendances à jour

### Sécurité
- **En-têtes de sécurité** servis par le frontend : `Referrer-Policy`, `Permissions-Policy` (caméra et micro
  pour l'application seule, pas de géolocalisation), `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options`.
  Une **politique de contenu (CSP)** est posée en **mode observation** (`Content-Security-Policy-Report-Only`) :
  le navigateur signale dans sa console ce qu'elle bloquerait, sans rien bloquer. Elle passera en mode bloquant
  après vérification des consoles sur les deux routes (aperçu PDF, diaporama, wiki, mails, caméra, dictée).
- **Clé de chiffrement des identifiants** : peut venir d'un secret Docker (`SECRET_KEY_FILE`), sinon de
  `SECRET_KEY`, sinon du fichier `storage/.secret.key`, désormais écrit et relu en `0600`. Si une source est
  configurée mais vide ou illisible, le backend **refuse de démarrer** plutôt que de générer une clé neuve qui
  rendrait tous les identifiants illisibles. Un déchiffrement impossible est journalisé en erreur.
- **Dépendances montées** : FastAPI 0.136, Starlette 1.10, python-multipart 0.0.34, pydantic 2.14,
  cryptography 51, WeasyPrint 70, PyMuPDF 1.26, Markdown 3.8 ; `pip-audit` ne signale plus rien sur l'image.
  Les outils de développement (pytest, ruff, mypy) sortent de l'image de production (`requirements-dev.txt`).
  En développement, PostgreSQL et Tika n'écoutent plus que sur `127.0.0.1`.

### Refus assumés
- **FastAPI reste sous 0.137** : au-delà, les routes ne sont plus aplaties et le contrôle d'accès par route
  (`services/acces.py`) serait faussé. Un test (`test_routes_aplaties.py`) échoue si cette hypothèse tombe.
- `frame-ancestors 'self'` et non `'none'` : l'aperçu PDF de la GED est une iframe de la même origine.
- HSTS reste à poser côté proxy TLS (NPMplus).

### Étapes applicatives (à faire par l'admin, rien ne casse sans elles)
- **Secret Docker de la clé** : procédure en tête de `docker-compose.proxmox.yml` (copier la clé actuelle,
  jamais en générer une autre ; `diff` sans sortie avant de décommenter ; fichier lisible par l'uid 10001).
- **CSP en bloquant** : après contrôle des consoles, remplacer `Content-Security-Policy-Report-Only` par
  `Content-Security-Policy` dans `frontend/security-csp.conf`.

### Pour les développeurs
- Tests en conteneur : `docker build --target test …` (l'image de production n'a plus pytest), voir
  DEVELOPMENT.md. Plan : `docs/plan-coherence-structure-2026-12.md`, étape 3.

---

## [v1.294.0] — 2026-12-05 — Sorties réseau sous garde, connexion limitée, alerte si l'authentification est éteinte

### Sécurité
- **Le serveur ne sonde plus le réseau local pour un utilisateur.** L'URL d'un agenda iCal, l'hôte d'une boîte
  IMAP/SMTP ou d'un compte CalDAV/CardDAV n'est accepté que s'il est public, ou s'il figure dans la **liste
  blanche** `Hôtes du réseau local autorisés` (Paramètres › Authentification, admin). Au premier démarrage,
  cette liste est **pré-remplie** avec les hôtes du réseau déjà configurés (boîtes mail, comptes DAV, agendas
  iCal) : rien de ce qui marchait ne cesse de marcher. Tout refus ou échec donne le même message,
  « connexion impossible » : impossible de deviner quel port est ouvert.
- **Tentatives de connexion limitées par adresse** : 20 par minute et par adresse IP (et 50 en attente), au
  lieu d'une borne globale qu'un seul acteur pouvait saturer pour tout le monde. Derrière le proxy TLS, le
  réglage `Proxys de confiance` dit quelles adresses posent `X-Forwarded-For`.
- **Authentification éteinte = visible** : bandeau rouge dans l'interface, avertissement au démarrage,
  notification à l'administrateur. Rien ne change au comportement : l'API reste ouverte tant que l'admin ne
  l'active pas, mais plus en silence.
- **Rôle et blocage relus à chaque requête** : retirer un droit ou bloquer un compte prend effet à la requête
  suivante, plus à la session suivante.

### Étape applicative (faite au déploiement)
- `Proxys de confiance` = `172.16.0.0/12, 192.168.42.83` (réseaux Docker du LXC et NPMplus) : sans lui, tous
  les visiteurs HTTPS partageraient le même compteur de connexions.
- Relire la liste blanche pré-remplie dans Paramètres › Authentification et y ajouter les nouveaux hôtes LAN.

### Refus assumés
- La liste blanche est **par hôte**, tous ports et tous usages : c'est un périmètre de confiance, pas un
  réglage par service. Un nom autorisé n'est pas re-vérifié à chaque résolution (rebinding DNS accepté).
- Le défaut `auth_active` ne change pas.

### Pour les développeurs
- `services/destination_publique.verifier_hote` / `verifier_hote_sync` + `MESSAGE_UNIFORME` ;
  `services/reseau_amorcage.py` (drapeau `reseau_hotes_autorises_seed_fait`) ; colonne `oidc_tentatives.ip`
  ajoutée au démarrage ; `routers/auth.ip_source`. Plan : `docs/plan-coherence-structure-2026-12.md`, étape 2.

---

## [v1.293.0] — 2026-12-05 — Moins de code mort, un registre des modèles complet

### Changé
- **Frontend allégé** : sept composants jamais affichés (anciens explorateur de fichiers, zone de dépôt,
  navigateur de catégories, barre de recherche, presets de prompt), quatre hooks et leurs tests, la chaîne
  d'upload d'un store qui n'était plus appelée, et une quinzaine de méthodes d'API sans appelant sont
  retirés. Aucun écran ne change ; le bundle perd quelques kilo-octets.
- **Relancer l'extraction** d'une fiche ne tente plus de suivre le job depuis l'écran : l'avancement se lit
  dans la file des tâches, comme pour les autres traitements.
- **Deux routes sans client** sont retirées : la navigation dans un connecteur cloud et la purge de
  l'historique des rapports. La synchronisation d'une seule liste de tâches reste et est documentée.

### Corrigé
- **Registre des modèles** : la table des regroupements n'était connue de la création du schéma que par un
  effet de bord d'import. `models/__init__.py` exporte désormais tous les modèles et un test le vérifie dans
  un processus neuf.

### Pour les développeurs
- `python scripts/exports_inutilises.py` liste les exports du frontend jamais importés (tient lieu de knip,
  sortie 1 si la liste n'est pas vide ; `--types`, `--methodes` pour le détail). Les outils de mesure du RAG
  passent de `backend/utils/` à `backend/outils/`. Plan : `docs/plan-coherence-structure-2026-12.md`, étape 10.

---

## [v1.292.0] — 2026-12-05 — Contenus non fiables : export PDF, archives ZIP, cadre des prompts

### Sécurité
- **Export PDF** : le rendu n'accède plus à aucune ressource extérieure au document. Un Markdown qui
  contenait `<img src="file:///…">` ou un `<link rel="attachment">` pouvait faire lire un fichier du serveur
  par le moteur PDF : toute URL autre que `data:` est désormais refusée, le HTML issu du Markdown est assaini
  (balises et attributs actifs retirés, liens `http(s)` seulement, images intégrées seulement), le titre est
  échappé en HTML comme en CSS.
- **Archives ZIP** : l'antivirus examine l'archive AVANT Tika, comme pour les fichiers simples. Une archive
  infectée est refusée et supprimée ; une archive que l'antivirus n'a pas pu examiner (trop grosse, service
  injoignable) est refusée aussi, rien n'est indexé. Le motif est visible dans la file des tâches.
- **Prompts** : tout contenu venu de l'extérieur (document, mail, page web, fiche de modèle…) est présenté au
  modèle comme une **donnée non fiable**, entre délimiteurs, avec la consigne de ne jamais suivre une
  instruction qu'il contiendrait. Le cadre s'ajoute après le texte du prompt, qu'il soit d'origine ou retouché
  dans Paramètres : une retouche ne peut pas le retirer. Une trentaine de prompts sont couverts (rapport,
  chat, mails, Q&R, comparatif, grille, modèle, présentation, scans, dossiers, HuggingFace).

### Refus assumés
- Antivirus **désactivé** par la configuration : les archives passent, mais c'est journalisé à chaque fois.
- Le cadre des prompts est une couche de défense, pas une garantie : un modèle peut toujours se laisser
  influencer. Il n'a aucun outil, et rangements comme envois exigent un clic humain.

### Pour les développeurs
- Nouvelle dépendance `nh3` (assainisseur HTML). Module `services/pdf_securite.py` testable sans WeasyPrint ;
  le rendu réel est testé dans le conteneur. Plan : `docs/plan-coherence-structure-2026-12.md`, étape 1.

---

## [v1.291.0] — 2026-12-05 — La documentation de pilotage dit vrai : plans, ROADMAP, CLAUDE.md

### Changé (documentation seule, aucun changement de comportement)
- **Chaque plan** (`docs/plan-*.md`) commence par une ligne « État : terminé vX / en cours / dormant / abandonné ».
  Sept plans qui affirmaient « rien n'est codé » pour des fonctions en production sont corrigés ; les doublons
  sont fusionnés (connecteur HuggingFace → catalogue, logs-historique → observabilité, `PLAN-bookstak.md` →
  `docs/plan-bookstack-socle.md`). `docs/README.md` indexe les plans par thème ; `scripts/verifier-plans.py`
  échoue si un plan perd sa ligne d'état.
- **ROADMAP rangée par thème** (Créer, Documents & GED, IA, Rangement, Communication, Personnel & foyer,
  Intégrations, Sécurité & accès, Système), quatre blocs par thème (Fait / En cours / À faire / Idées), les
  décisions tranchées en une ligne chacune. Les 47 comptes rendus de séance partent intacts dans
  `docs/roadmap-archive.md` ; `scripts/compter_roadmap.py` prouve qu'aucune case n'est perdue.
- **CLAUDE.md** décrit l'application d'aujourd'hui : les modules par thème tels que le menu les range, les
  sources de vérité (modèles, `init-db.sql`, OpenAPI, `acces.py`) à la place de listes périmées, le flux
  d'extraction réel (synchro par profil, ClamAV, Tika principal et repli, jobs durables), le compose réel avec
  le worker, et les règles qui ne vivaient qu'en mémoire (jamais `/v1` d'Ollama, vitest depuis PowerShell,
  rangements par Thomas, interdiction `services → routers`).
- **README.md** réécrit au nom de Matothèque (plus de DocFlow, mixtral ni n8n).

### Requalifications assumées dans la ROADMAP
- SMTP (9 cases de septembre) → fait v1.232/v1.262 ; Mailjet → en cours ; « Regroupement par dossier source »
  → fait v1.272.0 ; étape 19 des mails → fait v1.277.0.

---

## [v1.290.0] — 2026-12-05 — Le menu rangé par thèmes, comme Paramètres

### Changé
- **Menu principal par thèmes** : Créer, puis des groupes repliables **Documents** (GED, Scans, Regroupements,
  Liens, Doublons, Rangement), **Communication** (Mails, Agenda, Tâches, Contacts), **Personnel & foyer**
  (Dossiers et leur arbre), **Intégrations** (Wiki, HuggingFace) et **Administration** (Administration,
  Journaux, Paramètres). Le groupe de la page ouverte est toujours déplié ; les autres gardent le choix de
  chacun. Les libellés sont ceux des thèmes de Paramètres.
- **Journaux** a enfin une entrée de menu (admin) : il n'était atteignable que depuis Paramètres.
- **Réception des docs** garde un seul nom et une seule place (Intégrations › Wiki), avec ou sans BookStack.
- Paramètres : **HuggingFace** passe dans Intégrations, **Demandes Mise à jour internet** dans Sécurité & accès.
- Le lien vers le dossier « Devenir parent » depuis Paramètres est construit depuis les dossiers existants ;
  s'il n'est pas installé, c'est dit, au lieu d'un lien mort.

### Refus assumés
- La page **Administration** reste ouverte au rôle utilisateur : elle porte l'aide à la déclaration
  (décision v1.147.0). Doublons et Rangement restent réservés aux admins, dans le groupe Documents.
- Le pied de menu « Ollama · Tika · pgvector », texte figé sans lien avec l'état réel, est retiré : les
  voyants de l'en-tête font foi.

### Pour les développeurs
- Le menu est une donnée pure (`components/layout/menuDefinition.ts`) testée contre les routes d'`App.tsx` :
  une route sans entrée ou une entrée sans route fait échouer la suite. Les 7 thèmes vivent dans
  `utils/themes.ts`, partagé avec Paramètres. Plan : `docs/plan-coherence-structure-2026-12.md`, étape 7.

---

## [v1.289.0] — 2026-12-05 — Un traitement par partage : tout, texte sans IA, ou catalogue seul

### Ajouté
- **Colonne « Traitement »** dans le tableau des partages (Paramètres › Sources) : ce que Matothèque fait
  d'un fichier qui **arrive** dans ce partage.
  - **Tout traiter** : comme avant.
  - **Texte sans IA** : texte et étiquettes lus, recherche par les mots ; ni fiche IA, ni transcription,
    ni vecteurs.
  - **Catalogue seul** : nom, taille et date, sans même ouvrir le fichier.
- « Relancer l'IA », les vecteurs manquants et le rattrapage de nuit **respectent ce réglage** : ils ne
  rendent pas l'IA à un partage qui en est privé.

### Refus assumés
- Changer de traitement **ne retraite rien** : les fiches IA déjà faites restent, rien n'est mis en file.
- Un scan finalisé à la main et « Forcer l'analyse » sur une fiche gardent leur IA : ils sont demandés.

### Étape applicative
- Faite au déploiement : le partage `music` passe en « Texte sans IA » (décision P4). Les 23 222 morceaux
  déjà enrichis gardent leur fiche.

---

## [v1.288.0] — 2026-12-04 — Les partages du NAS, un par un, dans Paramètres › Sources

### Ajouté
- **Sous chaque source réseau, ses partages** : une ligne dit combien sont suivis et nomme ceux en panne
  (en rouge). Dépliée, un tableau : fiches, volume, dernière synchro et son bilan, fréquence propre ou
  « comme la source », et un bouton pour synchroniser **ce partage seul**.
- **Suivre / ne plus suivre un partage** d'une case. Ne plus suivre arrête ses synchros ; ses fiches restent
  dans l'index, aucun fichier n'est touché. Un partage déjà suivi par une autre source du même NAS est
  signalé (« par … ») et ne peut pas être suivi deux fois.

---

## [v1.287.0] — 2026-12-04 — Outil de fusion `home` → `homes/Tom`, éprouvé sur une copie de la prod

### Ajouté
- **`python -m outils.fusion_partages`** (en ligne de commande sur le serveur, aucune route) : fusionne les
  fiches du partage `home` dans celles de `homes/Tom`, le même dossier du NAS indexé deux fois. Simulation
  par défaut ; application par lots, reprise possible, refusée si le nombre de paires a changé depuis la
  simulation ; journal `fusion_fiches`. Rien n'est perdu : la fiche gardée reçoit le texte, la fiche IA, les
  vecteurs et l'historique qui lui manquent. **Pas encore appliqué en prod** (attend le feu vert).

### Corrigé
- **12 fiches IA impossibles à modifier** (entités enregistrées comme JSON `null` ou tableau) : le
  déclencheur de la recherche les refusait ; elles comptent désormais pour « sans entités ».
- **Copies devenues invisibles** quand leur original quitte l'index (corbeille, désindexation, purge) :
  la plus ancienne copie restante devient l'original, au démarrage puis toutes les 5 minutes. Rattrape
  3 archives du dossier mariage depuis la purge du 04/12.

### Étapes applicatives
- Aucune au déploiement (table et déclencheur se mettent à jour seuls). La fusion elle-même est une action
  explicite, après sauvegarde de la base : voir `docs/plan-partages-nas.md`, étape 5.

---

## [v1.286.0] — 2026-12-04 — Un fichier déplacé sur le NAS garde sa fiche

### Ajouté
- **Déplacement en deux temps reconnu** : un fichier copié puis supprimé à deux synchros d'écart, ou
  déplacé d'un dossier de 1er niveau à un autre, n'est plus « une fiche absente + une fiche nouvelle à
  retraiter ». Dans le même partage et sur 30 jours (même nom, même taille, sans ambiguïté), l'ancienne fiche
  — texte, fiche IA, historique, liens — reprend la nouvelle adresse. Une copie récente qui a déjà sa propre
  valeur (saisie à la main, versions, traitement plus avancé) n'est jamais retirée.

### Modifié
- **Chaque partage est lu avec le compte de la source qui le suit** (ouverture d'un document, corbeille,
  scans, traitements) — plus « la plus ancienne source du NAS ». Rien ne change tant qu'une seule source suit
  les partages, ce qui est le cas aujourd'hui.

---

## [v1.285.0] — 2026-12-04 — Synchro du NAS partage par partage

### Ajouté
- **Les nouveaux dossiers d'un partage sont découverts** : la synchro lit la racine de chaque partage suivi
  au lieu de se limiter aux dossiers déjà indexés (3 dossiers de `Partage-Nas-Mato`, 3 de `music`, et ceux
  de `Scan` n'étaient jamais vus). Dans `homes` et `home` (un dossier par compte), un nouveau dossier est
  seulement signalé, pas indexé d'office.
- **Les fichiers posés à la racine d'un partage sont synchronisés** (les PDF à la racine de `Scan`) ; ils ne
  font plus échouer la synchro (`photo` : 175 échecs en 3 jours).
- **Un partage qui ne répond plus est signalé une fois** dans la cloche (`Scans_Epson`, disparu du NAS) : ses
  synchros sont suspendues, aucune fiche n'est marquée absente, elles reprennent seules à son retour.

### Corrigé
- Une seconde source sur le même NAS (*Docs-application*) ne re-parcourt plus tout l'index de l'hôte avec son
  propre compte quand on clique « Synchroniser ».

### Étape applicative
- Aucune : la colonne `decouverte` s'ajoute seule au démarrage (coupée pour `homes` et `home`).

---

## [v1.284.1] — 2026-12-04 — Les partages du NAS connus un par un (préparation)

### Ajouté
- **Table des partages suivis** (`source_partages`) : au démarrage, une ligne par partage du NAS déjà
  indexé (9 en prod), rattachée à la source qui le lit, avec la date de sa dernière synchro réussie. Rien
  ne change encore à l'usage : c'est la base des synchros par partage (fichiers de racine, nouveaux dossiers
  découverts, partage en panne signalé une fois) et du bloc par partage dans *Paramètres › Sources*.

### Choix assumés
- Aucune fiche n'est modifiée, aucun réglage n'est écrasé : la table ne fait que se compléter.
## [v1.284.0] — 2026-12-04 — Briefing du foyer pour Home Assistant

### Ajouté
- **Briefing du foyer** (`GET /api/briefing/foyer`) : pour le compte Home Assistant « famille », les
  échéances des dossiers des 7 prochains jours, dites à la famille (« Bonjour la famille ! … Pour la
  famille : dans 2 jours, Choisir la crèche (dossier Devenir parent). Pour Mlb : … »). Même format que
  `/api/briefing/voix` (`jour`, `texte`, `par`, `elements` avec `concerne` / `personne` / `date`).
  HA l'appelle avec le jeton personnel de n'importe quel membre du foyer.

### Choix assumés
- **Rien de personnel** dans le briefing du foyer : ni agenda, ni tâche, ni mail, même si le jeton
  utilisé est celui de Thomas ou de Marie-Laure. Seul le planning commun des dossiers (celui que la cloche
  montre à tous) en sort.
- **Pas d'IA, pas de tutoiement** : le texte s'adresse à la famille, calculé à l'appel.
- **L'agenda « famille » n'y est pas** : Home Assistant le lit lui-même et l'ajoute. Matothèque ne connaît
  pas encore d'événement « famille » (idée notée dans la ROADMAP : un événement marqué « famille » visible
  dans l'agenda de chacun).

### Étapes applicatives
- Aucune côté Matothèque. Côté HA : brancher la branche « famille » du script sur
  `/api/briefing/foyer`, avec un jeton existant (aucun jeton « foyer » à créer).

---

## [v1.283.0] — 2026-12-04 — Contacts, Nounou et mails reliés

### Ajouté
- **Fiche contact** : l'intervenant du module Nounou qui a le même e-mail ou le même téléphone (un clic ouvre
  sa fiche dans le dossier) et les derniers mails reçus de cette personne. Rien n'est stocké : le lien se
  recalcule à chaque ouverture, il ne se périme pas quand on corrige un numéro.
- **Fiche d'un intervenant Nounou** : « Dans vos contacts » mène à sa fiche contact ; sinon « Ajouter aux
  contacts » la prépare (nom, téléphone, e-mail), rien n'est créé avant « Enregistrer ».

### Corrigé
- Un lien vers une sous-partie de l'emploi à domicile (`?onglet=contrat`, par exemple celui de l'aide à la
  déclaration) ouvrait l'onglet Ressources du dossier au lieu de l'emploi à domicile.

### Choix assumés
- Pas de lien aux dossiers en dehors de l'emploi à domicile : un dossier ne porte pas de personnes par
  ailleurs (les jalons visent un compte du foyer, pas un contact).
- Sources Google / Microsoft des contacts : toujours pas faites — elles demandent une sortie Internet
  confirmée et des comptes à brancher.

---

## [v1.282.0] — 2026-12-03 — Une doc d'appli citée une seule fois dans les réponses

### Modifié
- **Questions IA (mode Question et « Discuter avec l'IA »)** : un guide d'application déjà publié dans le
  wiki n'est plus cité deux fois — la page du wiki répond, la copie de la GED est écartée. La GED garde ces
  documents (versions, recherche à l'écran), et un PDF ou un guide pas encore publié reste interrogeable.

---

## [v1.281.0] — 2026-12-03 — La doc des applications se lit dans le wiki

### Ajouté
- **Un `.md` déposé par une application est publié dans BookStack** (dossier `Docs-applications` du NAS).
  Même nom de fichier = même page, mise à jour seulement si le texte change ; l'en-tête est retiré ; le
  fichier reste sur le NAS et la GED garde ses versions. Il faut que l'application soit déclarée dans
  *Paramètres › Passerelle de publication* (sinon : « en attente », avec le motif).
- **Wiki › Réception des docs** remplace « Doc des applis » dans le menu : par application, l'état de la
  publication (publiée, ou en attente et pourquoi), **lire dans le wiki**, la version, l'historique et
  l'alerte à 90 jours. Un PDF, qui n'a pas de page de wiki, s'ouvre toujours dans la GED.

### Choix assumés
- L'étape « arrêter l'index GED de ces docs » n'est **pas** faite : telle qu'écrite, elle coupait aussi le
  relevé du NAS, vidait l'écran de supervision et faisait disparaître les PDF. Une autre façon d'éviter les
  réponses en double est proposée dans le plan, à valider.

### Étape applicative
- Déclarer **`composeur-yealink`** dans *Paramètres › Passerelle de publication*, avec le livre où publier
  son guide : sans cela, il reste « en attente ». La prod n'a aujourd'hui que foulée, gestion-projet-appli
  et sapyn.

---

## [v1.280.0] — 2026-12-03 — Qui vous écrit : l'expéditeur relié à vos contacts

### Ajouté
- **Dans un mail ouvert, à côté de « De : »** : si l'expéditeur est dans vos contacts, son nom mène à sa
  fiche ; sinon **Créer le contact** ouvre une fiche nouvelle, nom et adresse déjà remplis (écrite dans
  votre carnet, donc aussi sur le téléphone). Rien ne s'affiche si vos carnets sont injoignables.

---

## [v1.279.0] — 2026-12-03 — Un rendez-vous ou une tâche depuis un mail

### Ajouté
- **« Rendez-vous » et « Tâche » dans un mail ouvert** (*Mes mails*). L'IA **locale** lit le mail et remplit
  la fenêtre : titre, date, heures, lieu (rendez-vous) ; titre, échéance, priorité (tâche) ; la note garde le
  détail utile et finit par « Depuis le mail … ». On relit, on corrige, on enregistre : le rendez-vous part
  dans l'agenda Matothèque, la tâche dans la liste par défaut — donc sur le téléphone et dans Home Assistant.
  Rien n'est créé avant ce clic. IA indisponible : la fenêtre s'ouvre quand même, avec l'objet du mail.
- **Le lien est gardé** : icône sur les mails qui ont déjà servi ; « Depuis le mail … » dans le détail d'un
  rendez-vous et d'une tâche ramène au mail d'origine.
- **Un mail qui se contredit est signalé** : « mardi 6 janvier » alors que le 6 janvier est un mercredi
  (vérifié par le programme, pas par l'IA, qui calcule mal les jours de la semaine).

### Choix assumés
- Le modèle est celui des **rapports** (ministral-3:14b), pas celui de l'enrichissement : essayé sur de vrais
  mails, llama3.1 abîmait les accents une fois sur deux (« crìhe » pour « crèche »).
- L'expéditeur n'est **pas** ajouté comme participant du rendez-vous : sur le Synology, un participant peut
  déclencher l'envoi d'une invitation par mail.

### Documentation
- Aide « Écrire, répondre et transférer un mail » : nouvelle section « Un rendez-vous ou une tâche depuis
  un mail » (page du wiki mise à jour).

---

## [v1.278.0] — 2026-12-03 — Le ✉ signale les mails prioritaires

### Ajouté
- **Pastille rouge sur le ✉ de l'en-tête** : le nombre de mails *prioritaires* pas encore traités, toutes
  mes boîtes. Un clic ouvre *Mes mails* filtré sur « Prioritaire ». Le compteur baisse dès qu'un mail est
  traité, sans recharger la page. Sans prioritaire en attente, le ✉ garde sa pastille bleue des non-lus.

### Modifié
- Le ✉ n'interroge plus le serveur de son côté : ses compteurs arrivent avec la cloche, déjà relue chaque
  minute (une requête de moins par minute et par onglet ouvert).

### Documentation
- Aides publiées dans le wiki (*Matothèque › Utilisation*) : « Comment Matothèque range vos disques »,
  « Écrire, répondre et transférer un mail depuis Matothèque », « Parcourir vos documents dossier par
  dossier », « Comment l'IA propose où ranger un scan ».

---

## [v1.277.0] — 2026-12-03 — Rangement et Mails vérifiés de bout en bout

### Corrigé
- **Les pièces jointes de certains serveurs mail n'étaient jamais proposées au rangement.** La relève lit
  la structure de chaque mail pour y trouver les pièces jointes ; elle ne la reconnaissait que si le serveur
  donnait le numéro du mail AVANT la structure. Les serveurs qui le donnent après (permis par la norme
  IMAP) voyaient leurs mails marqués « avec pièce jointe » mais sans aucune pièce à ranger. Les mails déjà
  relevés de ces boîtes ne sont pas relus : seuls les nouveaux en profitent.

### Ajouté
- **Aide « Comment Matothèque range vos disques »**, avec un lien « Comment ça marche ? » en haut de
  *Rangement*. L'en-tête de l'écran ne dit plus « lu sans jamais rien modifier » : il dit que rien ne bouge
  sans validation, qu'on range par lots et que chaque lot s'annule.
- **Bancs de bout en bout** (`scripts/e2e-modules/lancer.sh`, pour le développement) : Rangement (carte →
  plan → lot rangé → annulé, vérifié sur le disque) et Mails (boîte → relève → lecture → brouillon → envoi →
  pièce jointe vers la GED, sur un vrai serveur de mail jetable). C'est ce banc qui a trouvé le défaut
  ci-dessus. Clôt l'étape 19 et le plan d'intégration Rangement + Mails.

### Étape applicative
- **Thomas : publier deux pages dans le wiki**, livre *Matothèque › Utilisation*, sous leur titre exact :
  `docs/aide/rangement.md` (« Comment Matothèque range vos disques ») et `docs/aide/mails-ecrire.md` (« Écrire, répondre et transférer un mail depuis Matothèque »).
  Tant qu'elles n'y sont pas, le lien « Comment ça marche ? » ne trouve rien.

## [v1.276.0] — 2026-12-03 — Wiki : réindexé automatiquement chaque nuit

### Ajouté
- **Le wiki BookStack est réindexé chaque nuit à 03:30** (heure de Paris, après le rattrapage de 02:00).
  Une page créée ou modifiée dans BookStack est ainsi trouvée par les questions (Assistant, chat) dès le
  lendemain, sans cliquer « Indexer le wiki ». Seules les pages changées sont relues ; les pages supprimées
  quittent l'index.
- Sur *Wiki › Liste des livres*, une ligne dit si la réindexation automatique est active et quand le wiki a été
  indexé pour la dernière fois (automatiquement ou à la main, et combien de pages ont changé). L'administrateur
  peut la couper ou changer l'heure au même endroit.
- Pas de doublon : rien n'est lancé si une indexation du wiki attend ou tourne déjà, ni si BookStack n'est pas
  configuré. La tâche respecte la pause IA et la plage horaire des tâches de fond.

### Étape applicative
- Aucune : la première réindexation automatique part la nuit suivante.

## [v1.275.0] — 2026-12-02 — Menu réduit : un clic sur le logo

### Ajouté
- **Un clic sur le logo Matothèque réduit le menu de gauche à ses icônes** (56 px au lieu de 208), sur
  ordinateur. Les icônes restent cliquables, leur nom s'affiche au survol et la page en cours reste
  surlignée. Le bouton **⟩** en bas de la colonne le rouvre.
- Le choix est **mémorisé sur l'appareil** : le menu reste réduit d'une page à l'autre et après un
  rechargement.
- En mode réduit, Dossiers et Wiki n'affichent que leur icône (Wiki mène à la liste des livres) ; on
  rouvre le menu pour leurs sous-menus.
- **Sur téléphone, rien ne change** : le menu reste le tiroir qui s'ouvre avec ☰.

### Étape applicative
- Aucune.

## [v1.274.0] — 2026-12-02 — Agenda : renommer un agenda

### Ajouté
- **Crayon ✎ à côté du nom de chaque agenda**, dans *Paramètres › Agendas et contacts › Agendas affichés* :
  « tclement » peut s'appeler « PRO-MIS ». Entrée enregistre, Échap annule. Le nom sert partout dans
  Matothèque (vue Agenda, réglages) ; **rien n'est renommé chez le fournisseur** (PRO-MIS, Synology, Google).

### Étape applicative
- Aucune.

## [v1.273.1] — 2026-12-02 — Agenda : PRO-MIS se relit comme sur le téléphone

### Corrigé
- **L'agenda PRO-MIS (CalDAV) ne se relisait plus dans Matothèque** : sa demande « les rendez-vous entre
  telle et telle date » dépasse la minute sur le Dolibarr de PRO-MIS, et ses deux liens iCal plantent côté
  serveur (HTTP 500, vérifié depuis le LXC et depuis le PC). Matothèque le lit désormais **comme DAVx⁵ sur
  le téléphone** : la liste des événements, puis leur contenu **par paquets de 50**, le tri par date étant
  fait dans Matothèque.
- La bascule est **automatique** : un agenda CalDAV qui dépasse le délai est relu aussitôt de cette façon,
  et le reste ensuite (sans attendre de nouveau la minute). Le Synology, qui répond vite, ne change pas.
- Un **événement illisible** (date mal formée…) est ignoré et compté dans les journaux, au lieu de faire
  échouer tout l'agenda.

### Inchangé
- L'écriture (rendez-vous créés dans Matothèque, jalons des dossiers) reste en CalDAV, modifiable et
  supprimable comme avant.

### Étape applicative
- Aucune : la prochaine synchronisation (toutes les 16 minutes), ou « Synchroniser », bascule l'agenda.
- À signaler à PRO-MIS : son export iCal (`custom/cdav/ics.php`) répond **HTTP 500** sur les deux liens.

## [v1.273.0] — 2026-11-30 — Agenda : relire un agenda CalDAV par son lien iCal (PRO-MIS)

La v1.272.2 a donné 60 secondes à la relecture CalDAV : ce n'est pas assez pour PRO-MIS (mesuré en prod :
abandon à 60,1 s). Son module CalDAV relit tous les événements du compte à chaque demande, alors que son lien
iCal répond aussitôt.

### Ajouté
- **« Relire par un lien iCal… »** sous chaque agenda CalDAV, dans *Paramètres › Agendas et contacts*. La
  **relecture** passe par le lien iCal, l'**écriture** reste en CalDAV : les rendez-vous créés dans
  Matothèque et les jalons des dossiers continuent d'arriver dans PRO-MIS, et ce que Matothèque a écrit
  reste **modifiable et supprimable** depuis l'agenda. Les rendez-vous créés directement dans PRO-MIS
  s'affichent en lecture seule. « Revenir à la relecture CalDAV » annule.
- Le lien est vérifié (lu une fois) avant d'être enregistré, **chiffré**, et jamais réaffiché. C'est une
  sortie Internet : elle est confirmée avant le premier appel.

### Modifié
- Un agenda CalDAV n'est plus étiqueté « Synology » quel que soit son serveur : il porte « CalDAV » (ou
  « CalDAV · relu par iCal »).

### Étape applicative (Thomas)
1. *Paramètres › Agendas et contacts* › agenda **PRO-MIS** (CalDAV) › **Relire par un lien iCal…** : coller
   le lien « Complet » de PRO-MIS, puis **Utiliser ce lien**.
2. **Retirer les deux abonnements iCal PRO-MIS** (« Complet » et « Sans label ») de la liste : c'est le
   même agenda, sinon chaque rendez-vous s'afficherait deux ou trois fois.

## [v1.272.2] — 2026-11-30 — Agenda : un serveur lent n'est plus « injoignable »

### Corrigé
- **L'agenda CalDAV de PRO-MIS restait en erreur « Serveur injoignable : délai de réponse dépassé »**
  depuis qu'il est relié (30/11, 14 h 57). Le serveur répondait, mais il lui faut plus de 15 secondes pour
  envoyer les rendez-vous de la période relue (60 jours en arrière, 400 en avant). La relecture d'un agenda
  CalDAV a maintenant **60 secondes** ; la connexion, elle, reste limitée à 10 secondes, pour qu'un serveur
  vraiment injoignable soit toujours signalé vite.
- Si un serveur dépasse encore ce délai, le message le dit : « Le serveur met trop de temps à envoyer cet
  agenda », et non plus « injoignable ». La durée de chaque relecture est notée dans les journaux.

### À savoir
- Les jalons des dossiers étaient bien publiés dans cet agenda pendant la panne : seule la relecture
  échouait, et la vue Agenda gardait la copie précédente.
- Les deux liens iCal PRO-MIS (« Complet » et « Sans label ») sont **le même agenda** : chaque rendez-vous
  s'affiche donc en double. N'en garder qu'un, dans *Paramètres › Agendas et contacts*.

### Étape applicative
- Aucune : la prochaine synchronisation (toutes les 16 minutes) se fait avec le nouveau délai, ou tout de
  suite avec « Synchroniser ».

## [v1.272.1] — 2026-11-30 — Retirer un dossier de l'index : en une à deux secondes

### Modifié
- **Sources › Indexés › Retirer de l'index** est passé d'environ **50 secondes à moins de 2 secondes**
  pour un dossier de 42 857 documents (mesuré sur une base de test PostgreSQL de 300 000 documents).
  Les documents étaient supprimés un par un ; ils le sont maintenant en une fois par dossier.
- Même résultat qu'avant : les documents du dossier et tout ce qui leur est rattaché (analyse IA,
  passages de recherche, versions, tâches) disparaissent de la GED ; les **fichiers du NAS ne sont
  jamais touchés**.

### Étape applicative
- Aucune.

## [v1.272.0] — 2026-11-29 — Un seul explorateur de dossiers : GED › Dossiers, Sources, Rangement

La GED, les Sources et la Carte du Rangement parcourent maintenant les dossiers avec le même
explorateur (maquette A choisie par Thomas) : emplacements en cartes à gauche ; à droite, le fil
d'Ariane, un bandeau de totaux et le tableau trié du plus gros au plus petit, avec la **part écrite en %**
à côté de la barre.

### Ajouté
- **GED › Dossiers** (bouton à côté de « Tout afficher ») : la GED dossier par dossier. La part se compte
  en nombre de documents ; colonnes *Documents*, *Sans texte* (introuvables par la recherche) et *État*
  (« indexé », « en cours », « en erreur », écrit en toutes lettres). Un clic sur un fichier ouvre sa
  fiche. L'adresse suit le dossier : *Précédent* remonte d'un niveau, et un lien copié rouvre ce dossier.
- `GET /api/documents/dossiers` : les compteurs sont calculés par la base (et non plus en rapatriant
  chaque chemin), avec un index adapté aux recherches par début de chemin. Copies exclues, comme partout.

### Modifié
- **Sources › Indexés** passe au même rendu. Cocher un dossier retire tout ce qu'il contient : ses
  sous-dossiers affichent « compris dans la sélection ». La confirmation dit combien de documents
  partiront. La colonne *Surveillance* (comparer un dossier au NAS à intervalle) est conservée.
- **Rangement › Carte** : même rendu qu'avant, désormais fourni par l'explorateur commun.

### Corrigé
- **Retirer un dossier de l'index pouvait en retirer d'autres** : un nom contenant `_` ou `%` (ex.
  « 100%_net ») retirait aussi les dossiers voisins qui lui ressemblaient (« 100xyz_net »). Seul l'index était
  touché, jamais les fichiers du NAS.

### Étape applicative
- Aucune : l'index se crée seul au démarrage du backend (quelques secondes sur la base de prod).
- Aide à publier par Thomas dans *Matothèque › Utilisation* : `docs/aide/explorateur-dossiers.md`, titre
  « Parcourir vos documents dossier par dossier ».

## [v1.271.1] — 2026-11-29 — Mails : « Mes boîtes » ouvert à tous

### Corrigé
- **Un utilisateur non administrateur ne pouvait ni ajouter sa boîte mail, ni régler sa signature** : le
  lien *Mes boîtes* menait à *Paramètres*, réservé aux administrateurs, alors que les boîtes sont
  personnelles. L'écran est désormais servi dans **Mes mails › Mes boîtes** (`/mails/boites`), ouvert à
  tous : ajouter, tester, relever, supprimer sa boîte, régler sa signature.
- Le retour de **« Connecter ma boîte Microsoft 365 »** arrive sur *Mes boîtes* au lieu de *Paramètres* :
  un utilisateur tombait sur « réservée aux administrateurs » juste après s'être connecté.
- Les messages d'aide (« ajoutez une boîte », « réglez la signature », « pas de serveur d'envoi »)
  renvoient vers *Mes mails › Mes boîtes*.

### Inchangé, volontairement
- L'encart **« Application Microsoft »** (identifiants de l'application déclarée chez Microsoft) reste
  un réglage système : visible des seuls administrateurs, qui retrouvent aussi *Boîtes mail* dans
  *Paramètres*.

### Étape applicative
- Aucune.

## [v1.271.0] — 2026-11-29 — Mails : répondre à tous, transférer, nouveau mail, pièces jointes et modèles

Fin de l'étape 16 du plan mails : la fenêtre « Répondre » de la v1.262.0 devient la fenêtre de
rédaction de tous les cas. Même garde-fous : rien n'est écrit dans la boîte ni envoyé sans un clic sur
« Créer le brouillon » ou « Envoyer maintenant », chaque envoi est inscrit au journal (qui, à qui, objet,
noms des pièces — **jamais le corps**), et une boîte n'écrit que pour son propriétaire.

### Ajouté
- **Répondre à tous** : l'expéditeur en « À », les autres destinataires du mail en « Cc » — sans
  vous-même ni doublon. La conversation est suivie (`In-Reply-To`, `References`).
- **Transférer** depuis Matothèque (au lieu d'ouvrir la messagerie de l'appareil) : le mail d'origine
  est recopié sous votre mot, **ses pièces jointes sont jointes** (case pour les retirer), objet
  « Tr: ». Un mot d'accompagnement est facultatif. Un transfert ne change pas le statut du mail.
- **Nouveau mail** (bouton dans *Mes mails*) : choix de la boîte d'envoi quand on en a plusieurs.
- **Joindre des fichiers** depuis le poste, dans tous les cas (au plus 10 Mo ajoutés — le proxy TLS
  refuse au-delà ; 20 pièces et 20 Mo pour le mail entier). Un fichier texte garde son encodage.
- **Modèles de mail** (bouton *Modèles* dans *Mes mails*, et « Insérer un modèle… » dans la fenêtre) :
  - quatre modèles par défaut (accusé de réception, demande d'un document, relance, remerciement),
    **retouchables** ; **↺ « Revenir au défaut »** rend leur texte d'origine ;
  - vos propres modèles (50 au plus) ;
  - marqueurs remplis à l'insertion : `[[PRENOM]]`, `[[NOM]]`, `[[DATE]]`, `[[EXPEDITEUR]]`,
    `[[OBJET]]`. Un marqueur inconnu est **refusé à l'enregistrement** (il partirait tel quel) ;
  - personnels : vos modèles et vos retouches ne sont visibles que par vous ;
  - l'objet d'un modèle ne remplit qu'un **nouveau** mail à l'objet vide (une réponse garde « Re: ») ;
    un texte déjà écrit n'est remplacé qu'avec votre accord.

### Refus assumés
- **Pas de marqueur d'image** (`[[MAIL_LOGO_ENTETE]]` de l'appli d'origine) : les mails partent en
  texte brut.
- Les modèles ne sont **pas dans Paramètres** : la page est réservée aux administrateurs, or chacun a
  les siens.

### Étape applicative
- Aucune : la table `mail_modeles` se crée seule au démarrage.

---

## [v1.270.0] — 2026-11-29 — Agenda : un interrupteur par agenda, dans Paramètres

### Ajouté
- **Interrupteur « affiché dans Agenda »** devant chaque agenda d'un compte, dans *Paramètres ›
  Agendas et contacts* (Synology, PRO-MIS…). Allumé la première fois, l'agenda est ajouté à la vue
  Agenda et relu tout de suite ; éteint, il est **masqué** (plus relu, plus affiché) mais garde sa
  couleur et ses réglages ; rallumé, il est relu aussitôt. Les listes de tâches seules et les carnets
  d'adresses n'en ont pas.
- Masquer l'**agenda Matothèque** demande confirmation : les rendez-vous créés ici continuent d'y être
  écrits, mais ne s'affichent plus.

### Modifié
- La case « Affiché » de la liste « Agendas affichés » devient le même interrupteur. Les boutons
  « + agenda » sous cette liste disparaissent : l'interrupteur du compte les remplace.

### Étape applicative
- Les agendas des comptes ajoutés récemment ne s'affichaient pas parce qu'ils n'avaient jamais été
  ajoutés à la vue : allumer leur interrupteur dans *Paramètres › Agendas et contacts*.

---

## [v1.269.0] — 2026-11-29 — Rangement : réunir les sagas de films dans un dossier

### Ajouté
- **Encart « Sagas de films »** dans *Rangement › Plan de classement*, au-dessus des lots. Il propose de
  réunir les films d'une même suite (Dune, Astérix, Avatar, James Bond 007…) dans un dossier
  `<rubrique>/<nom>`, pour les rubriques **Films** et **Dessins Animes** seulement :
  - **Plex d'abord, tout de suite** : ses collections (« Dune Collection » → dossier `Dune`, nom court
    sans « Collection ») ;
  - **l'IA locale ensuite, la nuit**, pour les films que Plex ne range dans aucune collection. Elle ne
    voit que les noms de dossier et ne peut désigner que des films de la liste : rien d'inventé.
    Sa confiance est affichée (« IA · 78 % ») ;
  - le **nom du dossier est modifiable** avant création, et n'est jamais écrasé par une nouvelle
    recherche ; « **Ignorer** » est retenu (« Reprendre » pour revenir dessus).
- **« Créer le dossier »** ajoute le dossier au plan et y **propose** chaque film non rangé : ils
  apparaissent dans la colonne **« Ranger dans »** de la Carte, et **un lot les déplace** — rien ne
  bouge avant. Un film déjà décidé (validé, laissé ici, rangé) n'est pas touché, et le calcul du plan
  ne renvoie pas les films de la saga dans « Films ».

### Refusé (assumé)
- Accepter une saga **pendant un calcul du plan** est refusé avec un message, plutôt que de bloquer la
  page en attendant.
- Pas de nouvelle recherche automatique après un scan pour l'instant : bouton « Chercher les sagas ».

### Étape applicative
- Dans Plex, vérifier que les **collections automatiques** sont activées pour les bibliothèques de
  films (sinon seule l'IA propose).
- *Rangement › Plan de classement* › **« Chercher les sagas »** une première fois.

---

## [v1.268.0] — 2026-11-29 — Planning : « Concerne », la personne de chaque jalon

### Ajouté
- **Champ « Concerne »** dans le formulaire d'un jalon du planning (Dossiers › Planning) : qui est
  concerné — « Mlb » pour un examen prénatal, par exemple. **Vide = tout le foyer.** Les noms déjà
  saisis sont proposés. La fiche du jalon affiche « pour Mlb » ou « tout le foyer », la carte un
  petit « pour Mlb ».
- **Le briefing s'en sert** : « Pour Mlb : dans 3 jours, 5e examen prénatal », dit à la troisième
  personne. Une réponse de l'IA qui tutoie celui qui écoute pour l'examen de Mlb est refusée (la
  liste est lue). `elements` de `/api/briefing/voix` porte `concerne: "autre"`, `personne: "Mlb"`.
- Le jalon de la personne du briefing elle-même est reconnu par le **nom de son compte** (ex.
  `tclement`) : il est alors tutoyé. Un prénom différent du compte (« Thomas ») est dit à la
  troisième personne — juste, à défaut d'être chaleureux.

### Étape applicative
- Renseigner « Concerne » sur les jalons qui ne concernent qu'une personne (examens prénatals…).
  La colonne s'ajoute seule au démarrage.

---

## [v1.267.0] — 2026-11-29 — Briefing : chaque élément dit à qui il se rapporte

### Corrigé
- **Le briefing n'attribue plus à la personne ce qui concerne le foyer.** Le 29/11, Thomas a entendu
  « dans 3 jours, tu devras passer le 5ème examen prénatal pour ta grossesse » : un jalon du dossier
  « Devenir parent », qui ne dit pas qui il concerne, tutoyé comme le reste. Désormais :
  - la liste dit « **Pour le foyer (personne concernée non précisée)** : dans 3 jours, 5e examen
    prénatal (dossier Devenir parent) » ;
  - la consigne de l'IA ne tutoie que pour l'agenda, les tâches et les mails de la personne ; pour le
    foyer, elle dit « pour le foyer » sans deviner de qui il s'agit ;
  - **vérification** : une phrase qui parle d'un jalon du foyer en tutoyant (« tu », « ton », « ta »…)
    fait refuser la réponse de l'IA — c'est alors la liste, correctement étiquetée, qui est lue.
- **La météo inventée est refusée** (« profite de ce samedi ensoleillé », 28/11) : le briefing ne
  reçoit aucune météo.

### Ajouté
- **`elements` dans `/api/briefing/voix`** : pour chaque élément cité, `concerne` (`titulaire`,
  `autre` pour un anniversaire, `inconnue` pour le foyer), `personne` (nom quand on le connaît),
  `date` (AAAA-MM-JJ) et `source` (agenda, tâches, mails, dossier…). Home Assistant peut contrôler
  avant de lire. Les éléments affichés sous le briefing dans l'appli portent les mêmes informations.

### Étape applicative
- Le briefing **déjà préparé ce matin** garde l'ancien texte : le refaire (☕ › « Préparer ») — fait
  pour Thomas au déploiement.

---

## [v1.266.0] — 2026-11-29 — Documents en erreur : la liste, enfin dans l'appli

### Ajouté
- **« Documents en erreur »** dans *Paramètres › Maintenance*, sous « Rattrapage de nuit ». Le
  message d'un document en échec n'était visible que sur sa fiche : impossible de lister, par
  exemple, les 352 fichiers du NAS remplis de zéros. L'écran montre :
  - les erreurs **regroupées par cause** — fichier rempli de zéros, délai dépassé, service
    injoignable, fichier refusé par l'extraction, fichier introuvable, menace antivirus… — avec,
    pour chacune, **ce qu'il faut faire** ;
  - pour chaque cause, les **dossiers touchés** (partage + premier dossier, ex. `home/[01.Agesti]`),
    et la liste des fichiers d'un dossier en un clic ;
  - **CSV** d'un groupe ou de tout (s'ouvre dans Excel, accents compris) ;
  - **Relancer** : remet le groupe en analyse (après restauration des fichiers, retour d'un
    service). Ce qui est déjà en file n'est pas doublé ; une fenêtre de confirmation dit combien.
- Recherche dans Paramètres : « erreur », « fichier nul », « restaurer » mènent à Maintenance.

### Aucune étape applicative

---

## [v1.265.0] — 2026-11-29 — Agendas : modifier un compte, adresse Synology corrigée seule

### Ajouté
- **Paramètres › Agendas et contacts** : bouton **« Modifier »** sur chaque compte CalDAV/CardDAV
  (nom, identifiant, adresses, mot de passe, certificat auto-signé). Le formulaire s'ouvre à la
  place du compte ; **mot de passe laissé vide = inchangé**. À l'enregistrement, le compte est retesté.

### Corrigé
- **Erreur « HTTP 405 » avec le Synology** : DSM refuse `https://NAS:5001/caldav` mais accepte
  `https://NAS:5001/caldav/`. Matothèque réessaie maintenant seul avec la barre finale, et
  **« Tester » enregistre l'adresse corrigée**. Les autres erreurs ne déclenchent aucun second essai.

### Étapes applicatives
- Sur le compte « Synology » en erreur : cliquer **« Tester »** (l'adresse se corrige seule), ou
  **« Modifier »** pour revoir l'identifiant, le mot de passe ou cocher « Certificat auto-signé accepté ».

## [v1.264.1] — 2026-11-29 — Briefing : le jeton Home Assistant se voit dès sa création

### Corrigé
- **☕ Briefing › « Le faire lire par Home Assistant »** : le jeton s'affiche **aussitôt créé**,
  dans un cadre à lui avec un bouton **Copier**. Avant, il n'apparaissait que dans les blocs de
  « Générer la configuration » : si la génération échouait (personne ou haut-parleur pas encore
  choisis dans *Agenda › Rappels vocaux*), l'écran annonçait un jeton « ci-dessous » introuvable.
- Le jeton reste repris dans le bloc « secrets.yaml » quand la configuration est générée.

### Choix assumés
- Le jeton n'est **toujours montré qu'une fois** (seule son empreinte est gardée) : recharger la
  page le fait disparaître, il faut alors cliquer sur « Remplacer le jeton ».

## [v1.264.0] — 2026-11-28 — Rangement : supprimer vers la corbeille du NAS

### Ajouté
- **« 🗑 Supprimer (corbeille du NAS) »** en bas du menu **« Ranger dans »** de *Rangement › Carte*.
  La ligne passe en rouge (« sera supprimé »), et l'élément part au **prochain lot**.
- Dans l'aperçu du lot, les suppressions sont marquées en rouge avec leur taille ; la confirmation
  annonce combien d'éléments iront à la corbeille.
- **Au-delà de 10 Go**, chaque suppression se confirme en **retapant le nom** de l'élément.
- Chaque suppression est inscrite au **journal d'activité** (qui, quoi, combien).

### Choix assumés
- **Matothèque n'efface jamais rien.** « Supprimer » range l'élément dans la corbeille Synology du
  partage (`#recycle/<son dossier d'origine>`, comme DSM). Il reste restaurable depuis DSM, et le
  lot s'annule d'un clic tant que DSM n'a pas vidé sa corbeille.
- **Corbeille non activée sur le partage** : rien ne bouge, le lot dit comment l'activer dans DSM
  (Panneau de configuration › Dossier partagé › Modifier). Aucune fausse corbeille n'est créée.
- Seulement depuis un emplacement déclaré sur un **partage entier** (la Médiathèque) : pour un
  sous-dossier (NAS 2, Home-TOM), la corbeille est hors de l'emplacement et l'entrée est grisée.
- Une **rubrique du plan** (Films, Series…) ne se supprime pas, seulement ce qu'elle contient.

## [v1.263.0] — 2026-11-28 — Rangement : « Ranger dans », choisir la place de chaque élément

### Ajouté
- **Colonne « Ranger dans »** sur *Rangement › Carte*, dès que le partage a un plan de classement.
  Chaque élément qui a une proposition porte un menu :
  - **un dossier du plan** : la destination est validée (« Zootopie », marqué « bien placé » dans
    DVD, part dans Dessins Animes) ;
  - **« Laisser ici (dossier actuel) »** : l'élément reste où il est ;
  - la destination proposée par une règle ou par l'IA est marquée **« (proposé) »** dans la liste.
- Un message rappelle que le déplacement se fait **au prochain lot** (*Plan de classement › Lots*).

### Corrigé
- Corriger la destination d'un élément « sans place » ne peut plus viser le dossier de même nom
  d'un **autre partage** : le choix reste dans le plan du partage de l'emplacement.

### Choix assumés
- **Le menu ne déplace rien.** Comme partout dans Rangement, seul un lot validé déplace des
  fichiers, avec aperçu et annulation.
- Seuls les éléments qui ont une proposition ont un menu : ceux à la racine et ceux du 1er niveau
  des rubriques. Plus bas, la colonne affiche « — ».
## [v1.262.1] — 2026-11-28 — Sauvegardes : plus jamais de sauvegarde tronquée

### Corrigé
- **Une sauvegarde interrompue ne se fait plus passer pour une vraie.** Chaque déploiement
  redémarre le worker ; s'il était en plein `pg_dump` (20 min pour 4,3 Go), il laissait un
  fichier `.dump` tronqué (2,2 Go), listé dans *Paramètres › Maintenance* et compté dans la
  rétention. Le 28/11, **3 des 8 sauvegardes gardées en prod étaient inutilisables**. Désormais
  le dump s'écrit en `.dump.partial` et ne prend son nom `.dump` qu'une fois terminé ; un reste
  interrompu est retiré à la sauvegarde suivante.
- **Plus de sauvegarde à chaque redémarrage.** Le worker relançait un dump 5 min après chaque
  démarrage, quelle que soit la date de la dernière : six déploiements dans la journée donnaient
  six dumps de 20 min sur un LXC déjà juste en mémoire. Il attend maintenant l'échéance normale
  (`backup_auto_heures`) à compter de la dernière sauvegarde complète.
- **Deux sauvegardes ne tournent plus en même temps** (bouton manuel et automatique, API et
  worker) : la seconde est refusée avec « Une sauvegarde est déjà en cours ».
- Test `test_notifier_cloche` : il échouait sur toute machine dont le disque dépasse 80 %
  (l'alerte « disque occupé » s'ajoutait dans la cloche) — on le croyait lié à l'heure.

### Aucune étape applicative
Les trois sauvegardes tronquées déjà présentes en prod partiront d'elles-mêmes avec la rétention.

---

## [v1.262.0] — 2026-11-27 — Mails : répondre depuis Matothèque

### Ajouté
- **« Répondre » ouvre une fenêtre** dans « Mes mails », au lieu de la messagerie de l'appareil.
  De haut en bas :
  - **Répondre à** : l'adresse de réponse de l'expéditeur, modifiable ;
  - **Consigne pour l'IA** et **« ✨ Rédiger »** : l'IA locale propose une réponse d'après votre
    consigne (« tutoie-la, accepte le rendez-vous de mardi »). Un bandeau dit quand et au nom de
    qui elle a été préparée. « Rédiger » de nouveau en produit une autre version ; un texte que
    vous avez modifié n'est remplacé qu'avec votre accord ;
  - **le texte**, librement modifiable, ou écrit entièrement par vous ;
  - **la signature**, ajoutée automatiquement.
- **« Créer le brouillon »** : la réponse est déposée dans le dossier Brouillons de votre boîte,
  à relire et envoyer depuis votre client mail habituel.
- **« Envoyer maintenant »** : la réponse part par le serveur d'envoi de votre boîte et le mail
  passe « Traité ». Une copie est rangée dans « Envoyés » quand le fournisseur ne le fait pas
  lui-même (Gmail, Microsoft et Yahoo le font).
- La réponse reste **dans la conversation** et cite le mail d'origine en dessous.
- **Signature par boîte** : *Paramètres › Mes boîtes › Signature des réponses*. Sans signature
  réglée, c'est votre nom qui est utilisé.
- La consigne donnée à l'IA est modifiable dans Paramètres › Prompts (`mail.reponse`).

### Choix assumés
- **IA locale seulement** : un mail ne part jamais vers GECO.
- « Envoyer maintenant » part **sans confirmation de plus**, comme sur la capture. L'envoi est
  inscrit au **journal d'activité** (de qui, à qui, objet — jamais le texte), et sans cette
  trace rien ne part.
- Une boîte sans serveur d'envoi ne propose que le brouillon. Une boîte sans dossier Brouillons
  en reçoit un (« Drafts ») au premier brouillon.
- Pas encore : les pièces jointes dans une réponse, le transfert et les nouveaux mails, qui
  passent toujours par la messagerie de l'appareil.

### Étapes applicatives
1. Pour pouvoir **envoyer**, la boîte doit avoir son serveur d'envoi (SMTP), réglé lors de la
   connexion. La ligne de la boîte indique « envoi configuré » ou « lecture seule ».
2. Facultatif : régler la **signature** de chaque boîte dans *Paramètres › Mes boîtes*.

---

## [v1.261.1] — 2026-11-27 — Le menu de gauche défile

### Corrigé
- **Le menu de gauche défile** quand il dépasse la hauteur de l'écran, par exemple avec les
  dossiers et le wiki dépliés, ou sur un petit écran. Avant, le bas du menu était coupé :
  Wiki et Paramètres devenaient inaccessibles. Le logo en haut et la ligne du bas restent en place.

Aucune étape applicative.

---

## [v1.261.0] — 2026-11-27 — Mails : l'aide

### Ajouté
- **« Comment ça marche ? »** en haut de « Mes mails ». Ce lien ouvre la page d'aide du wiki :
  les tuiles, les catégories et leurs corrections, le statut proposé, les indésirables, les
  abonnements et les pièces jointes à ranger.
- Le texte de la page est dans le dépôt : `docs/aide/mails-tri-pj.md`.

### Étapes applicatives
1. Publier `docs/aide/mails-tri-pj.md` dans le wiki, livre *Matothèque › Utilisation*, sous son
   titre exact : **« Comment Matothèque trie vos mails et range leurs pièces jointes »**.
   Le lien retrouve la page par ce titre.
2. Tant que la page n'est pas publiée, le lien mène à une recherche vide du wiki.

---

## [v1.260.0] — 2026-11-27 — Mails : les pièces jointes rangées

### Ajouté
- **Tuile « PJ à ranger »** dans « Mes mails ». Elle ouvre la liste des pièces jointes utiles :
  PDF, documents bureautiques, photos de documents. Les logos, les signatures et les petites
  images sont laissés de côté, ainsi que les pièces des mails indésirables.
- Pour chaque pièce, l'**IA locale propose** un dossier, un nom et des tags. Elle choisit
  seulement parmi les dossiers de **vos profils de rangement** (ceux des scans) et de leurs
  sous-dossiers, comme pour un scan.
- Les gestes, sur chaque carte :
  - **Ranger** : la pièce part dans le dossier proposé, sous le nom proposé ;
  - **Autre dossier…** : choisir le profil, le dossier et le nom. Votre choix sert d'exemple à
    l'IA pour les pièces suivantes ;
  - **Reproposer**, **Ignorer** (et **Reprendre** depuis « Ignorées ») ;
  - **Valider les PJ sûres (N)** : range d'un coup les propositions au-dessus du seuil des scans.
- **Déjà dans la GED** : une pièce identique à un document déjà indexé n'est pas copiée une
  seconde fois. « Lier à la fiche » relie le mail au document existant. Une pièce dont le texte
  ressemble beaucoup à un document déjà rangé est signalée (« Ressemble à… »).
- Les mêmes cartes apparaissent dans le **volet de lecture** d'un mail qui a des pièces jointes.
- La **fiche du document** dit d'où il vient : « Reçu par mail de … le … — « objet » ». Cette
  ligne n'est visible que par la personne à qui appartient la boîte.
- Le prompt est modifiable dans Paramètres › Prompts (`mail.pj_rangement`).

### Choix assumés
- **Rien n'est écrit sans un clic.** La boîte mail est lue en lecture seule : une pièce relue
  pour la proposition ne marque pas le mail comme lu.
- **Antivirus deux fois** : à la lecture pour la proposition, puis juste avant l'écriture. Une
  pièce infectée est refusée et n'est jamais écrite.
- **IA locale seulement** : une pièce jointe ne part jamais vers GECO.
- Les propositions sont faites **en tâche de fond**, dans la plage horaire des lots IA, comme le
  tri des mails. « Reproposer » passe devant.
- Si la pièce est écrite mais que son indexation échoue, elle est marquée rangée, avec une note.
  Un nouvel essai ne crée pas de seconde copie, et la synchronisation de la source reprend
  l'indexation.

### Étapes applicatives
Rien à faire si vos profils de scan existent déjà : à la prochaine relève (5 minutes au plus),
les pièces jointes des mails relevés apparaissent dans « PJ à ranger ». Sans profil de
rangement, créez-en un dans Paramètres › Scans › Profils.

---

## [v1.259.0] — 2026-11-27 — Le briefing « tasse de café »

### Ajouté
- **☕ dans l'en-tête** : le **briefing du jour**. Il rassemble :
  - les rendez-vous et les anniversaires du jour ;
  - les tâches du jour, et celles en retard depuis 7 jours au plus ;
  - les mails **prioritaires** pas encore traités ;
  - les échéances des dossiers dans la semaine.
- Le texte est préparé par l'**IA locale vers 6 h**, et à la demande avec le bouton « Préparer ».
  Sous le texte, la liste **« D'après »** montre les éléments cités, cliquables : on vérifie d'un
  coup d'œil que rien n'est inventé.
- **« Le faire lire par Home Assistant »** :
  - un **jeton personnel**, affiché une seule fois ;
  - trois morceaux à coller dans Home Assistant (la ligne du jeton, la commande qui va chercher
    le texte, l'automatisation) ;
  - lecture au **premier passage devant un capteur de mouvement** (une fois par matin, entre 6 h
    et 11 h) ou à heure fixe, **seulement si vous êtes à la maison**.
  - Home Assistant reprend la personne et le haut-parleur réglés dans les rappels vocaux.
- Le prompt du briefing est modifiable dans Paramètres › Prompts (`assistant.briefing`).

### Choix assumés
- **Rien d'inventé.** S'il n'y a rien à dire, l'IA n'est pas appelée : « Rien de prévu
  aujourd'hui ». Si l'IA cite une heure qui n'est pas dans l'agenda, sa réponse est écartée et
  Matothèque sert la **liste des faits sans IA**. C'est aussi ce qui se passe quand l'IA est
  indisponible : jamais de panneau vide.
- **IA locale seulement** : un briefing ne part jamais vers GECO.
- Le jeton de Home Assistant **n'ouvre que votre briefing**. Les jetons d'automates n'atteignent
  aucune donnée personnelle, et l'adresse lue par Home Assistant n'accepte que ce jeton.
  Remplacer le jeton coupe l'ancien aussitôt.
- La préparation se fait dans la file de l'IA, devant les lots. Elle ne bloque jamais l'écran.

### Étapes applicatives
1. Rien à régler pour voir le briefing : ☕ en haut à droite.
2. Pour l'entendre le matin :
   - régler d'abord **Agenda › Rappels vocaux** (personne et haut-parleur) ;
   - puis, dans ☕ › « Le faire lire par Home Assistant » : **Créer le jeton**, choisir le capteur
     ou l'heure, cliquer **Générer la configuration** ;
   - coller les trois morceaux dans Home Assistant : `secrets.yaml`, puis `configuration.yaml`
     (redémarrer Home Assistant), puis une nouvelle automatisation en YAML.
3. Home Assistant joint Matothèque à l'adresse affichée dans le navigateur au moment de la
   génération. Ouvrez Matothèque par l'adresse que Home Assistant peut atteindre.

## [v1.258.0] — 2026-11-27 — Agenda : rappels vocaux, seulement quand vous êtes à la maison

### Ajouté
- **Agenda › « Rappels vocaux »** : Home Assistant annonce vos rendez-vous quelques minutes avant
  qu'ils commencent, **seulement si votre téléphone est à la maison**. Vous choisissez :
  - l'agenda à surveiller ;
  - votre personne dans Home Assistant ;
  - par quoi annoncer : l'assistant vocal, ou une enceinte avec une voix de synthèse ;
  - combien de minutes avant (15 par défaut) ;
  - une plage silencieuse (22 h – 7 h 30 par défaut).
- **« Tester »** fait dire une phrase d'essai tout de suite par l'assistant ou l'enceinte choisis.
  Si Home Assistant ne répond pas, un message dit pourquoi.
- **« Enregistrer et générer l'automatisation »** prépare l'automatisation à coller dans Home
  Assistant, avec un bouton « Copier » et les trois étapes à suivre. Elle annonce : « Dans
  15 minutes : Dentiste, à 14:30, Cabinet du centre. ». Les journées entières ne sont jamais
  annoncées.

### Choix assumés
- **C'est Home Assistant qui sait si vous êtes à la maison** (appli compagnon du téléphone), et
  c'est lui qui annonce. Matothèque ne connaît ni ne suit votre position : elle garde seulement
  vos choix, et prépare l'automatisation.
- Les réglages sont **personnels** : chacun son agenda, sa présence, sa plage silencieuse.
- Matothèque ne crée rien dans Home Assistant à votre place : l'automatisation se colle à la
  main, pour que vous la voyiez et la gardiez sous la main dans Home Assistant.

### Étapes applicatives
1. Home Assistant doit voir votre agenda : intégration **CalDAV** branchée sur le Synology (le
   guide est dans Tâches › Listes › « Brancher Home Assistant »). Elle donne aussi les agendas.
2. Dans **Agenda › Rappels vocaux** : choisir l'agenda, votre personne et l'assistant vocal,
   cliquer « Tester », puis « Enregistrer et générer l'automatisation ».
3. Dans **Home Assistant** : Paramètres › Automatisations et scènes › Créer une automatisation ›
   ⋮ › Modifier en YAML, puis coller le texte et enregistrer.

---

## [v1.257.0] — 2026-11-27 — Mails : la vue remplie

### Ajouté
- **Tuile « Prioritaires »** : les mails que le tri a jugés prioritaires.
- **Puces de catégories** sous les tuiles, chacune avec son nombre de mails : Prioritaire, Factures,
  Banque, Lettres d'info… et « Non triés ». Cliquer une puce filtre la liste ; elle se combine avec
  une tuile (par exemple *Factures* + *À traiter*). Recliquer retire le filtre.
- **« Masquer les lettres d'info »** : une case pour sortir les lettres d'info de la vue principale.
  Les tuiles et la pastille ✉ de l'en-tête ne les comptent plus ; leur puce reste, pour les revoir
  d'un clic. Le choix est mémorisé dans le navigateur.
- **Nombre de pièces jointes** à côté du trombone dans la liste.

Aucune étape applicative.

---

## [v1.256.0] — 2026-11-27 — Tâches : reprise de la liste de courses Home Assistant

### Ajouté
- **Reprendre une liste de Home Assistant** (Tâches › Listes) : les éléments de votre liste de
  courses (ou d'une autre liste de Home Assistant) sont recopiés, une fois, dans une liste du
  Synology. Un élément déjà présent n'est pas recopié : relancer la reprise ne crée aucun doublon.
  Les éléments déjà cochés sont laissés de côté, sauf si vous cochez « reprendre aussi les
  éléments déjà cochés ».
- **Guide « Brancher Home Assistant sur ces listes »**, au même endroit : les étapes de
  l'intégration CalDAV de Home Assistant, avec l'adresse du Synology à copier et l'identifiant du
  compte. Une fois branché, Home Assistant ajoute et coche directement dans le Synology, donc dans
  Matothèque et sur le téléphone.

### Choix assumés
- Home Assistant est seulement **lu** : Matothèque n'y modifie ni n'efface rien. C'est à vous de
  retirer l'ancienne liste de courses de votre tableau de bord, une fois la nouvelle branchée.
- Le mot de passe du compte Synology n'est jamais affiché : vous le saisissez dans Home Assistant.

### Étapes applicatives
1. Home Assistant doit être relié à Matothèque : adresse et jeton dans **Paramètres › Maison —
   diffusion**. Ce sont les mêmes réglages que la diffusion sur les enceintes ; s'ils sont déjà
   remplis, il n'y a rien à faire.
2. Dans **Tâches › Listes**, cliquer « Voir les listes de Home Assistant », choisir la liste de
   courses et la liste du Synology qui la reçoit, puis « Reprendre ».
3. Dans **Home Assistant**, ajouter l'intégration **CalDAV** en suivant le guide, puis mettre la
   nouvelle liste sur le tableau de bord à la place de l'ancienne.

---

## [v1.255.0] — 2026-11-27 — Tâches : vos listes du Synology dans Matothèque

### Ajouté
- **Nouvel écran « Tâches »** (menu de gauche). Il regroupe vos listes de tâches du Synology
  (« Maison », listes personnelles…) par échéance : En retard, Aujourd'hui, 7 prochains jours,
  Plus tard, Sans échéance, Terminées récemment.
- **Ajouter, cocher, modifier, supprimer** une tâche (titre, note, échéance avec ou sans heure,
  priorité) écrit **directement sur le Synology**. Le téléphone (DAVx⁵) et Home Assistant
  (intégration CalDAV) voient donc la même liste. Ce qui y est coché revient dans Matothèque à la
  synchronisation : toutes les 15 minutes, ou avec le bouton « Synchroniser ».
- **Bouton « Listes »** : choisir quelles listes afficher, leur couleur, et la liste « par défaut »
  qui reçoit les tâches ajoutées sans liste précisée. Une liste partagée (« Maison ») s'ajoute
  depuis le compte de chacun.
- **La cloche rappelle les échéances** : une seule notification par jour, pour les tâches du jour
  et celles en retard depuis moins d'une semaine. Chacun ne reçoit que les siennes. On peut couper
  ce rappel dans les réglages de la cloche (« Échéances de mes tâches »).

### Choix assumés
- **Le Synology fait foi.** Matothèque garde une copie pour afficher et rappeler. Si une tâche a
  été modifiée ailleurs (téléphone, Home Assistant) depuis la dernière synchronisation,
  Matothèque refuse d'écraser et demande de synchroniser.
- Une modification ne réécrit **que les champs changés** : les alarmes, catégories et
  sous-tâches posées depuis le téléphone sont conservées.
- Les **tâches répétées** se lisent ici, mais se cochent et se modifient depuis l'appli de tâches.
  Cocher une tâche répétée terminerait toute la série chez certains clients.
- Les tâches terminées depuis plus de 30 jours et les tâches annulées restent sur le Synology, pas
  dans Matothèque.

### Étapes applicatives
1. Dans **Synology Calendar**, créer une liste de tâches (par exemple « Maison »), si ce n'est pas
   déjà fait.
2. Dans **Paramètres › Agendas et contacts**, cliquer « Tester » sur le compte Synology, pour que
   Matothèque découvre la liste.
3. Dans **Tâches › Listes**, cliquer sur la liste pour l'ajouter.

Restent à venir : la reprise de la liste de courses de Home Assistant (D6b), et la tâche créée
depuis un mail (D6c, avec l'écran Mails).

---

## [v1.254.0] — 2026-11-27 — Les lots IA cèdent la carte aux transcriptions Voxtral

### Modifié
- **Pendant une transcription Voxtral, Matothèque ne démarre plus de traitement IA de fond**
  (enrichissement, embeddings, tri des mails, analyses d'images…). Les deux partagent la carte de
  PC-GAME, et calculer en même temps triplait la durée d'une transcription — tout en valant des
  erreurs 504 à Matothèque. Les tâches attendent dans la file, sans échouer, et repartent seules
  dès que Voxtral est libre (état relu toutes les 30 s).
- Ce que vous demandez à l'écran (rapport, comparatif, présentation, chat…) n'attend jamais. Une
  tâche de fond déjà lancée va jusqu'au bout.
- Proxy Voxtral non réglé ou injoignable : rien ne change, les lots tournent normalement.

Aucune étape applicative : le réglage *Proxy Voxtral* existant suffit.

---

## [v1.253.0] — 2026-11-27 — Mails : catégorie et statut proposés

### Ajouté
- **Chaque mail reçoit une catégorie** de la liste fermée : Prioritaire, Famille, Administratif,
  Factures, Banque, Santé, Crèche / école, Commandes, Rendez-vous, Supervision, Information ou
  Lettres d'info. Des règles classent sans IA ce qui est évident : votre banque, les impôts,
  l'Assurance maladie, l'école, un transporteur, une facture, une invitation d'agenda, une alerte
  de supervision. L'IA locale classe le reste en tâche de fond, dans la plage horaire des tâches IA.
- **Un statut est proposé** quand le mail demande une action : « À traiter » (facture,
  échéance, rendez-vous, démarche) ou « À répondre » (une question qui vous est adressée). Il
  s'affiche en pointillés, avec un point d'interrogation, tant que vous ne l'avez pas confirmé.
  Les tuiles « À traiter » et « À répondre » le comptent. La nouvelle tuile **« Proposés »**
  liste ceux qui restent à confirmer.
- **Dans le volet de lecture**, vous pouvez changer la catégorie, et « Confirmer » ou retirer
  (« Rien à faire ») le statut proposé.
- **Vos corrections servent d'exemples.** Un mail que vous avez corrigé n'est plus jamais
  reclassé, et l'IA locale s'inspire de vos derniers choix pour les mails suivants.

### Choix assumés
- L'IA des mails reste **locale** : rien ne part jamais vers GECO.
- Une lettre d'info ou une notification n'est jamais « à traiter ».
- Rien n'est écrit dans votre boîte : aucune étiquette, aucun déplacement.
- « Traité » marque un avancement, pas une correction du tri. Confirmer une proposition non plus.

Aucune étape applicative : les mails déjà relevés sont triés dès la prochaine relève. Les
règles s'appliquent tout de suite, puis l'IA traite 20 mails par passe.

---

## [v1.252.0] — 2026-11-27 — Agenda : participants ↔ contacts

### Ajouté
- **Les participants d'un rendez-vous** s'affichent dans sa fiche, dans l'agenda : qui organise, qui a
  accepté, refusé, répondu « peut-être » ou pas encore répondu. Vos propres adresses sont marquées
  « (vous) ». Les salles et ressources réservées ne sont pas listées.
- **Reliés à vos contacts par e-mail.** Un participant qui est dans vos contacts mène à sa fiche. Un
  inconnu a un lien **« Créer le contact »**, qui ouvre une fiche déjà remplie (prénom, nom, e-mail).
  Dès qu'elle est enregistrée, le participant est reconnu dans tous les rendez-vous, sans attendre de
  synchronisation.
- **La fiche d'un contact montre ses rendez-vous** : les 10 prochains et les 5 derniers où il figure,
  tous agendas confondus. Un clic ouvre l'agenda sur la semaine du rendez-vous.

### Choix assumés
- On ne peut pas **ajouter** de participants depuis Matothèque : le Synology enverrait alors des
  invitations par mail, ce qui est une sortie vers l'extérieur. Les participants viennent de
  l'agenda (téléphone, Outlook, invitation reçue).
- Un contact est reconnu par son **e-mail** seulement : un participant sans e-mail reste un simple nom.

Aucune étape applicative : les participants des rendez-vous existants apparaissent à la prochaine
synchronisation de l'agenda (automatique, ou bouton « Synchroniser »).

## [v1.251.0] — 2026-11-27 — Agenda : modifier un rendez-vous

### Ajouté
- **Modifier un rendez-vous depuis Matothèque.** Dans l'agenda, la fiche d'un rendez-vous de votre
  agenda Matothèque a un bouton **« Modifier »**. Vous pouvez changer le titre, le jour, les heures, la
  journée entière, le lieu et la note. Le changement part sur le Synology, donc sur le téléphone.
- **Ce qui a été réglé depuis le téléphone est gardé** : rappels, participants, catégories. Seuls les
  champs du formulaire sont réécrits.
- **Rien n'est écrasé en silence.** Si le rendez-vous a été modifié ailleurs depuis la dernière
  synchronisation, Matothèque refuse et vous le dit. Il suffit de synchroniser puis de recommencer.
- Un rendez-vous qui passe minuit (22 h → 1 h) garde son jour de fin quand vous le modifiez.

### Corrigé
- **Un jalon de dossier publié dans l'agenda ne se supprime plus depuis l'agenda.** Sa suppression
  l'effaçait du téléphone, mais Matothèque le croyait encore publié et ne le remettait jamais. La
  fiche indique maintenant de le modifier dans le planning du dossier, ou de décocher le dossier.

### Choix assumés
- Les rendez-vous répétés et ceux des agendas en lecture seule (Gmail…) se modifient toujours chez
  leur fournisseur.

Aucune étape applicative.

---

## [v1.250.0] — 2026-11-26 — Mails : les indésirables mis de côté

### Ajouté
- **Les courriers indésirables sont repérés tout seuls** et sortent de la liste principale de
  « Mes mails ». Sans IA quand un indice ne trompe pas : mail rangé en Spam par votre fournisseur,
  marqué comme spam par le serveur, expéditeur que son propre domaine n'autorise pas, ou nom affiché
  qui montre une autre adresse que la vraie.
- **Les cas douteux sont tranchés par l'IA locale**, la nuit ou dans la plage horaire des tâches de
  fond : une authentification incomplète, ou un nom comme « Ma Banque » écrit depuis une adresse qui
  n'y ressemble pas. L'IA ne voit que ces mails-là. Dans le doute, le mail reste dans votre liste. Un
  mail n'est jamais envoyé à l'IA GECO.
- **Tuile « Indésirables (N) »** pour les revoir. En ouvrant un mail, un bandeau dit **pourquoi** il
  a été écarté, avec deux boutons :
  - **« Ce n'est pas indésirable »** : l'expéditeur ne sera plus jamais écarté, et ses autres mails
    reviennent dans la liste ;
  - **« Toujours indésirable »** : tous ses mails sont écartés, les suivants aussi.
- Un mail que votre fournisseur avait rangé en Spam à tort revient dans votre liste dès que vous
  l'avez dit, et s'ouvre normalement.

### Choix assumés
- Rien n'est déplacé ni supprimé dans votre boîte : le tri reste dans Matothèque.
- Votre choix l'emporte toujours, sur les règles comme sur l'IA.
- La pastille ✉ de l'en-tête ne compte plus les indésirables.

Aucune étape applicative : les mails déjà relevés sont triés à la prochaine relève (5 min au plus).

---

## [v1.249.0] — 2026-11-26 — Agenda : les jalons des dossiers et les anniversaires

### Ajouté
- **Les jalons de vos dossiers dans votre agenda, donc sur votre téléphone.** Dans *Paramètres ›
  Agendas et contacts*, sous votre agenda Matothèque, cochez les dossiers à publier. Leurs jalons à
  date précise (rendez-vous pris, examens comptés en semaines) s'écrivent sur le Synology, et
  Business Calendar les montre. Plus besoin de réimporter le fichier `.ics`.
  - Un jalon modifié (date, heure, titre) est réécrit ; un jalon supprimé, ou un dossier décoché,
    disparaît de l'agenda. Cela se fait à chaque synchronisation de l'agenda, ou tout de suite quand
    vous cochez.
  - Un rendez-vous à heure fixe occupe l'agenda ; un examen sans heure est posé en journée entière.
- **Les anniversaires de vos contacts** apparaissent dans l'agenda, avec l'âge quand l'année est
  connue. Le bouton « Anniversaires » les masque.

### Choix assumés
- Les repères « dans le mois » (sans date précise) ne sont pas publiés : un agenda de téléphone ne
  sait pas dire « quelque part en mars ». Ils restent dans le planning du dossier.
- Les anniversaires ne sont pas écrits dans l'agenda : le téléphone les tire déjà des contacts, les
  publier les doublerait.
- Ces jalons appartiennent à Matothèque : modifiés sur le téléphone, ils reprennent la version du
  dossier à la synchronisation suivante. On les modifie dans le dossier.
- Retirer l'agenda de Matothèque laisse les jalons déjà publiés sur le Synology (on n'efface rien
  chez le fournisseur) ; décochez d'abord les dossiers pour les retirer.

### Étapes applicatives
- Dans *Paramètres › Agendas et contacts*, sous l'agenda Matothèque : cocher les dossiers à publier.

## [v1.248.0] — 2026-11-26 — Mails : « Mes abonnements » et la désinscription

### Ajouté
- **Les lettres d'info sont reconnues toutes seules**, sans IA, à leurs en-têtes (lien de
  désinscription, liste d'envoi, envoi en masse). Les **notifications** automatiques (avis
  d'expédition, alertes, adresses « ne pas répondre ») aussi. Une étiquette le dit dans la liste ;
  survolez-la pour savoir pourquoi. Les mails déjà relevés sont classés à la prochaine relève.
- **« Abonnements (N) »** dans « Mes mails » : un expéditeur par ligne, avec le nombre de mails, les
  non-lus et le dernier reçu. **Tout marquer lu** pour un expéditeur d'un clic.
- **« Se désinscrire »**, toujours après votre accord, car c'est une connexion vers Internet :
  - si l'expéditeur le permet (désinscription en un clic), Matothèque le prévient elle-même — après
    avoir vérifié que l'adresse est publique, et en l'inscrivant au journal d'activité ;
  - sinon, sa page de désinscription s'ouvre dans un nouvel onglet (ou votre messagerie, pour un mail
    de désinscription), et vous terminez la démarche.

### Choix assumés
- Une règle ne remplace jamais une catégorie déjà choisie.
- Les lettres d'info restent dans la liste principale pour l'instant : les masquer viendra avec la
  vue remplie (étape M6 du plan *mails-tri-pj*).

Aucune étape applicative.

## [v1.247.0] — 2026-11-26 — Agenda : tous vos agendas dans une seule vue

### Ajouté
- **Menu « Agenda »** : vos agendas réunis dans une vue **mois** ou **semaine**, chacun dans sa
  couleur. Un clic sur un agenda le masque ou l'affiche.
  - Les rendez-vous **répétés** sont dépliés (chaque semaine, chaque année…), avec leurs exceptions
    et leurs occurrences déplacées.
  - Une journée entière reste sur sa date, quel que soit le fuseau.
- **Deux sortes d'agendas**, à régler dans Paramètres › Agendas et contacts :
  - les agendas de votre **Synology** (Synology Calendar, réseau local) ;
  - les **abonnements iCal** : un agenda **Gmail** par son « adresse secrète au format iCal », un
    agenda Outlook publié, etc. C'est une **sortie sur Internet**, confirmée à l'ajout. Seule
    l'adresse est contactée, en lecture. L'adresse est **chiffrée** et n'est jamais réaffichée.
- **L'agenda Matothèque** : un agenda du Synology choisi pour recevoir les rendez-vous créés ici.
  - « **Nouveau rendez-vous** » (heure ou journée entière, lieu, note) l'écrit sur le Synology : il
    apparaît sur le téléphone (DAVx⁵ → Business Calendar).
  - Un rendez-vous créé ici peut être supprimé ici. Les autres agendas restent en **lecture
    seule**.
- Relecture automatique : toutes les 15 minutes pour le Synology, à l'intervalle choisi pour un
  abonnement (30 min à 1 jour). « **Synchroniser** » relit tout de suite.
- **Retirer un agenda** de Matothèque n'efface **rien** chez le fournisseur.

### Pas encore
- Les **jalons des dossiers** et les **anniversaires des contacts** dans l'agenda (D5b).
- Un **rendez-vous proposé depuis un mail** par l'IA locale (D5c, avec le chantier mails).
- La modification d'un rendez-vous (aujourd'hui : supprimer puis recréer).

**Étapes applicatives** :
1. Le compte Synology doit avoir son adresse **CalDAV** et avoir été « **Tester** » (Paramètres ›
   Agendas et contacts).
2. Cliquer ensuite sur l'agenda proposé sous « Agendas de vos comptes ».
3. Pour Gmail, coller l'adresse iCal secrète de chaque agenda.

Tables et colonnes : ajoutées seules au démarrage.

## [v1.246.0] — 2026-11-26 — Mails : le dossier Spam de ta boîte est relevé

### Ajouté
- **Le dossier des indésirables de ta boîte** (« Spam » de Gmail, « Courrier indésirable »
  d'Outlook…) est maintenant relevé, **en lecture seule**, sur la même fenêtre de jours que la
  réception. Matothèque le trouve seul : par le marquage standard des serveurs, sinon par son nom.
- Ces mails **ne s'affichent pas** dans la liste de « Mes mails » et ne comptent pas dans les tuiles :
  ils sont comptés à part, pour la tuile « Indésirables » qui viendra avec le tri (plan
  *mails-tri-pj*, étapes M2 et M6). Ils serviront aussi à repérer un vrai mail que le fournisseur
  aurait classé en spam par erreur.
- Rien n'est écrit dans ta boîte ; une boîte sans dossier Spam est relevée comme avant.
## [v1.245.0] — 2026-11-26 — Dossiers : le nom s'enregistre tout seul

### Modifié
- **Renommer un dossier ou un sous-dossier s'enregistre automatiquement** : plus de bouton
  « valider ». Le nom part 0,8 s après la dernière frappe, et au plus tard en quittant le champ (clic
  ailleurs ou Entrée). Sous le champ : « Enregistrement… » puis « ✓ Enregistré ». **Échap** annule
  et remet l'ancien nom (en base aussi s'il avait déjà été enregistré). La page, la barre latérale et
  la liste « Ranger dans » suivent sans rechargement.

### Corrigé
- « Renommage impossible » ne disait pas pourquoi. Le 25/11, l'échec venait d'un redéploiement en
  cours (le serveur redémarrait) : le renommage refait ensuite a bien été enregistré. Désormais, un
  échec laisse le champ **ouvert** avec la raison en clair (« Le serveur redémarre… réessaie dans
  quelques secondes », serveur injoignable, ou le refus exact du serveur).

Aucune étape applicative.

## [v1.244.0] — 2026-11-25 — Contacts : la base commune

### Ajouté
- **Menu « Contacts »** : les carnets d'adresses de votre serveur de contacts (Synology Contacts, réglé
  dans Paramètres › Agendas et contacts) dans une seule liste. La recherche porte sur le nom,
  l'organisation, l'e-mail et le téléphone (« 06 12 », « +33 6 12 » et « 0612 » se valent).
- **Créer, modifier, supprimer** une fiche écrit **directement sur le serveur** : elle apparaît sur le
  téléphone (DAVx⁵, Business Calendar, Contacts Android) et sur les autres appareils.
  - Ce qui est fait sur le téléphone **revient ici** toutes les 15 minutes, ou tout de suite par
    « Synchroniser ».
  - Une modification faite ici **garde la photo** et les champs que Matothèque n'affiche pas.
  - Si la fiche a changé ailleurs entre-temps, Matothèque **refuse d'écraser** et demande de
    synchroniser d'abord.
- **Doublons possibles** (même e-mail ou même téléphone) : ils sont **proposés**, jamais fusionnés
  seuls. « Garder celle-ci, y fusionner l'autre » réunit e-mails, téléphones, adresses et notes, puis
  supprime l'autre fiche.
- Un compte dont la synchro échoue est signalé en rouge en haut de l'écran.

### Pas encore
- Reconnaître l'expéditeur d'un mail dans « Mes mails » : la recherche d'un contact par e-mail
  existe côté serveur, il reste à l'afficher dans le volet de lecture (avec le chantier « tri des mails »).
- Les liens vers les intervenants (nounou) et les dossiers ; les carnets Google / Microsoft en lecture.

**Étape applicative** : dans Paramètres › Agendas et contacts, connecter le compte Synology (adresse
CardDAV) puis cliquer « **Tester** » : c'est ce qui fait connaître ses carnets à Matothèque. Les
colonnes et la table s'ajoutent seules au démarrage.

## [v1.243.0] — 2026-11-25 — Mails : la relève voit les abonnements, le spam et les vraies pièces jointes

### Ajouté
- **La relève lit plus d'en-têtes** : désinscription (`List-Unsubscribe`, un clic ou non), liste
  d'envoi (`List-Id`), envoi en masse (`Precedence`), réponse automatique, adresse de réponse,
  verdict anti-spam du fournisseur et résultats d'authentification (SPF, DKIM, DMARC). Ils sont
  gardés pour le tri qui vient : abonnements, indésirables, catégories (plan *mails-tri-pj*).
- **Les vraies pièces jointes** sont relevées, avec leur nom, leur type et leur taille, sans
  télécharger le mail ni le marquer lu. Les images intégrées à une lettre d'info et les signatures ne
  comptent plus comme pièce jointe : l'icône 📎 de la liste devient juste pour les nouveaux mails.

### Pas encore
- Rien ne change encore à l'écran : le tri (abonnements, indésirables, catégories, statuts proposés)
  et le rangement des pièces jointes viennent aux étapes suivantes du plan (`docs/plan-mails-tri-pj.md`).
- Les mails déjà relevés gardent l'ancienne estimation des pièces jointes ; seuls les nouveaux en
  profitent.

Aucune étape applicative.

## [v1.242.0] — 2026-11-25 — Dossiers : sous-dossiers thématiques, sections déplaçables, renommer ; analyse d'import ouverte à l'IA GECO

### Ajouté
- **Ranger les nouvelles entrées dans un sous-dossier** : dans « Importer (IA / CSV) » et
  « Ajouter une ressource », une liste **Ranger les nouvelles entrées dans :** propose ce dossier,
  les autres dossiers de la même famille, ou **+ Nouveau sous-dossier…** (créé sur place). Le choix
  est **mémorisé par dossier** : toutes les entrées suivantes y vont. Les liens manquants des
  ressources déjà présentes dans le dossier d'origine sont toujours complétés.
- **Déplacer une section entière** (ex. « Enfant sourd · 4 » vers le sous-dossier « Langue des
  signes ») : bouton **Déplacer la section** au survol de son titre, ou **glisser la section** sur
  une carte de sous-dossier ou sur le parent du fil d'Ariane. Toutes ses ressources partent,
  archivées comprises, dans leur ordre ; la section garde son nom. Confirmation avant.
- **Renommer un dossier ou un sous-dossier** : crayon à côté du titre, et sur chaque carte de
  sous-dossier. Entrée valide, Échap annule. L'adresse de la page ne change pas (liens conservés).

### Modifié
- **« Analyser » (import d'une réponse d'IA web) suit le bouton IA LOCAL / IA GECO**, dans le
  dossier comme dans la page « IA internet ». En mode GECO, l'administrateur voit « Analyser (IA GECO
  — internet) » et le texte collé part chez GECO (envoi journalisé, comme les autres demandes) ; les
  autres utilisateurs restent en local. L'analyse n'est plus réservée à l'IA locale.
- Message d'erreur de l'analyse lisible (« IA locale injoignable (connexion impossible) ») au lieu
  d'un texte technique.

### Corrigé
- Le déplacement d'**une** ressource acceptait n'importe quel dossier, même hors de la famille. Il est
  désormais limité à la famille, comme la liste qu'il propose.

Aucune étape applicative : renommer « langue-des-signes » si voulu, puis y déplacer les sections.

## [v1.241.0] — 2026-11-25 — Mails : volets réglables et pastille des non-lus

### Ajouté
- **Mes mails : la largeur de la boîte de réception se règle.** Un séparateur entre la liste et le
  volet de lecture se tire à la souris (ou au doigt), se règle aux flèches du clavier, et revient à
  la taille par défaut d'un double-clic. La largeur est gardée par le navigateur : chaque poste garde
  la sienne. Bornes : la liste occupe de 25 % à 70 % (40 % par défaut). Sur petit écran, les volets
  restent empilés.
- **✉ dans la barre du haut, à côté de la cloche** : ouvre « Mes mails », avec une **pastille du
  nombre de mails non lus** (toutes tes boîtes ; « 99+ » au-delà). Elle se met à jour toutes les
  minutes, au retour sur l'onglet et en changeant de page. Invisible tant qu'aucune boîte n'est
  connectée.

Aucune étape applicative.

## [v1.240.0] — 2026-11-25 — Scans : « ce papier est déjà là »

### Ajouté
- **Re-scan repéré** : quand un scan ressemble à un document déjà présent dans Matothèque (le même
  papier scanné une seconde fois), sa carte l'annonce — « Ce papier semble déjà présent (91 % de
  ressemblance) : facture.pdf (Documents/Factures/2026) » — avec un lien **voir l'autre**.
  - La comparaison porte sur le texte : les **mots** en commun et surtout les **nombres** (n° de
    facture, de client, montants, dates). La facture du mois suivant du même fournisseur n'est donc
    pas prise pour un doublon.
  - Un doublon probable **n'entre pas** dans « Valider les propositions sûres » : c'est toi qui
    décides, carte par carte.
  - **Rien n'est supprimé ni déplacé** : si c'est bien le même papier, « Retirer de la boîte » (le
    document reste dans la GED).
- La recherche passe par l'index plein texte (quelques numéros distinctifs du scan) : elle ne relit
  pas tous les documents.

Aucune étape applicative.

## [v1.239.0] — 2026-11-25 — Paramètres rangés par thème

### Modifié
- **Paramètres** : les 24 cartes, alignées jusqu'ici dans l'ordre où elles avaient été ajoutées, sont
  rangées en **7 thèmes** — Documents, Intelligence artificielle, Communication, Personnel & foyer,
  Intégrations, Sécurité & accès, Système.
  - La recherche garde le même fonctionnement ; un thème sans carte correspondante disparaît.
  - Le fil d'ariane indique le thème : « Tous les paramètres / Communication / Agendas et contacts ».
  - Les liens directs vers une section (`?section=…`) sont inchangés.
- Pour la suite : toute nouvelle section de Paramètres **doit** porter un thème (sinon la
  construction échoue) ; une section au thème inconnu s'affiche sous « Autres » au lieu de disparaître.

### Refusé
- Pas d'icône sur les intertitres de thème : les cartes en portent déjà, un libellé discret suffit.

Aucune étape applicative.

---

## [v1.238.1] — 2026-11-25 — Scans : lien vers l'aide

### Ajouté
- **« Comment ça marche ? »** dans la page **Scans** : ouvre la page d'aide du wiki *Comment l'IA
  propose où ranger un scan* (trouvée par son titre, livre *Matothèque › Utilisation*). Le lien
  n'apparaît que si l'adresse du wiki est connue.
- Le texte de cette page est dans le dépôt (`docs/aide/scans-proposition-ia.md`) : propositions de
  l'IA, gestes, profils « à moi » et `{utilisateur}`, apprentissage des corrections, second avis
  GECO, et comment faire rédiger une page wiki par Matothèque (*Créer › Tuto wiki*).

### Étapes applicatives
- **Publier la page d'aide** dans le wiki, livre *Matothèque › Utilisation*, sous le titre exact
  *Comment l'IA propose où ranger un scan* (texte : `docs/aide/scans-proposition-ia.md`). Tant
  qu'elle n'existe pas, le lien mène à une recherche vide.

## [v1.238.0] — 2026-11-25 — Mails : l'écran « Mes mails »

### Ajouté
- **Menu « Mails »** : toutes tes boîtes connectées dans **une seule liste**, les plus récents
  d'abord, avec un filtre par boîte et une recherche (objet ou expéditeur).
- **Tuiles de compteurs** cliquables : non lus, à traiter, à répondre, traités, total sur la
  fenêtre de relève. Elles suivent tes actions sans recharger.
- **Un statut par mail** : *à traiter*, *à répondre* ou *traité*. Le mail affiche **qui** l'a posé
  (« Traité · Thomas ») : c'est ce que verront les autres sur une boîte commune.
- « **Marquer la liste lue** » et « **Marquer la liste traitée** » s'appliquent aux mails affichés.
  « **Relever maintenant** » et « **Mes boîtes** » (→ Paramètres) sont en haut de l'écran.
- Une boîte en erreur (mot de passe refusé…) est signalée en rouge en haut de l'écran.
- **Lecture sécurisée** : le contenu d'un mail n'est **jamais stocké** dans Matothèque. Il est
  relu sur ta boîte quand tu l'ouvres, puis affiché dans une zone isolée :
  - **aucun script**, **aucune image distante** (donc pas de pixel de suivi) ;
  - les images intégrées au mail restent visibles ;
  - les pièces jointes sont listées (nom, taille), pas téléchargées.
- Ouvrir un mail le marque **lu sur ta boîte**, comme n'importe quelle messagerie. Rien d'autre
  n'est écrit sur la boîte.
- **Répondre** / **Transférer** ouvrent la messagerie de ton appareil, avec l'objet et la
  citation prêts. L'envoi depuis Matothèque viendra avec le SMTP de la boîte.

### Pas encore
- La **boîte commune** à plusieurs utilisateurs : le statut « par qui » est prêt pour elle.
- Les **catégories** posées par l'IA (étape D3), puis « Tâche » / « RDV » depuis un mail et
  « Expéditeur inconnu → créer le contact » (D4 à D6).

Aucune étape applicative : les colonnes s'ajoutent seules au démarrage.

## [v1.237.0] — 2026-11-25 — Scans : l'IA apprend de tes corrections

### Ajouté
- **Tes corrections servent d'exemples** : quand tu ranges un scan autrement que l'IA ne le
  proposait (autre profil, autre dossier ou autre nom), la correction est gardée sur le scan, et
  tes **5 dernières** sont données à l'IA pour les scans semblables (« pour une facture EDF, il
  range dans Factures/2026/Énergie »).
  - Seulement **tes** corrections, et seulement sur des profils que l'IA a le droit de te proposer :
    elles ne font jamais connaître les papiers d'un autre, ni un profil privé.
  - Confirmer une proposition telle quelle n'est pas une correction.
- **« Créer ce profil »** : quand aucun profil ne convient et que l'IA en suggère un, le bouton ouvre
  Paramètres › Scanners & profils avec le formulaire pré-rempli (nom, dossier). Rien n'est créé sans
  « Enregistrer ».
- Une proposition sans profil n'affiche plus « confiance 0 % » mais « à classer à la main ».
- Le guide `docs/setup-scanners.md` décrit la proposition de l'IA (§ 2 bis), `{utilisateur}`,
  « Profil à moi », et conseille le mode « Attend ma confirmation ».

### Pas encore
- La page d'aide BookStack sur la proposition de rangement.

Aucune étape applicative.

## [v1.236.0] — 2026-11-25 — Scans : l'IA propose le nom et le dossier

### Ajouté
- **Chaque scan de la boîte est lu par l'IA locale**, qui propose où le ranger et sous quel nom
  (page **Scans**). Elle dit ce qu'elle a reconnu (type, émetteur, date, objet), le dossier choisi,
  le nom du fichier, des tags, sa confiance et pourquoi.
  - **Rien ne se range sans toi** : « Confirmer » range comme proposé, « Modifier » pré-remplit le
    profil, le dossier et le nom, « Ignorer » laisse la main, « Reproposer » relance l'IA.
  - Le dossier est choisi **parmi ceux de tes profils** (leur dossier et ses sous-dossiers réels) :
    une réponse de l'IA hors de cette liste est écartée, et la carte le signale.
  - Le nom vient de l'IA, nettoyé (sans accents ni caractères spéciaux, extension gardée) ; sans nom
    utilisable, c'est le modèle de nom du profil, qui accepte maintenant `{emetteur}`, `{type}` et
    `{objet}`.
  - Aucun profil ne convient : l'IA suggère un profil à créer (jamais créé tout seul).
- **« Valider les propositions sûres (N) »** : range d'un clic, après confirmation, les scans dont la
  proposition atteint le **seuil réglable** (Paramètres › Scanners & profils, **80 %** par défaut).
- **Selon la personne connectée** :
  - un profil peut être **« à moi »** (proposé à toi seul, invisible pour les autres) ou partagé ;
  - la destination d'un profil accepte `{utilisateur}` (ton compte NAS), par exemple
    `smb://NAS-MATO/homes/{utilisateur}/Factures` ;
  - un scan lancé depuis Matothèque est à celui qui l'a lancé ; un scan arrivé seul (bouton du
    scanner) est reconnu et nommé dès son arrivée, puis attribué au **premier qui ouvre la boîte**,
    qui reçoit le dossier proposé pour lui.
- **Second avis de GECO** (administrateur, bouton « IA GECO » activé) : « Demander l'avis de GECO »
  sur une carte, après confirmation de l'envoi. Pour un scan **santé ou confidentiel**, un
  avertissement demande un **second accord**, inscrit au journal d'activité avant tout envoi.
  Les deux avis s'affichent côte à côte, et leur accord est signalé.

### Choix assumés
- La proposition automatique est **toujours locale** : une tâche de fond ne peut pas envoyer vers
  GECO, même quand le bouton général est sur « IA GECO ».
- **Aucun nouveau réglage de modèle** : la proposition utilise le modèle de l'usage
  `classement_plan` (celui du plan de classement du Rangement). Sa consigne `scan.rangement` se
  modifie dans Paramètres › Prompts système.

### Pas encore
- Apprendre de tes corrections pour proposer mieux la fois suivante (phase 5.5).
- Le guide `setup-scanners.md` et la page d'aide BookStack (phase 5.6).

### Étapes applicatives
- **Paramètres › Scanners & profils** : vérifier le **dossier de la boîte à scans**, puis créer ou
  ajuster les **profils** (dossier, mots-clés, « à moi »). L'IA ne propose que parmi les profils
  actifs : sans profil, elle reconnaît et nomme le scan, mais ne propose pas de dossier.
- Les colonnes nécessaires s'ajoutent seules au démarrage.

## [v1.235.0] — 2026-11-25 — Bouton 🔄 « Relever mes mails » dans la barre du haut

### Ajouté
- **Une icône 🔄 dans la barre du haut**, à côté des tâches, fait arriver tes mails tout de suite :
  elle relève **toutes** tes boîtes d'un clic, sans attendre le passage automatique des 5 minutes.
  Une relève déjà en cours n'est pas doublée. L'icône n'apparaît que si tu as au moins une boîte
  connectée.

Aucune étape applicative.

## [v1.234.0] — 2026-11-25 — Relève des boîtes mail (étape 14)

### Ajouté
- **Les boîtes connectées sont relevées toutes les 5 minutes** par le worker. Matothèque rapatrie
  les **en-têtes** des mails des N derniers jours (7 par défaut) : expéditeur, destinataires, objet,
  date, lu ou non, taille, présence probable d'une pièce jointe.
  - **Ni le corps ni les pièces jointes ne sont téléchargés** : ils viendront à l'ouverture d'un
    mail, avec l'écran « Mes mails ».
  - La boîte est ouverte en **lecture seule** : la relève ne marque aucun mail comme lu.
  - La relève est **incrémentale** : seuls les nouveaux mails sont lus, l'état « lu » des autres est
    rafraîchi, et un mail sorti de la fenêtre quitte Matothèque, pas ta boîte. Une première relève
    rapatrie 2 000 mails au plus.
  - Les boîtes Microsoft connectées par OAuth sont relevées de la même façon.
- **« Relever maintenant »** sur chaque boîte (Paramètres › Boîtes mail), avec la date de la
  dernière relève. Il n'y a jamais deux relèves à la fois. Un échec s'affiche sur la boîte, avec son
  motif.
- Réglage `mail_releve_minutes` : 5 par défaut ; 0 coupe la relève automatique, et seul le bouton
  reste.

### Pas encore
- La **liste des mails** à l'écran : c'est l'écran « Mes mails » (étapes 15 et D2). Les en-têtes
  relevés sont déjà là pour lui.

Aucune étape applicative.

## [v1.233.0] — 2026-11-25 — Boîtes Microsoft 365 / Exchange / Outlook.com (OAuth)

### Ajouté
- **« Connecter ma boîte Microsoft 365 »** (Paramètres › Boîtes mail, fournisseur Microsoft 365 /
  Exchange ou Outlook.com). Tu t'identifies chez Microsoft, tu autorises Matothèque, puis tu reviens
  dans Matothèque avec la boîte connectée et testée (lecture IMAP et envoi SMTP).
  - **Aucun mot de passe n'est stocké** : seul un jeton d'accès, chiffré, est gardé sur ta boîte, et
    il se renouvelle tout seul. « Tester » fonctionne comme pour les autres boîtes.
  - **Chaque utilisateur, administrateur ou non, connecte sa propre boîte.** Un retour de
    connexion qui ne vient pas de sa session est refusé, et la demande expire au bout de 10 minutes.
- **Application Microsoft (administrateur, une seule fois)**, repliée en bas de Paramètres › Boîtes
  mail : ID d'application (client), ID de l'annuaire et secret client (chiffré). L'adresse de
  redirection à déclarer chez Microsoft est `https://<ton domaine>/api/mail/oauth/microsoft/callback`,
  déduite de la connexion SSO.

### Étapes applicatives
1. **Chez Microsoft (Entra)**, faites par l'administrateur une seule fois :
   - inscrire l'application avec cette adresse de redirection ;
   - créer un secret client ;
   - ajouter les permissions déléguées `IMAP.AccessAsUser.All`, `SMTP.Send` et `offline_access` ;
   - **accorder le consentement administrateur** pour l'organisation.
2. **Dans Exchange**, sur la boîte : activer **IMAP**, et **SMTP authentifié** pour l'envoi.
3. **Dans Matothèque** : saisir l'ID client, l'annuaire et le secret dans « Application Microsoft »,
   puis chacun clique « Connecter ma boîte Microsoft 365 ».

## [v1.232.0] — 2026-11-25 — Boîtes mail : connecter ses boîtes, et Mailjet pour le mailing

Étape 13 du plan mails (`docs/plan-mails-agenda-contacts-taches.md`), sur le modèle de l'écran
« Connecter ma boîte » de l'outil professionnel de Thomas.

### Ajouté
- **Paramètres › Boîtes mail** :
  - **choix du fournisseur** : Gmail, Microsoft 365 / Exchange, Outlook.com, Yahoo, iCloud,
    Orange, Free, SFR, La Poste, OVH, Gandi, Synology MailPlus (local) ou « Autre (IMAP) ». Le choix
    remplit serveurs, ports et chiffrement, et tout reste modifiable ;
  - **formulaire** : adresse, IMAP (serveur, port, SSL ou STARTTLS, « vérifier le certificat »),
    identifiant, mot de passe, SMTP facultatif pour l'envoi, et nombre de jours à relever (7 par
    défaut) ;
  - **« Tester et connecter »** : la boîte n'est enregistrée **que si elle répond**. Matothèque se
    connecte, compte les dossiers et les mails de la boîte de réception, sans rien lire ni modifier.
    Un échec dit quoi corriger : mot de passe refusé, avec le rappel du **mot de passe
    d'application** pour Gmail, Yahoo et iCloud, ainsi que certificat, port ou serveur ;
  - une boîte chez un fournisseur extérieur est une **sortie Internet**, **confirmée** avant la
    première connexion ;
  - les boîtes sont **personnelles** : visibles par leur seul propriétaire et interdites aux
    automates. Le mot de passe est chiffré et jamais renvoyé.
- **Paramètres › Mailing (Mailjet)** : clé API et clé secrète (chiffrée), avec un bouton
  « **Tester** » qui liste les adresses d'expédition validées. Ce test sort sur Internet après
  confirmation. Offre gratuite : environ 6 000 mails par mois et 200 par jour, à revérifier sur
  mailjet.com.

### Pas encore
- **Microsoft 365 / Exchange et Outlook.com** imposent une connexion **OAuth** : il faut d'abord
  enregistrer une application chez Microsoft (Azure). L'écran le dit en clair au lieu d'échouer.
- La **relève** des mails (étape 14), l'écran « **Mes mails** » (étape D2) et l'envoi d'une
  **campagne Mailjet** viendront ensuite. Pour l'instant, rien n'est relevé ni envoyé.

### Étape applicative
- Connecter ses boîtes dans **Paramètres › Boîtes mail**. Pour Gmail, Yahoo et iCloud, créer
  d'abord un mot de passe d'application (le lien est donné à l'écran).

## [v1.231.0] — 2026-11-25 — Agendas et contacts : brancher le Synology (étape D1)

Première brique du plan « mails, agenda unique, contacts, tâches et assistant vocal »
(`docs/plan-mails-agenda-contacts-taches.md`). La base commune de l'agenda, des tâches et des
contacts est le **Synology** : Synology Calendar en CalDAV, Synology Contacts en CardDAV
(décision D0).

### Ajouté
- **Paramètres › Agendas et contacts** : chaque personne y branche **ses** comptes, avec
  l'adresse CalDAV et/ou CardDAV, l'identifiant DSM et le mot de passe. Une case permet
  d'accepter le certificat auto-signé d'un NAS sur le réseau local.
  - « **Tester** » se connecte et liste les **agendas** (avec mention « tâches » quand l'agenda en
    accepte) et les **carnets d'adresses** trouvés. Un échec dit pourquoi : mot de passe refusé,
    adresse introuvable, certificat, serveur injoignable…
  - Un **guide pas à pas** explique comment voir ces agendas dans **Business Calendar** sur
    Android (application DAVx⁵), avec un bouton pour copier l'adresse.
- Les comptes sont **personnels** : personne d'autre, administrateur compris, ne les voit. Le
  mot de passe est **chiffré** et n'est jamais renvoyé à l'écran. Il faut être connecté, et un
  automate (jeton d'API) n'y a pas accès.

### Vérifié
- Découverte contre un **vrai serveur CalDAV/CardDAV de test** (Radicale) : agenda avec
  événements et tâches et carnet d'adresses trouvés, depuis la racine du serveur comme depuis le
  chemin de l'utilisateur.

### Étape applicative
- **Brancher son compte** dans Paramètres › Agendas et contacts, puis cliquer « Tester ». Il faut
  que Synology Calendar et Synology Contacts soient installés sur le NAS.

## [v1.230.0] — 2026-11-25 — Contrat nounou : les heures viennent de la grille

### Ajouté
- **Un nouveau contrat se préremplit avec la grille d'horaires de la fiche** : jours d'accueil,
  horaires, jours par semaine, heures par jour (seulement si tous les jours ont la même durée) et
  **heures par semaine**. Ce dernier chiffre fonde la mensualisation : il n'est plus recopié de
  tête. Tout reste corrigeable à la main, puisque la grille annoncée n'est pas forcément celle qui
  sera négociée.
- **Contrat déjà créé : bouton « Reprendre la grille de la fiche »** dans la section « Jours et
  horaires ». Après confirmation, il remplace ces cinq champs et eux seuls : le taux, les congés
  et les frais ne bougent pas. Il est refusé sur un contrat signé (il faut alors un avenant) et
  quand la fiche n'a pas de grille.

### Corrigé
- Dans l'écran du contrat, les champs ne se mettaient pas à jour après « Remplir avec un
  exemple » sans recharger la page. Ils se rafraîchissent maintenant dès que leur valeur change.

Aucune étape applicative.

## [v1.229.0] — 2026-11-25 — Fiche nounou : place, vacances et grille d'horaires

### Ajouté
- **Dossier › Nounou › Visites et entretiens › fiche d'une personne** : un bloc
  **Disponibilités** remplace la date et le texte libre d'avant.
  - **Place** : place disponible, disponible à partir d'une date, ou pas de place sur les
    prochains mois. Il existe aussi un quatrième état, **non renseigné**, affiché en pointillés et
    jamais confondu avec « pas de place » : une fiche remplie à moitié n'écarte pas quelqu'un
    qu'on n'a pas encore interrogé.
  - **Vacances scolaires** : travaille, ne travaille pas, ou non renseigné.
  - **Grille d'horaires**, du lundi au dimanche, avec **plusieurs plages par jour** (9 h–12 h
    puis 14 h–18 h). Un jour sans plage apparaît **hachuré**, et le **total d'heures par semaine**
    s'affiche pendant la saisie. Une plage impossible (fin avant le début, chevauchement) est
    signalée en rouge et refusée.
  - **Exceptions et précisions** : le texte libre reste, sous la grille (« sauf le mercredi pendant
    les vacances »). Ce qui y avait déjà été saisi est conservé.
- La liste des personnes affiche « place disponible » ou « pas de place » quand c'est renseigné.
- **Comparer deux personnes** : trois lignes de plus (place, heures par semaine, vacances
  scolaires). Une case vide y veut dire « pas encore demandé ».

Aucune étape applicative (les colonnes s'ajoutent seules au démarrage).

## [v1.228.0] — 2026-11-25 — Sauvegardes restaurables directement

### Corrigé
- **Les sauvegardes de la base (manuelles et automatiques) sont maintenant au format de
  PostgreSQL 16**, la version du serveur. Avant, l'image du backend embarquait l'outil de
  sauvegarde en version 17 : ses fichiers ne se relisaient pas avec l'outil de restauration du
  conteneur postgres. C'est le piège rencontré lors de la restauration du 17/07, qu'il avait fallu
  contourner. Vérifié : une sauvegarde faite par la nouvelle image se relit avec le
  `pg_restore` 16 du conteneur postgres.
- Les sauvegardes faites **avant** cette version restent au format 17. La procédure pour les
  restaurer (un conteneur `postgres:17` jetable) est décrite en tête de `backend/services/backup.py`.

Aucune étape applicative.

## [v1.227.0] — 2026-11-25 — Créer : une tuile « Courrier / mail »

### Ajouté
- **Créer › Courrier / mail** : rédiger une lettre ou un mail **sans sélectionner de document**.
  Avant, il fallait passer par « Rapport rédigé », dont le bouton restait bloqué sur
  « Sélectionnez des documents ».
  - **Courrier ou mail**, destinataire, objet, ton (formel, cordial, neutre), puis « Ce que le
    courrier doit dire » en quelques phrases. Des documents peuvent servir d'appui (un certificat,
    une facture), mais ils restent **facultatifs**.
  - **L'expéditeur vient de Paramètres › Vos coordonnées.** Ce qui n'est pas renseigné n'est pas
    inventé : l'IA laisse un repère entre crochets ([date], [destinataire]…), à compléter avant
    l'envoi.
  - **IA locale par défaut, même quand l'IA GECO est activée** : un courrier contient presque
    toujours des données personnelles. Choisir un modèle GECO dans la liste reste possible pour
    l'administrateur, avec un avertissement rouge sous le choix.
  - Le résultat se relit et se modifie, puis se **copie**, s'exporte en **PDF / DOCX**, ou, pour un
    mail, **s'ouvre dans votre messagerie** avec l'objet et le texte préremplis. Matothèque
    n'envoie rien.
  - Les deux consignes de l'IA (`courrier.systeme`, `courrier.consigne`) sont modifiables dans
    Paramètres › Prompts. Le courrier est rangé dans l'historique sous « Courrier — objet », sans
    la liste des documents consultés à la fin.

### Corrigé
- **Paramètres › Vos coordonnées n'enregistrait rien** : l'écran disait « Enregistré », mais aucune
  des six valeurs n'était gardée, parce que le serveur ignorait ces réglages. Vu en branchant la
  tuile Courrier, qui s'en sert pour l'expéditeur. **Il faut les ressaisir une fois.**
- « Prochaine étape » du panneau Résultat ne demande plus de documents en mode Tuto wiki ou
  Courrier. Le bouton « Régénérer » marche aussi sans document dans ces deux modes.

### Étape applicative
- **Ressaisir ses coordonnées** dans Paramètres › Vos coordonnées : avant cette version, elles
  n'avaient jamais été enregistrées.

## [v1.226.0] — 2026-11-25 — Le LXC ne se fige plus quand le PC-GAME est éteint

Nuit du 22/11 : le LXC « docker » s'est figé deux fois ~40 min, et Linux a tué des applications
faute de mémoire (lycostorrent, seedmover, dashfav…). Le PC-GAME était injoignable. Tout le travail
de fond de Matothèque était alors retombé sur le Tika de secours du LXC, qui fait de l'OCR sur
2 cœurs sans aucune limite de mémoire.

### Modifié
- **Tant que le Tika du PC-GAME ne répond pas**, Matothèque ne démarre plus les tâches de fond qui
  passent par Tika : synchros du NAS, indexation, connecteurs, reprise du contenu. Elles **attendent
  en file, sans échouer**, et repartent seules au retour du PC-GAME. Le journal le dit
  (« Tika principal injoignable — tâches de fond en attente » / « … revenu »). Ce que tu attends
  devant l'écran (dépôt, upload, scan) bascule toujours sur le Tika de secours. Une tâche déjà en
  cours se termine comme avant.
- **Plafond mémoire de 2 Go, sans swap, pour Tika et ClamAV**, dans les composes du dépôt (LXC et
  NAS). Un manque de mémoire tue alors Tika seul, qui redémarre, au lieu de figer toutes les
  applications du LXC.

### Étape côté prod (déjà faite le 25/11)
- `/opt/docflow/docker-compose.yml` plafonné de la même façon (copie :
  `docker-compose.yml.avant-plafonds-memoire`), Tika et ClamAV recréés.

## [v1.225.1] — 2026-11-25 — Congés de naissance : la vérification en ligne couvre 7 règles de plus

### Modifié
- **« Vérifier en ligne »** (Devenir parent › Planning › Congés de naissance) contrôle maintenant
  **23 règles au lieu de 16**, sur **5 pages officielles** au lieu de 4. Le message de
  confirmation donne le bon nombre de pages. Les ajouts :
  - **congé supplémentaire de naissance** : le préavis d'un mois, sa réduction à 15 jours quand le
    congé suit immédiatement le congé de paternité, et le régime transitoire (enfants nés du
    1er janvier au 30 juin 2026 : délai de 9 mois à compter du 1er juillet 2026) ;
  - **jours fériés** : le lundi de Pâques, l'Ascension et le lundi de Pentecôte **de l'année en
    cours**, comparés au tableau officiel. Matothèque calcule ces dates lui-même, et une erreur
    d'un jour décalerait la fin du congé de naissance.
- Les 23 règles ont été relevées le 25/11/2026 et toutes figurent sur les pages officielles. La date
  « règles vérifiées le » passe donc au **25/11/2026**.
- Légifrance n'est toujours pas contrôlée : ses pages changent trop souvent de forme pour qu'on
  puisse y chercher une phrase fixe.

Aucune étape applicative.

## [v1.225.0] — 2026-11-25 — Indexation d'un partage NAS au fil du parcours

### Modifié
- **Indexer un dossier d'un partage NAS** (Paramètres › Sources, ou une ré-indexation) : les
  fiches arrivent **dès les premiers fichiers trouvés**. Avant, Matothèque parcourait d'abord
  **tout** l'arbre du partage : plusieurs minutes « Énumération des fichiers… » sur un gros
  dossier personnel, sans une seule fiche créée. Pendant le parcours, la barre dit maintenant
  « Parcours en cours — 12 traité(s) sur 40 trouvé(s) ». Le pourcentage apparaît dès que le
  parcours est fini et que le total est donc connu.
- « Annuler » arrête toujours le parcours au dossier suivant. Les fichiers déjà traités restent
  indexés.
- Inchangé : une racine refusée échoue tout de suite, et les dossiers refusés au compte sont
  sautés et nommés à la fin. La **synchronisation** (détection des absents) attend toujours la
  liste complète : sans elle, elle prendrait pour « absents » des fichiers pas encore vus.

Aucune étape applicative.

## [v1.224.2] — 2026-11-25 — Messages d'erreur complets ; aide sans adresse périmée

Trouvés en contrôlant à l'œil des écrans jamais vérifiés (Regroupements, Hugging Face,
diagnostic IA, prompts avec modèle préféré, Services) sur une installation de test.

### Corrigé
- **Diagnostic IA** (Paramètres › Demandes Mise à jour internet › Analyser) : quand Ollama ne
  répondait pas à temps, l'écran affichait « Ollama injoignable : » **sans rien derrière**. Les
  délais réseau n'ont pas de texte, et le message reprenait ce texte vide. Il dit maintenant
  pourquoi : « délai de connexion dépassé », « délai de réponse dépassé », « connexion impossible »…
  Même correction pour la liste des modèles, BookStack, reMarkable et la transcription.
- **Paramètres › Services & modèles IA** : l'aide donnait l'adresse de l'AIGUILLEUR d'**avant le
  20/11** (`192.168.42.105`). Elle ne cite plus d'adresse, seulement les ports ; l'adresse en
  vigueur est celle du champ.

### Vérifié, sans défaut
- Regroupements (liste, détail, consigne, modèle « auto »), page Hugging Face, prompts
  pré-enregistrés avec leur modèle préféré, Demandes Mise à jour internet. Aucune erreur dans la
  console du navigateur.

Aucune étape applicative.

---

## [v1.224.1] — 2026-11-25 — Paramètres : plus d'état périmé après « Enregistrer »

### Corrigé
- **Paramètres › Enregistrer** : juste après l'enregistrement, la liste des modèles GECO et les
  voyants des services pouvaient montrer l'**ancien** état pendant quelques secondes. Le serveur
  tourne en deux processus, et l'autre relit les réglages toutes les 2 s. L'écran recharge
  maintenant une seconde fois, 2,5 s plus tard, comme le faisait déjà l'enregistrement seul de
  l'adresse GECO.

Aucune étape applicative.

---

## [v1.224.0] — 2026-11-25 — Congés de naissance : « Employeur prévenu »

### Ajouté
- **Dossier « Devenir parent » › Planning › Congés de naissance** : chaque préavis (« Prévenir
  l'employeur… ») porte une case **« Employeur prévenu »**, avec la date de la coche.
  - C'est **la même case** que « fait » sur le jalon du préavis dans le planning : la cocher à un
    endroit la coche à l'autre, et **coupe les alertes d'échéance** de ce préavis.
  - Elle survit à un changement de scénario : une nouvelle validation ne décoche jamais rien.
  - Un préavis coché passe au vert, et n'est plus affiché en rouge « date passée ».
  - Tant que le congé n'est que **simulé**, il n'y a pas encore de jalon : l'écran invite à le
    valider dans le planning pour pouvoir cocher.

Aucune étape applicative.

---

## [v1.223.0] — 2026-11-25 — Comparatif : la progression avance critère par critère

### Amélioré
- **Rapports › Comparatif avec une grille d'analyse** : la barre restait à **0 %** pendant tout le
  1ᵉʳ candidat, car elle n'avançait qu'au changement de candidat. Elle avance maintenant **après
  chaque critère**.
  - Sous le candidat en cours : **l'étape** (« 2.1-Délais · critère 3/8 », « … (nouvel essai) »).
  - Chaque critère évalué apparaît **coché, avec sa note** (« ✓ Délais · 3/5 »), ou en rouge s'il a
    échoué. Un critère repêché au nouvel essai passe au vert.
  - Le **temps restant** s'estime dès le 1ᵉʳ critère (avant : après le 1ᵉʳ candidat entier).
- Le widget « Tâches » suit lui aussi l'avancement par critère.
- Sans grille, rien ne change : un seul appel IA par candidat, donc rien de plus fin à montrer.
- Le flux ne transporte que le titre du critère et sa note. Le texte de l'avis reste dans le
  résultat, comme avant.

Aucune étape applicative.

---

## [v1.222.0] — 2026-11-25 — « Remplir un modèle » suivi dans le panneau Résultat

### Ajouté
- **Rapports › Remplir un modèle** : le remplissage s'affiche maintenant dans le panneau **« Résultat »**,
  comme un rapport ou un comparatif. Jusqu'ici, seul le bouton disait « Remplissage… », et le panneau
  restait sur le récapitulatif.
  - **En attente** : la vraie raison de l'attente (autre tâche IA en cours, plage horaire…), avec
    Continuer / Laisser / Annuler, comme pour le comparatif.
  - **En cours** : l'étape et une barre d'avancement.
  - **Terminé** : le nom du fichier et un bouton **« Télécharger le .docx »**, qui **reste affiché**.
    Le téléchargement automatique est gardé ; si le navigateur l'a bloqué, le fichier se récupère là.
  - **Échec** : la raison, en clair.
- Quitter le mode puis y revenir ne relance pas le téléchargement.

Aucune étape applicative.

---

## [v1.221.0] — 2026-11-25 — Comparatif : chercher un document dans toute la GED

### Corrigé
- **Rapports › Comparatif**, dans un candidat déplié : la case **« Rechercher un document… »**
  n'avait jamais rien proposé. Elle filtrait une liste censée porter « les 500 premiers documents »,
  mais le serveur en sert 100 au plus : la demande était refusée, l'erreur passait inaperçue et le
  sélecteur affichait toujours « Tous les documents sont déjà dans ce groupe ».
  - La recherche interroge maintenant **le serveur**, par nom de fichier, sur **toute la GED** :
    à partir de **2 lettres**, 30 résultats affichés (« N autre(s) : précisez le nom » au-delà).
  - Elle dit aussi quand rien ne correspond, et quand le serveur ne répond pas.

### Retiré
- Le bouton **« Charger les groupes depuis les dossiers importés »**, pour la même raison : il n'a
  jamais rien chargé. **« Répartir les documents cochés par dossier »** fait ce travail, depuis
  l'arborescence « Quels documents ? ».

Aucune étape applicative.

---

## [v1.220.0] — 2026-11-24 — « Valider tout » dans le plan de classement

### Ajouté
- **Rangement › Plan de classement › À décider** : un bouton **« Valider tout (N) »** valide d'un coup les
  propositions affichées, après une confirmation qui en donne le nombre.
  - Il suit **« Limiter au dossier »** : limité à un dossier, il ne valide que ce dossier.
  - Une proposition **sans destination** n'est pas validée : elle se décide une à une (« Plutôt vers »).
    Leur nombre est indiqué à côté du bouton.
  - Une proposition déjà refusée ou déjà validée n'est pas touchée.
- Comme pour une validation à l'unité, **rien ne bouge** avant « Ranger ce lot », et le lot s'annule d'un
  clic. Chaque proposition validée garde le nom de la personne qui a validé.

Aucune étape applicative.

---

## [v1.219.3] — 2026-11-24 — Un rapport ne perd plus le début de ses documents en silence

### Corrigé
- **Rapport libre, analyse d'un regroupement, remplissage d'un modèle** : la part réservée aux documents
  dépassait ce que le modèle peut lire. Un rapport prenait jusqu'à 80 000 caractères pour environ 49 000
  lisibles : l'IA perdait alors en silence le **début** des premiers documents. Elle est désormais calculée
  pour que tout tienne, une fois retirées la consigne, l'instruction et la place de la réponse. Pour un
  rapport, cela fait environ 35 000 caractères de documents.
- Quand les documents sont plus longs, chacun est **coupé équitablement**, et la coupe se voit dans le
  texte envoyé à l'IA (« [... document tronqué ...] »).
- L'analyse d'un regroupement et le remplissage d'un modèle ont aussi désormais une **réponse plafonnée**,
  comme les rapports (v1.219.2).
- Avec un modèle GECO, dont le contexte est d'une autre taille, la limite précédente est conservée.

Aucune étape applicative.

---

## [v1.219.2] — 2026-11-24 — L'IA ne peut plus écrire sans fin dans un comparatif ou un rapport

### Corrigé
- **Comparatif classique et rapports** : la réponse de l'IA est désormais plafonnée, comme sur la grille
  d'analyse depuis le 01/10. Sans plafond, un prompt qui remplit tout le contexte pouvait faire écrire le
  modèle sans fin, bloquer la file de l'IA et finir en erreur 504 de la passerelle. Les plafonds sont
  larges pour leur usage :
  - liste des critères : 1 000 tokens ;
  - valeurs d'un candidat : 2 000 tokens, plus 150 par critère au-delà ;
  - commentaire des écarts : 1 500 tokens ;
  - rapport : 4 096 tokens, soit environ dix pages.
- Le plafond s'applique aussi quand le modèle est un modèle GECO.

### À savoir
- Le prompt d'un rapport peut dépasser le contexte du modèle : jusqu'à 80 000 caractères de documents
  pour environ 49 000 caractères de contexte. L'IA perd alors le début des premiers documents. Ce point
  est inscrit dans la ROADMAP.

Aucune étape applicative.

---

## [v1.219.1] — 2026-11-24 — Régler ses alertes depuis la cloche

### Ajouté
- **Cloche 🔔 › « Régler mes alertes »** : un lien en bas de la liste, et l'icône ⚙ en haut, ouvrent ses
  préférences d'alerte directement dans la cloche : quelles alertes recevoir, heures de silence. Un
  utilisateur non administrateur, qui n'a pas la page Paramètres, peut donc couper ou garder les
  **échéances du planning** (v1.219.0). L'administrateur y trouve en plus un lien vers tous les réglages
  de notification.

### Corrigé
- L'icône ⚙ de la cloche menait à la page Paramètres, réservée à l'administrateur, même pour un
  utilisateur qui n'y a pas accès.

Aucune étape applicative.

---

## [v1.219.0] — 2026-11-24 — Le planning prévient avant ses échéances

### Ajouté
- **Alertes d'échéance des jalons** (planning d'un dossier, ex. « Devenir parent ») dans la cloche 🔔, et
  donc aussi en notification Windows :
  - un **rendez-vous pris** ou un examen daté (semaines d'aménorrhée) : « Dans 3 jours : … » quand il
    arrive dans la semaine, puis « Demain : … » ou « Aujourd'hui : … », avec la date et l'heure ;
  - une **démarche obligatoire** dont on ne connaît que la période : « À faire à partir du mardi 15 juin :
    … », avec l'échéance réglementaire, dans la semaine qui précède le début de sa période ;
  - un simple conseil sans date précise ne prévient pas, pour que la cloche reste lue.
- Chaque alerte n'arrive **qu'une fois**, même lue ; un jalon coché « fait » ne prévient plus. Le clic
  ouvre le dossier directement sur l'onglet **Planning**.
- Le contrôle tourne **toutes les heures** dans le worker. Les heures de silence s'appliquent.
- **Paramètres › Notifications › Mes alertes** : nouvelle case « Échéances du planning », cochée par
  défaut. C'est la première alerte ouverte à **tous** les utilisateurs, pas seulement à l'administrateur.

### À savoir
- Les dates calculées (examens en SA, périodes) partent de la **date du terme** saisie dans Paramètres ›
  Dossiers — Parents. Sans terme, seuls les rendez-vous pris (date réelle) préviennent.
- Un utilisateur non administrateur n'a pas le lien « Paramètres » dans le menu : il reçoit les alertes,
  mais ne peut pas facilement les couper.

Aucune étape applicative.

---

## [v1.218.1] — 2026-11-24 — Un champ de tableur avec une espace dans son nom est reconnu

### Corrigé
- **Modèles XLSX** : un champ écrit `{{NOM_SOCIETE 2 }}` (avec une espace dans le nom) n'apparaissait pas
  dans la liste des champs détectés du modèle. Il est maintenant reconnu, sous le nom « NOM_SOCIETE 2 ».
  Les espaces autour du nom sont toujours ignorées, et un `{{ }}` vide n'est pas un champ.
- Les modèles **DOCX** ne changent pas : leur moteur de remplissage refuse une espace dans un nom de
  champ, il faut y écrire `{{NOM_SOCIETE_2}}`.

### Documentation
- **ROADMAP** : audit d'avancement du 24/11. Chaque case ouverte a été relue contre le code et le
  CHANGELOG : 67 livrées cochées, 15 sans objet, 32 partielles avec ce qui reste, chacune avec sa preuve.

Aucune étape applicative.

---

## [v1.218.0] — 2026-11-24 — Fin de lot : quoi, d'où, vers où ; notifications dans Windows

### Ajouté
- **Notification de fin de lot plus parlante** (rangement et annulation). Elle reste courte, c'est une
  notification : le nom du lot et l'emplacement, le nombre d'éléments et la taille, puis **d'où** et
  **vers où**, en une ligne chacun. Exemple :
  `Depuis : Series/NCIS/NCIS : NCIS.S01, NCIS.S02, NCIS.S03… (21 dossiers)` et
  `Vers : Series/NCIS : S01, S02, S03… (21 dossiers)`. Pour une annulation, le sens est inversé ; pour
  des renommages sur place, une seule ligne « Dans ».
- **Notifications dans Windows** : en bas du menu de la cloche, « Afficher aussi dans Windows ». Une
  fois l'option cochée et autorisée par le navigateur, chaque nouvelle notification apparaît aussi dans
  le centre de notifications de Windows, **quand Matothèque n'est pas au premier plan**. Un clic sur la
  notification ramène sur Matothèque et l'ouvre. Le choix est propre à chaque navigateur.

### À savoir
- Le navigateur n'autorise ces notifications que par **https://ged.tclement.fr**. Par
  `http://192.168.42.83:3003`, l'option le dit au lieu de s'afficher.
- Il faut qu'un onglet Matothèque soit ouvert, même en arrière-plan : c'est lui qui relève la cloche,
  toutes les 60 secondes. Navigateur fermé, rien n'arrive dans Windows.

Aucune étape applicative : cocher l'option, une fois, dans chaque navigateur qui doit en profiter.

---

## [v1.217.0] — 2026-11-24 — Le futur nom des épisodes, visible avant de ranger

### Ajouté
- **Rangement › Plan de classement — aperçu du futur nom** : sous une proposition de la règle des séries
  (un pack vidé dans sa saison, un épisode seul), une liste dépliable montre le nom que chaque épisode
  recevra ensuite : `NCIS.2003.S09E18.MULTi.1080p.mkv → NCIS - S09E18 - Le Fantôme.mkv`. Les
  sous-titres et les fiches `.nfo` suivent leur vidéo.
  - Dès « Règles seules » ou « Calculer », le nom apparaît **sans titre** (`NCIS - S09E18.mkv`).
  - **« Titres des épisodes (Plex) »** complète l'aperçu avec les titres français de Plex, lus à
    l'emplacement **actuel** des fichiers. Inutile d'attendre qu'ils soient rangés.
  - Un nouveau calcul garde les titres de Plex tant que l'élément et sa destination ne changent pas.
- **Aperçu du lot** : chaque fichier indique « puis, avec « Titres des épisodes » : <nom> ».

### À savoir
- C'est un **aperçu** : le lot range toujours les fichiers sous leur nom actuel. Le renommage reste une
  seconde validation, avec « Titres des épisodes (Plex) » une fois les fichiers rangés.

### Étapes applicatives
- Les propositions déjà calculées n'ont pas encore d'aperçu : relancer **« Règles seules »** sur le
  dossier, puis **« Titres des épisodes (Plex) »** pour avoir les titres. La colonne de base s'ajoute
  seule au démarrage.

---

## [v1.216.1] — 2026-11-24 — Le nom de modèle choisi part tel qu'il a été vérifié

### Corrigé
- **Assistant « Question », présentations, regroupements** : un nom de modèle saisi avec une espace en
  trop passait la vérification (faite sur le nom nettoyé), puis partait brut vers Ollama, qui répondait
  « modèle introuvable ». C'est maintenant le nom vérifié qui part. Un champ fait uniquement d'espaces vaut
  « Auto » jusqu'au bout, au lieu de partir tel quel.
- **Regroupements** : un champ modèle rempli d'espaces faisait ignorer le modèle préféré du groupe. Il
  s'applique de nouveau.
- **Toutes les routes de génération** : un nom de modèle de plus de 200 caractères est refusé (erreur 422)
  avant toute lecture des listes de modèles.

### Vérifié
- Un utilisateur non administrateur qui envoie un nom de modèle inconnu, bouton sur GECO, reçoit « non
  installé » sans qu'aucune requête parte vers la liste GECO. C'était déjà le cas depuis l'étape 5a ; un
  test le prouve désormais sur les 10 routes.

Aucune étape applicative.

---

## [v1.216.0] — 2026-11-24 — Séries rangées les unes dans les autres, bouton « Renommer », dossier proposé à la frappe

### Corrigé
- **Rangement › Plan de classement — séries imbriquées** : une série rangée en
  `Series/NCIS/NCIS/NCIS.S17…`, avec d'autres séries à côté (`Series/NCIS/NCIS Origins`,
  `Series/NCIS/Tony&Ziva`), n'avait **aucune proposition** : ni « Calculer », ni « Titres des épisodes
  (Plex) » ne regardaient aussi profond. La règle des séries propose maintenant :
  - quand un sous-dossier **répète** la série (`NCIS/NCIS`), ses saisons remontent dans la série
    (`Series/NCIS/S17`), comme un pack vidé ;
  - quand c'est **une autre série**, elle remonte entière dans la rubrique (`Series/NCIS Origins`). Ses
    saisons sont proposées au calcul suivant. Si le nom est déjà pris dans la rubrique, rien n'est proposé
    (ce serait une fusion) ;
  - un dossier sans saison reconnue (`Bonus`, `22.11.63/1`) n'est pas touché.

  Ce sont des propositions ordinaires : à valider, rangées par lot, annulables. Une fois les saisons en
  `S17`, « Titres des épisodes (Plex) » propose les noms `NCIS - S17E01 - Titre.mkv`.

### Ajouté
- **Rangement › Carte — « Renommer ces fichiers »** : dans « Noms de fichiers », quand des fichiers sont mal
  nommés, un bouton ouvre le Plan de classement sur l'emplacement et le dossier affichés. Le lien
  `/rangement?onglet=plan&emplacement=…&sous=…` peut aussi être partagé.
- **« Limiter au dossier » propose les dossiers à la frappe** : les vrais dossiers de l'inventaire, niveau
  par niveau (`Series/` liste les séries), sans tenir compte de la casse ni des accents. Taper `serie/ncis`
  retient `Series/NCIS`. Un chemin introuvable le dit, au lieu d'afficher « 0 proposition ». Les
  suggestions se pilotent au clavier (flèches, Entrée, Échap).

### Étapes applicatives
- Pour NCIS : *Plan de classement* › Médiathèque › « Limiter au dossier » = `Series/NCIS`, puis
  **« Règles seules »**. Valider, puis **« Ranger ce lot »**. Après le scan qui suit, relancer « Règles
  seules » pour les saisons de NCIS Origins et Tony&Ziva. Ensuite, **« Titres des épisodes (Plex) »**,
  une fois que Plex a revu la bibliothèque.

---

## [v1.215.0] — 2026-11-24 — Chaque message du chat laisse une trace, sans son texte

### Ajouté
- **Journaux › Traçabilité** : chaque message envoyé au chat laisse une ligne « Message au chat ». Ça
  vaut pour la bulle de chat, la page IA Internet et le diagnostic IA, qui passent tous par la même route.
  La ligne indique qui, quand, quel modèle, la durée, l'issue (réponse, erreur, interrompue), la taille de
  la question et de la réponse, le mode GED et si le message est parti chez GECO.
- **Jamais le contenu** : ni la question, ni la réponse, ni le nom des documents cités — décision de
  Thomas. La ligne est écrite à la fin de la réponse, même si l'utilisateur l'arrête en cours. Un
  journal indisponible ne bloque pas le chat.

### À savoir
- Le **journal des questions** (Journaux › « Questions posées à l'IA », plan RAG B2) garde toujours, lui, le texte des
  questions posées en mode « Auto » ou « Toujours », pour juger les réponses. Il est distinct de la
  Traçabilité, et ce changement ne le modifie pas.

Aucune étape applicative.

---

## [v1.214.1] — 2026-11-24 — Ménage : une route sans appelant retirée, un test à retardement corrigé

### Retiré
- **`GET /api/generate/models`** : plus rien ne l'appelait depuis la refonte de la liste des modèles (v1.166.0),
  qui passe par `/api/system/models`. Elle donnait pourtant la liste des modèles installés à tout utilisateur
  connecté, alors que la route officielle est réservée à l'administrateur. Aucun autre projet ne l'appelait.

### Corrigé (tests)
- `test_reprises_differees.py` : le test du nettoyage des tâches « fantômes » échouait depuis le 14/11 sans
  qu'aucun code n'ait changé. Il datait ses tâches avec l'heure réelle alors que le worker lisait une horloge
  figée au 12/11 : passé deux jours, la tâche paraissait trop récente pour être nettoyée. Les dates partent
  maintenant de l'horloge figée. Le worker, lui, était juste. Suite backend entièrement verte.

Aucune étape applicative.

---

## [v1.214.0] — 2026-11-24 — Ctrl+F trouve aussi le contenu des sections repliées

### Ajouté
- **Sections repliables** (Paramètres, Journaux, Administration, Dossiers) : une section repliée reste
  trouvable par la recherche du navigateur (Ctrl+F), et **se déplie toute seule** quand le mot cherché
  s'y trouve — chevron et mémorisation suivent. Avant, le contenu replié était invisible pour Ctrl+F.
  Chrome et Edge ; sur un navigateur qui ne le sait pas, la section reste simplement repliée, comme avant.
- Le bouton d'en-tête d'une section annonce son état (`aria-expanded`) aux lecteurs d'écran.

Les sections à chargement coûteux (Journaux : échecs IA, questions, audit) restent démontées une fois
repliées : elles ne sont donc pas trouvables avant d'être ouvertes.

Aucune étape applicative.

---

## [v1.213.2] — 2026-11-24 — Une commande indisponible se montre, grisée, et dit pourquoi

### Corrigé
- **Doublons**, **Liens** et **Paramètres › images** : le bouton « Explorer un dossier… » / « Cibler un
  dossier… » / « Explorer… » n'apparaissait pas tant qu'aucune source de fichiers n'était déclarée — sans
  rien dire. Il est maintenant toujours là, grisé, et son infobulle renvoie à Paramètres › Sources de
  fichiers.
- **Rangement › Plan** : une proposition sans destination n'avait pas de bouton « Valider ». Il est là,
  grisé, et explique qu'il faut choisir la destination dans « Plutôt vers ».

### Audit
- Revue des boutons et liens conditionnés par `&&` dans tout le frontend (leçon v1.84.3, le bouton
  « Diffuser » jamais apparu). Les autres conditions sont légitimes : état de l'écran (filtre actif, mode
  édition), droits (administrateur, auteur de la tâche), ou lien sans objet (pas d'URL de notice, pas de
  document lié) ; la dictée vidéo affichait déjà « Dictée indisponible ».

Aucune étape applicative.

---

## [v1.213.1] — 2026-11-24 — Un secret enregistré se dit « enregistré »

### Corrigé
- **Paramètres** : les champs secrets de **Google Drive**, **Dropbox**, **Transcription**, **Wiki BookStack**
  et **Hugging Face** (jeton et mot de passe) affichaient « vide = conserver l'existant » qu'un secret
  soit enregistré ou non — un champ vide se lisait « rien n'est enregistré », et l'on ressaisissait un
  jeton déjà en base. Ils disent maintenant « •••••••• enregistré » et une ligne verte « Enregistré
  (chiffré en base), jamais réaffiché », comme Home Assistant et Plex (même composant pour les huit).
- Après « Enregistrer », un secret saisi est vidé du champ et passe aussitôt à « enregistré » (il restait
  affiché, comme s'il allait être renvoyé).

Aucune étape applicative.

---

## [v1.213.0] — 2026-11-21 — Choisir ce qu'on range

### Ajouté
- **Rangement › Plan de classement** : champ **« Limiter au dossier »** (ex. `Tom/Factures`, avec les
  dossiers de l'emplacement proposés). La liste des propositions, le **calcul** (règles seules ou règles + IA)
  et l'**aperçu du lot** ne portent plus que sur ce dossier — pour commencer petit. Un calcul limité ne
  touche à rien hors de son dossier (aucune proposition retirée ailleurs).
- **Aperçu du lot** : une **case par élément**, tout coché au départ, « Tout cocher / Tout décocher ».
  Seules les lignes cochées entrent dans le lot ; le compteur dit « N / total ». Le libellé du lot porte
  le dossier choisi.

### Corrigé
- Un lot demandé avec une sélection **vide** prenait… **toutes** les propositions validées. Une liste vide
  ne désigne désormais rien (« Rien à ranger »), et le bouton « Ranger ce lot » est grisé sans case cochée.
- Anti-empilement des calculs : un calcul de tout l'emplacement qui attend couvre un calcul limité ; un
  calcul limité ne couvre que son dossier.

Aucune étape applicative. Les rangements restent faits par Thomas, depuis l'application.

---

## [v1.212.0] — 2026-11-20 — Un dossier fermé sur le NAS n'arrête plus l'indexation

### Corrigé
- **GED › Sources** : un seul sous-dossier que le NAS refuse d'ouvrir (droit retiré au compte de la
  source, ex. `homes/Tom/Rapport-PDF`) faisait échouer **toute** l'indexation, sans créer une seule fiche.
  Il est désormais **sauté**, le reste est indexé, et la fin de la tâche **nomme les dossiers non lus**.
  Une racine de partage refusée reste un échec franc.
- **Synchro** : les documents déjà indexés sous un dossier non lu ne sont plus marqués « absents » —
  on ne sait rien d'eux, ils restent tels quels.
- Paramètres › Sources : le résumé de synchro dit « ⚠ N dossier(s) non lu(s) (droits du compte) », et
  l'info-bulle les nomme.

Aucune étape applicative.

---

## [v1.211.1] — 2026-11-20 — Une série retéléchargée après son renommage n'est plus oubliée

### Corrigé
- **Rangement › Plan** : quand un dossier de série au nom de téléchargement a été renommé et rangé
  (`Quantum.Leap.1989.iNTEGRALE…` → `Quantum Leap 1989`), l'ancien nom continuait de « faire attendre » ses
  packs. Si la série revenait plus tard sous ce même nom technique (nouvelle saison téléchargée à côté du
  dossier renommé), ses packs n'étaient **jamais proposés**, ni signalés par la cloche. Un renommage rangé
  ne fait plus rien attendre dès que le scan qui suit le rangement a vu le nouveau nom ; avant ce scan, les
  packs attendent toujours (l'inventaire montre encore l'ancien dossier).

### À savoir
- Quantum Leap en prod n'était pas bloqué : le renommage est rangé depuis le 16/11 et ses 5 saisons
  (`Code.Quantum.S01` à `S05`) sont proposées vers `Series/Quantum Leap 1989/S01…S05` — **à valider puis
  ranger** dans Rangement › Plan.

Aucune étape applicative.

---

## [v1.211.0] — 2026-11-20 — Une réponse validée resservira

### Ajouté
- Une réponse de l'IA marquée **👍** ou **corrigée** devient une **réponse validée**. Quand une question
  **proche** revient (la même, autrement dite), elle est proposée en tête : **« 📌 Déjà répondu le …,
  d'après … »** — dans le **chat** (l'IA s'appuie dessus) et en **mode Question** (avec son texte).
- Elle n'est proposée que si **ses sources n'ont pas changé** depuis la validation : une source modifiée,
  absente ou supprimée la retire d'elle-même. Le détail du journal dit si elle est active ou périmée, et
  pourquoi.
- **Journaux › Questions posées à l'IA** (administrateur) : case « Proposer les réponses validées »
  (allumée), avec le nombre de réponses validées.

### Choix assumés
- Ses sources = celles de la réponse, **sans** les documents jugés « hors sujet » ; sans aucune source,
  pas de réponse validée (rien ne permettrait de la périmer).
- Une réponse validée sert aussi aux autres utilisateurs (décision Q5) — Matothèque n'ayant pas de droits
  par document, tout utilisateur voit déjà ces sources.
- Elle est effacée avec sa question (conservation de 180 jours, effacement par l'utilisateur).

### Corrigé
- Les colonnes JSON des retours enregistrent un vrai NULL (et non le JSON `null`) quand une valeur est retirée.

Aucune étape applicative : la colonne se crée au démarrage.

---

## [v1.210.1] — 2026-11-20 — La pastille « Transcription » juge Voxtral, pas Ollama

### Corrigé
- La pastille **Transcription** interroge d'abord l'état de Voxtral (`/voxtral/state` du proxy de
  PC-GAME : quelques millisecondes, veille comprise) au lieu de sa liste de modèles, que ce proxy
  fusionne avec celle d'Ollama : une passerelle Ollama injoignable la faisait passer au rouge alors que
  la transcription n'en dépend pas. Un autre serveur de transcription est sondé comme avant.

### À savoir (hors Matothèque, relevé le 20/11)
- Le proxy Voxtral visait l'ancienne adresse d'AIGUILLEUR (.105) : corrigé dans `O:\Github\voxtral\.env`.
- La pastille reste rouge tant que la règle de pare-feu « Voxtral 8012 - Matotheque .83 seulement » de
  PC-GAME ne vaut que pour le profil Privé : la carte Ethernet est passée en profil Public, la prod
  n'atteint plus le port 8012 (transcription et dictée réellement injoignables depuis la prod).

---

## [v1.210.0] — 2026-11-20 — Le classement peut apprendre de vos retours (éteint par défaut)

### Ajouté
- **Journaux › Questions posées à l'IA** (administrateur) : case **« Le classement des documents apprend
  des retours pertinent / hors sujet »**, avec le nombre de questions dont des sources ont été jugées.
  Allumée : pour une nouvelle question, les documents jugés **pertinents** pour des questions **proches**
  (même sens, autrement dite) montent, ceux jugés **hors sujet** descendent — dans la recherche de la GED,
  le chat et le mode Question. Effet **borné** (au plus ±30 % du score : aucun document n'est masqué) et
  **réversible** (décocher, ou effacer la question ou son retour, annule l'effet aussitôt).
- La mesure de la qualité de recherche (B0) compare les deux : `--apprentissage` / `--sans-apprentissage`.

### Choix assumés
- **Éteint par défaut** : au 20/11, aucun retour n'existe encore en production, donc aucun gain mesurable.
  Le plan ne l'allume que si la mesure montre un gain.
- Un 👍/👎 seul (sans juger les documents) ne change pas le classement : il ne dit pas quel document
  était bon.

Aucune étape applicative : les colonnes se créent au démarrage ; le réglage reste éteint.

---

## [v1.209.0] — 2026-11-20 — Vos corrections ne sont plus défaites par l'IA

### Ajouté
- **Fiche document › Catégorie › Corriger** : la catégorie et la sous-catégorie se corrigent enfin à la
  main (la liste fermée est proposée, une catégorie à soi reste possible).
- Tout champ corrigé à la main sur la fiche (catégorie, étiquettes, résumé, entités, mots-clés) porte la
  marque **« corrigé à la main »** et n'est plus remplacé par l'IA : ni « Relancer l'IA », ni le rattrapage
  de nuit, ni une **nouvelle version du fichier** (avant, elle effaçait toute la fiche, corrections
  comprises), ni une règle de classement d'emplacement. **« Rendre à l'IA »** lève la marque.
- Vos corrections de catégorie servent d'**exemples** à l'IA pour classer les documents proches (même
  dossier d'abord) — prompt `enrichissement.exemples`, modifiable dans Paramètres › Prompts système.

### Corrigé
- Un enrichissement dont la réponse de l'IA n'avait pas d'« entités » échouait sous PostgreSQL (JSON
  `null` refusé par l'index de recherche) : il écrit désormais des entités vides.

### Choix assumés
- Une correction l'emporte sur une règle de classement d'emplacement : c'est le choix le plus précis.
- Les catégories déjà corrigées avant cette version (A3a) sont reprises telles quelles ; les étiquettes,
  résumés, etc. corrigés AVANT cette version ne portent pas la marque (rien ne les distinguait).

Aucune étape applicative : les colonnes se créent au démarrage.

---

## [v1.208.0] — 2026-11-20 — Le mode Question ne relit plus un document déjà lu

### Modifié
- **GED › mode Question** : ce que l'IA a lu dans chaque document (paie ou non, employeur, salarié,
  période) est désormais **gardé en base** (`faits_documents`). Une question qui retombe sur un document
  déjà lu ne rappelle plus l'IA — même après un redémarrage, et quel que soit le processus du backend
  qui répond. Avant, ce souvenir vivait en mémoire : perdu à chaque mise à jour, et en double.
- Le souvenir ne sert que pour le **même texte** et le **même prompt** : une extraction relancée (OCR),
  une nouvelle version du fichier ou une modification du prompt `qa.extraire` dans Paramètres › Prompts système
  font relire le document. Il disparaît avec le document ; un échec de l'IA n'est jamais gardé.

Aucune étape applicative : la table se crée au démarrage et se remplit au fil des questions.

---

## [v1.207.1] — 2026-11-20 — Le calcul du plan de classement n'échoue plus sur une proposition déjà en base

### Corrigé
- **Rangement › Plan** : « Calcul du plan de classement n'a pas abouti … `uq_plan_proposition` » (vu sur
  `Media-Antho`). Le calcul IA lisait les propositions au début et n'écrivait les nouvelles qu'à la fin,
  des heures plus tard : une proposition écrite entre-temps pour le même dossier faisait échouer TOUT le
  calcul. Chaque proposition est désormais écrite tout de suite ; si elle existe déjà, elle est reprise
  et mise à jour (plan, renommage des séries, titres d'épisodes).

Aucune donnée à nettoyer (la contrainte a empêché tout doublon). **Après livraison** : relancer
« Calculer » sur la Médiathèque, ou laisser faire le calcul IA de la nuit.

---

## [v1.207.0] — 2026-11-20 — 👍 / 👎 sur les réponses de l'IA

### Ajouté
- Sous chaque réponse du **chat** (GED en Auto ou Toujours) et du **mode Question** de la GED :
  **« Cette réponse vous aide ? » 👍 / 👎**, **Corriger** (écrire la bonne réponse) et, pour chaque document
  fourni à l'IA, **pertinent / hors sujet**. Un clic suffit et s'enregistre aussitôt ; re-cliquer le retire ;
  rien n'est obligatoire. Après un 👎, la liste des documents s'ouvre pour dire lequel était hors sujet.
- **Mes questions à l'IA** (chat) et **Journaux › Questions posées à l'IA** : le retour se voit (et se modifie)
  dans le détail de chaque question ; la liste montre 👍/👎/corrigée, un bilan, et se filtre par retour.

### Choix assumés
- Seule la personne qui a posé la question juge sa réponse ; l'administrateur LIT les retours des autres.
- Les retours sont gardés avec la question (même conservation, effacés avec elle). Ils serviront à mieux
  classer les documents (étape suivante B4), seulement si la mesure montre un gain.

Aucune étape applicative : la table se crée au démarrage.

---

## [v1.206.0] — 2026-11-19 — Les questions posées à l'IA sont gardées sur le serveur

### Ajouté
- **Journal des questions** : chaque question posée au **chat** (GED en Auto ou Toujours) et au **mode
  Question** de la GED est gardée sur le serveur, avec la réponse, les documents fournis à l'IA (et les
  passages envoyés pour un long document), le modèle, la version des prompts utilisés et la durée. Une
  réponse interrompue (bouton Arrêter) ou en erreur est gardée aussi, telle que vous l'avez vue.
- Bouton **« Mes questions à l'IA »** (icône horloge) en haut du chat : chacun retrouve et efface SES
  questions, une par une ou toutes d'un coup.
- **Journaux › Questions posées à l'IA** (administrateur) : les questions de tous, et la durée de
  conservation — **6 mois par défaut**, puis effacement automatique (« Tout garder » possible).

### Choix assumés
- Le chat en mode GED **Jamais**, la page IA Internet et le diagnostic IA ne vont pas au journal : sans
  documents consultés, il n'y a rien à juger (les retours 👍/👎 de l'étape suivante portent sur les sources).
- Tout reste local ; le journal ne bloque jamais une question (s'il est indisponible, la réponse arrive quand même).

Aucune étape applicative : la table se crée au démarrage.

---

## [v1.205.0] — 2026-11-19 — Recherche : plus de bons documents en tête, et le chat lit le bon passage

### Modifié
- **Recherche de la GED** : elle combine désormais quatre indices — tous les mots dans le texte, le **nom
  du fichier** même approché (accent différent, titre noyé dans « 10-Fièvre au marais.mp3 »), les mots
  du résumé et des étiquettes de l'IA (il suffit d'un), et le sens. Le classement se fait au rang de
  chaque indice (fusion « RRF »), ce qui ne dépend plus du nombre de résultats demandés. Mesuré sur les
  30 questions de référence : le bon document est dans les 5 premiers pour **53 %** des questions (47 %
  avant), dans les 10 premiers pour **57 %** (47 %). Une recherche prend 0,1 à 0,3 s.
- L'**assistant** (« Monter un dossier ») et le **mode Question** utilisent la même recherche.
- Les documents **absents** (fichier disparu de sa source) ne sortent plus dans la recherche.
- **Chat de la GED** : pour un long document, l'IA reçoit le passage le plus proche de votre question
  au lieu des 1 500 premiers caractères (souvent le sommaire). Un document court est envoyé en entier.

### Constat (non corrigé ici)
- Calculer le sens d'une question prend de 0,2 à 10 s selon l'occupation de la carte graphique ; au-delà
  de 8 s, la recherche se contente du texte (l'écran l'indique). À voir avec l'AIGUILLEUR.

---

## [v1.204.0] — 2026-11-19 — Fichiers vides (que des zéros) signalés en erreur

### Ajouté
- **Fichier rempli de zéros** : un fichier qui garde sa taille mais ne contient plus que des octets
  nuls (contenu perdu sur le NAS ou le disque) passe désormais en **erreur**, avec le message
  « Fichier vide : il ne contient que des zéros (N octets)… Restaurez-le depuis une sauvegarde : il
  sera relu automatiquement ». Avant, il restait « lu » sans texte, sans rien signaler : 353 fichiers
  du NAS étaient dans ce cas au 19/11. Ni Tika ni l'IA ne sont appelés pour eux.
- Une fois restauré, le fichier est relu par le rattrapage de nuit (les erreurs sont reprises chaque
  semaine), ou tout de suite par « Forcer l'analyse » sur sa fiche.

### Non concernés
- Un fichier de **taille zéro** (vide assumé) et un texte **UTF-16** (un octet nul sur deux) ne sont
  pas signalés.

### Étape applicative
- Relire une fois les documents déjà indexés (422 « format non reconnu ») : fait au déploiement.

---

## [v1.203.0] — 2026-11-19 — Prompts : les consignes essentielles ne peuvent plus être retirées

### Ajouté
- **Consignes à garder** (*Paramètres › Prompts système*, et fenêtre « Consignes de base » de Créer) :
  quand vous modifiez un prompt, les consignes essentielles de son texte d'origine doivent rester —
  « Réponse en JSON seul » (21 prompts), « Ne rien inventer » (20), « Réponse en français » (11). Une
  version qui en retire une est refusée, avec la raison et une phrase à reprendre ; la reformuler
  (« seulement un JSON » au lieu de « UNIQUEMENT un objet JSON ») reste permis. L'écran affiche, pour
  chaque prompt, les consignes à garder. « Faire relire » signale de même une proposition qui en perd une.

### Refus assumé
- Pas de **fragments partagés** (`commun.json_strict`…) comme le prévoyait le plan : ces consignes ne
  sont recopiées à l'identique dans aucun prompt — chacune est cousue au sien (clés attendues, ordre
  des champs, valeurs à ne pas inventer). Les factoriser aurait changé le texte envoyé de 25 à 30
  prompts, donc les réponses des modèles, et une seule retouche aurait touché les 30 d'un coup. Le
  texte envoyé aux modèles est **inchangé**.

---

## [v1.202.0] — 2026-11-18 — Prompts : plus aucun dans le navigateur, et l'historique des vôtres

### Modifié
- **Consignes de base « document de référence »** (Créer › Tableau comparatif › Analyser / Version
  corrigée) : leur texte d'origine et l'assemblage du prompt final sont maintenant faits par le
  serveur — même texte qu'avant, à l'octet près (vérifié sur 10 cas capturés avant le changement). Le
  contrôle de la consigne (au moins 3 sections « ## ») se fait aussi à l'enregistrement, côté serveur.
  Elles restent modifiables par la fenêtre « Voir / modifier la consigne de base ».
- **Assistant IA internet** : sa consigne système vient du registre du serveur (clé
  `internet.formulation`, modifiable dans *Paramètres › Prompts système*) ; le navigateur n'envoie plus
  aucun texte de consigne.

### Ajouté
- **Historique des prompts enregistrés** (*Paramètres › Génération*) : chaque modification crée une
  version ; « Historique » les liste, « Restaurer » en reprend une (sans rien perdre). Les prompts créés
  avant reçoivent leur première version au premier usage.

### Corrigé
- Les prompts pré-remplis d'une installation neuve ne recommandent plus `mixtral` / `mistral`
  (absents) : « Auto ».

### Étape applicative
- Aucune (tables créées au démarrage).

---

## [v1.201.0] — 2026-11-18 — Paramètres › Prompts système : voir et modifier les prompts de l'IA

### Ajouté
- Nouvelle section **Paramètres › Prompts système** (administrateur) : les 39 prompts que Matothèque
  envoie aux modèles, groupés par usage, avec leur version active (« origine » ou « vN »), leur
  historique et la différence avec l'origine.
- **Modifier un prompt sans redéployer** : chaque enregistrement crée une nouvelle version (jamais
  d'écrasement), servie à tous les processus en moins de 5 s ; *Revenir à l'origine* et *restaurer*
  une ancienne version en créent une aussi. Le **contrat** est vérifié : une variable manquante ou en
  trop, une accolade orpheline, un texte trop court sont refusés (le bouton reste grisé).
- **Essayer** envoie le texte en cours au modèle local de l'usage (rien n'est enregistré) ; **Faire
  relire par l'IA** propose une version retravaillée, contrôlée elle aussi.
- Une version devenue incompatible avec le code est ignorée (l'origine est servie) au lieu de faire
  échouer l'appel.

### Étape applicative
- Aucune : la table `prompts_versions` est créée au démarrage ; tant que rien n'est modifié, les
  modèles reçoivent exactement les mêmes textes qu'avant.

---

## [v1.200.1] — 2026-11-18 — Prompts : tous dans le registre

### Interne
- Les **26 prompts** encore écrits en dur dans le code (comparatif, grille, présentation, rapport,
  Rangement, dossiers, musique, vidéo, wiki…) sont dans le registre `services/prompts.py` : 33 clés,
  chacune avec son usage, son format de sortie et ses variables, remplies par `prompts.rendre()`
  (variable manquante ou en trop = erreur). **Ce que reçoivent les modèles ne change pas d'un octet** :
  45 cas capturés avec le code d'avant (`tests/donnees/prompts_origine_a3c.json`) sont rejoués et
  comparés. Prépare l'écran *Paramètres › Prompts* (A4-A5).

### Étape applicative
- Aucune.

---

## [v1.200.0] — 2026-11-18 — IA : chaque appel dit à quoi il sert

### Modifié
- **Plus aucun appel IA en usage « autre »** : les 25 qui partaient sans usage déclaré portent
  désormais le leur vers l'AIGUILLEUR (en-tête `X-AI-Usage`) — **analyse** (comparatif, grille,
  fiches et recommandation, assistant, emplacement wiki, Rangement, agenda, import de dossier),
  **rapport** (présentation, regroupement, modèle à remplir, bilan d'idées), **resume** (résumés de
  modèles et de ressources), **chat** (musique, vidéo, relecture de prompt), **enrichissement** (résumé
  des différences entre deux versions, tâche de fond). La passerelle range enfin ces appels, et la
  baisse de « autre » dans son journal mesure l'avancement des prompts A3.
- Aucun appel servi à une demande à l'écran ne porte un usage de fond (refusé à GECO) — vérifié par test.

### Étape applicative
- Aucune.

---

## [v1.199.1] — 2026-11-18 — Catégories : correspondances corrigées avant le regroupement

### Corrigé
- **« contrôle »** (57 fiches) et **« document multimédia »** (77 fiches) vont en « autre » au lieu de
  formation / vidéo : trop ambigus (décision de Thomas, d'après la simulation sur la production).
- Le radical « conte » prenait aussi **« contenu »**, « contexte », « contestation » : ces catégories ne
  partent plus en « livre ».

### Étape applicative
- **Thomas** : *Paramètres › Maintenance › Catégories : liste fermée* → *Simuler*, puis *Regrouper*.

---

## [v1.199.0] — 2026-11-18 — Catégories : une liste fermée au lieu de 1 142 inventions

### Modifié
- **L'IA classe dans une liste fermée de 24 catégories** (+ « autre ») au lieu d'inventer les siennes :
  contrat, musique, présentation, livre, image, documentation technique, rapport, facture,
  correspondance, administratif, note, candidature, audio, formation, livre audio, informatique,
  finances, publication, juridique, vidéo, projet, recette, santé, immobilier. Une réponse hors liste
  est ramenée à la plus proche (`livre_audio` → livre audio, `photographie` → image, `roman policier` →
  livre…), sinon « autre » ; la réponse d'origine est gardée. Les catégories des **règles de
  classement** restent valides telles quelles.
- **Une catégorie corrigée à la main** est désormais marquée : ni le regroupement ni un nouvel
  enrichissement ne la remplacent.

### Ajouté
- *Paramètres › Maintenance › Catégories : liste fermée* : **Simuler** le regroupement des fiches
  existantes (rien n'est écrit, correspondances détaillées), **Regrouper** (l'ancienne catégorie est
  gardée en base), **Annuler le regroupement**. Mesuré sur la production le 18/11 : 92 % des 78 139
  fiches tombent dans une catégorie de la liste, le reste (surtout « document ») devient « autre ».

### Étape applicative
- **Thomas** : *Simuler*, relire les correspondances, puis *Regrouper* (annulable). Sans cela, seules
  les nouvelles fiches suivent la liste et le filtre par catégorie de la GED reste émietté.

---

## [v1.198.0] — 2026-11-18 — Rangement : « Recalculer » ne lance plus le même calcul IA plusieurs fois

### Corrigé
- **« Calculer » (plan de classement) cliqué plusieurs fois** : chaque clic ajoutait un calcul, et tous
  partaient ensemble au créneau de nuit. Le 16/11, quatre clics sur la Médiathèque ont fait quatre fois
  le même travail (≈ 2 400 appels IA de trop). Désormais, un calcul du même type qui attend déjà pour
  l'emplacement est réutilisé, et l'écran le dit (« rien n'est relancé en double »).
- **« Règles seules » et le calcul IA d'un même emplacement** ne tournent plus en même temps : le second
  attend le premier. Lancés ensemble, l'un des deux échouait sur une proposition en double
  (`uq_plan_proposition`, 16/11 à 22 h 09 et 17/11 à 1 h 35).

### Documentation
- Relevé de l'étape 6 des lots IA (`docs/mesures/lots-ia-2026-11-18.md`) : chargements de modèle à
  1,7 pour 1 000 appels sur la plus grosse charge de la période, aucune erreur 500 ; le relevé « 24 h
  sous charge » attend une vraie charge du pipeline.

### Étape applicative
- Aucune.

---

## [v1.197.0] — 2026-11-18 — n8n retiré, rattrapage de nuit dans Matothèque

### Retiré
- **n8n** ne fait plus partie de Matothèque : voyant de l'en-tête, adresse et test dans *Paramètres ›
  Services*, workflows (`n8n/workflows/`) et script d'import. Ses trois workflows ne servaient plus :
  la surveillance des dossiers visait des « dossiers surveillés » vides (l'indexation continue passe par
  les Sources), le webhook de rapports n'avait aucun client, et la réindexation de nuit appelait une
  route qui ne lit que les chemins locaux. Aucun ne tournait depuis l'activation de l'authentification
  (11/11). Les **jetons d'automates** restent, pour les scripts.

### Ajouté
- **Rattrapage de nuit** (*Paramètres › Maintenance*) : chaque nuit à 02:00, le worker remet en file,
  par paquets de 100 au plus par volet, les documents **en erreur** (relecture du fichier, NAS compris),
  ceux qui ont du texte **sans analyse IA**, et ceux **sans vecteurs** — invisibles à la recherche par
  le sens (1 220 en prod le 18/11). Un document retenté il y a moins de 7 jours attend ; les tâches
  respectent la pause IA et la plage horaire des tâches de fond. Heure et plafond réglables, plafond 0 =
  coupé ; le dernier passage et son bilan sont affichés.

### Étape applicative
- Dans **n8n** (hors Matothèque) : désactiver ou supprimer les trois workflows Matothèque. Les trois
  jetons d'automates qu'ils utilisaient sont révoqués lors du déploiement.

---

## [v1.196.0] — 2026-11-18 — File IA : « Pourquoi ma tâche attend ? »

### Ajouté
- Le panneau d'attente d'une tâche IA (rapport, comparatif, présentation, regroupement) porte un lien
  **« Pourquoi ma tâche attend ? »** vers la page d'aide du wiki (livre *Matothèque › Utilisation*) :
  chaque message expliqué, ordre de passage, estimation, boutons Continuer / Laisser / Annuler, réglages
  administrateur. Page publiée le 18/11 (wiki, page 287) ; elle est trouvée par son titre.

### Étape applicative
- Aucune : la page est déjà dans le wiki. Le lien n'apparaît que si l'adresse du wiki est réglée.

---

## [v1.195.0] — 2026-11-16 — Wiki : le cockpit dit ce qu'il a fait d'une proposition

### Ajouté
- Une proposition **« Transmise au cockpit »** passe d'elle-même à **« Appliquée »** ou **« Refusée »**
  (avec qui, quand, et le motif) dès que le cockpit a statué : il dépose un petit compte rendu
  `propositions/decisions/<proposition>.json` (format `cockpit-docs-decision/1`), relevé toutes les 15 min
  avec les manifestes, puis retiré. Visible dans *Wiki › Propositions › Toutes*.
- Sans ce compte rendu, rien ne change : la proposition reste « Transmise au cockpit ».

### Étape applicative
- Côté **cockpit** : écrire ce fichier à « Appliquer » et à « Refuser » (contrat : `docs/reception-doc-applications.md` § 7 ter).

---

## [v1.194.1] — 2026-11-16 — Rangement : les nouveaux épisodes placés juste après le scan

### Corrigé
- Après un scan, les **nouveaux éléments** (épisodes, séries, dossiers arrivés) reçoivent leur proposition
  **dans les secondes qui suivent** par les règles (dont la règle des séries). Avant, ils attendaient le
  calcul IA de la nuit — et ce calcul était même sauté si un « Calculer (règles + IA) » attendait déjà.
- L'IA ne passe la nuit que sur ce qu'aucune règle n'a placé. Rien de déjà proposé ou décidé n'est recalculé.

### Rappel
- Le scan ne repart pas de zéro : il relit la liste des dossiers (≈ 6 s pour la Médiathèque, ≈ 2 min pour
  Home-TOM) mais n'écrit que ce qui a changé. Pas besoin de « Calculer » après un ajout : scanner suffit.

---

## [v1.194.0] — 2026-11-16 — Wiki : proposer une modification sur toutes les pages

### Ajouté
- **« Proposer une modification » sur toutes les pages du wiki**, livres existants et futurs (tous les
  utilisateurs). Une page écrite avec l'éditeur visuel est montrée en Markdown pour être corrigée.
- **Wiki › Liste des livres › Propositions** (administrateurs, avec le nombre en attente) : avant / après
  ligne à ligne, auteur, commentaire ; **Appliquer** écrit la page dans BookStack et y pose l'étiquette
  « Modifiée via la Matothèque » (proposé par…, validé par…, date) ; **Refuser** avec un motif. Si la page a
  été modifiée dans BookStack entre-temps, la Matothèque le dit avant d'écraser.
- Pages du cockpit : inchangé, la proposition part au projet. Pages de Sapyn / Foulée : « à reporter dans le
  projet », jamais écrites dans BookStack (leur prochain envoi l'écraserait).

### Étapes applicatives
- Aucune : la table `propositions_wiki` se crée seule au démarrage.

---

## [v1.193.1] — 2026-11-16 — Wiki : le bouton « Proposer une modification » apparaît

### Corrigé
- Le bouton n'apparaissait sur aucune page : « ce projet est publié par le cockpit » était déduit d'un dossier
  propre au conteneur du worker, invisible de l'API et perdu à chaque déploiement. C'est désormais noté
  **en base** ; les copies des manifestes traités vont sur un volume persistant (`storage/exports/docs-cockpit`).

### Étapes applicatives
- Aucune : la colonne se crée seule au démarrage, et `gestion-projet-appli` est marqué une fois (dépôt du 16/11).

---

## [v1.193.0] — 2026-11-16 — Wiki : proposer une modification d'une page du cockpit

### Ajouté
- **GED › Wiki › Liste des livres** : sur une page publiée par le cockpit, bouton **« Proposer une
  modification »** (tous les utilisateurs). On corrige le texte, on dit pourquoi, on envoie : la proposition
  part au projet avec **le nom de son auteur** (compte de la session SSO), puis elle est relue et appliquée
  depuis le cockpit. Le dépôt suivant republie la page corrigée.
- Ces pages ne se modifient plus dans BookStack : une retouche faite là-bas serait écrasée au dépôt suivant.

### Étapes applicatives
- Aucune côté Matothèque. Côté **cockpit**, la liste des propositions et le bouton « Appliquer » arrivent
  avec sa prochaine version : d'ici là, les propositions s'accumulent sans être perdues dans
  `Docs-applications\<projet>\propositions\`.

---

## [v1.192.1] — 2026-11-16 — Sources : saisie de l'hôte, Source svc-ged reconnue

### Corrigé
- **Nouvelle source SMB** : coller un chemin complet (`\192.168.42.200\Partage-Nas-Mato\…`) dans le champ
  hôte ne garde plus que le serveur. Avant : « Name or service not known » au test. Le dossier se choisit
  ensuite, en parcourant la source.
- **Docs du cockpit** : la Source du compte `svc-ged` créée par l'écran (sans dossier de base) est bien celle
  qu'utilise le relevé ; elle n'était jamais trouvée.

### Étapes applicatives
- Source « Docs-applications » : hôte `192.168.42.200`, compte `svc-ged`, **« Réservée au Rangement » décochée**.

---

## [v1.192.0] — 2026-11-16 — La doc du cockpit publiée dans BookStack

### Ajouté
- **Docs du cockpit → BookStack** : le cockpit dépose `[GED]\Docs-applications\<projet>\manifeste.json` ; la
  Matothèque le relève **toutes les 15 min** (ou *Paramètres › Passerelle de publication › Relever les dépôts
  maintenant*), le publie dans BookStack par sa passerelle (même page mise à jour d'un dépôt à l'autre,
  bandeau « généré automatiquement », étagère), puis **retire** le manifeste : la fiche du cockpit passe à
  « pris en charge ».
- **Compte rendu dans le dossier du projet** : `resultat.json` (liens des livres, pages créées / mises à jour /
  inchangées) ou `erreur.json` (projet non déclaré, livre non autorisé, MIS/Geco, manifeste invalide). Une
  panne de BookStack garde le manifeste pour le relevé suivant.

### Corrigé
- Passerelle : une date de génération sans fuseau horaire faisait échouer une republication.

### Étapes applicatives
- **Source SMB** du dossier `Partage-Nas-Mato/[GED]/Docs-applications` (compte `svc-ged`), si elle n'est pas
  encore créée : c'est l'étape de la v1.191.0, dont le relevé se sert. Droit DSM : lecture **et suppression**.
- **Paramètres › Passerelle de publication** : déclarer le projet **`gestion-projet-appli`**, livre autorisé
  **`Cockpit Projets`** (le jeton affiché ne sert pas au cockpit). Sans ça, le dépôt est refusé avec un
  `erreur.json` « projet_inconnu ».

---

## [v1.191.0] — 2026-11-16 — Recevoir la documentation des autres applications

### Ajouté
- **Doc des applications** : une application **dépose** sa doc dans
  `\\192.168.42.200\Partage-Nas-Mato\[GED]\Docs-applications\<appli>\` (simple copie, aucun secret) ; la
  Matothèque la ramasse, la classe et la versionne. Plus d'interconnexion appli → wiki. Convention :
  `docs/reception-doc-applications.md`.
- **Règles de classement par emplacement** (Paramètres › Sources & indexation › Règles de classement) :
  catégorie, tags, tag tiré du sous-dossier ; en « fixe », l'IA ne reclasse plus ces documents, même à
  chaque nouvelle version.
- **Versions** : le texte des 5 dernières versions remplacées est conservé et relisible ; libellé de
  version tiré de l'en-tête du fichier.
- **En-tête Markdown** `appli / version / titre` lu à l'import (retiré du texte indexé).
- Menu **« Doc des applis »** (tous les utilisateurs) : par application, version, dernier dépôt, alerte
  au-delà de 90 jours sans dépôt, historique des versions.

### Étapes applicatives
- **DSM** : lecture pour `svc-ged` sur `Partage-Nas-Mato\[GED]\Docs-applications`.
- **Paramètres › Règles de classement** : créer « Docs des applications » (dossier
  `\\192.168.42.200\Partage-Nas-Mato\[GED]\Docs-applications`, Documentation › Applications, tag
  `doc-appli`, sous-dossier en tag, **fixe**) — **AVANT** la Source.
- **Paramètres › Sources de fichiers** : Source SMB hôte `192.168.42.200` (le **même** que dans la règle),
  dossier `Partage-Nas-Mato/[GED]/Docs-applications`, identifiant `svc-ged`, mot de passe saisi dans
  l'écran (chiffré), synchro 15 min. Le guide du Composeur Yealink v1.5.18 y est déjà déposé.
- Schéma : colonne `versions.libelle` et table `regles_classement` créées seules au démarrage.

---

## [v1.190.2] — 2026-11-16 — Rangement : « Règles seules » n'efface plus le travail de l'IA

### Corrigé
- **Plan de classement › Règles seules** remettait « sans place » tout ce qu'aucune règle ne range, y
  compris ce que l'IA avait déjà proposé : 593 propositions effacées en prod au premier clic de la
  journée. Il **garde** désormais les propositions de l'IA ; seules les règles changent quelque chose.

### Étapes applicatives
- Aucune pour la suite. Les propositions effacées le 16/11 reviennent au prochain **Calculer (règles +
  IA)**, à 22:00 (calculs déjà en attente).

---

## [v1.190.1] — 2026-11-16 — Rangement : « Règles seules » part tout de suite

### Corrigé
- **Plan de classement › Règles seules** attendait la plage horaire des tâches de fond (22:00–06:00 en
  prod) alors qu'il n'interroge jamais l'IA : un clic en journée ne donnait rien avant le soir. Il part
  désormais **à toute heure**, même pendant une pause IA. **Calculer (règles + IA)**, lui, reste un lot
  GPU : il attend toujours la plage, pour ne pas occuper la carte en journée.

### Étapes applicatives
- Aucune. Les calculs « règles + IA » déjà en attente passeront à 22:00 comme prévu ; ils ne gênent pas.

---

## [v1.190.0] — 2026-11-16 — Rangement : renommer un dossier de série au nom de téléchargement

### Ajouté
- **Règle des séries** : un dossier de série nommé comme un téléchargement
  (`Series/Quantum.Leap.1989.iNTEGRALE.MULTi.1080p.WEB.H265-TyHD`) reçoit désormais une **proposition de
  renommage sur place** vers un nom propre (`Quantum Leap 1989`). Le titre s'arrête au premier mot
  « technique » : langue (MULTi, VOSTFR…), définition (1080p…), source (WEB, BluRay…), codec (H265…),
  INTEGRALE, COMPLETE…
- **Les saisons attendent le renommage.** Tant qu'il n'est pas refusé, les packs du dossier
  (`Code.Quantum.S02…`) ne sont plus proposés vers l'ancien nom. Au calcul qui suit le rangement, ils
  le sont sous le nouveau (`Series/Quantum Leap 1989/S02`). Refuser le renommage (« Laisser où il est »)
  rend l'ancien comportement : saisons rangées sous le nom actuel.

### Refus assumés
- **Jamais de fusion** : si le nom propre existe déjà à côté (`Quantum Leap 1989` présent), rien n'est
  proposé. Deux dossiers d'une même série restent un cas à trancher à la main.
- Le nouveau nom suit la convention des séries déjà rangées (`Titre Année`, sans parenthèses) ; le titre
  est pris dans le **nom du dossier**, pas dans celui des packs (`Code.Quantum` reste le nom des packs).
- Un nom sans mot technique (`Dark`, `22.11.63`, `STRANGER THINGS`) n'est jamais touché.

### Étapes applicatives
- **Rangement › Plan de classement › Calculer** pour faire apparaître les propositions ; les anciennes
  propositions vers `Quantum.Leap…/S02`, `S03`, `S04` disparaissent. Valider le renommage, **Ranger ce qui
  est validé**, puis recalculer après le scan qui suit : les saisons arrivent sous le nouveau nom.

---

## [v1.189.1] — 2026-11-16 — Rangement : « Noms de fichiers » mémorisé au scan

### Modifié
- La carte **« Noms de fichiers »** ne recalcule plus tout à chaque affichage : le résultat est **gardé en
  base** (table `inv_nommage`), par emplacement et par dossier ouvert. Sur Home-TOM (214 000 fichiers), on
  passe d'environ 13 s à un affichage immédiat.
- **La racine est calculée d'avance à la fin de chaque scan réussi**. Un sous-dossier est calculé à sa
  première ouverture, puis relu.
- Le résultat est recalculé dès que **l'inventaire** (nouveau scan), **les règles de nommage** (Paramètres)
  ou **les rubriques de séries du plan** changent : il n'affiche jamais un chiffre périmé. Pendant un
  scan, rien n'est mémorisé.

### Étapes applicatives
- Aucune : la table se crée seule au démarrage. Home-TOM sera prêt d'avance après son **prochain scan**.
  D'ici là, la première ouverture prend encore ~13 s, les suivantes sont immédiates.

---

## [v1.189.0] — 2026-11-16 — Rangement : règles de nommage et fichiers mal nommés

### Ajouté
- **Rangement › Carte › « Noms de fichiers »** : combien de fichiers sont mal nommés dans l'emplacement (ou le
  dossier ouvert), par catégorie, puis **pourquoi**, avec des exemples dépliables. Lecture seule : rien
  n'est renommé d'ici.
- **Paramètres › Rangement — règles de nommage** : une règle par **catégorie de contenu**, chacune
  allumée ou éteinte, avec son format. C'est ce qu'est le fichier qui fait un bon nom ; l'extension ne sert
  qu'à reconnaître la catégorie. Les formats sont ceux de Plex :
  - **Épisodes** : `Série - S01E01 - Titre` (titre facultatif) ;
  - **Films** : `Titre (Année)` ou `Titre` ;
  - **Musique** : `01 - Titre` ou `Artiste - Titre` ;
  - **Photos** : `AAAA-MM-JJ …`, **éteinte par défaut** (un téléphone nomme `IMG_1234.jpg`) ;
  - **Défauts communs** :
    - pour tous les fichiers : marque de copie (« (1) », « - Copie »), espaces en trop, nom de plus de
      150 caractères ;
    - pour les vidéos et la musique : points ou « _ » à la place des espaces, étiquettes techniques
      (1080p, x264, MULTi…).
- Ne sont pas examinés : les jaquettes et sous-titres rangés avec un film ou une série, les bonus
  (`Extras`, `Featurettes`…), les vignettes du NAS (`@eaDir`) et les fichiers système.

### Étapes applicatives
- Aucune : les règles par défaut s'appliquent d'emblée. On peut les ajuster dans Paramètres › Rangement —
  règles de nommage.

---

## [v1.188.1] — 2026-11-16 — Plan de classement : l'onglet retrouve les emplacements SMB

### Corrigé
- **Rangement › Plan de classement affichait « Aucun emplacement du NAS n'est inventorié »** : l'onglet ne
  gardait que les emplacements montés, et depuis la bascule SMB (v1.184.1) ils sont tous lus par SMB.
- Pour un emplacement SMB, le plan suivi est celui de son **partage** (« media », « homes ») et non la fin de sa
  racine : « NAS 2 » (`media/nas-media`) suit bien le plan de « media », comme le calcule le serveur.

---

## [v1.188.0] — 2026-11-16 — Rangement : valider les renommages d'épisodes par série

### Ajouté
- **Plan de classement › Proposées** : un bloc « Renommages d'épisodes à décider » liste chaque série avec son
  nombre de fichiers. Un clic valide une série, et « Tout valider » (avec confirmation) les valide toutes. Les
  renommages n'ont pas de règle : il fallait jusqu'ici un clic « Valider » par fichier (675 en prod).
  Rien n'est renommé avant « Ranger ce lot », et le lot s'annule d'un clic.

### Corrigé
- « Plutôt vers… » ne s'affiche plus sur une proposition de renommage, où il n'avait pas de sens.

---

## [v1.187.2] — 2026-11-15 — Plex : « Épisode #1.1 » n'est pas un titre

### Corrigé
- Le titre bouche-trou que Plex donne quand il n'en connaît pas, sous la forme **« Épisode #1.1 »**, était pris
  pour un vrai titre (Adolescence, Happy Valley). L'épisode reçoit désormais un nom propre sans titre.

---

## [v1.187.1] — 2026-11-15 — Plex : un jeton collé avec un espace est accepté

### Corrigé
- **Un jeton Plex collé avec un espace ou un retour à la ligne** faisait échouer le test et le calcul des titres
  (« injoignable : LocalProtocolError » : l'en-tête était refusé avant même de partir). Le jeton est désormais
  nettoyé à l'usage ; rien à ressaisir.

---

## [v1.187.0] — 2026-11-15 — Rangement : le titre des épisodes, d'après Plex

### Ajouté
- **Renommer les épisodes rangés en `Série - S01E01 - Titre.ext`** (demande de Thomas). Les titres viennent de
  **son Plex**, sur le réseau local : rien ne sort sur Internet, et Matothèque ne fait que lire Plex.
  - Bouton **« Titres des épisodes (Plex) »** dans *Rangement › Plan de classement* : il crée des
    **propositions** de renommage, à valider puis ranger par lot — annulable d'un clic, comme un déplacement.
  - Les sous-titres et la fiche `.nfo` du même nom suivent la vidéo (`….fr.srt`).
  - Sans titre connu de Plex, un nom propre quand même (`Westworld - S01E02.mkv`) ; un titre déjà écrit dans
    le nom (`The Gentlemen S01E01 - …`) est gardé. Un nom déjà pris n'est jamais écrasé ni suffixé.
  - Seules les saisons déjà rangées (`Titre/S01`) sont concernées.
- **Paramètres › Plex** : URL du serveur et jeton `X-Plex-Token` (chiffré en base, jamais réaffiché), avec
  un bouton **Tester** qui interroge Plex depuis le serveur.

### Étapes applicatives
- Saisir l'URL de Plex et le jeton dans *Paramètres › Plex*, **Tester**, puis lancer « Titres des épisodes
  (Plex) » dans le plan de la Médiathèque.

---

## [v1.186.0] — 2026-11-15 — Rangement : retirer les dossiers vidés par un lot

### Ajouté
- **Retirer les dossiers qu'un lot a vidés** (demande de Thomas) : les packs de séries (`Westworld.S01/`)
  et les anciens « Saison 1 », restés vides après le rangement.
  - Case **« Retirer ensuite les dossiers vidés »** au moment de ranger (cochée par défaut), et bouton
    **« Retirer les dossiers vidés »** sur un lot déjà rangé.
  - Seuls les dossiers dont le lot a sorti le contenu sont candidats ; un dossier où il reste **quoi que ce
    soit** est gardé, intact. L'index de vignettes du Synology (`@eaDir`) ne compte pas : il part avec le dossier.
  - **Réversible** : annuler le lot recrée chaque dossier d'origine et y remet les fichiers.

---

## [v1.185.0] — 2026-11-15 — Rangement : la règle de nommage des séries

### Ajouté
- **La rubrique `Series` de la Médiathèque se range en `Series/<Titre>/S01/<épisodes>`** (demande de Thomas).
  - Un **pack** téléchargé (`Adolescence.S01.FRENCH…/`) est **vidé** dans sa saison : les épisodes gardent
    LEUR nom (Plex lit `S01E01`), le dossier du pack reste derrière, vide.
  - Un **épisode égaré** (ex. dans `Films/`) rejoint sa série et sa saison.
  - Le titre est tiré du nom (`Young.Sherlock.2026.S01…` → « Young Sherlock 2026 ») et **rattaché au dossier
    de série qui existe déjà** (`Stranger.Things.S04…` → `STRANGER THINGS/S04`). Un point entre deux chiffres
    est gardé : `22.11.63` reste `22.11.63`.
  - Une saison mal nommée (`Dark/Saison 2`) est vidée dans `Dark/S02` ; un `S01` déjà là est « en place ».
  - Ce qui est ambigu n'est **pas touché** : `22.11.63/1…8`, « Livre 1 », les intégrales sans saison.
  - Dans l'écran du plan, une proposition qui vide un pack est marquée « (son contenu) ».

### Corrigé
- **Un élément déjà présent à l'identique à la destination n'est plus rangé en « nom_(2) »** : c'est un
  doublon, il reste où il est (la page Doublons s'en charge). Cas d'Outlander du 15/11/2026.

### Étapes applicatives
- Recharger le modèle du plan de la Médiathèque (il ajoute la règle à la rubrique `Series`) puis recalculer
  les propositions — fait dans la foulée de la livraison.

---

## [v1.184.1] — 2026-11-15 — Rangement : un dossier « @… » de l'utilisateur n'est plus sauté par SMB

### Corrigé
- **Un dossier dont le nom commence par « @ », à la racine d'un emplacement SMB posé sur un SOUS-dossier**
  (ex. `homes/Tom/@@@-trier URGENT`), était sauté par le scan et les copies, comme un dossier système
  Synology. Relevé au premier scan de contrôle de la bascule de « Home-TOM » : 1 323 éléments (528 Go)
  comptés « disparus ». La règle ne vaut plus qu'à la racine d'un PARTAGE, là où le montage la voyait.
  Les éléments marqués disparus revivent, avec leur historique, au scan suivant.

### Étapes applicatives
- Relancer le scan de « Home-TOM » (fait dans la foulée de la livraison).

---

## [v1.184.0] — 2026-11-15 — Rangement : basculer les emplacements montés vers SMB

### Ajouté
- **`python -m outils.rangement_smb`** (dans le worker, sur le LXC — aucune route d'API) : rebranche un
  emplacement « disque monté » sur une Source NAS **sans le redéclarer**. Il garde son identifiant, donc ses
  entrées, ses empreintes, ses instantanés et l'historique de ses scans. À blanc par défaut (le dossier est
  vérifié par SMB), `--appliquer` pour écrire, `--scanner` pour le scan de contrôle (qui ne doit rien ajouter
  ni retirer), `--prefixe` pour recentrer un emplacement déclaré un cran trop haut, `--liste` pour voir l'état.

### Corrigé
- Tests : le banc PostgreSQL du contrat de l'inventaire échouait depuis l'étape 3 (table `sources` absente
  du schéma jetable) ; il était ignoré sans base de test, donc invisible.

### Étapes applicatives
- La bascule de la prod elle-même (trois emplacements, puis retrait des montages du PVE et du compose) :
  geste d'administration, décrit dans [docs/plan-rangement-sources-smb.md](docs/plan-rangement-sources-smb.md), étape 8.

---

## [v1.183.0] — 2026-11-15 — Rangement : déclarer un dossier du NAS sans rien taper

### Ajouté
- **Rangement › Carte › Déclarer › « Source NAS »** : on choisit le partage, puis le dossier, dans le même
  navigateur que *Sources*, et « Déclarer ce dossier ». Trois clics, aucun chemin à saisir, aucun montage à
  ajouter au serveur. Le libellé est facultatif (le nom du dossier choisi). « Disque monté » reste possible.
- S'il n'y a aucune Source réservée au Rangement, l'écran dit quoi cocher dans *Paramètres › Sources*.

### Corrigé
- **« Actualiser » relit aussi le contenu de l'emplacement** : après un premier scan, la Carte restait
  affichée « Dossier vide » jusqu'au rechargement de la page.

### Étapes applicatives
- Cocher **« Réservée au Rangement »** sur la source `svc-rangement` (*Paramètres › Sources NAS/SMB*) : sans
  elle, l'écran n'a aucune source à proposer.
- Pour ranger (et pas seulement inventorier) : droit d'**écriture** DSM pour `svc-rangement`.

---

## [v1.182.0] — 2026-11-14 — Rangement : ranger et annuler par SMB

### Ajouté
- **Un lot de rangement s'applique à un emplacement SMB**, et s'annule, avec le compte de sa Source
  « Rangement » et une seule connexion pour tout le lot. Mêmes règles que sur le montage : déplacer dans
  le même partage, jamais supprimer, nom suffixé `_(2)` si la place est prise (sans tenir compte des
  majuscules, comme le NAS), une ligne de journal par déplacement.

### Prudence
- **Compte sans droit d'écrire** : le lot s'arrête au premier refus, avec le message « le compte de la
  Source n'a pas le droit d'écrire » — rien d'autre ne bouge.
- **NAS coupé pendant un lot** : un déplacement n'est jamais rejoué. On vérifie s'il a abouti ; si le NAS
  ne répond plus, le lot s'arrête et le message dit quel élément est à vérifier.
- Une destination hors de l'emplacement (autre partage, autre dossier) est refusée.

### Étape applicative
- Pour ranger réellement sur le NAS : donner à `svc-rangement` le droit d'**écriture** dans DSM, sur les
  dossiers à ranger (et cocher « Réservée au Rangement » sur sa source, déjà demandé).

### Limites connues
- Après une annulation, les dossiers créés par le lot restent, vides (rien n'est jamais supprimé).

---

## [v1.181.0] — 2026-11-14 — Rangement : les copies sur disque lisent le NAS par SMB

### Ajouté
- **Les copies sur disque comptent les emplacements SMB** : la passe de nuit (ou « Chercher les copies »)
  lit leurs fichiers par le réseau, avec le compte de leur Source, sur une seule connexion. Un fichier du
  NAS et sa copie sur un disque ou sur un PC se retrouvent dans le même groupe. Essayé sur `media` :
  mêmes empreintes que par le montage, au bit près.
- **Exclure un chemin d'un emplacement SMB** : les chemins exclus s'écrivent aussi `smb://hôte/partage/dossier`.

### Prudence (inchangée)
- Un fichier modifié depuis le scan, ou pendant la lecture, n'est pas retenu. Un fichier refusé par le NAS
  est compté comme illisible ; la passe continue. NAS éteint ou coupé : ses fichiers sont sautés jusqu'à
  la passe suivante, rien n'est enregistré, et le NAS n'est pas sollicité fichier après fichier.

### Limites connues
- La lecture par SMB est environ deux fois plus lente que par le montage (≈ 27 Mo/s) : la limite de
  200 Go par nuit prend ≈ 2 h.
- Un chemin exclu écrit `/mnt/…` ne protège pas un emplacement SMB (et inversement).

---

## [v1.180.0] — 2026-11-14 — Rangement : scanner le NAS par SMB

### Ajouté
- **Un emplacement SMB du Rangement se scanne** (bouton « Scanner » de la Carte, et tournée de nuit),
  avec le compte de sa Source « Rangement », sans montage dans le serveur. Essayé sur `homes/Tom` :
  même inventaire que par le montage (272 375 fichiers, 17 337 dossiers, 452 Go), en 8 minutes environ.
- **Un dossier refusé par le NAS n'arrête plus le scan** : il est compté (« 1 élément illisible »),
  sauté, et rien de ce qu'il contenait n'est marqué disparu. Le reste du partage est inventorié.

### Prudence (inchangée)
- **NAS éteint ou réseau coupé pendant un scan** : le scan échoue, rien n'est marqué disparu.

### Limites connues
- Les **copies sur disque** (empreintes) ne lisent pas encore les emplacements SMB, et **ranger** par SMB
  n'existe pas encore : prochaines étapes. La **déclaration à l'écran** aussi (pour l'instant par l'API).
- Quelques noms de fichiers contenant des caractères interdits sous Windows (`?`, retour à la ligne)
  s'écrivent par SMB sous la forme que leur donne le Synology : c'est elle qui servira à les déplacer.

---

## [v1.179.0] — 2026-11-14 — Rangement : une Source NAS à lui

### Ajouté
- **Paramètres › Sources NAS/SMB : case « Réservée au Rangement »**. Une source ainsi marquée (le
  compte `svc-rangement`, qui a le droit d'écrire) porte un badge « Rangement » et ne sert JAMAIS à
  la GED : ni pour ouvrir, prévisualiser ou mettre à la corbeille un document, ni pour indexer,
  synchroniser ou réindexer (les boutons disparaissent ; l'API refuse).
- **Emplacement SMB pour le Rangement** (API seulement pour l'instant) : un dossier du NAS déclaré à
  partir d'une Source « Rangement », d'un partage et d'un dossier, vérifié par SMB à la déclaration —
  sans montage dans le serveur. Il apparaît sur la Carte en « NAS (SMB) » ; **son scan arrive dans une
  prochaine version** (l'écran de déclaration aussi).
- Côté technique : une connexion SMB qui dure toute une tâche (au lieu d'une par appel), et un seul
  analyseur des chemins `smb://` à la place de trois copies (comportement inchangé, figé par des tests).

### Corrigé
- **La GED pouvait encore choisir la mauvaise source d'un NAS à un endroit** (le calcul du périmètre
  d'un dossier, oublié par la v1.178.2) : elle ne choisit plus que parmi les sources de la GED, la plus
  ancienne d'abord.

### Refusé, volontairement
- **Supprimer une Source utilisée par un emplacement du Rangement**, ou la **repasser à la GED** : refusé
  tant que l'emplacement existe.
- **Passer au Rangement la seule source GED d'un NAS dont des documents sont indexés** : refusé (la GED
  ne pourrait plus les lire).

### Étape applicative
- **Paramètres › Sources NAS/SMB › NAS-MATO (svc-rangement) › Modifier** : cocher **« Réservée au
  Rangement »**, puis Enregistrer. D'ici là, rien ne casse : la GED continue de prendre la source la
  plus ancienne (celle de Tom).

---

## [v1.178.2] — 2026-11-14 — Deux sources sur le même NAS

### Corrigé
- **Une deuxième source SMB sur le même NAS** (celle du Rangement, compte `svc-rangement`) pouvait
  être prise par la GED pour ouvrir, prévisualiser ou mettre à la corbeille un document : la GED
  lisait alors avec le mauvais compte, et les documents du partage `home` devenaient introuvables.
  La GED utilise désormais toujours la source la plus ancienne du NAS, celle qui a indexé les documents.

---

## [v1.178.1] — 2026-11-14 — Rangement : déclarer un dossier sous la bonne racine

### Corrigé
- **Rangement › Carte › Déclarer** proposait `/mnt/media/`, l'ancien montage en lecture seule : la
  déclaration était refusée (« pas sous la racine autorisée »). Le champ propose maintenant la racine
  réglée (`/mnt/rangement/`), et l'aide dit ce qui se passe vraiment : l'inventaire ne fait que lire,
  seul un lot validé déplace des fichiers. Même correction pour l'import WizTree (*Postes*).

---

## [v1.178.0] — 2026-11-14 — Rangement : la cloche

Étape 11 du plan rangement + mails.

### Ajouté
- **La cloche 🔔 signale ce qui se passe dans le Rangement** (réservé aux administrateurs) :
  - **éléments hors du plan de classement** : après un scan, ce qui vient d'arriver reçoit une
    proposition, et ce qui n'est pas à sa place est signalé **le jour même**, une seule fois, avec
    l'endroit où il irait ;
  - **place disque** : un volume du NAS occupé au-delà de 80 % ;
  - **croissance anormale** : un dossier qui a grossi d'au moins 50 % et 5 Gio entre deux scans ;
  - **nouvelles copies sur disque** après une recherche de copies ;
  - **fin des tâches** : un lot rangé ou annulé, un import, une recherche de copies — et tout échec.
- **Bouton « Ouvrir »** dans une notification : il mène directement à la page où agir
  (ex. *Rangement › Plan de classement*).
- **Paramètres › Notifications › « Mes alertes »** : choisir ses alertes, ses seuils et des
  **heures de silence** (les alertes attendent la fin du silence pour apparaître). Ces réglages
  ne concernent que la personne qui les fait.

### Modifié
- **Chacun ne voit que ses notifications** : une alerte réservée aux administrateurs n'apparaît
  plus à un utilisateur. Une même alerte non lue est **mise à jour** au lieu de s'empiler.
- Le calcul automatique du plan, après un scan, ne porte que sur les **nouveaux** éléments : l'IA
  n'est pas réinterrogée sur ce qu'elle a déjà proposé.

### Corrigé
- Au premier démarrage d'une version qui ajoute une table, l'un des deux processus de l'API
  pouvait tomber (puis repartir) : la création des tables se fait désormais l'un après l'autre.

### À savoir
- Aucune action requise : toutes les alertes sont actives par défaut. Un élément déjà dans une
  rubrique du plan, pour lequel le plan n'a pas d'avis, n'est pas signalé.

---

## [v1.177.1] — 2026-11-13 — L'écran Réorganiser est retiré

### Retiré
- **Le menu « Réorganiser »** : décider où va quoi et ranger se fait désormais dans un seul endroit,
  *Rangement › Plan de classement*. L'ancienne adresse `/reorganiser` y renvoie.

### À savoir
- Le plan virtuel des documents de la GED que préparait *Réorganiser* est gardé en base. Il sera
  repris dans le plan de classement quand les partages des documents (`homes`, `fam-documents`…)
  seront inventoriés.

---

## [v1.177.0] — 2026-11-13 — Rangement : ranger par lots, avec annulation

Étape 10 du plan rangement + mails.

### Ajouté
- **Rangement › Plan de classement › « Ranger ce qui est validé »** : les propositions que tu as
  validées se rangent pour de vrai, **par lots**.
  - **Aperçu obligatoire** : *d'où → où*, avec les noms suffixés quand la place est prise.
  - **Rien n'est jamais supprimé** : un fichier est déplacé dans le même partage, jamais d'un NAS
    à l'autre. Un nom déjà pris devient `nom_(2)`.
  - **« Annuler ce lot »** remet chaque fichier à sa place. Le journal garde tout.

### Retiré
- *Réorganiser* ne déplace plus rien (« Appliquer au NAS » et « Annuler la dernière » disparaissent) :
  un seul endroit range les fichiers, le Rangement. Son plan virtuel et sa simulation restent.

### À savoir
- **Le NAS est encore en lecture seule pour Matothèque** : en prod, un lot est **refusé** avec ce
  message, et rien ne bouge. Ouvrir l'écriture est un geste séparé, quand tu le décideras.
- Après un rangement ou une annulation, l'emplacement est rescanné tout seul.
- Vérifié en bac à sable : 1 000 fichiers rangés puis annulés en un clic, et les 1 000 lignes du
  journal gardées.

### À faire après déploiement
- Rien d'obligatoire. Pour ranger réellement : ouvrir l'écriture du NAS au worker (à décider),
  puis préparer un premier petit lot.

---

## [v1.176.0] — 2026-11-13 — Rangement : le plan de classement

Étape 9 du plan rangement + mails. Conception validée : `docs/conception-plan-classement.md`.

### Ajouté
- **Rangement › Plan de classement** : pour chaque grand dossier de la médiathèque, *où il devrait
  aller*. **Rien n'est déplacé** : on décide ici, on rangera plus tard, par lots et avec annulation.
  - **Les règles passent d'abord** : un épisode (`S01E02`) va dans Series, un livre électronique
    dans Ebook, un logiciel dans `00-A-TRIER`. Tu ajoutes, désactives ou supprimes les tiennes.
  - **L'IA locale propose le reste**, toujours parmi les dossiers du plan, avec sa raison et son
    degré de confiance. Elle ne voit que des noms et des tailles, jamais le contenu des fichiers.
  - Chaque proposition se **valide**, se **corrige** (« Plutôt vers… ») ou se **refuse** (« Laisser
    où il est »). Une décision tient tant que le dossier ne change pas.
  - **L'arbre du plan** : les dossiers de la médiathèque sont **verrouillés**, car Plex les lit par
    leur nom ; tu peux y ajouter des sous-dossiers.
- **Carte** : sous chaque élément à ranger, « irait dans … » (ou « bien placé »).
- *Réorganiser* annonce qu'il sera remplacé par le plan de classement.

### À savoir
- **Essai avec la vraie IA** : sur 13 dossiers de test, 12 réponses sensées. La dernière se corrige
  d'un clic, c'est à ça que sert la validation.
- Si l'IA ne répond pas pendant un calcul, le calcul continue avec les règles seules, et le dit.
- Pour l'instant, seule la médiathèque a un plan. `homes/Tom` attend le compte NAS `svc-rangement`.
  Les règles par catégorie de la GED et par étiquettes de musique viendront avec leurs partages.

### À faire après déploiement
- *Rangement › Plan de classement* : **« Charger le modèle de départ »** (une fois), puis
  **« Calculer (règles + IA) »**. La tâche se suit dans *Tâches*.

---

## [v1.175.3] — 2026-11-13 — Un seul assembleur de documents pour l'IA (étape A2, 2e partie)

Étape A2 du plan `docs/plan-prompts-et-rag-apprenant.md`, terminée.

### Modifié
- **Une seule façon de mettre des documents dans un prompt** (`backend/utils/contexte_ia.py`),
  au lieu de quatre boucles écrites séparément : rapport libre et regroupements, remplissage de
  modèle DOCX, comparatif, grille d'analyse.
- Suppression d'un ancien générateur de rapports qui n'était plus utilisé.

### À savoir
- **Rien ne change pour l'utilisateur** : ce que reçoivent les modèles est identique à l'octet
  près, vérifié sur 37 cas (documents vides, longs, datés ; budgets de 0 à 80 000 caractères).
- Aucune étape applicative.

---

## [v1.175.2] — 2026-11-13 — Un seul lecteur des réponses JSON de l'IA (étape A2, 1re partie)

Étape A2 du plan `docs/plan-prompts-et-rag-apprenant.md`.

### Modifié
- **Une seule façon de lire le JSON renvoyé par un modèle** (`backend/utils/json_ia.py`), au lieu
  de six : enrichissement, présentation, remplissage de modèle DOCX, mode « Question »,
  assistant « pièces à réunir », grille apprise — plus la musique et la réorganisation, qui
  réutilisaient celle de l'enrichissement.
- Une réponse entourée de texte, placée dans un bloc ```json ou dans une liste est désormais lue
  partout de la même façon ; certaines fonctions la refusaient jusqu'ici.

### À savoir
- Rien d'autre ne change : chaque fonction garde son comportement quand l'IA ne rend rien de
  lisible (erreur affichée, valeur vide ou nouvel essai, comme avant).
- Aucune étape applicative.

---

## [v1.175.1] — 2026-11-13 — Prompts : un registre unique (étape A1)

Étape A1 du plan `docs/plan-prompts-et-rag-apprenant.md`.

### Modifié
- **Les prompts système sont rassemblés dans un registre** (`backend/services/prompts.py`) :
  chacun a une clé, un usage déclaré à l'AIGUILLEUR, un format de réponse et son texte
  d'origine. Six y sont déjà : enrichissement, vision, compréhension et extraction du mode
  « Question », consignes du chat avec la GED.
- **Le mode « Question » se déclare désormais `chat` à l'AIGUILLEUR** (avant : `autre`).

### À savoir
- **Rien ne change pour l'utilisateur** : les textes envoyés aux modèles sont identiques à
  l'octet près, vérifié par test et par comparaison avec la version précédente.
- Un usage « de fond » (enrichissement, embeddings, vision) reste refusé à un modèle GECO : un
  prompt interactif ne le porte jamais.
- Aucune étape applicative.

---

## [v1.175.0] — 2026-11-13 — Rangement : la page Carte et Postes

Étape 7 du plan rangement + mails.

### Ajouté
- **Menu « Rangement »** (administrateur), avec deux onglets.
- **Carte** : où est la place.
  - Chaque emplacement (médiathèque, NAS 2, PC) avec sa taille et sa part du total.
  - Navigation dossier par dossier : taille, part (barre et pourcentage écrit), nombre de
    fichiers, et évolution depuis le scan précédent.
  - Familles de types (vidéos, photos, documents…), plus gros fichiers, et ce qui a grossi.
  - Boutons pour déclarer un emplacement, le scanner tout de suite ou le désactiver.
- **Postes** : les PC qui envoient leur inventaire.
  - Ajouter un poste : son **jeton s'affiche une seule fois**, avec un bouton Copier qui marche
    aussi par l'adresse du réseau local, et la commande d'installation de l'agent.
  - Confier un dossier du PC, donner un nouveau jeton, désactiver le poste.
  - **Importer un export WizTree** déposé sur le NAS, pour un PC sans agent.

### À savoir
- Rien n'est lu sur le disque à l'affichage : tout vient du dernier scan.
- Les fichiers en plusieurs exemplaires restent dans *Doublons › Copies sur disque* : la page
  Rangement y renvoie.
- Rien n'est déplacé depuis cette page. Ranger viendra avec le plan de classement (étapes 8 à 10).

### À faire après déploiement
- Rien : la médiathèque et NAS 2 sont déjà déclarés et apparaissent tout de suite.

---

## [v1.174.0] — 2026-11-13 — Rangement : une seule logique de doublons

Étape 6 du plan rangement + mails.

### Changé
- **Doublons › « Copies sur disque »** (ex-« Scan disque ») : l'onglet montre les fichiers au contenu
  identique sur **tous les emplacements de l'inventaire** (médiathèque, autre NAS, PC équipés de
  l'agent), avec l'emplacement de chaque copie et celle qu'il vaut mieux garder. Il ne parcourt plus
  le disque à l'ouverture : la page s'affiche aussitôt. L'ancien scan regardait le dossier des
  documents du serveur, vide en prod : il est retiré.
- **« Fichiers indexés »** s'appelle désormais **« Fiches en double »**. Rien d'autre ne change dans
  cet onglet.

### Ajouté
- **La recherche des copies se fait chaque nuit**, après la tournée des scans. Elle lit le moins
  possible : d'abord la taille, puis le début et la fin des fichiers de même taille, et le fichier
  entier seulement si le début et la fin coïncident. Elle relit au plus 200 Go par nuit (réglage
  `inventaire_copies_limite_nuit_go`) et reprend le lendemain là où elle s'était arrêtée.
- **« Chercher maintenant »** lance une recherche sans attendre la nuit, dans la même limite.

### Corrigé
- Un emplacement déclaré **à l'intérieur** d'un autre (cas de `nas-media`) faisait passer ses fichiers
  pour leurs propres copies, jusqu'au rescan du dossier parent. Le scan du parent est désormais relancé
  dès la déclaration.

### À savoir
- **Rien n'est déplacé** depuis cet onglet : le NAS reste lu sans jamais être modifié. Ranger les
  copies viendra avec l'étape 10 du plan.
- La première recherche sur la médiathèque peut prendre plusieurs nuits : 200 Go au plus par nuit,
  et seuls les fichiers de même taille sont relus.

### À faire après déploiement
- Rien d'obligatoire : la recherche démarre seule la nuit suivante. « Chercher maintenant » la lance
  tout de suite.

---

## [v1.173.0] — 2026-11-13 — Rangement : l'agent de poste

Étape 5 du plan rangement + mails. Mode d'emploi : `docs/agent-de-poste.md`.

### Ajouté
- **Agent de poste** : un PC Windows envoie lui-même l'inventaire des dossiers qu'on lui confie,
  ainsi que les empreintes de ses fichiers, pour retrouver plus tard les copies entre le PC et le
  NAS. L'agent ne déplace, ne renomme et ne supprime rien. Son code est rapatrié dans `agent/`
  (version 0.2.0).
- **Postes** (`/api/inventaire/postes`, administrateur) :
  - créer un poste, ce qui émet son **jeton**, montré une seule fois ;
  - lui confier un dossier (`C:\…`) ;
  - lui donner un nouveau jeton, ce qui révoque l'ancien ;
  - le désactiver.
- **`/api/agent/*`** : configuration, envoi de l'inventaire par lots, empreintes.

### À savoir
- **Le jeton d'un poste** (`mato_…`, portée « agent ») n'ouvre que `/api/agent`. Aucune session
  n'y entre, même celle d'un administrateur, et un jeton d'automate ordinaire non plus. Il vaut
  2 ans. Seul un administrateur connecté peut en émettre un.
- **Ce qu'envoie un poste est revérifié** : noms, types, tailles, dates. Un lot de plus de 10 Mo
  ou une « bombe » compressée est refusé sans être chargé. Un poste ne voit que ses propres
  dossiers.
- L'inventaire d'un poste suit les mêmes règles que celui du NAS : rien n'est noté « disparu »
  sur un doute.
- **L'ancien agent de l'appli « rangement » (0.1.x, jetons `rga_`) ne fonctionne pas avec
  Matothèque.** Il faut installer la version 0.2.0 avec un jeton créé ici.

### À faire après déploiement
- Pour équiper un PC : créer le poste, construire l'agent (`.\agent\construire.ps1`), l'installer
  avec `-Serveur http://192.168.42.83:3003`, puis lui confier un dossier (voir la doc).

---

## [v1.172.1] — 2026-11-13 — Rangement : un autre NAS monté dans la médiathèque est inventorié à part

### Corrigé
- **`nas-media` est un autre NAS**, monté par le Synology dans la médiathèque. S'il était éteint
  au moment d'un scan, son dossier aurait paru vide, et ses fichiers auraient été notés
  « disparus ». Un emplacement peut désormais être déclaré **à l'intérieur d'un autre**. Le scan
  du parent le saute, donc rien n'est compté deux fois. Le sien échoue proprement si l'autre NAS
  est absent : rien n'est noté disparu.

### À savoir
- Les fichiers `.DS_Store` (traces du Finder d'un Mac, pas une sauvegarde) sont exclus de
  l'inventaire (réglage `inventaire_exclusions`).

### À faire après déploiement
- Déclarer `/mnt/media/nas-media` comme emplacement « NAS 2 », puis rescanner les deux.

---

## [v1.172.0] — 2026-11-13 — Rangement : l'inventaire du NAS

Étape 4 du plan rangement + mails (`docs/plan-integration-rangement-mails.md`).

### Ajouté
- **Inventaire du NAS** : Matothèque parcourt la médiathèque (`/mnt/media`) en ne lisant que les
  noms, les tailles et les dates, jamais le contenu des fichiers. Elle garde l'historique de ce qui
  est apparu, a changé ou a disparu, la taille de chaque dossier et son évolution d'un scan à
  l'autre. Un rescan sans changement n'écrit rien.
- **Tournée de nuit** : chaque emplacement est rescanné entre 1 h et 6 h, au plus une fois toutes
  les 20 h. La fenêtre, le délai et les exclusions se règlent par `PUT /api/inventaire/reglages`.
- **Import WizTree** : l'export CSV d'un PC sans agent, déposé sur le NAS, devient un inventaire
  comme les autres.
- **`/api/inventaire`**, réservé à l'administrateur : état, réglages, emplacements, scan, carte
  d'un dossier, import. Les écrans viendront à l'étape 7.

### À savoir
- **Lecture seule.** Le NAS n'est monté que dans le worker, et en lecture : rien ne peut y être
  modifié. L'écriture viendra avec les déplacements (étape 10), et ce sera un geste séparé.
- **Rien n'est marqué « disparu » sur un doute** : dossier illisible, partage démonté, nom mal
  encodé. Les dossiers système (`@eaDir`, `#recycle`, `#snapshot`, `@…` à la racine) et la
  quarantaine des doublons ne sont jamais parcourus.
- Un scan a sa propre file dans le worker, avec une seule place. Il ne retarde pas la synchro ni
  l'indexation, et la pause IA ne l'arrête pas. « Annuler » sur la tâche l'arrête entre deux
  dossiers.
- Un import WizTree refusé (fichier absent, ligne abîmée) est signalé dans le résultat de la
  tâche. Dans ce cas, l'inventaire n'est pas modifié.

### À faire après déploiement
- Déclarer au moins un emplacement, sinon rien n'est inventorié :
  `POST /api/inventaire/emplacements` `{"libelle": "Médiathèque", "racine": "/mnt/media"}`, puis
  lancer un premier scan avec `POST /api/inventaire/emplacements/1/scan`.

---

## [v1.171.0] — 2026-11-13 — L'adresse des modèles GECO s'enregistre seule, et se teste

### Corrigé
- **Paramètres › Services & modèles IA : l'adresse « Modèles GECO » ne tenait pas.** Le 13/11,
  deux enregistrements réussis sont partis sans elle et le champ est revenu vide, sans message.
  Elle ne dépend plus du bouton « Enregistrer » du bas de page : elle est enregistrée dès que tu
  quittes le champ, que tu appuies sur Entrée, ou qu'un test réussit. Un message le confirme.

### Ajouté
- **Bouton « Tester »** à côté de l'adresse des modèles GECO. Il lit la liste à l'adresse saisie
  et annonce combien de modèles elle contient, dont combien servent à écrire du texte. En cas
  d'échec, il dit pourquoi (« pas de réponse en 3 s », « la passerelle a répondu 403 »…) et le
  motif reste affiché à côté du champ.

### À savoir
- La cause exacte de la perte du 13/11 n'est pas établie : le journal montre seulement que
  l'adresse n'était pas dans l'envoi. Le champ n'emprunte plus ce chemin.
- Après un enregistrement, la liste se recharge au bout de 2 à 3 secondes, le temps que tous les
  process du serveur relisent le réglage.

### À faire après déploiement
- Saisir `http://192.168.42.105:21450/modeles/externes` dans le champ, cliquer **Tester**, puis
  choisir le « Modèle GECO utilisé ».

---

## [v1.170.0] — 2026-11-13 — Les tâches de fond peuvent être réservées à la nuit

Étape 4 du chantier « lots IA par modèle » (`docs/plan-lots-ia-par-modele.md`).

### Ajouté
- **Paramètres › Maintenance : « Tâches de fond : plage horaire »**. Deux heures (de … à …, heure
  de Paris) pendant lesquelles tournent l'enrichissement, le calcul des vecteurs et la lecture
  d'images. Une plage à cheval sur minuit fonctionne (22:00 → 06:00). Le bouton **Nuit (22 h → 6 h)**
  la pose en un clic, **Toujours** la retire.
- En dehors de la plage, les tâches de fond attendent, exactement comme avec « Pause IA » : ce que
  tu lances depuis « Créer », la discussion et la recherche restent servis tout de suite.
- **Un voyant « Tâches de fond à 22:00 »** s'affiche dans l'en-tête tant que les tâches attendent,
  et l'écran « File IA » dit pourquoi une tâche ne démarre pas.

### À savoir
- **Rien ne change tant que tu ne choisis pas de plage** : le réglage est vide par défaut (tâches
  de fond à toute heure). Le plan proposait 22 h → 6 h d'office ; ce serait arrêter l'indexation de
  jour sans que tu l'aies décidé.
- Avec une plage de nuit, un document déposé le matin est lisible et trouvable par son texte tout
  de suite, mais n'est classé par l'IA et trouvable par le sens qu'après la nuit.
- « Relancer l'IA » en journée met les tâches en file : elles partent à l'ouverture de la plage.

### À faire après déploiement
- Choisir la plage dans *Paramètres › Maintenance* (bouton « Nuit (22 h → 6 h) »), si tu la veux.

---

## [v1.169.1] — 2026-11-12 — Un document revenu sur le NAS ne passe plus pour « enrichi » sans fiche IA

### Corrigé
- **Un document qui réapparaît après avoir été marqué « absent »** (dossier démonté puis remonté,
  fichier déplacé puis remis) retrouvait le statut « enrichi » dès qu'il avait du texte, même si
  l'IA ne l'avait jamais classé. Il redevient maintenant « enrichi » seulement s'il a une fiche IA,
  sinon « extrait » : « Relancer l'IA » le reprend.

---

## [v1.169.0] — 2026-11-12 — Une IA indisponible ne déclenche plus de tempête de relances

Suite du chantier « lots IA par modèle » (étape 5 du plan `docs/plan-lots-ia-par-modele.md`).

### Modifié
- **Une tâche de fond dont l'IA ne répond pas est reportée, pas rejouée.** Quand l'enrichissement,
  la lecture d'images ou le calcul des vecteurs tombe sur un incident passager (délai dépassé,
  erreur 504 de la passerelle, « réessaie plus tard »), la tâche retourne en attente et repart
  2, 5, 15, 30 puis 60 minutes plus tard. Après cinq reports, elle échoue avec un message lisible
  (« IA indisponible après 5 reprises »). L'écran « Tâches » affiche l'heure de la reprise.
- **Plus de modèle de secours sur un incident passager** : un autre modèle n'est essayé que si le
  modèle demandé est absent d'Ollama. Avant, chaque incident faisait charger un modèle de plus sur
  une carte déjà pleine.
- **Les vecteurs d'un document viennent d'un seul modèle** : le modèle de secours des embeddings
  (768 dimensions) ne sert plus à l'indexation, la base en attend 4096.
- **« Relancer l'IA » fait repartir tout de suite** une tâche reportée, au lieu de répondre
  « déjà en cours ».
- Les tâches lancées depuis « Créer » ne sont pas concernées : un échec s'affiche tout de suite.

### Technique
- Deux colonnes ajoutées à la table des tâches (`essais`, `pas_avant`), créées seules au
  démarrage. Aucune action en base.

---

## [v1.168.0] — 2026-11-12 — Bouton « IA LOCAL / IA GECO » pour l'administrateur

**Première fonction qui peut envoyer du contenu sur Internet.** Elle est éteinte par défaut, et
rien ne change tant que l'administrateur ne l'active pas.

### Ajouté
- **Bouton « IA LOCAL / IA GECO »** dans l'en-tête, pour l'administrateur. Sur IA GECO, ses
  demandes interactives (discussion, rapport, modèle à remplir, comparatif, regroupement,
  présentation, relecture de prompt) partent chez GECO, une IA externe, via l'AIGUILLEUR.
  L'activer ouvre une confirmation qui dit ce qui partira ; un bandeau reste affiché sur toutes
  les pages jusqu'au retour sur IA locale.
- **Paramètres › Services & modèles IA** : choix du modèle GECO utilisé par « Auto ».
- **Journal** : une ligne par bascule et par envoi vers GECO (qui, quand, modèle, taille),
  jamais le texte envoyé.

### Ce qui ne sort jamais
- Les **utilisateurs** restent en 100 % local : ni bouton, ni bandeau, ni modèle GECO dans leurs
  listes, et le serveur refuse leurs demandes vers GECO. Même chose pour les automates (n8n).
- Les **traitements de fond** (indexation, enrichissement, recherche sémantique, lecture
  d'images, lots) restent sur PC-GAME.
- Bouton sur IA LOCAL : aucun envoi vers GECO, même en demandant un modèle GECO à la main.
- Un modèle local choisi à la main reste local, même bouton sur IA GECO.
- **Authentification éteinte ou suspendue** (accès de secours) : rien ne sort, y compris une tâche
  déjà en file, et le bouton ne peut pas être activé. Revenir sur IA locale reste toujours possible.

### Modifié
- **Dans le doute, le serveur refuse** : si Ollama ou la liste GECO ne répondent pas et que le
  modèle demandé ne peut pas être situé, la demande est refusée au lieu de partir quand même.
- Les réglages de modèle (défaut, par usage, vision), le modèle préféré d'un prompt et le modèle
  d'un regroupement **refusent un modèle GECO à l'écriture** : un modèle enregistré reste local.

### À faire après déploiement (administrateur)
- Saisir `http://192.168.42.105:21450/modeles/externes` dans *Paramètres › Services & modèles
  IA › Modèles GECO / AIGUILLEUR*, puis y choisir le modèle GECO.
- Le bouton exige l'authentification active (elle l'est en prod depuis le 11/11/2026).
- Guide : `README-UTILISATEUR.md`, § 7.

---

## [v1.167.0] — 2026-11-12 — Le socle de l'inventaire (module Rangement) est en base

Rien de visible à l'écran : c'est la fondation du module Rangement (étape 3 du plan
`docs/plan-integration-rangement-mails.md`).

### Ajouté
- **Huit tables `inv_*`** (emplacements, scans, entrées, instantanés, passes de recherche des
  copies, postes, envois) créées au démarrage du backend, sur PostgreSQL. Aucune action en base.
- **Dépôt de l'inventaire** (`services/rangement/`) : lecture et écriture par dossier, carte,
  copies sur disque, postes et envois. Un double en mémoire sert aux tests ; les deux passent le
  même contrat.

### Modifié
- **Le journal des déplacements dit d'où vient chaque déplacement** (`reorg_moves.origine` :
  réorganisation, scan papier, quarantaine, rangement). Le rangement d'un scan papier est
  désormais noté `scan`. L'annulation ne change pas encore : elle sera revue à l'étape 10.
- **La sauvegarde garde la structure de l'inventaire mais pas ses lignes** (`inv_entrees`,
  `inv_instantanes`, `inv_envoi_dossiers`, et plus tard le corps des mails) : elles se
  reconstruisent par un scan. Après une restauration, relancer un scan de l'inventaire.

---

## [v1.166.0] — 2026-11-12 — Les listes de modèles sont groupées par origine et triées

### Modifié
- **Partout où l'on choisit ou consulte un modèle IA, la liste est groupée par origine et triée
  par ordre alphabétique** : « GECO » (IA externe, par internet) puis « MATO » (Ollama de PC-GAME).
  Concerné : le chat, Créer, Regroupements, et dans les Paramètres le modèle préféré d'un prompt,
  le modèle par défaut, le modèle par usage, la liste des modèles installés, le tableau
  comparatif, la page Hugging Face et le diagnostic IA. La liste des échecs IA reste triée par
  nombre d'échecs.
- **Un modèle choisi qui n'est plus installé est refusé avec un message**, au lieu d'être
  remplacé en silence par un modèle voisin. « Auto » se comporte comme avant. Le chat affiche
  désormais le message du serveur au lieu de « IA injoignable ».

### Ajouté
- **Paramètres › Services & modèles IA : « Modèles GECO / AIGUILLEUR »**, l'adresse où lire la
  liste des modèles externes. Vide par défaut : rien n'est lu. Les modèles GECO apparaissent
  alors dans leur groupe, **grisés** (« internet — pas encore utilisable ») : rien ne part vers
  GECO, et le serveur refuse toute génération avec l'un d'eux. Ils ne sont jamais proposés comme
  modèle par défaut ni comme modèle par usage.

### À faire après déploiement
- Laisser l'adresse vide tant que l'AIGUILLEUR n'a pas mis en service sa route
  `/modeles/externes` ; la saisir ensuite (`http://192.168.42.105:21450/modeles/externes`).
- L'utilisation d'un modèle GECO (choix explicite, sortie internet confirmée, journal de chaque
  envoi) est l'étape 5 de `docs/plan-liste-modeles.md` : pas encore codée.

---

## [v1.165.0] — 2026-11-12 — Le traitement de fond travaille un modèle à la fois

### Modifié
- **Le traitement d'un document se fait en trois étapes séparées** : lecture du contenu, puis
  enrichissement, puis indexation sémantique. Le traitement de fond reste sur la même étape, donc
  sur le même modèle IA, tant qu'il reste des documents à y passer ; il ne change que quand
  l'étape est vide, ou au bout de 20 minutes pour qu'aucune n'attende indéfiniment. Avant, chaque
  document enchaînait jusqu'à trois modèles alors que deux seulement tiennent sur la carte
  graphique : environ 1 840 chargements de modèle par jour, et un poste de travail ralenti.
- **L'import ne lance plus l'IA lui-même** (envoi de fichiers, synchronisation des sources,
  dossiers surveillés) : il lit le fichier et met l'enrichissement en file. Un document importé
  reste donc « extrait » un peu plus longtemps ; sa catégorie et son résumé arrivent par paliers.
  La finalisation d'un scan garde l'IA immédiate.
- L'indexation des sources ne prend plus de place sur la carte graphique. La transcription audio
  est plafonnée à une à la fois.
- « Fiche IA régénérée » s'affiche dès que la fiche est prête, sans attendre l'indexation
  sémantique.

### Ajouté
- **Paramètres › maintenance : « Indexer les documents sans vecteurs »**, à côté de « Relancer
  l'IA », pour rattraper un document dont l'indexation sémantique a échoué.

### Corrigé
- Recalculer les vecteurs d'un document **remplace** les anciens au lieu de les doubler.
- La fiche IA d'une copie n'est plus écrasée par celle de l'original (un niveau de
  confidentialité réglé à la main y passait).
- Une nouvelle version d'un fichier arrivée pendant son traitement est bien retraitée.

### Pas encore fait
- Le gain réel sur la carte reste à mesurer en production (relevé à comparer à celui du 12/11).
- Pas de plage horaire pour les lots (étape 4), pas de purge automatique des tâches terminées :
  il y a désormais trois tâches par document au lieu d'une.
- Le délai de 20 minutes se règle par l'API de configuration (`lots_ia_etape_delai_min`), pas
  encore dans la page Paramètres.

### Étape applicative
- Aucune. Si « tâches IA simultanées » avait été passé à 1 en attendant, il peut revenir à 2.

---

## [v1.164.0] — 2026-11-12 — Moins d'appels à l'IA pour indexer un document

### Modifié
- **Embeddings par paquets** : les morceaux d'un document sont envoyés à l'IA par paquets de 32
  au lieu d'un appel par morceau. Un document de 100 morceaux coûte 4 appels au lieu de 100
  (environ 13 500 appels par jour avant). Les vecteurs sont strictement les mêmes — mesuré sur la
  passerelle le 12/11 : même direction, 4096 dimensions — donc **aucune réindexation**. Si le
  serveur refuse l'envoi par paquets, le document repasse à l'appel unitaire, comme avant.
- **Lecture d'images en une passe** : une seule demande par page (« transcris le texte ; s'il n'y
  en a pas, décris l'image ») au lieu d'une passe de lecture puis d'une passe de description. Un
  PDF image de 10 pages coûte 10 appels au plus, une image seule 1 appel.
- Si le modèle de vision ne rend rien sur aucune page, **un** autre modèle est essayé, pas plus.
- Un paquet en échec est rejoué une fois, et jamais sur un délai dépassé.

### Dépend de
- La passerelle IA locale en **0.9.2** au moins (elle relaie l'envoi par paquets depuis cette
  version ; en place le 12/11).

### Pas encore fait
- Le traitement de fond alterne toujours entre trois modèles par document : c'est l'étape 3 du
  chantier (`docs/plan-lots-ia-par-modele.md`). « Pause IA » en journée reste utile d'ici là.

### Étape applicative
- Aucune.

---

## [v1.163.0] — 2026-11-12 — L'IA dit à la passerelle ce qu'elle fait

### Ajouté
- **Chaque appel à l'IA déclare son usage** à la passerelle IA locale (embeddings, lecture
  d'images, enrichissement, rapport, discussion). Jusqu'ici son journal disait quel projet
  appelait, pas pour quoi faire : impossible de savoir quelle étape du traitement des documents
  chargeait la carte graphique. Rien ne change à l'écran ; c'est la mesure de départ du chantier
  « lots IA groupés par modèle » (`docs/plan-lots-ia-par-modele.md`), ouvert parce que le
  traitement de fond saturait la carte et ralentissait le poste de travail.
- **Relevé de référence** du 12/11 dans `docs/mesures/`, à refaire après le regroupement.

### Pas encore fait
- Le traitement de fond **n'est pas encore allégé** : cette version mesure, elle ne corrige pas.
  En attendant, « Pause IA » en journée et « tâches IA simultanées » à 1 (Paramètres) soulagent
  la carte.

### Étape applicative
- Aucune.

---

## [v1.162.0] — 2026-11-11 — Réglages de connexion dans la page, accès des futurs modules

### Ajouté
- **Paramètres › Authentification (SSO)** : les réglages de connexion par les comptes du NAS se
  saisissent enfin dans la page, en trois temps — **1.** émetteur, identifiant client, secret
  (enregistré chiffré, jamais réaffiché ; champ vide = conserver), adresse de retour, groupes ;
  **2.** « Se connecter avec le SSO » pour la première connexion d'un administrateur ;
  **3.** activer (ou éteindre) l'authentification, avec confirmation. Jusqu'ici ces réglages ne
  passaient que par l'API, alors que le message d'erreur renvoyait déjà vers cette section.
- **Accès des futurs modules Mails et Rangement** : les mails seront ouverts au foyer (rôle
  utilisateur), l'inventaire et le rangement réservés aux administrateurs ; aucun jeton
  d'automate ne les atteint.
- **Jeton de poste** (portée « Poste (agent du rangement) ») : il n'ouvre que `/api/agent`, et
  `/api/agent` n'accepte que lui. Toujours créé avec le rôle utilisateur.

### Refusé
- Activer l'authentification sans qu'un administrateur se soit déjà connecté : le bouton reste
  grisé, et le serveur refuse de toute façon (on ne s'enferme pas dehors).

### Étape applicative
- Aucune pour l'usage courant : l'authentification reste **éteinte**. Rechargez la page
  (Ctrl+Maj+R). Pour l'activer : Paramètres › Authentification (SSO), dans l'ordre 1 → 2 → 3.

---

## [v1.161.0] — 2026-11-09 — Actions sur les sources du chat

### Ajouté
- **Discuter avec l'IA : chaque document cité a ses boutons**, comme sur les cartes de la GED :
  **Aperçu** (le fichier s'ouvre dans la page), **Fiche** (métadonnées IA, texte extrait),
  **Télécharger** et **Copier le chemin**.

### Étape applicative
- Aucune. Rechargez la page (Ctrl+Maj+R).

---

## [v1.160.1] — 2026-11-09 — Le chat cherche avec les mots de votre question

### Corrigé
- **Discuter avec l'IA ramenait des fiches de paie** à la question « Quelle est la licence
  d'athlétisme de Thomas ? », et répondait « Cette information ne figure pas dans les documents
  retrouvés ». Le chat cherchait seulement avec le prénom et un type de pièce (« fiche de paie »
  par défaut), jamais avec les mots de la question. Il lance maintenant **la même recherche que
  la page GED** avec les mots utiles (« licence athlétisme thomas ») et ne garde que les
  documents jugés pertinents. L'ancienne méthode ne sert plus qu'en repli, quand cette
  recherche ne trouve rien.

### Étape applicative
- Aucune. Rechargez la page (Ctrl+Maj+R).

---

## [v1.160.0] — 2026-11-09 — Le chat consulte vos documents de lui-même

### Ajouté
- **Discuter avec l'IA : GED en mode « Auto ».** L'interrupteur GED devient un sélecteur
  **Auto / Toujours / Jamais**, sur **Auto** par défaut. En Auto, l'IA va chercher dans vos
  documents quand la question les concerne (une personne, une pièce, « mon/ma/mes »…) et
  laisse la GED de côté pour une question générale (« écris un mail de relance »).
  « Quelle est la licence d'athlétisme de Thomas ? » répondait « Je ne connais pas » : elle
  répond maintenant avec le document.
- **Bandeau des sources** sous chaque réponse appuyée sur la GED : « Appuyé sur vos
  documents : … ».
- Le sélecteur se manie au clavier (flèches).

### Modifié
- **L'IA n'invente plus sur vos documents** : question sur une personne ou une pièce, rien
  trouvé → « Je n'ai pas trouvé ce document dans la GED », au lieu d'une réponse tirée de sa
  culture générale.
- **Recherche GED : étiquette « Élevée »** quand une recherche de plusieurs mots les trouve
  **tous** dans le document et que le sens concorde (« licence athlétisme thomas » classait le
  bon document « Moyenne »). Recherche d'un seul mot : inchangée. Ce qui est affiché ou masqué
  ne change pas.

### À savoir
- L'ancien interrupteur GED éteint passe en **Auto** (c'était le défaut, pas un choix). Un appel
  à `/api/generate/chat` sans mode précisé est lui aussi en Auto ; les chats « IA Internet » et
  Diagnostic IA restent sans GED.
- En Auto, une question documentaire ajoute une courte analyse avant la réponse (modèle de chat,
  déjà chargé). Une question vague (« résume mon dernier rapport ») peut ne pas déclencher la
  recherche : le mode **Toujours** la couvre.
- Les noms du bandeau ne sont pas encore des liens vers la fiche.

### Étape applicative
- Aucune. Rechargez la page (Ctrl+Maj+R).

---

## [v1.159.1] — 2026-11-04 — Journaux sans noms de candidats

### Corrigé
- **Confidentialité des journaux** : la ligne « Tableau comparatif généré » listait les noms des
  candidats en échec ; elle n'en donne plus que le nombre.

### Étape applicative
- Purger les anciens journaux qui contiennent encore des noms (commande fournie à part, depuis le PVE).

---

## [v1.159.0] — 2026-11-04 — Comparatif : Matothèque apprend seule une grille inconnue

### Ajouté
- **Grille d'une forme nouvelle : l'IA locale en apprend la structure.** Dès l'aperçu du modèle
  (Critères › Template Excel), une grille non reconnue est confiée à l'IA locale — rien ne sort du
  réseau — qui indique où sont les critères, les cases d'avis et de note, les candidats et
  l'échelle de chaque note. Matothèque **vérifie** sur le classeur (une case à remplir est vide et
  sans formule), écarte ce qui est déjà rempli ou calculé, fait corriger l'IA si besoin, et refuse
  avec le motif plutôt que de remplir au hasard.
- **Mémoire des grilles** : la structure validée est retenue (coordonnées seulement, ni nom de
  candidat ni contenu). La grille du marché suivant, de même forme, est reconnue tout de suite,
  sans IA ; l'aperçu l'indique (« structure apprise par l'IA locale »).

---

## [v1.158.0] — 2026-11-04 — Comparatif : la grille RAO « en sections » est remplie

### Ajouté
- **Grille RAO en sections, candidats en colonnes** (forme MA26049 / MA26050) reconnue : sous chaque
  ligne « Candidats », un critère par ligne suivi de sa ligne « Note … sur N ». L'avis va dans la
  case du candidat sur la ligne du critère, la note sur la ligne de note, **à l'échelle de ce
  critère** (10, 25, 50). Le bloc prix déjà rempli et les lignes de formules (notes provisoires,
  finale, classement) ne sont jamais touchés.
- **Candidats placés par nom** dans une grille qui porte déjà les noms (même nom, ou l'un contenu
  dans l'autre : « MERLIN » ↔ « CABINET ETUDES MERLIN »), et non plus dans l'ordre des
  sous-dossiers. Un candidat sans colonne fait refuser le lancement, avec les noms de la grille :
  renommer le candidat suffit.

### Corrigé
- Classement : chaque note est ramenée à ses points sur sa propre échelle.

---

## [v1.157.0] — 2026-11-04 — Comparatif : chaque échec dit sa cause

### Ajouté
- **Cause lisible sous chaque candidat en échec** (Tableau comparatif, progression), au lieu d'un
  simple « erreur » : l'IA a bouclé, délai dépassé, IA injoignable, réponse coupée, analyse
  rédigée au lieu des critères demandés (consignes qui demandent un rapport complet), rubriques
  différentes des critères. Un échec total nomme la cause dominante. Diagnostic d'après la forme
  de la réponse seulement : rien du contenu des offres n'est affiché ni journalisé.

### Corrigé
- **Titre de grille pris pour critère** : un classeur dont la ligne 1 ne porte qu'un titre
  (« MA… - Analyse des offres ») n'est plus lu comme une liste de critères. L'aperçu l'annonce
  « non reconnu » et le lancement est refusé avec le motif — au lieu d'une analyse de 20 minutes
  où chaque candidat finissait en échec.
- **Boucle de répétition de l'IA** (« token repeat limit reached ») : un second essai part avec une
  pénalité de répétition, au lieu de laisser le candidat ou le critère en échec.

### Modifié
- Fenêtre de confirmation au style des fiches (v1.156.1, non déployée seule).

---

## [v1.156.1] — 2026-11-04 — Fenêtre de confirmation au style des fiches

### Modifié
- **Fenêtre de confirmation** : en-tête avec titre en gras et croix ronde de fermeture, filets
  sous l'en-tête et au-dessus des boutons, coins plus arrondis (modèle fourni par l'utilisateur).
  Survols lisibles en mode sombre.

---

## [v1.156.0] — 2026-11-04 — Plus de boîte du navigateur ; comparatif : temps restant et vraie cause d'échec

### Modifié
- **Toutes les confirmations s'ouvrent dans la fenêtre de Matothèque** (fond flouté), plus dans la
  boîte « ged.tclement.fr indique » du navigateur : comparatif (création des candidats,
  resynchronisation), consigne de base, historique des rapports, doublons, comptes connectés,
  dossiers, planning, scanners… La saisie des « livres autorisés » de la passerelle wiki aussi.
  Échap ou clic à côté = Annuler. Un test bloque le retour d'une boîte native.

### Ajouté
- **Comparatif : temps écoulé et temps restant estimé** pendant l'analyse, d'après la durée
  mesurée des candidats déjà traités (« fin vers HH:MM, avant la synthèse ») ; estimation affichée
  après le 1er candidat.

### Corrigé
- **Comparatif en échec total : le message dit la vraie cause.** Une IA injoignable (Ollama /
  AIGUILLEUR) s'affichait « réponses sans JSON exploitable — vérifier le modèle », ce qui envoyait
  chercher au mauvais endroit. Désormais : « L'IA locale est injoignable… » ou « L'IA a répondu
  mais n'a rien pu extraire (… délai dépassé quand le GPU est très chargé) ».

---

## [v1.155.0] — 2026-11-04 — Comparatif : un appel d'offres se prépare en cochant son dossier

### Ajouté
- **Cocher le dossier de l'appel d'offres** (Créer › Tableau comparatif › « Quels documents ? »)
  prépare tout d'un coup, après confirmation :
  - **un candidat par sous-dossier** (« OFFRE_CES » → « CES ») ; un candidat du même nom est
    complété, pas dupliqué ; un dossier sans sous-dossier devient un candidat à lui seul ;
  - **Documents du marché** : le CCTP / règlement de consultation posé **dans le dossier parent**.
    Un CCTP plus bas (copie signée dans une offre, pièce d'un DCE) n'est jamais pris ; un
    sous-dossier « DCE » / « Marché » n'est ni candidat ni marché (signalé) ;
  - **Critères › Template Excel** : le classeur `*RAO*A*REMPLIR*.xlsx` du dossier parent est repris
    comme template et coché, aperçu affiché.
  « Annuler » à la confirmation = cochage ordinaire, comme avant.
- **Variables dans les instructions** du comparatif : `[DOSSIER PARENT]` est remplacé par le nom du
  dossier de l'appel d'offres (« MA26050 ») ; `[un fichier nommé *RC_MOE_COLLEBASSE*]` est retiré du
  texte et le fichier correspondant (racine du dossier) ajouté aux documents du marché. Fichier
  introuvable ou dossier inconnu : lancement refusé avec le motif.
- **Étiquette CCTP / RC** sur chaque pièce des documents du marché.

### Corrigé
- **Dossier synchronisé invisible jusqu'au F5** : après « Synchroniser / Réindexer ce dossier »,
  l'arbre suit la tâche et se relit à sa fin, sans replier les dossiers ouverts.

### Refusé
- Réutiliser un template RAO existant du même nom : deux appels d'offres peuvent porter chacun un
  « RAO_A_REMPLIR.xlsx » différent. Chaque reprise crée donc un template (liste à nettoyer de temps
  en temps dans « Template Excel »).

Étapes applicatives : aucune.

---

## [v1.154.0] — 2026-11-04 — Connexion SSO : aide, et vérification de bout en bout

### Ajouté
- **« Besoin d'aide ? »** sur l'écran de connexion (visible une fois l'authentification activée) :
  compte du NAS, durée de session, que faire si « aucun groupe autorisé » ou si le NAS ne répond
  pas, et lien vers la page du wiki **« Se connecter à Matothèque (compte du NAS) »** (livre
  Matothèque › Utilisation : une partie pour tous, une pour les administrateurs).
- **Banc de vérification de l'authentification** (`bash scripts/e2e-auth/lancer.sh`, pour
  l'exploitation) : SSO simulé, pile jetable, les deux routes d'accès ; 46 contrôles (activation
  gardée, rôles, CSRF, jetons, journal, blocage, déconnexion) puis la sortie de secours
  `outils.auth --eteindre`. À relancer avant l'activation.

### Réglé
- Journal d'activité conservé **un an** (`audit_retention_jours` = 365, réglé en prod).

L'authentification reste **éteinte**. Étapes applicatives : aucune.

---

## [v1.153.0] — 2026-11-02 — Qui a fait quoi : auteur au journal, propriétaire des tâches

### Ajouté
- **Panneau d'attente de la file IA** aussi dans le **rapport**, la **présentation** et l'**analyse de
  regroupement** (il n'était que dans le comparatif) : raison, position, démarrage estimé,
  Continuer / Laisser en file / Annuler. Une annulation depuis le panneau se dit « annulée », plus
  « échouée ».
- **Authentification, étape 5** (sans effet tant que l'authentification reste éteinte, comme en
  prod aujourd'hui) :
  - chaque événement du journal d'activité porte son **auteur** (compte du SSO ou jeton
    d'automate) ; colonne « auteur » dans *Journaux › Activité* ;
  - chaque **modification réussie** (création, suppression, réglage…) et chaque **export** (PDF,
    DOCX, tableau comparatif, modèle rempli, sauvegarde) y laisse une ligne, avec l'adresse
    concernée — jamais le contenu envoyé ;
  - chaque tâche a un **propriétaire** : Arrêter et Continuer sont réservés à la personne qui l'a
    lancée et aux administrateurs ; le panneau d'attente masque ses boutons aux autres.

### Corrigé
- Grille d'analyse (comparatif RAO) : l'évaluation de chaque critère impose une réponse JSON et
  fait un second essai, comme le comparatif depuis la v1.149.3 — un tirage sur deux pouvait finir
  en « Échec de l'IA ».

### Refus assumés
- L'ouverture d'un document (aperçu) n'est **pas** inscrite au journal : appelée à chaque aperçu,
  elle le noierait. Les questions à l'IA et les tests de connexion non plus (ils ne modifient rien).

Étapes applicatives : aucune (la colonne `audit_events.auteur` s'ajoute seule au démarrage).

---

## [v1.152.1] — 2026-11-02 — File IA : plus de fausse alerte au démarrage

### Corrigé
- Un comparatif qui démarre presque aussitôt n'affiche plus « d'autres tâches IA passent avant » (rien
  n'était devant) : le message dit « En attente de démarrage… », et le panneau donne la vraie raison.
- **« Continuer »** n'est plus proposé quand la tâche est déjà en tête de file.

Étapes applicatives : aucune.

---

## [v1.152.0] — 2026-11-02 — File IA lisible : pourquoi ça attend, et quoi y faire

### Ajouté
- **Panneau d'attente** dans « Comparatif — progression », tant que la tâche n'a pas démarré : la
  **vraie raison** (pause IA pour les tâches de fond, tâches devant, carte graphique occupée), la
  **position**, les tâches **en cours** et **devant** (type et avancement seulement — jamais leur
  contenu), et un **démarrage estimé** (« vers 15:42, ≈ 6 min ») calculé sur les durées réelles des
  7 derniers jours. Rafraîchi toutes les 5 s.
- Trois actions : **Continuer** (la tâche part au prochain créneau libre, devant tout le reste — sans
  couper une tâche en cours), **Laisser en file**, **Annuler** (avec confirmation). Ouvertes au rôle
  utilisateur pour les tâches de « Créer » ; les tâches de fond restent aux administrateurs.
  Chaque action est inscrite au journal d'activité.
- La passerelle **AIGUILLEUR** reçoit la priorité de chaque appel IA (`X-AI-Priority` : interactif
  ou batch) ; elle la journalise pour son futur ordonnancement.

Étapes applicatives : aucune (la colonne `jobs.priorite_forcee` s'ajoute seule au démarrage).

---

## [v1.151.0] — 2026-11-02 — La pause IA ne bloque plus « Créer »

### Modifié
- **Pause IA** (*Paramètres › Maintenance › Traitement IA*) : elle ne retient plus que les **tâches de
  fond** (enrichissement, analyse, vision, indexation). Les demandes de **« Créer »** — rapport,
  comparatif, présentation, modèle à remplir, regroupement, musique, vidéo — **partent quand même**.
  Une pause oubliée avait retenu deux comparatifs pendant deux jours.
- **« Arrêter »** n'annule plus que les tâches de fond en cours ; une tâche de « Créer » s'annule par
  sa ✕ dans le panneau Tâches.
- Le voyant « IA en pause » et le message d'attente du comparatif le disent.

Étapes applicatives : aucune.

---

## [v1.150.0] — 2026-11-02 — Comparatif : le candidat recommandé en première page

### Ajouté
- **Candidat recommandé par l'IA**, en **page 1** du fichier final du tableau comparatif : le candidat
  retenu, pourquoi (chiffres du tableau à l'appui), ses atouts, les points de vigilance avant de signer
  et l'alternative. Le tableau détaillé, le classement, les fiches et la synthèse suivent.
  - **PDF** et **Word** : recommandation puis saut de page ; **Excel** : 1re feuille « Recommandation »,
    ouverte par défaut ; **à l'écran** : encart au-dessus des téléchargements.
  - L'IA ne choisit qu'entre les candidats comparés (jamais un candidat en échec) et ne s'appuie que sur
    le tableau déjà rempli : aucun document n'est relu. Mention « à valider par la commission ».

Étapes applicatives : aucune pour un nouveau comparatif. Pour un comparatif **déjà fait**, cliquer
**« Réparer sans tout relancer »** (le bandeau indique « candidat recommandé non rédigé ») : la
recommandation est rédigée en une à deux minutes, puis les exports la contiennent.

---

## [v1.149.6] — 2026-11-02 — Comparatif : une consigne longue ne fait plus tout échouer

### Corrigé
- **Tableau comparatif en échec total** (« L'IA n'a rien pu extraire pour aucun groupe ») avec une
  consigne longue — en pratique, celle rendue par « Faire relire par l'IA ». La consigne prenait le
  dessus sur la recherche des critères : critères génériques (« Objet, Points clés… »), que l'IA ne
  savait plus remplir. Les critères suivent désormais la consigne (ceux qu'elle liste sont repris),
  et la lecture des réponses tolère les variantes de libellé.
- **« Faire relire par l'IA »** en mode Tableau comparatif ou document de référence : plus de section
  « Format attendu » (Matothèque impose déjà le format), et un prompt court (1 200 caractères au plus).

Étapes applicatives : aucune. Relancer le comparatif ; si le prompt avait été relu avant cette
version, le refaire relire pour obtenir la version courte.

---

## [v1.149.5] — 2026-11-02 — Progression du comparatif juste après réparation

### Corrigé
- Après **« Réparer »**, un candidat réanalysé restait affiché en rouge dans « Comparatif —
  progression », et la barre s'arrêtait à 50 % sous « Terminé ! » dès qu'un candidat était en échec.
  Les pastilles suivent désormais le résultat enregistré, et la barre atteint 100 % une fois la
  comparaison terminée.

Étapes applicatives : aucune.

---

## [v1.149.4] — 2026-11-02 — « Réparer » répare vraiment un comparatif sans grille

### Corrigé
- **« Réparer sans tout relancer »** ne faisait rien sur un comparatif sans grille d'analyse : le
  candidat en « ⚠ Échec de l'IA » le restait, et le bilan « 0 note, 0 critère, 0 fiche » s'affichait
  comme un succès. Désormais le candidat en échec est **réanalysé**, sa fiche rédigée, et la synthèse
  des écarts refaite avec lui.
- **Cellules illisibles** du type `{'Frais de séjour': '150% BR', …}` (le modèle avait rendu une
  liste de sous-valeurs) : « Réparer » les remet en texte (« Frais de séjour : 150% BR ; … »).
- Le bilan de la réparation ne cite que ce qui a été réparé, et dit clairement quand rien n'a pu l'être.

Étapes applicatives : aucune — sur un comparatif existant, cliquer « Réparer sans tout relancer ».

---

## [v1.149.3] — 2026-11-02 — Comparatif : plus de candidat en échec au hasard

### Corrigé
- **Tableau comparatif** : un candidat pouvait tomber en « ⚠ Échec de l'IA » sur tous ses critères
  d'une passe à l'autre (deux fois sur trois pour le même candidat le 02/11), alors que le modèle
  répondait : sa réponse était illisible une fois sur deux. La réponse est désormais imposée en JSON
  valide, les valeurs sur plusieurs lignes ou en liste sont acceptées, et un second essai a lieu avant
  de déclarer l'échec.

Étapes applicatives : aucune. Un comparatif SANS grille déjà terminé avec un candidat en échec se
relance (« Réparer » ne réévalue que les critères d'une grille d'analyse).

---

## [v1.149.2] — 2026-11-02 — La pause IA se voit

### Corrigé
- **Comparatif en attente** : quand l'IA est en pause, la progression dit désormais « L'IA est en
  pause — la comparaison démarrera dès sa reprise (Paramètres › Maintenance › Traitement IA ›
  Reprendre) », au lieu de « d'autres tâches IA passent avant » — faux : une pause oubliée depuis le
  31/10 a retenu des comparatifs deux jours alors que rien ne tournait. Le message change seul quand
  la pause est levée.
- **Voyant « IA en pause »** dans l'en-tête, sur toutes les pages et pour tous les rôles ; un clic
  mène aux Paramètres pour un administrateur.

Étapes applicatives : aucune. Le rapport libre et la présentation n'ont pas encore de motif
d'attente détaillé : ce sera le panneau de la file IA (`docs/plan-file-ia-priorites.md`).

---

## [v1.149.1] — 2026-11-02 — « Faire relire par l'IA » fiable

### Corrigé
- **« Faire relire par l'IA »** échouait souvent avec « L'IA n'a pas rendu de proposition
  exploitable » : le modèle rendait le prompt réécrit sous forme d'objet imbriqué, long, parfois
  coupé ou mal formé. La réponse est désormais imposée en JSON valide, le prompt revient toujours en
  texte (Rôle, Tâche, Règles, Barème…), avec plus de marge et un second essai automatique.

---

## [v1.149.0] — 2026-11-02 — Authentification, étape 4 : jetons d'automates (éteinte)

### Ajouté
- **Jetons d'automates** (*Paramètres › Utilisateurs*, admins) : pour n8n ou un script, qui n'ont pas
  de compte sur le NAS. Un jeton a un **rôle** (quelles routes) et une **portée** (lecture seule ou
  écriture), une **échéance obligatoire** (2 ans au plus) ; il n'est **affiché qu'une fois**, à la
  création — seule son empreinte est gardée. « Révoquer » est définitif. Création et révocation sont
  inscrites au journal d'activité.
- **Workflows n8n** : ils visaient encore l'ancienne adresse `192.168.42.200:8000` ; ils lisent
  désormais `DOCFLOW_API_URL` et utilisent un identifiant « Header Auth » par workflow.
- **Plan** `docs/plan-file-ia-priorites.md` : file IA lisible et pilotable (Continuer / Laisser en
  file / Annuler), « Créer » prioritaire, pause IA limitée aux lots — aligné sur AIGUILLEUR. Pas
  encore codé.

### Sécurité
- Même « administrateur », un jeton n'atteint que les **dossiers surveillés** : jamais la
  configuration, les sauvegardes, les journaux, les sources, la passerelle wiki (qui fabrique
  d'autres jetons), les personnes ni les données du foyer.
- **Bloquer** une personne révoque aussi les jetons qu'elle a créés.

### Sans effet tant que l'authentification est éteinte
- Aucun changement visible : la section n'apparaît qu'avec l'authentification active, et un jeton ne
  peut être créé que par un admin connecté par le SSO.

### Étapes applicatives (à l'activation, pas maintenant)
- Créer trois jetons (surveillance des dossiers : admin + écriture ; réindexation et rapports :
  utilisateur + écriture), les ranger dans Bitwarden, créer les identifiants « Header Auth » dans
  n8n, définir `DOCFLOW_API_URL`, réimporter les workflows.

### Refusé (assumé)
- Les actions faites avec un jeton ne portent pas encore son nom au journal : étape 5.

---

## [v1.148.0] — 2026-11-01 — Authentification, étape 3 : écran de connexion et gestion des personnes (éteinte)

### Ajouté
- **Écran « Se connecter »** quand la session manque ou expire (« Votre session a expiré » si on était
  connecté). Par l'adresse du LAN (`http://…:3003`), il renvoie vers l'adresse sécurisée, seule
  route où la connexion par le NAS fonctionne, puis ramène sur la page d'origine.
- **En-tête** : nom, rôle et « Se déconnecter » ; bandeau quand l'accès de secours est en cours.
- **Paramètres › Utilisateurs** (admins) : les personnes connues du NAS, leur rôle (lu du groupe, non
  modifiable ici), leurs connexions et sessions ; **« Déconnecter partout »** et **« Bloquer dans
  Matothèque »** (frein d'urgence), avec confirmation et inscription au journal d'activité. On ne
  peut ni se bloquer soi-même, ni bloquer le dernier admin.
- **Rôle utilisateur** : les entrées réservées aux admins (Doublons, Réorganiser, Paramètres…) sont
  masquées, sans appel voué au refus au chargement des pages ; le lien du wiki reste visible. Le
  serveur reste la barrière.

### Sans effet tant que l'authentification est éteinte
- L'interface est strictement inchangée ; seul ajout, une lecture de l'état de connexion au démarrage.

### Refusé (assumé)
- « Arrêter » une génération reste réservé aux admins : les tâches ne savent pas encore qui les a
  lancées. À rouvrir avec le journal (étape 5).

---

## [v1.147.0] — 2026-10-31 — Espaces du foyer partagés, flux RSS du réseau local refusés

### Modifié
- **Rôle utilisateur** : emploi à domicile, congés, fiscalité et maison (diffusion audio) lui sont
  désormais ouverts — c'est la vie commune du foyer. Leurs réglages (jeton Home Assistant…) restent
  réservés aux admins. Sans effet tant que l'authentification est éteinte.

### Sécurité
- **Flux RSS et podcasts** : une adresse qui mène au réseau local (NAS, LXC, boucle locale, adresses
  privées ou de lien local) est refusée, y compris quand un flux public **redirige** vers elle. Le
  flux passe en « erreur : … mène au réseau local : refusé par sécurité ». Aucune exception pour
  l'instant ; un flux hébergé chez soi s'autorisera au cas par cas.

### Refusé (assumé)
- Épingler l'adresse IP résolue dans le transport HTTP (rebinding DNS) : risque jugé faible avec un
  DNS local maîtrisé et une action déclenchée par un utilisateur connecté.

---

## [v1.146.0] — 2026-10-31 — Authentification, étape 2 : toute l'API protégée (éteinte)

### Ajouté
- **Contrôle d'accès sur toute l'API** (actif seulement quand l'authentification sera allumée) :
  une session du SSO est exigée pour chaque appel, sauf 7 routes publiques (version, santé,
  connexion, publication du wiki par jeton). Une route nouvelle sans règle est réservée aux admins,
  et un test échoue tant qu'elle n'est pas classée.
- **Deux rôles** : les **admins** gardent tout ; les **utilisateurs** ont la GED, la recherche,
  Créer, les Dossiers, le wiki, la corbeille. Réservés aux admins : réglages, sauvegardes, journaux,
  sources NAS, doublons, réorganisation, modèles IA, connecteurs, emploi à domicile, congés,
  fiscalité, maison (à rediscuter).
- **Protection contre les requêtes forgées** depuis un autre site (contrôle de l'origine), par la
  route TLS comme par la route du LAN.
- **Accès de secours sur le LXC** : `python -m outils.auth --etat | --suspendre 2h | --reprendre |
  --eteindre` — jamais exposé par l'API.
- Activation impossible tant qu'un admin ne s'est pas connecté une fois par le SSO (pas de
  verrouillage), et réglages de l'authentification modifiables par un admin seulement.

### Sécurité
- Aperçu des documents : les fichiers HTML, SVG, XML ou JavaScript sont téléchargés au lieu d'être
  affichés (ils pouvaient exécuter du code avec la session) ; `nosniff` partout.
- Connecteur Google Drive : le retour de connexion est lié au navigateur qui l'a lancé.
- Démarrage : si les réglages n'ont jamais pu être lus, l'API répond 503 au lieu de rester ouverte.

### Modifié
- `frontend/nginx.conf` transmet l'hôte avec son port et le protocole d'origine.
- `scripts/validate.ps1` et le `Makefile` sondent `/healthz` (`/health` devient réservé aux admins).

### Refus assumés
- **Rien n'est activé** : l'authentification reste éteinte ; l'activation se fera avec
  l'utilisateur, après la liste « avant activation » du plan (CORS en prod, essais par les deux
  routes, première connexion admin, écran de blocage).

Aucune étape applicative.

---

## [v1.145.0] — 2026-10-31 — Authentification, étape 1 : connexion par le SSO du NAS (éteinte)

### Ajouté
- **Connexion OpenID Connect au SSO Server du NAS** (`/api/auth/login`, `/callback`, `/logout`,
  `/me`) : flux *authorization code* avec PKCE, `state` à usage unique lié au navigateur, `nonce`,
  jeton d'identité vérifié (signature RS256/ES256 par les clés publiques du SSO, émetteur, audience,
  expiration). Les comptes sont **ceux du NAS** : la fiche Matothèque est créée à la première
  connexion, le **rôle vient du groupe DSM** (`matotheque-admin` / `matotheque-utilisateurs`) ; hors
  de ces groupes, pas d'accès. Matothèque ne voit ni ne stocke aucun mot de passe.
- **Sessions en base** (cookie `HttpOnly`, seule l'empreinte du jeton est stockée) : 12 h
  d'inactivité, 7 jours au maximum — tient avec les deux process de la prod.
- Réglages en base (`oidc_*`, `auth_*`), le secret client **chiffré** et masqué.
- Compatibilité **SSO Server Synology** : portées limitées à celles qu'il annonce (`openid email
  groups`), identifiant lu dans `username`.

### Sécurité (relectures base, code et sécurité avant livraison)
- Le **secret client n'est envoyé qu'au SSO pour lequel il a été saisi** : changer l'adresse du
  SSO, l'identifiant client ou l'adresse de retour **efface le secret** (à ressaisir) ; adresses
  non HTTPS refusées.
- Tentatives de connexion plafonnées, réponses non mises en cache, fournisseur mal formé = refus
  propre (jamais d'erreur 500).

### Refus assumés
- **Rien n'est protégé pour l'instant** : `auth_active` est **faux** par défaut, aucune route
  existante ne change. La protection de l'API et les rôles arrivent à l'étape 2 ; l'activation se
  fera avec l'utilisateur, jamais au déploiement.
- Pas de déconnexion côté SSO : le SSO Server Synology n'en propose pas ; la déconnexion est locale.

Aucune étape applicative (les tables se créent seules au démarrage).

---

## [v1.144.0] — 2026-10-31 — Comparatif : la grille détectée se corrige avant de lancer

### Ajouté
- **Créer › Tableau comparatif › Template Excel** : sous la grille d'analyse choisie, un panneau
  **« Grille détectée — à vérifier avant de lancer »** reprend ce que Matothèque a lu, modifiable :
  - chaque critère : **retenu ou écarté**, **nom**, **points** ;
  - l'**échelle** (« Notes sur ») et le **barème** (ajouter, corriger, retirer des niveaux).
- Badge **« lue automatiquement »** tant que rien n'est touché, **« corrigée »** sinon, et bouton
  **Rétablir** pour revenir à la grille lue.
- La correction part avec la demande : l'IA note les critères **renommés** (le détail du critère
  reste envoyé), selon le **barème corrigé** ; le **classement** suit les **points corrigés** et
  ignore les critères écartés.

### Refus assumés
- **Le fichier n'est jamais modifié** : la correction vaut pour cette analyse. Les colonnes
  « Note finale » de la grille d'origine gardent leurs propres formules ; c'est la feuille
  « Classement » qui suit les points corrigés.
- **Pas d'ajout de critère** hors de la grille : il n'aurait pas de case où écrire sa note.
- Un critère **écarté** n'est pas noté par l'IA : sa ligne reste à remplir par la commission.
  Tout écarter est refusé, avec un message.

Aucune étape applicative.

---

## [v1.143.0] — 2026-10-30 — Comparatif : le barème de la grille est lu et appliqué

### Ajouté
- **Barème lu dans la grille d'analyse** : les niveaux écrits dans le classeur — « 0 = Absent »,
  « 4 : Insuffisant », « 10 → Complet », sur n'importe quelle feuille, ou un petit tableau
  note | libellé sous un titre « Barème » / « Échelle de notation » — sont repris tels quels.
- **L'IA note selon ce barème** : il est donné avec le critère et rappelé dans la consigne, après
  les documents (en cas de débordement de contexte, c'est le début du prompt qui est coupé). Avant,
  l'IA notait « de 0 à 10 » selon sa propre idée de ce que vaut un 7.
- **Aperçu du classeur** (Créer et Paramètres › Génération) : le barème lu est affiché sous les
  critères, et le message dit s'il a été trouvé — sinon, le préciser dans les consignes.

### Modifié
- Grille dont l'en-tête dit seulement « Note » (sans « sur N ») : l'échelle est prise dans le
  barème quand il va au-delà de 10.

### Refus assumés
- Un « 0 = … » écrit **dans le libellé d'un critère** n'est pas repris comme barème général : il
  part déjà à l'IA avec ce critère.
- Un niveau au-delà de l'échelle annoncée (« 20 = … » sur une grille « Note sur 10 ») contredit la
  grille : il est écarté plutôt que de deviner laquelle des deux a raison.
- Un seul niveau isolé, ou plus de 12, n'est pas traité comme un barème.

Aucune étape applicative : les analyses déjà lancées se relisent sans barème.

---

## [v1.142.1] — 2026-10-28 — La passerelle AIGUILLEUR nommée dans les Paramètres

### Modifié
- **Paramètres › Services & modèles IA** : les deux réglages qui désignent la passerelle
  portent désormais son nom. « Ollama » devient **IA — inférence** et « Voyant IA » devient
  **Voyant**, chacun avec « AIGUILLEUR » en sous-titre. Le texte d'aide dit où partent les
  appels : la passerelle (`192.168.42.105:21450`) en temps normal, Ollama en direct
  (`192.168.42.130:11434`) en secours. Aucun réglage ni comportement ne change.

---

## [v1.142.0] — 2026-10-15 — Comparatif : total pondéré et classement

### Ajouté
- **🏆 Classement provisoire** sur le résultat du Tableau comparatif : total pondéré de chaque
  candidat (note / échelle × points du critère), maximum, pourcentage, rang (ex aequo partagés),
  médailles 🥇🥈🥉 et barre de progression. Un candidat incomplet est classé avec son total partiel
  et signalé ⚠️ (notes manquantes).
- **Calculé par Matothèque, jamais par l'IA**, à la lecture : vaut aussi pour les comparaisons déjà
  faites, et suit « Réparer ».
- **Excel de la grille : feuille « Classement » en formules** vers les cases de notes — une note
  corrigée par la commission recalcule le total et le rang. Aussi en PDF, Word et Markdown.
- Comparatif classique : notes lues en tête de valeur (« 15/20 — … »), points dans le nom de
  colonne (« Prix (40 pts) »).

### Étapes applicatives
- Aucune.

---

## [v1.141.2] — 2026-10-13 — Réorganiser : encadré à jour

### Corrigé
- L'encadré de la page **Réorganiser** parlait encore du bouton « Appliquer au NAS » : il dit
  désormais que le plan est **virtuel** et que le rangement physique est confié à « Rangement ».

---

## [v1.141.1] — 2026-10-13 — Réorganisation : le déplacement physique est confié à « Rangement »

### Modifié
- **« Appliquer au NAS » désactivé** (décision du 13/10/2026) : seule l'application « Rangement »
  déplace des fichiers sur le NAS — deux outils, c'étaient deux journaux d'annulation incompatibles.
  Matothèque garde la proposition et le plan éditable (virtuels), et en devient la source.
- **Conservés** : la simulation, et « Annuler la dernière » — les 5 fichiers déplacés le 02/07/2026
  restent annulables. Réactivable par le réglage `reorg_application_physique`.

### Étapes applicatives
- Aucune.

---

## [v1.141.0] — 2026-10-12 — Candidats : créer, compléter, resynchroniser sans tout recréer

### Ajouté
- **Sous « Quels documents ? »** (Tableau comparatif), dès que des documents sont cochés :
  **➕ Créer le candidat « CES »** — nom tiré du dossier (« OFFRE_CES » → « CES », suffixe « (2) » si
  déjà pris) — et **📎 Compléter** un candidat existant, celui du même dossier étant présélectionné.
- **🔄 Resynchroniser avec son dossier** sur chaque candidat : ajoute les documents indexés de son
  dossier qui lui manquent — y compris ceux SANS texte, masqués par défaut dans la sélection —
  après confirmation (liste des fichiers, nombre sans texte).
- **+N** sur la ligne d'un candidat : ajoute directement les documents cochés, sans déplier.

### Assumé
- Un fichier présent sur le NAS mais **non indexé** (format non pris en charge, en erreur, pas encore
  synchronisé) ne peut pas être ajouté : la resynchronisation le signale.

---

## [v1.140.2] — 2026-10-12 — Comparatif : « Réparer » visible, comparaison rouverte avec le projet

### Corrigé
- **Le bouton « Réparer » n'apparaissait pas** : en rouvrant un projet, la comparaison affichée
  n'était pas rouverte (le projet ne la mémorisait pas). Elle l'est ; pour les projets d'avant, la
  dernière comparaison rattachée au projet est reprise.
- **Bouton plus visible** : bandeau orange en tête du résultat, avec ce qui manque (notes vides,
  critères en échec, fiches non produites) et « 🛠 Réparer sans tout relancer ».

### Étapes applicatives
- Aucune.

---

## [v1.140.1] — 2026-10-12 — Comparatif : notes « 15/20 », fiches robustes, bouton Réparer, PDF paysage

### Corrigé
- **Notes perdues** quand la consigne demandait « 15/20 » : 8 notes sur 14 restaient vides (l'avis
  était là). « 15/20 », « 15 sur 20 », « 8/10 » (converti), ou une note écrite en tête d'avis sont lues.
- **Candidat entier en échec** quand l'IA rangeait sa réponse sous le nom du critère : lue désormais ;
  et la consigne précise que la note est un nombre seul, les instructions réglant le contenu.
- **« Fiche non produite »** pour 3 candidats sur 7 : réponse plus longue autorisée, second essai,
  lecture d'une fiche rendue en liste à puces.
- **Journaux** : plus aucun nom de candidat ni extrait de réponse de l'IA (offres confidentielles).

### Ajouté
- **PDF en paysage** : le Tableau comparatif s'exporte en A4 paysage (une colonne par candidat) ;
  les rapports ont un interrupteur « ▯ Portrait / ▭ Paysage » à côté du bouton PDF.
- **🛠 Réparer** sur le résultat d'un comparatif : récupère les notes, réévalue les seuls critères en
  échec, rédige les fiches manquantes — sans tout relancer ; les exports sont reconstruits.

### Étapes applicatives
- Aucune. Sur une comparaison déjà faite : ouvrir son résultat et cliquer « Réparer ».

---

## [v1.140.0] — 2026-10-11 — Documents du marché, analyse du CCTP, cloche des notifications

### Ajouté
- **Documents du marché** (Tableau comparatif, étape avant les candidats) : CCTP, règlement… Pour
  chaque critère, leurs exigences sont retrouvées et confrontées à l'offre de chaque candidat :
  l'avis dit si elle y répond, en partie, ou n'en dit rien.
- **✨ Analyser** ces documents : rapport constructif et visuel (note globale en jauge, tableau de
  bord fond / forme / pertinence / complétude / mesurabilité, points forts, axes d'amélioration
  priorisés avec propositions, manques, cohérence avec les critères de la grille, 3 actions).
- **✏️ Version corrigée** : passages réécrits (avant → après, pourquoi) et clauses à ajouter, prêts
  à copier, sans valeur inventée. Les deux rapports s'exportent en PDF, Word, Markdown.
- **Instructions complémentaires** (case à cocher) : même éditeur que les Instructions — prompts
  enregistrés (catégorie « Documents de référence »), relecture par l'IA.
- **Consignes de base visibles, modifiables et versionnées** : garde-fous (structure vérifiée,
  confirmation), chaque modification est une version, restauration et retour à l'origine.
- **🔔 Cloche** entre « Tâches » et « Tika », et tuile **Paramètres › Notifications** : bilan
  mensuel (ou trimestriel) d'idées d'évolution tiré de vos instructions complémentaires.

### Corrigé
- **Export PDF du Tableau comparatif** en échec (« Dépendance manquante pour l'export pdf »).
- **Pictogrammes absents des PDF** (🎯 📊 ✅ 🔴…) : police emoji ajoutée à l'image.
- **Liste des modèles** débordant de la colonne : noms courts, modèles d'embeddings retirés.

### Étapes applicatives
- Aucune : les tables `notifications` et `consignes_versions` se créent au démarrage.

---

## [v1.139.0] — 2026-10-11 — Grille MA26041 remplie juste, relecture des prompts par l'IA

### Ajouté
- **« Faire relire par l'IA »** sous les Instructions (Créer) et sous le texte d'un prompt
  (Paramètres › Génération) : l'IA locale propose une version structurée (rôle, tâche, règles,
  barème, format) sans rien inventer — ce qui manque devient « [à préciser : …] ». En Tableau
  comparatif, elle ne règle que le contenu des valeurs. Rien n'est remplacé sans « Remplacer mon prompt ».

### Corrigé
- **Grille d'analyse aux noms « centrés sur plusieurs colonnes »** (sans fusion) : chaque paire
  « Avis / Note » était prise pour un candidat — 10 au lieu de 5, colonnes décalées. Les paires sous
  un même nom forment un candidat ; la 1re est remplie, les suivantes restent à la commission.
- **Notes sur l'échelle de la grille** : « Note sur 20 » est lu ; la note était bornée à 10.
- **« candidat #01 »** et autres noms génériques sont remplacés par le nom du candidat.
- **Total provisoire** : la ligne « TOTAL … provisoire » reçoit une formule de somme ; le total
  final recalculé reste à la commission.
- **« Sélectionnez un template Excel »** alors que la grille était visible : une grille unique est
  cochée d'office, ses critères ne s'affichent plus comme des `{{champs}}`, et le message dit quoi faire.

### Étapes applicatives
- Aucune. Une analyse lancée avant reste lisible (notes sur 10).

---

## [v1.138.0] — 2026-10-11 — Tableau comparatif : analyse d'offres d'appel d'offres

### Ajouté
- **Fiche par candidat** : résumé, points forts, points faibles et points de vigilance, en plus du
  tableau — à l'écran et dans les quatre exports (Excel : feuille « Fiches candidats », la grille
  fournie restant intacte). Rédigée d'après l'évaluation, elle ne peut pas contredire le tableau ;
  si l'IA n'a pas su la produire, elle est marquée « non produite ».
- **Modèles (templates) : ⬇ Télécharger et 👁 Aperçu**, dans Créer et dans Paramètres › Génération.
  L'aperçu dit ce que Matothèque reconnaît dans un classeur (grille, liste de critères et leurs
  points, colonnes) — recalculé à chaque fois, sans redéposer le fichier.
- **Prompts pré-enregistrés** : lien « Gérer les prompts » depuis les Instructions ; le **modèle
  préféré** se choisit dans la liste des modèles installés et **s'applique** quand on choisit le
  prompt (il était enregistré mais ignoré) ; catégorie « Tableau comparatif ».

### Corrigé
- **Une grille d'analyse aux intitulés différents était refusée** (« Le template ne contient aucune
  colonne en ligne 1 », six fois d'affilée le 11/10). Sont reconnus : « Commentaire / Appréciation »,
  « Notation », « Critères », « Sous-critère », en-tête jusqu'en ligne 30 ; une **simple liste de
  critères en lignes** (avec ses points) est aussi acceptée. Le message d'erreur dit enfin la cause.
- **Les longues offres débordaient le contexte de l'IA** : jusqu'à 60 000 caractères pour un
  contexte de 16 384 tokens, et Ollama coupait le début (nom du candidat, début de l'offre) sans le
  dire. Le budget suit désormais `num_ctx` ; l'écran indique quand une offre n'a été lue qu'en partie.
- **Un prompt riche faisait échouer l'extraction** : les consignes venaient après « réponds
  uniquement en JSON ». Elles sont maintenant en tête, rappelées en fin.

### Assumé
- **Pas de total pondéré ni de classement calculés** dans cette version : à faire dans l'Excel
  exporté (la commission valide les notes). En grille d'analyse, l'IA note **sur 10**.
- Le **barème** (« 0 = absent… ») n'est pas lu dans la grille : il se met dans le prompt.

### Étapes applicatives
- Aucune. Conseil : enregistrer le prompt d'analyse d'offres via 💾 (Prompts pré-enregistrés).

---

## [v1.137.1] — 2026-10-09 — Vidéo : « Dictée indisponible » quand Voxtral ne répond pas

### Corrigé
- **Le micro restait affiché quand le service de transcription était coupé**, et la dictée échouait
  au clic. La tuile interroge désormais réellement le proxy Voxtral (en parallèle de ComfyUI) et
  affiche **« Dictée indisponible »** tant qu'il ne répond pas — utile pendant la bascule annoncée
  du port 8012 (filtrage au seul LXC, adresse inchangée : aucun réglage à modifier).

---

## [v1.137.0] — 2026-10-09 — Créer une vidéo : un dessin qui s'anime

### Ajouté
- **Créer › « Créer une vidéo ! »** (tuile activée) : on dépose un **dessin scanné**, on décrit en
  quelques mots ce qui doit bouger, et Matothèque en fait une **animation de 5 s** (Wan 2.2 dans le
  ComfyUI de PC-GAME) qui garde le trait et le papier du dessin. Format portrait ou paysage conservé.
- **Dictée du scénario** (icône micro) par Voxtral, 100 % local. Enregistrement dans la page par la
  route `https://ged.tclement.fr` ; par l'adresse `http://` du réseau, le bouton ouvre
  l'enregistreur de l'appareil (le navigateur interdit le micro hors HTTPS).
- Le scénario français est traduit en consignes de mouvement par l'IA locale, puis le modèle de
  traduction est **déchargé aussitôt**. Vidéos gardées dans le projet ouvert.

### Assumé
- **La vidéo prend toute la carte** : pas de bouton « dépassement ». Si un modèle est chargé
  (JARVIS…), la vidéo **attend** (30 min au plus) sans rien décharger ; Voxtral est endormi le temps
  du rendu, et ComfyUI est vidé après. Compter **4 à 5 minutes** ; JARVIS peut être plus lent pendant.

### Étape applicative
- Paramètres : `voxtral_proxy_url` = `http://192.168.42.130:8012` (sans elle, pas de micro).

---

## [v1.136.0] — 2026-10-09 — Projets : commencer, mettre en brouillon, reprendre

### Ajouté
- **Créer › barre « Projet »**, quelle que soit la tuile : nommer un projet pour en faire un
  **brouillon enregistré automatiquement** (2 s après chaque changement) — tuile, documents cochés,
  instructions, groupes et critères du comparatif, modèle Word, style et paroles de la musique,
  et ce qui a été produit (rapport, morceaux). On le referme, on le rouvre, tout est là.
- **« Mes projets »** : brouillons, archivés, corbeille (30 jours), recherche ; ouvrir, renommer,
  dupliquer, archiver, remettre en brouillon, restaurer, supprimer définitivement. Supprimer un
  projet ne supprime jamais ses résultats (rapports, morceaux restent dans leur historique).
- Deux onglets sur le même projet : le second ne peut pas écraser le premier en silence.
- **Profils prévus** : chaque projet a un propriétaire ; aucun écran de connexion pour l'instant.
  Plan : [docs/plan-projets-creer.md](docs/plan-projets-creer.md).

---

## [v1.135.4] — 2026-10-09 — Musique : la traduction ne prend plus la place du rendu

### Corrigé
- **La traduction du style occupait la carte que le rendu attendait** : llama3.1 (~6 Gio) restait
  chargé 30 min. Il est désormais déchargé aussitôt ; et si un modèle de chat est déjà en mémoire
  (celui de JARVIS), c'est lui qui sert, sans rien charger ni évincer (session AIGUILLEUR).
- **Dépassement ponctuel** : le prix mesuré est annoncé avant de lancer — rendu ~6 fois plus lent,
  JARVIS possiblement ralenti — et demande une confirmation dans la page.
- Passerelle muette : la tâche l'inscrit au journal (« occupation de la carte inconnue »).

---

## [v1.135.3] — 2026-10-09 — Musique : un style compris, une carte bien lue

### Ajouté
- **« Préparer avec l'IA »** : le style libre (« à la façon de Grand Corps Malade », « musette ») est
  traduit par l'IA locale en mots-clés descriptifs anglais — le modèle musical ne connaît aucun
  artiste —, avec un tempo et une tonalité ; les paroles reçoivent des balises [Verse] / [Chorus]
  sans qu'un mot soit changé (sinon le texte d'origine est gardé). Mots-clés modifiables avant de
  composer.

### Corrigé
- **« Carte occupée » mal mesurée** : sous Windows, ComfyUI ne voit pas la mémoire prise par les
  autres programmes (14,6 Gio annoncés libres avec 12,1 occupés — mesure de la session AIGUILLEUR).
  La place libre est désormais déduite des modèles chargés par Ollama.
- **Carte occupée : le morceau attend** (jusqu'à 30 min, en nommant ce qui occupe la carte) au lieu
  d'être refusé — JARVIS garde la priorité, son modèle se libère vite.

---

## [v1.135.2] — 2026-10-09 — Musique : passer outre, pour une fois

### Ajouté
- **Créer une musique** : quand seule la mémoire de la carte manque (ComfyUI répond), un lien
  « Autoriser le dépassement pour ce morceau » lance quand même le rendu. ComfyUI débordera sur la
  mémoire de l'ordinateur (plus lent) ; les modèles d'IA des autres ne sont pas déchargés. Vaut pour
  ce morceau uniquement, rien n'est mémorisé.

---

## [v1.135.1] — 2026-10-09 — « Carte occupée » : par qui

### Changé
- **Créer une musique** : quand la carte graphique est trop pleine, le message dit si c'est un
  traitement de documents de Matothèque (analyse IA, vecteurs) et combien de tâches tournent —
  le cas le plus fréquent, suggéré par la session AIGUILLEUR (15,1 Gio occupés pendant un lot).

---

## [v1.135.0] — 2026-10-09 — Créer une musique

### Ajouté
- **Créer › « Créer une musique ! »** : un style (et, si on veut, des paroles avec [Verse] /
  [Chorus]), une durée et une langue → un morceau composé par **ACE-Step 1.5** dans le ComfyUI de
  PC-GAME, écoutable et téléchargeable en MP3. Tâche durable `musique`, une à la fois.
  Conçu avec la session AIGUILLEUR : Matothèque **refuse** si la carte n'a pas assez de mémoire
  libre (réglage `musique_vram_min_go`, 8 Gio) au lieu de décharger les modèles des autres
  (JARVIS), et **vide ComfyUI après chaque morceau** (`/free`) pour que la carte reste libre.
- **Créer › « Créer une vidéo ! »** : tuile grisée « Bientôt », en attendant le choix de l'outil.

### Étape applicative
- La musique reste **bloquée** (« pas encore reliée ») tant que ComfyUI n'est pas ouvert au LXC :
  chantier confié à la session NPM+. Ensuite, régler `comfyui_url` (adresse qu'elle fournira).

---

## [v1.134.3] — 2026-10-09 — Plus de fiche refusée pour un caractère nul

### Corrigé
- **Documents perdus après tout leur OCR** (« transaction annulée ») : un PDF peut porter un
  caractère nul dans son titre ou son auteur. Le texte en était déjà débarrassé, pas les autres
  métadonnées de Tika, et PostgreSQL les refusait : l'enregistrement échouait après l'extraction.
  Constaté sur 5 fichiers d'affilée de `[03-W]`. Toutes les métadonnées sont désormais nettoyées.

---

## [v1.134.2] — 2026-10-09 — Une adresse Tika changée vaut tout de suite

### Corrigé
- **Changer l'adresse de Tika ne valait que pour les tâches lancées ensuite** : une synchronisation
  construit son service une fois et peut durer des heures. Au passage de Tika sur PC-GAME, deux
  synchros en cours ont continué d'envoyer au LXC et bloqué derrière elles les autres tâches.
  L'adresse (et celle du repli) est désormais relue à chaque fichier.
- **Faux échec du déploiement** : la vérification n'attendait que 30 s le redémarrage du backend,
  qui en demande 30 à 60 quand le worker travaille. Elle attend désormais jusqu'à 2 minutes ; le
  verdict reste rouge si la prod ne répond toujours pas.

---

## [v1.134.1] — 2026-10-09 — JARVIS garde son modèle

### Corrigé
- **`llama3.1` n'est plus épinglé en mémoire graphique par défaut** (`ollama_pinned_model` vide).
  Il l'était « pour JARVIS », qui a changé de modèle le 01/10 : le 09/10, un enrichissement en
  lot a évincé le vrai modèle de JARVIS et l'assistant vocal est resté sans réponse 3 h 43.
  `llama3.1` quitte désormais la carte au bout de 30 min d'inactivité, comme les autres.

---

## [v1.134.0] — 2026-10-09 — Tika sur PC-GAME, le LXC en repli

### Changé
- **L'extraction de texte (Tika) passe sur PC-GAME** : un scan de 10 pages y est lu en **19 s**
  contre **169 s** sur le LXC (2 cœurs), pour un texte identique. Conteneur dédié
  `matotheque-tika` (`apache/tika:4.0.0-full`, port 9997), plafonné à 6 cœurs et 6 Go pour ne pas
  gêner Voxtral et Ollama.
- **Repli automatique sur le Tika du LXC** quand PC-GAME est éteint : nouveau réglage
  `tika_url_repli`. Santé du principal vérifiée en 2 s et gardée 25 s ; bascule seulement sur échec
  de connexion, jamais au milieu d'une extraction commencée (pas de double OCR). Connexion limitée
  à 4 s au lieu de 10.
- Décidé avec la session AIGUILLEUR : la passerelle IA **ne relaie pas** Tika (elle reste dédiée
  à Ollama) ; Matothèque choisit seule entre PC-GAME et le LXC.

### Étape applicative
- Régler `tika_url = http://192.168.42.130:9997` et `tika_url_repli = http://tika:9998`
  (fait au déploiement du 09/10/2026).

### À savoir
- Tika n'a aucune authentification et un port publié par Docker Desktop est ouvert à tout le LAN.

---

## [v1.133.1] — 2026-10-09 — Démarrage rapide, bandeau à l'heure

### Corrigé
- **Backend lent à démarrer quand le worker travaille** : une trentaine de migrations de
  démarrage, toutes sans effet depuis longtemps, demandaient chacune un verrou exclusif et
  attendaient 4 s avant d'être reportées. Le backend mettait plus de 30 s à répondre et le script
  de déploiement concluait à l'échec à chaque livraison. Le catalogue est maintenant lu d'abord
  (sans verrou) : une colonne ou un index déjà présent n'est plus tenté.
  Mesuré, tables verrouillées : 67 s → 13 s, 28 migrations reportées → 0.
- **Bandeau de mise à jour en retard** : il ne vérifiait que toutes les 5 minutes, donc arrivait
  après qu'on avait rechargé à la main. Contrôle désormais toutes les minutes.

---

## [v1.133.0] — 2026-10-09 — Surveiller un dossier, pas tout le NAS

### Ajouté
- **Paramètres › Sources › Dossiers indexés** : chaque dossier a une case **« Surveiller »** et sa
  **fréquence** (comme la source, toutes les heures, 6 h, 24 h). Avant, la synchro automatique
  était tout ou rien : « toutes les heures » sur le NAS relançait 18 synchronisations, la plupart
  sur des dossiers qui ne bougent jamais. Un dossier décoché n'est plus synchronisé qu'à la
  demande (clic droit dans « Parcourir »). Un dossier peut être surveillé même si la source ne
  l'est pas.
- **Repère commun des dossiers surveillés** : dossier **vert** et **œil vert** (plein sur le dossier
  surveillé, clair sur son contenu), avec la fréquence au survol. Affiché dans « Dossiers indexés »
  et dans « Quels documents ? › Parcourir ».

- **Les copies de fichiers sont reconnues, une fois pour toutes** (plan :
  [docs/plan-copies-reconnues.md](docs/plan-copies-reconnues.md)). Un fichier dont le contenu est
  déjà indexé ailleurs était sauté sans que son emplacement soit noté : chaque synchro le
  redécouvrait, le **retéléchargeait du NAS** et le recomptait « nouveau » (6 692 fichiers toutes
  les heures). Il devient une **fiche « copie de… »** liée à l'original, qui reprend son texte et
  son analyse **sans repasser par Tika ni par l'IA**. Les vecteurs de recherche ne sont pas
  dupliqués : la recherche renvoie l'original une seule fois. Le récapitulatif de synchro dit
  « N copie(s) reconnue(s) » à part des vraies nouveautés.

### Corrigé
- **53 échecs par synchro** : dès qu'un contenu existait en deux fiches, la reconnaissance par
  empreinte plantait (« Multiple rows were found »).
- **Fichiers texte géants jamais indexés** (« transaction annulée ») : au-delà d'environ 1 Mo de
  texte, la colonne de recherche plein texte débordait et l'enregistrement échouait. Le texte est
  désormais tronqué à 800 000 caractères, avec une trace dans les métadonnées du document.
- **Tâches : plus d'estimation fantaisiste.** Le temps restant extrapolait le pourcentage, or
  beaucoup de tâches posent un jalon fixe (« 20 % : analyse IA… ») : « ≈ 2 h 31 » s'affichait pour
  une tâche de 40 minutes. L'estimation ne s'appuie plus que sur un vrai compteur.

### Changement de comportement
- La synchro automatique se décide **dossier par dossier** : une synchro encore en cours sur un
  dossier ne retarde plus celle des autres.
- L'index affichera les copies comme des fiches à part (marquées « copie ») : environ 6 700 de
  plus sur le NAS actuel. Les dépôts manuels gardent leur dédoublonnage (pas de seconde fiche).

### Étape applicative
- Aucune action à faire. La **première synchro** après la mise à jour retélécharge une dernière
  fois les copies, le temps de les enregistrer ; les suivantes ne touchent plus qu'aux nouveautés.

---

## [v1.132.2] — 2026-10-09 — Tika n'est plus engorgé

### Corrigé
- **Documents en erreur « Tika n'a pas répondu » (325 en prod)** : la cause n'était pas la version
  de Tika mais la façon de l'appeler. Le worker pouvait lui envoyer **5 fichiers à la fois** sur
  une machine à 2 cœurs, n'accordait que **60 secondes** par fichier (un scan de 40 pages en
  demande 90), et **renvoyait le même fichier jusqu'à 3 fois** pendant que Tika y travaillait
  encore. Désormais : **une extraction à la fois** (les autres attendent leur tour, sans limite),
  **10 minutes** de délai de lecture, et **aucun nouvel essai sur un délai dépassé**.
  Mesuré sur 2 cœurs, 5 envois simultanés de scans de 30 pages : 0 échec (avant : échecs dès 4).
- **Tika épinglé en `4.0.0-full`** au lieu de `latest-full` dans tous les fichiers compose : une
  montée de version majeure ne peut plus arriver sans prévenir. La config OCR XML n'est plus
  montée — Tika 4 ne la lit plus (il refuse de démarrer avec) et l'OCR français fonctionne sans.

### Ajouté
- `POST /api/documents/analyze-batch?scope=erreurs` : rejoue l'analyse des **seuls documents en
  erreur**, pour rattraper une panne corrigée sans rapatrier tout ce qui est légitimement sans texte.

### Étapes applicatives
- Épingler l'image Tika dans le compose du LXC (`apache/tika:4.0.0-full` : la même image, aucun
  téléchargement), puis lancer une fois `analyze-batch?scope=erreurs`.

---

## [v1.132.1] — 2026-10-09 — Tika 4 : le texte extrait est de nouveau lu

### Corrigé
- **Documents indexés mais jamais analysés par l'IA** (« Rien à cocher ici : ce dossier ne
  contient que des documents sans texte extrait ») : l'image `apache/tika:latest-full` est passée
  en **Tika 4.0.0**, qui range le texte sous un autre nom (`tk:content` au lieu de
  `X-TIKA:content`). Tika extrayait bien le texte, mais Matothèque ne le lisait plus : le document
  restait « extrait » à vide, donc sans analyse IA, sans embeddings, introuvable par son contenu.
  Les deux noms sont désormais lus.
- **Rattrapage sans rien retélécharger** : le texte des documents touchés (457 en prod) dormait
  dans leurs métadonnées. `POST /api/documents/maintenance/reprise-texte` le remet à sa place puis
  lance l'IA et les embeddings — une tâche « Reprise du texte + IA » par document, visible dans
  « Tâches ». Ni le NAS ni Tika ne sont sollicités.

### Étape applicative
- Après déploiement, **lancer le rattrapage une fois** (route ci-dessus).

### Reste ouvert
- 300 documents en erreur « ReadTimeout » → traité en v1.132.2 (la cause était l'engorgement de
  Tika par Matothèque, pas la version de Tika).

---

## [v1.132.0] — 2026-10-09 — Un seul dossier, d'un clic droit

### Ajouté
- **Créer › Quels documents ? › Parcourir** : un **clic droit sur un dossier** (ou l'**icône
  ⟳ à gauche de sa case**, visible en permanence) propose **« Synchroniser ce dossier »** (nouveautés et
  changements seulement) et **« Réindexer ce dossier »** (tout reparcourir). Une seule tâche est
  créée, pour ce dossier, à n'importe quelle profondeur — plus besoin de relancer tout le NAS
  (18 tâches) pour un besoin ponctuel. Un second clic ne double pas le travail : la tâche déjà
  en file est signalée.
  - **Refus assumés** : la ligne de la source elle-même (« NAS-MATO ») ne lance rien — c'est
    tout le NAS, ce que ce menu évite ; Google Drive et Synology ne se synchronisent pas dossier
    par dossier.
- **Créer › Tableau comparatif** : le bloc **Instructions** complet (prompts pré-enregistrés,
  sauvegarde, compteur, choix du modèle) remplace la zone de deux lignes « Instructions
  (optionnel) ». C'est là que se donnent les consignes de la comparaison ; il est placé **avant
  les critères**, parce que ces consignes orientent les critères que l'IA propose, puis
  l'évaluation et la synthèse. En **Classement / tri**, le même bloc s'appelle désormais
  « Instructions » (au lieu de « Critères de classement »).
- **Tâches** : chaque indexation ou synchronisation porte **le dossier traité** dans son titre
  (« Indexation — [02-données] · home ») au lieu de 18 lignes « Indexation » identiques, et les
  synchronisations ne s'affichent plus sous leur nom technique `sync_source`.
- **Tâches** : **temps restant estimé** à côté du pourcentage de chaque tâche en cours, et total
  en petit à droite du titre « Tâches ». L'estimation part du rythme réel depuis le démarrage ;
  les tâches **en file ne sont pas comptées** (leur taille n'est connue qu'une fois démarrées),
  ce que la mention « hors file » rappelle.

### Corrigé
- **Tous les voyants rouges alors que l'IA répondait** : le serveur de transcription (Voxtral)
  arrêté faisait durer le contrôle d'état 30 s — le délai du navigateur — et l'en-tête affichait
  Tika, Ollama, n8n et l'antivirus en rouge alors que tous répondaient. Chaque contrôle est
  désormais plafonné : un service en panne ne condamne plus que son propre voyant (mesuré :
  29,9 s → 4,0 s).

---

## [v1.131.2] — 2026-10-01 — Grille : plus de note perdue

### Corrigé
- Une note pouvait manquer (OTV, critère 2.3) : l'avis, trop long (~3 000 caractères), était
  coupé par le plafond de longueur avant que la note ne soit écrite. La **note est désormais
  demandée en premier**, et l'avis tient en **un paragraphe de moins de 900 caractères**
  (lisible dans une cellule Excel).

---

## [v1.131.1] — 2026-10-01 — La grille ne bloque plus l'IA

### Corrigé
- **Analyse d'une grille bloquée (un critère toutes les 10 minutes, sans résultat)** : chaque
  critère envoyait ~42 000 caractères de pièces, soit presque tout le contexte du modèle
  (16 384 tokens). Il ne restait plus de place pour écrire l'avis : le modèle continuait sans
  fin, la passerelle coupait au bout de 300 s (deux fois), et **la file de l'IA restait bloquée
  pour toutes les autres tâches**. Désormais : ~24 000 caractères de passages par critère, et
  une réponse plafonnée (1 000 tokens, largement assez pour un avis et sa note).

---

## [v1.131.0] — 2026-10-01 — Comparatif : les documents se choisissent dans l'arborescence

### Ajouté
- **Créer › Tableau comparatif** : l'arborescence **« Quels documents ? »** (la même qu'en
  « Remplir un modèle ») apparaît au-dessus des candidats. On y coche les dossiers, puis :
  - **« Répartir les N documents cochés par dossier »** crée un groupe par dossier de candidat ;
  - **« Ajouter les N documents cochés à ce groupe »**, dans chaque groupe, pour composer à la main.
  Les documents ajoutés ainsi s'affichent par leur nom dans leur groupe.

### Corrigé
- La recherche d'un groupe ne portait que sur **les 500 premiers documents** de la GED : ceux
  d'un partage NAS en étaient absents (« Tous les documents sont déjà dans ce groupe »).
- « Charger les groupes depuis les dossiers importés » restait bloqué sur « Chargement… » quand
  la requête échouait.
- Grille d'analyse : **chaque analyse garde sa copie de la grille** — supprimer ou renvoyer le
  modèle pendant qu'elle tourne ne fait plus télécharger un tableau générique à la place.
- Grille d'analyse : un critère en échec (GPU saturé, délai de 300 s dépassé) est **retenté une
  fois** en fin d'analyse, au lieu de laisser la case vide.

---

## [v1.130.0] — 2026-10-01 — La grille se remplit vraiment, et l'écran y mène

### Corrigé
- **Grille d'analyse : « L'IA n'a rien pu extraire pour aucun groupe »** alors que l'IA avait
  bien travaillé. Ses avis contenaient des retours à la ligne bruts, ce que le JSON strict
  refuse : les 6 évaluations étaient jetées. La lecture est désormais tolérante (et la mise en
  gras Markdown est retirée des cellules Excel).

### Ajouté
- **Créer › Remplir un modèle** : choisir une **grille d'analyse** Excel affiche un bandeau
  « Passer en Tableau comparatif avec cette grille ». Un clic bascule de mode et :
  - **répartit les documents cochés par candidat** d'après leurs dossiers (premier dossier sous
    le dossier commun : `OFFRE_CES/…`, `OFFRE_OTV/…` → « CES », « OTV ») — les fichiers posés à
    côté (la grille elle-même, les .zip) sont écartés ;
  - reprend les instructions déjà saisies.
  Avant : bouton « Générer » grisé (« Choisissez un modèle .docx »), sans explication.

---

## [v1.129.1] — 2026-10-01 — Les modèles Excel s'envoient enfin

### Corrigé
- **Envoi d'un modèle .xlsx refusé (« Erreur upload template », erreur 500)** : la base
  n'acceptait que `docx` et `pdf` comme type de modèle (contrainte du schéma initial). Le
  modèle Excel n'avait donc jamais pu être enregistré en prod. La contrainte est mise à jour
  **automatiquement au démarrage** du backend — aucune action manuelle.

---

## [v1.129.0] — 2026-10-01 — Grille d'analyse des offres remplie par l'IA

### Ajouté
- **Grille d'analyse des offres** (RAO de marché public) : en mode **Créer › Tableau
  comparatif**, critères « depuis un modèle Excel », déposez la grille — critères en lignes
  (libellé, documents analysés, points), un bloc « Avis · Note sur 10 · Note finale » par
  candidat sous `{{NOM_SOCIETE}}`. Un groupe de documents par candidat, dans l'ordre des blocs.
  - Pour **chaque critère et chaque candidat**, l'IA lit les **passages les plus proches** du
    critère dans toutes les pièces de l'offre (recherche sémantique — un mémoire technique de
    100 000 caractères ne tient pas entier dans le contexte), pièces citées en tête ;
  - elle rend un **avis motivé** (points forts, faibles, pièces manquantes) et une **note sur 10** ;
  - le **.xlsx téléchargé est votre grille**, remplie : noms des candidats, avis, notes.
    Les **formules de note finale sont conservées** et un nom déjà saisi n'est pas écrasé.
  - Un critère que l'IA n'a pas su évaluer porte « ⚠ Échec de l'IA », **sans note inventée**.
- À l'envoi du modèle, une grille est annoncée comme telle (« Grille d'analyse — 3 critère(s),
  2 candidat(s) »), avec ses critères au lieu du titre de la ligne 1.

### Corrigé
- **« Erreur upload template »** et exports PDF/DOCX en échec en prod : les dossiers
  `storage/templates` et `storage/exports` du LXC appartenaient à root (le compose de prod,
  allégé, n'a pas le service `init` qui les donne à l'uid 10001). Droits corrigés sur le LXC.

---

## [v1.128.0] — 2026-10-01 — Le backend ne s'écroule plus sur un ralentissement

### Corrigé
- **Panne totale d'environ 70 s le 01/10 vers 18 h 10** (voyants tous rouges, « Chargement de
  l'arborescence impossible ») : uvicorn tue tout process qui ne répond pas à son ping en
  **5 s**. Sur le LXC (2 cœurs, partagé avec d'autres applications), un pic de charge a suffi
  pour abattre les deux process, puis leurs remplaçants en plein démarrage. Délai porté à
  **30 s** (`--timeout-worker-healthcheck`, d'où uvicorn 0.30.1 → **0.47.0**).

### Ajouté
- **Vigie de la boucle** (`services/vigie_boucle.py`) : un gel de plus de 2 s est journalisé
  (« Boucle asyncio bloquée ») et, au-delà de 10 s, la **pile de tous les threads** est écrite
  dans les logs du backend, même si une extension C confisque le GIL. Le prochain gel dira
  ce qui le provoque. Réglage `VIGIE_BOUCLE_ENABLED` (actif par défaut).

---

## [v1.127.0] — 2026-09-29 — Échecs IA visibles, par modèle

### Ajouté
- **Journaux › Échecs IA — par modèle** : chaque appel IA en échec est compté, par modèle et
  par nature (erreur HTTP avec son code, délai dépassé, IA injoignable, réponse vide,
  inexploitable ou non JSON), avec le dernier message d'erreur. Fenêtre de 24 h, 7 ou 30 jours.
  Jusqu'ici, le repli sur un autre modèle absorbait ces échecs sans que rien ne le dise.
- Conservation : 30 jours, purge automatique par le worker.

### Constaté, hors application (29/09)
- **Plus de chemin direct vers Ollama depuis le serveur** : une règle du pare-feu de PC-GAME
  (« Ollama HA », posée vers 10 h 42) n'admet plus sur le port 11434 que Home Assistant et
  la passerelle. Conséquences : la **mise à jour d'un modèle** depuis Paramètres ne fonctionne
  plus, et le **retour arrière** vers Ollama en direct n'existe plus (`ollama.tclement.fr` ne
  résout plus non plus). Décision en attente.

---

## [v1.126.0] — 2026-09-29 — Vecteurs en demi-précision

Plan de performance du 29/09/2026, étape 8 : bascule décidée après évaluation.

### Amélioré
- Les **vecteurs de la recherche sémantique** passent en demi-précision (`halfvec`) : environ
  1 Go gagné sur les 2,5 Go de la table, index compris, pour **aucune perte mesurée** (les
  10 premiers résultats identiques sur 25 recherches de contrôle).
- Le code fonctionne avant comme après la migration de la base : aucun ordre imposé entre
  le déploiement et la migration.

### Étape applicative (une fois, en prod)
- Sauvegarde, puis `scripts/migrer-halfvec.sql` (quelques minutes pendant lesquelles
  l'indexation et la recherche sémantique attendent), reconstruction de l'index, puis
  **redémarrage du backend et du worker** : sans lui, chaque connexion déjà ouverte échoue une
  fois sur une requête préparée pour l'ancien type.

---

## [v1.125.0] — 2026-09-29 — Voyant IA via la passerelle, chronométrage, conservation du journal

Plan de performance du 29/09/2026, étapes 6 à 8, et voyant branché sur l'AIGUILLEUR.

### Ajouté
- **Voyant IA** (Paramètres › Services & modèles IA) : adresse de la passerelle AIGUILLEUR.
  Renseignée, le voyant « Ollama » lit l'état qu'elle mesure — instantané, même quand le PC de
  l'IA est éteint, sans plus interroger Ollama. Vide : comportement d'avant. Indépendante de
  l'adresse Ollama : revenir à Ollama en direct ne dégrade pas le voyant.
- Nouvel état **gris « inconnu »** du voyant : la passerelle ne répond pas ou sa mesure est
  trop ancienne. Ce n'est pas l'IA qui est en panne — donc pas de rouge.
- **Journal d'audit : durée de conservation** (Journaux › Traçabilité › Conserver : tout,
  1 an, 6 mois, 3 mois). Par défaut, tout est gardé ; confirmation avant d'effacer.
- Chaque réponse de l'API indique sa **durée côté serveur** (`Server-Timing`, visible dans
  l'onglet Réseau › Timing du navigateur) : on distingue une lenteur réseau d'une lenteur
  de l'application sans rien installer.

### Modifié (réglage de prod, hors version)
- Les **rapports** utilisent `ministral-3:14b` au lieu de `qwen3.6-uncensored:35b-a3b-q4`,
  trop gros pour la carte graphique (20,5 Go pour 16) : il chassait tous les autres modèles
  à chaque chargement.

### Évalué, non appliqué
- Stockage des vecteurs en demi-précision (`halfvec`) : ~1 Go gagné sur 2,5, **aucune perte
  mesurée** sur la recherche (10 résultats sur 10 identiques). Migration à décider.

### Étape applicative
- Pour brancher le voyant : Paramètres › Services & modèles IA › **Voyant IA** =
  `http://192.168.42.105:21450`, puis Enregistrer.

---

## [v1.124.0] — 2026-09-29 — Performances : état des services, chargement de l'interface

Plan de performance du 29/09/2026 (`docs/plan-perf-2026-09.md`), étapes 4 et 5.

### Amélioré
- **L'état des services** (Paramètres, voyants) répond en ~0,8 s au lieu de ~2,6 s : les
  six sondes (Tika, Ollama, n8n, ClamAV, BookStack, transcription) partent en même temps au
  lieu de s'attendre l'une l'autre.
- **Après chaque mise à jour, l'interface se recharge plus vite** : les bibliothèques
  (React, routeur, rendu Markdown…) sont séparées du code de l'appli et restent en cache
  d'une version à l'autre. À chaque livraison, on ne retélécharge plus que 136 Ko (38 Ko
  compressés) au lieu de 568 Ko (173 Ko).
- Les sondes Ollama (voyant d'état, diagnostic IA) **se nomment auprès de la passerelle
  AIGUILLEUR** (`X-AI-Project`) : elles y apparaissaient anonymes, ~500 par nuit.

### Constaté, hors application
- Les ~500 ms de latence ressenties depuis PC-GAME viennent de sa **carte réseau qui se met
  en veille** entre deux paquets (7 ms en rafale, 199 ms espacés), pas de Matothèque, qui
  répond en quelques millisecondes depuis le serveur. Réglage du poste à faire (voir le plan).
- Statistiques PostgreSQL recalculées en prod (`ANALYZE`).

---

## [v1.123.0] — 2026-09-29 — Audit : derniers constats

Audit du 28/09/2026 — les 6 constats bas restants. **L'audit est soldé** : 9 hauts, 12 moyens
et 7 bas corrigés ou traités.

### Corrigé
- **Un dossier surveillé devenu inaccessible se voit** dans Paramètres › Dossiers surveillés
  (« ⚠ Dossier inaccessible… », avec la date) — au lieu d'un simple journal serveur.
  L'alerte disparaît au premier scan réussi.
- **L'état de l'antivirus** ne reste plus sur « Chargement… » à vie quand le serveur ne
  répond pas : il le dit.
- Arrêt propre de la tâche de fond qui prépare l'index de recherche vectorielle.
- Suppression d'une seconde implémentation de la recherche, jamais utilisée, qui risquait de
  diverger en silence de la vraie.

### Sécurité
- Le chemin demandé dans un **partage SMB** est normalisé avant de partir vers le NAS : il ne
  peut plus remonter au-dessus du partage.
- Le **sélecteur de dossiers** ne liste plus les dossiers système du serveur (/etc, /proc,
  /root…).

### Étape applicative
- Aucune (la colonne qui mémorise l'erreur d'un dossier surveillé s'ajoute seule au
  démarrage).

---

## [v1.122.0] — 2026-09-28 — Audit : constats moyens côté écran

Audit du 28/09/2026 — M2, M10, M11.

### Corrigé
- **Un rapport dont la génération a échoué ne se présente plus comme un rapport valide**
  (M11) : il s'affiche « Échec de la génération » avec la raison, n'entre pas dans
  l'historique, et ne s'exporte plus en PDF / DOCX / Markdown.
- **Le suivi d'un import ne reste plus bloqué « en cours » à vie** (M10) après une coupure
  réseau : au bout d'une trentaine de secondes sans réponse, la ligne passe en rouge,
  « suivi interrompu », avec la raison en info-bulle (et le rappel de vérifier dans Tâches —
  le traitement a pu continuer côté serveur).

### Sécurité
- **Les pages du wiki sont nettoyées avant affichage** (M2, DOMPurify) : un script glissé
  dans une page BookStack ne s'exécute plus dans Matothèque.

### Étape applicative
- Aucune.

---

## [v1.121.0] — 2026-09-28 — Audit : constats moyens côté serveur

Audit du 28/09/2026 — M1, M4, M6, M7, M8, M9, M12.

### Corrigé
- **Un embedding vide n'est plus stocké en silence** (M12). Si le modèle d'embedding renvoie
  un vecteur vide, on essaie le modèle de repli, puis on échoue **en le disant** — au lieu d'un
  document « enrichi » en apparence mais invisible à la recherche par le sens.
- **L'import d'un fichier est plafonné** (M8) au même seuil que les sources réseau
  (`index_taille_max_mo`, 2 Go par défaut) : au-delà, il est refusé avec sa raison, et rien
  ne reste sur le disque.
- **La recherche est plus légère** (M6) : elle ne rapatrie plus le texte intégral des
  documents, qu'elle n'affiche pas. Le calcul de purge des doublons non plus (M7), et il ne
  fait plus une requête par groupe.
- **Démarrages plus sûrs** (M4) : les contraintes de la base ne sont plus supprimées puis
  recréées à chaque démarrage sous verrou, seulement quand elles ont réellement changé.
  Vérifié sur Postgres réel.

### Sécurité
- **Sources locales** (M1) : un chemin demandé ne peut plus sortir du dossier configuré de
  la source (`../`), à l'indexation, au parcours et à la synchronisation.
- **« Vérifier les liens »** (M9) ne sonde plus les services internes du serveur
  (localhost, conteneurs voisins, adresse de métadonnées) ; les services du réseau local
  restent vérifiables.

### Étape applicative
- Aucune.

---

## [v1.120.0] — 2026-09-28 — Petits correctifs de l'audit

### Corrigé
- **Chercher les doublons quand le dossier des documents est introuvable** (partage démonté,
  connexion coupée) affiche désormais pourquoi, au lieu de « Aucun doublon trouvé 🎉 » — un
  succès pour un scan qui n'avait rien regardé.
- **Un fichier refusé à l'import dit quels formats sont acceptés** (pdf, docx, pptx, ppsx,
  xlsx, zip, odt, ods, odp).
- La liste des **Tâches**, relue toutes les 2,5 s par chaque onglet ouvert, a enfin un index :
  elle ne relit plus tout l'historique à chaque fois.
- Le journal du worker n'écrit plus la liste complète des réglages toutes les 10 secondes.

### Sécurité
- Le diagnostic de connexion Google Drive ne journalise plus les premiers caractères du secret
  OAuth (seulement sa forme et sa longueur).

### Étape applicative
- **Si « MAJ modèles » est en échec dans Paramètres › Services** (adresse `localhost`) : y
  saisir l'adresse d'Ollama **en direct**, sans la passerelle — ici `http://192.168.42.130:11434`
  —, **Tester**, puis **Enregistrer**. L'adresse par défaut vient de l'environnement du
  serveur, qui ne la porte pas en prod.

---

## [v1.119.0] — 2026-09-28 — Fin des constats hauts de l'audit

Audit du 28/09/2026, H6 à H9 : les neuf constats hauts sont corrigés.

### Corrigé
- **Chercher les doublons ne gèle plus l'application.** Le scan d'un gros volume bloquait le
  serveur pendant toute sa durée — plus rien d'autre n'avançait, rapport en cours compris.
  Idem pour le scan d'un dossier surveillé. Tous deux tournent désormais à part (H6).
- **« Effacer » arrête vraiment un rapport en cours de rédaction.** Le texte effacé
  réapparaissait, puis devenait le rapport final. Effacer ferme maintenant le flux **et**
  annule la génération côté serveur — le GPU partagé n'a pas à finir un rapport que personne
  ne lira (H8).
- **Le filtre rapide de la GED n'affiche plus les documents d'un autre filtre.** Cliquer
  une catégorie puis une autre avant la réponse pouvait laisser la première à l'écran (H9).

### Sécurité
- **Connecteur Synology** (H7) : le mot de passe DSM ne passe plus dans l'URL (connexion en
  POST), et le certificat TLS est **vérifié dès qu'on sort du réseau local** (DDNS
  synology.me, QuickConnect, IP publique) — c'est là qu'un intermédiaire pouvait le capter.
  Sur le réseau local (adresse privée, nom `.local`), un certificat auto-signé reste accepté.
- Pour une pile de test, le nom déclaré à la passerelle IA est réglable (`AI_PROJECT`) : son
  trafic ne se confond plus avec celui de la prod. Défaut inchangé.

### Étape applicative
- Aucune dans le cas courant. **Si** tu utilises le connecteur Synology hors du réseau local
  avec un certificat non valide, la connexion est désormais refusée avec un message qui le
  dit ; `SYNOLOGY_TLS_NON_VERIFIE=1` (variable d'environnement) rétablit l'ancien
  comportement, en connaissance de cause.

---

## [v1.118.0] — 2026-09-28 — Une synchro dit ce qu'elle n'a pas réussi

Audit du 28/09/2026, H5.

### Corrigé
- **Les fichiers qu'une synchronisation n'a pas pu indexer se voient.** Un fichier en échec
  (coupure réseau, fichier illisible) n'était que journalisé côté serveur : l'écran affichait
  « +50 nouveau(x) » en gris alors que 15 n'étaient pas dans l'index. Le bilan commence
  désormais par **« ⚠ 15 fichiers en échec, non indexés — retentés à la prochaine synchro »**,
  en rouge, avec leur nom en info-bulle ; il reste rouge quand on rouvre la page. Vérifié sur
  une vraie synchro avec 3 fichiers illisibles, puis leur rattrapage à la synchro suivante.

### Étape applicative
- Aucune.

---

## [v1.117.0] — 2026-09-28 — Un réglage enregistré vaut partout, tout de suite

Audit du 28/09/2026, H4.

### Corrigé
- **Un réglage enregistré dans Paramètres s'applique à toute l'application en 2 secondes au
  plus**, au lieu d'attendre un redémarrage. Le serveur tourne en deux process ; seul celui qui
  avait reçu l'enregistrement le connaissait, l'autre gardait l'ancienne valeur — une adresse
  d'Ollama changée ne servait donc qu'une partie des requêtes. Mesuré sur 200 lectures, 2,5 s
  après chaque enregistrement : **27 périmées en v1.116.0, 0 en v1.117.0.**

### Étape applicative
- Aucune.

---

## [v1.116.0] — 2026-09-28 — La mise à jour des modèles refonctionne derrière la passerelle

### Corrigé
- **« Mettre à jour » un modèle IA répondait 404 depuis la bascule vers la passerelle
  AIGUILLEUR.** La passerelle ne relaie pas le téléchargement de modèles — c'est voulu, il
  appartient à un updater dédié —, or Matothèque l'y envoyait. Le téléchargement vise
  désormais Ollama **en direct**, par une adresse à part.

### Ajouté
- **Paramètres › Services › « MAJ modèles »** : l'adresse d'Ollama en direct, pour le seul
  téléchargement de modèles. **Vide = l'adresse d'origine d'Ollama** (celle de
  l'installation, jamais la passerelle) : rien à régler dans le cas courant. Pas de
  vérification automatique à l'ouverture de la page — un point gris jusqu'au clic sur Tester.
- Les appels IA de Matothèque se **nomment** auprès de la passerelle (en-tête
  `X-AI-Project: ged-local`), qui les distingue ainsi des autres projets dans son journal.
  Sans effet quand on parle à Ollama en direct.

### Étape applicative
- Aucune dans le cas courant. Si Ollama a déménagé depuis l'installation : renseigner
  « MAJ modèles », puis **Tester**.

---

## [v1.115.0] — 2026-09-28 — La barre d'indexation d'une source avance pour de bon

Audit du 28/09/2026, H3.

### Corrigé
- **La barre de progression de l'indexation d'une source suit enfin l'indexation.** Elle lisait
  un compteur gardé en mémoire par le process API, alors que l'indexation tourne dans le
  worker : selon le process qui répondait, elle restait bloquée sur « Énumération des
  fichiers… » jusqu'au redémarrage, ou n'apparaissait pas. Elle lit maintenant l'état écrit
  en base par le worker. Vérifié avec la topologie de la prod (API en 2 process + worker
  séparé, 400 fichiers) : *en file d'attente* → *énumération* → *indexation 1/400, 2/400…*,
  et elle disparaît dès l'annulation.
- **Plus de « 40047 / 34290 »** : une ré-indexation lance un job par dossier ; ils partageaient
  un seul compteur. Chaque job compte ses fichiers, la barre additionne.
- Un job pas encore pris par le worker s'affiche « En file d'attente… ».

### Étape applicative
- Aucune.

---

## [v1.114.0] — 2026-09-28 — La recherche ne rend plus un résultat incomplet qui a l'air complet

Premières corrections de l'audit du 28/09/2026 (`docs/rapport-audit-2026-09.md`, H1 et H2).

### Corrigé
- **Une recherche filtrée par catégorie ou par type de fichier trouve tous les documents du
  filtre.** Le filtre était appliqué *après* avoir gardé les 200 meilleurs résultats bruts :
  un document de la catégorie classé plus loin disparaissait sans aucun signal. Mesuré sur
  Postgres réel — 250 « Achats » et 1 « Impôts » classé 251ᵉ pour « facture » : filtré sur
  « Impôts », la v1.113.0 répondait **0 résultat** dans les trois modes ; la v1.114.0 le trouve.
- **Une recherche par le sens qui n'a pas eu lieu le dit.** Quand le serveur IA est occupé ou
  arrêté, un bandeau l'annonce (avec « Réessayer ») au lieu de laisser croire à une recherche
  complète. En mode **Sémantique**, on affichait « 0 résultat » — lu « ce document n'existe
  pas » ; on affiche maintenant les résultats du texte, en le disant.

### Étape applicative
- Aucune.

---

## [v1.113.0] — 2026-09-28 — Les règles des congés se vérifient seules

### Ajouté
- **« Vérifier en ligne »**, en bas du panneau « Congés de naissance » : Matothèque relit
  service-public.gouv.fr et ameli.fr et y cherche **seule** les 16 durées et délais qu'utilise
  le calcul (maternité par situation, report, congés pathologiques, naissance, paternité,
  congé supplémentaire). Le bandeau dit ensuite : *conformes*, *à relire* (avec la règle en
  cause et un lien vers la page), ou *à refaire* quand le dernier contrôle a plus de 90 jours.
  - Une **page injoignable** n'est pas un changement de loi : ses points restent « non
    vérifiés », sans fausse alerte.
  - Une page **revue par l'administration** après notre dernier relevé est signalée, même si
    tout y est encore : autre chose a pu changer.

### Corrigé
- **Congés pathologiques : l'indemnisation n'est plus affirmée.** Les pages officielles
  confirment les durées (2 semaines avant, 4 semaines après) mais ne disent pas comment ces
  semaines sont payées ; la v1.112.0 l'avançait sans source. L'écran renvoie à la CPAM.
- Le repère « naissance » / « terme » de la frise se voit en thème sombre.

### Refusé
- **Aucune vérification planifiée.** Le contrôle ne sort sur Internet que sur un clic
  confirmé — même règle que le reste de Matothèque. Il est recensé dans Paramètres ›
  « Demandes Mise à jour internet ».
- **Aucune correction automatique.** Le contrôle constate ; une durée légale ne se réécrit pas
  d'après une page lue par un programme, sans relecture humaine.

### Étape applicative
- Aucune. Pour voir le bandeau passer au vert : ouvrir le panneau, **« Vérifier en ligne »**.

---

## [v1.112.0] — 2026-09-27 — Congés pathologiques, et qui est à la maison quand

### Ajouté
- **Congés pathologiques de la mère**, dans « Congés de naissance » (planning de « Devenir
  parent ») :
  - **prénatal** — jusqu'à 2 semaines, posé juste avant le congé prénatal (le cas courant),
    indemnisé comme le congé de maternité. Une naissance survenue plus tôt le coupe la veille ;
  - **postnatal** — jusqu'à 4 semaines, accolé au postnatal, indemnisé comme un arrêt maladie. Il
    **repousse d'autant** le congé supplémentaire de naissance et la reprise du travail.

  Ils ne s'accordent que **sur prescription médicale** : « aucun » par défaut, jamais supposé. Ils
  se valident dans l'agenda **à part** du congé de maternité (ligne « Congé pathologique »), parce
  qu'on les apprend au fil de la grossesse, pas au 6ᵉ mois avec le reste.
- **Frise des congés** : les deux parents sur un même axe, au-dessus des colonnes. Repères de la
  naissance (ou du terme), d'aujourd'hui et des reprises, et une ligne « Ensemble » avec le
  nombre de **jours où les deux parents sont en congé en même temps** — ce qu'on cherche souvent
  à arranger en réglant le solde de paternité ou le congé supplémentaire. Elle se redessine à
  chaque réglage et ne s'enregistre pas : elle se déduit du plan.

### Refusé
- **Toujours aucun montant d'indemnité** : la frise dit qui paie, pas combien.

### Étape applicative
- Aucune. Les deux réglages sont facultatifs et valent « aucun » par défaut ; un plan déjà
  validé ne change pas tant qu'on ne les touche pas.

---

## [v1.111.0] — 2026-09-19 — Le rapport libre ne se perd plus, et les erreurs se voient

### Corrigé
- **Le rapport libre ne reste plus vide.** Comme le tableau comparatif avant la v1.110.0, il
  tournait dans un seul des deux process du backend : le suivi servi par l'autre process ne
  voyait rien arriver. C'est maintenant une tâche durable, visible dans « Tâches », qui passe
  avant les lots et survit à un redémarrage — le rapport s'affiche toujours au fil de l'eau.
- **Onglet Dossiers : les erreurs réseau s'affichent.** Supprimer un portrait, créer ou
  supprimer un contrat, supprimer une fiche, retirer un entretien du planning, noter une
  impression, effacer une donnée d'identité, vider un mois du journal : en cas d'échec (en VPN
  par exemple), un message dit pourquoi, au lieu d'un bouton qui semble sans effet.
- **Vider un réglage le vide vraiment.** Effacer l'URL de transcription (« vide = désactivé »),
  une adresse ou un chemin dans les Paramètres ne faisait rien. Les secrets laissés vides restent,
  eux, « conservés ».

### Modifié
- La liste des documents ne charge plus leur texte complet, qu'elle n'affichait pas.
- Le planning ne se redessine plus en entier toutes les 30 s pour mettre à jour « il y a X min ».
- CLAUDE.md remis à jour : index vectoriel réel, taille de contexte, état des tâches en base.

### Étape applicative
- Aucune.

---

## [v1.110.0] — 2026-09-18 — Le tableau comparatif devient fiable

### Corrigé
- **Le tableau comparatif ne se perd plus.** Il tournait dans un seul des deux process du
  backend, qui gardait son état en mémoire : une fois sur deux, le suivi ou le téléchargement
  interrogeait l'autre process et répondait « Job introuvable » ou « pas encore terminée ».
  C'est maintenant une tâche durable, visible dans « Tâches », dont l'état est en base : elle
  survit à un redémarrage et se suit depuis n'importe quel onglet.
- **Un échec de l'IA ne se déguise plus en « N/A ».** Quand l'IA ne renvoie rien d'exploitable
  pour une société ou un candidat, ses cellules affichent « ⚠ Échec de l'IA » et le groupe
  passe en erreur dans la progression. « N/A » veut de nouveau dire une seule chose :
  l'information est absente des documents. Si tous les groupes échouent, la tâche échoue.
- **Les critères génériques sont annoncés** quand l'IA n'a proposé aucun critère exploitable,
  au lieu d'être utilisés sans le dire.

### Modifié
- **Les tâches que vous attendez passent avant les lots** : tableau comparatif, présentation,
  remplissage de modèle, analyse de regroupement. Sans cela, un comparatif lancé pendant une
  analyse d'images en lot aurait attendu derrière des milliers de tâches.
- **Deux index sur la table des tâches**, créés au démarrage : la recherche des tâches d'un
  document et la file du worker ne parcourent plus toute la table.

### Étape applicative
- Aucune.

---

## [v1.109.3] — 2026-09-18 — Les documents en échec répété sont nommés

### Ajouté
- **Le journal dit quels documents sont en échec répété, avec leur nom et leur chemin.**
  L'interface affichait « dont N en échec répété » sans dire lesquels ; il fallait croiser des
  identifiants dans la base pour retrouver les fichiers. Deux lignes, dans le journal (menu
  Journaux) :
  - **au 3ᵉ échec** d'un document : « Document en échec répété », avec son nom, son chemin, le
    nombre d'échecs et la longueur de son texte ;
  - **à chaque « Relancer l'IA »** : la liste des documents écartés (50 détaillés par ligne, le
    total reste exact).

### Étape applicative
- Aucune.

---

## [v1.109.2] — 2026-09-18 — Les échecs de l'IA se voient, et ne se répètent plus

### Constaté en prod avant cette version
- **Les 1 220 documents bloqués sont tous enrichis** depuis la v1.109.1 (relance du 16/09,
  zéro échec). Il ne reste aucun document avec texte sans catégorie.

### Corrigé
- **« Relancer l'IA » ne relance plus un document déjà en échec 3 fois.** Il mobilisait le GPU
  à chaque clic pour un résultat identique. Paramètres › Maintenance affiche maintenant
  « dont N en échec répété », avec un lien **« Réessayer quand même »**. Le compteur « Restant »
  continue de les compter : il dit toujours la vérité.
- **« Analyser le contenu » échoue quand il le faut** : texte extrait mais aucune catégorie
  produite par l'IA, ou fichier infecté. Une photo ou une vidéo sans texte reste « terminée » :
  il n'y avait rien à analyser, ce n'est pas un échec. La fiche du document se recharge aussi
  après un échec.
- **Un écart de taille de contexte n'est plus silencieux.** Le diagnostic IA (Paramètres ›
  Services & modèles IA) signale un modèle chargé avec un contexte différent de celui de
  Matothèque — en « important » pour le modèle partagé avec JARVIS. Le journal avertit aussi
  quand ce modèle, censé rester en mémoire, doit être rechargé pendant une génération.

### Étape applicative
- Aucune.

---

## [v1.109.1] — 2026-09-16 — « Relancer l'IA » ne tourne plus à vide

### Corrigé
- **Le compteur « Relancer l'IA » restait bloqué à 1 220.** Ces documents sont tous longs.
  Avec le contexte par défaut d'Ollama (4096 tokens), le début de la demande était coupé —
  les consignes avec — et l'IA répondait par une fiche vide. Matothèque la prenait pour un
  succès : le document passait « enrichi » sans catégorie ni résumé, et chaque relance refaisait
  la même chose.
- **Une analyse sans catégorie n'est plus acceptée** : nouvel essai, puis modèle de secours.
- **Un échec se voit** : la tâche passe en « échec » dans « Tâches », avec la raison, au lieu
  de finir « terminée ».
- **La taille de contexte est envoyée à Ollama** à chaque demande (`OLLAMA_NUM_CTX`, 16384 par
  défaut) : Matothèque ne dépend plus du réglage du PC. Même valeur que le serveur, pour ne pas
  forcer le rechargement du modèle partagé avec JARVIS.

### Refus assumé
- **Le job « Analyser le contenu » garde son comportement** : son « rien produit » couvre aussi
  le cas normal d'une photo ou d'une vidéo sans texte. Le faire échouer remplirait « Tâches » de
  faux échecs.

### Étape applicative
- **Recliquer « Relancer l'IA (1220) »** dans Paramètres › Maintenance après la mise à jour
  (environ 1 h de GPU, bouton « Pause IA » disponible).

---

## [v1.109.0] — 2026-09-15 — Les congés de naissance, simulés puis posés dans l'agenda

### Ajouté
- **Bouton « Congés de naissance »** dans le planning de « Devenir parent », à côté de
  « Ajouter un événement ». Il calcule les dates des congés **pour la mère et pour le
  co-parent**, puis les pose dans le planning.
- **Quatre congés, distingués** — parce que les confondre fait perdre des jours auxquels on a
  droit : le **congé de maternité** (prénatal et postnatal), le **congé de naissance** (à la
  charge de l'employeur, compté en jours ouvrables), le **congé de paternité et d'accueil de
  l'enfant** (part obligatoire + solde fractionnable), et le **congé supplémentaire de
  naissance**, ouvert depuis le 1ᵉʳ juillet 2026.
- **Simuler, puis valider.** Changer un paramètre recalcule les dates **sans rien écrire** dans
  le planning : on essaie un mois puis deux, on fractionne, on revient en arrière. La
  validation est un geste, **par parent et par type de congé** — le congé de maternité se
  déclare au 6ᵉ mois, le congé supplémentaire du co-parent se décide souvent après la
  naissance.
- **Chaque groupe dit son état** : *simulé*, *validé*, *à revalider* (posé puis modifié) ou
  *à retirer* (posé mais sorti du plan). Un calendrier qui diverge en silence est celui qu'on
  croit.
- **Les préavis sont posés comme des échéances** : prévenir l'employeur de la date présumée, et
  des dates de chaque période. C'est le seul endroit où un oubli coûte le congé lui-même, et
  non un rappel à l'ordre.
- **La reprise du travail** de chaque parent apparaît dans l'agenda.

### Ce qui a été vérifié, et daté
Les durées, délais et préavis ont été relevés le **15/09/2026** sur service-public.gouv.fr,
ameli.fr et Légifrance (pages mises à jour par l'administration le 01/06/2026), y compris le
**décret n° 2026-419 du 30 mai 2026** sur le congé supplémentaire de naissance. Elles vivent
dans un module **daté et sourcé**, avec les liens affichés dans le panneau : le congé de
paternité a plus que doublé en 2021, une durée écrite en dur se recopierait sans hésiter.

### Le piège traité
- **Le terme n'est pas la naissance.** Tant que l'accouchement n'a pas eu lieu, tout est
  calculé depuis le terme et **annoncé comme prévisionnel**. Dès que la date réelle est saisie,
  tout est recalculé : une naissance **en avance** reporte le prénatal non pris sur le
  postnatal (la durée totale est conservée), une naissance **en retard** prolonge le prénatal
  sans raccourcir le postnatal.

### Refus assumés
- **Aucun calcul d'indemnités.** Même refus que le simulateur « brut → net » du module emploi à
  domicile : un montant faux qu'on croit est pire que pas de montant. Le panneau dit **qui
  paie** chaque période, jamais combien.
- **Rien n'est produit par l'IA.** Un modèle local qui invente un nombre de jours est
  indétectable.
- **Le calcul vise un salarié du secteur privé.** Fonction publique et travailleurs
  indépendants relèvent d'autres textes : l'écran le signale au lieu de calculer faux en
  silence.
- **Un jalon coché « fait » n'est jamais effacé**, même si le scénario change : c'est un fait,
  pas une hypothèse.

### ⚙️ Étape applicative
**Dossiers → Installer un dossier → « Devenir parent ».** Le dossier déjà installé gagne
l'onglet sans rien perdre : la réinstallation n'ajoute que ce qui manque. Sans elle, le bouton
n'apparaît pas — la capacité est déclarée par le dossier, pas devinée d'après son nom.

---

## [v1.108.2] — 2026-09-15 — Le bouton de mise à jour se voit

### Corrigé
- **« Mettre à jour le tableau » était rangé À L'INTÉRIEUR de la section repliée** « Tableau
  comparatif des modèles » : il fallait déjà savoir qu'il existait pour aller le déplier. Il est
  remonté au-dessus, avec sa case « résumé par l'IA locale » et la date de dernière évaluation —
  visible sans rien ouvrir.

---

## [v1.108.1] — 2026-09-15 — La vision retrouve son modèle dédié

### Corrigé
- **La recommandation 💡 « Vision / OCR de secours » proposait le plus gros modèle multimodal**
  (un MoE de 22 Go, à 37 % sur CPU) plutôt que `qwen2.5vl:7b`, qui tient entièrement en VRAM.
  Deux choses qu'une comparaison de tailles ne peut pas savoir : la vision tourne **en lot**
  pendant l'indexation, où un modèle qui tient en mémoire finit largement avant un modèle plus
  savant à moitié sur CPU ; et à capacités égales, un modèle **dédié** décrit mieux les images
  qu'un généraliste multimodal plus gros. Cette préférence-là se mesure — elle est désormais
  inscrite dans le catalogue, et ne s'applique que si le modèle tient sur la carte.

---

## [v1.108.0] — 2026-09-15 — Le tableau des modèles se met à jour tout seul

### Ajouté
- **Bouton « Mettre à jour le tableau »** dans *Paramètres › Services & modèles IA*. Le tableau
  comparatif ne sort plus d'une liste écrite à la main : il est **recalculé depuis les modèles
  réellement installés** — taille, quantisation, MoE (avec le nombre d'experts actifs), capacités
  annoncées par Ollama, et part **mesurée** en VRAM quand le modèle est chargé. Le résultat est
  conservé en base, avec sa date.
- **Les recommandations 💡 « Modèle par usage » suivent le même bouton** : elles partent
  désormais des capacités réelles, plus des motifs dans le nom. Un modèle multimodal au nom
  neutre n'était jamais proposé pour la vision ; un modèle d'embeddings annonçant `tools`
  pouvait l'être pour du texte.
- **Case « faire résumer les modèles inconnus par l'IA locale »** : pour un modèle qu'aucune base
  ne connaît, l'IA locale écrit une phrase de description — à partir des seuls faits, sans juger
  ni la qualité ni la vitesse. Ces lignes sont marquées ✨ ; celles dérivées des faits, « • ».
- **Le verdict de chaque modèle reprend le pire constat du diagnostic** le concernant, avec
  l'action à mener. Un modèle sans problème et utilisé affiche simplement ses usages.

### Documentation
- **[docs/ia-locale-pc-game.md](docs/ia-locale-pc-game.md)** : le matériel de la machine qui
  héberge Ollama, les réglages appliqués, les débits mesurés (72,3 tok/s pour ministral-3:14b à
  100 % GPU ; 25,3 tok/s pour un MoE 35B-A3B en Q4_K_M contre 15,7 en Q8_0), les modèles dont
  Matothèque dépend, et les pièges vérifiés.
- **CLAUDE.md** : le tableau des modèles décrivait encore `Qwen3.6-35B`, supprimé, et ignorait
  que `llama3.1` est épinglé pour JARVIS. Remis à jour et mesuré.

### Ce qui n'a pas été fait, et pourquoi
- **La VRAM n'est pas devinée.** Ollama ne l'expose pas ; le tableau reprend la valeur saisie
  dans « Analyse IA de l'installation » plutôt que d'inventer un chiffre. Elle apparaît sous le
  tableau, pour qu'un verdict ne s'appuie jamais sur une hypothèse invisible.
- **L'IA locale n'évalue pas les modèles.** Elle ne rédige qu'un descriptif, sur demande. Juger
  la vitesse ou la qualité d'un modèle qu'elle ne connaît pas reviendrait à inventer ; ces
  colonnes-là se mesurent.

---

## [v1.107.0] — 2026-09-15 — Analyse de l'installation IA

### Ajouté
- **Bouton « Analyser »** dans *Paramètres › Demandes Mise à jour internet* : passe
  l'installation Ollama au crible face à la machine (VRAM, RAM et GPU saisis, mémorisés dans
  le navigateur — Ollama ne les expose pas). **100 % local** : seule l'API d'Ollama est
  interrogée.
- **Des constats classés** (critique, important, conseil, info), chacun avec l'action à mener :
  - un usage (rapport, vision, embeddings…) qui pointe vers un **modèle supprimé**, en disant
    s'il existe un repli ;
  - un modèle **importé sans template de chat** — il reçoit la conversation en texte brut, ce
    qu'aucun test de débit ne montre ;
  - une **quantisation trop lourde** (Q8_0, F16) sur un modèle qui déborde, avec la taille
    estimée en Q4_K_M ;
  - un **modèle dense plus gros que la VRAM**, distingué d'un **MoE**, pour qui l'offload
    reste supportable ;
  - un modèle chargé en partie sur le CPU, un contexte resté à 4096 tokens, un modèle maintenu
    en mémoire en permanence, les modèles qu'aucun usage n'appelle.
- **Le détail des modèles** : taille, quantisation, architecture (MoE avec experts actifs),
  capacités, template, part en VRAM et contexte des modèles chargés.
- **Recommandations rédigées par l'IA locale**, sur demande, avec le modèle des rapports et à
  partir des seuls constats.
- **Un prompt à copier dans une IA web** (Claude, ChatGPT, Perplexity) pour ce qu'on ne peut
  pas savoir hors ligne : modèles plus récents adaptés à la machine, tag `ollama pull` exact,
  nouvelle version d'Ollama. Il ne contient que le matériel, les noms de modèles et leurs
  usages.

### Pourquoi
- Le 15/09, un ménage de modèles jugés « redondants » a supprimé `qwen2.5vl:7b`, le modèle de
  la vision. Rien ne l'a signalé. Le même jour, un modèle de 43 Go tournait en Q8_0 sans
  template de chat : −58 % de débit par rapport au Q4_K_M, et des réponses dégradées. Les deux
  se voient désormais en un clic.

### Ce qui n'a pas été fait, et pourquoi
- **Les constats ne sont pas rédigés par l'IA.** Savoir si un modèle déborde de la VRAM est une
  comparaison de tailles ; un modèle de 8B qui le « devine » se tromperait. L'IA locale ne
  rédige que la synthèse, à partir des constats.
- **Matothèque n'envoie pas le prompt.** C'est l'utilisateur qui le copie : l'application ne
  sort pas sur Internet pour cette fonction.
- **Le modèle épinglé (llama3.1) n'est pas signalé** comme maintenu en mémoire : c'est voulu,
  il est partagé avec JARVIS. Il ne l'est que s'il manque.

---

## [v1.106.0] — 2026-09-13 — Disponible à partir du…

### Ajouté
- **« Disponible à partir du »** sur la fiche d'une personne, en **vraie date** : le
  mini-calendrier du système s'ouvre au clic, sur téléphone comme sur ordinateur.
- **« disponible le JJ/MM/AAAA » à côté du tag de statut**, sur la fiche et sur les cartes de
  la liste. C'est là qu'on regarde en ouvrant une fiche ; une disponibilité enfouie au milieu
  d'un formulaire ne se lit pas.
- **Une disponibilité passée vire à l'ambre**, avec un bandeau « à reconfirmer » : une place
  annoncée libre en mars ne l'est plus forcément en septembre. Ambre et non rouge —
  contrairement à l'agrément expiré, ce n'est pas bloquant : c'est un rappel à passer, pas
  une candidate à écarter.
- La date entre dans la **comparaison de candidates**, juste après le tarif : ce sont les deux
  réponses du premier coup de téléphone.

### Ce qui n'a pas été fait, et pourquoi
- **Le champ texte existant n'a pas été converti en date.** Il était déjà libellé « Disponible
  à partir de », mais en texte libre. Le passer en `type="date"` aurait été un piège : un champ
  date affiche **vide** quand la valeur stockée n'en est pas une. « Septembre 2026 », déjà
  saisi, aurait disparu de l'écran sans être effacé en base — et on l'aurait réécrit par-dessus
  sans le savoir.
- **Deux questions, deux champs.** La date dit *à partir de quand* — elle se compare et se
  trie. Le texte libre dit *quels jours, quels horaires* — « lundi au jeudi, pas le mercredi
  après-midi » n'entre dans aucune date. Il garde ce qui y a été saisi, sous le libellé qui
  lui correspond enfin : **« Jours et horaires proposés »**.
- **La date n'a pas été ajoutée dans le menu déroulant des statuts** : une date n'est pas un
  statut, et la mêler aux options rendrait le menu incohérent. Elle s'affiche à côté.

### Notes
- Aucune étape applicative : la colonne s'ajoute seule au démarrage.
- Si vous aviez noté une date dans l'ancien champ texte, elle y est toujours, sous
  « Jours et horaires proposés » — à reporter dans le nouveau champ date.

---

## [v1.105.0] — 2026-09-11 — Le module emploi à domicile, au complet

Les sept chantiers restés ouverts sont livrés. Le module ne s'appelle plus « à finir ».

### Ajouté — côté personne
- **Le rendez-vous se pose au planning** depuis l'entretien. Il vivait à deux endroits
  légitimes — la fiche où l'on prépare la visite, le planning où l'on regarde sa semaine —
  et les recopier à la main garantissait qu'ils divergent. Le bouton **déplace** au lieu de
  dupliquer : rappuyer recale la date, il n'y a jamais deux fois le même rendez-vous.
- **N° de sécurité sociale et IBAN**, **chiffrés en base**. L'écran n'affiche qu'un aperçu
  masqué (`•••• 0189`) ; le clair s'ouvre d'un clic et se referme.
- **Comparer deux candidates** : cochez-en deux, l'écran montre **ce qui les sépare**.

### Ajouté — côté contrat
- **Le reste à charge** : « combien ça me coûte à la fin du mois ? », la question qu'on pose
  en premier. Chaque poste dit **de quel document il sort**.
- **Trois annexes** exportables en PDF ou DOCX : autorisations, personnes autorisées à venir
  chercher l'enfant, fiche de renseignements. Ce que le contrat ne règle pas et qui décide
  pourtant d'un mardi à 16 h.
- **Le dépôt du contrat en GED** — il devient trouvable par la recherche, des mois plus tard.
- **Les rappels au planning** : déclaration mensuelle, régularisation annuelle, agrément qui
  expire (deux mois avant : un renouvellement ne se fait pas la veille).

### Ajouté — le profil CESU
- **Nouveau dossier « Employer chez soi »** (Dossiers → installer un dossier), pour employer
  quelqu'un **à votre domicile** hors garde d'enfant : ménage, aide à la personne, jardinage,
  soutien scolaire. Guichet **CESU**, case **7DB**.
- Sa fiche traite la question qui précède toutes les autres : **emploi direct, mandataire ou
  prestataire ?** Les trois se disent « aide à domicile » et ne donnent ni le même employeur,
  ni les mêmes obligations, ni le même recours. Le prestataire coûte plus cher **parce qu'il
  porte le risque** — l'absence, le remplacement, le conflit.

### Refus assumés
- **Aucun simulateur « brut → net → cotisations »**, contrairement à la lettre du plan. Ces
  taux changent chaque année et dépendent de la situation : un simulateur faux produit un
  chiffre **qu'on croit**, et sur lequel on engage un budget. Le reste à charge n'est que de
  l'arithmétique sur des montants que vous avez sous les yeux.
- **Un poste non renseigné n'est pas un poste à zéro.** Le total se dit incomplet en nommant
  ce qui manque **et le sens de l'erreur** — sans quoi on ne sait pas dans quel sens on se
  trompe.
- **Aucun classement des candidates.** Ce qui décide — le courant qui passe, le lieu, le
  trajet un matin de pluie — n'entre dans aucune grille, et un ordre produit par
  l'application serait suivi parce qu'il a l'air objectif.
- **Une question posée à une seule des deux n'est pas un désaccord** : c'est un trou dans
  l'entretien, affiché comme tel. Les confondre ferait écarter quelqu'un à qui on a
  simplement oublié de poser la question.
- **L'identité n'est jamais affichée en clair par défaut**, et la révélation passe par un
  POST : un GET se met en cache, entre dans l'historique et se rejoue en rechargeant la page.
- **Les annexes ne sont pas des articles du contrat.** Une autorisation se retire du jour au
  lendemain, une clause se renégocie : les mêler rendrait chaque changement d'habitude
  solennel, donc jamais fait.

### Notes
- Aucune étape applicative : les deux colonnes chiffrées s'ajoutent seules au démarrage.
- Pour le dossier CESU : **Dossiers → Installer un dossier → « Employer chez soi »**.
- CMG, avance immédiate et cotisations se saisissent dans les champs du contrat — ils
  viennent de votre notification CAF et de votre relevé, que Matothèque n'a pas.

---

## [v1.104.4] — 2026-09-11 — Une page de scan n'est plus perdue au transport

### Corrigé
- **« Connexion perdue pendant la numérisation : malformed chunk footer »** — la panne de
  scan signalée. Le scanner envoie sa réponse en fragments (`Transfer-Encoding: chunked`) et
  **annonce une taille plus petite que ce qu'il écrit** : là où la norme attend un retour à
  la ligne, l'appareil a déjà mis la suite du JPEG. Les deux octets cités dans le message
  étaient de l'image.
  **La page avait bien été numérisée** — elle était perdue au transport, pas à la capture.
  Elle est maintenant récupérée : la requête est rejouée en **HTTP/1.0**, qui ne connaît pas
  le découpage, ce qui fait disparaître le problème à la racine plutôt que de le rattraper.

### Ce qui n'a pas été fait, et pourquoi
- **Le client HTTP n'a pas été assoupli.** Un parseur permissif accepterait aussi les trames
  douteuses de la GED, des connecteurs et d'Ollama. On n'affaiblit pas un mécanisme partagé
  pour un appareil : la tolérance est une **porte de secours locale**, empruntée uniquement
  quand la porte principale a claqué. Une vraie perte de connexion continue de se dire telle
  quelle.
- **Aucune page n'est acceptée sans contrôle.** Les octets récupérés sont vérifiés contre le
  format annoncé — début et fin. Un décodage indulgent peut rendre des octets plausibles mais
  faux, et ranger un fichier illisible dans la GED **en croyant avoir réussi** serait pire que
  l'échec d'origine : personne n'irait vérifier. Une page perdue qui se dit perdue vaut mieux
  qu'une page corrompue qui se tait.

### Notes
- Aucune étape applicative. Relancez simplement la numérisation.
- Si une page reste illisible, le message le dit désormais **avec son numéro** et invite à
  relancer cette page-là — au lieu d'abandonner tout le travail.
- Les tests montent un vrai serveur TCP qui rejoue le défaut : un faux transport HTTP ne
  reproduirait rien, puisque le défaut est *dans* le décodage HTTP.

---

## [v1.104.3] — 2026-09-11 — Un scan qui échoue le dit

### Corrigé
- **La fenêtre « Scanner » restait sur l'écran de départ après un échec**, le toast d'erreur
  disparu avant d'être lu. L'échec s'affiche maintenant dans la fenêtre, et la ligne de la
  boîte porte la cause réelle (ici : pages reçues du Canon mais refusées par le disque).

### Étapes applicatives
- Sur le LXC, `storage/uploads` appartenait à root depuis juillet : le worker (uid 10001) ne
  pouvait rien y écrire — ni les scans, ni un dépôt par glisser-déposer. Corrigé à la main
  (`chown -R 10001:10001 /opt/docflow/storage/uploads`) ; à refaire si le volume est recréé.

## [v1.104.2] — 2026-09-11 — Le contrôle des colonnes tourne vraiment

### Corrigé
- **Le contrôle des colonnes au démarrage échouait encore** (« name 'Base' is not defined ») :
  la 1.104.1 n'avait rétabli qu'un import sur deux. Vérifié cette fois dans les logs de prod.

## [v1.104.1] — 2026-09-11 — La boîte à scans ne dépend plus de la casse

### Corrigé
- **Boîte à scans : « scan » et « Scan » sont le même partage.** SMB ignore la casse, mais le
  chemin enregistré reprend le nom du partage tel qu'il a été indexé (`Scan`) ; une boîte
  configurée en `scan` restait silencieusement vide. La comparaison ignore désormais la casse.
- **Le contrôle des colonnes au démarrage tournait à vide** depuis la v1.98 (import manquant,
  « name 'text' is not defined » dans les logs) : il signale de nouveau les colonnes absentes.

## [v1.104.0] — 2026-09-11 — Le récapitulatif qu'on emporte

### Ajouté
- **Export du récapitulatif fiscal en PDF et en DOCX**, depuis *Administration → Aide à la
  déclaration*. On ne remplit pas sa déclaration devant Matothèque : on la remplit sur
  impots.gouv.fr, souvent sur un autre écran, parfois avec un papier à côté. Le document
  reprend **exactement** ce que l'écran affiche, dans le même ordre.
- **Un rappel de campagne** en tête de l'onglet : en mars « elle ouvre bientôt », d'avril à
  juin « elle est habituellement ouverte », en été « elle est probablement close, une
  rectificative reste possible ». Avec un raccourci vers l'année à déclarer quand ce n'est pas
  celle affichée.

### Ce que le document porte, et pourquoi
Sur un écran, une omission se rattrape en rechargeant ; sur un papier posé à côté du clavier,
elle est définitive. Figurent donc obligatoirement dans l'export :
- l'**avertissement** et la **date de vérification des cases** — un papier non daté se relit
  l'année suivante comme s'il valait encore ;
- la **confiance en toutes lettres** (« à saisir — Matothèque sait où, pas combien ») :
  l'infobulle de l'écran n'existe plus sur papier ;
- les **cases non tranchées**, avec leur question — c'est là qu'il reste à décider ;
- les **modules qui n'ont rien trouvé**. Un module silencieux se lit « je suis à jour ».

### Refus assumés
- **Aucune date limite n'est affirmée.** Elles varient selon le département et changent chaque
  année ; les écrire en dur produirait exactement l'erreur que cet onglet existe pour éviter —
  une information fausse *qui a l'air sûre*. On dit la saison, on renvoie au portail.
- **Pas de jalon de printemps**, contrairement à la formulation du plan. Un jalon s'ancre sur
  la date de terme d'un *dossier thématique* ; une déclaration de revenus n'appartient à aucun
  dossier, et l'y forcer aurait demandé d'inventer un dossier et une ancre. Le rappel est
  calculé à l'affichage : rien à stocker, rien à semer, rien qui puisse se désynchroniser.
- **Le récapitulatif n'est pas recalculé** pour l'export : il est construit depuis la synthèse
  déjà servie à l'écran. Deux chemins de calcul finiraient par diverger, et c'est le papier
  qu'on croirait.

### Notes
- Aucune étape applicative. L'export réutilise la chaîne PDF/DOCX existante : aucune
  dépendance nouvelle, aucun gabarit à maintenir.
- **Le plan fiscal est complet** : lots 1 à 4 livrés.

---
## [v1.103.0] — 2026-09-11 — Scanner directement dans la GED

### Ajouté
- **Page « Scans » : la boîte à scans.** Tout ce qui vient d'être numérisé y passe — capturé
  depuis Matothèque ou déposé dans un dossier de dépôt par le bouton de l'appareil — avec son
  état (numérisation, OCR, indexé, rangé), le profil que l'application **propose** d'après ce
  que l'IA a déjà lu, et un bouton pour ranger ou corriger avant que le fichier parte.
- **Profils de scan** (*Paramètres → Scanners & profils de scan*) : la réponse à « bon
  répertoire, bons tags ». Une destination (`smb://hote/partage/Factures/{annee}`), des tags
  qui **s'ajoutent** à ceux de l'IA sans les écraser, un modèle de nom (`{date}_{profil}` →
  `2026-09-11_facture.pdf`), des réglages scanner, et qui décide : rangé aussitôt indexé, ou
  sur confirmation. Le rangement passe par le déplacement journalisé de la réorganisation
  (annulable), et le document garde son identité : pas de nouvel OCR.
- **Scanner depuis Matothèque, sans pilote.** Un scanner réseau (Canon G3570 en Wi-Fi, ou un
  scanner USB partagé par NAPS2) se déclare par son adresse, se **teste** (l'application lit
  ce qu'il sait faire : vitre, chargeur, recto-verso, résolutions) et se pilote en eSCL — le
  protocole de scan d'AirPrint. Sur une vitre : « Ajouter une page » puis « Terminer » ; sur
  un chargeur, la liasse part d'un coup. La tâche est durable : on peut fermer la page.
- **Guide de mise en route** [docs/setup-scanners.md](docs/setup-scanners.md) : boîte à scans,
  profils types, Canon en eSCL, Brother ADS-1200 par le bouton Start (iPrint&Scan) ou via NAPS2.

### Refusé, et pourquoi
- **Pas de scan « depuis le navigateur »** : aucune API n'y donne accès aux scanners. C'est le
  backend qui parle à l'appareil, l'UI ne fait que choisir et suivre.
- **Pas de rangement silencieux** quand le profil n'est pas décidé à l'avance : l'IA propose,
  l'utilisateur confirme. Déplacer un fichier sur le NAS reste une action visible et annulable.
- **Pas de pilote Brother dans le conteneur.** Le Brother ADS-1200 est USB seulement ; il
  passe par le PC qui l'héberge. Le brancher sur le Proxmox (USB/IP → LXC → AirSane) est
  documenté dans le plan pour plus tard, pas construit.

### Étapes applicatives (rien ne se fait tout seul)
1. **Boîte à scans** : créer `Scans/` sur le NAS dans un partage indexé (synchronisation
   activée), puis saisir `smb://NAS-MATO/…/Scans` dans *Paramètres → Scanners & profils*.
2. **Profils** : en créer au moins un (Facture, Administratif…) avec sa destination SMB —
   l'hôte doit être une source SMB déclarée, c'est là que sont pris les identifiants.
3. **Canon** : réserver son IP, vérifier `curl http://<ip>/eSCL/ScannerCapabilities`, l'ajouter
   dans Scanners, **Tester**. Non vérifié sur l'appareil réel à cette livraison.
4. **Brother** : profil iPrint&Scan « scan vers dossier » sur le bouton Start, et/ou NAPS2
   « partager le scanner » sur le PC hôte, puis l'ajouter dans Scanners et Tester.

## [v1.102.0] — 2026-09-10 — Le journal alimente la déclaration

### Ajouté
- **Contributeur fiscal « emploi-domicile »** — l'onglet *Administration → Aide à la
  déclaration* lit désormais vos **contrats** et votre **journal mensuel**. C'était le dernier
  lot du plan fiscal, en attente depuis mai d'une réponse à une question précise : *d'où
  viennent les montants réellement versés ?* Le journal y répond.
- **La case est déduite du LIEU de travail, pas du métier.** Une garde chez l'assistante
  maternelle va en **7GA/7GB/7GC** ; la même garde chez vous va en **7DB**, avec les aides en
  **7DR**. C'est la confusion la plus fréquente du dispositif, et Matothèque connaissait déjà
  la réponse — le profil de chaque contrat porte son lieu depuis le premier jour.
- **Le total annuel versé**, décomposé (salaire, entretien, repas, kilomètres) pour pouvoir
  être **confronté ligne à ligne** à votre attestation fiscale.
- **Les liens dans les deux sens** : depuis le journal, « ce journal alimente votre aide à la
  déclaration » ; depuis une ligne de la déclaration, un retour direct vers l'écran du contrat
  — sur la bonne personne, pas seulement le bon dossier.

### Corrigé
- **Les sources non documentaires renvoyaient vers la GED.** L'écran envoyait tout
  identifiant vers `/ged?doc=…` : un contrat cité en source aurait ouvert une fiche document
  inexistante. Le contributeur fournit maintenant le chemin, et le bouton « Dater » — qui agit
  sur un document — ne s'affiche plus que sur des documents.

### Refus assumés
- **Aucun montant tant que les douze mois ne sont pas saisis.** Onze mois ressemblent à une
  année : c'est ce total-là qu'on recopierait. La ligne donne alors la case, et compte les
  mois manquants.
- **Le total affiché n'est pas le montant à déclarer, et la ligne le dit.** Les aides perçues
  (CMG, avance immédiate du crédit d'impôt) s'en déduisent, et l'**attestation fiscale**
  annuelle de Pajemploi ou du CESU donne le chiffre qui fait foi. Ce total sert à la
  **contrôler**, pas à la remplacer.
- **Le passage des 6 ans de l'enfant n'est pas deviné.** Il change de case en cours d'année ;
  Matothèque ne connaît pas cet âge et le signale au lieu de trancher.
- **Un contrat en brouillon, ou sans journal pour l'année, n'apparaît pas.** Une simulation
  affichée parmi des montants réels serait indiscernable d'un versement.
- **Pas de dossier dédié à la fiscalité** — question posée le 10/09, tranchée : l'aide à la
  déclaration est *transverse* (garde, ménage, dons, travaux), sa place est dans
  Administration. C'est le lien inverse qui manquait, et il est livré.

### Notes
- Aucune étape applicative. La question « combien d'enfants gardés hors domicile ? » est
  **partagée** avec le contributeur « pièces de la GED » : y répondre une fois suffit.

---

## [v1.101.0] — 2026-09-10 — Le journal mensuel, et un dossier fantôme nommé

### Ajouté
- **Journal mensuel du contrat** — une grille de douze mois sous la rémunération : heures
  faites, jours d'accueil, repas, kilomètres, absences. Ce sont exactement les cases du
  formulaire **Pajemploi / CESU**, qu'on cherchait jusqu'ici dans un carnet ou de mémoire.
  Chaque mois se coche **« déclaré »** une fois reporté, ce qui répond à la seule question
  qu'on se pose en ouvrant l'écran : *qu'est-ce que je n'ai pas encore fait ?*
- **Le total annuel du réalisé**, celui que veut la déclaration de revenus — et non le
  prévisionnel du contrat, qui n'a jamais été versé tel quel.
- **L'écart au contrat** : heures mensualisées prévues (× 12) face aux heures faites, avec un
  montant indicatif au taux du contrat. C'est la matière de la **régularisation annuelle**,
  jusqu'ici décrite dans le contrat sans que rien n'aide à la calculer.

### Corrigé
- **Le dossier au nom d'UUID qui restait en tête de l'arborescence GED.** La traduction
  « identifiant de source → nom donné par l'utilisateur » (v1.99.0) ne couvrait pas le cas
  d'une source **supprimée** : ses documents restent indexés, plus aucun libellé ne les nomme,
  et l'arbre retombait sur `fca9af54-…`. Il affiche désormais « Google Drive (source
  supprimée) » — le service **et** la raison, ce qui permet enfin de trancher entre réindexer
  et purger. L'arborescence n'avait aucun test : elle en a sept.
- **Deux décimales à l'écriture** dans le journal. PostgreSQL applique l'échelle de
  `Numeric(7,2)`, SQLite ne l'applique pas : la même saisie serait ressortie « 48.6 » en
  développement et « 48.60 » en production, et la divergence ne se serait vue qu'une fois
  déployée.

### Refus assumés
- **Toujours aucun bulletin de salaire, aucun net à payer, aucune cotisation.** Le bulletin
  est édité par Pajemploi ou le CESU à partir de la déclaration, et c'est lui qui fait foi ;
  en fabriquer un ici donnerait à la salariée deux versions de sa paie. Le montant d'un écart
  d'heures est une **estimation** au taux du contrat, et l'écran le dit.
- **Un mois vide n'est pas un mois à zéro.** Le journal refuse de les confondre : une année à
  moitié saisie est annoncée **partielle**, avec le décompte « n/12 saisis ». Sans cela, un
  total incomplet aurait été recopié tel quel sur une déclaration.

### Notes
- Aucune étape applicative : la table du journal se crée seule au démarrage du backend.
- Reste ouvert : brancher ce journal sur **l'aide à la déclaration d'impôts**, pour que le
  total annuel alimente les cases plutôt que d'être recopié.

---

## [v1.100.0] — 2026-09-10 — Le contrat accessible directement

### Ajouté
- **Onglet « Contrat »** à côté de « Visites et entretiens », avec une **liste déroulante**
  pour choisir la personne concernée. Le contrat n'était atteignable qu'en passant par les
  visites puis par la fiche — trois clics pour un document qu'on reprend souvent.
- Le choix de la personne est **mémorisé** (on revient au même contrat), et s'il n'y a qu'une
  seule personne suivie, elle est ouverte d'emblée : demander de choisir dans une liste d'un
  seul élément n'apporte rien.

### Notes
- **Aucune aide à la saisie de fiche de paie ne sera ajoutée, et c'est délibéré** : en
  particulier employeur, le bulletin est édité par **Pajemploi** (assistante maternelle) ou
  par le **CESU** (aide à domicile), à partir de la déclaration mensuelle — et c'est lui qui
  fait foi. Un bulletin fabriqué à côté serait au mieux inutile, au pire divergent du document
  officiel. Ce qui manque réellement — un **journal mensuel** pour remplir la déclaration —
  est inscrit au plan.

---

## [v1.99.0] — 2026-09-10 — Des dossiers nommés, et une aide à la déclaration qui s'explique

### Corrigé
- **L'arborescence des dossiers indexés affichait des identifiants internes.**
  `a1618c1a-3e14-4953-b3e6-445e428f65c1` désignait en réalité votre **Google Drive**, et
  `192.168.42.200` votre **NAS-MATO**. Les libellés existaient en base depuis toujours :
  seule la traduction manquait. Les racines portent désormais le nom que vous leur avez donné.
- **L'année d'un document est d'abord lue dans son NOM.** Sur la GED réelle, **65 597
  documents sur 66 078** portaient la date de leur *copie sur le NAS*, et 56 556 n'avaient
  aucune date de fichier : `2024 05 12 Attestation fiscale.pdf` était rangée en 2026, et
  toutes les années utiles répondaient « rien à reporter ». Ordre retenu : année confirmée à
  la main → **année lue dans le nom** → date du fichier en dernier recours.

### Ajouté
- **Un « rien trouvé » dit maintenant ce qui a été examiné.** L'écran affiche une explication
  — combien de documents rattachés à l'année ont été passés en revue, et pourquoi aucun n'a
  été reconnu. Sans ce chiffre, on ne peut pas distinguer une année réellement vide d'un
  filtre inopérant ; c'est précisément ce qui rendait le message précédent intrigant.
- Ces explications sont **séparées des formulaires** : une alerte rangée parmi les cases
  passerait pour un montant à recopier.

### Notes
- La nature `alerte` existait dans le vocabulaire du registre fiscal depuis sa création,
  sans avoir jamais servi. C'est son usage prévu.

---

## [v1.98.1] — 2026-09-10 — La rotation ajoutée visait le mauvais mécanisme

### Corrigé
- **Retrait de la clause `logging: json-file` de `docker-compose.yml`.** Deux raisons, et
  aucune n'était visible avant de regarder la production :
  - le démon Docker du LXC est configuré avec **`"log-driver": "journald"`**. Une clause
    `json-file` dans le compose **écrase** ce choix et déplace les journaux de systemd vers
    des fichiers par conteneur — un changement de comportement que personne n'a demandé,
    introduit par une ligne censée n'ajouter qu'un plafond ;
  - **ce fichier ne pilote pas la production**, qui utilise son propre
    `/opt/docflow/docker-compose.yml`. La rotation annoncée en v1.98.0 n'était donc **pas
    appliquée** — vérification faite après coup sur les conteneurs, qui affichaient toujours
    `journald`.
- Le commentaire qui remplace la clause explique les deux pièges, pour que la ligne ne soit
  pas réintroduite de bonne foi.

### Notes
- **La croissance est déjà bornée** : journald plafonne par défaut à 10 % du système de
  fichiers. Il occupe aujourd'hui 3,2 Go pour 493 Go de disque. Pour resserrer, c'est
  `SystemMaxUse=` dans `/etc/systemd/journald.conf` **sur l'hôte** — une décision
  d'exploitation, pas une clause applicative, donc hors de ce dépôt.
- Ce que la v1.98.0 apporte réellement et qui **fonctionne** : les traces allégées et le
  silence de `httpx`. Mesuré en production après déploiement : **zéro ligne
  `HTTP Request:`** sur trois minutes, contre plusieurs par seconde auparavant.

---

## [v1.98.0] — 2026-09-10 — Des journaux lisibles, et bornés

### Modifié
- **Une erreur ne produit plus 50 Ko de journal.** `dict_tracebacks` sérialisait, pour
  *chaque* frame de la pile, **toutes les variables locales** : la vraie ligne d'erreur se
  noyait au milieu d'objets SQLAlchemy tronqués, illisible à l'écran et impossible à
  copier-coller. On garde désormais ce qui sert au diagnostic — type, message, pile d'appel.
  C'est cette pile qui a permis de trouver les incidents de la veille ; les variables
  locales, elles, n'y ont jamais rien apporté.
- **`httpx` se tait quand tout va bien.** Il journalisait en INFO **chaque** requête
  sortante, or les contrôles de santé (Tika, Ollama, n8n, wiki, transcription) tournent en
  boucle : ces lignes représentaient l'essentiel du volume. En WARNING, un appel qui réussit
  ne dit rien — un appel qui échoue continue d'apparaître, ce qui est le seul cas utile.

### Notes
- Volume constaté : 5,5 Mo de journaux Docker, disque à 17 %. **Aucune purge n'a été faite** :
  elle aurait effacé l'historique pour traiter un symptôme.
- ⚠️ Une clause de rotation `json-file` avait aussi été ajoutée à `docker-compose.yml` —
  **retirée en v1.98.1**, voir ci-dessous : elle visait le mauvais mécanisme.

---

## [v1.97.3] — 2026-09-10 — La synthèse fiscale chargeait toute la GED

### Corrigé
- **« Aide à la déclaration » dépassait 30 secondes et le navigateur abandonnait.** Le
  contributeur `ged-pieces` faisait un `SELECT` **sans clause** et triait ensuite en Python :
  sur la GED réelle — **66 000 documents, 125 Mo de texte extrait** — il chargeait tout le
  corpus *et son texte* en mémoire à chaque ouverture de l'écran. Deux fois, même : une pour
  les pièces, une pour remplir la liste des années.
- **Le filtre par année passe désormais en SQL**, et seules les colonnes utiles sont
  chargées (`load_only`). Le texte extrait ne suit plus les lignes — il n'a jamais servi ici,
  et il représentait l'essentiel du volume.
- **Le sélecteur d'années ne parcourt plus rien** : il propose les années récemment
  déclarables, plus celles confirmées à la main sur une pièce (un `DISTINCT` sur une colonne).

### Notes
- Le défaut a été **trouvé grâce à l'écran d'erreur ajouté en v1.97.2** : « timeout of
  30000ms exceeded » affiché à l'utilisateur, au lieu d'une page blanche. Sans cette cause à
  l'écran, il aurait fallu remonter aux logs — c'est exactement ce que cette version-là
  visait.
- Deux tests verrouillent la régression : `texte_extrait` ne doit pas être chargé, et la
  liste des années ne doit pas dépendre du volume du corpus.

---

## [v1.97.2] — 2026-09-09 — Un écran qui échoue doit dire pourquoi

### Corrigé
- **Plus de page blanche quand un écran ne charge pas.** « Aide à la déclaration » et
  l'onglet Nounou faisaient `return null` en cas d'échec : l'utilisateur voyait un écran
  **vide** et une alerte rouge **sans cause**, sans savoir s'il devait attendre, recharger
  ou signaler. Les deux affichent désormais **la cause remontée par le serveur** (ou le code
  HTTP) et un bouton **Réessayer**.
- Le cas le plus fréquent est d'ailleurs bénin et se règle seul : un backend **qui redémarre
  encore** juste après un déploiement. L'écran le dit maintenant.

### Notes
- Diagnostic de l'incident : l'API répondait **200 sur les trois routes** (backend direct,
  proxy `:3003`, domaine HTTPS) au moment du signalement — c'est l'absence de cause affichée
  qui a rendu la panne indéchiffrable, pas l'API. Un message d'erreur sur lequel on ne peut
  pas agir est un défaut à part entière.

---

## [v1.97.1] — 2026-09-09 — Correctif : l'onglet « Visites » restait sur « Chargement… »

### Corrigé
- **Colonnes `photo` et `photo_accord` absentes en base.** La table
  `emploi_domicile_intervenants` existait depuis la v1.93.0, et **`create_all` ne fait que
  `CREATE TABLE`** : ajouter une colonne à un modèle dont la table existe déjà ne l'ajoute
  pas. Il manquait les `ALTER TABLE … ADD COLUMN IF NOT EXISTS` dans les migrations à chaud.
  Conséquence : le premier `SELECT` échouait, l'onglet restait sur « Chargement… » et
  affichait « Liste indisponible ».

### Ajouté
- **Contrôle du schéma au démarrage.** Le backend compare désormais les colonnes déclarées
  dans les modèles à celles réellement présentes en base, et **journalise bruyamment** les
  manquantes. Il ne corrige rien — volontairement : ajouter une colonne à la volée masquerait
  l'oubli de migration au lieu de le signaler.

  Ce contrôle existe parce qu'**aucun test ne pouvait attraper ce défaut** : la suite tourne
  sous SQLite, où toutes les tables sont recréées à neuf, donc le schéma y est toujours juste.
  L'écart n'apparaît qu'en production — et il n'apparaissait qu'au premier appel, des heures
  plus tard. Il se voit maintenant **dans les logs du déploiement**, là où on regarde.

---

## [v1.97.0] — 2026-09-09 — La photo d'une fiche, et l'Administration réorganisable

### Ajouté
- **Portrait sur la fiche d'une personne suivie.** Trois entrées, comme demandé :
  **glisser-déposer** sur la vignette, **import** classique, et **appareil photo** — ce
  dernier via `<input capture>`, qui ouvre l'application photo *du système* et fonctionne
  partout, y compris par la route HTTP.
- **Et une quatrième quand le navigateur le permet** : un **aperçu dans la page** (« Prendre
  ici »), disponible uniquement par la route **HTTPS**. Il est proposé après test de
  `window.isSecureContext` — jamais supposé, puisque le même utilisateur bascule entre
  `https://ged.tclement.fr` et l'accès LAN direct selon qu'il est chez lui ou en VPN.
- **Case « ajoutée avec son accord »** : le portrait d'une personne identifiée n'est pas
  notre donnée. Elle reste sur le serveur, n'est pas indexée, et **part avec la fiche**.
- **Administration : les sections se déplacent aussi**, sur **deux colonnes**. Les blocs
  (Médical, Gouv, Appli Inter, Enfants, Sécurité) se glissent l'un devant l'autre par leur
  titre. Leur ordre n'était modifiable nulle part : c'est celui de leur première apparition
  dans la configuration, et le déplacement regroupe le tableau — aucune colonne
  « position de section » à inventer, donc rien à tenir cohérent.

### Notes
- **La photo est redimensionnée dans le navigateur avant l'envoi** : 5 Mo deviennent
  ~150 Ko. La fiche se remplit debout, pendant la visite, au bout d'un VPN sur données
  mobiles — c'est la différence entre un envoi qui aboutit et un envoi qu'on abandonne.
- **L'orientation EXIF est préservée** via `createImageBitmap(..., 'from-image')` : un
  redimensionnement par canvas la perd, et donne un portrait couché systématiquement.
- **Le HEIC des iPhone est refusé avec un message utile**, pas accepté en silence : un
  fichier enregistré mais illisible par le navigateur ne se découvrirait qu'en rouvrant la
  fiche.
- **Le portrait est stocké hors GED** (`storage/intervenants/`). L'indexer ferait remonter
  un visage dans les résultats de recherche et l'enverrait en extraction, enrichissement IA
  et embeddings — pour rien. Un test vérifie qu'aucun document n'est créé.
- **Supprimer supprime le fichier**, y compris quand c'est la fiche entière qu'on supprime.
  Une donnée personnelle qu'on croit effacée et qui reste sur le disque est le pire des deux
  mondes.
- **L'envoi est séparé de la saisie** : une photo qui échoue n'emporte jamais les champs
  déjà remplis.
- Dans Administration, **une carte et un bloc ne se marchent pas dessus** : la carte étant
  elle-même déplaçable, c'est elle qui part quand on la saisit. Et les cartes repassent sur
  une colonne à l'intérieur d'un bloc — celui-ci ne fait plus que la moitié de la largeur.

---

## [v1.96.0] — 2026-09-09 — Contrat enrichi, Administration réorganisable

### Ajouté
- **Le contrat couvre enfin ce qu'il doit couvrir** : modification par **avenant écrit**,
  obligation de **discrétion**, **suivi médical du salarié** (régulièrement absent de ces
  contrats — pas facultatif pour autant), remise du **bulletin de salaire**, et
  **régularisation annuelle** en année incomplète. Le titre nomme aussi la nature du
  contrat : un CDI qui ne se dit pas laisse planer un doute que personne n'a de raison
  d'avoir.
- **Bouton « Remplir un exemple »** : des valeurs plausibles pour voir le contrat rendu d'un
  coup. Il ne remplit que les champs **encore vides** — c'est justement quand le formulaire
  est à moitié rempli qu'on veut voir à quoi ça ressemble, et un bouton qui effacerait le
  travail serait un piège.
- **Sources officielles** en pied de l'onglet (service-public.fr, Légifrance, Pajemploi),
  servies par l'API plutôt que codées dans l'écran.
- **Nombre de mineurs autorisés par l'agrément** dans la fiche et sur la carte. Le champ
  existait en base et le contrat l'imprimait déjà, mais aucun écran ne le proposait : il
  restait toujours vide.
- **Administration : quatre colonnes et des cartes déplaçables.** Chaque carte se glisse à
  la place voulue, **y compris vers une autre section**. Des flèches ◄ ► font le même
  travail — le glisser-déposer HTML5 ne fonctionne pas au doigt, et cette application se
  consulte aussi au téléphone.

### Notes
- **Le contrat dit lui-même ce qu'il est** : il reprend la structure attendue mais **ne
  reproduit aucun modèle officiel**. Un document qui *aurait l'air* officiel sans l'être
  serait plus dangereux que celui qui l'annonce — même raisonnement que pour les barèmes en
  dur et pour la carte écartée.
- Les **articles sont numérotés automatiquement** : le gabarit varie selon le profil et le
  régime, et un décalage manuel produisait un contrat renvoyant à « l'article 7 » quand ce
  n'était plus le bon.
- L'exemple ne contient **aucun montant réglementaire**, et les champs qui engagent
  (assurances, contacts d'urgence) portent « à compléter » : un exemple oublié doit produire
  un contrat visiblement inachevé, pas un contrat faux qui a l'air juste.
- **Le contexte sécurisé dépend désormais de la route d'accès** : `https://ged.tclement.fr`
  (proxy TLS) en offre un, `http://192.168.42.83:3003` — toujours actif — non. Les helpers
  `uuid()` et `copierTexte()` restent obligatoires : ils tentent l'API moderne d'abord et
  retombent sinon, donc ils profitent du HTTPS tout seuls. Les boutons « Copier » se testent
  **par la route HTTP**, où le défaut est visible.

### Corrigé
- **ROADMAP réconciliée avec la réalité.** Plusieurs items étaient cochés « à faire » alors
  qu'ils étaient en production (résolution de case par questions, millésime daté, correction
  de la barre latérale). Un plan qui annonce « à faire » pour du fait fait perdre confiance
  dans tout le reste du document. Les deux morceaux réellement manquants de la phase 2 — la
  **photo** et les **champs chiffrés** — sont désormais marqués comme tels.

---

## [v1.95.0] — 2026-09-09 — Nounou : le contrat, calculé et téléchargeable

### Ajouté
- **Onglet « Contrat »** dans la fiche d'un intervenant. C'est le geste que ni les fiches ni
  les entretiens ne rendaient : **produire un document opposable**.
- **Un formulaire qui calcule, pas qui fait saisir.** Le salaire d'une assistante maternelle
  est *mensualisé* — lissé sur douze mois, identique en février comme en juillet. Demander
  directement le montant reviendrait à faire faire le calcul par l'utilisateur, et c'est là
  que les contrats se trompent. Chaque montant s'affiche **avec sa formule** :
  `(4,20 € × 40 h × 52 semaines) ÷ 12 = 728,00 € par mois`.
- **Les deux régimes, jamais devinés** : année complète (52 semaines, congés compris) ou
  incomplète (semaines réelles, congés **en plus**). Mêmes entrées, **140 € d'écart par
  mois** — d'où le choix laissé à l'utilisateur, et expliqué.
- **Contrat éditable puis exporté en PDF ou DOCX.** Le texte se relit et se corrige avant
  export ; **régénérer refuse d'écraser** une version amendée sans confirmation, et un
  contrat **signé** est protégé. Les champs vides sortent en **`[À COMPLÉTER]`**.
- **Barème emploi à domicile** dans les Paramètres (SMIC horaire, minimum garanti, date de
  vérification), et **« Nom et prénom »** dans Vos coordonnées, pour l'en-tête du contrat.

### Notes
- **Aucun montant réglementaire n'est livré en dur.** Ces montants changent chaque année, et
  un chiffre périmé aurait l'air juste. Sans barème saisi, les calculs fonctionnent : seuls
  les **contrôles de plancher** sont désactivés — et l'écran affiche alors une alerte disant
  que le contrôle **n'a pas eu lieu**, plutôt que de se taire. Un écran muet se lirait
  « tout va bien ».
- *Exception assumée* : le ratio **0,281 du SMIC** est écrit en dur avec sa source
  (art. D. 423-9 du CASF). C'est un **ratio inscrit dans la loi**, pas un prix : il ne bouge
  pas avec l'inflation.
- **Les indemnités ne sont pas mensualisées** : dues par jour d'accueil réel, elles sortent
  en *estimation* et le disent — les présenter comme un montant fixe promettrait ce qui
  n'est pas promis.
- **Les heures au-delà de 45 h entrent dans le lissé à leur taux majoré**, sinon le salaire
  est sous-évalué toute l'année sans que rien ne le signale.
- Le contrat est **pré-rempli depuis la fiche** (agrément, adresse) : retaper ce que
  l'application sait déjà est le meilleur moyen d'y glisser une coquille.

### Modifié
- **Un seul rendu PDF, partagé** : le CSS et l'assemblage HTML passent dans
  `export_service.rendre_pdf()`. Deux rendus séparés auraient divergé au premier ajustement
  de style — et l'écart ne se serait vu que sur le papier signé.

### Pas encore fait
- **Dépôt du contrat dans la GED** (la colonne est prête, l'action reste à câbler) et
  **annexes** (autorisations, engagement réciproque, fiche de renseignements).

---

## [v1.94.0] — 2026-09-09 — Fiche contact : prénom, appeler, y aller

### Ajouté
- **Prénom** saisissable à la création d'une fiche comme à son édition. Il existait en base
  depuis le début, mais aucun écran ne le proposait.
- **Téléphone cliquable** : l'OS ouvre son composeur — application Téléphone sur mobile,
  Skype ou Teams sur PC. Plus rien à recopier au moment où l'on veut simplement appeler.
- **« Y aller »** : sur Android, l'adresse part vers **votre** application de navigation
  (Maps, OsmAnd, Organic Maps…), au choix. Ailleurs, un bouton **« Copier l'adresse »**.
- **Section « Vos coordonnées »** dans les Paramètres (adresse, code postal, ville,
  téléphone, email) : saisies **une fois**, pour **renseigner des documents** — en-tête d'un
  contrat de travail, courrier, formulaire administratif. Elles restent en base locale.

### ❌ Écarté — la carte des intervenants
Un onglet « Carte » avait été demandé puis **retiré le jour même** : *« trop de données perso
qui fuient »*. La raison est inscrite en ROADMAP pour ne pas la redécouvrir :

- **le géocodage** n'a pas d'équivalent local — chaque résolution enverrait **le domicile
  d'une personne identifiée** à un service tiers, une adresse confiée pour un entretien ;
- **les tuiles** ne sont pas une requête ponctuelle mais un **flux continu**, qui révèle la
  zone regardée, le zoom et le rythme de consultation.

Une confirmation d'accès Internet couvre une action, pas un flux ; et un cache de géocodage
réduit le nombre d'envois sans supprimer le premier — celui qui contient l'adresse.

### Corrigé
- **Le bouton « Y aller » ne renvoie plus vers openstreetmap.org** là où `geo:` n'est pas
  supporté : ce repli envoyait l'adresse à un site tiers, exactement ce qu'on refuse par
  ailleurs. Un test verrouille désormais ce point pour tous les navigateurs.
- **Un numéro annoté n'est plus mal composé.** « 06 12 34 56 78 (après 18 h) » — ce qu'on
  écrit vraiment pendant un appel — produisait le lien `tel:061234567818` : les chiffres de
  l'annotation collés au numéro. Un mauvais numéro appelé est pire qu'un lien absent.
  *(Défaut trouvé par un test, pas à l'usage.)*

---

## [v1.93.1] — 2026-09-09 — Correctif : le backend ne démarrait plus

### Corrigé
- **`server_default` d'une colonne JSONB écrit comme une chaîne** (`"'{}'::jsonb"`) :
  SQLAlchemy ré-échappe les apostrophes, PostgreSQL reçoit `'''{}''::jsonb'` et refuse le
  `CREATE TABLE`. Le backend s'arrêtait au démarrage et le frontend rendait **502** — la
  v1.93.0 n'a jamais été servie.
- **Et l'autre moitié du même piège**, découverte en corrigeant la première : `text()` émet
  du **SQL brut**, donc un cast `::jsonb` part tel quel — et SQLite, sur laquelle tourne
  toute la suite de tests, ne sait pas le lire. La forme qui marche des deux côtés est
  `server_default=text("'{}'")` : PostgreSQL coerce le littéral vers le type de la colonne.

### Ajouté
- **Deux tests de garde** (`tests/test_modeles_server_default.py`) qui relisent les modèles
  et refusent ces deux formes. Ils ne testent pas un comportement mais une **écriture** :
  aucun test fonctionnel ne pouvait attraper le bug, puisqu'il n'existe que sous PostgreSQL
  et que la suite tourne sous SQLite. C'est le seul moyen de le voir avant le déploiement.

---

## [v1.93.0] — 2026-09-09 — Nounou : les visites, et une checklist par entretien

### Ajouté
- **Section « Visites et entretiens »** dans l'onglet Nounou : les personnes qu'on envisage
  d'employer, et les rencontres qu'on a avec elles. La liste montre ce qu'on vient y
  chercher — qui reste à appeler, qui on voit jeudi, et **quel agrément est expiré**.
- **Une personne = N entretiens** (appel, visite, seconde visite, point de suivi), chacun
  avec son rendez-vous, son statut de suivi, son impression générale et **sa propre
  checklist**.
- **Un second entretien peut reprendre les réponses du précédent** : on ne repose pas
  quarante questions, on met à jour ce qui a changé. L'entretien d'origine n'étant jamais
  modifié, l'écran marque **« a changé »** sur les avis qui ont bougé.
- **Création par le nom seul** : une fiche à moitié remplie pendant un premier appel vaut
  mieux qu'un formulaire qu'on renonce à valider. Le reste s'ajoute au fil des rencontres.
- **Les liens rangés dans « Administration → liens » remontent automatiquement** dans les
  sources officielles du module, dédoublonnés par URL et marqués « à vous ». Rien à
  ressaisir : ajouter un lien pertinent dans Administration le fait apparaître ici.

### Notes
- **La checklist appartient à l'ENTRETIEN, pas à la personne.** Le plan initial la rangeait
  sur la candidate ; c'est faux, et ça se voit dès le deuxième rendez-vous : certaines
  réponses changent, et les écraser ferait disparaître l'information la plus utile —
  **ce qui a bougé entre les deux visites**.
- **L'intervenant est la même ligne du premier appel à la fin du contrat** ; seul son statut
  évolue. Deux tables « candidates » et « salariées » obligeraient à ressaisir une identité
  déjà connue **au moment où l'on signe**.
- **Aucun bouton « Enregistrer »** : chaque réponse part seule, au fil de la saisie. L'écran
  se remplit debout, pendant la visite, souvent au bout d'un VPN sur données mobiles — perdre
  vingt réponses sur une coupure serait le scénario le plus probable et le plus coûteux.
- **L'impression générale (1 à 5) est séparée de la grille** : une checklist parfaitement
  remplie ne fait pas une bonne rencontre.
- Les questions portent désormais une **clé stable**, qui indexe les réponses. Une clé
  dérivée du texte se perdrait à la première reformulation ; une clé dérivée du rang se
  décalerait à la première insertion. Les deux effaceraient des réponses sans bruit.

### Détails techniques
- Nouvelles tables `emploi_domicile_intervenants` et `emploi_domicile_entretiens`, créées au
  démarrage du backend — **aucune action manuelle en base**.
- La suppression des entretiens avec leur fiche est **explicite** et non confiée au
  `ON DELETE CASCADE` : un test a montré que la cascade dépend des clés étrangères,
  désactivées sous SQLite — le comportement aurait différé entre les tests et la production.

---

## [v1.92.0] — 2026-09-09 — Devenir parent : l'onglet « Nounou » (savoir)

### Ajouté
- **Onglet « Nounou » dans « Devenir parent »**, à côté de Planning. Troisième geste du
  dossier, après *lire* (Ressources) et *se situer* (Planning) : **devenir particulier
  employeur**. Cette version couvre le **savoir** — elle ne touche rien et n'écrit rien.
- **Fiche « Quel guichet ? »**, en premier délibérément : tableau **lieu × âge × service** →
  **Pajemploi** (assistante maternelle chez elle, garde d'un enfant de moins de 6 ans chez
  vous) ou **CESU** (ménage, jardinage, soutien scolaire). Se tromper de guichet ne bloque
  rien : ça fait juste **perdre une aide**, sans que rien ne le signale. Avec les confusions
  classiques — CESU déclaratif ≠ CESU préfinancé, et **emploi direct / mandataire /
  prestataire**, qui décide si vous êtes employeur ou simple client.
- **Fiche « Qui doit quoi »** : cinq vis-à-vis employeur / salarié — avant le premier jour,
  au quotidien, la paie, les absences, la fin du contrat — puis **ce qui se prépare au
  contrat** et non au moment où ça arrive (la fin, les absences, l'année complète ou
  incomplète, les autorisations).
- **Fiche « Comparer les modes de garde »** : assistante maternelle, crèche, micro-crèche,
  MAM, garde à domicile, garde partagée.
- **Checklist d'entretien**, 9 groupes, du premier appel jusqu'à *« est-ce que je me vois lui
  confier mon enfant, tous les jours, pendant deux ans ? »*. **Chaque question porte son
  pourquoi** : sans lui elle se récite, avec lui elle s'adapte.
- **Capacités déclarées sur un dossier** (`dossiers_thematiques.modules`) : c'est le dossier
  qui déclare porter un module, avec son profil. Déclarable sur **n'importe quel** dossier.

### Notes
- **L'onglet n'est pas conditionné au slug du dossier.** Un `if slug == "devenir-parent"`
  aurait été à refaire dès le deuxième dossier concerné (« Employer chez soi », profil aide
  ménagère) — une dette contractée en sachant déjà quand on la paierait.
- **Le module s'appelle `emploi-domicile`, pas `nounou`** : « Nounou » n'est que le libellé
  de son premier profil. Assistante maternelle et aide ménagère relèvent de la **même
  convention collective** — même contrat, mêmes obligations ; seuls changent le lieu, le
  guichet et l'aide. Un test le vérifie : s'il tombait, l'architecture serait à revoir.
- **Aucun montant n'est écrit dans les fiches, et un test le vérifie.** Les barèmes changent
  chaque année : « indemnité d'entretien : X € » serait faux en janvier sans que rien ne le
  signale, et un contrat bâti dessus aurait l'air juste. Les fiches décrivent les
  **mécanismes**, portent leur date de vérification et **vieillissent visiblement**.
- **La checklist n'a pas de cases à cocher** : elle s'imprime et se remplit au stylo. Des
  cases qui oublieraient tout au changement de page seraient pires que rien — la saisie par
  candidate arrive en phase 2, avec sa table.
- **Le rendu est générique** : le serveur envoie des blocs typés, l'écran les rend sans
  connaître leur sujet. Ajouter une fiche ne touchera aucune ligne de frontend.

### 🔧 Étape applicative après mise à jour
- **Ouvrir « Devenir parent » et réinstaller le pré-rempli** pour que le dossier existant
  gagne la capacité — donc l'onglet. Le seed n'écrase rien et n'ajoute que ce qui manque.
  Un dossier créé après la mise à jour l'a d'emblée.

---

## [v1.91.0] — 2026-09-09 — Aide à la déclaration d'impôts : dans quelle case reporter quoi

### Ajouté
- **Administration gagne un onglet « Aide à la déclaration »**, qui répond à une seule
  question : *« j'ai payé ça — dans quelle case je le mets ? »*. Personne ne bloque sur le
  montant versé à sa nounou, il est sur les relevés Pajemploi ; on bloque sur **7GA ou 7GB**,
  sur l'aide perçue qui se reporte en **7DR**, et sur le fait que ces cases ne sont pas sur la
  2042 mais sur une annexe (**2042-RICI**) dont beaucoup ignorent l'existence.
- **L'écran est rangé comme le formulaire, pas comme les modules** — on remplit une déclaration
  en la descendant. Le module d'origine reste sur la ligne comme une provenance.
- **Résolution de case par questions** : une ligne peut s'afficher **sans case**, avec la
  question qui tranche (rang de l'enfant, type d'organisme). La réponse est mémorisée **pour
  l'année**, s'efface, et les lignes à trancher **remontent en tête** — c'est là qu'il y a
  quelque chose à faire.
- **Les pièces déjà indexées sont rassemblées** (garde d'enfant, services à la personne, dons) :
  ces papiers existent, ils sont dans la GED, et on les cherchait un par un chaque printemps.
  La **ligne compagne 7DR** est ajoutée d'office : oublier les aides perçues fausse la
  déclaration au premier euro.
- **Bouton « Dater » sur chaque pièce** : l'année déduite de la date du fichier se corrige. Les
  années trouvées **dans le texte déjà extrait** sont proposées, **chacune avec l'extrait qui
  la justifie** — voir *pourquoi* on propose 2025 est ce qui sépare une aide d'une devinette.
  L'année confirmée (`documents.annee_fiscale`) prime définitivement, et se retire.

### Notes
- **Aucun montant n'est calculé ni lu dans un document**, ni par l'IA ni par une expression
  régulière : un total mal lu sur une attestation est une erreur *indétectable*, recopiée telle
  quelle. L'écran dit **où**, l'utilisateur saisit **combien**.
- **Aucune règle de case ne vient de l'IA** : cases, formulaires et arbres de décision sont
  écrits en dur et **datés** (`services/fiscalite/millesime`). L'écran affiche « cases vérifiées
  le … » et **vieillit visiblement** au-delà d'un an — une case juste l'an dernier et fausse
  cette année serait recopiée sans hésiter.
- **Aucune sortie réseau**, y compris pour la datation : la date d'une attestation est dans
  l'attestation. Poser une confirmation de sortie Internet devant une lecture locale
  apprendrait qu'elle ne veut rien dire.
- **Ajouter un module fiscal ne touche aucune ligne d'interface** : l'onglet affiche ce qu'un
  registre de contributeurs lui rend. Un onglet écrit en dur serait devenu faux par omission au
  premier oubli — le pire état pour un écran fiscal, puisque rien n'y signale ce qui manque.
- **`LigneFiscale` refuse à la construction un montant sans source** : un chiffre non traçable
  ne peut pas atteindre l'écran, donc pas une déclaration.

### Corrigé
- **La barre latérale n'affichait « Administration » que si des liens externes existaient.**
  L'onglet fiscal aurait été livré et **invisible** pour une raison sans rapport avec lui.
  Condition passée à `adminCount > 0 || fiscaliteDispo` — leçon v1.84.3, déjà payée une fois.

### Documentation
- Plans de conception : [docs/plan-nounou.md](docs/plan-nounou.md) (module **emploi à domicile** —
  onglet « Nounou », contrat, CESU vs Pajemploi) et
  [docs/plan-aide-declaration-impots.md](docs/plan-aide-declaration-impots.md).
- `CLAUDE.md` : `navigator.mediaDevices` rejoint les API absentes en contexte non sécurisé —
  **un VPN chiffre le tunnel, il ne rend pas le contexte sécurisé**. Pour photographier depuis un
  téléphone : `<input type="file" accept="image/*" capture="environment">`.

---

## [v1.90.0] — 2026-09-07 — Emporter un événement du planning dans son propre agenda

### Ajouté
- **L'export est proposé au moment de l'ajout.** La modale ne se ferme plus d'un coup :
  elle confirme l'enregistrement et propose de télécharger l'événement au format `.ics`,
  prêt à importer dans Google Agenda, Outlook ou Apple Calendrier. C'est le seul moment où
  le geste a du sens — le proposer plus tard revient à ne pas le proposer.
- **Export d'UN SEUL événement** (`GET /api/dossiers/jalons/{id}.ics`) : après avoir noté un
  rendez-vous, on veut le mettre dans son agenda, pas y déverser soixante-sept repères de
  grossesse. Le fichier porte le **même `UID`** que dans l'export complet — si le planning
  entier a déjà été importé, réimporter l'événement seul **met à jour sa copie** au lieu
  d'en créer une seconde.
- **Bandeau « changements non exportés »** : le planning compte les événements ajoutés ou
  modifiés depuis le dernier export et propose de le refaire. L'agenda de l'utilisateur est
  une copie : sans ce rappel, un planning modifié cinq fois se décale en silence de l'agenda
  qui lui sert vraiment. Cocher un jalon ou écrire une note personnelle ne déclenche rien —
  ni l'un ni l'autre ne figure dans le `.ics`.
- **Les suppressions sont comptées à part, et dites comme telles** : un réimport `.ics`
  ajoute et met à jour, il n'efface rien. Le bandeau annonce donc qu'un événement retiré du
  planning doit être retiré à la main de l'agenda extérieur.

### Notes
- **Aucune donnée ne part vers un service extérieur** : ni lien « Ajouter à Google Agenda »
  (qui ferait transiter titre et date par une URL Google), ni abonnement par URL (qui
  supposerait d'exposer Matothèque sur Internet). Un fichier, téléchargé, que l'utilisateur
  dépose lui-même où il veut.
- L'export passe par un **vrai lien `<a download>`**, jamais par un téléchargement piloté en
  JavaScript : c'est la seule voie fiable quand l'application est servie en HTTP.

### Corrigé
- **Les surcharges de configuration fuyaient d'un test à l'autre** (`runtime_config` garde
  ses valeurs dans un dictionnaire de module) : un test qui réglait la date du terme la
  laissait en place pour tous les suivants, et un test vérifiant le comportement « sans
  terme » passait ou échouait selon son rang d'exécution. Remise à zéro automatique.

## [v1.89.0] — 2026-09-07 — Inscrire un vrai rendez-vous dans le planning, en une phrase

### Ajouté
- **Bouton « Ajouter un événement »**, en tête du planning et visible dans les DEUX vues.
  L'ajout existait déjà, mais derrière un `+` gris de 14 px posé dans l'en-tête de chaque
  mois de la vue Cartes — invisible, absent de la vue Calendrier, et il ne demandait qu'un
  titre. La modale demande maintenant tout ce qui fait un événement : date, créneau,
  catégorie, détail, échéance, lien.
- **Bouton IA « Remplir avec l'IA »** : on écrit « entretien prénatal à la maternité le
  vendredi 25 septembre de 13h à 14h », l'**IA locale** (Ollama) en tire le titre, la
  catégorie, la date et le créneau, et **remplit le formulaire**. Elle n'enregistre rien —
  un rendez-vous faux dans un agenda est pire qu'un rendez-vous absent, donc la validation
  reste humaine. `POST /api/dossiers/{ref}/jalons/analyser` (aucune écriture en base).
- **Bouton « Dater depuis ma note »** dans la fiche d'un jalon : une note du genre
  « rendez-vous pris le 25 septembre à 13h » reste sinon enfermée dans du texte, invisible
  dans le calendrier. Le bouton en sort la date et l'heure, et ouvre la modification pour
  confirmation. Le titre du jalon, lui, n'est jamais remplacé.
- **Les jalons peuvent porter une vraie date et un créneau** (`date_reelle`, `heure_debut`,
  `heure_fin` — migration `0008_jalon_date_reelle`). C'est la distinction qui manquait :
  le **repère** (« vers le 4ᵉ mois », posé au début de sa fenêtre, estompé) n'est pas le
  **rendez-vous pris** (à son jour, avec son heure). Le mois se déduit de la date — le
  formulaire ne le demande plus dès qu'une date est saisie, et déplacer un rendez-vous le
  range tout seul dans le bon mois.
- **Export iCalendar horodaté** : un créneau saisi sort en `VEVENT` daté et `TRANSP:OPAQUE`
  (il occupe l'agenda) ; les repères de période restent en journée entière et transparents.
  Heures écrites en **temps local flottant** (RFC 5545 §3.3.5) : 13h à la maternité reste
  13h dans l'agenda qui importe, quel que soit son fuseau. Sans heure de fin, une heure est
  comptée (un événement de durée nulle est rejeté par plusieurs agendas).
- **La vue Calendrier et l'export ne réclament plus la date du terme** dès qu'un rendez-vous
  est daté : celui-ci ne se calcule pas, il est connu.

### Corrigé
- **Les tests d'intégration du planning ne s'exécutaient plus** : la fixture `dossier`
  ouvrait le client httpx que chaque test rouvrait ensuite (`Cannot open a client instance
  more than once`) — 12 tests en échec, dont tout l'export iCalendar. La fixture ouvre
  désormais son propre client.

## [v1.88.0] — 2026-09-07 — Comparer sans avoir d'abord fabriqué un tableau Excel

### Ajouté
- **Le template Excel du Tableau comparatif devient FACULTATIF.** Jusqu'ici il était exigé par
  le front (`Sélectionnez un template Excel`) *et* par l'API (`template_id` obligatoire, 400 si
  la ligne 1 était vide) : pour comparer trois contrats d'assurance, il fallait d'abord
  fabriquer un classeur à la main. Trois façons d'obtenir les colonnes désormais, dans une
  étape **« Critères de comparaison »** : **l'IA les propose** (et on les corrige avant de
  lancer), **on les saisit** un par ligne, ou **on fournit un template** — le seul mode qui
  exige encore un fichier, puisque ce sont ses en-têtes qui font les colonnes. Sans rien
  fournir du tout, les critères sont déduits des documents au début du traitement
  (`POST /generate/compare/criteres`, et déduction en tâche de fond avec repli générique).
- **Le format de sortie se choisit APRÈS la génération** : `Excel` · `PDF` · `Word` ·
  `Markdown`, plus « Copier ». Les valeurs extraites sont conservées côté serveur, donc
  changer de format **ne relance jamais l'IA** — c'était le vrai coût, pas la mise en forme.
  Fini le téléchargement automatique du .xlsx imposé.
- **Le tableau s'affiche à l'écran** dès la fin de l'analyse, au lieu d'atterrir dans un
  fichier qu'il fallait ouvrir pour savoir ce qu'il contenait.
- **Synthèse IA des écarts** (activée par défaut) : le tableau dit *ce que contient* chaque
  contrat, pas *où ils diffèrent*. Une passe finale liste les différences concrètes, reprise
  dans les quatre formats.
- **Reprise après redémarrage** : `GET /generate/compare/resultat/{id}` et le téléchargement
  relisent `jobs.resultat` en base quand le cache mémoire a été perdu.

### Corrigé
- **🔴 `openpyxl` n'était déclaré NULLE PART** — ni dans `requirements.txt`, ni dans l'image
  (vérifié : `pip list` ne le connaît pas). Or tout le mode comparatif repose dessus. L'import
  étant fait dans un `try/except` silencieux, l'absence se manifestait en « Le template ne
  contient aucune colonne en ligne 1 » — un message qui accuse le fichier de l'utilisateur.
  La détection des champs `.xlsx` à l'upload de template était muette de la même façon.
  Dépendance ajoutée (`openpyxl==3.1.5`) : **une reconstruction de l'image est nécessaire**,
  un simple `docker compose pull` ne suffira pas.
- **Export Word du comparatif** : un vrai tableau Word, là où l'export DOCX générique aurait
  recraché les `| pipes |` du Markdown en texte brut (il ne sait pas rendre les tableaux).
- **Le nom du candidat n'apparaissait dans aucune colonne** du .xlsx (seules les valeurs des
  critères étaient écrites). Le classeur généré sans template porte désormais une première
  colonne « Candidat / Société ».

### Détail
- Orientation volontairement différente selon le format : le `.xlsx` garde la convention
  tableur (1 ligne = 1 candidat, triable/filtrable), tandis que `md`/`pdf`/`docx` transposent
  (1 ligne = 1 critère, 1 colonne = 1 candidat) — c'est ce sens-là qui se lit en portrait
  quand les critères sont nombreux et les candidats peu.

---

## [v1.87.0] — 2026-09-06 — Chercher dans 500 épisodes, et cesser d'être invisible au doigt

### Ajouté
- **Champ de recherche sur la liste des épisodes.** Un catalogue de 500 titres ne se parcourt
  pas, il se cherche. Filtre **local** (la liste est déjà chargée, rien ne repart sur le
  réseau), insensible à la casse **et aux accents** — personne ne compose les accents dans un
  champ de filtre. Le compte affiche « N sur M » quand un filtre est actif : sans ça, filtrer
  laisse croire que l'émission ne compte que douze épisodes.

### Corrigé — audit smartphone / tablette
- **Cinq composants n'exposaient leurs actions qu'au survol.** Sur un écran tactile il n'y a
  pas de survol : ces boutons étaient **définitivement invisibles** (FileCard, FileExplorer,
  GroupBuilder, PromptEditor, TemplateUpload). C'est la même faute que le bouton « Diffuser »
  de la v1.84.3, sous une autre forme : une commande masquée par une condition que l'utilisateur
  ne peut pas satisfaire. Le repli déjà employé ailleurs est généralisé — visible par défaut,
  révélé au survol seulement à partir de `md`.
- **La barre d'action des Doublons était fixée à `left-52`**, soit la largeur de la barre
  latérale — or celle-ci n'occupe la mise en page qu'à partir de `md` ; en dessous c'est un
  tiroir hors-champ. Sur un écran de 375 px, la barre démarrait donc à 208 px du bord.
- **Le calendrier du planning écrasait sept colonnes dans 375 px** (~47 px par case : un titre
  de jalon y tenait en deux lettres). Défilement horizontal en dessous de 34 rem, **inchangé**
  sur grand écran où le conteneur dépasse cette largeur.
- **Les notifications** pouvaient déborder par la gauche sur téléphone (384 px de large sur un
  écran de 375). Bornées à l'écran.

### Documenté
- **[docs/plan-ged-dossiers.md](docs/plan-ged-dossiers.md)** — plan en trois lots pour rendre les
  Dossiers trouvables depuis la recherche GED, jusqu'à la proposition d'épisodes de podcast.
  Rien n'est codé ; les trois refus structurants sont écrits d'avance.

---

## [v1.86.0] — 2026-09-06 — Trier les épisodes, et les avoir tous

### Ajouté
- **Tri des épisodes** dans le panneau de diffusion : du plus récent (défaut, pour suivre une
  émission) ou du plus ancien (pour en reprendre une depuis le début). Le nombre d'épisodes
  est affiché à côté. Un épisode sans date part à la fin **dans les deux sens**, plutôt que
  de sauter d'un bout à l'autre de la liste selon le tri.

### Corrigé
- **La liste était plafonnée à 30 épisodes** (et le parseur à 40 avant elle), sur des émissions
  qui en comptent plus de 200. Le tri croissant aurait donc donné un **ordre juste sur un
  extrait faux** : le « plus ancien » affiché aurait été le 30ᵉ en partant de la fin, pas le
  premier épisode. `parse_feed` / `fetch_flux` prennent désormais un `max_items` ; la veille
  garde son plafond de 40 (elle ne veut que les nouveautés), la liste des épisodes lit tout
  le catalogue. *Le tri a été l'occasion de trouver le défaut, il ne l'a pas causé : la liste
  était déjà tronquée sans le dire.*

---

## [v1.85.0] — 2026-09-06 — Matothèque sait retrouver le flux d'un podcast

### Le problème trouvé en regardant les données
`flux_url` de « La Matrescence » valait `https://www.deezer.com/search/La%20Matrescence…` —
**une page de recherche Deezer, pas un flux RSS.** « Voir les épisodes » ne pouvait donc
qu'échouer, en annonçant un « format illisible » qui envoie chercher un problème de réseau là
où il n'y a qu'un mauvais champ. L'import avait rempli le champ avec un lien de plateforme.
Trois autres ressources ont la même maladie (Spotify, Apple Podcasts).

### Ajouté
- **« Chercher le flux pour moi »** — interroge l'annuaire Apple Podcasts, qui est l'index où
  les éditeurs déclarent leur flux, et renvoie les candidats avec leur nom, leur auteur et
  leur nombre d'épisodes. **Sortie Internet sur clic, annoncée avant : seuls le titre et
  l'auteur du podcast sortent** — aucun document, aucun tag, aucun identifiant de la GED.
  Rien n'est écrit : **l'utilisateur choisit**, parce que plusieurs émissions portent le même
  nom (« Le Nid », « Père ») et que trancher à sa place mettrait le mauvais flux en base
  sans qu'il le sache. Route `POST /dossiers/ressources/{id}/chercher-flux` — POST comme
  `episodes`, pour qu'un préchargement ne puisse pas déclencher un appel sortant.
- **Garde-fou « ceci n'est pas un flux »** : Spotify, Deezer, Apple Podcasts, YouTube et
  consorts servent une page d'écoute. L'adresse est désormais signalée **avant** l'échec,
  à la saisie comme sur une valeur déjà en base. Averti, jamais bloqué : un éditeur peut
  héberger son flux où il veut, et c'est la lecture réelle qui tranche.

### Changé
- **L'URL du flux est visible et modifiable depuis le panneau « Diffuser ».** Elle n'était
  affichée nulle part une fois enregistrée : pour la corriger il fallait deviner qu'elle se
  trouvait dans le formulaire d'édition de la fiche.

---

## [v1.84.3] — 2026-09-06 — Un bouton absent ne s'explique pas

Deux fonctions livrées en 1.84.0 étaient présentes mais **invisibles**, chacune pour une
raison différente. Dans les deux cas, l'écran laissait croire à une absence.

### Corrigé
- **Le bouton « Diffuser » ne s'affichait pour aucun podcast.** Il était conditionné à
  `flux_url`, et **aucune des ressources du dossier « Devenir parent » n'en porte** — le seed
  n'en pose pas une seule. Résultat : une fonction livrée, testée, déployée… et introuvable.
  Le bouton s'affiche désormais pour **tout podcast** ; quand le flux manque, le panneau le dit
  et **propose de saisir l'URL sur place** (enregistrement en base, aucune sortie réseau).
  *Leçon générale : masquer une commande faute de donnée transforme un champ vide en
  fonctionnalité manquante. Mieux vaut la montrer et expliquer ce qu'il lui faut.*
- **Le champ « Jeton Home Assistant » semblait vide alors que le jeton était bien en base.**
  Le backend ne renvoie jamais un secret — c'est voulu — mais l'UI n'affichait pas pour autant
  qu'il était **défini**. On lisait donc « rien n'est enregistré ». Le drapeau `defini`, déjà
  renvoyé par `/system/config`, est maintenant exploité : mention verte « jeton enregistré
  (chiffré) » et invite « laisse vide pour le conserver ». Mécanisme générique
  (`secretsDefinis`), réutilisable pour les six autres secrets qui ont le même défaut.

---

## [v1.84.0] — 2026-09-06 — Écouter un podcast sur une enceinte de la maison

> Les trois lots de `docs/plan-podcast-diffusion.md`, livrés ensemble parce qu'ils ne valent
> rien séparément. **Toujours pas de lecteur intégré** : Matothèque catalogue, elle ne rejoue
> pas. On n'écoute pas un podcast devant sa GED.

### Lot 1 — l'URL du flux
- **`ressources.flux_url`** (migration `0007`), saisissable pour les podcasts. Distincte de
  `url`, qui pointe la page de l'émission : c'est le **flux** qui porte les épisodes et leur
  audio. À ne pas confondre avec la table `flux_rss`, qui abonne un **dossier** à une veille —
  les réunir ferait déverser les épisodes de chaque podcast catalogué dans les nouveautés.

### Lot 2 — les épisodes
- **Le parseur RSS extrait enfin l'`<enclosure>`.** Il servait la veille, qui n'a que faire du
  média attaché, et le jetait donc. Or un podcast **est** un flux RSS dont chaque item porte son
  audio. Les deux dialectes sont couverts (RSS 2.0 `<enclosure>`, Atom `<link rel="enclosure">`),
  la durée `itunes:duration` est lue en secondes comme en `hh:mm:ss`, et une valeur illisible ne
  fait pas tomber la lecture.
- **`POST /api/dossiers/ressources/{id}/episodes`** — en POST délibérément : ce n'est pas une
  lecture de notre base mais un appel sortant, et un préchargement ne doit pas le déclencher.
  Seuls les items **portant un audio** sont rendus : un flux mixte ne doit pas proposer de
  « diffuser » une page web.

### Lot 3 — la diffusion
- **`services/maison_service` + `/api/maison/{enceintes,diffuser}`** : liste les `media_player`
  de **Home Assistant** (LAN) et envoie l'audio sur celui qu'on choisit
  (`media_player.play_media`). Les enceintes hors ligne sont montrées **grisées** plutôt
  qu'omises — leur absence ferait croire qu'elles n'existent pas.
- **Bouton `Cast`** sur la fiche d'un podcast qui a un flux, panneau d'épisodes, sélecteur
  d'enceinte. Ce qui sort est annoncé **avant** le clic, comme pour la veille : seule l'URL du
  flux part, et l'audio va de l'éditeur à l'enceinte sans passer par Matothèque.
- **Paramètres › Maison — diffusion** : URL de Home Assistant + jeton, chiffré en base.

### Ce que l'écran dit, et qu'il aurait été facile de taire
Un jeton de longue durée Home Assistant donne accès à **toute son API**, pas seulement aux
enceintes. C'est une limite de HA, pas un choix de notre part — l'écran le dit et suggère un
utilisateur dédié, plutôt que de laisser croire à une portée restreinte.

---

## [v1.83.1] — 2026-09-06 — Une section repliée est cachée, plus démontée

### Corrigé
- `CollapsibleSection` retirait son contenu du DOM au repli : **Ctrl+F ne le trouvait plus**, et
  un formulaire à moitié rempli était **perdu**. Il est désormais caché par `hidden`, donc absent
  de l'affichage et de l'arbre d'accessibilité, mais présent dans le DOM.
- Porte de sortie `demonterSiReplie`, posée sur la seule section qui en a besoin : garder monté,
  c'est aussi **monter les effets**, et `AuditActivity` charge 300 lignes à l'affichage dans une
  section fermée par défaut. Sans ça, deux requêtes à chaque visite de la page Logs.
- Défaut signalé par la session `_modele`. Son exemple principal (`SettingsPage`) n'était pas
  concerné pour Ctrl+F : la page est en maître-détail, les autres sections n'existent pas du tout.

---

## [v1.83.0] — 2026-09-06 — Le résumé IA persiste, s'édite, et s'enregistre seul

### Ajouté
- **`ressources.resume_ia`** (migration `0006`) : la proposition ne vivait qu'en mémoire du
  navigateur — un rechargement l'effaçait et il fallait refaire tourner le modèle.
- **Édition sur place, enregistrée seule** 800 ms après la dernière frappe, avec l'état affiché :
  « modification en cours », coche verte « enregistré », message rouge si l'écriture échoue.
- Colonne **séparée de `note`**, délibérément : la note est ce que l'utilisateur assume, le
  résumé une suggestion qu'il garde, corrige ou promeut. « Supprimer » efface aussi en base.

---

## [v1.82.0] — 2026-09-06 — Antivirus : les fichiers concernés, nommés

### Ajouté
- Chaque état actionnable (**infecté**, **non examiné**, **antivirus éteint**) liste les fichiers
  concernés, triés par taille, avec la **signature ClamAV** pour les infectés. Un compteur seul
  ne permet pas d'agir : « 3 infectés » ne dit ni lesquels, ni où.

### Clarifié
- **« Désactivé » n'est pas une quarantaine, et il n'y en a aucune.** Matothèque ne déplace ni ne
  supprime aucun fichier : un document infecté est refusé à l'indexation et marqué en erreur, le
  fichier reste sur le partage. La seule quarantaine de l'application est celle des **doublons**.

---

## [v1.81.1] — 2026-09-06 — Antivirus : ce que ClamAV ne PEUT PAS scanner

### Ajouté
- **La limite INSTREAM est affichée, et la population au-dessus est comptée.** ClamAV refuse de
  scanner au-delà de **25 Mo** (défaut de l'image ; aucun `clamd.conf` n'est monté). Le tableau
  de bord dit donc combien de documents dépassent ce seuil — **calculé sur la taille**, donc sans
  relire un seul fichier. C'est la seule réponse instantanée à « qu'est-ce qui m'échappe ? ».
- Réglage `CLAMAV_STREAM_MAX_MO` (défaut 25), à aligner si l'on change `StreamMaxLength` côté
  conteneur.

### Répond à une vraie question
« L'état des 66 000 documents en `inconnu` va-t-il se mettre à jour ? » — **Non.** Rien ne
repasse sur l'existant, et re-scanner 66 000 fichiers (NAS compris) coûterait des jours pour un
bénéfice faible. Mais la question qui compte — *lesquels ne peuvent de toute façon pas être
examinés ?* — a maintenant une réponse immédiate, sans la moindre lecture disque.

### Documentation
- `docs/plan-podcast-diffusion.md` — plan en trois lots pour écouter un podcast sur une enceinte
  de la maison via Home Assistant, avec ce qui reste **hors périmètre** et pourquoi.

---

## [v1.81.0] — 2026-09-06 — Matothèque sait maintenant compléter ses propres liens

### Ajouté
- **Bouton « Compléter N liens manquants »** dans un dossier, visible seulement s'il y a
  quelque chose à compléter. Il **n'appelle rien sur le réseau** : il ouvre l'IA internet avec
  la liste des titres déjà rédigée, l'IA **locale** en fait un prompt, et on l'envoie où l'on
  veut. Même mécanique que les prompts livrés avec « Mon bébé », mais appliquée aux ressources
  du dossier courant. Les prompts IA sont exclus (ils n'ont pas vocation à avoir une URL), et la
  demande est plafonnée à 25 titres par lot.

### Corrigé — sans quoi le bouton n'aurait servi à rien
- **L'import ignorait une ressource déjà présente**, donc l'URL retrouvée pour « La Matrescence »
  était jetée par le dédoublonnage. Il **complète** désormais une ressource dépourvue d'URL au
  lieu de l'écarter. C'était le chaînon manquant.
- ⚠️ **Jamais d'écrasement.** Auteur et note ne sont complétés que s'ils sont **vides** : ce qui
  a été saisi à la main prime sur ce que rapporte une IA. Sans cette règle, un import écraserait
  silencieusement un travail de curation.
- Le message de retour distingue **ajoutées** / **complétées** / **déjà présentes** — annoncer
  « 0 ajoutée » après avoir renseigné 12 liens donnerait l'impression que rien ne s'est passé.
- 3 tests, dont celui qui vérifie qu'un auteur saisi survit à un import contradictoire.

---

## [v1.80.0] — 2026-09-06 — Antivirus : le tableau de bord dit ce qui n'a PAS été examiné

### Ajouté
- **Section « Antivirus » dans les Paramètres.** Un tableau de bord qui n'afficherait que
  « service : OK » ne dirait rien d'utile : ce qui compte n'est pas que `clamd` réponde, c'est
  **combien de documents sont passés sans être regardés**, et lesquels.
- **Trois populations, jamais confondues** : `sain` (examiné, rien trouvé — le seul état qui
  affirme quelque chose), `non_scanne` (trop gros ou service muet : **indexé sans être
  examiné**), `inconnu` (indexé avant la v1.79.0, quand l'état n'était pas enregistré).
  Un bandeau compte explicitement ceux sur lesquels l'antivirus n'affirme rien.
- **Liste des plus gros non examinés**, triés par taille : la limite de ClamAV se franchit par
  le haut, c'est exactement là que se trouvaient les fichiers qui échappaient au scan.
- Nouvel endpoint `GET /api/system/antivirus`.

### Note
Pas encore d'action « re-scanner » : elle demande de récupérer chaque fichier, NAS compris, et
de le repasser dans le pipeline. C'est **dit dans l'écran** plutôt que laissé deviner.

---

## [v1.79.0] — 2026-09-06 — Antivirus : « pas pu être scanné » n'est plus « sain »

### Corrigé — les plus gros fichiers étaient les moins protégés
- `clamav_service` renvoyait **`(True, None)`** pour un fichier examiné et propre **comme** pour
  un fichier qu'il n'avait **pas pu** examiner — trop gros pour la limite `INSTREAM` de `clamd`,
  ou `clamd` injoignable. L'appelant ne pouvait pas les distinguer, l'information était perdue à
  l'indexation, et **plus un fichier était gros, moins il était protégé** : il suffisait de le
  rembourrer au-delà de `StreamMaxLength` pour qu'il soit réputé propre.
- `scan_file()` rend désormais un **état** en plus du verdict : `sain` | `infecte` |
  `non_scanne` | `desactive`. La **dégradation gracieuse est conservée** — un fichier non
  examiné est toujours indexé, la sécurité ne doit pas casser le pipeline — mais on ne le fait
  plus passer pour propre.
- **Nouvelle colonne `documents.antivirus`** (migration `0005`), avec un index partiel sur les
  seuls états à réexaminer : les documents jamais examinés sont **retrouvables**, donc
  re-scannables. Les documents antérieurs restent à `NULL`, ce qui est la vérité — on ignore
  dans quel état ils ont été scannés, et c'est distinct de `non_scanne`, qui est un constat.
- « Éteint » et « en panne » ont deux états distincts : ils ne se soignent pas de la même façon.
- 6 tests (`test_clamav_etat.py`), dont celui qui dit l'essentiel : `etat != SAIN` quand le
  fichier dépasse la limite.

### Origine
Défaut relevé par la session **AIGUILLEUR** en lisant notre code, et vérifié avant correction.
Reste à faire (ROADMAP) : exposer le filtre « jamais examinés » dans la GED et une action de
re-scan — la donnée est là, l'écran ne l'est pas encore.

---

## [v1.78.4] — 2026-09-06 — Un podcast n'ouvre plus une recherche Google

### Modifié
- **Le repli d'un podcast pointe sur Deezer** et non plus sur une recherche Google : on cherche
  à **écouter**, pas à lire des pages.

### Mais ce n'est qu'un pansement
La cause réelle : **73 des 95 ressources de « Devenir parent » n'ont pas d'URL** (17 podcasts,
21 livres, 7 chaînes…). Sans URL, `lienSource()` ne peut fabriquer qu'une **recherche** — aucun
lien ne mènera « au site » tant qu'elle manque. Renseigner les vraies URLs demande de les
vérifier en ligne : à faire sur confirmation.

### Non fait — et pourquoi pas l'API Deezer
Un lecteur intégré via Deezer exigerait un **compte**, des **identifiants d'application à
stocker**, un SDK propriétaire et un abonnement pour la lecture complète — et l'historique
d'écoute partirait chez eux. Or **un podcast EST un flux RSS**, avec l'audio en `<enclosure>`,
et Matothèque sait déjà lire du RSS. Le lecteur naturel tient en trois pièces : stocker l'URL du
flux, lister les épisodes à la demande (sortie réseau confirmée), jouer avec une balise
`<audio>`. Aucun compte, aucun jeton. Cadré en ROADMAP.

---

## [v1.78.3] — 2026-09-06 — IA internet : le dossier cible se déduit d'où l'on vient

### Modifié
- **`?dossier=<slug>` pré-sélectionne le dossier cible** de l'étape 2. Quand on arrive depuis un
  dossier, c'est presque toujours là qu'on veut reverser la réponse : le laisser vide obligeait
  à rechoisir ce qu'on venait de quitter — et à se tromper un jour sur deux. Le bouton
  « Trouver des flux avec l'IA » transmet donc le dossier en même temps que le besoin.
- **Les sous-dossiers fonctionnent aussi.** `GET /dossiers` ne rend que les **racines** : le slug
  d'un sous-dossier n'y figure pas, le `<select>` aurait affiché du vide et l'import aurait
  atterri ailleurs. Son titre est maintenant chargé à la volée et ajouté aux options ; un slug
  introuvable ne présélectionne rien plutôt que de désigner le mauvais dossier.

---

## [v1.78.2] — 2026-09-06 — Export ICS : le pliage débordait sur les lignes accentuées

### Corrigé
- **Une ligne de l'export réel faisait 77 octets** au lieu des 75 de la RFC 5545. Le pliage
  parcourait les **octets** et devait rattraper les coupes au milieu d'un caractère
  multi-octets — ce rattrapage débordait. Il parcourt maintenant les **caractères** en comptant
  leurs octets : le dépassement devient impossible par construction.
- Trouvé en testant l'export **sur la production**, pas en relisant le code. Le test qui l'aurait
  attrapé existait déjà (`test_le_seed_complet_s_exporte`) mais n'a jamais pu tourner ici — les
  dépendances backend ne s'installent pas hors conteneur. Il aurait échoué en CI.

---

## [v1.78.1] — 2026-09-06 — Dossiers : la page respire en largeur, plus en hauteur

### Modifié
- **La page d'un dossier passe de `max-w-4xl` à `max-w-7xl`**, comme les Paramètres. Elle porte
  des **grilles** (ressources, sous-dossiers, jalons), pas un texte suivi : en 896 px, un écran
  1080p laissait ~500 px de vide de chaque côté et empilait tout en hauteur. La **description
  garde sa largeur de lecture** (`max-w-3xl`) — une ligne de 1200 px se lit mal.
- **Planning : jusqu'à 5 colonnes** sur grand écran (3 auparavant, quel que soit l'écran) et
  gouttières resserrées.
- **Le bouton « Ajouter à ce mois » quitte la grille** pour l'en-tête du mois. Il occupait une
  tuile par mois — **23 tuiles de vide** sur un planning complet, soit plusieurs écrans de
  défilement pour rien. La saisie s'ouvre sous l'en-tête et ne prend de la place que le temps
  qu'on écrive.

### Note
Les autres pages (Dossiers, Doublons, Liens, Logs, Administration, Réorganiser) sont encore en
`max-w-4xl`. Elles portent aussi des listes et gagneraient au même traitement — **non modifiées
ici**, pour ne pas changer d'un bloc la mise en page de six écrans sans les avoir regardés un
par un.

### Décidé
- **Abonnement au calendrier : abandonné.** Cible visée = Google Agenda, ce qui imposerait une
  URL publique (c'est un serveur Google qui lit, pas le navigateur — le VPN n'y change rien), et
  Google ne relit une URL `.ics` que toutes les 8 à 24 h. L'export manuel, avec son `UID` stable,
  est plus rapide et n'expose rien. Analyse conservée en ROADMAP.

---

## [v1.78.0] — 2026-09-06 — Veille : une sortie quand la liste de flux est vide

### Ajouté
- **« Trouver des flux avec l'IA »** dans le panneau de veille quand aucun flux n'est abonné :
  plutôt qu'un constat, une sortie. Le bouton **n'appelle rien sur le réseau** — il ouvre la page
  IA internet avec le **besoin pré-rempli** (thème du dossier, exigence d'URL de flux exacte et
  vérifiée, fréquence, éditeur). L'IA **locale** rédige le prompt ; c'est l'utilisateur qui
  l'envoie, où il veut, et qui rapporte la réponse par Import IA.
- **`?besoin=` sur la page IA internet** : un appelant peut y amener avec la demande déjà écrite.
  **Pré-remplie, pas envoyée** — on relit et on corrige avant de lancer quoi que ce soit.

### Non fait, délibérément
- **Des flux proposés d'office pour « Devenir parent ».** Les quatre de « Mon bébé » ont été
  **vérifiés en ligne** avant d'entrer dans le seed. Je ne peux pas vérifier de nouvelles URLs
  sans sortie réseau, et livrer des flux non vérifiés produirait des erreurs dès la première
  utilisation. À faire sur confirmation : vérification, puis ajout.

### Note — le 100 % local tient ici sans AIGUILLEUR
La page IA internet n'appelle **rien**. Aucune donnée ne peut fuir parce que **rien n'est
envoyé** : la garantie est structurelle, pas déclarative. Le jour où AIGUILLEUR aura sa
passerelle Internet, le risque se déplacera vers le **contenu du prompt** — chiffrer le
transport ne protège de rien si le prompt porte un nom ou une date de terme. Les trois points à
trancher avant sont en ROADMAP.

---

## [v1.77.0] — 2026-09-06 — Planning : couleurs cohérentes et export iCalendar

### Ajouté
- **Export `.ics`** du rétroplanning, à importer dans n'importe quel agenda. Deux choix qui
  comptent : des événements **journée entière** (aucun de ces jalons n'a d'horaire, en inventer
  un ferait croire à un rendez-vous pris) et un **`UID` stable** — réimporter **met à jour** au
  lieu de dupliquer, c'est la différence entre un export utilisable deux fois et un export qui
  pollue l'agenda dès la seconde. Les jalons sans date propre portent la mention « (période) »
  et l'expliquent dans leur description.
- Le bouton n'apparaît **que si une date de terme est saisie** : sans elle, rien n'a de date à
  exporter, et un fichier vide vaudrait moins qu'une absence de bouton.

### Modifié
- **Les filtres portent enfin la couleur de leur catégorie**, la même que dans le calendrier.
  Avant, on cochait « Médical » sans savoir quelles pastilles allaient disparaître : le filtre
  et la grille parlaient deux langues.
- **Le calendrier affiche l'icône de la catégorie** (stéthoscope, mairie, valise…) à la place
  de la pastille ronde, dans sa couleur. La distinction date exacte / période est conservée par
  l'opacité, et l'infobulle nomme la catégorie et le caractère approximatif.

### Notes techniques
- Le téléchargement passe par un **vrai lien** vers l'API, pas par un blob piloté en JavaScript :
  seule voie fiable quand l'application est servie en HTTP.
- Pliage des lignes ICS à **75 octets** et non 75 caractères (un « é » en pèse deux, et un repli
  au mauvais endroit casse le fichier chez certains clients), échappement RFC 5545, CRLF.
  5 tests couvrent le refus sans terme, la journée entière, l'`UID`, l'échappement et l'export
  complet des 67 jalons.
- **Abonnement au calendrier** (URL à s'abonner plutôt que fichier) : **non fait**, cadré en
  ROADMAP. Deux corrections au passage — AIGUILLEUR est une passerelle d'inférence IA et n'a
  aucun rôle ici ; et le risque n'est pas « le reste de Matothèque » mais le calendrier lui-même,
  qu'une URL d'abonnement expose en continu pendant des mois.

---

## [v1.76.2] — 2026-09-06 — Le lien vers les Paramètres pointait sur une route inexistante

### Corrigé
- **`/parametres` n'existe pas, la route est `/settings`.** Les deux liens du planning
  (« Saisir la date du terme », et l'invitation de la vue calendrier) menaient donc à la page
  d'accueil. Signalé à l'usage, sur la production.
- **Le lien profond ouvre maintenant la bonne section.** `SettingsPage` lit `?section=<id>` et
  déplie directement la carte demandée ; sans ça le paramètre était décoratif et l'utilisateur
  était déposé sur le tableau de bord, à retrouver la bonne carte parmi treize. Un identifiant
  inconnu est ignoré plutôt que d'ouvrir une section vide.

---

## [v1.76.1] — 2026-09-06 — `keep_alive` : plus aucun chemin ne peut renvoyer la chaîne

### Corrigé
- **La garde s'applique aussi à la valeur d'environnement.** Le correctif de la v1.74.0 ne
  couvrait que le modèle épinglé ; `OLLAMA_KEEP_ALIVE=-1` dans un `.env` aurait rejoué le
  même HTTP 400 par un autre chemin. `-1`, `"-1s"` et `"-1"` se ressemblent à l'œil et ne
  font pas du tout la même chose : on retire le piège plutôt que de compter sur la vigilance.
- **`embed()` et `warm()` envoyaient encore la valeur brute**, contournant la garde. Les six
  points d'envoi passent désormais tous par `_keep_alive_for()`.
- Tests étendus (11 cas), qui vérifient le **type** autant que la valeur.

### Note — l'origine, mesurée
La session **AIGUILLEUR** a capturé 41 h de trafic (04→06/09) : **2 652 refus HTTP 400**,
soit la totalité de nos appels vers `llama3.1:latest`, et `Qwythos-9B` devenu cheval de trait
par accident (1 412 appels). Elle attribuait la valeur à une saisie dans notre base ; c'est
inexact — `ollama_keep_alive` n'est exposé ni dans `runtime_config` ni dans `ConfigUpdate`,
donc aucune UI ne peut l'écrire. La cause était bien du **code** (`_keep_alive_for`), et sa
sélectivité le prouve : seuls les appels au modèle épinglé partaient en 400, les autres
portaient `30m`. Le correctif est en v1.74.0 — **et n'est toujours pas déployé**.

---

## [v1.76.0] — 2026-09-06 — Bandeau « une nouvelle version est en ligne »

### Ajouté
- **Bandeau de mise à jour** : un onglet resté ouvert tourne indéfiniment sur le bundle
  d'hier, sans aucune raison de recharger. Il est maintenant prévenu, et un clic recharge.
  **Jamais de rechargement automatique** — il jetterait une fiche en cours d'édition ou un
  rapport en train de se générer. Masquable, mais il revient au sondage suivant : le fait de
  tourner sur une version périmée, lui, ne disparaît pas.
- **Deux signaux surveillés, parce qu'ils ne bougent pas ensemble** : la version du backend
  (`/api/version`) et le **nom du bundle d'entrée** lu dans `index.html`. Le second est le
  seul qui attrape un frontend rebuild **sans** changement de version — cas réel quand on
  republie le tag `latest`. Sondage toutes les 5 min et au retour sur l'onglet.

### Notes
- Mécanisme calqué sur celui de **FOULÉE** (`ui-version.js`), adapté à une SPA buildée
  séparément : elle compare à un `<meta app-version>` rendu par le serveur, impossible ici
  faute de rendu serveur — d'où la lecture du bundle dans le DOM, qui dit exactement ce que
  CET onglet exécute.
- `location.reload()` suffit : les bundles Vite sont déjà hashés et servis `immutable`, et
  notre nginx sert `index.html` en `no-cache, must-revalidate`. Pas de service worker
  (l'application est servie en HTTP, donc hors contexte sécurisé).

### Outillage
- **`scripts/verifier-deploiement.ps1`** — répond aux trois questions qui font foi : le
  registre porte-t-il le tag ? **`latest` pointe-t-il sur CE build** ? la prod sert-elle cette
  version ? Ne modifie rien, sort en erreur tant que ce n'est pas vrai.
  **Pourquoi, alors qu'il y a un bandeau ?** Parce qu'un détecteur de nouvelle version ne peut
  pas détecter l'**absence** de nouvelle version : quand rien n'a été publié, le bandeau ne
  s'affiche pas, et son silence se lit « je suis à jour ». Il donne une fausse confiance
  exactement là où l'alerte serait la plus utile. *(Point structurel dû à la session FOULÉE.)*
- `scripts/check-image-ready.ps1` marqué **obsolète** : il visait GHCR et le NAS, deux chemins
  abandonnés.

### Documentation
- `CLAUDE.md` § Déploiement : **`docker compose pull` ne fabrique rien.** Si `build-push.ps1`
  n'a pas tourné, le tag `latest` pointe encore sur l'ancien build et le déploiement « réussit »
  sans rien changer (vécu le 06/09 : pull + up + restart impeccables, et toujours `1.73.0`).
  Le seul verdict qui compte est la sortie de `/api/version`.

---

## [v1.75.0] — 2026-09-06 — Barre latérale : l'arborescence des dossiers

### Ajouté
- **Les dossiers thématiques et leurs sous-dossiers dans la barre latérale**, sous « Dossiers ».
  Deux niveaux dépliables : les racines sont chargées au montage, les sous-dossiers **à la
  demande** — charger le détail de chaque dossier d'emblée ferait N requêtes pour un menu
  qu'on n'ouvrira peut-être pas. État déplié mémorisé entre les visites.
- **Mise à jour dynamique** : les pages qui créent ou suppriment un dossier émettent un
  événement (`utils/evenements`), la barre latérale l'écoute et relit — y compris les branches
  déjà ouvertes, pour qu'un sous-dossier créé à l'instant apparaisse sans replier/redéplier
  son parent. Les pages n'ont pas à connaître la barre latérale, et rien à défaire si l'une
  des deux disparaît.

### Détails d'usage
- Le **mot** « Dossiers » reste un lien vers la liste ; seul le **chevron** déplie. Mélanger
  les deux gestes sur la même zone est le défaut classique de ces menus.
- Le chevron d'un dossier n'apparaît que s'il a réellement des sous-dossiers (`nb_sous_dossiers`).
- Titres tronqués avec l'intitulé complet en infobulle : la colonne fait 208 px.

---

## [v1.74.1] — 2026-09-06 — Planning : l'agenda dit son âge et sait se relire

### Ajouté
- **Bouton « Actualiser »** dans l'en-tête du planning, avec l'**âge des données** à côté
  (« à l'instant », « il y a 12 min »…). Un agenda est un instantané ; le libellé vieillit
  tout seul à l'écran, sinon il resterait figé sur « à l'instant » — précisément le mensonge
  qu'on veut supprimer.
- **Relecture automatique au retour sur l'onglet**, si les données ont plus d'une minute.
  Assez pour rattraper une modification faite ailleurs (autre onglet, autre poste), pas assez
  pour marteler l'API à chaque aller-retour.
- **Rechargement silencieux** : la vue n'est plus démontée. La fiche ouverte le reste, le
  défilement ne saute pas, seul le bouton tourne. Les rechargements qui suivent un ajout, une
  suppression ou l'installation du seed passent aussi en silencieux — plus de clignotement.

### Notes
- Un rechargement redemande **tout ce dont l'agenda dépend** : les jalons, leur suivi, **et la
  date du terme** (relue en base par le backend à chaque requête). Changer le terme dans les
  Paramètres depuis un autre onglet est donc bien répercuté par ce bouton.
- Le planning n'a **qu'une source** aujourd'hui : `GET /api/dossiers/{slug}/planning`. Il n'y a
  pas d'agrégation de calendriers externes à réinterroger — si c'est le besoin, c'est un
  chantier distinct (cf. ROADMAP).

---

## [v1.74.0] — 2026-09-06 — Dossiers : rétroplanning, vue calendrier, et un `-1` qui coûtait 9,5 % du GPU

### Corrigé — en production, invisible depuis au moins le 04/09
- **`_keep_alive_for()` renvoyait la chaîne `"-1"`, pas l'entier.** Ollama attend une durée Go
  (« 30m », « -1s ») ou un **nombre de secondes** ; `"-1"` n'est ni l'un ni l'autre et part en
  **HTTP 400** (`time: missing unit in duration "-1"`) en 1 ms. Mesuré par la capture E0
  d'AIGUILLEUR sur la prod : **488 refus en 7 h 30, 9,5 % du trafic de la carte**.
  Personne ne le voyait — le refus est instantané, le repli « même famille » prenait le relais,
  l'utilisateur obtenait sa classification. Sauf que **l'enrichissement ne tournait jamais sur
  `llama3.1`**, et que la chaîne de repli finissait par charger un modèle de 41 Gio dont le
  débordement en RAM faisait évincer par Ollama… le `llama3.1` épinglé que ce code protège.
  **Le correctif censé aider JARVIS lui coûtait ses 61 s de latence vocale.** Test de
  régression `tests/test_ollama_keep_alive.py`, qui vérifie le **type** autant que la valeur.

### Ajouté
- **Vue calendrier** (bascule « Cartes / Calendrier ») : une grille mensuelle façon agenda,
  navigation mois par mois, bouton « Aujourd'hui », jour courant surligné. Les deux vues
  répondent à deux questions différentes — « qu'y a-t-il à faire à cette période » et
  « qu'est-ce qui tombe ce mois-ci » — et un clic ouvre la même fiche dans les deux.
- **Datation des jalons, avec sa qualité assumée** : un jalon qui porte des **semaines
  d'aménorrhée** est daté au jour près (`terme - (41 - SA) semaines`, le terme étant à 41 SA
  par convention française) ; les autres sont posés au début de leur période et affichés avec
  une **pastille creuse**. Prétendre à une date exacte ferait croire à un rendez-vous là où il
  n'y a qu'une fenêtre. L'API expose `date_prevue` et `date_precise`.
- **Onglet « Planning »** dans la page d'un dossier thématique, à côté des ressources.
  Un mois = une section, un jalon = une **carte cliquable** ; le clic ouvre la fiche, où
  vivent les options : cocher, annoter, modifier, ouvrir le lien officiel, retirer. La carte
  reste pauvre (titre, échéance, état) — 67 entrées deviennent illisibles si on met le détail
  dessus.
- **Table `jalons`** (migration `0004_jalons`). Le temps est repéré par **un seul entier
  signé** : `-9 … -1` = 1ᵉʳ … 9ᵉ mois de grossesse, `0 … 36` = âge de l'enfant en mois. La
  fenêtre du mois `m` va de `terme + m mois` à `terme + (m+1) mois` — **la même formule des
  deux côtés de la naissance**, en mois calendaires (le 31 mars moins un mois tombe le 28 ou
  le 29 février, pas le 3 mars).
- **Rétroplanning « Devenir parent » livré : 67 jalons**, 41 avant la naissance et 26 sur les
  trois premières années, dont 28 marqués obligatoires. Médical (7 examens prénataux,
  3 échographies, entretien prénatal précoce, dépistages, calendrier vaccinal), administratif
  (déclaration de grossesse, reconnaissance anticipée, déclaration de naissance, PAJE),
  congés (maternité, paternité et son préavis d'un mois), mode de garde, matériel,
  préparation, et repères de développement.
- **Suivi personnel** : `fait`, `fait_le`, `note_perso` sur la ligne du jalon. Cocher horodate,
  **décocher efface l'horodatage** — une date de réalisation qui survit au décochage est un
  mensonge silencieux. Un seed rejoué n'y touche jamais.
- **Paramètres › Dossiers — Parents** : saisie de la **date du terme** (`parents_date_terme`).
  C'est l'ancre de tout le calcul.
- **Filtres** par catégorie et « reste à faire », barre d'avancement, repère visuel du **mois
  en cours**, et ajout d'un jalon directement dans son mois.

### Notes
- **Sans date de terme, le planning reste consultable** : les mois s'affichent par leur rang
  (« 5ᵉ mois de grossesse ») sans dates. Une page qui refuse de s'ouvrir tant qu'on n'a pas
  saisi une date ne sert à personne qui vient d'abord voir de quoi il retourne. Une date
  illisible en base dégrade l'affichage, elle ne le casse pas.
- **Le contenu ne remplace ni un avis médical ni les textes officiels** — l'avertissement est
  servi par l'API avec le planning, jamais séparable de lui. Les échéances réglementaires
  portent leur formulation exacte (« avant la fin de la 14ᵉ semaine ») : le mois seul ne dit
  pas une date limite opposable.
- Un dossier installé avant cette version n'a pas ses jalons : l'onglet propose de **rejouer
  le seed**, qui est idempotent.
- 17 tests (`test_dossiers_planning.py`), dont l'arithmétique des fins de mois et la
  non-régression du suivi personnel lors d'une réinstallation.

---

## [v1.73.0] — 2026-09-04 — Prewarm du modèle de rapport activable/désactivable depuis l'UI (GPU partagé)

### Ajouté
- **Interrupteur « Garder le modèle de rapport chaud »** dans Paramètres (près de la concurrence worker) —
  active/désactive le **prewarm** à chaud (config `prewarm_enabled`, relue par le worker à chaque cycle,
  sans redémarrage). Sur un **GPU partagé** (assistant vocal JARVIS, FOULEE…), le **désactiver** rend la
  VRAM aux autres à la demande — pertinent quand le modèle de rapport est petit (rechargement à froid
  rapide). Le défaut vient de l'env `OLLAMA_PREWARM_ENABLED`.
- Complément du réglage **Modèles par usage › Rapport** : router un rapport vers un modèle qui **tient dans
  la carte** (ex. `ministral-3:14b`, 8,5 Gio) au lieu de Qwen3.6-35B (40 Gio, déborde) — voir note VRAM.

## [v1.72.1] — 2026-09-04 — Fix : keep_alive:-1 sur llama3.1 (ne plus casser le verrou GPU de JARVIS)

### Corrigé
- **Matothèque cassait le verrou `keep_alive` de JARVIS (Home Assistant)** sur l'Ollama **partagé**.
  `keep_alive` d'Ollama est un attribut du *chargement en cours*, réécrit à chaque requête (le dernier
  appelant gagne) ; en envoyant `keep_alive=30m` sur **llama3.1** (le modèle épinglé partagé), Matothèque
  écrasait le `-1` posé par JARVIS → la commande vocale suivante repayait le chargement (mesuré, note VRAM
  PC-GAME 04/09). **Fix** : Matothèque envoie désormais **`keep_alive:-1` uniquement sur le modèle épinglé**
  (`ollama_pinned_model`, défaut `llama3.1:latest`) ; les autres modèles gardent le défaut. Aucun
  `OLLAMA_KEEP_ALIVE` global (interdit : épinglerait les gros modèles → éviction sur 16 Go).

## [v1.72.0] — 2026-09-04 — Maintenance : mettre l'IA en pause / l'arrêter (libérer Ollama)

### Ajouté
- **Bouton « Traitement IA (Ollama) » dans Paramètres › Maintenance** — pour **libérer Ollama** au
  profit d'un autre usage (ex. projet FOULEE) sans toucher à la console :
  - **Mettre en pause** : le worker cesse de réclamer les tâches IA (enrichissement, analyse, vision,
    embeddings) ; celles en cours se terminent. La synchro/réorganisation (sans IA) continue.
  - **Arrêter** : pause + **annule les tâches IA en cours** → Ollama libéré tout de suite (elles
    repasseront plus tard).
  - **Reprendre** : redémarre le traitement. Badge d'état « Actif / En pause ».
- Drapeau `ia_pause` (config à chaud) relu par le worker toutes les ~10 s ; endpoints
  `GET /system/ia/status` et `POST /system/ia/pause`.

## [v1.71.1] — 2026-09-04 — Veille : flux plus robustes (retry sur 404/5xx transitoires, en-têtes YouTube)

### Corrigé
- **Flux YouTube « HTTP 404 » sporadiques** : YouTube renvoie par intermittence un 404 sur ses flux
  `videos.xml` (l'URL est pourtant valide). `fetch_flux` **retente désormais jusqu'à 3 fois** sur les
  statuts transitoires (404/429/5xx) avec un petit backoff, et envoie des en-têtes plus complets
  (`Accept` de flux + cookie de consentement Google) → un flux valide n'affiche plus une fausse erreur.

## [v1.71.0] — 2026-09-04 — Dossiers : glisser-déposer une carte vers un (sous-)dossier

### Ajouté
- **Glisser-déposer** des ressources : une **poignée** (⠿) sur chaque carte permet de la **glisser**
  et de la **déposer** sur un **sous-dossier** (surligné en vert pendant le drag, « Déposer ici ») ou
  sur le **dossier parent** dans le fil d'Ariane. Complète le bouton 📁 « Déplacer » (sélecteur) déjà
  présent — pratique notamment pour ranger les inclassables dans un sous-dossier dédié.

## [v1.70.0] — 2026-09-03 — Dossiers : déplacer une ressource d'un (sous-)dossier à l'autre

### Ajouté
- **Déplacer une ressource vers un autre dossier de la même famille** — bouton 📁 sur chaque ressource :
  un sélecteur propose **toute la famille** (dossier racine + tous ses sous-dossiers, indentés), la
  ressource part en fin de destination. Idéal pour ranger un item promu depuis la veille (arrivé « Sans
  groupe » dans la racine) vers le bon sous-dossier d'âge (« 5-10 ans »…).
- Endpoints `GET /dossiers/{ref}/cibles-deplacement` (la famille, sauf le dossier courant) et
  `POST /dossiers/ressources/{id}/deplacer`.

## [v1.69.0] — 2026-09-03 — Veille RSS : sortie réseau confirmée (100 % local certifié) + flux « Mon bébé » par défaut

### Sécurité / conception
- **Sortie Internet de la veille alignée sur la garantie « 100 % local ».** Plutôt qu'un service séparé
  (piste écartée : incohérente — vérif modèles/HF sortent déjà du même process, et le cœur doit joindre
  Ollama sur l'hôte), la veille est **branchée sur le mécanisme existant** « Demandes Mise à jour internet » :
  - « Rafraîchir la veille » devient une **action réseau confirmée** — un encart certifie, **avant** tout
    téléchargement, que **seules les URLs des flux ajoutés** sont contactées (téléchargement **entrant**),
    et qu'**aucun** document, tag, résumé, chemin ni nom de fichier n'est envoyé. Jamais de fetch automatique.
  - la veille est **recensée dans Paramètres › Demandes Mise à jour internet** (traçabilité centralisée).

### Ajouté
- **Flux « Mon bébé » par défaut dans le seed** — 4 flux **vérifiés en ligne** (HTTP 200 + flux valide) :
  mpedia.fr (AFPA/pédiatres), La Maison des Maternelles (vidéos YouTube), Réseau Sécurité Naissance
  (actualités + agenda). Abonnés au dossier racine à l'installation du seed (idempotent, aucun téléchargement).

## [v1.68.0] — 2026-09-03 — Dossiers : page « Assistant IA internet » (boucle prompt → IA web → import, 100 % local)

### Ajouté
- **Page « IA internet »** (accessible depuis Dossiers) — le pont assumé entre le local et une IA web,
  **sans que l'application ne sorte du réseau** :
  1. **Décris ton besoin** → l'IA **locale** (Ollama, même template que « Discuter avec l'IA ») te
     rédige un **prompt prêt à copier** (rendu tableau markdown, anti-invention d'URL), avec bouton *Copier*.
  2. Tu le colles dans une vraie IA web (Claude, ChatGPT, Perplexity) — **c'est TOI qui sors**, pas l'app.
  3. **Tu ramènes la réponse** : collée ici, analysée en local (**Import IA**), puis ajoutée en masse
     aux ressources d'un **dossier cible** (aperçu à cocher, dédup URL/titre).
- Route `dossiers/ia-internet` + lien « IA internet » dans l'en-tête des Dossiers.

### Conception
- **100 % local** : cette page n'appelle **aucun** service externe (chat = Ollama local ; analyse =
  Import IA local). La sortie Internet reste à la main de l'utilisateur (copier/coller), jamais de l'app.

## [v1.67.0] — 2026-09-03 — Dossiers : bouton « Résumé IA » par ressource (IA locale, anti-invention)

### Ajouté
- **Résumé IA par ressource** — un bouton ✨ demande à l'**IA LOCALE** un court résumé (2-3 phrases),
  affiché comme **proposition** : on l'**enregistre dans la note**, on le **copie** ou on l'**ignore**
  (jamais écrit d'office). Deux régimes :
  - **condensation** si la ressource porte déjà du texte (`contenu`, ou une note longue) → sûr, l'IA
    ne fait que raccourcir un texte fourni ;
  - **description** si l'on n'a que le titre/auteur → l'IA décrit d'après ses connaissances, avec
    consigne stricte : dire « Ressource non identifiée avec certitude » **plutôt qu'inventer** un
    synopsis, des dates ou des noms.
- Endpoint `POST /dossiers/ressources/{id}/resume` (propose, n'enregistre rien).

### Note
- L'IA locale n'a **aucun accès web** : pour le vrai synopsis, le clic sur la ressource ouvre déjà
  la source (Babelio, Allociné…). Le résumé IA est un complément, pas une recherche en ligne.

## [v1.66.0] — 2026-09-03 — Dossiers : veille RSS (flux → nouveautés → promotion en ressource)

### Ajouté
- **Veille RSS par dossier** — un dossier peut s'**abonner à des flux RSS/Atom** (blog, chaîne
  YouTube, podcast, revue…). Les nouveautés arrivent dans une **liste de veille** ; on lit, puis on
  **promeut** en ressource permanente ce qui mérite d'être gardé, ou on écarte le reste.
  Panneau « Veille RSS » repliable en tête de la page dossier (badge « à lire »).
- **Parseur RSS/Atom sans dépendance** (`services/rss_service`, xml.etree) : RSS 2.0, RSS 1.0/RDF et
  Atom ; nettoyage HTML du résumé, dates RFC 822 / ISO 8601, dédup par `guid` (repli sur le lien).
- Endpoints : `…/flux` (CRUD abonnements), `…/veille/refresh` (récupère les nouveautés),
  `…/veille` (liste), `…/veille/{id}/lu` · `/promouvoir` · suppression, `…/veille/lu-tout`.

### Sécurité / conception
- **100 % local, sortie réseau CONFIRMÉE** : aucun polling en tâche de fond. Le téléchargement des
  flux ne part QUE sur clic explicite du bouton « Rafraîchir la veille » — comme un test de service
  ou un pull de modèle. Robuste flux par flux (un flux en erreur n'interrompt pas les autres).

## [v1.65.1] — 2026-09-03 — Dossiers : sections pliables + tags cliquables

### Ajouté
- **Sections pliables/dépliables** dans une page dossier — **repliées par défaut** à l'ouverture :
  l'en-tête de groupe devient un bouton avec chevron, un clic déplie/replie. On voit d'abord la
  structure (les groupes), on déplie ce qui intéresse — utile sur un dossier riche (« Mon bébé »…).
- **Tags cliquables** : un clic sur `#tag` filtre le dossier sur ce mot-clé. Un filtre actif
  (recherche, type, langue, favoris) **force l'ouverture** des sections concernées — un tag « ouvre »
  donc la section où il apparaît, au lieu de rester masqué derrière un repli.

## [v1.65.0] — 2026-09-03 — Dossiers : Import IA (coller une réponse) + import/export CSV

### Ajouté
- **Import IA** — le pont entre la recherche et l'app : tu **colles la réponse d'une IA web**
  (tableau markdown de sources), et **l'IA LOCALE (Ollama) la PARSE** en ressources structurées
  (titre, type, URL, note, tags) → **aperçu à valider** (coche/décoche) → **ajout en masse**.
  L'IA locale ne fait qu'**extraire** ce qui est collé (aucune URL inventée). Idempotent (dédup URL/titre).
  Endpoints `POST /dossiers/importer/parse` (aperçu, rien en base) et `POST /dossiers/{ref}/ressources/import`.
- **Import CSV** : charger un fichier CSV (`titre, auteur, type, url, note, groupe, tags`) → même aperçu → ajout.
- **Export CSV** : télécharger les ressources d'un dossier en CSV (BOM UTF-8, tags séparés par « | »).

## [v1.64.2] — 2026-09-03 — Dossiers : chaque ressource cliquable (lien direct ou recherche ciblée)

### Ajouté
- **Toute ressource est désormais cliquable** pour ouvrir sa source. Si elle a une **URL**, lien
  direct (↗). Sinon, une **recherche CIBLÉE selon le type** (icône 🔍), sans URL inventée :
  **livre/BD → Babelio** (description/résumé), **film/doc/série → Allociné** (synopsis),
  **chaîne/vidéo → YouTube**, **étude/rapport → Google Scholar**, le reste → recherche web.

## [v1.64.1] — 2026-09-05 — `keep_alive: "-1"` : 9,5 % des appels IA refusés en silence

### Corrigé
- **Une chaîne sans unité n'est pas une durée pour Ollama.** `OLLAMA_KEEP_ALIVE=-1` produisait
  `"keep_alive": "-1"`, refusé en **HTTP 400** (`time: missing unit in duration "-1"`) en 1 ms.
  `_keep_alive()` normalise désormais au seul endroit qui envoie la valeur : une durée sans unité
  devient l'entier de secondes qu'Ollama accepte (`-1` = indéfiniment), une valeur vide retombe
  sur le défaut. Test de régression : `tests/test_ollama_keep_alive.py`.

### Ce que ça cassait, et que personne ne voyait
Mesuré par la **capture E0 d'AIGUILLEUR** sur la **production** (192.168.42.83), 05/09/2026 :
**488 requêtes refusées en 7 h 30**, soit **9,5 % du trafic** de la carte. La séquence, répétée
488 fois : deux appels à `llama3.1:latest` refusés en 1 ms, puis repli « même famille » sur un
autre modèle qui, lui, répond. Donc :

- l'enrichissement (classification documentaire) **n'a jamais tourné sur le modèle configuré** ;
- la chaîne de repli allait jusqu'à **Qwen3.6-35B (41 Gio)**, qui déborde en RAM système ;
- Ollama évinçait alors le modèle épinglé des autres projets de la maison — **les 61 s de latence
  vocale de JARVIS viennent de là**.

Rien n'échouait visiblement : le 400 revenait en 1 ms, le repli fonctionnait, l'utilisateur
obtenait sa classification. **Aucun code de retour d'Ollama n'était regardé.**

### ⚠️ À faire côté production (hors dépôt)
Le correctif rend la valeur *valide* — il ne la rend pas *souhaitable*. `-1` normalisé signifie
**épingler le modèle indéfiniment**, exactement ce qu'il ne faut pas sur un GPU partagé avec
FOULÉE et JARVIS. Remettre `OLLAMA_KEEP_ALIVE=30m` (ou retirer la variable) dans
`/opt/docflow/.env` sur le LXC, et redéployer.

---

## [v1.64.1] — 2026-09-03 — 🔴 Fix : la synchro NAS effaçait l'enrichissement (hash non vérifié)

### Corrigé
- **La synchronisation NAS ré-extrayait des fichiers au contenu INCHANGÉ** (dont la seule DATE avait
  bougé : sauvegarde, restore, `touch`, heure d'été…), **effaçant leur enrichissement IA** (catégorie,
  tags, résumé) — c'est ce qui a fait bondir « Relancer l'IA » de ~150 à **1226** en une synchro.
  Cause : `extraction.process_file` traitait tout fichier au même chemin comme une « nouvelle version »
  (suppression de `metadonnees_ia` + statut `extracted`) **sans jamais comparer l'ancien et le nouveau
  hash**. **Correctif** : si le hash est identique, on **n'ré-extrait plus** (on rafraîchit juste la
  date stockée). Le texte des documents n'était pas perdu ; l'enrichissement se répare en relançant l'IA.
  Audit complet : `docs/audit-relance-ia-compteur.md`.

## [v1.64.0] — 2026-09-05 — AIGUILLEUR : Matothèque déclare son intention
## [v1.64.0] — 2026-09-03 — Dossiers hiérarchiques + « Mon bébé » (par tranche d'âge) + page d'aide

### Ajouté
- **Sous-dossiers (hiérarchie)** : un dossier peut désormais contenir des **sous-dossiers**
  (ex. « Mon bébé » → « 0-1 an », « 1-2 ans »…). Colonne `parent_id` (auto-référence, migration
  au démarrage), endpoints (créer un sous-dossier via `parent`, liste des racines, détail avec
  **fil d'Ariane** + sous-dossiers), suppression **en cascade**. Les dossiers plats existants sont
  inchangés (racines).
- **Seed « Mon bébé »** — hiérarchique : 6 sous-dossiers d'âge (**0-1 · 1-2 · 2-5 · 5-10 · 10-15 ·
  15-18 ans**), chacun livré avec **un prompt de recherche ciblé** sur les besoins de l'âge (sommeil,
  alimentation, langage, écrans, puberté, sexualité…), à copier dans une IA web puis reporter les
  sources. Install/complète idempotent (par slug + URL/titre).
- **Page d'aide « Aide — Prompts »** (accessible depuis Dossiers) : une bibliothèque d'exemples de
  prompts **copiables** — bibliographie sur un sujet, par tranche d'âge, recentrer, sources primaires,
  transformer en plan, vérifier des liens, trouver les lacunes.
- UI : cartes de sous-dossiers navigables + « Nouveau sous-dossier », compteur de sous-dossiers.

## [v1.63.0] — 2026-09-03 — Dossiers : texte intégral des ressources (prompts copiables)

### Ajouté
- **Champ `contenu`** sur les ressources : texte long INTÉGRAL, pour les cas où la ressource
  *est* le contenu au lieu de pointer vers lui — prompt à copier, extrait, citation, mode
  d'emploi. `note` reste la phrase de présentation affichée en liste ; `contenu` se déplie.
  Colonne nullable (migration Alembic `0003_ressource_contenu` + ALTER idempotent au démarrage
  dans `database.py`, puisque `create_all` ne fait que CREATE TABLE).
- **Bloc dépliable avec bouton « Copier »** dans la page dossier, replié par défaut — un seul
  prompt de 40 lignes noierait la liste. La copie passe par `utils/clipboard.copierTexte`,
  obligatoire ici : `navigator.clipboard` est absent quand l'application est servie en HTTP.
- **Champ texte long dans le formulaire** d'ajout et d'édition de ressource, et **recherche
  plein texte étendue au contenu** — on retrouve un prompt par une phrase qu'il contient.
- **Dossier « Devenir parent » complété** : 91 ressources. La section « Prompts IA » passe de
  3 résumés à **5 entrées à texte intégral** — prompt principal (bibliographie large), variante A
  (creuser la paternité), variante B (exigence scientifique), variante C (plan de contenu) et une
  fiche méthode en quatre règles. Description du dossier enrichie (les trois familles de livres,
  les trois titres à lire en priorité, le rappel que rien ne remplace un avis médical).
- **4 tests supplémentaires** (26 au total sur le module), dont l'aller-retour d'un texte
  multiligne accentué et la présence effective de la clause anti-invention dans le prompt livré.

### Corrigé
- **`installer_seed` ignorait `contenu`** : les prompts du seed arrivaient en base sans leur
  texte, donc vides et inutilisables. Trouvé par `test_prompts_du_seed_portent_leur_texte`.

## [v1.62.0] — 2026-09-03 — Dossiers thématiques (veille par sujet)

### Ajouté
- **Nouveau module « Dossiers »** (`/dossiers`) : veille documentaire par sujet. Un dossier
  rassemble des **ressources externes** — podcasts, chaînes, documentaires, émissions, films,
  séries, livres, BD, articles, études, rapports, associations, prompts IA — décrites par leur
  URL, leur type, leur langue et une **note** disant ce qu'elles apportent de spécifique.
  À ne pas confondre avec **Liens**, qui relie des *documents indexés* entre eux, ni avec la
  **GED**, qui indexe des *fichiers* : un dossier vit hors du système de fichiers.
- **Page dynamique par dossier** (`/dossiers/:slug`) : sections dans l'ordre du dossier, filtres
  par type / langue / essentiels et recherche plein texte (titre, auteur, note, tags). Ajout,
  édition, mise en favori, archivage et suppression de ressources depuis la page.
- **Dossier pré-rempli « Devenir parent »** (~90 ressources : maternité, paternité, matrescence,
  1000 premiers jours, sources institutionnelles et prompts de recherche), installable d'un clic
  depuis la liste des dossiers. Installation **idempotente** : relancée, elle n'ajoute que les
  ressources absentes et ne restaure jamais ce qui a été modifié ou supprimé à la main.
- **API `/api/dossiers`** : CRUD dossiers (adressables par UUID **ou par slug**, d'où les URLs
  lisibles), CRUD ressources, `GET /dossiers/types` (types reconnus + seeds disponibles) et
  `POST /dossiers/seed/{cle}`. Tables `dossiers_thematiques` et `ressources`, migration Alembic
  `0002_dossiers`.
- **22 tests d'intégration** (`backend/tests/test_dossiers_router.py`), dont l'idempotence du seed
  et l'ordre des sections.

### Détail d'implémentation
- **Ordre des sections** : les ressources sont triées par `position` seule, **pas** par `groupe` —
  un `ORDER BY groupe` classait les sections par ordre alphabétique alors que leur succession
  porte une progression voulue (Podcasts → YouTube → Documentaires → Livres → Sources primaires).
  L'ordre des groupes est dérivé de leur première apparition. Index `(dossier_id, position)`.
  Défaut trouvé par le test `test_groupes_dans_l_ordre_d_insertion`, corrigé avant livraison.
- **Filtrage côté client** : un dossier de veille tient dans la centaine d'entrées, le détail sert
  tout d'un coup — pas d'aller-retour réseau à chaque clic sur un filtre.
- `type` et `langue` sont **sans contrainte CHECK** en base (comme `document_links.type_lien`) :
  ajouter un type ne demande pas de migration, la liste de référence vit dans
  `routers/dossiers.TYPES_RESSOURCE` et est servie au front par `/dossiers/types`.

### Corrigé
- **Sidebar** : l'item actif reconnaît désormais les **sous-routes** — `/dossiers/devenir-parent`
  surligne « Dossiers », au lieu d'exiger l'égalité stricte du chemin (`/` reste exclu de la règle).

## [v1.61.0] — 2026-09-03 — Chat robuste si le modèle a été supprimé + avertissement

### Corrigé
- **« Discussion libre » affichait « IA injoignable » alors qu'Ollama était vert** : le chat utilisait
  le modèle configuré **tel quel**. Si ce modèle avait été **supprimé côté Ollama** (config périmée),
  la génération plantait — alors que le simple ping `/api/tags` (pastille du header) réussissait.
  Le chat **valide/résout désormais le modèle avant de streamer** (`_resoudre_modele(…, "chat")`,
  généralisé depuis les rapports) → **bascule automatique sur un modèle texte réellement installé**
  + trace dans les logs. Plus de « IA injoignable » à cause d'un modèle disparu.

### Ajouté
- **Avertissement dans Paramètres → Services & modèles IA** quand le **modèle par défaut** configuré
  n'est **plus installé** : bandeau ambre « … n'est plus installé — l'IA bascule sur un modèle
  présent ; choisis-en un installé ». (Répond à « pourquoi propose-t-il un modèle absent ? ».)

## [v1.60.4] — 2026-08-27 — Bouton « Rafraîchir la page » dans le header

### Ajouté
- **Bouton rafraîchir** (icône ⟳) dans le header, à côté de la bascule de thème (soleil/lune) :
  recharge la page d'un clic, sans passer par le menu du navigateur.

## [v1.60.3] — 2026-08-27 — Boutons « Copier » réparés en HTTP + projet passerelle visible

### Corrigé
- **Boutons « Copier » qui ne faisaient rien en HTTP** (jeton passerelle, message « claude projet »,
  chemins GED, commande HF, rapport…) : `navigator.clipboard` n'existe qu'en contexte sécurisé
  (HTTPS/localhost). Nouveau helper **`utils/clipboard.ts`** (`copierTexte()`, repli `<textarea>` +
  `execCommand`) branché sur les **8** boutons. Même famille que le bug `crypto.randomUUID`.
- **Projet passerelle qui n'apparaissait pas dans la liste après création** (ex. « Foulée ») : le
  toast de succès plantait (`crypto.randomUUID`, avant 1.60.2) *avant* le rafraîchissement de la
  liste. Ajout d'un **ajout optimiste** du projet à la liste dès la création (indépendant du refetch).

### Doc / convention
- **CLAUDE.md § Pièges connus** : section « contexte non sécurisé (HTTP) » — toujours passer par
  `utils/uuid` et `utils/clipboard`, et **tester les boutons Copier en HTTP** (bug invisible en HTTPS).

## [v1.60.2] — 2026-08-27 — 🔴 Fix racine : crypto.randomUUID en HTTP (toasts + test HF)

### Corrigé
- **`crypto.randomUUID is not a function`** en accès **HTTP** (non sécurisé — ex.
  `http://<ip-LAN>:3003`) : `crypto.randomUUID()` n'existe qu'en contexte sécurisé (HTTPS/localhost).
  Résultat : **tous les toasts** plantaient (souvent en silence), et surtout le **test HuggingFace**
  était marqué en échec alors que la connexion réussissait (`ok:true, user:"Agesti"`) — car le toast
  de succès crashait juste après. Nouveau helper **`utils/uuid()`** (repli `crypto.getRandomValues`
  puis `Math.random`) utilisé par `Toast`, `reportStore` et `GroupBuilder`. Le badge HF passe enfin
  au vert.

## [v1.60.1] — 2026-08-27 — Test HuggingFace : erreur affichée (plus juste un toast fugace)

### Ajouté
- L'erreur du test HuggingFace est désormais **affichée à côté du badge** (persistante), en plus du
  toast — pour lire la vraie cause (HTTP 401 / réseau…) sans la rater. Le message se réinitialise à
  chaque nouveau test.

## [v1.60.0] — 2026-08-27 — Modèles IA : statut de version clair + bandeau de vérification

### Ajouté / Modifié
- **Statut de version lisible** par modèle (fini le « ? » ambigu quand `update` était `null`) :
  `check_update` distingue désormais **« absent »** (hors registre Ollama — import perso / `hf.co/…`,
  pas de version de référence) de **« injoignable »** (registre non joignable). L'UI affiche
  ✅ à jour · ⚠️ MAJ dispo · **« local / importé »** · **« non vérifié »**. Nouveau champ
  `update_statut` (`a_jour|maj_dispo|absent|injoignable`) ; `update` (bool|null) conservé pour compat.
  Un modèle « injoignable » n'est plus reclassé « uncensored » à tort (souci réseau ≠ import perso).
- **Bandeau de chargement** pendant la vérification des versions (« Vérification des versions auprès
  du registre Ollama… ») — l'appel réseau est visible au lieu d'un simple spinner sur l'icône.

## [v1.59.6] — 2026-08-27 — HuggingFace : test de connexion fiabilisé (token collé)

### Corrigé
- Le **test de connexion HuggingFace** échouait dans l'UI alors que le token était valide : un token
  **collé avec une espace / un retour à la ligne** en trop partait tel quel (« Bearer hf_…\n ») → rejet.
  Le token est maintenant **`strip()`** avant usage (test + catalogue/détail), et le champ **masqué**
  (puces) est reconnu comme « inchangé » → repli sur le token stocké. *(Vérifié serveur :
  `POST /system/test/huggingface` → `ok:true, user:"Agesti"`.)*

## [v1.59.5] — 2026-08-26 — GED : rafraîchissement au retour de focus

### Ajouté
- La liste GED (« Tous les documents ») **se rafraîchit au retour de focus** sur l'onglet — les
  documents fraîchement indexés en arrière-plan apparaissent sans recharger la page. Non disruptif :
  en vue plate, on ne recharge que si on n'a pas paginé (page 1), pour ne pas perdre un « Charger
  plus » ; en vue groupée, on recharge les groupes. *(La navigation vers la GED rechargeait déjà au
  montage ; ceci couvre le cas « on reste sur la page pendant une indexation ».)*

## [v1.59.4] — 2026-08-26 — « Créer » : fin de la numérotation d'étapes trompeuse

### Modifié
- Les étapes de « Créer » n'affichent plus de **numéro** (① ② ③…) : selon le mode, l'ordre et le
  nombre d'étapes changent → « ② » désignait tantôt les documents, tantôt un template. Le **titre**
  porte déjà le nom de l'étape ; la pastille devient un **repère neutre** (point), le fil vertical
  conserve la notion de parcours. `Step` + `ReportsPage` (compteur `num()` supprimé).

## [v1.59.3] — 2026-08-26 — Fini le Ctrl+Shift+R + renommage visible instantanément

### Corrigé
- **Plus besoin de Ctrl+Shift+R après un déploiement** : le `no-cache` sur `index.html` était posé
  sur `location = /index.html`, jamais atteint par le fallback SPA (`/`, `/wiki/…` servis via
  `location /`). Déplacé au bon endroit → le navigateur récupère le nouvel `index.html` (qui pointe
  vers les bundles Vite re-hashés) tout seul. Assets hashés servis en `immutable` 1 an (comme le
  fingerprinting de Sapyn, adapté à la SPA). *(Un dernier hard-refresh reste nécessaire cette
  fois-ci, car l'ancien index.html est déjà en cache ; ensuite, plus jamais.)*
- **Renommage d'un livre/étagère visible immédiatement** : mise à jour **optimiste** de l'état local
  dès le succès (la liste BookStack pouvait renvoyer brièvement l'ancien nom juste après le PUT →
  le renommage semblait ne pas s'appliquer).

## [v1.59.2] — 2026-08-26 — Renommage wiki : « Entrée » valide (form onSubmit)

### Corrigé
- Le renommage inline (livre / étagère) ne validait pas avec **Entrée** (seul le ✓ marchait) :
  les champs sont maintenant dans un `<form onSubmit>` → **Entrée = valider** nativement (Échap
  annule toujours).

## [v1.59.1] — 2026-08-26 — Gestion wiki : mode édition (cadenas), inline, auto-refresh

### Modifié / Corrigé
- **Cadenas (mode Lecture ⇄ Édition)** : par défaut on parcourt (lecture) ; on clique **« Modifier »**
  pour activer l'édition — évite les manipulations accidentelles. Drag & drop et renommage ne sont
  possibles qu'en mode édition.
- **Renommage EN LIGNE** (plus de popup navigateur) : ✏️ transforme le titre du livre / le nom de
  l'étagère en champ éditable (Entrée = valider, Échap = annuler, ✓/✗).
- **Drag & drop corrigé** : `preventDefault()` inconditionnel sur `dragover` (sans lui, le navigateur
  refusait le dépôt → `onDrop` ne se déclenchait jamais) + payload complet dans le `dataTransfer`.
- **Auto-refresh** (toutes les 45 s en lecture + au retour de focus) pour refléter les changements
  faits ailleurs, sans jamais écraser une édition en cours.
- ⚠ Nécessite le **backend ≥ 1.59** (endpoints `PATCH /wiki/books|shelves/{id}`, `POST
  /wiki/books/{id}/deplacer`) : sur un backend plus ancien, déplacer/renommer renvoyaient 404.

## [v1.59.0] — 2026-08-26 — Gérer le wiki depuis Matothèque (déplacer / renommer)

### Ajouté
- **Wiki → Liste des livres** devient éditable, avec répercussion **directe dans BookStack**
  (aucune étape de synchro séparée) :
  - **Glisser-déposer** un livre d'une étagère à l'autre (ou vers « Sans étagère » = détacher).
    Le déplacement ajoute d'abord à la cible puis retire de la source (jamais de livre orphelin).
  - **Renommer** un livre (✏️ au survol de la carte) ou une étagère (✏️ sur l'en-tête).
- Backend : `bookstack_service.{retirer_livre_etagere,renommer_livre,renommer_etagere}` +
  endpoints `PATCH /wiki/books/{id}`, `PATCH /wiki/shelves/{id}`, `POST /wiki/books/{id}/deplacer`.
  Renommage d'étagère : la liste de livres est réinjectée pour ne pas la vider.

## [v1.58.2] — 2026-08-26 — « Créer » : onglet « Récapitulatif » à vide (plus « Aperçu »)

### Modifié
- Dans « Créer », tant qu'aucun contenu n'est généré, l'onglet (et le titre du panneau résultat)
  s'appelle **« Récapitulatif »** au lieu de « Aperçu » — à vide c'est une check-list de préparation,
  pas un aperçu. Il redevient « Aperçu » une fois le rapport prêt. *(Les onglets Rendu/Source/Éditer
  étaient déjà masqués tant qu'il n'y a pas de contenu.)*
- Rappel : la version affichée dans l'UI vient de `/api/version` (backend) → le backend est désormais
  rebâti à chaque bump pour que l'affiché colle à la version.

## [v1.58.1] — 2026-08-26 — Passerelle : message prêt-à-coller pour le « claude projet »

### Ajouté
- À la création/rotation d'un jeton, un **chevron repliable « Voir le message à donner au claude
  projet »** ouvre une **fenêtre éditable** (textarea) pré-remplie avec le message complet : adresse
  de la passerelle (déduite de l'hôte + port 8008), jeton, livres autorisés, exemple de manifeste
  JSON et étapes de publication. Bouton **« Copier le message »**. Éditable avant copie (ajuster
  l'adresse/port si besoin).

## [v1.58.0] — 2026-08-26 — UI d'administration de la passerelle (projets & jetons)

### Ajouté
- **Paramètres → Wiki BookStack → « Passerelle de publication (projets & jetons) »** : gérer les
  projets externes autorisés à publier sur le wiki, sans passer par `curl`. Créer un projet (nom +
  liste blanche de livres) → **jeton affiché une seule fois** avec bouton « Copier » ; **régénérer**
  le jeton (rotation) ; **révoquer/réactiver** ; **modifier la liste blanche**. Message dédié si
  l'image backend déployée ne contient pas encore le routeur passerelle. `passerelleApi` +
  composant `PasserelleProjets`.

## [v1.57.7] — 2026-08-26 — Version dans l'UI + refresh du widget Tâches à l'ouverture

### Corrigé
- **Version applicative de nouveau affichée** (fini « vdev ») : les images backend étaient bâties
  sans `--build-arg APP_VERSION` → l'image figeait `APP_VERSION=dev` (le fichier `VERSION` n'est pas
  dans le contexte `./backend`). Le backend est désormais bâti en injectant la version.

### Ajouté
- **Rafraîchissement à l'ouverture du menu « Tâches »** : ouvrir le widget force un `poll()` immédiat
  (au lieu d'attendre le prochain tick de 2,5 s) → l'état affiché est toujours frais.

## [v1.57.6] — 2026-08-26 — « Annuler » effectif sur les tâches longues

### Corrigé
- **« Annuler » désormais effectif** sur les jobs longs. Le mécanisme base (drapeau
  `jobs.annulation_demandee` posé par l'API, relu par le worker à chaque tick → `ctx.cancelled`)
  était en place mais **seule l'indexation** le vérifiait. Ajout de la vérification `ctx.cancelled`
  aux autres boucles longues : **réorganisation** (appliquer/annuler), **indexation d'un connecteur
  cloud**, **indexation du wiki** — arrêt propre entre deux éléments (ce qui est fait est committé,
  le résultat porte `annule: true`). *(En prod, le worker est un conteneur séparé : l'ancien drapeau
  en mémoire du process API lui était invisible → le bouton ne faisait rien.)*

## [v1.57.5] — 2026-08-26 — Mode sombre : fin de la sur-brillance des blocs teintés

### Corrigé
- **Cadres/fonds colorés « éblouissants » en mode sombre** (ex. « 1. Choisis un dossier » dans
  Décrire les images) : les surfaces `-50` colorées (bleu/rouge/vert/violet/ambre…) et leurs
  bordures `-100/-200` n'étaient pas remappées (le remap global ne couvrait que gris/blanc) →
  elles restaient très claires. Ajout d'un remap sombre **par teinte** (couleur sémantique
  conservée, faible luminance) dans `index.css` + éclaircissement des textes d'accent `-800`
  pour la lisibilité. Corrige tous ces blocs d'un coup, pas seulement celui signalé.

## [v1.57.4] — 2026-08-26 — Fix : progression > 100 % + sur-brillance du logo (sombre)

### Corrigé
- **Progression d'indexation faussée** (« 40047 / 34290 fichiers » à 100 %) : l'endpoint
  `/sources/{id}/progression` borne désormais `fait ≤ total` et renvoie un `pct` clampé [0,100] ;
  `IndexedSourcesSummary` l'affiche sans dépassement. (Le message côté « Tâches » était déjà borné.)
  Fix de fond — progression PAR job — reste un chantier séparé.
- **Sur-brillance blanche du logo en mode sombre** : le badge (feuilles blanches pleines) sur la
  sidebar sombre était le seul élément « éblouissant » en thème sombre → atténué (`dark:brightness-75`).

## [v1.57.3] — 2026-08-26 — Paramètre : repli par défaut des étagères Wiki

### Ajouté
- **Paramètres → Wiki BookStack → Affichage du menu Wiki** : un **interrupteur** « Replier les
  étagères par défaut ». Quand il est activé, les sections d'étagères de « Wiki → Liste des livres »
  démarrent repliées (chevron ▸) ; on peut toujours en déplier une à la main. Préférence persistée
  en local (store `matotheque-wiki-prefs`, sans réseau).

## [v1.57.2] — 2026-08-26 — Étagère aussi dans « Wiki › Publier »

### Ajouté
- Le sélecteur d'**étagère (optionnel)** manquait sur la page pleine **Wiki › Publier**
  (elle a son propre formulaire, distinct de la modale « Publier sur le wiki »). Ajouté à
  l'identique : étagère existante ou **nouvelle** → le livre de la page y est rangé.

## [v1.57.1] — 2026-08-26 — Étagères : repli menu Wiki + choix à la publication

### Ajouté
- **Étagères pliables/dépliables** dans « Wiki — Liste des livres » : chaque groupe d'étagère se
  replie d'un clic (chevron), pratique quand il y a beaucoup de livres.
- **Choix d'étagère à la publication** : la modale « Publier sur le wiki » (rapports/documents)
  propose désormais un sélecteur d'étagère optionnel (existante ou **nouvelle**) ; le livre de la
  page y est rangé automatiquement. `GET /bookstack/targets` renvoie les étagères ; `POST
  /bookstack/publish` accepte `shelf_id` / `new_shelf` (rattachement résilient — n'invalide jamais
  une page déjà publiée).

## [v1.57.0] — 2026-08-26 — Passerelle wiki : étagères (Lot 1b) + bandeau auto

### Ajouté
- **Étagères BookStack (Lot 1b)** : le manifeste de publication accepte un champ `etagere` ; la
  passerelle rattache (idempotent) les livres du manifeste à cette étagère
  (`ensure_shelf` + `ensure_book_in_shelf`). Le rattachement est résilient — un souci d'étagère
  n'annule pas la publication des pages.
- **Menu Wiki regroupé par étagère** : `GET /wiki/books` renvoie désormais `shelves`
  (`[{id, name, book_ids}]`) et la page « Wiki — Liste des livres » regroupe les livres par
  étagère (section « Sans étagère » pour les livres non rattachés ; affichage à plat conservé
  s'il n'existe aucune étagère).
- **Bandeau « généré automatiquement » (§6.3)** : chaque page publiée par la passerelle est
  préfixée d'un avertissement rappelant qu'elle est gérée par le projet source et qu'une édition
  manuelle sera écrasée à la prochaine synchronisation. La déduplication reste calculée sur le
  markdown d'origine du manifeste (le bandeau ne déclenche pas de fausse mise à jour).

## [v1.47.1] — 2026-07-24 — Fix : route images-count vs {document_id}

### Corrigé
- `GET /documents/images-count` (1 segment) était **intercepté par `/documents/{document_id}`**
  → « ID de document invalide ». Renommé **`/documents/images/count`** (2 segments) → plus de collision.

## [v1.47.0] — 2026-07-24 — Décrire les images : ciblage par DOSSIER

### Ajouté
- **Cibler un dossier** pour la description IA vision des photos : au lieu de tout le NAS (48 000
  images = plusieurs jours de GPU), on sélectionne un **dossier précis** (explorateur de source) →
  seules ses images sont décrites. `analyze-batch?scope=images&prefixe=…` + `GET /documents/images-count?prefixe=`
  (nombre d'images du dossier). Bouton adaptatif « Décrire ce dossier (N) » / « Décrire tout (N) ».

## [v1.46.0] — 2026-07-24 — Badge « Tâches » : vrais chiffres (en cours / en file)

### Corrigé
- **Badge « Tâches · N » trompeur** : il comptait les tâches actives d'une **fenêtre de 20 jobs**
  récupérés → sur un gros lot il affichait « ·22 » (la fenêtre), pas la réalité. Nouveau endpoint
  `GET /jobs/stats` (COUNT en base) → le badge affiche **« N en cours · M en file »** exacts
  (ex. « 2 en cours · 4944 en file »).

## [v1.45.0] — 2026-07-24 — Maintenance : compteurs « Total · Traité · Restant »

### Ajouté / Modifié
- **Compteurs clairs** sous chaque action de maintenance : au lieu du seul « restant » (source de
  confusion), une ligne **Total N · Traité N (%) · Restant N · en file** — auto-actualisée. `maintenance/
  counts` renvoie `enrich_total` (docs enrichissables), `images_total` (toutes les images), `docs_total`.
- **Lots d'images plus gros** : « Décrire les images » enfile jusqu'à **5000** images par clic (au lieu de
  1000) — moins de clics pour un gros corpus ; message de confirmation précisant la taille du lot et le reste.

## [v1.44.0] — 2026-07-24 — Maintenance : avancement des lots en direct

### Ajouté / Modifié
- **Indicateur d'avancement vivant** sous les actions de maintenance (Paramètres) : le chiffre du
  bouton est le **nombre restant** à traiter (candidats), et une ligne sous chaque action affiche
  désormais **« N en file/en cours · M restant »**, **auto-actualisée toutes les 15 s** tant que des
  jobs tournent → le « restant » décroît en direct sans recharger la page. `maintenance/counts`
  renvoie `jobs_enrich` et `jobs_analyze` (files réelles, comptées en base).

## [v1.43.0] — 2026-07-24 — Rendre les photos cherchables (IA vision, ciblé)

### Ajouté
- **Bouton « Décrire les images (IA vision) »** (Paramètres → Maintenance) : génère une
  **description/OCR** des **photos cataloguées** via le modèle vision (qwen2.5vl) → texte +
  embeddings → **cherchables par contenu** (elles ne l'étaient pas — cataloguées nom+taille seuls).
- **Scope `images`** sur `/documents/analyze-batch` : cible **uniquement les images** OCR-ables, pour
  **ne pas rapatrier vidéos/audio** (que `media`/`all` téléchargeraient pour rien → risque disque).
  Compteur `images` ajouté à `/documents/maintenance/counts`.

> Le pipeline `analyze` (fetch → Tika → OCR/description vision → enrichissement → embeddings) existait
> déjà ; il manquait un déclencheur **sûr et ciblé** pour les photos. Traitement **long et GPU-lourd**.

## [v1.42.0] — 2026-07-24 — Recherche : regrouper par type de fichier

### Ajouté
- **Regroupement des résultats de recherche par TYPE** : sélecteur **Grouper : Aucun / Pertinence /
  Type**. « Type » range les résultats par catégorie de fichier (📕 PDF, 📄 Document, 📊 Tableur,
  📑 Présentation, 🖼️ Image, 🎵 Audio, 🎬 Vidéo, 🗜️ Archive) en sections repliables. Chaque résultat
  porte un champ `type_groupe` dérivé de l'extension (aucune réindexation).

### Note
- **Les images/photos n'apparaissent pas dans la recherche par contenu** : elles sont **cataloguées**
  (nom + taille) **sans extraction de texte ni embedding** → introuvables par mots-clés (sauf via leur
  nom de fichier) et absentes du sémantique. Les rendre cherchables nécessiterait une **description IA
  vision** à l'indexation (chantier séparé).

## [v1.41.1] — 2026-07-24 — Fix : l'endpoint /api/search utilise enfin tsv + ANN

### Corrigé
- **🔴 Les optimisations E7 (sémantique ANN) et 1.41.0 (full-text tsv) n'étaient PAS actives via
  l'API** : elles avaient été appliquées à la classe `services/search_service.py`, mais l'endpoint
  `/api/search` utilise ses **propres** fonctions dans `routers/search.py` — restées sur l'ancien
  code (recalcul `to_tsvector`, scan complet 4096). D'où les recherches toujours à ~30 s malgré les
  déploiements. Correctif porté dans `routers/search.py` : full-text via `ts_rank(d.tsv, …)`
  (**5 s → 0,1 s** mesuré API dev) et sémantique via l'**ANN 1024-d indexé HNSW** (**70 ms** hors
  embedding Ollama), avec repli sur l'ancien comportement si `tsv`/`embedding_small` absents.

## [v1.41.0] — 2026-07-24 — Full-text : colonne tsvector stockée (perf)

### Corrigé
- **Recherche texte/hybride encore lente malgré l'index (1.40.x)** : l'index GIN accélère le FILTRE
  (`@@`), mais le CLASSEMENT `ts_rank(to_tsvector(texte || nom), …)` **recalculait le tsvector sur le
  texte COMPLET de chaque document trouvé** → ~30 s sur un terme fréquent (66 k docs). Correctif :
  colonne **`tsv` tsvector STOCKÉE** (générée) + index GIN dédié → `ts_rank(d.tsv, …)` sans recalcul.
  Mesuré : **1800 ms → 4 ms** (terme « chat », dev). L'index d'expression redondant est retiré.
  La colonne est **générée** (auto-maintenue) ; 1ᵉ démarrage = réécriture unique (~70 s, non bloquante
  car le backend n'a pas de healthcheck). Requête avec **repli** sur l'expression si la colonne manque.

## [v1.40.1] — 2026-07-24 — Fix : index full-text créé de façon robuste

### Corrigé
- L'index full-text (1.40.0) était créé **dans la transaction principale d'`init_db`** : si une DDL
  précédente échouait (transaction empoisonnée), sa création était **sautée en silence** → recherche
  texte toujours lente en prod. Il est désormais créé dans **sa propre transaction** + **`ANALYZE
  documents`** (stats du planificateur). Robuste et vérifiable (log si échec).

## [v1.40.0] — 2026-07-24 — Recherche full-text indexée (perf, suite E7)

### Corrigé
- **Recherche texte/hybride ~1000× plus rapide** : la requête cherche sur `texte_extrait || ' ' || nom`,
  mais l'index GIN historique ne couvrait que `texte_extrait` → **expression différente → index jamais
  utilisé → scan séquentiel de tout le corpus** (~30 s sur 66 k docs, d'où les « timeout 30000ms » de
  l'UI). Ajout de l'index GIN sur l'**expression exacte** de la requête → **Seq Scan → Bitmap Index Scan**
  (coût 20260 → 23). Complète l'accélération sémantique (E7, v1.38.0). Index créé au démarrage (idempotent).

## [v1.39.0] — 2026-07-24 — Connecteur reMarkable (E5)

### Ajouté
- **Connecteur reMarkable Cloud** (lecture) : indexe les PDF/EPUB et notes d'un compte reMarkable.
  Appairage par **code à usage unique** (`my.remarkable.com/device/desktop`) → device token durable
  chiffré ; user token dérivé à chaque accès. `services/connectors/remarkable.py` (register/test/
  browse/walk/fetch), arbre reconstruit depuis la liste plate (`parse_docs`/`collect_documents`,
  5 tests). `POST /connectors/remarkable/pair` + UI Paramètres. Réutilise le pipeline connecteur.
  ⚠️ API cloud non officielle → à valider sur un compte réel. Doc `docs/setup-remarkable.md`.

## [v1.38.0] — 2026-07-24 — Recherche sémantique accélérée (E7)

### Ajouté / Modifié
- **Recherche sémantique ~10 000× plus rapide** (mesuré : **41 s → 4 ms** sur 78 k vecteurs, à
  chaud). Cause de la lenteur : les embeddings **4096-d** ne sont **pas indexables** par pgvector
  (plafond 2000 dims) → chaque recherche scannait tous les vecteurs. Solution **Matryoshka** :
  colonne `embedding_small` **1024-d** dérivée du 4096 (préfixe L2-normalisé — `qwen3-embedding`
  est MRL, donc **aucun ré-embed**), **indexée HNSW** ; la recherche fait un **ANN indexé** puis
  agrège par document. **Qualité conservée** (recouvrement top-10 = 9-10/10 vs scan complet).
- **Backfill + index en tâche de fond** (worker, une seule fois, protégé par verrou d'avis ;
  `CREATE INDEX CONCURRENTLY` non bloquant) → aucune interruption au déploiement. Les nouveaux
  embeddings remplissent `embedding_small` **à l'insertion**. Repli automatique sur le scan complet
  tant que le backfill n'est pas terminé.

## [v1.37.0] — 2026-07-24 — Transcription audio (E5 : openplaud)

### Ajouté
- **Transcription audio → texte** : les fichiers audio (dictaphone **Plaud/openplaud**, mémos,
  réunions…) sont **transcrits** puis indexés/enrichis/vectorisés comme un document — donc
  **recherchables** en plein texte ET en sémantique. `services/transcription_service.py` appelle un
  **serveur local compatible OpenAI** `/v1/audio/transcriptions` (faster-whisper-server, LocalAI…) ;
  aucun tiers. Config **Paramètres → Transcription audio** (URL/modèle/langue/clé, test de connexion).
- **Routage média unifié** (`folder_watcher.media_a_cataloguer`) : l'audio est envoyé à l'extraction
  (transcription) dès qu'un serveur est configuré, sinon **catalogué** sans texte comme avant — sur
  tous les points d'indexation (upload, watch local, synchro SMB, connecteurs, restauration corbeille).
- Voyant du service dans **Paramètres → Services**. Doc `docs/setup-transcription.md`. 10 tests.

## [v1.36.0] — 2026-07-24 — Documents liés sur la fiche (E3, suite)

### Ajouté
- **Section « Documents liés »** dans la fiche document (GED) : liste les documents **liés**
  (liens validés partageant une référence — BC ↔ facture…), avec la **référence** et la nature
  du lien. Un clic **ouvre la fiche** du document lié (navigation de proche en proche). Alimentée
  par `GET /links/document/{id}` (déjà livré en v1.33.0) → complète la boucle de la page « Liens ».

## [v1.35.0] — 2026-07-24 — Responsive / smartphone (Phase 2)

### Ajouté / Modifié
- **GED sur mobile** : les filtres (catégories + tags), jusqu'ici **inaccessibles** sous `md`,
  s'ouvrent désormais dans un **tiroir latéral** via un bouton **« Filtres »** (barre de recherche).
  Sélectionner une catégorie/un tag referme le tiroir. Sur bureau, l'aside reste fixe (inchangé).
- **Regroupements sur mobile** : passage au motif **maître-détail « une vue à la fois »** — la liste
  occupe tout l'écran, l'ouverture d'un regroupement affiche le détail en plein écran avec un bouton
  **« ← Retour »**. Les deux volets côte à côte reviennent dès `md` (bureau inchangé).
- **Lecteur Wiki (livres BookStack) sur mobile** : le **sommaire** (256 px fixes) devient un **tiroir**
  ouvert par une icône ☰ ; le clic sur une page le referme. Contenu en pleine largeur.
- **Finitions** : marges de page adoucies sur mobile (Réorganiser `p-3`), formulaire de prompt et
  libellés de modèles empilés sous `sm` au lieu de colonnes trop étroites.

> Suite de la Phase 1 (v1.30.0, menu burger + pages principales). Audit responsive poursuivi
> page par page ; il reste des écrans secondaires à peaufiner au fil de l'usage.

## [v1.34.0] — 2026-07-24 — Connecteur WebDAV générique (E1)

### Ajouté
- **Connecteur WebDAV** (lecture seule, HTTP Basic — **pas d'OAuth**) : indexe **Nextcloud /
  ownCloud**, **Infomaniak kDrive**, **Synology WebDAV**, serveurs `mod_dav`… `services/connectors/
  webdav.py` (test/browse/walk/fetch/stream via `PROPFIND` + `GET`, parsing `multistatus`
  namespacé, gestion des chemins encodés %XX, mot de passe chiffré Fernet). 7 tests de parsing.
- **UI Paramètres → Connecteurs cloud → WebDAV** : formulaire **URL + identifiants** →
  « Connecter et tester » (pastille verte/rouge immédiate), puis **Indexer** (tâche durable) /
  Déconnecter. Un compte = une Source (multi-comptes), documentée dans `docs/setup-webdav.md`.
- Réutilise **tout** le pipeline connecteur existant (indexation durable, synchro périodique,
  « Dossiers indexés » sous `webdav://<id>/…`) sans code spécifique — traitement générique par type.

## [v1.33.0] — 2026-07-24 — Liens documentaires : BC ↔ facture (E3)

### Ajouté
- **Nouvelle page « Liens »** : relie les documents qui **partagent une référence** (n° de bon de
  commande, de facture, de devis…) détectée dans leur texte. **Hybride** (demande utilisateur 01/07) :
  extraction de références par motifs FR + détection du **type documentaire** (BC / facture / devis /
  BL) → un lien entre types complémentaires (**BC ↔ facture**) est proposé avec une confiance plus
  forte. 100 % local, sans IA (rapide et déterministe).
- **Flux de validation** : « Analyser » propose des paires → l'utilisateur **valide**, **rejette** ou
  crée un lien **manuel**. Rien n'est lié automatiquement ; un lien **rejeté n'est jamais reproposé**.
  Périmètre d'analyse optionnel (cibler un dossier via l'explorateur de source).
- API `/api/links` : `scan`, liste par statut, `validate`/`reject`/suppression, création manuelle,
  et `GET /links/document/{id}` (liens validés d'un document, pour une future intégration à la fiche).
- Table `document_links` (paire normalisée, statut suggéré/validé/rejeté, référence, score, origine).

## [v1.32.0] — 2026-07-23 — Doublons avancés (E4)

### Ajouté / Modifié
- **Détection de scan disque en 3 passes** : `taille → hash partiel (4 Ko) → SHA256 complet`. La
  passe intermédiaire écarte les fichiers de même taille mais de début différent **sans lire leur
  contenu entier** → beaucoup moins d'I/O sur un gros volume.
- **Photos floues** (nouvel onglet Doublons) : détecte les images à **faible netteté** via la
  **variance du Laplacien** (numpy + Pillow, sans OpenCV). Seuil réglable, liste triée du plus flou
  au moins flou, mise en **quarantaine réversible** (comme les doublons). `GET /duplicates/blurry`.

## [v1.31.5] — 2026-07-23

### Corrigé
- **🔴 OAuth Google `invalid_client` — LA cause** : le connecteur envoyait à Google le
  `gdrive_client_secret` **encore chiffré** (`enc::…`, valeur Fernet) au lieu du secret en clair
  (`GOCSPX-…`). Google rejetait donc systématiquement (« The provided client secret is invalid »),
  quel que soit le secret saisi. Le connecteur **déchiffre** désormais le secret avant l'échange
  (comme BookStack). Diagnostic de forme du secret ajouté (préfixe + longueur, sans le révéler) et
  `strip()` des identifiants (garde-fou copier-coller).

## [v1.31.3] — 2026-07-23

### Corrigé
- **OAuth Google : `invalid_client` malgré un secret correct** — le flux OAuth lisait le
  `gdrive_client_secret` du cache du process (multi-uvicorn), qui pouvait être périmé après une
  mise à jour de config → échange du code refusé (« The provided client secret is invalid »).
  `oauth/start` et `oauth/callback` **rechargent désormais la config depuis la base** avant usage
  → plus besoin de redémarrer le backend après avoir changé le secret.

---

## [v1.31.2] — 2026-07-23

### Ajouté / Modifié
- **Pastille de connexion** sur les comptes Google Drive (Paramètres → Connecteurs cloud) :
  **verte** = connexion établie, **rouge** = à reconnecter, grise = vérification. Testée à
  l'affichage via `/connectors/{id}/test`.
- **Sources cloud dans « Dossiers indexés »** : un compte Drive indexé apparaît dans le récap
  (icône ☁, libellé « Google Drive ») au même titre que le NAS.
- Les comptes cloud ne s'affichent plus dans « Sources de fichiers » (local/smb) — ils se gèrent
  dans « Connecteurs cloud » (leurs boutons Explorer/Synchroniser ne s'y appliquaient pas).

---

## [v1.31.1] — 2026-07-23

### Corrigé
- **Sources cloud (Google Drive…) invisibles dans « Dossiers indexés »** : l'arbre par source
  cherchait au préfixe `root/` alors que les documents connecteur sont rangés sous
  `{type}://{source_id}/…`. `_prefixe_source` reconnaît désormais les types connecteur → l'arbre
  « Dossiers indexés » affiche bien le contenu d'un Drive (les docs étaient déjà cherchables en GED).

---

## [v1.31.0] — 2026-07-23 — Connecteur Google Drive (OAuth, lecture)

### Ajouté
- **Connecteur Google Drive** (lecture seule, `drive.readonly`) : un **compte Google = une Source**
  (multi-comptes). `services/connectors/gdrive.py` (test/browse/walk/fetch/stream, refresh_token
  chiffré, pagination Drive API v3, **export** des documents Google natifs Docs→PDF / Sheets→xlsx /
  Slides→pptx). Réutilise le pipeline d'indexation durable existant.
- **Flux OAuth** : `GET /connectors/oauth/start` (URL de consentement) + `GET /connectors/oauth/callback`
  (échange du code → refresh_token → création de la Source → retour Paramètres). Config
  `oauth_redirect_uri` (à fixer en prod derrière proxy).
- **UI Paramètres → Connecteurs cloud** : bouton **« Connecter un compte Google »** + liste des
  comptes (Indexer / Déconnecter). Retour OAuth signalé par un toast.

> ⚠️ **Prérequis utilisateur** : créer l'app OAuth Google Cloud (cf. `docs/setup-google-drive-oauth.md`)
> et saisir Client ID/Secret. Connecteur **cloud** (accès réseau sortant vers Google).

---

## [v1.30.0] — 2026-07-23 — Responsive / smartphone (Phase 1)

### Ajouté / Modifié
- **Menu burger** : sous `md` (tablette/smartphone), la barre de navigation latérale devient un
  **tiroir off-canvas** ouvert par un bouton ☰ dans l'en-tête (fond assombri, fermeture au clic
  hors zone ou à la navigation). Au-delà, la sidebar reste fixe (bureau inchangé).
- **Page « Créer » empilée** sous `lg` : les colonnes configuration / résultat se placent l'une
  **sous l'autre** (au lieu de côte à côte illisible sur écran étroit) ; le panneau résultat garde
  une hauteur minimale utilisable.
- **En-tête compact** : les libellés des voyants de services (Tika/Ollama/n8n/Antivirus) se
  réduisent aux pastilles sous `sm`.
- **GED** : les filtres latéraux se masquent sous `md` (recherche + grille de cartes conservées,
  déjà responsive) ; **marges de page** adoucies sur mobile (`p-3` au lieu de `p-6`).

> Premier passage responsive (menu + pages principales). Audit page-par-page complet à poursuivre.

---

## [v1.29.0] — 2026-07-23 — Préparation du modèle (cold-load)

### Ajouté
- **Indicateur « modèle prêt / à préparer »** à côté du sélecteur de modèle (page Créer) : dit si
  le modèle des rapports est **chargé en mémoire** (⚡ prêt — génération instantanée) ou à froid.
- **Bouton « préparer »** : charge le modèle à l'avance, pour éviter l'attente de chargement au clic
  « Générer » (utile pour un gros modèle lent à charger). API `GET /system/model-status` +
  `POST /system/warm-model`. Complète le pré-chargement automatique du worker.

---

## [v1.28.0] — 2026-07-23 — Indexation continue Phase 4

### Ajouté
- **Purge assistée des documents « disparus »** : les fichiers supprimés du NAS sont marqués
  `absent` par la synchro (jamais supprimés d'office). Un **badge « N disparu(s) »** apparaît sur
  la source (Paramètres → Sources) → **modale de revue** listant les documents disparus, avec
  suppression **par sélection** ou **tout**, après confirmation. Ne touche à aucun fichier ;
  l'index se reconstruit si les fichiers reviennent. API `GET /sources/{id}/absents`,
  `POST /sources/{id}/purge-absents`.

### Corrigé
- **Énumération SMB (walk) annulable** : le parcours récursif d'un partage tournait dans un thread
  **non interruptible** → « Annuler » ne prenait effet qu'**après** l'énumération (parfois plusieurs
  minutes sur 65k fichiers). Un `cancel_event` (positionné à l'annulation) l'arrête désormais
  proprement, avant la connexion et à chaque dossier.

---

## [v1.27.0] — 2026-07-23 — Observabilité Phase 2 (traçabilité)

### Ajouté
- **Journal d'activité métier de bout en bout** (`audit_events`) : chaque opération (indexation,
  synchro, génération, analyse, enrich…) est tracée par un **`correlation_id`** commun qui relie
  les couches **API → worker** (`queued` → `start` → `success`/`error`/`cancelled`), avec **acteur**,
  **statut** et **durée** mesurée.
- **Instrumentation automatique** de tous les jobs durables (au cœur du worker) + de la génération
  de rapport — aucun handler à modifier ; le `correlation_id` est injecté à l'enfilement.
- **Page Logs → « Traçabilité »** : liste filtrable par action ; clic sur une ligne → **chaîne
  complète** de la corrélation (tout l'enchaînement d'une même opération, dans l'ordre).
- API `GET /api/audit` (filtres action/statut/acteur/correlation_id) + `GET /api/audit/actions`.

---

## [v1.26.0] — 2026-07-23 — Sprint N+1 (finitions + irritants)

### Corrigé
- **🔴 « Annuler » sans effet sur un job en cours** : le drapeau d'annulation était un `set` en
  mémoire de l'API, alors que le job tourne dans le **worker** (process séparé) → jamais vu.
  Désormais **en base** (`jobs.annulation_demandee`), relu par le worker à chaque tick. Vérifié :
  un job `running` passe bien `cancelled`.
- **Jobs fantômes** : compteur de **reprises** (running→pending après crash) — au-delà de 3, le job
  est déclaré `failed` au lieu de boucler ; et **purge auto des `pending` d'un type sans handler**
  (ex. `rapport`) restés trop longtemps (ce qu'on nettoyait à la main).
- **🐞 % de progression > 100 %** dans le widget Tâches (`40047/34290`) : affichage borné à
  `min(fait, total)` (garde-fou ; le fond — progression par job — reste un chantier séparé).
- **Fiabilité enrichissement** : les sous-documents de ZIP étaient marqués `enriched`
  inconditionnellement (même sans métadonnées IA) → alignés sur le pipeline (`enriched` seulement
  si l'IA a produit des métadonnées, sinon `extracted`).
- **« Ré-analyser » (analyze-batch)** : l'erreur est désormais **journalisée** (type + message +
  scope) et renvoyée clairement, au lieu de « erreur affichée mais rien dans les logs ».

### Modifié
- **Paramètres — navigation persistante** : le fil d'ariane (« Tous les paramètres / … ») **et la
  barre de recherche** restent visibles **en vue détail** d'une section ; chercher en vue détail
  ramène au tableau de bord filtré (plus besoin de ressortir).

---

## [v1.25.1] — 2026-07-23

### Modifié
- **Export PDF nettement plus soigné** : nouveau rendu « document » du Markdown — bandeau de
  titre à accent indigo + sous-titre daté (« Matothèque · Rapport généré le … »), titres de
  section colorés à bordure d'accent, **tableaux à en-tête indigo et lignes zébrées**, listes à
  puces colorées, citations en encart arrondi, bloc **Sources** détaché, **pied de page paginé**
  (« Page N / M »). Rendu vérifié visuellement. Auto-suffisant (aucune ressource externe).

---

## [v1.25.0] — 2026-07-23

### Ajouté — Historique des rapports (persistant)
- **Onglet « Historique »** dans le panneau de la page Créer : liste des rapports générés,
  **archivés en base** (table `rapports`) — survivent au rechargement, à la fermeture du navigateur
  et au redémarrage (l'ancien historique était un tampon de session perdu au F5). Chaque rapport
  garde titre, date, modèle, documents sources et contenu.
- **Rouvrir** un rapport d'un clic (chargé dans l'onglet Rendu).
- **Suppression par cases** : sélection individuelle + « tout sélectionner » + « tout vider »
  (avec confirmation).
- **Purge automatique** réglable (Jamais / 7 / 30 / 90 j / 1 an) — appliquée par le worker
  (`rapports_purge_jours`). Réglage exposé dans l'onglet Historique.
- Endpoints `/api/rapports` (liste, détail, suppression individuelle/lot, purge).

---

## [v1.24.10] — 2026-07-23

### Corrigé
- **🔴 Export PDF cassé** (`'super' object has no attribute 'transform'`) : `pydyf` 0.12 (installé
  faute d'épingle) casse WeasyPrint 62.3. **`pydyf==0.10.0`** épinglé.
- **🔴 Export DOCX cassé** (`Permission denied: /app/storage/exports/…`) : le conteneur (uid 10001)
  ne pouvait pas écrire dans le montage `exports`. **Les deux exports génèrent désormais le fichier
  EN MÉMOIRE** (BytesIO / `write_pdf()` sans cible) et le renvoient directement — **aucune écriture
  disque**, donc plus aucune dépendance aux droits du montage. Nom de fichier encodé UTF-8.

---

## [v1.24.9] — 2026-07-23

### Ajouté
- **Liste des documents sources à la fin du rapport** : un bloc « **Sources** *(N documents)* »
  est ajouté en fin de rapport généré (traçabilité — visible dans tous les exports PDF/DOCX/MD/Wiki).
  Répond au doute « combien de documents ont été traités ? ».
- **Pré-chargement du modèle de rapport** (`ollama_prewarm_enabled`, défaut activé) : le worker
  maintient le gros modèle (Qwen3.6-35B, ~44 Go) **résident** — au démarrage puis périodiquement
  (`ollama_prewarm_minutes`, 20 min < keep_alive). Évite qu'un premier rapport après inactivité
  doive recharger 44 Go **à froid** (lent, risque de 502 via le proxy). Modèle lu dans les
  Paramètres (`model_for("rapport")`), jamais en dur. *Approche à améliorer (cf. suivi).*

---

## [v1.24.8] — 2026-07-23

### Corrigé
- **🔴 « Aucun handler pour le type 'rapport' » — génération de rapport tuée par une course** : le
  rapport crée une ligne `jobs` (type `rapport`) pour le suivi, mais il est traité par une *background
  task* FastAPI, **pas** par le worker durable. Or `_claim` réclamait **tout** job `pending` sans
  filtrer le type → le worker raflait le job `rapport`, ne trouvait pas de handler et le marquait
  `failed`. Masqué tant que la file débordait de synchros (la background task gagnait toujours la
  course) ; dès la file vidée, le worker gagnait et **tuait chaque rapport**. Le worker ne réclame
  désormais **que les types possédant un handler enregistré**.

---

## [v1.24.7] — 2026-07-23

### Ajouté / Modifié — page « Créer », panneau de résultat
- **Nouvel onglet « Rendu »** — les onglets deviennent **Aperçu | Rendu | Source | Éditer**. Le
  document rendu (Markdown → HTML) et les boutons de téléchargement vivent désormais dans « Rendu »,
  séparés de la préparation. **Bascule automatique** sur « Rendu » au clic « Générer ».
- **Export Markdown `.md`** ajouté à côté de PDF / DOCX / Wiki (téléchargement direct, aucun backend).
- **Onglet Aperçu = préparation + avancement** : la check-list « Votre rapport » (Documents / Mode /
  Instruction) est **figée** au lancement, et un bloc **réflexion/avancement** vivant apparaît en
  dessous — « ⏳ le modèle réfléchit… » pendant le silence (`think:false`), puis « ✍️ rédaction —
  N caractères » avec chrono, enfin « ✅ rapport prêt ». Répond à « je le vois où ? à quoi sert
  *Votre rapport* ? ».
- **Onglets conditionnels** : Rendu / Source / Éditer n'apparaissent qu'une fois une génération
  démarrée (avant : seul Aperçu) — corrige l'affichage prématuré des onglets (ROADMAP ④).

---

## [v1.24.6] — 2026-07-21

### Corrigé
- **Le rapport contenait le raisonnement du modèle en anglais** (« Here's a thinking process:
  1. Analyze User Input… ») au lieu d'un résumé propre : les modèles de raisonnement
  (Qwen3.6-35B) déversent leur *chain-of-thought* dans la sortie. Une consigne système seule
  s'est révélée **insuffisante** (testé : le modèle l'ignore). Corrigé via le paramètre Ollama
  **`think: false`**, qui supprime le raisonnement visible. **Agnostique du modèle** : Ollama
  l'ignore pour ceux qui n'en ont pas (vérifié sur llama3.1 et ministral-3, sans erreur) — donc
  valable quel que soit le modèle choisi dans les Paramètres, sans rien coder en dur.

---

## [v1.24.5] — 2026-07-21

### Corrigé
- **`ReadTimeout` sur la génération de rapport** — diagnostiqué grâce au message d'erreur enfin
  nommé (v1.24.4) : le délai client était de **5 min**, insuffisant pour le chargement **à froid**
  d'un modèle de 43 Go, qui reste muet plusieurs minutes avant le premier octet. Porté à **30 min**
  (`config.py`, `docker-compose.yml`, `.env.example`) et délais **dissociés** : `connect` court
  (10 s) pour qu'un hôte injoignable échoue vite, `read` long pour couvrir le chargement.
  ⚠️ Ce délai borne le **silence avant le premier octet**, pas la durée de génération : dès que
  le flux commence, chaque morceau réarme le compteur.

---

## [v1.24.4] — 2026-07-21

### Corrigé
- **« Erreur de génération : » sans aucune cause** : le code journalisait `str(e)`, or plusieurs
  exceptions httpx (timeout, coupure de connexion) ont un message **vide** — impossible de
  distinguer un délai dépassé d'un modèle absent. On journalise désormais le **type**
  d'exception (toujours présent) et la trace complète, et le job stocke `Type: message`.
- **L'interface annonçait le mauvais modèle** : elle affichait `default_model` (« Auto :
  llama3.1 », 4,9 Go) alors que la génération route **par usage** (`usage_models.rapport` =
  Qwen3.6-35B, **43 Go**). L'utilisateur croyait lancer un modèle rapide et se heurtait à des
  attentes interminables. `/system/models` renvoie maintenant `par_usage`, et l'écran affiche
  le modèle **réellement** appliqué.
- **`keep_alive` oublié sur le chemin des rapports** : `generate()` et les embeddings le
  transmettaient, mais **pas** `generate_stream()`. Le modèle des rapports retombait donc sur le
  défaut d'Ollama (5 min) et se faisait décharger entre deux usages — la requête suivante devait
  recharger 43 Go à froid. C'est la cause directe de l'échec constaté (deux rapports réussis,
  puis échec 1 h 45 plus tard, mêmes documents et même modèle).

---

## [v1.24.3] — 2026-07-21

### Corrigé
- **L'estimation avant génération annonçait « 0 doc · 0 Ko »** alors que des documents étaient
  cochés : elle ne regardait que la liste des documents *chargés en mémoire*, or le picker en
  arbre coche des identifiants sans jamais les charger. Les métadonnées des fichiers cochés
  depuis l'arbre sont désormais mémorisées dans le store.
- **L'estimation de tokens se basait sur la TAILLE DU FICHIER**, pas sur le texte réellement
  envoyé au modèle. Deux PDF de 4,9 Mo (36 000 caractères de texte) étaient annoncés à
  **≈ 1 285 k tokens** avec une alerte « le contenu sera tronqué » — au lieu de **≈ 9 k**, soit
  10× *sous* la fenêtre du modèle. `/documents/tree` renvoie maintenant `texte_longueur`
  (calculé en SQL), et l'estimation s'appuie dessus ; la mention « (approx.) » signale les cas
  où la longueur est inconnue.

---

## [v1.24.2] — 2026-07-21

### Corrigé
- **🔴 Les jobs de synchro finissaient en « échec » alors que le travail était fait** :
  `jsonb_build_object($1, …)` sans cast explicite → asyncpg ne peut pas inférer le type du
  paramètre (`IndeterminateDatatypeError`). Seul l'enregistrement du récapitulatif échouait,
  après une synchro pourtant menée à bien (3 912 nouveaux fichiers indexés sur un périmètre).
  Casts `cast(… AS text)` / `cast(… AS jsonb)` ajoutés. Ce chemin n'avait jamais été exécuté
  avant la mise en production — il l'est désormais par un test de bout en bout.
- **Cocher un dossier sans document exploitable** affichait une erreur rouge trompeuse. Message
  passé en information et reformulé ; la case du dossier se **désactive** dès qu'on sait qu'il
  n'y a rien à cocher (après une tentative, ou dès le dépliage si tous ses fichiers sont
  sans texte).

---

## [v1.24.1] — 2026-07-21

### Corrigé
- **L'explorateur de « Créer » ne montrait pas la même chose que « Paramètres → Dossiers
  indexés »** : un filtre `texte=true` était appliqué **en silence**, masquant les médias
  catalogués et les documents sans texte extrait. Conséquence mesurée : `[MaTo]` affichait
  **92** documents au lieu de **1 043**, et deux dossiers entiers (`[Mode-…]`, `[Sophie]`)
  étaient **totalement invisibles**. L'arbre affiche désormais le **même périmètre**, les
  documents sans texte restant visibles mais **grisés et non cochables** (mention « sans texte »
  + explication au survol), avec une case **« Masquer les documents sans texte »** pour
  retrouver l'ancienne vue à la demande.

---

## [v1.24.0] — 2026-07-21

### Ajouté
- **Synchronisation automatique des sources** — l'indexation devient réellement *continue* :
  sélecteur **« Synchro auto »** par source (désactivée / 1 h / 6 h / 24 h), « dernière : il y a … »
  et récapitulatif du dernier écart affiché sous la source. Un tick worker (5 min) déclenche les
  sources dues ; une source déjà occupée par une synchro **ou** une indexation passe son tour.

### Corrigé
- **🔴 `statut='absent'` violait la contrainte `CHECK` de `documents`** : la synchro aurait échoué
  **en production à la première suppression d'un fichier sur le NAS**. Invisible en développement
  (aucun fichier disparu au premier passage). Contrainte élargie, avec garde-fou idempotent au
  démarrage pour les bases existantes.
- **🔴 Fuite de verrou d'avis Postgres** : `pg_try_advisory_lock` suivi d'un `commit()` rendait la
  connexion au pool, si bien que le `pg_advisory_unlock` s'exécutait sur une **autre** connexion et
  ne libérait rien — verrou pris à vie. Conséquences : la planification des synchros renonçait
  **en silence** à chaque tick, et la **reprise des jobs orphelins au démarrage était sautée depuis
  toujours** (d'où des jobs fantômes bloquant la file). Remplacé par un verrou **transactionnel**
  (`pg_try_advisory_xact_lock`), libéré par le commit.

---

## [v1.23.0] — 2026-07-21

### Ajouté
- **Synchronisation incrémentale des sources** (`POST /api/sources/{id}/sync`, bouton
  **« Synchroniser »**) : compare la source à l'index et ne traite que les **écarts** —
  nouveaux, modifiés, **déplacés**, disparus, revenus. Mesuré sur le NAS : **50 910 fichiers
  reconnus inchangés sans transférer un octet** (ni Tika ni Ollama sollicités) et
  **10 459 nouveaux** détectés, ceux qui n'apparaissaient jamais.
  - un **déplacement** = simple mise à jour du chemin (aucun transfert, aucun doublon, historique conservé) ;
  - un fichier disparu passe en `statut='absent'` — **jamais supprimé** ;
  - **garde-fou** : un scan qui ne renvoie rien alors que l'index est peuplé (partage démonté,
    droits perdus) **abandonne** la synchro au lieu de marquer tout le corpus absent ;
  - récapitulatif du diff affiché sous la source ; 13 tests sur la logique de comparaison.

### Corrigé
- **Un fichier NAS modifié créait une 2ᵉ ligne au même chemin** au lieu d'une nouvelle version :
  `process_file` recevait le chemin du *fichier temporaire* de rapatriement, donc la détection de
  version (« même chemin, contenu différent ») ne pouvait jamais correspondre. Nouveau paramètre
  `chemin_logique` (+ `mtime_fichier`), utilisé par l'indexation **et** la synchro.
- Le `walk` SMB remonte désormais la **date de modification** réelle des fichiers.

---

## [Unreleased]

### Ajouté
- **Rebrand Matothèque** (UI + backend) ; alignement sur le modèle docker AgestiTC
  (VERSION racine, `/api/version` `/healthz` `/api/logs/tail`, Dockerfile non-root,
  CI build+verify tag-driven, Dependabot, audit hebdo, hooks `.claude`).
- **Page Doublons** : détection des fichiers en double sur le volume (scan disque
  taille→SHA256), case à cocher par fichier, **déplacement** vers `DOUBLON-MATOTEQUE/`
  avec confirmation (`GET /api/duplicates`, `POST /api/duplicates/quarantine`).
- `ROADMAP.md` (plan projet) + `DEVELOPMENT.md` + `README-UTILISATEUR.md`.

### Modifié
- Volume documents monté en **lecture-écriture** (requis pour déplacer les doublons ;
  aucun contenu de fichier n'est modifié, déplacement uniquement).

### En cours
- Optimisations performances (index pgvector ivfflat tuning)
- Quasi-doublons (similarité sémantique) — Phase 2 ROADMAP

---

## [v1.3.0] — 2026-04-13

### Couverture de tests complète — tous les routers backend + hooks frontend

**Tests backend — nouveaux fichiers :**
- `test_folders_router.py` : 20 tests
  - `TestListFolders` : liste vide, liste peuplée, structure réponse
  - `TestAddFolder` : ajout dossier existant (mock Path), chemin inexistant (422), doublon (409), nom_affichage personnalisé
  - `TestUpdateFolder` : actif, nom, partiel (autres champs conservés), intervalle min 30s (422), inexistant (404), ID invalide
  - `TestRemoveFolder` : suppression OK, absent après, avec documents associés (`supprimer_documents=true`), inexistant, ID invalide
  - `TestForceScan` : dossier actif (200), dossier inactif (422), inexistant (404), ID invalide
  - `TestBrowseFilesystem` : chemin valide (dossiers + fichiers), inexistant (404), chemin_parent, filtre extensions, taille fichier
- `test_upload_router.py` : 12 tests
  - Acceptés : PDF, DOCX, XLSX — rejetés : TXT, JPG (statut="rejeté" + raison)
  - Multi-fichiers en une requête ; mélange acceptés/rejetés dans une même réponse
  - Job créé en DB après upload (statut="pending", type="extraction")
  - ZIP : accepté via `/upload/zip`, rejeté si non-ZIP (400), paramètre type="zip" dans le job
- `test_extract_router.py` : 18 tests
  - `TestGetJobStatus` : pending/completed/failed, structure réponse, inexistant (404), ID invalide
  - `TestRelancerExtraction` : doc existant → job créé, doc repasse en "pending", fichier source manquant (422), inexistant (404), ID invalide
  - `TestListJobs` : liste vide, filtre statut, filtre type, limite, structure, ordre décroissant (plus récent en premier)

- `test_templates_router.py` : 20 tests
  - `TestListTemplates` : liste vide, templates peuplés, structure réponse (sans champs), ordre alphabétique
  - `TestUploadTemplate` : DOCX accepté (201), PDF accepté (nb_champs=0), extension TXT rejetée (400), champs `{{ }}` détectés, nom_affichage généré (title case), template créé en DB
  - `TestGetTemplate` : template existant avec champs, structure champs (nom/type/description), inexistant (404), ID invalide (400)
  - `TestDeleteTemplate` : suppression OK avec message, absent après, fichier physique supprimé, fichier manquant OK, inexistant (404), ID invalide, double suppression (404)

**Tests frontend — nouveau fichier :**
- `useDropZone.test.ts` : 16 tests
  - Types MIME acceptés : PDF, DOCX, XLSX, PPTX+PPSX, ZIP, ODT/ODS/ODP
  - `multiple: true` transmis à react-dropzone
  - `onDrop` délègue à `uploadFiles` du store ; ne l'appelle pas si liste vide
  - Transmet tous les fichiers d'un dépôt multi-fichiers
  - `noClick` : false par défaut, true/false transmis correctement
  - Valeur retournée : `getRootProps`, `getInputProps`, `isDragActive`, `open`

---

## [v1.2.0] — 2026-04-13

### Couverture de tests étendue + hook useSearch mis à jour

**`useSearch.ts` :**
- Expose désormais `hasMore`, `currentOffset`, `loadingMore`, `loadMore` (pagination GED)

**Tests backend nouveaux :**
- `test_documents_router.py` : 22 tests
  - `TestListDocuments` : liste vide, filtres statut/extension/nom, pagination, structure réponse
  - `TestDocumentStats` : base vide, agrégation taille + total, endpoint avant `/{id}` (régression)
  - `TestGetDocument` : doc existant, avec/sans métadonnées, inexistant, ID invalide
  - `TestGetDocumentText` : texte extrait, texte vide (null → ""), doc inexistant
  - `TestPatchMetadata` : tags, catégorie, résumé, sans meta (404), champs non fournis conservés
  - `TestGetVersions` : sans versions, avec versions (ordre décroissant), doc inexistant
  - `TestDeleteDocument` : suppression OK, absent après suppression, inexistant (404), ID invalide
- `test_prompts_router.py` : 17 tests
  - `TestListPrompts` : liste + structure réponse
  - `TestCreatePrompt` : création 201, nom vide (422), prompt_text vide (422), champs optionnels, ID UUID
  - `TestUpdatePrompt` : modification nom, modification partielle (autres champs conservés), inexistant (404), ID invalide
  - `TestDeletePrompt` : suppression OK, absent après suppression, inexistant (404), ID invalide, double suppression (404)

**Tests frontend hooks :**
- `useDocuments.test.ts` : 18 tests — expose documents/total/page/loading/error, selectedCount dérivé, toutes les actions (toggleSelect/selectAll/deselectAll/isSelected/selectDocument/deselectDocument)
- `useSearch.test.ts` : 18 tests — expose query/results/total/loading/error + `hasMore/currentOffset/loadingMore`, toutes les actions + search/loadMore guards

---

## [v1.1.0] — 2026-04-13

### Tests + Onglet texte extrait + Pagination affinée

**gedStore — tests de pagination :**
- `gedStore.test.ts` entièrement reécrit : 20 tests couvrant setters, search(), loadMore(), loadTags/loadCategories
- Mock de base `BASE_SEARCH_RESPONSE` avec `has_more/offset/limit` requis par le nouveau type
- `RESET_STATE` commun (inclut `hasMore/currentOffset/loadingMore`) pour isolation des tests
- `loadMore()` : 6 nouveaux tests (accumulation, offset passé à l'API, guards hasMore/query/loadingMore, reset en erreur)

**DocumentCard — onglet "Texte extrait" :**
- Ajout système d'onglets "Métadonnées" | "Texte extrait" avec indicateur actif (bordure bleue)
- Chargement paresseux du texte : `GET /documents/{id}/text` appelé uniquement à l'activation de l'onglet
- Bouton "Copier" avec feedback "Copié !" (2 secondes) via `navigator.clipboard`
- Compteur de caractères affiché dans la toolbar de l'onglet texte
- Reset de l'état texte quand `documentId` change

**Tests backend — search pagination :**
- `test_search_pagination.py` : 9 tests
  - Champs `has_more/offset/limit` présents dans toute réponse
  - `has_more=false` si résultats < limit
  - `has_more=true` si résultats > limit
  - Décalage correct entre page 1 (offset=0) et page 2 (offset=20) — IDs non-chevauchants
  - Offset négatif rejeté (422)
  - Offset par défaut = 0
  - Total stable entre pages
  - Filtre catégorie appliqué avant pagination (15 rapports sur 25 docs = total=15)

---

## [v1.0.0] — 2026-04-13

### Production-ready : Outillage + Pagination GED + Tests generate

**Makefile :**
- `make help` : liste toutes les cibles avec documentation inline
- `make up / down / logs / build / restart` : cycle de vie Docker
- `make test / test-backend / test-frontend / test-e2e / test-e2e-mocked` : tous les tests
- `make migrate / migrate-create / migrate-history / migrate-downgrade` : gestion Alembic
- `make dev-backend / dev-frontend / install / install-playwright` : développement local
- `make lint / lint-backend / lint-frontend / format / typecheck` : qualité de code
- `make health` : vérification état Tika + Ollama + backend en une commande
- `make clean / clean-docker / reset` : nettoyage environnement

**Pagination GED (backend + frontend) :**
- `GET /search` : ajout paramètre `offset` (ge=0), retourne `has_more`, `offset`, `limit` dans la réponse
- `searchApi.search()` : paramètre `offset` ajouté dans le type TypeScript
- `gedStore` : ajout `hasMore`, `currentOffset`, `loadingMore`, action `loadMore()` (accumulation des résultats)
- `GEDPage` : bouton "Charger plus de résultats" (visible si `hasMore`), spinner pendant `loadingMore`, message "Tous les N résultats" quand complet

**Tests backend — generate router :**
- `test_generate_router.py` : 14 tests
  - `TestListModels` : retour modèles Ollama, fallback si indisponible, format `{name}`
  - `TestGenerateReport` : document_ids vide (400), UUID invalide (400), document inexistant (404), prompt vide (422), rapport avec doc existant (200 + job_id + stream_url), modèle par défaut
  - `TestGenerationStatus` : job inexistant (404), ID invalide (400), statut après création
  - `TestConstruireContexte` : contexte simple, doc sans texte ignoré, troncature marquée, plusieurs documents

**Corrections E2E :**
- `mockModelsAPI` : route corrigée de `**/api/tags` → `**/api/generate/models` (proxy backend, pas Ollama direct)

---

## [v0.5.0] — 2026-04-13

### Migrations Alembic + Tests E2E Playwright

**Migrations Alembic (production-ready) :**
- `alembic.ini` : configuration Alembic avec async, template de nommage daté
- `alembic/env.py` : env async compatible asyncpg, lit `DATABASE_URL` depuis l'environnement
- `alembic/script.py.mako` : template de migration avec type hints
- `alembic/versions/20260413_0001_initial_schema.py` : migration initiale complète
  - Extensions : `vector`, `pg_trgm`
  - Tables : `documents`, `metadonnees_ia`, `embeddings` (colonne `vector(4096)`), `versions`, `templates`, `prompts_presets`, `jobs`, `dossiers_surveilles`
  - Index : trgm pour nom, GIN pour full-text, IVFFlat pour embeddings, GIN pour tags

**Tests E2E Playwright :**
- `playwright.config.ts` : config Chromium, retries CI, webServer Vite auto, reporters HTML
- `package.json` : scripts `test:e2e` et `test:e2e:ui`, dépendance `@playwright/test`

**Tests E2E sans backend (mocked) :**
- `e2e/fixtures.ts` : données mock, helpers `mockDocumentsAPI`, `mockSearchAPI`, `mockFoldersAPI`, `mockTagsAndCategoriesAPI`, `mockModelsAPI`, `mockHealthAPI` + fixture `mockedPage`
- `e2e/mocked/reports-mocked.spec.ts` : documents dans la liste, sélection + compteur, activation bouton générer, tout sélectionner/désélectionner
- `e2e/mocked/ged-mocked.spec.ts` : catégories/tags sidebar, résultats de recherche, score, panneau latéral, effacer, filtre par tag

**Tests E2E avec backend réel :**
- `e2e/navigation.spec.ts` : page par défaut, sidebar, navigation entre pages, layout de base
- `e2e/reports.spec.ts` : prompt editor, modes de sortie (rapport/template/classement), validation formulaire
- `e2e/ged.spec.ts` : barre de recherche, modes, état vide, drag & drop
- `e2e/upload.spec.ts` : zone dropzone, types de fichiers, retour API upload

**Autres :**
- `requirements.txt` : ajout `aiosqlite==0.20.0` pour les tests SQLite async

---

## [v0.4.0] — 2026-04-13

### Phase 4 — Polish : Tests + Templates + n8n

**Tests backend (pytest) :**
- `conftest.py` : fixtures SQLite en mémoire, mocks Tika/Ollama/EmbeddingService, client HTTP de test
- `test_chunker.py` : 9 tests unitaires pour `chunk_text()` (vide, taille, overlap, couverture)
- `test_hash_utils.py` : 6 tests pour `compute_sha256()` (cohérence, format, hash connu, 5 MB)
- `test_extraction.py` : tests `_extraire_json` + 7 tests intégration `ExtractionService` (déduplication, erreurs Tika/Ollama, création MetadonneeIA)
- `test_export_router.py` : endpoints DOCX/PDF + `_nom_export` (sanitisation, troncature, horodatage)
- `test_search_service.py` : pondération fusion 40/60, union IDs, fallback embedding
- `pytest.ini` : `asyncio_mode = auto`, `testpaths = tests`

**Tests frontend (vitest) :**
- `__tests__/setup.ts` : stub `EventSource`, `crypto.randomUUID`, `import.meta.env`
- `stores/documentStore.test.ts` : 13 tests (sélection, fetch, delete, upload jobs)
- `stores/reportStore.test.ts` : 12 tests (setters, streaming, historique, erreurs)
- `stores/gedStore.test.ts` : 13 tests (recherche, filtres, tags, catégories)
- `hooks/useReport.test.ts` : logique `canGenerate` + `generate()` avec selectedIds
- `utils/typeUtils.test.ts` : 16 tests (statuts, poids fusion, pagination, sanitisation, formatTaille)
- `vite.config.ts` : configuration vitest (globals, jsdom, setupFiles, coverage)

**Services backend complétés :**
- `TemplateFiller` : detect_fields → prompt LLM → parse JSON → docxtpl.render → export DOCX
- `FolderWatcher` : polling async, mtime comparison, fichiers cachés filtrés
- `SearchService` : `_fusionner()` 40/60, recherche sémantique avec fallback, `_charger_resultats()`
- `GEDService` : `get_documents()`, `detect_duplicate()`, `get_stats()`
- `ExportService` : CSS complet weasyprint PDF, parser ligne par ligne python-docx DOCX
- `ReportGenerator` : `generate_stream()`, `build_context()`, `_charger_textes()`
- `main.py` : seed prompts idempotent depuis `scripts/seed-prompts.json` au startup

**Workflows n8n :**
- `folder-watcher.json` : ScheduleTrigger (5 min) → GET /api/folders → POST /api/folders/{id}/scan
- `indexer.json` : Cron (2h) → GET documents extracted/error → POST /api/extract/{id} → log
- `report-pipeline.json` : Webhook POST → validate → POST /api/generate/report → respondToWebhook

---

## [v0.3.0] — 2026-04-13

### Phase 3 — GED avancée

**Composants GED :**
- `DocumentCard` : fiche complète (métadonnées, résumé éditable, entités, tags, versions, actions)
- `TagManager` : tags éditables inline (ajout/suppression, `PATCH /api/documents/{id}/metadata`)
- `VersionHistory` : historique des versions avec diff résumé par IA
- `SearchBar` : toggle type (Hybride/Texte/Sémantique), loading state, submit/clear
- `CategoryBrowser` : filtre actif avec ✕, click → setFilters + search()

**Composants reports complétés :**
- `PromptPresets` : dropdown groupé par catégorie, overlay + outside click
- `GenerateButton` : lecture selectedIds + prompt + isGenerating, Loader2 animate-spin
- `OutputMode` : sélecteur 3 modes (rapport libre, remplir template, classement)
- `TemplateUpload` : upload template DOCX + détection champs {{ }} via API

**Composants fichiers complétés :**
- `FileCard` : dot statut coloré, toggle CheckSquare/Square, hover actions (relance/suppression)
- `FolderSelector` : navigation arborescence filesystem via API browse, sélection dossier

**Composants common complétés :**
- `ErrorBoundary` : getDerivedStateFromError, retry button, componentDidCatch

**Hooks :**
- `useDocuments` : wrapper documentStore + `selectedCount`
- `useReport` : wrapper reportStore + `canGenerate` + `generate()`
- `useSearch` : wrapper gedStore
- `useDropZone` : react-dropzone + uploadFiles, 9 types MIME acceptés

**Pages mises à jour :**
- `ReportsPage` : OutputMode selector, TemplateUpload conditionnel, GenerateButton, badge sélection
- `GEDPage` : panneau latéral DocumentCard (w-80, wired avec selectedDocId)

**Backend :**
- Router `search.py` : correction GROUP BY sémantique, endpoint `PATCH /api/documents/{id}/metadata`

---

## [v0.2.0] — 2026-04-13

### Backend — Implémentation complète Phase 1 + 2

**Pipeline d'extraction :**
- `ExtractionService.process_file()` : hash SHA256 → dédup → Tika → enrichissement IA (Ollama) → embeddings pgvector
- `ExtractionService.process_zip()` : extraction de chaque fichier ZIP via Tika `/rmeta`
- `EmbeddingService.embed_document()` : chunking → embed par chunk + fallback modèle
- Prompt d'enrichissement IA → JSON parsé robustement (gère ```json```, texte brut, extraction regex)

**Routers FastAPI implémentés :**
- `/api/upload` — multipart + background tasks + polling jobs
- `/api/extract` — status jobs, relance
- `/api/documents` — CRUD + pagination + filtres (statut, extension, source, nom)
- `/api/generate` — génération rapport + SSE streaming temps réel
- `/api/search` — recherche hybride (PostgreSQL full-text 40% + pgvector cosine 60%)
- `/api/export` — Markdown → PDF (weasyprint) + DOCX (python-docx)
- `/api/folders` — CRUD dossiers surveillés + scan en background + browse filesystem
- `/api/prompts` — CRUD prompts pré-enregistrés
- `/api/templates` — upload DOCX + détection champs `{{ champ }}`
- `main.py` — startup : init DB + health check Tika/Ollama (non bloquant)

### Frontend — Interface complète Phase 2

**Couche données :**
- `api/index.ts` : fonctions typées pour tous les endpoints backend
- `documentStore` : liste, sélection multi, upload + polling jobs, delete, relance
- `reportStore` : prompt, modèle, génération SSE, historique, export
- `gedStore` : recherche hybride, filtres, tags, catégories

**Composants :**
- `Sidebar` : navigation + indicateur version
- `Header` : statut Tika/Ollama (ping toutes les 30s)
- `Toast` : système notifications (success/error/info)
- `DropZone` : drag & drop fichiers/ZIP avec react-dropzone + feedback visuel
- `FileExplorer` : liste documents avec statut coloré, sélection multi, actions
- `PromptEditor` : textarea + dropdown presets + sauvegarde API
- `ModelSelector` : dropdown modèles Ollama chargés dynamiquement
- `ReportPreview` : aperçu Markdown rendu + streaming cursor + export PDF/DOCX

**Pages :**
- `ReportsPage` : layout 3 colonnes (fichiers | config | résultat)
- `GEDPage` : recherche hybride + filtres catégories/tags + grille cartes
- `SettingsPage` : gestion dossiers surveillés + état services + ajout/scan/suppression

---

## [v0.1.0] — 2026-04-10

### Ajouté
- Structure complète du projet (backend, frontend, scripts, documentation)
- Configuration Docker Compose avec volumes mappés sur l'hôte (aucune donnée dans les conteneurs)
- Squelette FastAPI avec tous les modules, routers, services, modèles
- Squelette React + Vite + TailwindCSS avec tous les composants
- Configuration du logging structuré (structlog JSON)
- Schéma PostgreSQL + pgvector (init-db.sql)
- Stubs workflows n8n (folder-watcher, indexer, report-pipeline)
- Documentation initiale (architecture, API, DB, guides)
- .gitignore adapté au projet
- CHANGELOG.md (ce fichier)

### Infrastructure
- PostgreSQL 16 + pgvector : données sur `./data/postgres/` (hôte)
- Uploads : `./storage/uploads/` (hôte)
- Exports : `./storage/exports/` (hôte)
- Templates : `./storage/templates/` (hôte)
- Logs : `./logs/` (hôte)
- Documents surveillés : chemin configurable via `DOCUMENTS_ROOT` dans `.env`

---

## Roadmap versions

| Version | Contenu | Statut |
|---------|---------|--------|
| `v0.1.0` | Scaffold + structure | ✅ |
| `v0.2.0` | Backend complet (Tika + Ollama + DB) + Frontend Phase 2 | ✅ |
| `v0.3.0` | GED avancée (DocumentCard, TagManager, VersionHistory, panneau latéral) | ✅ |
| `v0.4.0` | Polish : tests, services complets, n8n workflows | ✅ |
| `v0.5.0` | Migrations Alembic + tests E2E Playwright | ✅ |
| `v1.0.0` | Makefile + pagination GED + tests generate router | ✅ |
| `v1.1.0` | Onglet texte extrait + tests pagination + gedStore tests | ✅ |
| `v1.2.0` | test_documents_router + test_prompts_router + useDocuments/useSearch tests | ✅ |
