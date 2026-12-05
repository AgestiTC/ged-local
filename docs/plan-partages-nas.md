# Plan — Gestion des partages NAS dans la GED

> **État au 04/12/2026** : étape 1 ✅ (relevé contradictoire, § 5 bis), étape 2 ✅ (conception arrêtée, § 6). Rien n'est encore codé.
>
> *18/11/2026* : **en pause**, rien n'est codé. Entre-temps, le Rangement est passé par SMB avec son propre compte `svc-rangement` ([plan-rangement-sources-smb.md](plan-rangement-sources-smb.md)) : à relire avant de reprendre.

> **Statut** : réflexion, rien n'est codé (13/11/2026). Demande de Thomas : (1) voir ce qui est
> indexé aujourd'hui et le résumer ; (2) prévoir comment récupérer ces informations dans une
> indexation organisée partage par partage.
>
> Relevé fait en lecture seule sur la prod v1.171.0 : comptages SQL uniquement, aucun document lu.

## 1. Ce qui est indexé aujourd'hui

### Les sources

| Source | Type | Périmètre | Synchro auto |
|---|---|---|---|
| NAS-MATO | SMB | **tout le NAS** `192.168.42.200` (aucun partage précisé) | toutes les 60 min |
| Google Drive | cloud | racine du Drive | aucune |

Aucune fréquence particulière n'est réglée par dossier. Les documents portent tous
`source = 'watch'` : cette colonne ne distingue rien.

### Les documents, par partage

**283 394 fiches, 1 025 Go de fichiers décrits, base de 3,7 Go.**

| Partage | Fiches | Volume | Enrichies (IA) | Cataloguées (sans texte) | Avec vecteurs | Copies | Remarque |
|---|---:|---:|---:|---:|---:|---:|---|
| `homes` | 185 041 | 621 Go | 27 729 | 157 023 | 9 398 | 18 946 | 5 comptes ; surtout des images (99 230 jpg, 30 335 png) |
| `home` | 69 892 | 91 Go | 23 888 | 43 184 | 16 539 | 6 494 | **vue du même contenu que `homes`** (voir constat C1) |
| `music` | 23 668 | 289 Go | 23 222 | 342 | 19 530 | 3 697 | 22 984 mp3, presque tous passés par l'IA |
| `photo` | 2 593 | 11 Go | 2 500 | 82 | 2 499 | 0 | |
| `Partage-Nas-Mato` | 1 921 | 13 Go | 295 | 1 345 | 286 | 28 | **193 fiches « absentes »** |
| `Scan` | 25 | 15 Mo | 21 | 0 | 17 | 4 | |
| `Scans_Epson` | 4 | 0,7 Mo | 4 | 0 | 4 | 0 | synchro en échec (C4) |
| `Associations` | 2 | 0,4 Mo | 1 | 1 | 1 | 0 | |
| `Formation` | 1 | 0,1 Mo | 1 | 0 | 1 | 0 | |
| Google Drive | 239 | 204 Mo | 233 | 0 | 35 | 0 | |
| Divers (exemples locaux, 1 fiche Synology) | 8 | — | 8 | 0 | 8 | 0 | restes d'essais |

`homes` par compte : Tom 132 000 fiches (302 Go), tclement 51 505 (316 Go), MLB 1 525 (3 Go),
admin 6, julie 5.

Le partage `media` (films, séries) n'est **pas** indexé : aucune fiche.

### Ce que le relevé apprend

- **C1 — `home` et `homes` se recouvrent.** Sur un Synology, `home` est le dossier personnel du
  compte connecté, et `homes` contient les dossiers de tous les comptes. 15 519 fiches de `home`
  ont la même empreinte **et** le même chemin relatif qu'une fiche de `homes` ; 16 792 fiches de
  `homes` sont déjà marquées « copie » d'une fiche de `home`. Les 54 000 autres fiches de `home`
  n'ont pas (encore) leur jumelle sous `homes`. Le même fichier est donc indexé, synchronisé et
  parfois traité par l'IA sous deux adresses.
- **C2 — Les trois quarts de l'index sont des images sans texte** (201 000 fiches « cataloguées »),
  presque toutes dans `homes` et `home`.
- **C3 — La musique est passée par l'IA** : 23 222 fichiers enrichis et 19 530 avec vecteurs. À
  décider si c'est voulu : c'est du temps de carte graphique et des vecteurs pour des chansons.
- **C4 — 181 synchronisations en échec sur 1 127 en trois jours (16 %).** Deux causes, toujours
  les mêmes :
  - `photo` : cinq **fichiers posés à la racine du partage** sont pris pour des dossiers
    (« Unable to open directory »), 29 échecs chacun ;
  - `Scans_Epson` : le partage ne répond plus (« Unable to connect to shared device »), 36 échecs.

## 2. Comment le code rattache un document à sa source

Lu dans `main` (v1.171.0) :

- **Un document ne connaît pas sa source.** Il n'y a pas de colonne `source_id`. Le lien est son
  adresse : `smb://<hôte>/<partage>/<chemin>`. Le partage est donc déjà inscrit dans chaque fiche.
