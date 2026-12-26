# Qui voit quoi : accès et partage

Cette page s'adresse à l'administrateur de Matothèque. Elle explique comment ouvrir des documents à
Marie-Laure ou aux enfants.

## La règle

- Un **administrateur** voit tout.
- Les autres ne voient **aucun document tant que rien ne leur est ouvert**. Un oubli cache un document, il ne
  l'expose jamais.
- Un document est visible si **son dossier ou sa catégorie** est ouvert, ou s'il a été partagé un par un.
- Chacun voit aussi ce qu'il apporte : ses dépôts, ses scans, les pièces jointes rangées depuis ses mails.

La règle vaut partout : la liste, la recherche, les questions à l'IA, les rapports, les aperçus. L'IA ne lit
que les documents de la personne qui pose la question.

## Les trois rôles

Le rôle vient du groupe de la personne sur le NAS, il ne se change pas dans Matothèque.

| Rôle | Ce qu'il ouvre |
|---|---|
| Administrateur | Tout, y compris les Paramètres et le Rangement |
| Utilisateur | Ses documents, Créer, le wiki, les modules du foyer (mails, agenda, dossiers…) |
| Enfant | Ses documents, Créer, le wiki. Pas les modules du foyer |

Le nom du groupe des enfants se règle dans **Paramètres › Authentification**.

## Ouvrir un dossier ou une catégorie

1. **Paramètres › Utilisateurs**, puis **Ce qu'elle voit** sur la ligne de la personne.
2. Onglet **Dossiers** : cliquez un nom pour descendre, puis **Ouvrir**. Tout ce qui est dessous s'ouvre avec
   (« ouvert au-dessus »).
3. Onglet **Catégories** : **Ouvrir** donne tous les documents de cette catégorie, où qu'ils soient rangés.
4. En haut, vérifiez le **nombre de documents** : une catégorie en donne parfois plus qu'on ne croit, car
   c'est l'IA qui classe.

Pour refermer, cliquez la croix de l'étiquette verte. Le changement s'applique tout de suite.

> La personne apparaît dans la liste à sa **première connexion**. Elle ne voit alors aucun document.

## Partager un seul document

Ouvrez la **fiche** du document, puis **Partager avec…** et cochez la personne. Sa cloche la prévient, avec un
lien vers la fiche. Décochez pour retirer le partage.

## Ce que chacun produit

Rapports, questions à l'IA, projets, présentations, regroupements : chacun voit **les siens**, l'administrateur
voit tout.

## Fermer des menus à une personne

Le rôle ouvre des menus ; on peut en **refermer** certains à une personne précise, sans toucher aux groupes du
NAS. Exemple : Marie-Laure garde Mails et Agenda, mais pas Scans.

1. **Paramètres › Utilisateurs**, puis **Ce qu'elle voit** sur la ligne de la personne.
2. Onglet **Menus et outils** : une case par menu, rangée par thème. **Décochez** pour fermer, cochez pour
   rouvrir. Chaque clic s'enregistre tout de suite et s'inscrit au journal d'activité.
3. Dans la liste des personnes, **« N menus fermés »** s'affiche sous l'état ; un clic ramène à l'onglet.

Une case grisée ne se règle pas ici : un administrateur a toujours tous les menus, et un enfant n'a déjà pas les
menus du foyer. Pour donner **plus** qu'un rôle, il faut changer le groupe de la personne sur le NAS.

Pour la personne, un menu fermé :

- **disparaît de son menu**, et sa page affiche « Ce menu n'est pas ouvert pour vous » ;
- **disparaît aussi des autres pages** : par exemple, Liens fermé retire « Documents liés » de la fiche d'un
  document, Tâches fermé retire le bouton « Tâche » d'un mail ;
- ne lui envoie plus d'**alertes** dans la cloche (elles reviennent si on rouvre) ;
- est **refusé par le serveur**, pas seulement caché.

Le **briefing du jour** résume les mails, l'agenda et les tâches : il disparaît dès que l'un des trois est fermé.

> ⚠️ **Fermer un menu ne cache aucun document.** Fermer la GED cache la page, pas les documents : Créer peut
> toujours en citer. Pour cacher des documents, utilisez l'onglet **Documents** (ci-dessus).

> ℹ️ Les **rappels vocaux** des rendez-vous sont joués par une automatisation installée dans Home Assistant.
> Fermer l'Agenda ne la retire pas : supprimez-la dans Home Assistant si la personne ne doit plus les entendre.

Le changement compte tout de suite pour le serveur. L'écran de la personne se met à jour à son prochain
chargement de page, ou à sa première demande refusée.

## Bon à savoir

- Ces réglages ne changent que ce que **Matothèque** montre. Les droits sur les fichiers du NAS se règlent sur
  le NAS.
- Si une personne dépose un fichier identique à un document fermé, elle voit la fiche de son propre dépôt.
- Chaque ouverture et chaque retrait est inscrit au journal d'activité.
