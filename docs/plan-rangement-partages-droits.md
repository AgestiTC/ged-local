# Plan — Rangement : arborescence cible, lecteurs réseau et droits par groupe (avec NetSight MATO)

> **État :** plan écrit le 21/12/2026 ; **D1 à D8 validées par Thomas le 21/12** ; **étape 1 livrée** (NetSight v0.4.217,
> en prod) ; **étapes 2 à 5 en prod** (Matothèque v1.358.0, v1.360.0, v1.362.0, v1.364.0) ; **étape 6 en prod** (v1.365.0) ; **étape 7 faite le 22/12** (aide BookStack, docs ; recette sur les vraies données du NAS en pile jetable : 76 gestes), sauf la **recette en prod**, par Thomas dans l'interface — au 23/12, NetSight prod n'a toujours pas de clé Matothèque.
> ROADMAP : § 4 Rangement, item « Partages & droits ».

> *Origine (21/12/2026)*, Thomas : « dans RANGEMENT l'IA me suggère une arborescence et les lecteurs
> réseau nécessaires, avec les droits par groupe et quels utilisateurs dans le groupe. Matothèque peut
> s'aider de NetSight-MATO pour cela ! »

## Besoin

Aujourd'hui le Rangement range **des fichiers dans des dossiers** d'un partage donné (plan de classement,
règles puis IA, lots annulables). Il ne dit rien du **niveau au-dessus** : quels partages devraient
exister, qui y a droit, par quel groupe, et quel lecteur réseau chacun doit monter. Ce niveau a été
étudié à la main le 13/11/2026 ([plan-reorganisation-nas-mato.md](plan-reorganisation-nas-mato.md) :
14 comptes, 8 groupes, matrice des droits cible, convention `fam-`/`pro-`/`sys-`/`bkp-`, décisions
D1 à D10) mais il n'existe **nulle part dans l'application** : ni les groupes, ni les comptes, ni les
ACL, ni les lecteurs. Thomas veut que l'IA le **propose** dans Rangement, qu'il le **valide** là, et
que ça serve ensuite.

## Ce qu'on a déjà, et où

| Donnée | Qui l'a | Comment |
|---|---|---|
| Partages, comptes, groupes **avec membres**, ACL de racine de NAS-MATO | **NetSight MATO** (`sites.nas_data` : `shares[].acl`, `comptes[]`, `groupes[].membres`) | lu par le proxy `192.168.42.200:8092` via `SYNO.Core.Share.Permission` ; le module `synology_collect_acces` est **livré mais jamais activé** sur le proxy MATO (format ACL « supposé », étape 6 de NetSight ouverte) |
| Diagnostic des droits D1-D10, « modèle cible » par groupes, actions (`remplacer_compte_par_groupe`, `retirer_everyone`) | NetSight (`/api/sites/{id}/nas/droits/*`, `services/droits_prompts.py`) | rédigé par l'IA via l'AIGUILLEUR |
| Référence approuvée des accès + **écarts** | NetSight (`acces_nas_reference`, `/nas/acces`) | « NetSight observe, il ne corrige pas » |
| Taille et contenu des grands dossiers par partage | Matothèque (Carte inventaire, `inv_entrees`) | scan SMB avec `svc-rangement` |
| Catégorie dominante d'un dossier, qui ouvre quoi à qui | Matothèque (`plan_categories`, `acces_ouvertures`) | |
| Personnes ↔ compte DSM ↔ groupes SSO | Matothèque (`utilisateurs.identifiant`, `.groupes`) | |
| Lecteurs réseau mappés (`T:`, `X:`, `K:`, `P:`, `O:`, `L:`, `U:`, `W:`) | **personne en base**. L'agent de poste NetSight les lit (`network_drives`) mais ne les envoie pas au serveur ; le plan du 13/11 les cite de mémoire | |
| Annuaire AD/LDAP | n'existe pas : NAS-MATO est en comptes locaux | |

**Ce qui manque** : un lien NetSight → Matothèque (NetSight n'a **aucun jeton d'application** ; le
seul modèle est `ha_lecture_cle`, une clé à empreinte SHA-256 qui n'ouvre qu'une route à HA-MATO), les
lecteurs réseau, et le moteur qui transforme tout ça en proposition validable.

## Cible

