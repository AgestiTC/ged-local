# Les téléchargements : SeedMover et lycostorrent

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact. Texte rédigé le
> 16/12/2026, mis à jour le 19/12/2026 pour la v1.347.0 (Nouveautés, Découvrir et Veille).

La page **Téléchargements** (menu **Téléchargements** de la barre du haut, réservée à l'administrateur) réunit deux outils de la maison :

- **SeedMover**, qui copie les fichiers de la seedbox vers le NAS : onglet **Transferts** ;
- **lycostorrent**, qui cherche un film, une série ou un album sur les indexeurs : onglet **Recherche**.

Matothèque ne fait que piloter ces deux outils, sur le réseau de la maison. Chaque fois qu'une action sort sur
Internet (lister la seedbox, chercher, télécharger), Matothèque vous le demande d'abord.

## Suivre les transferts

L'onglet **Transferts** montre quatre blocs :

- **En cours** : ce qui se copie, avec sa progression, et ce qui attend son tour (« En attente »).
- **Règles de récupération** : ce que SeedMover va chercher sur la seedbox, et où il le range.
- **Derniers transferts** : ce qui est terminé, annulé ou en échec, avec la raison de l'échec.
- **Connexions de SeedMover** : la seedbox et le NAS tels que SeedMover les connaît.

La page se met à jour toute seule : toutes les 5 secondes quand un transfert tourne, sinon chaque minute.
Si SeedMover ne répond pas, un message le dit en haut et la page garde ce qu'elle avait lu en dernier.

## Agir sur la file

- **Mettre en pause** arrête toute la file ; **Reprendre la file** la relance.
- La croix d'un transfert l'**annule**, après confirmation. Ce qui est déjà copié reste sur le NAS.

## Les règles de récupération

Une règle dit : « prends sur la seedbox, dans tel dossier, et copie vers tel dossier du NAS ».

- L'**interrupteur** met une règle en marche ou l'arrête.
- **Essai à blanc** montre ce que la règle prendrait aujourd'hui et où chaque élément irait. Rien n'est copié.
- **Lancer maintenant** met tout de suite en file ce que la règle prend. Un message donne le bilan
  (« 3 ajoutés à la file sur 5 trouvés »). Ce qui a déjà été récupéré est sauté.

Ces deux boutons font lister la seedbox, donc sortir sur Internet : Matothèque vous le demande avant.

## Créer ou modifier une règle

Cliquez **Nouvelle règle**, ou **Modifier** sur une règle existante.

1. Donnez-lui un **nom** (par exemple « Films »).
2. **Prendre sur** : la seedbox. **Dans le dossier** : le dossier de la seedbox à surveiller (vide = tout).
3. **Seulement les noms qui correspondent à** : facultatif, pour ne prendre qu'une partie des fichiers.
   Laissez vide si vous ne savez pas.
4. **Copier vers** : le NAS. **Dossier du plan de classement** : choisissez le dossier d'arrivée dans la liste.
   On ne tape jamais le chemin : la liste vient du plan de classement de la page **Rangement**. Sous la liste,
   Matothèque dit où SeedMover copiera.
5. **Rangement à l'arrivée** et **Si le fichier existe déjà** : en cas de doute, gardez « Ne pas toucher
   (recommandé) ».

Une nouvelle règle est créée **arrêtée**. Faites d'abord un essai à blanc, puis mettez-la en marche.

**Supprimer** (dans la fenêtre de modification) fait oublier à SeedMover ce que la règle a déjà récupéré.
Rien n'est effacé sur le NAS.

## Être prévenu dans la cloche

Matothèque regarde SeedMover toutes les 5 minutes. Quand des transferts se terminent ou échouent, la
**cloche** le signale, avec les noms et la raison des échecs. Un clic ouvre la page Téléchargements.

- Chaque transfert n'est signalé qu'une fois. Un transfert que quelqu'un a annulé ne l'est pas.
- Les deux alertes, « Téléchargements terminés » et « Téléchargements en échec », se règlent séparément dans
  vos préférences de notification.

## Chercher un film, une série, un album

Dans l'onglet **Recherche** :

1. Tapez un titre. Choisissez une **catégorie** si vous voulez (Vidéo, Musique, Jeux vidéo, Applications,
   Autres), ou laissez « Toutes ».
2. Décochez les **trackers** que vous ne voulez pas interroger. Il en faut au moins un.
3. Cliquez **Rechercher** et confirmez : lycostorrent va interroger ses indexeurs sur Internet. Seuls le texte,
   la catégorie et les trackers choisis sont envoyés.

Les résultats arrivent au bout de quelques secondes, **les plus partagés en premier**. Chaque ligne montre la
taille, le nombre de sources, l'indexeur et la date. **Voir** ouvre la fiche chez l'indexeur.

- **Déjà dans Plex** : vous avez déjà ce film.
- **Série dans Plex** : vous avez déjà cette série. La saison, elle, n'est pas vérifiée.
- Juste après un redémarrage de Matothèque, ces repères mettent quelques minutes à se préparer : une note le dit.

Le contenu pour adultes n'est jamais demandé ni affiché. Une note dit combien de résultats ont été masqués.

## Envoyer un résultat au client torrent

1. Cliquez **Envoyer** sur la ligne voulue.
2. Choisissez le **client torrent**. La **catégorie** est facultative.
3. Cliquez **Envoyer au client**, puis confirmez : le client va télécharger depuis Internet.

La ligne affiche ensuite **« Envoyé à … »** avec le nom du client.

Une recherche reste valable **15 minutes**. Au-delà, lycostorrent l'a oubliée : relancez la recherche avant
d'envoyer.

## Les Nouveautés

L'onglet **Nouveautés** montre ce que lycostorrent a repéré de récent : choisissez une rubrique (Films,
Séries, Musique…), puis ouvrez un titre pour voir ses torrents. Les repères **Déjà dans Plex** et
**Série dans Plex** s'y affichent aussi. **Envoyer** fonctionne comme dans la Recherche : choix du client,
confirmation, puis « Envoyé à … ».

