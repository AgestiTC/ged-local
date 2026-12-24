# Comment Matothèque range, archive et nettoie votre boîte mail

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact (les volets « Dossiers » et
> « Mes abonnements » de Mes mails retrouvent l'aide par son titre). Texte rédigé le 24/12/2026 pour la
> v1.387.0 — plan « Mails : écrire dans la boîte », étapes 1 à 7.

Jusqu'ici Matothèque **lisait** votre boîte : elle triait, rangeait les pièces jointes, proposait des suites
(voir *Comment Matothèque traite vos mails toute seule*). Elle peut maintenant **y écrire**, exactement comme
le ferait votre téléphone : classer un mail dans un dossier, le mettre à la corbeille, la vider, se désinscrire
d'une lettre d'info — et **archiver un mail dans la GED**, sur le NAS. Les règles restent les mêmes :

- ce qui est fait dans la boîte est fait **sur le serveur** : le téléphone et les autres appareils le voient ;
- chaque geste est **écrit sous le mail** et **se défait d'un clic** (sauf la suppression définitive, qui se
  confirme en toutes lettres) ;
- l'automate n'écrit **que si vous l'y autorisez**, à blanc d'abord ; il ne se désinscrit **jamais** seul ;
- toute l'IA est **locale** ; la seule sortie vers Internet est la désinscription, toujours **après votre accord**.

## Les dossiers du serveur

Le volet **Dossiers** (à gauche de Mes mails, masquable) montre l'arbre de votre boîte tel que le serveur le
donne, relu à chaque relève : réception, corbeille, indésirables, archives, envoyés, brouillons, et vos propres
dossiers avec leurs sous-dossiers. Un clic sur un dossier filtre la liste sur lui.

**Suivre un dossier.** Seuls les dossiers **cochés** sont relevés (la réception et les indésirables le sont
toujours). Cocher lance une relève ; décocher retire ses mails de Matothèque, **pas du serveur**. La vue
principale, les tuiles et les suites prévues ne regardent que la réception et les indésirables : un dossier suivi
se consulte par l'arbre.

**Gérer les dossiers.** Le menu « ⋯ » d'un dossier : *Nouveau sous-dossier…*, *Renommer…* (jamais un dossier à
usage spécial), *Supprimer* (un dossier **vide** seulement). « Nouveau dossier » crée à la racine de la boîte.

**Déplacer un mail.** *Déplacer vers…* dans le volet de lecture, ou sur une **sélection** (cases de la liste).
Le mail change de dossier sur le serveur ; le dossier d'arrivée devient suivi, le mail y garde son statut, sa
catégorie, ses pièces et ses suites. Le déplacement est journalisé dans la suite du mail (« classer dans un
dossier → … ») et **Annuler** le remet d'où il venait. Un mail que vous classez à la main **apprend** à Matothèque
où vont les mails de cette catégorie (voir plus bas).

## Corbeille et suppression définitive

**Supprimer** (un mail ou une sélection) = mettre dans la **corbeille du serveur**, celle du téléphone. C'est un
déplacement : **Restaurer** le remet dans son dossier d'origine.

**Vue Corbeille** (cliquer la corbeille dans l'arbre) : *Restaurer*, *Supprimer définitivement* (un mail :
confirmation simple ; dès deux : taper **SUPPRIMER**) et **Vider la corbeille…** (tout, ou seulement les mails de
plus de N jours, depuis le serveur). Une suppression définitive **ne se défait pas** ; sa **trace** (quand, par
qui, quel mail) est gardée 30 jours et listée dans la fenêtre.

**Garde-fou** : un mail dont une pièce jointe n'est pas rangée dans la GED et qui n'y est pas archivé n'est
**jamais** supprimé définitivement — Matothèque le nomme et dit quoi faire (ranger la pièce, ou archiver le mail).

La corbeille est reconnue par ce que le serveur annonce, sinon par son nom (Trash, Corbeille, Deleted Items…).
Sans corbeille connue, rien ne se supprime : créez un dossier « Corbeille ».

## Archiver un mail dans la GED

**Archiver dans la GED** (volet de lecture) écrit le mail d'origine (fichier `.eml`, tel que le serveur le
garde) **sur le NAS**, après l'antivirus, puis l'indexe comme n'importe quel document : il se retrouve par une
recherche sur un mot du message, avec l'étiquette « mail archivé » et sa catégorie. **Rien n'est écrit ni effacé
dans la boîte** : le mail reste où il est.

Le dossier proposé : **à côté des pièces jointes déjà rangées** de ce mail ; sinon `Mails/‹Catégorie›/‹Année›`
sous la **racine d'archivage** (*Paramètres › Communication › Traitement automatique des mails*) ; sinon un profil
de rangement, comme pour une pièce jointe. Le nom proposé, `AAAA-MM-JJ_‹expéditeur›_‹objet›.eml`, se modifie.
Un mail déjà archivé ne l'est pas deux fois. La fiche GED renvoie au mail (« voir le mail »), et le mail montre sa
fiche (« Voir la fiche »).

**Annuler l'archivage** : le fichier part en quarantaine `DOUBLON-MATOTEQUE` à côté de son dossier, la fiche est
retirée ; on peut ré-archiver ensuite.

