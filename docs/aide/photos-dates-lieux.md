# Retrouver ses photos par date et par lieu

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact (le cartouche
> « Métadonnées » et l'onglet « Photos » du Rangement retrouvent l'aide par son titre). Texte rédigé le 21/12/2026 pour la
> v1.356.1 ; partie 6 (ranger ses photos dans Synology Photos) ajoutée le 22/12/2026 pour la v1.367.0.

Matothèque connaît la **date**, le **lieu** (commune et pays) et l'**évènement** de vos photos. Vous pouvez vous en
servir pour les retrouver, compléter ce qui manque, un dossier entier à la fois, et ranger dans Synology Photos celles
qui traînent ailleurs.

**Retrouver et compléter ne modifie jamais vos fichiers** : tout est gardé dans Matothèque. Seul un **lot de
rangement** (partie 6), que vous validez, déplace des photos, et il s'annule. **Rien ne sort de la maison** : la
commune est trouvée sans internet.

## 1. Retrouver des photos

Dans la **GED** :

- **Les filtres « Année » et « Lieu »** sont en haut de la colonne de gauche (sur téléphone, bouton **Filtres**).
  Ils se combinent entre eux, avec une catégorie ou un tag, et avec une recherche. Les photos les plus récentes
  viennent d'abord. Pour retirer un filtre, cliquez la croix de son étiquette, au-dessus de la liste.
- **La recherche** comprend les lieux et les évènements : « Quiberon 2019 », « photos de Saint-Malo », « mariage
  Léa ». Les accents et les tirets sont facultatifs.
- **La fiche** d'une photo montre sa date, son lieu et son évènement. **À valider** signifie que Matothèque le
  propose, mais que personne ne l'a encore confirmé.
- **Ouvrir Synology Photos** : ce lien apparaît quand des photos y sont rangées. Il ouvre l'accueil ; la fiche de la photo
  indique le dossier où la trouver, avec un bouton pour le copier. *(L'adresse se règle une fois, par un administrateur, dans
  Paramètres › Intégrations.)*

Une recherche ne montre que les premières photos d'un lieu. Pour les avoir toutes, utilisez le filtre **Lieu**.

## 2. D'où viennent ces informations

| | Retenu d'office | Proposé, à valider |
|---|---|---|
| **Date** | la date écrite par l'appareil photo | une date dans le nom du fichier, le texte du document ou le nom du dossier |
| **Lieu** | la commune de la position GPS | la commune des photos du même dossier prises à moins de 2 heures ; une commune citée dans le nom du dossier |
| **Évènement** | — | le nom du dossier (« 2019-07 Bretagne » donne « Bretagne ») |

Les photos JPEG et HEIC sont lues **la nuit**, à partir de 2 h 30. S'il y en a beaucoup, la lecture prend plusieurs nuits.

Une date que l'appareil a sans doute mal réglée (dans le futur, avant 1990, ou d'une autre année que le dossier)
n'est pas retenue : elle est **à vérifier**.

## 3. Valider ce qui est proposé (administrateurs)

Menu **Rangement**, onglet **Plan de classement**, cartouche **Métadonnées**.

1. Choisissez l'emplacement, et si vous voulez un dossier dans **Limiter au dossier**.
2. Le tableau donne, pour chaque information, le nombre de valeurs *connues*, *proposées*, *à vérifier* et *inconnues*.
3. **Voir** liste les propositions dossier par dossier. Pour chacune : **Valider**, **Refuser** ou **Corriger…**
4. Si tout est juste, **Valider les …** accepte toutes les propositions de la ligne en une fois.

Une proposition ne compte ni dans les filtres ni dans la recherche **tant qu'elle n'est pas validée**.

**Lire maintenant** lit les nouvelles photos sans attendre la nuit. L'avancement se suit dans **Tâches**.

## 4. Remplir un dossier entier (administrateurs)

Pour les vieilles photos scannées, ou un dossier que Matothèque ne sait pas dater :

1. Limitez au dossier, puis cliquez **Remplir en masse…**
2. Remplissez seulement ce que vous connaissez : une date (`2019`, `07/2019` ou `14/07/2019`), une commune, un
   évènement, des étiquettes, des personnes. Un champ laissé vide n'est pas touché.
3. Choisissez **que remplacer**. Au départ, seul ce qui est vide est rempli.
4. **Voir l'aperçu** montre chaque changement, avant et après. Décochez les fichiers à laisser.
5. **Remplir** applique.

Si l'aperçu dit que des photos **n'ont pas encore été lues**, mieux vaut attendre : la date et la commune données par
l'appareil sont souvent plus précises.

## 5. Se tromper n'est pas grave

En bas du cartouche, **Dernier lot : Annuler** remet tout comme avant. Le lot précédent devient alors annulable à son
tour. Une valeur changée depuis est gardée.

## 6. Ranger ses photos dans Synology Photos (administrateurs)

Synology Photos reste l'outil des photos. Il montre trois dossiers du NAS :

| Photos | Dossier | Dans Synology Photos |
|---|---|---|
| communes (famille, sorties, voyages) | partage `photo` | espace partagé |
| de Thomas | `homes/Tom/Photos` | espace personnel de Thomas |
| de Marie-Laure | `homes/MLB/Photos` | espace personnel de Marie-Laure |

Menu **Rangement**, onglet **Photos** : les photos du NAS qui sont **ailleurs**, dossier par dossier, avec leur nombre,
leurs dates et leurs lieux. Cliquez un dossier pour y descendre ; le fil d'Ariane permet de remonter.