- **Supprimer une source ne supprime aucun document** (`DELETE /api/sources/{id}` efface la ligne
  de la source, rien d'autre).
- **La synchronisation travaille déjà par (partage, dossier de 1er niveau)** : un job
  `sync_source` par dossier, délimité par le préfixe de l'adresse.
- **Le planificateur déduit ces dossiers de l'index** (`_scopes_indexes`) : il relit l'adresse des
  283 000 fiches à chaque passage et n'en retient que les dossiers de 1er niveau qui contiennent
  déjà un document. Trois conséquences :
  - un **nouveau dossier** créé à la racine d'un partage n'est jamais découvert par la synchro
    automatique ;
  - un **fichier à la racine** d'un partage est traité comme un dossier (cause de C4) ;
  - un partage sans aucune fiche n'existe pas pour Matothèque.
- **Le compte rendu de synchro est rangé par dossier, sans le partage** (`dernier_sync_recap` a
  pour clés `/`, `/MLB`, `/Tom`) : deux dossiers de même nom dans deux partages s'écrasent.
- **Plusieurs fonctions raisonnent par hôte** (`_libelles_sources`, `_scopes_indexes`, le filtre
  de `organize.py`) : deux sources sur le même NAS seraient confondues.

## 3. Cible proposée

### Le principe

Le **NAS reste une source** (une connexion : hôte et compte). On lui ajoute la notion explicite
de **partage suivi** : une ligne par partage, qui porte ce qu'on règle aujourd'hui en bloc.

| Réglage | Aujourd'hui | Cible |
|---|---|---|
| Suivi ou non | implicite (il y a des fiches, ou pas) | une case par partage |
| Fréquence de synchro | une pour tout le NAS | une par partage, dossier par dossier si besoin |
| Compte rendu de synchro | par dossier, sans le partage | par partage, puis par dossier |
| Découverte | dossiers déjà indexés seulement | depuis la racine du partage, fichiers de racine compris |
| Traitement | le même partout | un profil par partage (C2, C3) |
| Panne | noyée dans les échecs | « ce partage ne répond plus », visible |

### Pourquoi pas « une source par partage »

C'était la première réponse donnée à Thomas ; la lecture du code la corrige. Neuf sources sur le
même NAS, ce serait neuf fois le même compte à saisir et à tenir à jour, et surtout le code qui
raisonne par hôte ferait rescanner **tous** les partages par **chaque** source. Il faudrait le
réécrire de toute façon. Une table de partages sous la source donne le même résultat pour
l'utilisateur, avec un seul compte. Rien n'empêche de créer plus tard une seconde source, avec un
autre compte, pour un partage sensible.

## 4. Récupérer l'existant

C'est le point rassurant du relevé : **il n'y a rien à réindexer**.

1. **La liste des partages se déduit de l'index.** Le partage est le 4ᵉ segment de l'adresse de
   chaque fiche. Une requête donne les neuf partages et leurs compteurs (le tableau du § 1).
2. **Rétro-remplissage.** À la création de la table, une ligne par partage trouvé dans l'index,
   marquée « suivi », avec la fréquence actuelle de la source (60 min) et la date de la dernière
   synchro connue, reprise des jobs `sync_source` qui portent déjà le partage.
3. **Les partages jamais indexés** (`media` et les autres) viennent de la liste que le NAS rend
   déjà (`GET /api/sources/{id}/shares`) : affichés « non suivis », sans rien indexer.
4. **Les fiches ne bougent pas.** Mêmes adresses, donc la première synchro par partage doit les
   reconnaître toutes comme « inchangées ». C'est le critère de réussite de la bascule : par
   partage, **zéro nouveau et zéro absent** qui ne s'explique pas par un vrai changement sur le NAS.
5. **Ce qui est attaché à la fiche suit** sans rien faire : texte, fiche IA, vecteurs, versions,
   liens, étiquettes de copie.

### Le cas `home` / `homes`

C'est la seule vraie reprise de données. Proposition : **suivre `homes` et cesser de suivre
`home`**, puis ramener les fiches de `home` sous leur adresse `homes/<compte>/…` :

- les 15 519 fiches en double exact : on garde une fiche, on fusionne ce qui manque à l'autre
  (fiche IA, vecteurs), on retire le doublon **de l'index** — aucun fichier n'est touché ;
- les 54 000 autres : simple réécriture de l'adresse, comme un déplacement (aucun retraitement) ;
- les liens « copie de » qui pointent vers une fiche retirée sont recalculés.

À établir avant : **quel compte se cache derrière `home`** (celui de la source), et vérifier
qu'aucune adresse réécrite n'entre en collision avec une fiche existante.

## 5. Décisions qui reviennent à Thomas

**Tranchées par Thomas le 13/11/2026.**

| Réf | Question | Décision |
|---|---|---|
| P1 | Table de partages sous la source, ou une source par partage ? | **Table de partages.** Thomas veut « plusieurs sources, et plus le NAS en entier » : à l'écran, **une entrée par partage**, et plus d'entrée « tout le NAS ». *Lecture de Claude : la table de partages sous une seule connexion donne ce résultat ; à reprendre s'il fallait des comptes distincts par partage.* |
| P2 | `home` : cesser de le suivre et tout ramener sous `homes` ? | **Oui.** |
| P3 | Quels partages suivre ? | **Ceux déjà indexés** ; `media` non suivi. `Scans_Epson` (il ne répond plus) reste à trancher à l'étape 1. |
| P4 | Musique : continuer à la passer par l'IA ? | **Non**, catalogue seul. **Mais** le module Rangement devra pouvoir **renommer fichiers et dossiers d'après les albums**, avec une recherche par l'IA (voir ci-dessous). |
| P5 | Images : description par l'IA automatique ou à la demande ? | **À la demande.** |
| P6 | Les 193 fiches absentes de `Partage-Nas-Mato` : purger ? | **Les regarder d'abord** (relevé ci-dessous). |
| P7 | Un utilisateur (MLB) doit-il voir les fiches des autres comptes de `homes` ? | Non posée — hors de ce plan ; la table de partages est le bon endroit pour le régler plus tard. |

### P8 — Un compte NAS dédié, `SVR-GED`, pour la lecture (décision de Thomas, 13/11/2026)

Aujourd'hui la source lit le NAS avec le compte personnel **Tom**. Thomas créera un compte
**`SVR-GED`** réservé à la GED, pour la lecture des dossiers. Conséquences à tenir dans le plan :

- **Ordre des opérations.** `home` désigne le dossier personnel du compte connecté. Tant que la
  source est en « Tom », `home` = `homes/Tom` ; une fois en `SVR-GED`, `home` deviendrait le dossier
  (vide) de `SVR-GED`, et la synchro marquerait **69 892 fiches absentes**. La fusion de `home`
  dans `homes/Tom` (étape 5) doit donc être faite **avant** de changer de compte — ou, au minimum,
  `home` doit avoir cessé d'être suivi (étape 4).
- **Ce que `SVR-GED` doit voir.** Lecture sur chaque partage suivi, et sur `homes` **avec** les
  sous-dossiers des comptes à indexer (Tom, tclement, MLB…). Sur un Synology, lire `homes/<compte>`
  avec un autre compte demande un droit explicite : sans lui, ces fiches tomberaient en « absent ».
  Le garde-fou existant (« la source ne renvoie rien alors que l'index contient des documents »)
  bloque le cas d'un dossier entier illisible, pas celui d'un sous-dossier.
- **Ce qui écrit aujourd'hui avec le compte de la source.** La boîte à scans (`scan_service.py`,
  classement des PDF vers `smb://…`), la corbeille (`routers/corbeille.py`) et la réorganisation
  (`routers/organize.py`, coupée depuis le 13/10) utilisent les identifiants de la source. Un compte
  en lecture seule les ferait échouer. À trancher à l'étape 2 : un second compte pour ces écritures,
  ou des droits d'écriture limités aux seuls dossiers concernés (`Scan`, dossier corbeille).
- **Le Rangement** lit le NAS par le montage du LXC (compte `srvplex`, plan rangement D4), pas par
  ce compte : les deux sont indépendants.
- **Bascule sans réindexation.** Changer d'identifiant ne change pas les adresses `smb://…` : les
  fiches restent valables, à condition que `SVR-GED` voie les mêmes fichiers. Vérification avant
  bascule : une synchro « à blanc » de chaque partage avec le nouveau compte, sur une source de
  test, doit rendre zéro absent.

### Relevé complémentaire du 13/11 — `home` est `homes/Tom`

Le compte de la source est « Tom ». **69 891 des 69 892 fiches de `home` ont le même chemin relatif
sous `homes/Tom`** : ce n'est pas un recouvrement partiel (constat C1), c'est le même dossier
indexé deux fois. Seules 15 519 paires portent la même empreinte, parce que les autres ont été
traitées d'un côté et seulement cataloguées de l'autre ; pour 11 711 fichiers, c'est la fiche de
`home` qui a le texte ou la fiche IA.

La reprise (§ 4 et étape 5) est donc une **fusion de paires**, pas une réécriture d'adresses : on
garde la fiche de `homes/Tom`, on y reporte ce que celle de `home` a de plus (texte, fiche IA,
vecteurs, versions, liens, liens de copie), puis on retire la fiche de `home` de l'index.
**L'index perd environ 69 900 fiches, un quart, sans perdre un document** — et non 15 500 comme
écrit plus bas avant ce relevé.

### Ce que P4 demande au catalogue de la musique

« Catalogue seul » ne veut pas dire « rien » : pour renommer plus tard d'après les albums, la fiche
d'un morceau doit garder ses **étiquettes** (titre, artiste, album, année, numéro de piste), que
Tika lit sans IA. Le renommage lui-même appartient au **Rangement**
(`docs/plan-integration-rangement-mails.md`) : l'IA propose le bon album quand les étiquettes
manquent ou se contredisent, un humain valide, et le déplacement passe par les lots annulables. À
inscrire dans ce plan-là à son étape 8 (conception du plan de classement). Les 23 222 morceaux
déjà enrichis gardent leur fiche : rien n'est effacé.

### P6 — ce que montrent les 193 fiches absentes

- **191 fiches** sont dans un seul dossier, `[MaTo]/Dossier mariage`, et ont **toutes été marquées
  absentes le 12/11/2026**. Trois seulement ont leur contenu présent ailleurs dans l'index.
- **2 fiches** dans `[MaTo]/MLB`, absentes depuis le 12/10/2026.

Un dossier entier qui disparaît en un jour, sans réapparaître ailleurs, ressemble à un dossier
renommé, déplacé hors des partages suivis, ou supprimé. **Ne rien purger** tant que Thomas n'a pas
dit ce qu'il est advenu de ce dossier le 12/11 : s'il a été renommé, ses fiches (texte, fiche IA)
sont à rattacher à la nouvelle adresse, pas à effacer.

## 5 bis. Relevé contradictoire du 04/12/2026 (étape 1 — ✅ faite)

Prod v1.283.0, en lecture seule : transaction SQL `READ ONLY`, listage SMB des partages et de leur racine,
et, pour P6, comparaison **nom + taille** (aucun fichier ouvert). **284 238 fiches, 1 101 Go.**

### Les sources ont changé depuis le 13/11

| Source | Compte | Usage | Synchro |
|---|---|---|---|
| NAS-MATO | `Tom` | GED | 60 min |
| NAS-MATO | `svc-rangement` | Rangement | — |
| **Docs-application** | **`svc-ged`** | GED | aucune |
| Google Drive | (compte Google) | GED | aucune |

**Le compte dédié à la GED existe : il s'appelle `svc-ged`** (et non `SVR-GED` comme écrit en P8). Il sert
aujourd'hui une seule source, « Docs-application » (relevé de la doc des applis). Ce qu'il voit :

| Lisible par `svc-ged` | Illisible par `svc-ged` |
|---|---|
| `Associations`, `Partage-Nas-Mato`, **`docker`**, `home` (= SON dossier, **vide**) | `homes`, `music`, `photo`, `Scan`, `Formation`, et tout le reste |

Deux conséquences, qui confirment P8 : (1) passer NAS-MATO sur `svc-ged` aujourd'hui rendrait illisibles
`homes`, `music`, `photo` et `Scan`, et ferait voir un `home` vide (69 892 fiches « absentes ») ; (2)
`svc-ged` lit `docker`, qui contient les données de 32 applications (coffre de mots de passe, Gitea…) :
c'est un droit à **retirer** — la GED n'en a aucun besoin.

### Index face au NAS, partage par partage

| Partage | Fiches (hors absentes) | Erreurs | Racine du NAS | Écart |
|---|---:|---:|---|---|
| `homes` | 185 661 | 20 | 24 dossiers | 19 dossiers de comptes jamais indexés (comptes techniques : `svc-ged`, `srvplex`, `scan`…) — normal |
| `home` | 69 892 | 271 | 24 dossiers, 9 fichiers | = `homes/Tom` (relevé du 13/11) ; 315 synchros en 3 jours pour rien |
| `music` | 23 668 | 9 | 7 dossiers | **3 dossiers jamais découverts** (`Musiques`, 2 albums récents) |
| `photo` | 2 592 | 1 | 4 dossiers, 5 fichiers | les 5 fichiers de racine font **175 échecs en 3 jours** |
| `Partage-Nas-Mato` | 1 733 | 85 | 8 dossiers | **3 dossiers jamais découverts** (`[CHNITO]`, `[Famille-Berthommé]`, `[Famille-CLEMENT]`) ; 193 absentes |
| `Scan` | 25 | 0 | 5 dossiers, 13 fichiers | **13 PDF de racine et 3 dossiers jamais indexés** (`Brother`, `Contrats`, `FACTURE`*) |
| `Scans_Epson` | 4 | 0 | — | **le partage n'existe plus** sur le NAS ; 35 échecs en 3 jours |
| `Associations` | 2 | 0 | 1 dossier | — |
| `Formation` | 1 | 0 | 1 dossier | — |

\* L'index écrit `Scan/facture`, le NAS montre `FACTURE` : SMB ne distingue pas la casse. **Toute
comparaison de noms de dossiers doit ignorer la casse**, sinon un dossier passe pour « nouveau » et « disparu ».

**Toutes les synchros en échec (210 en 3 jours) viennent de deux causes seulement** : les fichiers de racine
de `photo` et le partage `Scans_Epson` disparu. Le reste (1 043 synchros) réussit.

Partages visibles et **jamais indexés** : `Applications` (54 dossiers d'installateurs et d'outils),
`Partage-Geco`, `Rapport-PDF` (les exports PDF de Matothèque elle-même), `docker`, `media`, `surveillance`,
`TimeMachine`. Illisibles même pour `Tom` : `ActiveBackupforBusiness`, `Bkp`, `HA-Data`, `MailPlus`,
`PlexMediaServer`, `ha-backups`, `script`.

### P6 tranché sur les chiffres : les 191 fiches « absentes » sont des doublons périmés

Les 191 fichiers de `[MaTo]/Dossier mariage` n'ont pas disparu : le 12/11, ils ont été **déplacés** dans
`[MaTo]/Dossier mariage/Photos-Mathilde/qualité Google/…` (191 sur 191 retrouvés, même nom et même taille).
La synchro les y a **déjà indexés** : 188 fiches cataloguées et 3 enrichies (avec leur fiche IA). Les
anciennes fiches n'ont rien de plus (aucune fiche IA sauf ces 3, dont les nouvelles ont aussi la leur).
**Les purger ne perd rien.** Restent 2 fiches de `[MaTo]/MLB` (un xlsx, un pdf), absentes depuis le 12/10 et
retrouvées nulle part.

Ce cas montre un vrai manque : **un déplacement sur le NAS devient « 1 absente + 1 nouvelle »**, et la
nouvelle repart de zéro (texte, fiche IA, vecteurs perdus pour elle). Ici sans dommage (des photos
cataloguées) ; sur des documents enrichis, ce serait du travail d'IA à refaire. Voir l'étape 4.

## 6. Étapes

### Étape 1 — Relevé contradictoire : l'index face au NAS réel

Comparer, partage par partage, ce que l'index contient et ce que le NAS expose : partages visibles
par le compte de la source, dossiers de 1er niveau jamais indexés, fichiers posés à la racine,
compte derrière `home`, détail des 193 absents et des 54 000 fiches de `home` sans jumelle.
Lecture seule, comptages et noms de dossiers seulement, aucun document ouvert.
- **Acceptation** : un tableau par partage (indexé / présent / écart) ajouté à ce plan ; le compte
  de `home` est identifié ; P2, P3 et P6 peuvent être tranchées sur des chiffres.

> ✅ **Faite le 04/12/2026** : § 5 bis (tableau par partage, compte `svc-ged` et ses droits, P6 tranché :
> les 191 absentes sont des doublons périmés d'un déplacement).

### Étape 2 — Conception du partage suivi

Arrêter le modèle : table des partages sous la source, ses réglages (suivi, fréquence, profil de
traitement), ce qui devient de `sync_dossiers` et de `dernier_sync_recap`, et la liste des
fonctions qui raisonnent par hôte à corriger. Dire comment l'inventaire du Rangement
(`inv_emplacements`, étape 4 de son plan) partage la même liste de partages.
- **Acceptation** : une décision d'architecture écrite dans ce plan, avec ce qu'elle écarte ;
  chaque réglage actuel a une place dans le nouveau modèle ; P1 tranchée.

> ✅ **Conception arrêtée le 04/12/2026** (sur les chiffres du § 5 bis ; Thomas a délégué les choix
> recommandés). Ce qu'elle décide, et ce qu'elle écarte :
>
> **1. Une table `source_partages`** (une ligne par partage d'une source SMB) : `source_id` (FK, `ON DELETE
> CASCADE`), `partage`, `suivi` (bool), `intervalle_minutes` (vide = celui de la source), `profil`
> (`complet` | `catalogue` | `sans_ia`, lu à l'étape 7), `etat` (`ok` | `injoignable`) + `erreur` +
> `erreur_depuis`, `dernier_sync`, `dernier_recap` (JSONB, par dossier). Unique `(source_id, partage)`.
> Écarté : une source par partage (§ 3) ; une colonne `source_id` sur `documents` (l'adresse `smb://hôte/
> partage/…` porte déjà le partage — rien à réécrire sur 284 000 fiches).
>
> **2. Un partage suivi n'a qu'UNE source lectrice par hôte** (vérifié à l'écriture). Les sept recherches
> « la source de cet hôte » (`corbeille.py`, `file_access.py`, `job_handlers.py` ×2, `scan_service.py`,
> `sources.py` ×2) passent par une seule fonction `source_lectrice(hôte, partage)` : la source qui suit ce
> partage, sinon — partage non suivi — la règle d'aujourd'hui (la plus ancienne source GED de l'hôte). Cela
> règle un risque relevé le 04/12 : « Synchroniser » sur la source *Docs-application* (`svc-ged`) parcourrait
> aujourd'hui TOUT l'index de l'hôte avec un compte qui ne lit ni `homes` ni `music` (`_scopes_indexes`
> filtre par hôte, pas par source).
>
> **3. Ce qui devient des réglages actuels.** `sync_dossiers` reste tel quel (ses clés sont déjà
> « partage/dossier »). `dernier_sync_recap` (clés « /dossier » sans le partage : `/Tom` de `home` et de
> `homes` s'écrasent) est remplacé par `source_partages.dernier_recap` ; l'ancienne colonne reste lue pour
> l'affichage jusqu'à l'étape 8. `sync_intervalle_minutes` de la source reste le défaut.
>
> **4. Découverte depuis la racine du partage**, plus depuis l'index : périmètres = dossiers de la racine du
> NAS ∪ dossiers déjà indexés (pour voir encore disparaître un dossier) ; les **fichiers de racine** forment
> un périmètre « racine, non récursif » ; noms comparés **sans la casse** (`Scan/FACTURE` = `facture`).
> Effets attendus sur le relevé : +3 dossiers dans `Partage-Nas-Mato`, +3 dans `music`, +3 et 13 PDF dans
> `Scan` ; plus aucun échec sur `photo`.
>
> **5. Panne d'un partage** (absent de la liste du NAS, ou racine illisible) : `etat = injoignable`, signalé
> **une fois** (cloche) au passage à l'état, aucune synchro mise en file, **aucune fiche marquée absente**.
> Il redevient `ok` seul quand il répond. C'est le cas de `Scans_Epson` aujourd'hui.
>
> **6. Déplacement en deux temps** (cas du mariage, § 5 bis) : l'appariement existant (`_apparier_deplaces`,
> même nom et taille, unique des deux côtés) ne voit qu'une passe ; une copie puis une suppression vues à
> deux passes donnent « absente + nouvelle ». Ajout à l'étape 4 : avant de marquer une fiche absente,
> chercher dans le MÊME partage une fiche présente unique de même nom et taille, apparue depuis moins de
> 30 jours ; si elle existe, **fusionner** (la routine de fusion de paires de l'étape 5 : on garde la fiche
> présente, on y reporte texte, fiche IA, vecteurs, versions, liens) au lieu de laisser un doublon absent.
>
> **7. Partages suivis (P3, sur les chiffres)** : `homes`, `music`, `photo`, `Partage-Nas-Mato`, `Scan`,
> `Associations`, `Formation`. **Plus suivis** : `home` (étape 5), `Scans_Epson` (disparu du NAS ; ses
> 4 fiches restent jusqu'à décision). **Jamais suivis par défaut** (visibles, « non suivi » à l'écran) :
> `docker` (données d'applications, dont un coffre de mots de passe), `surveillance` (caméras),
> `TimeMachine`, `media` (P3), `Rapport-PDF` (les exports de Matothèque : l'indexer ferait une boucle),
> `Applications` (installateurs), `Partage-Geco` (données d'une autre activité : à Thomas d'en décider).
>
> **8. Le compte `svc-ged` (P8)** : la bascule de NAS-MATO de `Tom` vers `svc-ged` exige, dans DSM, la
> **lecture** sur les 7 partages suivis, `homes` compris **avec** ses sous-dossiers `Tom`, `tclement`, `MLB`,
> `admin`, `julie` ; le **retrait** de la lecture sur `docker` ; l'**écriture** limitée à `Scan` (classement des
> scans) et au dossier de la corbeille. Et **après** l'étape 5 (sinon `home` vide = 69 892 absentes).
>
> **9. Le Rangement reste indépendant.** Ses emplacements (`inv_emplacements.source_id` + `partage`) passent
> par SA source (`svc-rangement`, usage `rangement`), que `source_lectrice` n'utilise jamais. Le seul contrat
> commun est l'adresse `smb://hôte/partage/chemin` (`chemins.py`) : un rangement dans un partage suivi est vu
> par la synchro comme un déplacement (point 6). Écarté : partager la table entre les deux usages — un même
> partage peut être suivi par la GED et rangé par le Rangement, avec deux comptes différents.

### Étape 3 — Schéma et rétro-remplissage depuis l'index

Créer la table des partages par les migrations à chaud de `database.py` et la remplir depuis les
adresses des documents et les jobs `sync_source` existants. Les partages non indexés viennent de
la liste du NAS, marqués non suivis.
- **Acceptation** : sur une copie de la base de prod, la table contient les neuf partages avec les
  compteurs du § 1 ; un second démarrage ne change rien ; aucune fiche n'est modifiée.

> ✅ **Faite le 04/12/2026 (v1.284.1)** : modèle `SourcePartage` (`models/source.py`), créé par `create_all` ;
> rempli au démarrage par `services/sources_partages.remplir_depuis_index` — insertion seule (`ON CONFLICT DO
> NOTHING`), jamais de mise à jour, aucune fiche touchée. Vérifié : aperçu à blanc sur la prod (transaction
> `READ ONLY`) = les **9 partages**, tous lus par NAS-MATO (`Tom`), `Scans_Epson` sans synchro réussie ;
> PostgreSQL jetable : deux démarrages simultanés sans erreur ni doublon, empreinte des fiches identique.
> Les compteurs ne sont pas stockés (calculés à l'écran, étape 6) ; les partages jamais indexés viendront de
> la liste du NAS à l'étape 6. **Rien ne lit encore cette table** : le comportement ne change qu'à l'étape 4.

### Étape 4 — Synchronisation par partage

Le planificateur part de la table des partages et de la racine de chaque partage, plus de
l'index : il découvre les nouveaux dossiers, traite les fichiers de racine comme des fichiers, et
range le compte rendu par partage. Un partage injoignable est signalé une fois, pas à chaque
passage. Le garde-fou « la source ne renvoie rien alors que l'index contient des documents » est
conservé par dossier et ajouté au niveau du partage.
- **Acceptation** : sur une copie de prod, la première synchro par partage rend zéro nouveau et
  zéro absent inexpliqués ; un dossier créé à la racine est découvert ; les cinq fichiers de
  racine de `photo` ne font plus échouer de job ; un partage éteint ne marque aucune fiche absente.

> ✅ **4a faite le 04/12/2026 (v1.285.0)** — `services/sources_partages.py` : `perimetres` (pure) et
> `perimetres_source` (racine lue sur le NAS, réunie à l'index, noms comparés sans la casse, nom de l'index
> gardé) ; périmètre « racine, non récursif » (`sync_service._lister_racine_smb`, `_lister_index(directs=)`,
> garde-fou « scan vide » levé pour la racine seule) ; partage absent de la liste du NAS ou racine illisible →
> `etat = injoignable`, notification `sources_partage_panne` **une fois**, aucune synchro ; retour constaté
> seul ; récap aussi rangé par partage (`source_partages.dernier_recap`) ; intervalle propre au partage ;
> `_scopes_indexes` limité aux partages suivis de LA source (la source *Docs-application* ne voit plus tout
> l'hôte). **Ajout imposé par l'aperçu sur la prod** : colonne `decouverte` — coupée pour `homes` / `home`
> (sinon 18 dossiers de comptes techniques, dont `geco-depot` et `netsight`, et `.Maildir` auraient été
> indexés d'office) ; là, un nouveau dossier est seulement signalé. Dossiers cachés (« . ») ignorés.
> Attendu au 1er passage : +3 dossiers dans `Partage-Nas-Mato` et `music` (indexés : c'est la découverte),
> `Scan` : 3 dossiers et 13 PDF de racine ; `photo` sans échec ; `Scans_Epson` signalé une fois.
> **Reste** : 4b (`source_lectrice`, les 7 recherches par hôte), 4c (déplacement en deux temps).
>
> ✅ **4b et 4c faites le 04/12/2026 (v1.286.0)** — **4b** : `sources_partages.source_lectrice(hôte, partage)`
> (la source qui SUIT le partage, sinon la plus ancienne source GED de l'hôte avec mot de passe) remplace les
> recherches par hôte de `file_access`, `corbeille` (×3), `job_handlers`, `scan_service.creds_smb` (+ ses
> appelants, `scan_proposition`) et `routers/sources` (dossier de l'arbre) ; `_smb_creds`, sans appelant,
> retiré. **4c** : `sync_service._rattacher_differes`, sur 30 jours et dans le même partage, même nom (sans
> casse) et même taille, unique des deux côtés : (1) un fichier nouveau ↔ une fiche déjà absente → la fiche
> est recollée (UPDATE, statut retrouvé d'après son texte et sa fiche IA) ; (2) une fiche qui disparaît ↔ une
> fiche récente ailleurs dans le partage → l'ancienne reprend l'adresse et la récente est retirée de l'index,
> **seulement** si la récente n'a ni saisie manuelle, ni version, ni statut plus avancé. Vérifié sur
> PostgreSQL jetable. Pas pour la racine d'un partage (rien à chercher ailleurs).
> **Étape 4 terminée.** Suite : étape 5 (fusion de `home` dans `homes/Tom`, simulation d'abord).

### Étape 5 — Reprise de `home` vers `homes`

Après P2 : réécrire les adresses de `home` sous `homes/<compte>`, fusionner les doublons exacts,
recalculer les liens de copie, puis cesser de suivre `home`. D'abord en simulation qui ne rend que
des compteurs, ensuite pour de bon, par lots annulables.
- **Acceptation** : la simulation annonce le nombre de fiches réécrites, fusionnées et en
  collision ; après application, plus aucune fiche sous `home`, aucune fiche IA ni vecteur perdu,
  aucun fichier touché sur le NAS ; le nombre de fiches baisse d'environ 69 900 (fusion de paires,
  voir le relevé complémentaire du § 5).
- **Hors périmètre** : aucun déplacement ni suppression de fichier sur le NAS.

> ✅ **APPLIQUÉE EN PROD le 04/12/2026** (GO de Thomas). Suivi de `home` coupé avant ; sauvegarde
> `/opt/docflow/backups/avant-fusion-2026-12-04.dump` (5,5 Go, relue) ; simulation 69 900 paires, 0 collision ;
> essai `--limite 400` contrôlé ; passage complet 69 500 en ≈ 50 min, l'appli en service. Contrôle final par
> chemin relatif sur 132 656 fichiers : **0 texte, 0 fiche IA, 0 vecteur perdu**, 0 fiche sous `home`, 0 en
> double, 0 copie orpheline ; 298 632 → 229 118 fiches ; journal `fusion_fiches` = 69 900 lignes ; 2 lignes
> d'audit. Reportés sur `homes/Tom` : texte 9 119, fiche IA 9 118, vecteurs 96 050 lignes (17 082 fiches),
> versions 257 ; 9 133 statuts relevés.
>
> **Outil codé et éprouvé sur une copie de la prod (v1.287.0, 04/12/2026).**
> `python -m outils.fusion_partages --hote 192.168.42.200` (simulation, défaut) puis
> `--appliquer --attendu <paires>` (refusé si la base a bougé depuis la simulation ; `--limite N` pour un essai).
> Par lots de 200, une transaction par lot ; interrompue, elle reprend là où elle en était ; une ligne de
> `fusion_fiches` par fiche retirée, une ligne d'audit par passage. Règles : la fiche de `homes/Tom` est
> gardée et ne perd jamais ce qu'elle a ; elle reçoit texte, fiche IA (ou celle corrigée à la main), vecteurs,
> versions qui lui manquent ; copies, liens, jobs, pièces de mail, scans, regroupements la désignent ensuite ;
> une fiche « absente » ne change pas de statut. À la fin, `home` n'est plus suivi.
>
> **Copie de la prod (pg_dump du 04/12, pile jetable)** : simulation identique à celle de la prod
> (69 899 paires, 1 seule, 0 collision ; texte 9 163, IA 9 162, vecteurs 17 360 fiches / 97 316 lignes ;
> 22 918 copies rattachées). Après application : **0 texte, 0 fiche IA, 0 vecteur perdu** sur les
> 132 619 fichiers de `home` + `homes/Tom` (contrôle par chemin relatif, avant/après), plus aucune fiche sous
> `home` ni en double, 297 950 → 228 051 fiches, 0 copie orpheline. ≈ 15 min.
>
> **Ce que l'essai a révélé (corrigé dans la même version)** : (1) le déclencheur de recherche de
> `metadonnees_ia` refusait TOUTE mise à jour des 12 fiches dont les entités sont un JSON `null` ou un tableau
> (déjà vrai en prod : corriger une de ces fiches échouait) — il les compte désormais pour vides ; le lot
> fautif a été annulé entier, la reprise a terminé le travail ; (2) une copie dont l'original quitte l'index
> (corbeille, désindexation, purge, fusion) devenait orpheline, donc invisible — 3 zip du dossier mariage
> après la purge des 193 absentes. Rattrapage unique au démarrage et à chaque tick du planificateur : la plus
> ancienne copie devient l'original.
>
> **Pour appliquer (GO explicite de Thomas)** : déployer v1.287.0 (crée `fusion_fiches`, corrige le
> déclencheur), sauvegarder la base (`pg_dump -Fc`), simuler, essayer `--limite 400`, contrôler dans l'appli,
> puis le passage complet. Retour arrière complet = la sauvegarde.

### Étape 6 — Paramètres › Sources : un bloc par partage

Afficher sous chaque source la liste de ses partages : suivi ou non, fiches, volume, dernière
synchro et son résultat, fréquence, boutons Synchroniser et Arrêter de suivre. Un partage en panne
se voit d'un coup d'œil.
- **Acceptation** : les neuf partages apparaissent avec les compteurs du relevé ; cesser de suivre
  un partage arrête ses synchros sans retirer ses fiches ; l'écran marche par les deux routes
  d'accès (https et http).

> **Fait (v1.288.0, 04/12/2026).** Sous chaque source SMB de la GED, une ligne repliée : « N partage(s)
> suivi(s) sur M », en rouge avec les noms des partages en panne (ou « NAS injoignable »). Dépliée : un
> tableau, une ligne par partage connu — réglé, vu sur le NAS ou présent dans l'index —, avec suivi (case),
> fiches, volume, disparues, dernière synchro et son bilan (échecs d'abord), synchros en cours, fréquence
> (« Comme la source » ou la sienne) et « Synchroniser » ce partage seul. Un partage suivi par une AUTRE
> source du NAS affiche « par <source> » sans case (une seule source lectrice, décision 2) ; le régler ici
> est refusé (409). « Ne plus suivre » demande confirmation et ne retire aucune fiche.
> API : `GET /sources/{id}/partages` (NAS interrogé 10 s au plus ; injoignable, la liste vient des réglages
> et de l'index), `PATCH /sources/{id}/partages` `{partage, suivi?, intervalle_minutes?}`,
> `POST /sources/{id}/partages/sync` `{partage}`. Aucune API de contexte sécurisé : marche en http comme en
> https. Vérifié dans l'appli (pile jetable, NAS injoignable simulé).

### Étape 7 — Profil de traitement par partage

Après P4 et P5 : un profil par partage (tout traiter, cataloguer seulement, sans IA). Le pipeline
le lit avant de mettre en file les tâches d'IA.
- **Acceptation** : un nouveau fichier d'un partage « catalogue seul » ne crée aucune tâche d'IA ;
  changer le profil ne retraite rien de ce qui est déjà indexé.

> **Fait (v1.289.0, 05/12/2026).** Trois profils, réglés dans le tableau des partages (colonne « Traitement ») :
> - `complet` (défaut, comme avant) ;
> - `sans_ia` : Tika lit le texte et les **étiquettes** (titre, artiste, album… — ce que P4 demande au
>   catalogue de la musique), aucune IA : ni transcription, ni `ia_enrich`, ni `ia_embed` ;
> - `catalogue` : nom, taille, date, sans transfert ni Tika (`catalogue_media`, comme un média).
>
> Où le profil est lu : la synchro (`sync_service._profil_partage`, une fois par périmètre → `catalogue`) et
> le pipeline (`ExtractionService.process_file`, par `sources_partages.profil_du_chemin` → `sans_ia`) ;
> **et** les rattrapages automatiques (« Relancer l'IA », vecteurs manquants, rattrapage de nuit :
> `sources_partages.ia_coupee` dans `_a_reenrichir` / `_a_vectoriser`) — sans quoi la nuit rendrait l'IA à
> ce que le profil lui retire. Un scan finalisé à la main (`differer_ia=False`) garde son IA immédiate ;
> « Forcer l'analyse » sur une fiche aussi (à la demande). Changer de profil ne met rien en file et ne
> retire aucune fiche IA ; un fichier MODIFIÉ dans un partage `sans_ia` perd sa fiche périmée (comme
> avant) sans en recevoir de nouvelle.
>
> **P5 (images à la demande)** était déjà tenue : images et vidéos sont catalogués sans lecture
> (`media_a_cataloguer`), la vision ne tourne que sur « Forcer l'analyse ». **P4** : `music` passe en
> `sans_ia` (les 23 222 morceaux déjà enrichis gardent leur fiche).

### Étape 8 — Vérification sur copie de prod, bascule et documentation

Rejouer les étapes 3 à 7 sur une copie de la base de prod, comparer les compteurs par partage avant
et après, puis livrer. Mettre à jour le guide utilisateur, `CLAUDE.md` et la ROADMAP.
- **Acceptation** : compteurs par partage identiques avant et après, hors `home` ; taux d'échec des
  synchros mesuré sur 24 h et comparé aux 16 % d'aujourd'hui ; documentation à jour.

> ✅ **Faite le 05/12/2026, en prod** (les étapes 3 à 7 y étaient déjà jouées ; la copie de base n'avait plus d'objet,
> on a contrôlé à blanc sur le NAS lui-même, sans rien écrire en base) :
>
> 1. **Droits DSM de `svc-ged`** (Thomas) : lecture sur `Associations`, `Formation`, `music`, `Partage-Nas-Mato`,
>    `photo`, `homes` + chacun de `Tom`, `tclement`, `MLB`, `admin`, `julie` ; lecture/écriture sur `Scan` (seul
>    endroit où la GED écrit : profil de scan FACTURE → `Scan/facture`, pièces jointes de mails rangées sous les
>    dossiers des profils) ; **« Pas d'accès » sur `docker`** — retirer `svc-ged` de la liste ne suffisait pas, il
>    lisait encore par les droits « everyone » du partage. Corbeille de la GED : utilisable sur `Scan` seulement,
>    assumé (les suppressions passent par le Rangement, compte `svc-rangement` ; dernier usage le 02/07).
> 2. **Contrôle à blanc** : chaque partage suivi parcouru avec `Tom` puis avec `svc-ged` (identifiants de la source
>    « Docs-application ») : **mêmes fichiers partout** (`homes` 502 119, `music` 39 435, `photo` 2 603,
>    `Partage-Nas-Mato` 1 786, `Scan` 44, …), aucun dossier illisible ; écriture + suppression d'un fichier jetable
>    dans `Scan` OK ; `docker` refusé.
> 3. **Bascule** : la source GED « NAS-MATO » (`3c160b0c…`) prend l'identifiant et le secret chiffré de `svc-ged`.
>    Ancien réglage et compteurs d'avant gardés dans `/app/storage/retour-arriere-svc-ged.json` (retour arrière =
>    remettre ces trois champs).
> 4. **Synchro de contrôle** : 31 dossiers, 228 606 fichiers inchangés, **0 disparu, 0 échec**, 5 nouveaux
>    (`homes/Tom`, arrivés entre-temps). Compteurs par partage identiques (homes 185 699 → 185 704).
>    Synchros des 24 dernières heures : 828 tâches, **0 en échec** (16 % au relevé du 13/11) ; 12 fichiers isolés
>    en échec dans 6 d'entre elles.
>
> Hors périmètre, à décider : la source « Docs-application » (`svc-ged` aussi) garde sa place ; `Scans_Epson`,
> disparu du NAS, est encore marqué suivi (en panne, signalé, sans effet).

## 7. Risques

- **Marquer des fiches « absentes » en masse** pendant la bascule. Parade : le garde-fou existant,
  étendu au partage, et le critère « zéro absent inexpliqué » sur copie avant toute livraison.
- **La reprise de `home`** est la seule étape qui modifie des fiches en nombre. Parade : simulation
  d'abord, lots annulables, sauvegarde de la base juste avant.
- **Deux chantiers sur les mêmes fichiers** : le Rangement va inventorier le NAS et, plus tard,
  déplacer des fichiers. Les deux doivent partager la même liste de partages (étape 2).
- **Sessions concurrentes** dans ce dépôt : une branche par étape, et prévenir avant de toucher à
  `job_worker.py` ou `sync_service.py`, déjà modifiés par le chantier des lots IA.
