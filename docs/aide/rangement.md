# Comment Matothèque range vos disques

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact (la page
> « Rangement » retrouve l'aide par son titre). Texte rédigé le 03/12/2026 pour la v1.277.0.

Le menu **Rangement** (réservé aux administrateurs) montre ce qu'il y a sur les disques de la
maison, propose où chaque chose devrait aller, puis range **par lots, que l'on peut annuler**.
**Vous gardez la main** :

- regarder la carte ou calculer un plan ne déplace rien ;
- seul ce que vous avez **validé** part dans un lot, et un lot ne part que sur votre clic ;
- un lot rangé **s'annule d'un clic** : chaque fichier revient à son ancienne place ;
- l'IA est **locale** et ne fait que proposer.

## 1. La carte : où est la place

Onglet **Carte**. Chaque *emplacement* (un partage du NAS, ou un dossier) est lu en entier par un
scan de fond, de préférence la nuit, ou à la demande. La carte montre, dossier par dossier :

- la place prise, en barre et en pourcentage, et le nombre de fichiers ;
- ce qui a **grossi** depuis le scan précédent ;
- les **types** de fichiers (vidéos, documents, logiciels…) et les plus **gros** fichiers.

Cliquez un dossier pour y descendre ; le fil d'Ariane en haut permet de remonter.
Les dossiers techniques du NAS (`@eaDir`, `#recycle`, `#snapshot`…) sont toujours ignorés.

## 2. Le plan de classement : où irait chaque chose

Onglet **Plan de classement**.

1. **Charger le modèle de départ** : les dossiers de premier niveau de l'emplacement deviennent le
   plan, verrouillés (jamais renommés).
   - Partage **media** : plus un dossier `00-A-TRIER`, et trois règles de départ (épisodes de série
     → *Series*, livres numériques → *Ebook*, logiciels → *00-A-TRIER*).
   - **Autre partage** (ex. votre dossier personnel `homes/Tom`), bouton **« Reprendre les dossiers
     actuels comme plan »** : votre classement actuel devient le plan, sans règle de départ. Un
     dossier dont le nom contient « trier » (ex. `@@@-trier URGENT`) est une **file d'attente** : son
     contenu est à placer, et ce qui y resterait est marqué « sans place ». S'il n'y en a pas, un
     `00-A-TRIER` est ajouté.
   - Pour commencer petit, saisissez le dossier à trier dans **Limiter au dossier** avant de calculer.
2. Ajoutez vos **règles** au besoin : par famille de fichiers, par extension, par motif de nom ou
   de chemin, ou par **catégorie GED**, chacune vers un dossier du plan, avec une priorité.
   - **Catégorie GED** (ex. *facture* → `10-ADMINISTRATIF`) : pour les documents déjà dans la GED, d'après la
     catégorie que l'IA ou vous leur avez donnée. Un dossier part entier : il suit la règle si au moins
     8 documents sur 10 ont cette catégorie, et s'il en contient au moins 3. Sinon, rien n'est proposé par elle.
3. **Calculer (règles + IA)** : chaque fichier ou dossier mal placé reçoit une *proposition* — une
   destination et la raison (la règle appliquée, ou l'avis de l'IA locale). Ce qui est déjà au bon
   endroit est marqué « en place » ; ce qui n'a pas de place évidente, « sans place ».
   Quand l'IA est en pause, les règles travaillent seules.
4. Décidez : **Valider** ou refuser chaque proposition, ou en bloc avec **Valider ses
   propositions** sur une règle. Le menu de destination permet aussi de choisir un autre dossier,
   de **laisser ici**, ou de **supprimer** (corbeille du NAS).

À ce stade, rien n'a encore bougé sur le disque.

### La musique : par artiste et album

Choisissez l'emplacement **Musique** dans le plan de classement : l'encart **Musique** propose de ranger chaque
album dans `Musiques / Artiste / Album (Année)`, d'après Plex, ou à défaut les étiquettes des pistes.

1. **Chercher** lance la recherche (quelques secondes). Les dossiers inconnus sont confiés à l'IA locale, la nuit.
2. Dépliez un artiste pour voir d'où part chaque album et où il irait. **Corriger** change l'artiste, l'album ou l'année.
3. **Accepter** (un album, un artiste ou tout) envoie les albums dans **Ranger ce qui est validé**, juste dessous. Rien
   n'a encore bougé.
4. Rangez par lots, comme le reste. Les pochettes suivent l'album, et un lot s'annule d'un clic.
5. Une fois les albums rangés et relus par Plex, **Titres des morceaux (Plex)** propose de renommer les pistes en
   `01 - Titre` (`01 - Artiste - Titre` pour une compilation). Validez par artiste, puis rangez un lot.

Les **copies identiques** sont proposées à part : elles vont dans `_Copies musique`, rien n'est effacé. Vos dossiers
personnels (`[1- Favoris]`, `[1- Nostalgie]`…) ne sont pas touchés, et les livres audio ont leur propre encart.

### Les livres audio : par auteur et titre

Toujours dans l'emplacement **Musique**, l'encart **Livres audio** propose de ranger chaque livre dans
`Livres Audio / Auteur / Titre` — ou `Livres Audio / Auteur / Cycle / 03 - Titre` pour un tome d'une série. Les CD
d'un même livre vont dans `CD 1`, `CD 2`… sous le même titre. L'encart apparaît même avant toute recherche.

1. **Chercher** lit le nom des dossiers (quelques secondes). L'auteur est le dossier de premier niveau, avec une
   seule orthographe : « Amelie Nothomb » et « Amélie Nothomb » deviennent un seul dossier, avec l'accent.
2. Les livres lus sans certitude portent **à vérifier**. L'IA locale les relit **la nuit**, et corrige au passage
   l'orthographe des auteurs (jamais pour mettre une autre personne). Cochez **Seulement les … à vérifier** pour
   les voir seuls.
3. Dépliez un auteur : chaque livre montre ses dossiers d'origine, ses CD et sa destination. **Corriger** change
   l'auteur, le titre, le cycle ou le tome ; un nouveau calcul garde votre correction.
4. **Accepter** (un livre, un auteur ou tout) envoie les livres dans **Ranger ce qui est validé**. Un livre dont un
   dossier a bougé depuis le dernier scan n'est jamais rangé à moitié : il reste à décider.
5. Une fois des livres rangés, **Numéroter les pistes** propose de les renommer `001.mp3`, `002.mp3`… dans l'ordre
   d'écoute. Un dossier dont l'ordre n'est pas sûr est laissé tel quel. Les étiquettes des pistes ne changent pas.

Les **copies identiques** vont dans `_Copies musique`, jamais effacées. Les **recueils** (radio, conférences, Les
Maîtres du Mystère…) et les **archives** ZIP ou RAR restent où ils sont.

### Les films : des noms parlants

`Zootopie.2016.MULTI.TRUEFRENCH.FullBlu-Ray.x264.DTS-HD.mkv` devient `Zootopie (2016).mkv` : le titre et
l'année, comme Plex les aime. Bouton **Noms parlants (films)**, pour les rubriques Films, Dessins animés,
Spectacles et Film neveux.

- Le titre vient de **Plex** quand il connaît le film (accents et majuscules justes), sinon du nom du
  fichier, débarrassé de ses étiquettes (langue, qualité, format).
- Un **dossier** au nom de téléchargement qui ne contient qu'un film est renommé lui aussi. Il passe
  **d'abord** ; sa vidéo prend son nom au calcul suivant (relancez le bouton une fois le lot rangé).
- Un nom déjà propre n'est pas touché, sauf pour la casse, les accents ou l'année que Plex connaît.
- Un nom dont on ne tire pas de titre sûr, ou dont le nouveau nom est déjà pris à côté, est **laissé** :
  le compte rendu de la tâche (dans **Tâches**) dit combien.
- Les sous-titres et la fiche `.nfo` du même nom suivent la vidéo.

Les noms proposés se valident **par rubrique** dans l'encadré **Noms parlants à décider**, puis se
rangent comme le reste (lot annulable). Conseil : en valider un ou deux, ranger, vérifier dans Plex.

### Les documents : donner un nom à ceux qui n'en ont pas

`SCAN_0001.pdf` devient `2026-11-12_EDF_facture-electricite.pdf` : la date, qui l'a émis, et ce que c'est. Bouton
**Noms des documents (IA)**, pour tout emplacement qui n'est ni Médiathèque ni Musique.

1. Choisissez un dossier dans **Limiter au dossier** pour commencer petit, puis cliquez sur le bouton. L'IA locale
   lit au plus 200 documents à la fois ; relancez pour continuer, ce qui est déjà lu n'est pas relu.
2. Relisez les noms proposés. **Valider** accepte, **Corriger le nom** valide le vôtre, **Garder son nom** refuse.
   L'encadré **Noms de documents à décider** valide tout un dossier d'un coup.
3. Rangez un lot, comme le reste : il s'annule d'un clic.

- Seuls les noms qui **ne disent rien** sont visés : numéro de scanner, date et heure collées, « document (3) »,
  « facture » tout court. Un nom que vous avez choisi n'est jamais touché.
- La date et l'émetteur doivent être **écrits dans le document** ; sinon ils sont laissés de côté. Un document que
  l'IA ne comprend pas va dans l'onglet **Sans place**, avec un bouton **Donner un nom**.
- Le document doit déjà être dans la GED, avec son texte. Sa fiche le suit : étiquettes, corrections et partages
  restent.
- Le format (avec tirets, ou avec espaces et accents) se choisit dans **Paramètres › Rangement › Documents**.

### La date et le lieu des photos

Le cartouche **Métadonnées**, sous « Limiter au dossier », sert à valider ou à remplir la date, le lieu et l'évènement
d'un dossier entier. Il ne déplace et ne modifie aucun fichier. Voir la page « Retrouver ses photos par date et par lieu ».

### Les photos : vers Synology Photos

L'onglet **Photos** montre les photos rangées ailleurs que dans les trois dossiers de Synology Photos (`photo`,
`homes/Tom/Photos`, `homes/MLB/Photos`). Vous dites à qui sont celles d'un dossier, **Préparer** en tire les
propositions, puis un lot les range, et il s'annule. D'un compte à l'autre, la photo est copiée et contrôlée avant que
l'original parte en quarantaine (`DOUBLON-MATOTEQUE`). Voir la page « Retrouver ses photos par date et par lieu », partie 6.

