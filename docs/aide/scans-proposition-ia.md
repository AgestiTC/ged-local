# Comment l'IA propose où ranger un scan

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact (la page
> Scans retrouve l'aide par son titre). Texte rédigé le 25/11/2026 pour la v1.237.0.

Quand un papier arrive dans la **boîte à scans**, Matothèque le lit et vous propose **un nom de
fichier** et **un dossier**. Vous gardez la main : **rien n'est rangé sans votre clic**.

## Ce que vous voyez sur chaque scan

Une carte **« Proposition de l'IA locale »** indique :

- **Reconnu** : ce que l'IA a compris du papier — son type (facture, courrier, ordonnance…),
  qui l'envoie, sa date et son objet ;
- **Ranger dans** : le dossier proposé, et le profil auquel il appartient ;
- **Nom** : le nom de fichier proposé, par exemple `2026-11-12_EDF_facture-octobre.pdf` ;
- des **tags**, la **confiance** de l'IA (en %), et **pourquoi** elle propose cela.

Si l'IA a visé un dossier qui n'appartient pas à vos profils, la carte le signale : ce dossier
est écarté, et c'est le dossier du profil qui est proposé.

## Vos gestes

| Bouton | Ce qu'il fait |
|---|---|
| **Confirmer** | Range le scan exactement comme proposé. |
| **Modifier** | Ouvre la saisie déjà remplie (profil, dossier, nom) : corrigez, puis **Ranger**. |
| **Ignorer** | Masque la proposition : vous rangez à la main. |
| **Reproposer** | Demande à l'IA de relire le scan. |
| **Valider les propositions sûres (N)** | En haut de la page : range d'un coup tous les scans dont la confiance atteint le seuil. Une fenêtre liste chaque rangement avant de le faire. |

**Le seuil « sûre »** se règle dans *Paramètres › Scanners & profils* (80 % par défaut).

## D'où viennent les dossiers proposés

L'IA ne choisit **que parmi vos profils de scan** : le dossier de chaque profil, et ses
sous-dossiers existants. Elle ne peut pas inventer un emplacement.

- Un profil peut être **« à moi »** : il n'est proposé qu'à vous, et les autres ne le voient pas.
- Le dossier d'un profil peut contenir **`{utilisateur}`**, remplacé par votre compte du NAS :
  `smb://NAS-MATO/homes/{utilisateur}/Factures` range chez vous.
- **Aucun profil ne convient ?** L'IA suggère un profil ; **« Créer ce profil »** ouvre le
  formulaire déjà rempli dans les Paramètres. Rien n'est créé sans « Enregistrer ».

## Un scan arrivé tout seul

Un scan déposé par le bouton du scanner est **lu et nommé dès son arrivée**. Le dossier, lui,
est proposé au **premier utilisateur qui ouvre la page Scans** : le scan lui est alors attribué,
et l'IA propose un dossier parmi **ses** profils.

## L'IA apprend de vos corrections

Quand vous rangez **autrement** que proposé (autre profil, autre dossier ou autre nom), Matothèque
s'en souvient. Vos **5 dernières corrections** sont montrées à l'IA comme exemples pour les scans
semblables. Ce sont **vos** corrections seulement : celles des autres utilisateurs ne vous
concernent pas.

## Et GECO ?

La proposition automatique est **toujours faite par l'IA locale** : vos papiers ne quittent pas
la maison.

Un **administrateur** peut demander un **second avis à GECO** (bouton « IA GECO » activé, puis
« Demander l'avis de GECO » sur une carte). Matothèque demande d'abord une confirmation, car le
texte du scan part alors vers l'IA externe. Pour un papier **de santé ou confidentiel**, un
**second accord** est demandé, et il est inscrit au journal d'activité avant l'envoi. Les deux
avis s'affichent côte à côte ; s'ils concordent, la carte l'indique.

## Questions fréquentes

**L'IA ne propose rien sur un scan.** Elle attend peut-être son tour (message « L'IA locale lit
ce scan… »), ou le scan n'a pas de texte lisible. Cliquez **Reproposer**, ou rangez à la main.

**La confiance est basse.** Le papier est peu lisible ou ressemble à plusieurs profils. Vérifiez,
puis **Modifier** : votre correction aidera la prochaine fois.

**Le modèle d'IA utilisé ?** Celui de l'usage « plan de classement », réglable dans
*Paramètres › Services & modèles IA*. La consigne donnée à l'IA (`scan.rangement`) se modifie dans
*Paramètres › Prompts système*.

**Et pour écrire une page de ce wiki ?** Matothèque sait aussi en rédiger sur demande :
*Créer › Tuto wiki*. Décrivez la page voulue (avec des documents à l'appui si besoin), l'IA rédige
le texte — **IA locale**, ou **GECO** pour un administrateur dont le bouton « IA GECO » est activé —,
vous le relisez et le corrigez, puis **« Publier sur le wiki »** en choisissant le livre et le
chapitre. Rien n'est publié sans ce clic.
