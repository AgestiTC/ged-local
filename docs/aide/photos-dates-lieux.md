# Retrouver ses photos par date et par lieu

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact (le cartouche
> « Métadonnées » du Rangement retrouve l'aide par son titre). Texte rédigé le 21/12/2026 pour la v1.356.1.

Matothèque connaît la **date**, le **lieu** (commune et pays) et l'**évènement** de vos photos. Vous pouvez vous en
servir pour les retrouver, et compléter ce qui manque, un dossier entier à la fois.

**Vos fichiers ne sont jamais modifiés** : tout est gardé dans Matothèque. **Rien ne sort de la maison** : la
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

## Questions fréquentes

- **Le filtre « Lieu » n'apparaît pas.** Aucun lieu n'est encore connu : la lecture de la nuit n'est pas passée, ou il
  reste des propositions à valider.
- **Une photo n'a pas de lieu.** L'appareil n'a pas enregistré la position, et rien d'autre ne la donne. Remplissez
  son dossier en masse.
- **Pourquoi « London » et pas « Londres » ?** À l'étranger, la ville porte son nom d'origine. Le pays est en français.
- **Un dossier « Irlande » ne donne rien ?** Matothèque ne propose que des communes, pas un pays seul.
- **Je ne vois pas un dossier dans le cartouche.** Seuls les emplacements déclarés dans **Rangement** y figurent.
- **L'assistant IA peut-il chercher par lieu ?** Non. Utilisez la recherche simple ou les filtres.
