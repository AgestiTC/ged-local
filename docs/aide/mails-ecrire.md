# Écrire, répondre et transférer un mail depuis Matothèque

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact. Texte rédigé le
> 03/12/2026 pour la v1.276.0, complété pour la v1.279.0 (rendez-vous et tâche depuis un mail).

Depuis **Mes mails**, vous pouvez répondre, répondre à tous, transférer un mail ou en écrire un nouveau, avec
la boîte de votre choix. **Rien ne part sans votre clic** : une fenêtre s'ouvre, vous relisez, puis vous
choisissez « Créer le brouillon » ou « Envoyer maintenant ».

## Connecter sa boîte

**Mes mails › Mes boîtes** (bouton en haut de la page) : chacun y ajoute **ses** boîtes, les teste et règle sa
signature. Vos boîtes ne sont visibles que par vous.

- Gmail, Yahoo, iCloud, Orange, Free, SFR, La Poste, OVH, Gandi, Synology : choisissez le fournisseur, les
  serveurs se remplissent seuls. Certains demandent un **mot de passe d'application** (indiqué à l'écran).
- Microsoft 365 / Outlook : bouton « Connecter ma boîte Microsoft 365 » (l'administrateur a déclaré
  l'application une fois pour toutes).
- **Signature** : sous chaque boîte, « Signature des réponses ». Sans signature, Matothèque signe de votre nom.

## Les quatre façons d'écrire

| Bouton | Ce qui est pré-rempli |
|---|---|
| **Répondre** | l'expéditeur, l'objet « Re: … », le mail d'origine cité sous votre texte |
| **Répondre à tous** | en plus, les autres destinataires du mail en copie (jamais vous-même) |
| **Transférer** | l'objet « Tr: … », le mail d'origine recopié sous votre mot, **ses pièces jointes** (case pour les retirer) ; le mot d'accompagnement est facultatif |
| **Nouveau mail** | rien : choisissez la boîte d'envoi si vous en avez plusieurs |

Une **réponse** fait passer le mail d'origine en « traité ». Un transfert ne change pas son statut.

## Faire rédiger la réponse par l'IA

Pour une réponse, écrivez une **consigne** (« tutoie-la, accepte le rendez-vous de mardi ») puis cliquez
**✨ Rédiger**. L'IA **locale** propose un texte : relisez-le et corrigez-le, il ne part pas tout seul. Un mail
n'est jamais envoyé à une IA sur Internet.

## Joindre des fichiers

**Joindre des fichiers** ajoute des fichiers de votre ordinateur : au plus **10 Mo** au total, 20 pièces.

## Les modèles de mail

**Mes mails › Modèles** : vos modèles, que la fenêtre propose dans « Insérer un modèle… ».

- Quatre modèles sont fournis (accusé de réception, demande d'un document, relance, remerciement). Vous pouvez
  les retoucher ; **↺** rend leur texte d'origine.
- Créez les vôtres avec **Nouveau modèle**. Vos modèles et vos retouches ne sont visibles que par vous.
- Ces **repères** sont remplacés à l'insertion :

| Repère | Devient |
|---|---|
| `[[PRENOM]]` | votre prénom |
| `[[NOM]]` | votre nom complet |
| `[[DATE]]` | la date du jour |
| `[[EXPEDITEUR]]` | le nom de la personne à qui vous répondez |
| `[[OBJET]]` | l'objet du mail d'origine |

Un repère mal écrit (`[[CIVILITE]]`…) est refusé à l'enregistrement : il partirait tel quel chez votre
correspondant. L'objet d'un modèle ne remplit qu'un **nouveau** mail ; un texte déjà écrit n'est remplacé
qu'avec votre accord.

## Brouillon ou envoi

- **Créer le brouillon** : le mail est déposé dans le dossier Brouillons de votre boîte. Vous le retrouvez dans
  votre messagerie habituelle (téléphone, Outlook…) pour le relire et l'envoyer.
- **Envoyer maintenant** : le mail part aussitôt par le serveur de votre boîte. Une copie est rangée dans
  « Envoyés » quand le fournisseur ne le fait pas lui-même. Ce bouton n'apparaît que si la boîte a un serveur
  d'envoi.

Chaque envoi est noté dans le journal de Matothèque (qui, à qui, objet, noms des pièces jointes) — **jamais le
texte du mail**.

## Si l'envoi échoue

Le message dit pourquoi (« mot de passe refusé », « connexion refusée — vérifiez le port »…). La fenêtre reste
ouverte avec votre texte : corrigez dans *Mes boîtes* si besoin, puis cliquez de nouveau **Envoyer maintenant**.

## Un rendez-vous ou une tâche depuis un mail

Une invitation, une convocation, une facture à payer : dans le mail ouvert, **Rendez-vous** ou **Tâche**.

- L'IA **locale** lit le mail et remplit la fenêtre : titre, date, heures et lieu pour un rendez-vous ;
  titre, échéance et priorité pour une tâche. La note reprend le détail utile (quoi apporter, montant,
  référence) et finit par la ligne « Depuis le mail … » : on la retrouve sur le téléphone.
- **Relisez, corrigez**, puis **Enregistrer** : le rendez-vous part dans votre agenda Matothèque, la tâche
  dans votre liste par défaut — donc aussi sur le téléphone et dans Home Assistant. Rien n'est créé avant
  ce clic.
- Un bandeau orange vous prévient quand il faut regarder de plus près : pas de date trouvée, IA
  indisponible (la fenêtre s'ouvre quand même, avec l'objet du mail en titre), ou un mail qui se contredit
  (« mardi 6 janvier » alors que le 6 janvier est un mercredi).
- Le lien est gardé : dans la liste des mails, une petite icône montre ceux qui ont déjà servi ; dans
  l'Agenda et les Tâches, « Depuis le mail … » ramène au mail d'origine.

## Qui est cette personne ? Contacts, Nounou et mails reliés

Une fiche contact, un intervenant du module Nounou et un expéditeur de mail sont reliés **dès qu'ils
partagent un e-mail ou un numéro de téléphone** : rien à faire, le lien se recalcule à chaque ouverture
(corriger un numéro d'un côté suffit).

- Dans **Contacts**, la fiche montre, quand il y en a, l'**intervenant Nounou** correspondant (un clic ouvre
  sa fiche dans le dossier, avec ses entretiens) et les **derniers mails reçus** de cette personne.
- Sur la fiche d'un **intervenant Nounou**, **Dans vos contacts** ouvre sa fiche contact ; sinon **Ajouter
  aux contacts** prépare une fiche avec son nom, son téléphone et son e-mail. Rien n'est créé avant
  « Enregistrer », et la fiche part sur le serveur de contacts, donc sur votre téléphone.
- Dans un mail ouvert, l'expéditeur connu mène à sa fiche ; inconnu, **Créer le contact** la prépare.

Un numéro trop court (« 15 », « 3949 ») ne relie personne. Vos contacts restent les vôtres : les autres
personnes de la maison ne les voient pas.