Dans **Rangement**, un onglet **« Partages & droits »** qui montre, côte à côte, **l'actuel** (relevé
NetSight) et **la cible** (règles puis IA locale), en trois volets :

1. **Arborescence** : les partages cibles et leurs dossiers de premier niveau, avec pour chacun le
   domaine (`fam-`, `pro-`, `sys-`, `bkp-`), le propriétaire, la description et ce qu'il reprend
   (ex. `fam-documents` ← `Partage-Nas-Mato` + `homes/Tom` hors Photos). Affiché avec l'explorateur
   commun (`components/explorateur/`).
2. **Droits** : la matrice **groupe × partage** (É / L / —), et sous chaque groupe **ses membres**
   (comptes DSM, reliés aux personnes connues de Matothèque). Les ACL citent des groupes, jamais des
   personnes ; `everyone` n'apparaît nulle part ; les comptes de service ont le strict nécessaire.
3. **Lecteurs réseau** : par personne (donc par groupe), la lettre et le chemin à monter, et ce qui
   doit disparaître (`homes` ne se monte plus).

Thomas **valide, refuse ou corrige ligne par ligne**, comme les propositions du plan de classement.
Rien n'est appliqué par Matothèque : la sortie est une **feuille de route DSM** (gestes ordonnés), un
**export au format de la référence NetSight** (pour que NetSight surveille ensuite les écarts) et un
**script `net use`** par personne, à lancer soi-même.

## Décisions (recommandations, à valider par Thomas)

| # | Question | Recommandation |
|---|---|---|
| D1 | D'où viennent comptes, groupes et ACL ? | **De NetSight MATO**, par une route de lecture dédiée et une clé propre à Matothèque (modèle `ha_lecture_cle`), jamais par un compte NetSight de personne. **Repli** : import d'un fichier JSON (le payload du proxy) quand NetSight est indisponible. Matothèque **ne lit jamais DSM elle-même** : une seule source des droits |
| D2 | Nommage des groupes | **Par rôle** (`grp-famille`, `grp-pro`, `grp-medias`, `grp-logitheque`, `grp-services`), comme tranché le 13/11 (D5 du plan NAS), et `app-*` pour les applications. Pas de `<partage>-lecture/-ecriture` (une personne y serait dans dix groupes) |
| D3 | Les lecteurs réseau actuels | **Déclarés à la main** dans l'onglet (lettre, chemin, poste) au départ ; l'agent de poste Matothèque les relèvera plus tard (`net use`), **option**, pas dans ce plan |
| D4 | Matothèque écrit-elle dans DSM ? | **Jamais.** Feuille de route + exports. Même règle que NetSight (« observe, ne corrige pas ») et que le Rangement (seul le déplacement de fichiers est automatisé) |
| D5 | Que devient la cible validée ? | Elle est **exportée au format `acces_nas_reference` de NetSight** ; Thomas la charge comme référence approuvée, NetSight signale ensuite les écarts. Matothèque propose, NetSight surveille |
| D6 | Quelle IA, avec quelles données ? | **IA locale seulement** (usage `classement_plan`, refus GECO codé comme pour les usages de fond) : les noms de comptes, de groupes, de partages et les ACL sont des données d'infrastructure. Jamais de contenu de fichier, seulement des métadonnées |
| D7 | Point de départ de la cible | **Le plan du 13/11** (§ 4 et 5 : groupes, matrice, correspondance des partages) chargé comme **gabarit**, puis complété par les règles et l'IA. On ne repart pas de zéro |
| D8 | Aide | Page dans **BookStack** (livre *Matothèque › Utilisation*, « Rangement › Partages & droits ») + lien « Comment ça marche ? » dans l'onglet, comme les autres modules |

## Étapes

### Étape 1 — NetSight MATO : une lecture pour Matothèque *(dépôt NetSight, Python)*

- Route `GET /api/sites/{id}/nas/export-droits`, **lecture seule**, qui rend `shares[]` (nom, volume,
  description, `acl[]`), `comptes[]`, `groupes[]` (avec `membres`), le diagnostic D1-D10 et la date du
  relevé — tirés de `nas_data`, rien de recalculé.