## Ce que l'automate peut faire dans la boîte — deux interrupteurs à part

Dans *Paramètres › Communication › Traitement automatique des mails*, **éteints par défaut** :

- **Archiver dans la GED** — catégories à archiver (factures, banque, santé, administratif au départ). Le `.eml` va
  à côté de ses pièces rangées, sinon sous la racine **dans un dossier que vous avez déjà utilisé pour archiver à la
  main** ; autrement la suite attend votre décision.
- **Écrire dans la boîte** — *classer* les catégories cochées **vers le dernier dossier où vous avez classé un mail
  de cette catégorie à la main** (sans dossier appris : à décider, avec la marche à suivre) ; *mettre à la corbeille*
  les indésirables **confirmés par vous ou vos règles** depuis plus de 7 jours, les lettres d'info traitées depuis
  plus de 90 jours, les mails archivés et traités depuis plus de 90 jours ; *vider la corbeille* au-delà de N jours
  (30 par défaut, 0 = jamais).

Ces suites suivent le **mode** du traitement automatique (à blanc : montrées, rien n'est fait ; actif : faites pour
les catégories et les boîtes ouvertes), exactement comme les suites sans risque. Dans un même mail : archiver
d'abord, puis classer ou corbeille. **Chaque geste se défait** depuis la suite du mail. Jamais touchés : une
facture, un relevé, un mail de santé, administratif, de famille, prioritaire ou un rendez-vous non archivé ; un
mail dont vous avez posé le statut ; un indésirable signalé par l'IA seule ; un mail dont une pièce n'est pas rangée.

Le **résumé du matin** dit alors : « Et sur la boîte : N archivés dans la GED, N classés, N mis à la corbeille,
N supprimés définitivement ».

## Se désinscrire d'une lettre d'info — proposé, jamais automatique

Une lettre d'info reçue **au moins 5 fois en 60 jours sans jamais être ouverte** reçoit une suite **« se
désinscrire »**, toujours **à décider**. Une lettre ouverte, ou moins de lettres : la proposition s'annule
d'elle-même. *Ne rien faire* est gardé : l'expéditeur n'est pas reproposé.

Sur la suite, *Faire quand même* est refusé : se désinscrire est une **sortie vers Internet**, qui se confirme dans
**Mes abonnements** (bouton *Voir Mes abonnements*). Là, les lignes proposées portent le badge **« jamais
ouvertes — se désinscrire ? »** ; cochez-en plusieurs et **Se désinscrire de la sélection (N)** : **une seule
confirmation** pour tout le lot, puis un résultat par ligne. Selon ce que l'expéditeur propose :

| Moyen dans le mail | Ce que fait Matothèque |
|---|---|
| Désinscription en un clic (RFC 8058) | le serveur prévient l'expéditeur, vers une adresse publique vérifiée, après une ligne au journal |
| Adresse `mailto:` | Matothèque **envoie le mail de désinscription depuis votre boîte** (serveur d'envoi réglé dans Mes boîtes), avec le sujet demandé |
| Simple lien | la page s'ouvre chez vous, dans un onglet : terminez-y la démarche |

**« Désabonné le … »** reste affiché. Juste après, Matothèque propose de **mettre à la corbeille** les lettres de cet
expéditeur (corbeille du serveur, restaurable). Une lettre qui **revient 15 jours ou plus après** votre désinscription
reçoit une suite « marquer indésirable (liste noire) », à décider : *Faire* = le même geste que *Toujours
indésirable* ; *Annuler* le défait. Une désinscription envoyée ne se défait pas : réabonnez-vous chez l'expéditeur.

## Questions fréquentes

**Le dossier que j'ai créé n'apparaît pas sur le téléphone.** Il est créé sur le serveur ; le téléphone le voit à
sa prochaine synchronisation (quelques minutes sur certains). S'il n'apparaît toujours pas, vérifiez qu'il est
abonné dans le client mail du téléphone (option « dossiers affichés »).

**Le mail déplacé est toujours dans la réception du téléphone.** Même raison : relevez sur le téléphone. Dans
Matothèque, *Relever* relit l'état du serveur.

**La corbeille ne se vide pas toute seule.** L'interrupteur *Écrire dans la boîte* est éteint, la purge est à
0 jour, le mode n'est pas *Actif*, ou la boîte n'est pas ouverte dans Mes boîtes. Et seuls les mails plus vieux
que N jours partent.

**Rien n'est classé automatiquement.** Matothèque n'apprend un dossier **que d'un classement fait à la main** :
classez une fois un mail de la catégorie vers son dossier, les suivants suivront (après la prochaine passe).

**La désinscription répond « pas de serveur d'envoi ».** Le mail de désinscription part de **votre** boîte : réglez
le SMTP dans *Mes mails › Mes boîtes*, ou ouvrez le lien de désinscription si l'expéditeur en donne un.

**Je veux tout voir avant de laisser faire.** Mode *À blanc* : chaque suite est montrée sous le mail avec sa raison,
rien n'est fait. Passez en *Actif* catégorie par catégorie, boîte par boîte.
