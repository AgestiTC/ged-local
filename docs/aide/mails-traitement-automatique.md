# Comment Matothèque traite vos mails toute seule

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact (la suite prévue d'un
> mail retrouve l'aide par son titre). Texte rédigé le 24/12/2026 pour la v1.380.0 — plan
> « Traitement automatique des mails », étapes 1 à 6.

Matothèque trie déjà vos mails et propose un dossier pour leurs pièces jointes (voir *Comment Matothèque
trie vos mails et range leurs pièces jointes*). Le **traitement automatique** va un cran plus loin : d'après
la catégorie d'un mail, il **prévoit une suite**, la **montre**, et — quand vous l'y autorisez — la **fait**
à votre place, en ne vous laissant que les cas douteux. Les règles ne changent pas :

- rien n'est déplacé, supprimé ni envoyé depuis votre boîte ; aucun brouillon n'y est déposé sans votre clic ;
- toute l'IA est **locale** (jamais GECO) ;
- chaque geste automatique est **écrit**, **visible sous le mail**, et **se défait d'un clic** ;
- chaque personne n'est traitée que pour **sa** boîte.

## La suite prévue, par catégorie

| Catégorie du mail | Ce que Matothèque prévoit | Ce qui vous reste |
|---|---|---|
| **Factures, Banque, Santé, Administratif** | ranger chaque pièce jointe dont la proposition est sûre ; créer une **tâche** avec l'échéance lue dans le mail | payer, contrôler les cas douteux |
| **Rendez-vous** | créer le **rendez-vous** dans votre agenda, marqué « proposé » | le garder ou le refuser |
| **Commandes** | marquer **traité** ; une tâche « suivre la livraison » si une date de livraison est lue (sinon rien, sans alerte) | rien, sauf litige |
| **Famille, Prioritaire** avec statut « à répondre » | préparer un **brouillon de réponse**, gardé dans Matothèque | relire, puis créer le brouillon ou envoyer |
| **Information, Lettres d'info, Supervision** | marquer **traité** | rien |

La suite apparaît dans le volet de lecture du mail, dans un encadré violet **« Suite prévue »**, avec pour
chaque action son état et sa raison :

| État | Sens |
|---|---|
| **prévue** | sera faite dès que le mode le permet (voir plus bas) |
| **à décider** | Matothèque ne tranche pas seule : confiance trop basse, expéditeur jamais validé, date absente ou douteuse, agenda non réglé… la raison est écrite à côté |
| **en cours** | partie en tâche de fond (rangement, IA locale) |
| **faite** | faite ; l'objet créé est montré dessous ; un bouton permet de défaire |
| **annulée** | défaite, refusée, ou devenue sans objet (vous aviez posé un statut à la main) |

## Trois réglages, tout éteint au départ

Dans *Paramètres › Communication › Traitement automatique des mails* :

1. **Mode** — *Éteint* (rien n'est calculé), **À blanc** (les suites sont calculées et montrées, **rien n'est
   fait**), *Actif* (les suites sont faites). Commencez **à blanc** une semaine : vous verrez, sous chaque mail,
   ce que Matothèque aurait fait.
2. **Catégories ouvertes** — en mode Actif, seules les catégories cochées sont faites ; les autres restent
   montrées. Ouvrez-les **une par une** (Lettres d'info d'abord, c'est la plus sûre).
3. **Seuil de confiance** — en dessous, la suite n'est pas faite : le mail va dans **À décider** avec la raison.

Et **par boîte** : dans *Mes mails › Mes boîtes*, chaque personne coche *Traitement automatique* sur **sa**
boîte. Une boîte non cochée n'est jamais traitée, quel que soit le mode.

Pour qu'une tâche ou un rendez-vous puisse être créé, il faut aussi **un agenda Matothèque en écriture** et
**une liste de tâches par défaut** dans *Paramètres › Agendas et contacts*. Sans eux, la suite passe
« à décider », avec le motif.

## Ce que fait chaque action, et comment la défaire

**Marquer traité.** Le statut *proposé* du mail passe à « traité » — jamais par-dessus un statut que vous avez
posé vous-même. **Annuler** remet le statut proposé d'avant.

**Ranger la pièce jointe.** Elle n'est rangée toute seule que si **vous avez déjà rangé à la main une pièce
du même expéditeur vers ce dossier** : votre premier rangement vaut validation pour les suivants. Tout cas
nouveau reste « à décider ». Le rangement passe par le même chemin que votre clic *Ranger* (antivirus,
indexation). **Annuler** : le fichier écrit part en quarantaine (`DOUBLON-MATOTEQUE`, à côté du dossier), sa
fiche est retirée, la pièce redevient « à ranger » — rien n'est supprimé.

**Créer une tâche, proposer le rendez-vous.** Le mail est relu, l'IA locale en lit la date, l'heure, le lieu ou
l'échéance (comme les boutons *Rendez-vous* et *Tâche*), et l'objet est créé **sur votre agenda ou votre liste**
— donc sur le téléphone — marqué **« proposé par Matothèque »** (badge dans Agenda / Tâches, mention dans la
note). Date absente ou incohérente avec le jour écrit dans le mail : rien n'est créé, le mail va « à décider ».
Une tâche ou un rendez-vous que vous aviez déjà créé depuis ce mail n'est pas doublé. **Refuser** le supprime de
l'agenda et du téléphone ; le refus est gardé et il ne sera pas recréé.

**Préparer un brouillon de réponse.** L'IA locale rédige la réponse (le même texte que le bouton *Rédiger*,
en votre nom) ; il est **gardé dans Matothèque**, rien n'est écrit dans votre boîte. **Ouvrir** le met dans la
fenêtre *Répondre*, modifiable : vos deux clics habituels, *Créer le brouillon* ou *Envoyer maintenant*, ne
changent pas. Si un mail plus récent du même expéditeur est arrivé dans le fil, la fenêtre le dit (« brouillon
dépassé »). **Oublier** retire le texte ; rien à défaire ailleurs.

## La file « À décider »

La tuile **À décider**, en haut de *Mes mails*, compte les mails dont une suite attend votre décision. Sous
chaque suite à décider, deux boutons :

- **Faire quand même** — votre clic vaut validation : le seuil et la règle de l'expéditeur déjà validé sont
  levés. « Marquer traité » est fait tout de suite ; la pièce est rangée dans le dossier proposé ; une tâche, un
  rendez-vous ou un brouillon repartent en tâche de fond (si l'IA ne lit toujours pas de date, la suite revient
  « à décider » : les boutons *Tâche* / *Rendez-vous* restent le recours).
- **Ne rien faire** — la suite est annulée, rien n'est fait pour ce mail, la décision est gardée.

Poser vous-même un statut sur un mail (*À traiter*, *À répondre*, *Traité*) annule ses suites encore ouvertes :
vous vous en êtes occupé.

## Le résumé du matin

Une fois par jour, la cloche reçoit **« ✉️ Mails : 42 reçus, 35 traités seuls, 7 à décider »**, avec un lien
vers la file À décider. Deux relèves le même jour ne font qu'un résumé (mis à jour tant qu'il n'est pas lu) ;
aucun mail reçu, aucun résumé. Il ne cite jamais un expéditeur ni un objet. Il se coupe dans
*Paramètres › Alertes* (« Mes mails : résumé du traitement automatique ») et respecte vos heures de silence et
votre mail récapitulatif.

## Questions fréquentes

**La suite prévue n'apparaît pas.** Le mode est *Éteint*, ou le mail n'est pas encore trié (le tri par l'IA
passe en tâche de fond), ou vous lui avez posé un statut à la main.

**Tout est « à blanc » alors que le mode est Actif.** La catégorie n'est pas cochée, ou la boîte n'est pas
ouverte dans *Mes mails › Mes boîtes*. Les trois conditions doivent être réunies.

**Une tâche a été créée, je n'en veux pas.** *Refuser* sur la suite : elle disparaît du téléphone aussi, et ne
reviendra pas. Supprimer la tâche depuis le téléphone marche aussi ; la suite reste « faite » jusqu'à ce que
vous la refusiez.

**Le brouillon ne dit pas ce que je veux.** Ouvrez-le, puis *Rédiger* avec une consigne : l'IA en produit une
nouvelle version. Ou écrivez vous-même ; rien ne part sans votre clic.

**Quel modèle d'IA ?** L'usage « rapport » pour le brouillon, la date et l'échéance (*Paramètres › Services &
modèles IA*). Les consignes `mail.reponse`, `mail.rdv`, `mail.tache` se modifient dans
*Paramètres › Prompts système*.