- Authentification par **clé dédiée** `matotheque_lecture_cle`, générée dans NetSight comme
  `ha_lecture_cle` (empreinte SHA-256 en table `config`, route `/api/config/matotheque-lecture-cle`),
  valable pour **cette route seule** et un site seul.
- ~~Activer `synology_collect_acces` sur le proxy MATO~~ **déjà fait** (constaté le 21/12 dans la
  mémoire NetSight : module actif, référence posée le 18/11, formats `SYNO.Core.ACL` confirmés en vrai
  le 21/12 sur les captures de Thomas : 18 comptes, 9 groupes, ACL de racine lues).
- **Acceptation** : `curl` avec la clé rend les 14 comptes, 8 groupes avec membres et les ACL de
  racine de `docker`, `homes`, `Associations` ; sans clé → 403 (convention NetSight, comme la clé de
  HA-MATO ; 503 tant qu'aucune clé n'est générée) ; la clé n'ouvre aucune autre route.
- **État au 21/12/2026 : CODÉE** dans NetSight (branche `feature/droits-nas`, commit `4054eaf`,
  `src/api/lecture_matotheque.py`, 22 tests sur le jeu réel, carte « Lecture par Matothèque » dans
  Paramètres › Intégrations avec choix du site). La clé est **liée à un site** (`matotheque_lecture_site`).
  **21/12 (soir)** : fusionnée dans `develop` (c223475), `develop → main` (4ad7bd8) et **tag `v0.4.217`**
  poussé sur demande de Thomas ; la CI construit les images, la promotion suit quand elle est verte.
  Reste côté Thomas : NetSight › Paramètres › Intégrations › *Lecture par Matothèque* › site MATO ›
  **Générer la clé**, et noter le numéro du site affiché à côté.
- **Hors périmètre** : écriture vers DSM, lecture des sous-dossiers, lecteurs réseau.

### Étape 2 — Matothèque : connecteur NetSight et relevé *(backend)*

- Table `netsight_connecteur` (`url` réseau local seulement, `site_id`, `cle_chiffree` Fernet,
  `dernier_essai`, `dernier_etat`), `services/netsight/client.py` (transport remplaçable, délais, taille
  max, aucune redirection, clé jamais journalisée) et `reglages.py` (`ouvrir`), sur le patron de
  `services/medias_recherche` et `services/plaud`.
- Routes `GET|PUT|DELETE /api/netsight/reglages`, `POST /api/netsight/reglages/tester`,
  `POST /api/netsight/releve` (relève et stocke), `POST /api/netsight/releve/import` (fichier JSON de
  repli, D1). Administrateur seul, interdit aux jetons.
- Table `nas_releves` (`id`, `source` netsight|import, `releve_le`, `donnees` JSONB, `empreinte`) :
  on garde l'historique, le dernier fait foi.
- Section **Paramètres › Intégrations › NetSight (MATO)** : URL, site, clé (`SecretEnregistre`), Tester,
  Oublier, « Relever maintenant », date du dernier relevé.
- **Acceptation** : contre un faux NetSight, Tester → ok ; relevé stocké ; mauvaise clé → « refuse » ;
  URL hors LAN → 422 ; la clé n'apparaît dans aucun journal ni aucune réponse.
- **État au 21/12/2026 : CODÉE** (`backend/models/netsight.py`, `services/netsight/{client,reglages,releves}.py`,
  `routers/netsight.py`, 15 tests contre un faux NetSight ; `components/settings/NetsightReglages.tsx`, 6 tests).
  Écarts au plan, assumés : une adresse hors LAN rend **400** (comme PLAUD et lycostorrent, pas 422) ; un état
  **`sans_cle`** distingue « NetSight n'a pas généré de clé » (503 côté NetSight) de « clé refusée » (403) ; un
  relevé **identique au précédent n'est pas réécrit** (empreinte SHA-256 du JSON canonique, `nouveau: false`) ;
  `GET /api/netsight/releves` et `/releves/{id}/donnees` donnent l'historique, que l'étape 3 lira. Le bouton
  « Déposer un relevé JSON » (repli D1) marche sans aucun réglage NetSight.
  **Réglage à saisir par Thomas** : Paramètres › Intégrations › NetSight (MATO) : adresse `http://192.168.42.83:8095`,
  numéro du site MATO et la clé générée dans NetSight (voir étape 1).

