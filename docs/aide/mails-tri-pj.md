# Comment Matothèque trie vos mails et range leurs pièces jointes

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact (la page
> « Mes mails » retrouve l'aide par son titre). Texte rédigé le 27/11/2026 pour la v1.261.0.

Matothèque relève vos boîtes toutes les 5 minutes et vous montre tous vos mails dans une seule
liste. Elle trie, repère les indésirables et les lettres d'info, propose un statut, et un dossier
pour les pièces jointes. **Vous gardez la main** :

- rien n'est déplacé, supprimé ni étiqueté dans votre boîte ;
- rien n'est rangé dans la GED sans votre clic ;
- toute l'IA des mails est **locale** : un mail ne part jamais vers GECO.

## Les tuiles

| Tuile | Ce qu'elle compte |
|---|---|
| **Non lus** | Les mails pas encore ouverts. |
| **Prioritaires** | Les mails classés *Prioritaire*. |
| **À traiter** / **À répondre** | Le statut que vous avez posé, sinon celui proposé par le tri. |
| **Proposés** | Les statuts proposés que vous n'avez pas encore confirmés. |
| **PJ à ranger** | Les pièces jointes qui attendent votre décision (voir plus bas). |
| **Traités** | Les mails marqués traités. |
| **Indésirables** | Les mails mis de côté (voir plus bas). |
| **Total** | Tous les mails de la fenêtre relevée (7 jours par défaut). |

Cliquez une tuile pour filtrer la liste ; recliquez pour revenir à tout.

## Les catégories

Chaque mail reçoit une catégorie de la liste : *Prioritaire, Famille, Administratif, Factures,
Banque, Santé, Crèche / école, Commandes, Rendez-vous, Supervision, Information, Lettre d'info*.

- **Des règles d'abord**, sans IA, pour ce qui est évident : votre banque, les impôts, l'école, un
  transporteur, une facture en pièce jointe, une invitation d'agenda, une alerte de supervision.
- **L'IA locale ensuite**, en tâche de fond, pour le reste. Tant qu'elle n'est pas passée, le mail
  est compté dans « N en attente du tri ».
- Les **puces** sous les tuiles filtrent par catégorie. Elles se combinent avec une tuile :
  *Factures* + *À traiter* montre les factures à traiter.
- **Masquer les lettres d'info** (case à droite) les retire de la liste, des tuiles et de la
  pastille ✉ de l'en-tête. Leur puce reste, pour les revoir d'un clic.

**Corriger** : dans le volet de lecture, choisissez une autre catégorie. Ce mail ne sera plus
jamais reclassé, et l'IA s'inspire de vos dernières corrections pour les mails suivants.

## Le statut proposé

Quand un mail demande une action, le tri propose **À traiter** (facture, échéance, démarche) ou
**À répondre** (une question qui vous est adressée). Il s'affiche **en pointillés, avec un « ? »**.

- **Confirmer** le garde ; **Rien à faire** le retire.
- Une lettre d'info ou une notification n'est jamais « à traiter ».
- Dans une boîte partagée, chacun voit « Traité · Prénom ».

## Les indésirables

Un mail est mis de côté **sans IA** quand un indice ne trompe pas : votre fournisseur l'a rangé
en Spam, le serveur l'a marqué comme spam, son expéditeur n'est pas autorisé par son propre
domaine, ou le nom affiché montre une autre adresse que la vraie. Les cas **douteux** sont
tranchés par l'IA locale ; **dans le doute, le mail reste** dans votre liste.

Ouvrez un mail de la tuile **Indésirables** : un bandeau dit **pourquoi** il a été écarté.

- **Ce n'est pas indésirable** : l'expéditeur ne sera plus jamais écarté, et ses autres mails
  reviennent dans la liste.
- **Toujours indésirable** : tous ses mails, présents et futurs, sont écartés.

## Les abonnements

Les lettres d'info sont reconnues à leurs en-têtes, sans IA. Le bouton **Abonnements (N)** les
regroupe par expéditeur :

- **Tout marquer lu** pour un expéditeur ;
- **Se désinscrire**, toujours après votre accord, car c'est une connexion vers Internet. Si
  l'expéditeur le permet, Matothèque le prévient elle-même (et l'inscrit au journal d'activité) ;
  sinon, sa page de désinscription s'ouvre et vous terminez la démarche.

## Les pièces jointes à ranger

Pour chaque pièce jointe utile (PDF, document bureautique, photo d'un document), l'IA locale
propose **un dossier, un nom et des tags**. Les logos, les signatures et les petites images sont
ignorés, comme les pièces des mails indésirables.

- Les dossiers proposés viennent **seulement de vos profils de rangement** (ceux des scans,
  *Paramètres › Scanners & profils*) et de leurs sous-dossiers : l'IA ne peut rien inventer.
- La pièce est lue sur la boîte sans marquer le mail comme lu, et **passée à l'antivirus** avant
  la proposition puis avant l'écriture. Une pièce infectée est refusée.
- Une pièce **identique à un document déjà dans la GED** n'est pas copiée une seconde fois :
  **Lier à la fiche** relie seulement le mail au document existant.
- Une pièce dont le texte **ressemble beaucoup** à un document déjà rangé est signalée
  (« Ressemble à… ») : à vous de voir.

| Bouton | Ce qu'il fait |
|---|---|
| **Ranger** | Écrit la pièce dans le dossier proposé, sous le nom proposé, puis l'indexe. |
| **Autre dossier…** | Choisissez le profil, le dossier et le nom, puis **Ranger ici**. |
| **Reproposer** | Demande à l'IA de relire la pièce. |
| **Ignorer** | Sort la pièce de la liste (**Reprendre** depuis « Ignorées »). |
| **Valider les PJ sûres (N)** | Range d'un coup les propositions au-dessus du seuil « sûre » des scans, et lie les copies exactes. Une confirmation est demandée. |

Les mêmes cartes apparaissent dans le volet de lecture d'un mail. Une fois rangé, le document
affiche dans sa fiche **« Reçu par mail de … le … »**, une ligne visible seulement par la
personne à qui appartient la boîte.

Comme pour les scans, quand vous rangez **autrement** que proposé, votre choix sert d'exemple à
l'IA pour les pièces suivantes.

## Questions fréquentes

**Les tuiles restent à 0 juste après avoir connecté une boîte.** La première relève prend quelques
minutes ; le tri par l'IA se fait ensuite en tâche de fond, dans la plage horaire des tâches IA.

**Une pièce jointe ne reçoit pas de proposition.** Elle attend son tour (« L'IA locale va
proposer un dossier »), ou vous n'avez aucun profil de rangement : créez-en un dans
*Paramètres › Scanners & profils*. Vous pouvez toujours **Choisir le dossier…** à la main.

**« Le mail n'est plus dans la fenêtre relevée ».** Le mail est sorti des derniers jours relevés :
la pièce ne peut plus être lue. Une pièce déjà rangée garde son lien.

**Le modèle d'IA utilisé ?** Le tri et les indésirables utilisent l'usage « enrichissement », les
pièces jointes celui du « plan de classement » (*Paramètres › Services & modèles IA*). Les
consignes (`mail.tri`, `mail.indesirable`, `mail.pj_rangement`) se modifient dans
*Paramètres › Prompts système*.