- Une « photo » est une image dont **l'appareil a écrit la date** de prise de vue. Les logos, scans et images de sites
  sont comptés dans **Autres images** et ne sont jamais proposés.
- **Déjà rangées** : même taille et même seconde de prise de vue qu'une photo déjà dans Synology Photos. Elles restent
  où elles sont.
- **En double** : plusieurs exemplaires, dont aucun dans Synology Photos.
- Une photo déjà dans un des trois dossiers **ne bouge jamais** : elle peut être dans un album. Les sauvegardes de
  téléphone non plus : le téléphone les renverrait.

### Décider, préparer, ranger

1. **À qui sont les photos ?** Choisissez **Thomas**, **Marie-Laure**, **Photos communes** ou **Laisser ici**. La
   décision vaut aussi pour les sous-dossiers, sauf ceux qui ont la leur. **Retirer la décision** l'efface.
2. **Rangées** : dans un dossier du même nom (« 2024-10 Canada » reste « 2024-10 Canada », l'évènement n'est pas
   éclaté) ou **par mois** (`2024/2024-10`). À la racine d'un compte, c'est toujours par mois.
3. **Préparer** reprend toutes les décisions du compte et dit combien de photos sont prêtes, et pourquoi les autres
   attendent : probablement déjà dans Synology Photos, destination pas encore déclarée, ou pas vues au dernier scan.
4. **Ranger les photos préparées** : l'aperçu se limite au dossier affiché et liste chaque photo, d'où et vers où.
   Décochez ce qui doit attendre, puis confirmez. Le lot apparaît dans **Lots**.

Seules les photos partent : les documents, logos et scans du dossier restent où ils sont. **Commencez par un petit
dossier**, puis vérifiez dans Synology Photos qu'il apparaît bien, chez la bonne personne.

### Dans le même compte, ou d'un compte à l'autre

- **Dans le même compte** (`homes/Tom/Vacances` → `homes/Tom/Photos`) : la photo est déplacée, comme tout lot du
  Rangement.
- **Vers un autre compte, ou vers `photo`** : la photo est d'abord **copiée**, puis la copie est **relue** sur le NAS et
  comparée à l'original (même contenu, octet par octet). Seulement alors, l'original part en **quarantaine**, dans le
  dossier `DOUBLON-MATOTEQUE` à la racine de son partage, au même chemin. **Rien n'est supprimé.** Vider ce dossier est
  votre geste, une fois les photos vérifiées dans Synology Photos.
- Si la copie diffère, si l'écriture est refusée, si le disque est plein ou si le NAS coupe, **l'original reste où il
  est** et la ligne du lot dit pourquoi ; une copie ratée est mise de côté.
- Un nom déjà pris à l'arrivée reçoit un suffixe `_(2)` : rien n'est jamais écrasé.
- La fiche de la photo dans la GED la suit : date, lieu, évènement et étiquettes restent.

### Annuler

Dans **Lots**, **Annuler ce lot** remet chaque original à son ancienne place. Pour une photo copiée vers un autre compte,
la copie part ensuite dans la **corbeille du NAS** (`#recycle`) du partage d'arrivée, ou à défaut dans
`DOUBLON-MATOTEQUE`. Une copie n'est retirée que si son original est bien revenu : le seul exemplaire n'est jamais
retiré.

### Ce qu'il faut avant

- Le compte de départ **et** celui d'arrivée doivent être des **emplacements** du Rangement (onglet **Carte**). Sinon,
  sous les boutons, un message dit lequel déclarer ; la décision est gardée en attendant.
- Le compte `svc-rangement` doit pouvoir **écrire** sur les deux (dans DSM). Sinon le lot est refusé, sans rien
  bouger.
- L'adresse de Synology Photos se règle dans **Paramètres › Intégrations** : le lien **Ouvrir Synology Photos**
  apparaît alors dans l'onglet.

## Questions fréquentes

- **Le filtre « Lieu » n'apparaît pas.** Aucun lieu n'est encore connu : la lecture de la nuit n'est pas passée, ou il
  reste des propositions à valider.
- **Une photo n'a pas de lieu.** L'appareil n'a pas enregistré la position, et rien d'autre ne la donne. Remplissez
  son dossier en masse.
- **Pourquoi « London » et pas « Londres » ?** À l'étranger, la ville porte son nom d'origine. Le pays est en français.
- **Un dossier « Irlande » ne donne rien ?** Matothèque ne propose que des communes, pas un pays seul.
- **Je ne vois pas un dossier dans le cartouche.** Seuls les emplacements déclarés dans **Rangement** y figurent.
- **L'assistant IA peut-il chercher par lieu ?** Non. Utilisez la recherche simple ou les filtres.
- **Un dossier plein de photos n'apparaît pas dans l'onglet Photos.** Ses images n'ont pas de date d'appareil, ou ne sont
  pas encore lues : la lecture se fait la nuit. Il est peut-être aussi déjà dans un des trois dossiers de Synology Photos.
- **« Probablement déjà dans Synology Photos » : est-ce sûr ?** Non, c'est une présomption (même taille, même seconde de
  prise de vue). Ces photos restent en place ; vérifiez-les avant de les supprimer vous-même.
- **Que contient `DOUBLON-MATOTEQUE` ?** Les originaux dont la copie a été contrôlée. Ni la carte du Rangement ni
  l'onglet Photos ne le lisent. Videz-le vous-même, après vérification.
- **Une photo rangée n'apparaît pas dans Synology Photos.** Synology Photos indexe les nouveaux fichiers avec un peu
  de retard. Si elle manque encore le lendemain, vérifiez que le compte concerné peut la lire, dans DSM.