### Étape 3 — Modèle de la cible et gabarit du 13/11 *(backend)*

- Tables `partages_cible` (`nom`, `domaine` fam|pro|sys|bkp|systeme, `description`, `proprietaire`,
  `reprend` JSONB = partages/dossiers actuels repris, `statut` proposee|validee|refusee, `par`
  gabarit|regle|ia|humain, `raison`), `partages_cible_dossiers` (dossiers de 1er niveau),
  `groupes_cible` (`nom`, `genre` grp|app|systeme, `membres` JSONB, `statut`, `par`, `raison`),
  `droits_cible` (`partage_id`, `groupe_id`, `droit` E|L|—, `statut`, `par`, `raison`),
  `lecteurs_cible` (`personne`, `lettre`, `chemin`, `action` garder|monter|retirer, `statut`).
- `services/partages/gabarit.py` : charge le § 4 et le § 5 du plan du 13/11 (groupes, matrice,
  correspondance) comme propositions `par=gabarit` (D7). Idempotent.
- Migration numérotée ; `routers/partages_cible.py` : lecture, décision par ligne
  (`validee|refusee`, correction), remise à zéro d'un volet.
- **Acceptation** : le gabarit charge `grp-famille` (Tom, MLB), la matrice É/L du § 4.3 et les
  correspondances du § 5.2 ; une décision est horodatée et signée ; le recalcul ne touche pas une ligne
  validée ou refusée.