## Découvrir

L'onglet **Découvrir** présente les films et les séries du moment, en cartes (titre, année, note, nombre de
torrents). Un clic sur une carte montre ses torrents, à envoyer de la même façon.

**Voir la fiche détaillée** demande d'abord votre accord : lycostorrent interroge alors un site de cinéma
sur Internet. Une fois accepté pour un titre, la question n'est plus posée. Les affiches ne sont pas
montrées : elles viendraient d'Internet.

## La Veille

L'onglet **Veille** liste les veilles de lycostorrent (« prévenez-moi quand tel film sort ») et ce
qu'elles ont trouvé.

- **Vérifier maintenant** lance tout de suite la recherche d'une veille, après confirmation. Cela peut
  prendre une à deux minutes.
- **Pause** et **Reprendre** arrêtent ou relancent une veille.
- Chaque proposition trouvée a son bouton **Envoyer**. Rien n'est envoyé tout seul : c'est vous qui
  choisissez. Une proposition déjà envoyée est marquée « Déjà envoyée ».
- Pour créer ou modifier une veille, **Ouvrir lycostorrent** ouvre son propre écran.

Le contenu pour adultes n'apparaît dans aucun de ces onglets.

## Réglage (administrateur)

**SeedMover** : **Paramètres › Intégrations › Téléchargements — lycostorrent et SeedMover** (partie « SeedMover »).

1. Saisissez l'adresse de SeedMover sur le réseau de la maison (`http://192.168.…:8780`).
2. Choisissez **Jeton d'API** : créez le jeton dans SeedMover (Paramètres › « Jeton d'API », version 0.16.0 ou
   plus), copiez-le aussitôt — il n'est affiché qu'une fois — et collez-le ici. Avec un SeedMover plus ancien,
   choisissez **Compte et mot de passe**, de préférence un compte réservé à Matothèque.
3. **Enregistrer** : Matothèque teste aussitôt la connexion. **Tester** la refait plus tard.

**lycostorrent** : **Paramètres › Intégrations › Téléchargements — lycostorrent et SeedMover** (partie « lycostorrent »).

1. Dans lycostorrent, **Paramètres › API** : créez la clé de Matothèque (chaque appli a la sienne) et copiez-la.
2. Dans Matothèque, saisissez l'adresse de lycostorrent (`http://192.168.…:5002`) et collez cette clé. Si elle
   est refusée plus tard, régénérez-la au même endroit dans lycostorrent et ressaisissez-la.
3. **Enregistrer**, puis **Tester** : le message donne le nombre de trackers joignables.

Pour envoyer des résultats, au moins un client torrent doit être réglé et activé dans lycostorrent. Pour les
repères « Déjà dans Plex », Plex doit être réglé dans Matothèque.

Les mots de passe et la clé sont chiffrés et ne sont jamais réaffichés. Si vous changez l'adresse ou le
compte, Matothèque les redemande. **Oublier** efface le réglage dans Matothèque, sans rien toucher dans
SeedMover ni dans lycostorrent.

## Si ça ne marche pas

- **« SeedMover n'est pas encore réglé »** ou **« lycostorrent n'est pas encore réglé »** : voir le réglage
  ci-dessus.
- **« SeedMover ne répond pas »** : SeedMover est peut-être arrêté. La page garde la dernière lecture ;
  réessayez plus tard.
- **Plus de notifications dans la cloche** : si le mot de passe de SeedMover a été refusé, Matothèque arrête
  d'essayer pour ne pas bloquer le compte. Corrigez le mot de passe, puis cliquez **Tester** dans les
  Paramètres : la surveillance reprend.
- **Aucun dossier dans « Dossier du plan de classement »** : le plan de classement est vide (le préparer dans
  Rangement), ou aucun de ses dossiers n'est visible depuis la connexion choisie dans SeedMover.
- **« Aucun tracker n'est activé pour cette recherche »** : activez des trackers pour cette catégorie dans
  lycostorrent.
- **« lycostorrent ne connaît plus cette recherche »** : il a sans doute redémarré. Relancez la recherche.
- **« Plex ne répond pas »** : la recherche marche, mais sans les repères « Déjà dans Plex ».
- **« L'envoi a peut-être abouti »** : lycostorrent n'a pas répondu à temps. Regardez d'abord dans le client
  torrent si le téléchargement est là, avant de réessayer : sinon il partirait deux fois.
- **« Aucun client torrent dans lycostorrent »** : ajoutez et activez un client dans lycostorrent.
- **« Ambigu, relancez la lecture »** : deux torrents se ressemblaient trop pour être sûr du bon. Rechargez
  l'onglet puis renvoyez.
- **« Renvoyer malgré tout »** : n'appuyez qu'après avoir vérifié dans le client torrent que le premier
  envoi n'est pas arrivé.
