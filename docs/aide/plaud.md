# Les enregistrements PLAUD

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact. Texte rédigé le
> 13/12/2026 pour la v1.326.0, mis à jour pour la v1.328.0.

La page **PLAUD** (menu Documents, réservée à l'administrateur) montre vos réunions enregistrées : résumé, points clés,
actions, transcription et son. Chaque enregistrement devient aussi **un document de la GED**, trouvable par ce qui s'y est
dit.

Matothèque lit vos enregistrements dans **OpenPlaud**, installé sur le PC-GAME. Elle n'appelle jamais le service de Plaud
sur Internet et n'écrit rien dans OpenPlaud.

## Brancher OpenPlaud (une fois)

1. Dans OpenPlaud, ouvrez les réglages et créez une **clé d'API** en lecture seule. Copiez-la : elle ne s'affiche qu'une fois.
2. Dans Matothèque : **Paramètres › Intégrations › PLAUD — enregistrements**. Saisissez l'adresse d'OpenPlaud
   (`http://192.168.…:3002`) et la clé, puis **Enregistrer** et **Tester**.
3. Ouvrez la page **PLAUD** et cliquez **Synchroniser**.

La clé est chiffrée et n'est jamais réaffichée. Vous pouvez la révoquer à tout moment dans OpenPlaud.

## Ce qui arrive, et quand

- Matothèque cherche du nouveau toutes les 15 minutes (réglable), ou quand vous cliquez **Synchroniser**.
- PC-GAME éteint : les enregistrements déjà reçus restent lisibles, seul le **son** manque. La suite arrive au réveil du PC.
- Un titre, un résumé ou une transcription modifiés dans OpenPlaud mettent à jour le même document, sans doublon.
- Un enregistrement effacé dans OpenPlaud **reste** dans Matothèque, avec la mention « supprimé à la source ».
- Si vous supprimez le document de la GED, il ne revient pas tout seul. La fiche PLAUD permet de l'y remettre.

## Mieux entendre une réunion

Voix lointaines ou étouffées ? Cliquez **Voix plus claire**, sous le lecteur. Le réglage ne vaut que pour l'écoute :
l'enregistrement n'est pas modifié. Le souffle peut monter un peu avec la voix ; cliquez à nouveau pour revenir au son
d'origine.

## La transcription

Matothèque reprend celle qu'OpenPlaud a faite, sinon celle de Plaud. S'il n'y en a aucune au bout de 30 minutes, l'IA locale
(Voxtral) transcrit, un enregistrement à la fois. Le son est copié le temps de la transcription, puis effacé.

Pour ne pas attendre, ouvrez la fiche et cliquez **Transcrire maintenant**. Le bouton **IA LOCAL | IA GECO**, en haut de
l'écran, choisit qui s'en charge :

- **IA LOCAL** : Voxtral, sur le PC-GAME. Le son ne quitte pas la maison.
- **IA GECO** : plus rapide. Le son de la réunion est envoyé au service de GECO.

La transcription automatique reste toujours locale. Une transcription déjà faite n'est pas refaite.

Une transcription peut se tromper, surtout sur les noms et les chiffres : en cas de doute, **réécoutez** depuis la fiche.

## Les actions

Les actions trouvées dans le résumé sont **proposées**, jamais créées toutes seules :

- **Créer la tâche** l'ajoute à votre liste de tâches par défaut, avec un lien vers le document ;
- **Écarter** la retire, **Reprendre** la remet.

Une action déjà traitée n'est pas proposée une seconde fois.

## Qui voit quoi

- La page PLAUD et les documents sont visibles de **l'administrateur seul**. Partager une catégorie entière avec quelqu'un
  ne lui montre jamais un enregistrement : il faut partager ce document-là, avec **Partager avec…**.
- Le rangement des documents se fait par l'IA locale. Si vous posez vous-même une question avec **IA GECO**, les passages
  utiles des documents lui sont envoyés, enregistrements compris. Restez sur **IA LOCAL** pour une réunion confidentielle.

## Si ça ne marche pas

| Message | Que faire |
|---|---|
| OpenPlaud ne répond pas | Allumer le PC-GAME, vérifier qu'OpenPlaud tourne |
| OpenPlaud refuse la clé | Créer une nouvelle clé dans OpenPlaud et la saisir dans Paramètres |
| Nouvelle adresse : ressaisis la clé | L'ancienne clé n'est pas envoyée à un autre serveur : collez-la de nouveau |
| Réponse inattendue d'OpenPlaud | Sa version a peut-être changé : rien n'est effacé, prévenez l'administrateur |
| Ajoute d'abord une liste de tâches | En choisir une dans Paramètres › Agendas et contacts |