- **État au 21/12/2026 : CODÉE** (`backend/models/partages_cible.py`, `services/partages/gabarit.py`,
  `routers/partages_cible.py`, 7 tests qui couvrent l'acceptation point par point). Écarts au plan, assumés :
  **pas de migration numérotée** (tables neuves, créées au démarrage comme les autres) ; la décision prend aussi
  le retour à `proposee`, qui efface la signature ; une **correction** (`PATCH`) marque la ligne `par=humain` et la
  **valide** du même geste (corriger, c'est décider) ; la **remise à zéro** d'un volet efface les propositions
  seules, ou tout sur demande (`tout: true`), et un partage emporte ses dossiers et ses droits ; le gabarit porte
  en plus l'`action` de chaque partage (renommer, déplacer, garder, créer, trier), ses `dependances`, un `ordre`
  d'affichage, et les lecteurs réseau de Tom (§ 6.2). Un partage **renommé à la main** reste tel quel, mais le
  gabarit rechargé reproposera l'ancien nom à côté (clé = nom) : à refuser alors d'un clic, ou à régler à l'étape 5.

### Étape 4 — Moteur de proposition : règles puis IA locale *(backend)*

- `services/partages/regles.py`, appliquées **avant** l'IA sur le relevé NetSight : (R1) une ACE
  nominative → proposer le groupe de rôle de la personne ; (R2) `everyone` → retirer, proposer le
  groupe ; (R3) un compte de service hors de `grp-services` → l'y mettre ; (R4) un membre de
  `administrators` qui n'est pas `tclement` → sortir, sauf exception validée ; (R5) préfixe de
  domaine manquant → renommage proposé (hors partages système, `docker`, `Scan`) ; (R6) un home monté
  en lecteur → retirer ; (R7) un partage sans description → en proposer une d'après son contenu.
- `services/partages/proposer.py` + prompt `rangement.arborescence` dans le registre (`sortie="json"`,
  usage `classement_plan`, **local seulement** : l'usage est ajouté à la liste des usages qui refusent
  GECO, D6). Contexte donné à l'IA : relevé NetSight (noms, groupes, ACL), grands dossiers et tailles
  (Carte), catégorie dominante GED par dossier, personnes et leur compte DSM, lignes déjà validées.
  Réponse : `{partages:[…], groupes:[…], droits:[…], lecteurs:[…]}` avec `raison` et `confiance` par
  ligne ; une ligne qui cite un compte, un groupe ou un partage **absent du relevé** est rejetée.
- Tâche du worker `partages_proposer` (verrou, progression, `CarteOccupee` géré), déclenchée par
  « Proposer » ; jamais la nuit, jamais sans clic.
- **Acceptation** : sur le jeu de test de NetSight (`nas_mato_audit_2026_11.json`), les règles
  produisent seules : retrait des 6 `everyone` de `docker`, `grp-famille` à la place des ACE `Tom`/`MLB`
  de `Partage-Nas-Mato`, `netsight`/`ServiceHA` hors `administrators` à confirmer ; un faux modèle qui
  invente le compte `bob` voit sa ligne rejetée ; un appel avec le bouton IA GECO reste local.
- **État au 21/12/2026 : CODÉE** (`services/partages/{regles,proposer,taches}.py`, prompt `rangement.arborescence`,
  route `POST /api/rangement/partages/proposer`, 9 tests sur le jeu de NetSight `nas_mato_audit_2026_11.json`, copié
  dans `backend/tests/donnees/`). L'acceptation est vérifiée point par point. Écarts, assumés : les règles **ne
  touchent pas non plus une proposition du gabarit** (le plan étudié vaut mieux qu'une règle générique), sauf R7 qui
  remplit une description vide ; leurs propositions sont **recalculées à chaque passage** (ce que le relevé ne justifie
  plus disparaît) ; l'usage déclaré est `analyse` (le modèle est celui de `classement_plan`) plutôt qu'un usage de fond
  nouveau, car la tâche est un clic — le « local seulement » tient par construction : le modèle demandé n'est jamais lu,
  et le worker n'ouvre GECO qu'aux types de tâches de sa liste ; `connexion_interdite` **n'est pas** un critère de
  compte de service (Tom et MLB l'ont aussi sur le NAS MATO) : ce sont les comptes du plan et les motifs de nom ; la
  catégorie GED dominante par dossier n'est pas donnée à l'IA (la Carte donne déjà les grands dossiers) ; une carte
  occupée rend la tâche « partielle » (règles gardées, message à l'écran) plutôt qu'en échec.

### Étape 5 — Écran Rangement › « Partages & droits » *(frontend)*

- `pages/RangementPage.tsx` : onglet `partages`. `components/rangement/partages/` :
  `Arborescence.tsx` (explorateur commun, actuel | cible, « reprend »), `MatriceDroits.tsx` (groupes en
  lignes, partages en colonnes, É/L/— cliquables, membres dépliables avec la personne Matothèque en
  face du compte DSM), `Lecteurs.tsx` (par personne, lettre + chemin, garder/monter/retirer),
  `Ecarts.tsx` (actuel vs cible, compteur par volet).
- Boutons : « Relever (NetSight) », « Proposer » (règles seules | règles + IA locale), par ligne
  « Valider / Refuser / Corriger », « Tout valider ce volet ».
- `api/partages.ts` ; `useQuery` ; `usePolling` sur la tâche ; aucune API `navigator.clipboard` ou
  `crypto.randomUUID` directe (helpers `utils/clipboard.ts`, `utils/uuid.ts`).
- **Acceptation** (vitest + pile jetable) : la matrice affiche un É validé en plein et un É proposé en
  pointillé ; refuser une ligne la grise sans la perdre ; la liste des membres montre « Tom — Thomas »
  quand `utilisateurs.identifiant = Tom`.
- **État au 21/12/2026 : CODÉE** (`components/rangement/partages/{PartagesDroits,Arborescence,MatriceDroits,Lecteurs,Ecarts,commun}.tsx`,
  `api/partages.ts`, onglet `partages` de `RangementPage` ; 6 tests vitest, dont l'acceptation point par point ; recette sur pile
  jetable avec le jeu `nas_mato_audit_2026_11.json` : gabarit + relevé importé + règles par le worker, les quatre volets
  capturés). Écarts au plan, assumés : les **écarts** sont calculés à l'écran (fonction pure `calculerEcarts`), aperçu avant la
  feuille de route ordonnée de l'étape 6 ; l'**actuel** est lu par `GET /api/netsight/releves/{id}/donnees` (pas de route
  nouvelle) ; une route **`POST …/{volet}/valider-tout`** a été ajoutée côté backend pour « Tout valider ce volet » ; **pas de
  création de ligne à la main** (une case vide de la matrice n'est pas cliquable : « Proposer » ou le gabarit les posent, une
  ligne existante se corrige) ; `usePolling` plutôt que `useQuery` (3 s pendant une tâche, 1 min au repos) ; un paramètre
  d'adresse `volet=` ouvre le bon volet ; le lien « Comment ça marche ? » attend la page BookStack de l'étape 7.

### Étape 6 — Sorties : feuille de route DSM, référence NetSight, lecteurs *(backend + frontend)*

- `GET /api/partages/feuille-de-route.md|.pdf` : gestes DSM **ordonnés** selon le § 10 du plan du
  13/11 (ajouter les groupes aux ACL **avant** de retirer les personnes ; ACE `Tom` sur `homes` en
  dernier ; renommages branchés avec leur service), chacun avec la ligne validée qui le justifie.
- `GET /api/partages/reference-netsight.json` : la cible validée au format `acces_nas_reference` de
  NetSight (D5), avec la date et l'auteur de la validation.
- `GET /api/partages/lecteurs/{personne}.cmd` : script `net use` (monter / retirer) pour cette
  personne, téléchargé, **jamais exécuté** par Matothèque.
- **Acceptation** : la feuille de route d'un jeu validé ne retire aucune personne d'une ACL avant que
  son groupe n'y soit ; le JSON de référence est accepté par le validateur de NetSight (test croisé
  sur le schéma du dépôt NetSight) ; le `.cmd` ne contient que des `net use`.
- **État au 22/12/2026 : CODÉE** (`services/partages/sorties.py`, routes `GET /api/rangement/partages/sorties*` dans
  `routers/partages_cible.py`, 6 tests sur le gabarit entièrement validé face au relevé de test ; `components/rangement/partages/Sorties.tsx`,
  cinquième volet de l'onglet ; recette sur pile jetable : 69 gestes en 11 phases, PDF, référence, script). Écarts au plan, assumés :
  les routes vivent sous **`/api/rangement/partages/sorties/…`** (le préfixe du module), pas `/api/partages/…` ; le Markdown et le PDF
  sont **une route** (`?format=`) ; la référence est produite au format de `services/acces_nas.instantane` de NetSight (clés `comptes`,
  `groupes`, `droits`, `acl`, préfixes `g:`/`u:`, codes `RW|RO` et `LE|L`), **vérifié par la forme** et non par un validateur de NetSight,
  qui **n'en a pas** — NetSight n'a d'ailleurs **aucune route pour charger une référence** (sa route « approuver » prend l'état lu) : à
  ouvrir côté NetSight, et d'ici là le fichier sert à comparer ; le `.cmd` porte aussi `@echo off` et deux lignes `rem` ; la feuille
  découpe le § 10 en 12 phases (dont une pour la GED et une pour l'ACE `Tom` de `homes`), un geste `svc-ged` « dossier par dossier » n'est
  jamais un ajout à la racine, `administrators` est toujours attendu dans une ACL, et une ACE `deny` (celle de `netsight` partout) n'est
  jamais touchée ; sans relevé, la feuille ne porte que les gestes qui ne comparent pas à l'actuel (groupes, lecteurs), et le dit.

### Étape 7 — Recette, aide, documentation, livraison

- Recette sur une pile jetable avec le jeu de test NetSight, puis en prod avec un **vrai relevé**
  (étape 1 côté proxy : **Thomas**).
- `docs/aide/rangement-partages.md` → BookStack (D8) ; `docs/api.md` (routes NetSight et partages) ;
  CHANGELOG ; ROADMAP (§ 4 Rangement + renvoi dans l'épic NAS) ; mise à jour de
  `plan-reorganisation-nas-mato.md` (« la cible vit désormais dans Rangement »).
- Livraison par `/livrer` (Matothèque) ; NetSight livré par son propre rail.
- **État au 22/12/2026 : FAITE, sauf la recette réelle.** Recette sur pile jetable avec le jeu NetSight faite aux étapes 5
  et 6 (gabarit + relevé importé + règles + tout validé → quatre volets, 69 gestes, PDF, référence, script) ; aide
  `docs/aide/rangement-partages.md` **publiée dans BookStack** (livre *Matothèque*, chapitre *Utilisation*, titre exact
  « Rangement › Partages & droits », retrouvée par le lien « Comment ça marche ? » de l'onglet) ; `docs/api.md`, CHANGELOG,
  ROADMAP (§ 4, renvoi § 2) et `plan-reorganisation-nas-mato.md` (« la cible vit désormais dans Rangement ») à jour.
  **Recette sur les VRAIES données du NAS faite le 22/12** (pile jetable, pas la prod) : relevé réel de MATOHOME produit
  depuis la base de NetSight prod (18 comptes, 10 groupes, 20 partages, 7 alertes) déposé par « Déposer un relevé JSON »,
  gabarit (19 partages, 2 dossiers, 8 groupes, 28 droits, 8 lecteurs), règles seules (1 partage + 4 droits « R2 everyone »
  sur Associations, docker, surveillance), tout validé → **76 gestes en 11 phases**, PDF valide, référence NetSight
  (16 partages / 17 groupes / 18 comptes), script `net use` de Tom. À regarder au moment de décider : la phase 8 retire
  aussi `svc-ged` et `svc-rangement` de la racine de `homes` (le gabarit ne les cite pas sur homes).
  **Reste, et ne dépend pas du code** : la recette **en prod**, par Thomas dans l'interface — les routes `/api/rangement/*`
  et `/api/netsight/*` sont fermées aux automates (décision d'architecture n° 1), un agent ne peut donc pas la faire à sa
  place. **Commencée le 23/12 à 11 h** : clé générée sur NetSight prod (`https://netsightmato.tclement.fr`, site 1
  MATOHOME ; la clé n'y est conservée qu'en empreinte, à coller aussitôt dans Matothèque), connecteur enregistré et testé,
  **premier vrai relevé** reçu à 11 h 24 (18 comptes, 10 groupes, 20 partages, 20/20 ACL lues, aucune erreur), gabarit
  chargé à 11 h 26, **Proposer terminé à 11 h 54** (règles : 1 partage + 4 droits « everyone » ; IA locale : 18 lignes
  retenues, 0 rejet). Restent les décisions volet par volet, puis Sorties. Pièges vus pendant la recette : la page
  « État du proxy » de NetSight (« Synchroniser maintenant ») n'est pas « Relever maintenant » ; la section Intégrations de
  NetSight a trois blocs voisins (NetBox, HA-MATO, **Lecture par Matothèque**), seul le dernier compte.
  **Ce que le premier passage réel a appris sur le moteur** (corrigé et **livré en v1.367.3** le 23/12, après la recette, pour ne pas
  redémarrer le backend sous les clics de Thomas) : l'IA redisait **quatre partages du gabarit sous d'autres noms**
  (`Applications` → `pro-documents` alors que le gabarit le reprenait déjà), montait **deux lecteurs vers `\\NAS`** au lieu
  du NAS-MATO, et avait **réécrit la ligne gabarit « Tom T: »** — le bloc de `regles.ecrire` censé ne laisser passer que
  R6 (« retirer ») à travers les origines ne testait pas l'action. Trois garde-fous : seul un lecteur « retirer » corrige
  une ligne d'une autre origine ; un partage dont la source entière est déjà reprise sous un autre nom cible est rejeté ;
  un lecteur vers un serveur autre que ceux des lecteurs cibles et du NAS du relevé est rejeté. Le groupe
  `grp-administrateurs` (doublon d'`administrators`, membres réels) passe les contrôles : à refuser à la main.
  Second passage réel (13 h 37, en 1.367.3) : 18 rejets justes, mais la référence des garde-fous comptait les propositions
  ouvertes de l'IA elle-même (un lecteur `\\NAS` de la veille admettait ceux du jour) → **v1.367.4** : elles sont ignorées,
  et le NAS du gabarit est toujours admis (le relevé NetSight ne porte pas de nom d'hôte).
  Troisième passage (14 h 23, en 1.367.4) : cible propre, plus aucune ligne IA, « Tom T: » revenue par le gabarit — mais la
  réponse de l'IA (12 800 caractères, coupée au plafond de 4 000 jetons) avait été prise pour « rien à ajouter », statut ok
  → **v1.368.0** : réponse illisible = tâche « partielle » avec message, propositions IA conservées, plafond 8 000 jetons.
- **23/12, 15 h 23 (5ᵉ passage réel, nouveau relevé à 21 partages)** : R5 proposait `fam-fam-commun` pour `FAM-COMMUN`
  (préfixe comparé avec la casse). → **v1.368.1** : un nom déjà préfixé en majuscules ne reçoit que sa casse (`fam-commun`).
- **23/12, 15 h 52 (6ᵉ passage réel, en 1.368.1)** : `fam-commun` en place ; l'IA proposait `media-documents` (media/Series),
  `musique-documents` (music/Livres Audio), `photo-documents` (photo/MaTo) + droits, et `grp-administrateurs` avec 3 membres.
  → **v1.370.0, 5ᵉ garde-fou** : préfixe de domaine obligatoire (sauf partage actuel gardé) ; pas de partage taillé dans
  les dossiers d'un partage « garder » (`connus["inchanges"]`, calculé depuis la cible hors lignes IA ouvertes).
- **23/12 (v1.374.0)** : lien « Conseils d'autorisations des dossiers dans NetSight » dans l'en-tête de l'onglet → fiche du site
  NetSight `?onglet=nas` (clé `netsight` de `GET /rangement/partages`, bâtie depuis le connecteur). Le panneau « Comptes et
  droits » de NetSight ne se lie pas par l'URL : le chemin restant est dit dans l'info-bulle ; un lien profond serait côté NetSight.
  Même version : **« Voir l'arbre »** (demande de Thomas du 23/12) — l'arborescence cible en grand dans une fenêtre, page
  floutée, ✕, « Générer le PDF » (l'arbre seul : partages par domaine, dossiers ; `services/partages/arbre.py`, route
  `GET /rangement/partages/arborescence`, `ArbreCible.tsx`).
  Et, côté NetSight, une route pour **charger** la référence produite (D5), à ouvrir dans ce dépôt-là : `develop` n'a que
  `GET /sites/{id}/nas/acces` et `POST …/approuver` (l'état lu devient la référence) ; il manque un `POST …/nas/acces/reference`
  qui accepte le JSON de Matothèque (bloc `reference` = forme de `acces_nas.instantane`). **Codée le 23/12** sur la branche
  NetSight `feature/reference-matotheque` (nom validé par Thomas) : `POST /sites/{id}/nas/acces/reference` + bouton « Charger une
  référence » dans Comptes et droits ; 422 fichier illisible, 409 autre NAS ou module éteint, rien d'acquitté, écarts en alertes
  au relevé suivant. **Fusionnée dans `develop` le 23/12** (af4a06d) sur demande de Thomas ; reste côté NetSight : version et promotion.
- **23/12, 17 h 15** : PDF de l'arbre régénéré en 1.374.0 et vérifié en prod (« généré le 23/12/2026 à 17:15 », heure du foyer).
  La cible prod n'a encore aucune décision (0 validé, 23 à décider) : la suite est à Thomas, dans l'onglet.

## Risques

| Risque | Parade |
|---|---|
| Format réel de `SYNO.Core.ACL` différent du format supposé par NetSight | Étape 1 commence par la vérification sur un vrai partage ; Matothèque ne consomme que le schéma exporté par NetSight, pas le brut DSM |
| Thomas valide une cible, quelqu'un l'applique dans DSM dans le désordre et la GED perd ~53 000 fiches (ACE `Tom` sur `homes`) | La feuille de route impose l'ordre du § 8/§ 10 du plan NAS ; chaque geste rappelle sa dépendance (GED, licitis, Plex…) |
| Données d'infrastructure envoyées à GECO par le bouton de l'en-tête | Usage `classement_plan` refusé vers GECO au niveau du service (test figé), comme `enrichissement` |
| La clé NetSight ouvre plus que prévu | Clé **par route** et par site côté NetSight ; test « la clé n'ouvre aucune autre route » dans l'acceptation |
| Lecteurs réseau déclarés de mémoire, faux | Volet « Lecteurs » marqué « déclaré », pas « relevé » ; relevé par agent de poste en option plus tard (D3) |
| Deux cibles concurrentes (NetSight « modèle cible » IA, Matothèque) | D5 : Matothèque propose et valide, NetSight reçoit la référence et surveille ; le « modèle cible » de NetSight devient une entrée de plus du moteur, pas une seconde vérité |

## Hors périmètre (de ce plan)

- Appliquer quoi que ce soit dans DSM ou sur les postes.
- Lire les ACL des sous-dossiers (NetSight ne lit que la racine des partages).
- Un annuaire (AD/LDAP) : NAS-MATO reste en comptes locaux.
- Le déplacement des fichiers vers la nouvelle arborescence : c'est le plan de classement et ses lots,
  déjà en place.
