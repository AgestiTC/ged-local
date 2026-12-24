# Plan — Mails : écrire dans la boîte (dossiers, suppression définitive, désabonnement, archivage dans la GED)

> **État :** plan écrit le 24/12/2026 sur demande de Thomas (« bonus : propose la suppression définitive des
> mails même sur le serveur ; propose le désabonnement de newsletter ; propose le classement des mails dans
> des dossiers, les mêmes que le serveur, permettre la création / modification des dossiers ; propose
> l'archivage de certains mails dans la GED, le fichier mail enregistré sur le NAS, dossier à définir »).
> **Étape 0 faite le 24/12/2026** : Thomas a accepté les sept recommandations (section « Tranché »).
> **Étape 2 FAITE le 24/12/2026 (v1.381.0)** : « Archiver dans la GED » sur un mail.
> **Étape 1 FAITE le 24/12/2026 (v1.382.0)** : dossiers du serveur en lecture, dossiers suivis (B5).
> **Étape 3 FAITE le 24/12/2026 (v1.383.0)** : déplacer un mail, gérer les dossiers.
> **Étape 4 FAITE le 24/12/2026 (v1.384.0)** : corbeille et suppression définitive, à la main.
> **Étape 5 FAITE le 24/12/2026 (v1.385.0)** : suites automatiques qui écrivent (archiver, classer, corbeille, purge).
> **Étape 6 FAITE le 24/12/2026 (v1.386.0)** : désabonnement proposé, lot confirmé, `mailto:` envoyé depuis la boîte.
> **Étape 7 FAITE le 24/12/2026 (v1.387.0)** : aide du wiki publiée (page 304), liens dans l'interface, banc complet (section 12 : archivage). **PLAN TERMINÉ côté code** ; reste à Thomas le contrôle sur le téléphone et l'essai réel (à blanc, puis actif).
> Format prêt pour `/ecc:plan-orchestrate`.

## Tranché (24/12/2026)

Thomas : « Oui, les sept recommandations ».

- **B1** : supprimer = **corbeille du serveur** ; définitif = vidage après 30 jours, ou geste exprès confirmé par texte.
- **B2** : automatique = **indésirables confirmés (7 j) + lettres d'info traitées (90 j)** seulement, à blanc d'abord ;
  jamais Factures / Banque / Santé / Administratif / Famille / Prioritaire, sauf archivés dans la GED.
- **B3** : classement automatique **seulement vers un dossier déjà utilisé par la personne** pour la catégorie.
- **B4** : désabonnement **proposé + lot confirmé**, jamais automatique (sortie Internet).
- **B5** : relever les **dossiers suivis** seulement.
- **B6** : la **boîte de Thomas d'abord**, réglage par boîte.
- **B7** : archiver **à côté des pièces jointes** quand il y en a, sinon `Mails/<Catégorie>/<AAAA>` sous une racine que
  Thomas nommera **plus tard, dans Paramètres › Communication** (d'ici là, « Archiver » demande le dossier à chaque fois
  et l'automatique reste « à décider »). Catégories ouvertes en automatique : Factures, Banque, Santé, Administratif.

## 1. La demande, et ce qu'elle change

Jusqu'ici Matothèque **lit** la boîte et n'y **écrit** que trois choses : le drapeau « lu », un brouillon quand
la personne le demande, un envoi quand elle clique. Tout le reste (tri, statut, indésirable, suites prévues) vit
dans Matothèque : la boîte du fournisseur n'a jamais bougé (règle T-1 du plan [mails-tri-pj](plan-mails-tri-pj.md)).

Thomas demande quatre choses, dont trois **écrivent sur le serveur** (visibles dans le téléphone et le client mail) :

1. **Classer** les mails dans des **dossiers**, les mêmes que ceux du serveur ; créer, renommer, supprimer un
   dossier depuis Matothèque.
2. **Supprimer** des mails, **définitivement**, serveur compris.
3. Se **désabonner** des lettres d'info (aujourd'hui possible à la main, expéditeur par expéditeur).
4. **Archiver** certains mails **dans la GED** : le mail lui-même (fichier `.eml`) écrit sur le NAS, dans un dossier à
   définir, puis indexé et cherchable comme tout document.

La règle T-1 devient donc : **la boîte ne bouge que sur un geste de la personne, ou par une suite prévue qu'elle a
ouverte, et chaque mouvement est écrit et annulable** — exactement le contrat du
[traitement automatique](plan-mails-traitement-automatique.md), étendu au serveur. L'archivage, lui, n'écrit pas
sur la boîte : il écrit sur le NAS, par le chemin déjà pris par les pièces jointes.

## 2. Ce qui existe (code au 24/12/2026, v1.380.0)

| Brique | Fichier | État |
|---|---|---|
| Connexion IMAP épinglée, anti-SSRF, OAuth Microsoft | `services/mail/connexion.py`, `epinglage.py`, `releve._connecter` | fait |
| Relève incrémentale (UID / UIDVALIDITY) de **INBOX et du dossier Spam** seulement ; `LIST` déjà lu pour trouver le dossier `\Junk` (RFC 6154) | `services/mail/releve.py` | fait ; les autres dossiers ne sont pas relevés |
| Écriture serveur existante : `STORE +FLAGS \Seen` par groupe (dossier, UIDVALIDITY) | `services/mail/lecture.py` (`_marquer_lus_sync`) | fait — c'est le patron pour MOVE / \Deleted |
| Dépôt de brouillon (APPEND), envoi SMTP | `services/mail/reponse.py` | fait |
| Original du mail relu à la demande (jamais stocké) | `services/mail/originaux.py` (`lire_original`) | fait — c'est la source du `.eml` à archiver |
| Lettres d'info reconnues sans IA ; lien `List-Unsubscribe` lu, jamais suivi | `services/mail/abonnements.py` | fait |
| « Mes abonnements » : un expéditeur par ligne, **Se désinscrire** confirmé (RFC 8058 un clic par le serveur, sinon lien ou mailto ouvert chez la personne) | `routers/mail.py` (`/mail/abonnements*`), `AbonnementsMails.tsx` | fait, **manuel** |
| Indésirables : listes blanche / noire par personne, verdict en base, jamais déplacé | `services/mail/indesirables.py`, `MailListeExpediteur` | fait |
| Pièce jointe rangée : antivirus → copie exacte détectée → écriture locale ou `smb://` → indexation GED | `services/mail/pieces.py` (`ranger`) | fait — même chaîne pour un `.eml` |
| Formats acceptés par la GED | `utils/file_utils.SUPPORTED_EXTENSIONS` = pdf, docx, pptx, ppsx, xlsx, zip | **`.eml` absent** ; Tika sait le lire (`message/rfc822`) |
| Suites prévues, modes éteint / à blanc / actif, catégories ouvertes, seuil, À décider, journal `mail_actions` annulable, résumé du matin | `services/mail/traitement.py`, `execution.py`, `resume.py` | fait (plan précédent) |
| Cache des mails : `mail_messages` (compte, dossier, uidvalidity, uid), unicité par les quatre | `models/mail.py` | fait ; le mail quitte le cache s'il disparaît du serveur |

Le plan est donc, là encore, un **chef d'orchestre** : il ajoute quatre **actions** au moteur des suites prévues
(`classer_dossier`, `supprimer`, `desinscrire`, `archiver_ged`) et une **lecture des dossiers** du serveur.

## 3. Règles qui ne bougent pas

- **Rien ne sort seul** : le désabonnement reste une sortie Internet **confirmée** (T-2, convention « 100 % local »).
- **IA locale seulement** pour le contenu ; ce plan n'a besoin d'aucune IA (règles et en-têtes suffisent).
- **Mails personnels** : une boîte n'est touchée que par son propriétaire (`proprietaire.py`) ; un mail archivé dans la
  GED garde son propriétaire (droits du dossier NAS choisi, comme une pièce jointe).
- **État en base** ; toute écriture serveur passe par le **worker durable**, un groupe (dossier, UIDVALIDITY) à la fois.
- **Annulable tant que c'est possible** : un déplacement se défait (retour) ; une mise à la corbeille se défait
  (retour) ; un archivage se défait comme une pièce rangée (fichier en quarantaine, fiche retirée). **Seul le vidage
  de la corbeille est irréversible**, et il se confirme à part.
- **Une pièce jointe non rangée bloque toute suppression automatique** du mail qui la porte ; un mail archivé dans la
  GED, lui, peut être supprimé de la boîte : il est gardé ailleurs.
- **Pas de nom inventé** : Matothèque ne crée ni dossier sur le serveur ni dossier sur le NAS sans que la personne
  l'ait nommé ou choisi.

## 4. La méthode

### 4.1 Dossiers (classement)

- **Lire** la liste des dossiers du serveur (`LIST "" "*"`, attributs RFC 6154 : `\Trash`, `\Junk`, `\Archive`,
  `\Sent`, `\Drafts`, délimiteur) et la garder en base : table `mail_dossiers` (compte, nom serveur, chemin lisible,
  parent, délimiteur, usage spécial, suivi oui/non, compteurs). Rafraîchie à chaque relève.
- **Montrer** l'arbre dans *Mes mails* (volet gauche « Dossiers », même ordre que le client mail), filtre par dossier.
- **Relever** les dossiers **suivis** : la réception et le Spam comme aujourd'hui, **plus** les dossiers que la personne
  coche ou vers lesquels Matothèque classe (sinon un mail classé disparaîtrait de Matothèque). Même mécanique
  incrémentale, un suivi (UIDVALIDITY, dernier UID) par dossier.
- **Déplacer** un mail : `UID MOVE` (RFC 6851) quand le serveur l'annonce, sinon `COPY` + `\Deleted` + `EXPUNGE` ;
  le cache suit grâce à `COPYUID` (nouveau dossier, nouvel UID). Annuler = déplacer en sens inverse.
- **Gérer** les dossiers : créer (`CREATE`, sous-dossier avec le délimiteur du serveur), renommer (`RENAME`, le cache
  suit), supprimer **un dossier vide seulement** (`DELETE`). Les dossiers à usage spécial ne se renomment ni ne se
  suppriment. Chaque geste est confirmé et journalisé.
- **Règles catégorie → dossier**, par boîte (ex. *Factures* → `Factures/2026`, *Lettres d'info* → `Lettres`), posées
  par la personne dans Paramètres › Communication. Suite prévue **`classer_dossier`** dans le traitement automatique :
  à blanc d'abord, puis actif par catégorie ; comme pour les pièces jointes (A2), Matothèque ne classe seule que vers un
  dossier **où la personne a déjà classé elle-même un mail de cette catégorie**.
- Particularités : Gmail (dossiers = libellés, `[Gmail]/…`), Microsoft (`Deleted Items`, `Junk Email`) — réglées par
  les attributs RFC 6154, pas par des noms en dur ; un UIDVALIDITY qui change = relève complète du dossier.

### 4.2 Suppression définitive

Deux temps, comme tout client mail :

1. **Supprimer** = déplacer vers le dossier **`\Trash` du serveur** (la corbeille du téléphone). Annulable (retour).
2. **Supprimer définitivement** = `\Deleted` + `EXPUNGE`. **Irréversible.** Deux chemins : *Vider la corbeille* (tout
   ou « plus vieux que N jours »), ou *Supprimer définitivement* sur une sélection, chaque fois avec une confirmation
   **par texte** (« SUPPRIMER ») dès qu'il y a plus d'un mail.

Automatique, derrière le traitement automatique (à blanc puis actif, interrupteurs à part) :

- **indésirables confirmés** (liste noire de la personne, Spam du fournisseur) → corbeille après **7 jours** ;
- **lettres d'info** marquées traitées, non épinglées, plus vieilles que **90 jours** → corbeille ;
- **vidage de la corbeille** des mails de plus de **30 jours** (le fournisseur le fait souvent déjà : Matothèque ne
  fait que l'expliciter) ;
- **jamais** en automatique : Factures, Banque, Santé, Administratif, Famille, Prioritaire, Rendez-vous ; ni un mail
  avec une pièce jointe non rangée ; ni un mail au statut posé à la main (il est à la personne) — **sauf** s'il a été
  archivé dans la GED (4.4) : « archivé puis mis à la corbeille » est la suite naturelle d'une facture traitée.

Le cache garde une **trace** de chaque mail supprimé (`mail_actions` : dossier, UID, `Message-ID`, objet, date, qui a
décidé) ; la ligne du cache est purgée après 30 jours. Le résumé du matin dit « N mis à la corbeille ».

### 4.3 Désabonnement

Ce qui existe reste (un expéditeur, un clic, une confirmation). On ajoute :

- **Proposer** : règle « lettre d'info **jamais ouverte** » — au moins **5 mails** d'un même expéditeur sur **60 jours**,
  aucun ouvert (ni dans Matothèque, ni sur le serveur : drapeau `\Seen` relu) → ligne « À décider : se désinscrire de
  X (12 lettres, aucune ouverte) ». **Jamais automatique** : c'est une sortie Internet.
- **En lot, une confirmation** : dans *Mes abonnements*, « 12 lettres jamais lues → Se désinscrire de toutes » ; une
  seule confirmation pour le lot ; chaque ligne garde son résultat (un clic fait / page à finir / mail à envoyer).
- **`mailto:`** : Matothèque peut **envoyer** le mail de désinscription depuis la boîte de la personne (le SMTP
  existe), après la même confirmation — plus de va-et-vient vers le client mail.
- **Après** : proposer la mise à la corbeille des mails de cet expéditeur ; retenir « désabonné le … » ; si des mails
  reviennent après 15 jours, proposer la **liste noire** (indésirable).

### 4.4 Archivage d'un mail dans la GED

- **Quoi** : le mail **entier** au format `.eml` (`message/rfc822`, l'original relu par `lire_original`, pièces jointes
  comprises), nommé `AAAA-MM-JJ_<expéditeur>_<objet>.eml` (nom nettoyé comme une pièce jointe, collision `_(n)`).
- **Où** : un **dossier du NAS à définir par Thomas** (B7), par défaut le dossier proposé pour les pièces jointes du mail
  quand il y en a un (la facture et son mail se retrouvent côte à côte), sinon un dossier `Mails/<Catégorie>/<AAAA>`
  **sous une racine qu'il choisit**. Jamais un dossier inventé : la racine se règle dans Paramètres › Communication.
- **Comment** : la **même chaîne que `pieces.ranger`** — antivirus, copie exacte détectée par empreinte, écriture
  locale ou `smb://`, indexation GED. Ajouter `.eml` aux formats de la GED (`SUPPORTED_EXTENSIONS`) : Tika extrait
  l'en-tête, le corps et le texte des pièces ; le document GED reçoit `source = mail`, l'expéditeur, la date et
  l'objet en métadonnées, et un **lien vers le mail** dans *Mes mails* tant qu'il y est (`MailLien`, quoi `document`).
- **Quand** : à la main (« Archiver dans la GED » sur un mail ou une sélection) ; et en suite prévue **`archiver_ged`**
  du traitement automatique pour les catégories que Thomas ouvre (recommandation : Factures, Banque, Santé,
  Administratif — les mails qu'on veut retrouver dans cinq ans), à blanc d'abord ; seulement vers un dossier déjà
  utilisé par la personne (même esprit qu'A2 et B3).
- **Annuler** : comme une pièce rangée — fichier en quarantaine `DOUBLON-MATOTEQUE`, fiche retirée, lien retiré.
- **Après** : un mail archivé peut être classé (4.1) ou mis à la corbeille (4.2) sans perdre d'information ; la
  recherche GED (plein texte + sémantique) couvre les mails archivés ; une **copie exacte** (même mail relevé deux fois,
  ou déjà archivé depuis une autre boîte) n'est pas réécrite.

## 5. Décisions à trancher AVANT de coder (étape 0)

| # | Question | Options | Recommandation |
|---|---|---|---|
| B1 | Que veut dire « supprimer » | corbeille du serveur, définitif après délai · définitif tout de suite | **Corbeille du serveur d'abord** (annulable, visible sur le téléphone) ; définitif = vidage après 30 jours, ou geste exprès confirmé par texte. |
| B2 | Suppression automatique : quoi | rien · indésirables confirmés · indésirables + lettres d'info anciennes · toute catégorie « traitée » | **Indésirables confirmés (7 j) + lettres d'info traitées (90 j)**, à blanc d'abord ; jamais Factures/Banque/Santé/Administratif/Famille/Prioritaire, sauf archivés dans la GED. |
| B3 | Classement automatique | jamais · règle catégorie → dossier dès qu'elle est posée · seulement vers un dossier où la personne a déjà classé cette catégorie | **Dossier déjà utilisé par la personne pour cette catégorie** (même esprit qu'A2) ; tout cas nouveau à décider. |
| B4 | Désabonnement | manuel seulement (existant) · proposé, un clic confirmé par lot · automatique | **Proposé + lot confirmé** ; critère « jamais ouvert : 5 mails / 60 jours » ; jamais sans confirmation. |
| B5 | Quels dossiers relever | réception + Spam (aujourd'hui) · tous · suivis (cochés + dossiers de classement) | **Suivis** : la relève reste légère, et un mail classé ne disparaît pas de Matothèque. |
| B6 | Quelles boîtes | toutes · celle de Thomas d'abord | **Celle de Thomas d'abord**, réglage par boîte (comme A4). |
| B7 | Où archiver les mails sur le NAS | à côté des pièces jointes du mail, sinon `Mails/<Catégorie>/<AAAA>` sous une racine choisie · toujours un dossier `Mails/…` · toujours le dossier de la catégorie | **À côté des pièces jointes quand il y en a, sinon `Mails/<Catégorie>/<AAAA>` sous une racine choisie par Thomas** (le dossier et la racine restent à nommer par lui : rien d'inventé). Catégories ouvertes en automatique : Factures, Banque, Santé, Administratif. |

## 6. Étapes

### Étape 0 — Cadrage
Thomas tranche B1 à B7, et nomme la racine d'archivage sur le NAS. Mettre ce plan à jour (section « Tranché »).
- **Acceptation** : les sept réponses sont écrites ici, datées.

### Étape 1 — Les dossiers, en lecture — **FAITE (v1.382.0, 24/12/2026)**
- `mail_dossiers` (migration à chaud) ; `LIST` à chaque relève avec attributs RFC 6154 ; arbre dans *Mes mails*
  (volet gauche), filtre par dossier ; case « suivre ce dossier » ; relève incrémentale des dossiers suivis (B5).
- **Acceptation** : serveur IMAP simulé (GreenMail du banc e2e) avec 5 dossiers dont `\Trash` et un sous-dossier ;
  l'arbre est juste ; cocher un dossier relève ses mails ; le Spam et la réception restent comme avant.
- **Dépend de** : étape 0.
- **Livré** : `services/mail/dossiers.py` (analyse de `LIST`, UTF-7 modifié, synchronisation de l'arbre, suivi),
  table `mail_dossiers`, relève des dossiers suivis dans `releve.py` (un suivi UIDVALIDITY / dernier UID par
  dossier, cache sous le nom serveur), routes `GET /mail/dossiers`, `PATCH /mail/dossiers/{did}`, filtre
  `GET /mail/messages?dossier=`, volet `DossiersMails` dans *Mes mails* ; banc e2e étendu (dossiers, sous-dossier,
  dépôt direct, coche, relève, retrait). **Écarts** : la vue principale et les lots IA restent bornés à la réception
  et au Spam (un dossier suivi se lit par l'arbre) ; la corbeille n'est reconnue que par l'attribut `\Trash` du
  serveur (GreenMail n'en annonce pas : le banc le constate sans l'exiger) ; décocher retire les mails du cache
  (statuts posés sur ces mails compris).

### Étape 2 — Archiver un mail dans la GED, à la main — **FAITE (v1.381.0, 24/12/2026)**
- `.eml` dans `SUPPORTED_EXTENSIONS` ; `services/mail/archive.py` : `archiver(db, mail, compte, dossier)` sur la chaîne de
  `pieces.ranger` (antivirus, empreinte, écriture, indexation), métadonnées `source = mail`, `MailLien` quoi
  `document` ; racine d'archivage dans Paramètres › Communication (B7) ; bouton « Archiver dans la GED » (mail et
  sélection) avec choix du dossier (par défaut : celui des pièces jointes) ; fiche GED qui renvoie au mail ;
  « Annuler » = quarantaine + fiche retirée, comme une pièce.
- **Acceptation** : un mail avec pièce jointe archivé donne un `.eml` à côté de la pièce, indexé, trouvé par une
  recherche sur un mot du corps ; archivé deux fois = un seul fichier ; annulé = fichier en quarantaine, fiche retirée.
- **Dépend de** : étape 0 (B7). Indépendante de l'étape 1 : peut se livrer en premier.
- **Livré** : `services/mail/archive.py` (job `mail_archiver`, chaîne de `pieces.ranger`), table `mail_archives` (l'état
  vit là, pas dans `MailLien`), routes `GET …/archivage`, `POST …/archiver`, `POST /mail/archives/{aid}/annuler`,
  réglage `mail_archive_racine`, fenêtre `ArchiverMail`, état `ArchiveDuMail` sous le mail, fiche GED « Mail archivé ·
  voir le mail », `.eml` indexé partout. **Écart** : le bouton porte sur un mail ; la sélection viendra avec les gestes
  en lot de l'étape 3.

### Étape 3 — Déplacer à la main, gérer les dossiers — **FAITE (v1.383.0, 24/12/2026)**
- `services/mail/dossiers.py` : `deplacer` (MOVE ou COPY+DELETE+EXPUNGE, `COPYUID`, cache suivi), `creer`, `renommer`,
  `supprimer` (vide seulement) ; routes `/mail/dossiers*` et `POST /mail/messages/deplacer` ; « Déplacer vers… » sur un
  mail et une sélection ; menu du dossier (créer un sous-dossier, renommer, supprimer) ; journal `mail_actions`
  (action `classer_dossier`, mode `manuel`), **Annuler** = retour.
- **Acceptation** : déplacer puis annuler remet le mail au même endroit avec le même `Message-ID` ; un dossier non
  vide refuse la suppression ; un dossier à usage spécial refuse le renommage ; UIDVALIDITY changé = relève complète.
- **Dépend de** : étape 1.
- **Livré** : le déplacement vit dans **`services/mail/deplacement.py`** (un fichier = une responsabilité ; `dossiers.py`
  garde l'arbre et la gestion des dossiers) : `UID MOVE` si la capacité est annoncée, sinon `UID COPY` + `\Deleted` +
  `UID EXPUNGE` (ou `EXPUNGE`) ; `COPYUID` lu pour que la ligne du cache suive (nouveau dossier, nouvel UID) ; un groupe
  (dossier, UIDVALIDITY) à la fois, UIDVALIDITY changé = refus (relever d'abord) ; le dossier cible devient suivi (B5) ;
  `defaire` par `execution.annuler` (même route et même bouton « Annuler » que les autres suites) ; sans `COPYUID`, la
  ligne est mise hors de toute vue et purgée à la relève. Dossiers : `creer` / `renommer` / `supprimer` (DELETE vérifie
  aussi que le dossier est vide sur le serveur), `encoder_utf7`, `valider_libelle`. Routes `POST /mail/messages/deplacer`,
  `POST /mail/dossiers`, `PATCH /mail/dossiers/{did}` (`libelle`), `DELETE /mail/dossiers/{did}`. UI : fenêtre
  `DeplacerMail` (volet de lecture + sélection par cases dans la liste), menu « ⋯ » et « Nouveau dossier » dans
  `DossiersMails`, suite « classer dans un dossier → dossier « … » ». Banc e2e : déplacer, annuler (même `Message-ID`),
  relève sans doublon, créer / renommer (UTF-7) / supprimer. **Au passage** : `lecture.dossier_imap` renvoyait le Spam
  pour tout dossier suivi (lecture impossible), corrigé ; la relève ignore un UID déjà en cache (sinon le mail déplacé
  était doublé). **Écarts** : « Déplacer vers… » ne mélange pas deux boîtes (une sélection multi-boîtes est refusée,
  boîte par boîte) ; le journal montre le nom serveur du dossier cible ; la suppression d'un dossier non vide n'est pas
  proposée en cascade (déplacer ses mails d'abord).

### Étape 4 — Corbeille et suppression définitive, à la main — **FAITE (v1.384.0, 24/12/2026)**
- « Supprimer » = déplacer vers `\Trash` (`dossiers.deplacer`) ; vue « Corbeille » ; « Restaurer » ; « Vider la corbeille »
  (tout / plus vieux que N jours) et « Supprimer définitivement » sur sélection : `\Deleted` + `EXPUNGE`, confirmation par
  texte dès 2 mails ; trace gardée 30 jours ; refus si une pièce jointe n'est pas rangée **et** que le mail n'est pas
  archivé (le dire, proposer *Ranger* ou *Archiver*).
- **Acceptation** : un mail supprimé est dans la corbeille du serveur simulé et restaurable ; vidé, il n'existe plus
  sur le serveur et sa trace dit quand et par qui ; un mail avec PJ non rangée et non archivé n'est pas supprimé en lot.
- **Dépend de** : étapes 2 et 3.
- **Livré** : `services/mail/corbeille.py` — « Supprimer » = `deplacement.deplacer` vers le dossier `\Trash` (ou reconnu
  par son nom : `dossiers.corbeille_par_nom`, GreenMail n'annonçant pas d'usage spécial), journal `mail_actions` action
  `supprimer` (mode manuel), « Restaurer » = `execution.annuler` (retour d'origine) sinon vers la réception (mail mis là
  par le téléphone) ; « Supprimer définitivement » = `\Deleted` + `UID EXPUNGE` (UIDPLUS, sinon `EXPUNGE`), **confiné à
  la corbeille**, texte « SUPPRIMER » dès deux mails (toujours pour vider), refus si une pièce jointe est `a_proposer` /
  `a_ranger` / `en_cours` sans `mail_archives` en état `archive` ; « Vider » = `UID SEARCH ALL` / `BEFORE` sur le serveur
  moins les mails gardés ; trace = ligne `mail_actions` `supprimer_definitivement` sans mail (dossier, UID, `Message-ID`,
  objet, date, qui), jamais annulable, purgée à la relève après 30 jours. Routes `POST /mail/messages/supprimer`,
  `/restaurer`, `/supprimer-definitivement`, `POST /mail/dossiers/{did}/vider`, `GET /mail/corbeille/traces`. UI :
  `CorbeilleMails.tsx` (« Supprimer » dans le volet et le bandeau de sélection ; dans la vue Corbeille : « Restaurer »,
  « Supprimer définitivement », « Vider la corbeille… » avec tout / plus de N jours, texte, trace des 30 jours) ; suite
  « mettre à la corbeille → dossier « … » » avec « Restaurer » à la place d'« Annuler ». Banc e2e : corbeille par nom,
  supprimer / restaurer, refus hors corbeille, 400 sans texte, 409 pièce non rangée, définitif d'un mail, vidage qui
  garde le devis, trace. **Écarts** : le définitif ne se fait **que** depuis la corbeille (pas de « Maj+Suppr ») ; la
  trace n'a pas d'écran à part, elle est dans la fenêtre « Vider » ; un mail de la corbeille inconnu du cache (corbeille
  jamais suivie) n'est pas protégé par le garde-fou des pièces jointes : Matothèque ne l'a jamais vu ; la purge automatique
  à 30 jours de la corbeille est l'étape 5.

### Étape 5 — Suites prévues `archiver_ged`, `classer_dossier`, `supprimer` (traitement automatique) — **FAITE (v1.385.0, 24/12/2026)**
- Règles catégorie → dossier serveur et catégorie → archivage par boîte (Paramètres › Communication) ;
  `traitement.suite_prevue` ajoute `archiver_ged` (B7), `classer_dossier` (B3) et `supprimer` (B2 : indésirables 7 j,
  lettres d'info traitées 90 j, archivés) ; ordre dans un même mail : archiver → classer ou corbeille ; exécution par le
  worker (groupes dossier × UIDVALIDITY) ; purge de la corbeille à 30 j ; interrupteurs à part (`mail_auto_ecrire_boite`,
  `mail_auto_archiver`) ; résumé du matin complété (« N archivés, N classés, N mis à la corbeille »).
- **Acceptation** : à blanc rien ne bouge ni sur le serveur simulé ni sur le NAS simulé ; en actif, la facture de
  l'expéditeur validé est archivée puis classée, la lettre d'info de 100 jours part en corbeille, la facture de 100 jours
  non archivée reste ; une catégorie sans dossier déjà utilisé va « à décider » ; Annuler ramène le mail et met le `.eml`
  en quarantaine.
- **Dépend de** : étape 4.
- **Livré** : `services/mail/suites_boite.py` — réglages `mail_auto_ecrire_boite`, `mail_auto_archiver`,
  `mail_auto_classer_categories`, `mail_auto_archiver_categories`, `mail_auto_corbeille_jours` (défauts éteints ;
  validés par `routers/system._valider_mail_auto`) ; `ecrire` ajoute aux suites du lot `archiver_ged` (B7 :
  `dossier_archive` = parent de la PJ rangée la plus récente, sinon `<racine>/Mails/<Catégorie>/<AAAA>` **si déjà
  utilisé à la main**, sinon à décider), `classer_dossier` (B3 : `dossiers_appris` = dernier `classer_dossier` manuel
  fait par catégorie, dossier existant et sélectionnable, hors réception / spam / corbeille ; depuis la réception
  seulement) et `supprimer` (B2 : `motif_suppression`, depuis INBOX / Spam, statut non posé ; indésirables confirmés
  `utilisateur` / `regle` > 7 j cherchés hors du lot, lettres d'info traitées > 90 j, archivés traités > 90 j ; pièce
  non rangée → à décider) ; le mode d'une suite d'écriture = `mode_de(action, mode_effectif, rb)` (interrupteur éteint
  → à blanc ; interrupteurs éteints → aucune ligne) ; `executer_lot` : archivage mis en file (`mail_archiver` avec
  `action_id` → `execution.noter_resultat`), classement / corbeille d'un mail en cours d'archivage reportés, groupes
  (action, dossier) via `deplacement.deplacer(mode="actif", raison=None)` qui réutilise la ligne `prevue` ; `forcer`
  (« Faire quand même » : `force=True` pour la racine, corbeille retrouvée) ; `defaire_archive` (Annuler → `archive.annuler`
  = quarantaine) ; `purger_corbeille` (mode actif + interrupteur + boîte ouverte + jours > 0 + quelque chose d'assez
  vieux dans le cache → `corbeille.vider` mode actif, raison « purge automatique »). `traitement.calculer` enchaîne
  écrire → exécuter → purger → résumé (`resume.composer` : ligne « Et sur la boîte … »). UI : section « Écrire dans la
  boîte et dans la GED » de `MailsTraitementAuto.tsx` ; `SuitePrevue` explique Faire / Annuler des trois suites. Banc
  e2e section 10 : dossier appris à la main, facture classée seule, pub indésirable de cent jours mise à la corbeille
  seule, Annuler ramène le mail. **Écarts** : les règles catégorie → dossier ne se saisissent pas dans Paramètres, elles
  s'**apprennent** du geste de la personne (B3 au pied de la lettre) ; la purge n'interroge le serveur que si le cache a
  des mails assez vieux (une corbeille jamais suivie n'est pas purgée) ; le résumé compte les gestes faits en mode actif
  dans la fenêtre du résumé, pas ceux faits à la main.

### Étape 6 — Désabonnement proposé — **FAITE (v1.386.0, 24/12/2026)**
- Règle « jamais ouvert » (5 / 60 j, `\Seen` relu) → suite `desinscrire` **toujours à décider** ; lot dans *Mes
  abonnements* avec une confirmation ; `mailto:` envoyé depuis la boîte (SMTP existant) ; « désabonné le … » ; retour
  après 15 jours → proposer la liste noire ; proposition de mise à la corbeille des mails de l'expéditeur.
- **Acceptation** : aucune requête ne part sans `confirme: true` (test) ; le lot rend un résultat par ligne ; un
  expéditeur ouvert une fois n'est pas proposé.
- **Dépend de** : étape 1 (drapeaux `\Seen` relus) ; étape 4 pour la proposition de corbeille.
- **Livré** : `services/mail/desabonnement.py` (règle pure `grouper`/`proposable`, `proposer` appelé par
  `traitement.calculer` dès que le mode n'est pas éteint, `proposer_liste_noire`, `desinscrire_un` : un clic → mailto
  envoyé → lien rendu, `_retenir`, `liste_noire`/`defaire_liste_noire`) ; modèle `MailDesabonnement`
  (`mail_desabonnements`, unique boîte × expéditeur) ; `execution.forcer` refuse `desinscrire` avant toute mutation,
  `_dispatcher` fait `marquer_indesirable`, `annuler` refuse une désinscription faite ; routes `POST
  /mail/abonnements/desinscrire-lot` et `desinscrire` déléguées au service, `GET /mail/abonnements` + `a_decider`,
  `desabonne_le`, `desabonne_mode` ; frontend `AbonnementsMails` (cases, lot, badges, corbeille proposée),
  `SuitePrevue` (« Voir Mes abonnements » à la place de « Faire quand même ») ; 8 tests backend, 3 tests vitest ;
  banc e2e section 11 (5 lettres jamais ouvertes → suite à décider, Faire refusé 409, lot sans accord 400, lot
  confirmé → Bob reçoit « unsubscribe-e2e » depuis la boîte e2e, « désabonné le », pas reproposé). **Écarts** : les
  seuils (5 / 60 / 15 jours) sont des constantes du module, pas des réglages ; la mise à la corbeille des lettres est
  proposée par l'interface juste après le lot (bouton), pas écrite comme suite ; la liste noire n'est proposée qu'aux
  mails relevés après la désinscription (pas de relecture du stock).

### Étape 7 — Recette, aide, livraison — **FAITE (v1.387.0, 24/12/2026)**
- Banc de bout en bout sur GreenMail + NAS simulé (archivage, dossiers, déplacement, corbeille, vidage, lot de
  désinscription simulé) ; contrôle sur le téléphone de Thomas (le dossier créé et le mail déplacé apparaissent, la
  corbeille se vide) ; aide du wiki (nouvelle page ou chapitre de « Comment Matothèque traite vos mails toute
  seule ») ; ROADMAP.
- **Livré** : page d'aide `docs/aide/mails-ecrire-boite.md`, titre exact « Comment Matothèque range, archive et
  nettoie votre boîte mail », **publiée dans BookStack** (livre 154 › chapitre 163 Utilisation) depuis le conteneur
  backend de prod ; la page 303 (traitement automatique) se termine par un renvoi vers elle ; lien « Comment ça
  marche ? » dans le volet Dossiers et dans Mes abonnements (`PAGE_AIDE_ECRIRE_BOITE`, `utils/mails.ts`) ; banc
  `scripts/e2e-modules/parcours_mails.py` section 12 (archivage `.eml` par un profil, fiche GED, 409 au second
  archivage, annulation = quarantaine) — les sections 7 à 12 couvrent les étapes 1 à 6. **Écarts** : le contrôle sur
  le téléphone et l'essai réel restent à Thomas (listés dans le CHANGELOG) ; le banc n'exerce pas la purge
  automatique de la corbeille (couverte par `test_mail_suites_boite.py`, le cache du banc n'ayant pas de mail de
  corbeille assez vieux).

## 7. Ordre et effort

0 → 2 (archivage, indépendant) → 1 → 3 → 4 → 5 → 6 → 7. Les étapes 1 à 4 sont **manuelles** et déjà utiles seules
(un vrai client mail dans Matothèque, les mails importants gardés dans la GED) ; l'automatique (5) ne vient qu'après,
à blanc d'abord ; le désabonnement (6) peut se faire en parallèle de 5. Ordre de grandeur : étape 2 ≈ M5 du plan
tri-pj ; étapes 1, 3, 4 ≈ M1 à M3 ; étape 5 ≈ étapes 2 et 3 du plan précédent ; étape 6 courte.

## 8. Risques

- **Irréversible** : seul `EXPUNGE` l'est ; il est confiné à la corbeille et aux gestes confirmés par texte.
- **Cache désynchronisé** (mail déplacé par le téléphone, UIDVALIDITY changé) : relève complète du dossier, et
  `Message-ID` comme repère de secours pour retrouver un mail déplacé.
- **Serveurs sans `MOVE`** : repli `COPY` + `\Deleted` + `EXPUNGE`, testé sur le banc.
- **Gmail** : libellés ≠ dossiers (un mail dans deux libellés, la « suppression » retire un libellé) : cas documenté,
  attributs RFC 6154 pour la corbeille réelle.
- **Pièce jointe perdue** : refus de supprimer tant qu'elle n'est pas rangée dans la GED ou le mail archivé.
- **`.eml` et la GED** : Tika lit `message/rfc822`, mais le texte des pièces jointes dans le `.eml` double celui des
  pièces rangées à part → la recherche peut rendre deux fois le même contenu ; la copie exacte par empreinte ne
  l'évite pas (fichiers différents). À mesurer à l'étape 2 ; au besoin, indexer le `.eml` sans le texte de ses pièces.
- **Charge** : relever plus de dossiers allonge la relève ; suivis seulement (B5), incrémental, un groupe à la fois.
- **Désabonnement = sortie Internet** : la règle de confirmation ne se négocie pas (convention 100 % local).
- **Dossier NAS inventé** : la racine d'archivage est nommée par Thomas (B7) ; sans racine réglée, « Archiver » demande
  le dossier à chaque fois et l'automatique reste « à décider ».
