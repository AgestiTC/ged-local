# Plan — Boîte mail commune

> **État :** étapes 1 à 3 livrées en v1.401.0, étape 4 en v1.402.0 (25/12/2026) ; reste à Thomas : publier la page d'aide et faire l'essai réel à deux comptes. Demande de Thomas du 25/12/2026 : pouvoir autoriser une autre
> personne du foyer sur une boîte mail. Réalise la décision D-7 et la partie « boîte commune » de
> l'étape D2 de [plan-mails-agenda-contacts-taches.md](plan-mails-agenda-contacts-taches.md).
> Pour les agendas, rien à faire ici : le partage se fait dans Synology Calendar, et depuis la
> v1.400.0 chacun peut ouvrir l'agenda partagé aux rendez-vous (*Paramètres › Agendas*).

## Décisions (validées par Thomas le 25/12/2026)

| N° | Décision |
|---|---|
| C-1 | **Le propriétaire partage.** Il ajoute des membres à sa boîte, avec un droit par personne : **lecture** < **traitement** < **envoi** (chaque droit contient le précédent). Lui seul règle la boîte (mot de passe, signature, fenêtre, traitement automatique) et gère les membres. |
| C-2 | **Communs** : les messages, leur statut (« traité · par qui »), leur catégorie, les dossiers de la boîte. **Personnels** : règles de tri et listes d'expéditeurs, modèles de réponse, contacts, liens vers ses rendez-vous et ses tâches. |
| C-3 | **Le traitement automatique tourne une fois par boîte**, avec les réglages du propriétaire ; les membres en voient le résultat. |

## Ce que chaque droit ouvre

| Droit | Ouvre |
|---|---|
| lecture | voir la boîte dans « Mes mails », lister et lire les messages, voir les dossiers, télécharger une pièce jointe |
| traitement | + marquer lu / à traiter / traité, changer la catégorie, signaler un indésirable, déplacer, corbeille et restauration |
| envoi | + répondre, transférer, écrire un nouveau mail, enregistrer un brouillon depuis cette boîte |
| propriétaire seul | régler la boîte, la supprimer, gérer les membres, les interrupteurs du traitement automatique, les dossiers suivis, **ranger une pièce jointe ou archiver un mail dans la GED**, vider la corbeille, se désinscrire d'une lettre |

## Conséquences assumées (relevées dans le code avant de commencer)

1. **« Lu » est commun** : il est écrit sur le serveur de messagerie dès la première lecture, quel que soit le lecteur.
2. **Les listes d'expéditeurs et les exemples de tri restent ceux du propriétaire** : la relève et l'IA ne lisent que les siens. Un membre qui signale un indésirable ou corrige une catégorie change **le message**, pas les listes ni les exemples.
3. **Rangement dans la GED réservé au propriétaire** : il écrit dans SON périmètre de documents. Un membre voit les pièces jointes et les télécharge, sans les ranger.
4. **Les puces « rendez-vous » et « tâche » d'un mail sont personnelles** : chacun ne voit que les siennes.
5. **Le résumé quotidien et le briefing restent au propriétaire** ; le compteur ✉ de l'en-tête compte les boîtes auxquelles on a accès.
6. **Une réponse part au nom de la personne connectée**, avec la signature de la boîte.
7. **Ne pas connecter deux fois la même boîte** : un membre qui la reconnecte chez lui crée une seconde relève. L'écran le signale (étape 4).

## Étapes

- [x] *(v1.401.0)* **Étape 1 — Membres et lecture.** Table `mail_compte_acces` (boîte, personne, droit) ; point de passage unique dans `services/mail/proprietaire.py` (boîtes accessibles, boîte accessible, message accessible, chacun avec le droit demandé) ; routes des membres (propriétaire seul) ; un membre voit la boîte, sa liste, ses dossiers, lit un message et ses pièces jointes ; l'écran des boîtes gagne « Partager » et dit à qui appartient une boîte partagée.
- [x] *(v1.401.0)* **Étape 2 — Traitement.** Statut, lu, catégorie, indésirable, déplacement, corbeille et restauration : ouverts au droit « traitement », refusés (403) au droit « lecture ». La suppression définitive reste au propriétaire.
- [x] *(v1.401.0)* **Étape 3 — Envoi.** Répondre, transférer, nouveau mail, brouillon : ouverts au droit « envoi ».
- [x] **Étape 4 — Finitions (v1.402.0).** Boutons hors droit masqués dans « Mes mails » (bandeau « Boîte de X, partagée en … ») ; alerte « boîte déjà connectée par X » à la connexion par mot de passe, et au retour de Microsoft depuis la v1.403.0 ; message du garde d'accès ; page d'aide [docs/aide/mails-boite-commune.md](aide/mails-boite-commune.md). **Reste à Thomas** : publier la page dans le wiki, et l'essai réel à deux comptes.