## 3. Ranger par lots

Sous le plan, **Ranger ce qui est validé** :

1. l'aperçu liste chaque déplacement (d'où, vers où, nouveau nom éventuel) ; décochez ce qui ne
   doit pas partir dans ce lot ;
2. confirmez : le lot est rangé en tâche de fond, puis l'emplacement est relu ;
3. le lot apparaît dans **Lots** avec son état : *rangé*, *partiel* (certaines lignes n'ont pas pu
   partir, la raison est donnée), ou *refusé* (par exemple un partage en lecture seule).

Précautions prises à chaque ligne : jamais d'écrasement (un nom déjà pris reçoit un suffixe
`_(2)`), un fichier identique déjà présent n'est pas déplacé, les raccourcis (liens) ne bougent
jamais, et rien ne sort de l'emplacement.

**Supprimer** envoie à la **corbeille du NAS** (`#recycle`) : le fichier reste restaurable depuis
DSM, et le lot s'annule tant que DSM n'a pas vidé sa corbeille.

## 4. Annuler un lot

Dans **Lots**, **Annuler ce lot** remet chaque fichier à son ancienne place et les propositions
redeviennent *validées*. Si entre-temps quelque chose occupe l'ancienne place d'un fichier, ce
fichier-là reste où il est (le lot passe *partiellement annulé*) : rien n'est jamais écrasé.

## Questions fréquentes

- **Le scan est-il lourd pour le NAS ?** Il peut être ralenti exprès (une pause réglable entre
  deux lectures) et tourne de préférence la nuit.
- **Un nouveau fichier arrive dans un dossier rangé ?** Au scan suivant, il reçoit sa proposition
  comme les autres ; rien ne part sans validation.
- **Où voir les copies d'un même fichier ?** Dans *Doublons › Copies sur disque*.
