# Parcourir vos documents dossier par dossier

Matothèque montre vos dossiers de la même façon partout : la GED, les Sources et la Carte du Rangement
utilisent le même explorateur.

## Ce que vous voyez

- **À gauche, les emplacements** : votre NAS, le wiki, un service en ligne… Chaque carte dit combien de
  documents il contient et quelle part du total il représente.
- **À droite, le dossier ouvert** :
  - en haut, le **chemin** (`NAS-MATO › home › Factures`) : cliquez un nom pour remonter à ce niveau ;
  - un bandeau de **totaux** ;
  - le **tableau** des sous-dossiers, le plus gros en premier, avec une barre et le **pourcentage écrit** à
    côté.

Dans la GED et les Sources, la part se compte en **nombre de documents**. Dans le Rangement, elle se compte
en **octets** (la place sur le disque).

## Dans la GED : le bouton « Dossiers »

À côté de « Tout afficher », **Dossiers** ouvre l'explorateur.

- Cliquez un dossier pour y descendre, un fichier pour ouvrir sa fiche.
- **Sans texte** : les documents dont aucun texte n'a pu être lu (une photo, un scan illisible…). La
  recherche ne les trouve pas.
- **État** : « indexé », « en cours », « en erreur » ou « sans texte », toujours écrit en toutes lettres.
- L'adresse de la page suit le dossier ouvert : le bouton **Précédent** du navigateur remonte d'un niveau,
  et vous pouvez **copier l'adresse** pour retrouver ce dossier plus tard.

Lancer une recherche ou cliquer **Tout afficher** referme l'explorateur.

## Dans les Sources : retirer des dossiers de l'index

*Paramètres › Sources & indexation › Indexés* ouvre les dossiers indexés d'une source.

1. Descendez jusqu'au dossier voulu, cochez-le. Cocher un dossier retire **tout ce qu'il contient** : ses
   sous-dossiers affichent alors « compris dans la sélection ».
2. Cliquez **Retirer de l'index**, puis confirmez. La fenêtre indique combien de documents partiront.

Les **fichiers sur le NAS ne sont jamais supprimés** : seule la GED les oublie. Vous pourrez les indexer de
nouveau plus tard. Un gros dossier peut prendre une minute.

La colonne **Surveillance** reste disponible : « Surveiller » fait comparer ce dossier au NAS tout seul, à la
fréquence choisie.

## Dans les Sources : les partages du NAS

Sous chaque source réseau, une ligne résume ses partages : combien sont **suivis**, et ceux **en panne**
(en rouge). Cliquez-la pour voir le tableau :

- **Suivi** : cochez pour que Matothèque compare ce partage au NAS à chaque synchro ; décochez pour l'arrêter.
  Ne plus suivre **ne retire rien** de l'index et ne touche à aucun fichier. « par … » : un autre compte du
  NAS lit déjà ce partage.
- **Fiches**, **Volume** : ce que l'index connaît de ce partage.
- **Dernière synchro** : quand, et ce qu'elle a trouvé ; « ⚠ en échec » en rouge, les fichiers seront retentés.
- **Fréquence** : « Comme la source » ou une fréquence propre à ce partage.
- **Traitement** : ce que Matothèque fait d'un fichier qui **arrive** dans ce partage.
  - **Tout traiter** : texte, fiche IA (catégorie, résumé, tags) et recherche par le sens.
  - **Texte sans IA** : le texte et les étiquettes (titre, artiste, album d'un morceau…) sont lus, la
    recherche par les mots marche ; pas de fiche IA, pas de transcription. Pour la musique, par exemple.
  - **Catalogue seul** : nom, taille et date ; le fichier n'est même pas ouvert. Pour un partage énorme
    dont on veut seulement savoir ce qu'il contient.

  Changer de traitement **ne refait rien** sur ce qui est déjà indexé : les fiches IA déjà faites restent.
  Une photo ou une vidéo n'est jamais passée à l'IA d'office, quel que soit le réglage : « Forcer l'analyse »
  sur sa fiche la décrit à la demande.
- La flèche ↻ synchronise **ce partage seul**, tout de suite.

Un partage **en panne** (le NAS ne le montre plus, ou le compte ne peut plus le lire) n'est plus synchronisé
et **aucune de ses fiches n'est marquée disparue** : il repart seul quand il répond de nouveau.

