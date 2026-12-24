# Plan — Mails : traitement automatique (« une suite prévue par catégorie »)

> **État :** plan écrit le 23/12/2026 sur demande de Thomas (« BONUS plan mail : propose une méthode de
> traitement automatique »). Étape 0 faite le 23/12/2026 (décisions tranchées, ci-dessous) ; **étape 1 livrée en
> v1.375.0**, **étape 2 livrée en v1.376.0**, **étape 3 livrée en v1.377.0** (23/12/2026), **étape 4 livrée en
> v1.378.0**, **étape 5 livrée en v1.379.0** et **étape 6 livrée en v1.380.0** (24/12/2026) : **plan terminé**
> côté code. Reste à Thomas l'essai réel, catégorie par catégorie (§ étape 6, « Reste à faire »).
> Format prêt pour `/ecc:plan-orchestrate`.

## Tranché (23/12/2026)

Thomas : « recommandations acceptées ».

- **A1** : mode **à blanc d'abord**, puis ouverture catégorie par catégorie (interrupteurs dans Paramètres).
- **A2** : une pièce jointe n'est rangée sans validation que si le **même expéditeur a déjà été validé vers ce
  dossier** ; tout cas nouveau reste « à décider ».
- **A3** : le brouillon de réponse reste **dans Matothèque** ; rien n'est écrit sur la boîte du fournisseur.
- **A4** : la **boîte de Thomas d'abord**, réglage par boîte.

## 1. La demande

Aujourd'hui Matothèque **prépare** chaque mail mais ne le **traite** pas : tout attend le passage de Thomas,
mail par mail. Il veut une méthode qui traite seule ce qui peut l'être, et ne lui laisse que les exceptions.

## 2. Ce qui existe (code au 23/12/2026, v1.373.0)

| Brique | Fichier | Automatique aujourd'hui ? |
|---|---|---|
| Relève des boîtes | `services/mail/releve.py` | oui |
| Indésirables (règles, puis IA sur les douteux) | `services/mail/indesirables.py` | oui |
| Abonnements / lettres d'info | `services/mail/abonnements.py` | oui |
| Tri : catégorie (liste fermée D-10) + statut proposé | `services/mail/tri.py` (job `mail_tri`) | oui, mais ce n'est qu'une étiquette |
| Pièces jointes : proposition de rangement | `services/mail/pieces.py` (`proposer`, `est_sure`, `ranger`) | proposition oui, rangement sur validation |
| Rendez-vous / tâche lus dans un mail | `services/mail/depuis_mail.py` (`proposer`) | non : au clic, mail par mail |
| Brouillon de réponse par l'IA | `services/mail/reponse.py` (`rediger`, `deposer_brouillon`) | non : au clic |
| Cloche et résumé par mail | notifications, alertes | oui pour d'autres sujets |

Le traitement automatique est donc surtout un **chef d'orchestre** : il enchaîne des briques déjà testées.

## 3. Règles qui ne bougent pas

- **IA locale seulement** pour le contenu des mails, jamais GECO (D-8 du plan [mails-tri-pj](plan-mails-tri-pj.md)).
- **Rien ne sort seul** : aucun mail envoyé, aucun désabonnement, aucune requête Internet sans confirmation.
- **Rien ne s'efface ni ne se déplace sur la boîte** du fournisseur.
- **État en base, jamais en mémoire** (2 processus d'API + worker) ; tout passe par le worker durable, dans la
  plage horaire des lots.
- **Pas de nom de modèle en dur** : usage déclaré, confié à l'AIGUILLEUR quand il l'est.
- **Une correction de la personne fige le résultat** et sert d'exemple (mécanique de `mail_tri_exemples`).
- Mails **personnels** : chaque boîte n'est traitée que pour son propriétaire (`services/mail/proprietaire.py`).

## 4. La méthode

Chaque mail trié reçoit une **suite prévue** d'après sa catégorie et son statut proposé :

| Catégorie | Suite automatique | Reste à la personne |
|---|---|---|
| Factures, Banque, Santé, Administratif | pièce jointe rangée si la proposition est sûre (A2) ; tâche créée avec l'échéance lue | payer, contrôler les douteux |
| Rendez-vous | rendez-vous préparé, marqué « proposé » | accepter ou refuser |
| Commandes | marqué « traité » ; tâche de suivi si une date de livraison est lue (sinon rien, sans alerte) | rien, sauf litige |
| À répondre (Famille, Prioritaire) | brouillon de réponse préparé (A3) | relire, envoyer |
| Information, Lettres d'info, Supervision | marqué « traité » | rien |

Trois garde-fous :

1. **Seuil de confiance** : en dessous, pas de traitement ; le mail va dans la file **« À décider »** avec la raison.
2. **Journal et annulation** : chaque action automatique est écrite (`mail_actions` : mail, action, raison,
   objet créé, date, annulée ou non) et s'annule d'un clic. Une annulation devient un exemple.
3. **Interrupteur par catégorie** (A1) et par boîte (A4), tout éteint par défaut.

Chaque matin, **un seul** résumé dans la cloche : « 42 reçus, 35 traités seuls, 7 à décider ».

## 5. Décisions à trancher AVANT de coder (étape 0)

| # | Question | Options | Recommandation |
|---|---|---|---|
| A1 | Niveau d'autonomie au départ | tout automatique · à blanc d'abord · catégorie par catégorie | **À blanc d'abord**, puis ouverture catégorie par catégorie (interrupteurs dans Paramètres › Communication). |
| A2 | Ranger une pièce jointe sans validation | jamais · toujours si « sûre » · seulement si le même expéditeur a déjà été validé vers ce dossier | **Même expéditeur déjà validé** : respecte « c'est Thomas qui range » pour tout cas nouveau. |
| A3 | Où va le brouillon de réponse | dans Matothèque seulement · déposé dans la boîte du fournisseur | **Matothèque seulement** au début (rien n'est écrit sur la boîte). |
| A4 | Quelles boîtes | toutes · celle de Thomas d'abord | **Celle de Thomas d'abord**, réglage par boîte. |

## 6. Étapes

### Étape 0 — Cadrage
Thomas tranche A1 à A4. Mettre ce plan à jour (section « Tranché »).
- **Acceptation** : les quatre réponses sont écrites ici, datées.

### Étape 1 — Suite prévue, à blanc (sans rien exécuter) — **faite, v1.375.0**
- Table `mail_actions` (mail, action prévue, raison, confiance, état `prevue | faite | annulee | a_decider`,
  objet lié, dates). Migration à chaud dans `database.py`.
- `services/mail/traitement.py` : fonction **pure** `suite_prevue(categorie, statut, pieces, confiance)` → liste
  d'actions ; job `mail_traitement` enfilé après `mail_tri`, qui **écrit** les actions en `prevue`, sans les faire.
- Réglages (`runtime_config`) : `mail_auto_mode` (`eteint | a_blanc | actif`), `mail_auto_categories`,
  `mail_auto_boites`, `mail_auto_seuil`. Section dans Paramètres, thème **Communication**.
- Écran : sur chaque mail, une ligne « Suite prévue : … (pourquoi) » ; filtre « À décider ».
- **Acceptation** : jeu de mails fictifs ; chaque catégorie produit la suite du tableau ; mode `eteint` n'écrit
  rien ; aucun appel à `ranger`, `lier` ni `deposer_brouillon` en mode `a_blanc` (test).
- **Dépend de** : étape 0.
- **Fait (23/12/2026)** : `models/mail.py` → `MailAction` (table `mail_actions`, unicité mail + action + cible ;
  `mode` a_blanc | actif figé au calcul) et `MailCompte.traitement_auto` (migration `0028`) ;
  `services/mail/traitement.py` (`suite_prevue` pure, `mode_effectif`, `calculer` rejouable, job `mail_traitement`
  enfilé par `releve`, `tri.trier` et `pieces.proposer_lot`) ; réglages `mail_auto_mode | categories | seuil`
  (`/api/system/config`, validés) ; `/api/mail/messages` rend `suite` et accepte `a_decider` ; `/api/mail/tableau`
  compte `a_decider` et dit le mode ; `PATCH /api/mail/comptes/{id}` accepte `traitement_auto`. Écran : `SuitePrevue`
  dans le volet, tuile « À décider », case « Traitement automatique de cette boîte » dans Mes boîtes, section
  Paramètres › Communication. Tests : `tests/test_mail_traitement.py` (25), `suitePrevue.test.tsx`,
  `mailsTraitementAuto.test.tsx`. Choix : la confiance du tri vaut 1,0 (règle, personne) ou 0,8 (IA locale, qui
  n'annonce pas de score gardé : monter le seuil au-dessus de 0,8 envoie tout tri par l'IA en « à décider ») ; une pièce pas encore proposée attend la passe suivante ; un mail au statut posé à la
  main n'a jamais de suite ; la tâche de Commandes « si date de livraison » attend la lecture du mail (étape 3).

### Étape 2 — Suites sans risque : « traité » et pièces jointes sûres — **faite, v1.376.0**
- Exécution des actions `marquer_traite` (statut proposé, jamais par-dessus un statut posé à la main) et
  `ranger_piece` selon A2 (expéditeur déjà validé vers ce dossier : lecture des rangements validés existants).
- Annulation : `marquer_traite` revient à l'état d'avant ; `ranger_piece` passe par l'annulation existante de
  `services/deplacements.py` (un seul exécutant, un seul journal).
- **Acceptation** : un mail corrigé à la main n'est jamais retraité ; une pièce d'un expéditeur inconnu reste
  « à décider » ; annuler remet tout en place ; rejouer le job ne refait pas une action faite (idempotent).
- **Dépend de** : étape 1.
- **Fait (23/12/2026)** : `services/mail/execution.py` (`EXECUTABLES`, `executer_lot`, `marquer_traite`,
  `ranger_piece` + `expediteurs_valides` pour A2, `noter_resultat`, `annuler`, `defaire_traite`,
  `defaire_rangement`) ; `traitement.calculer` remet le mode des lignes ouvertes aux réglages du moment, annule les
  suites d'un mail au statut posé à la main, puis fait les lignes `prevue` + `actif` ; le job `mail_pj_ranger`
  reçoit `action_id` et rend son verdict à la suite (`faite` avec document et chemin, ou `a_decider` avec le motif) ;
  nouvel état `en_cours` ; `POST /api/mail/actions/{id}/annuler` (`routers/mail_actions.py`) ; bouton « Annuler »
  sur chaque suite faite dans `SuitePrevue`. Tests : `tests/test_mail_execution.py` (11), `suitePrevue.test.tsx`.
  **Écart assumé avec le plan** : `services/deplacements.py` n'existe pas, et une pièce de mail n'a pas
  d'« avant » (son original est le mail). Annuler un rangement met donc le fichier écrit en **quarantaine**
  `DOUBLON-MATOTEQUE` à côté de son dossier (via `scan_service.deplacer`, le même exécutant que le rangement),
  retire la fiche GED, remet la pièce « à ranger » et journalise dans `reorg_moves` (origine `quarantaine`) — rien
  n'est supprimé. Une copie seulement liée à un document existant est déliée. « Validé par la personne » (A2) = une
  pièce rangée par un clic (pas par l'automate), du même expéditeur (adresse ou nom), vers le même dossier (sa
  correction si elle a choisi autrement). Les lignes `creer_tache`, `proposer_rdv`, `preparer_reponse` restent
  montrées sans être faites (étapes 3 et 4).

### Étape 3 — Tâches et rendez-vous proposés — **faite, v1.377.0**
- Actions `creer_tache` et `proposer_rdv` : appel de `depuis_mail.proposer` en lot de fond ; l'objet est créé
  **marqué « proposé »** et lié au mail (`depuis_mail.lier`). Garde-fou existant `jour_incoherent` : une date
  douteuse envoie le mail en « à décider ».
- **Acceptation** : une facture avec échéance crée une tâche datée ; une date incohérente ne crée rien ; refuser
  un rendez-vous proposé le supprime et devient un exemple ; pas de doublon si le mail est relevé deux fois.
- **Dépend de** : étape 2.
- **Fait (23/12/2026)** : `services/mail/objets.py` — job GPU `mail_suite_objet`, **un par ligne** (`enfiler` depuis
  `execution.executer_lot`, la ligne passe `en_cours`) ; `executer` relit le mail (`originaux.lire_original`,
  lecture seule), appelle `depuis_mail.proposer` (même prompt que les boutons, usage `rapport`, jamais GECO), puis
  crée l'objet par les **mêmes services que les routes** : `services/taches/creation.creer` (liste par défaut) ou le
  nouveau `services/agenda/creation.creer` (agenda d'écriture CalDAV — extrait de `routers/agenda.creer_evenement`,
  qui l'appelle désormais). Lien `mail_liens` avec la colonne **`propose`** (migration 0029) : l'écran Agenda /
  Tâches porte le badge « proposé par Matothèque » (`LienVersMail`), et la note de l'objet le dit aussi sur le
  téléphone. Garde-fous → `a_decider` avec le motif : IA muette / GECO / sans date, `jour_incoherent`, pas d'agenda
  ou de liste réglé, serveur DAV en refus, mail illisible ; → `annulee` : statut posé à la main, objet déjà créé à
  la main depuis ce mail, commande sans date de livraison (« rien à suivre »). Commandes : la ligne `creer_tache`
  (cible `livraison`) est désormais toujours prévue, c'est le job qui lit la date. **Refuser** (`objets.defaire`,
  via `execution.annuler` et la route existante) : suppression sur le serveur (`carnet.supprimer`) puis en local,
  lien retiré ; bouton « Refuser » et objet créé affichés dans `SuitePrevue`. Tests : `tests/test_mail_objets.py`
  (13, faux serveur CalDAV + IA simulée), `suitePrevue.test.tsx`.
  **Écart assumé avec le plan** : « devient un exemple » = le refus est **gardé** sur la ligne (`annulee`,
  `decide_par`, `annulee_le`) et la suite n'est jamais réécrite pour ce mail ; il n'alimente pas l'IA (les prompts
  « depuis un mail » n'ont pas de mécanisme d'exemples, contrairement au tri). Et une tâche sans échéance lue va
  « à décider » plutôt que d'être créée sans date : le plan la veut « datée ».

### Étape 4 — Brouillons de réponse — **faite, v1.378.0**
- Action `preparer_reponse` : `reponse.rediger` en lot de fond pour les mails « à répondre », brouillon gardé
  selon A3. Jamais d'envoi. Le brouillon est dépassé (et dit comme tel) si un nouveau mail arrive dans le fil.
- **Acceptation** : aucun appel SMTP dans tout le chemin (test) ; une lettre d'info n'a jamais de brouillon ;
  le brouillon s'ouvre dans l'écran de réponse existant, modifiable.
- **Dépend de** : étape 1.
- **Fait (24/12/2026)** : `services/mail/brouillons.py` — job GPU `mail_suite_brouillon`, **un par ligne** (`enfiler`
  depuis `execution.executer_lot`, la ligne passe `en_cours`) ; `executer` relit le mail (lecture seule) et appelle
  `reponse.rediger` (le **même prompt que « ✨ Rédiger »**, sans consigne, usage `rapport`, jamais GECO) ; le texte
  est gardé **dans `mail_actions.objet_lie`** (A3 : `quoi`, `texte`, `modele`, `au_nom_de`, `redige_le`, `a`,
  `objet`) — le module n'importe ni IMAP ni SMTP, n'appelle ni `deposer_brouillon` ni `envoyer` (test structurel).
  Route `GET /mail/actions/{id}/brouillon` → `brouillons.lire` : texte + `depasse` ({date, objet} du mail plus
  récent du **même expéditeur sur le même objet** sans « Re : », `cle_fil` — aucun en-tête de fil n'est gardé en
  base, c'est l'heuristique retenue). Garde-fous → `a_decider` : IA muette / GECO, mail illisible ou parti ;
  → `annulee` : statut posé à la main, catégorie sans statut (lettre d'info, information, supervision).
  **Oublier** (`brouillons.defaire` via `execution.annuler`) : le texte est retiré (`oublie`), le refus gardé, rien
  à défaire sur la boîte. Écran : `SuitePrevue` montre « → brouillon de réponse prêt : « aperçu » », bouton
  **Ouvrir** (→ `FenetreRepondre` en mode « Répondre », texte pré-rempli, bandeau « préparé par Matothèque », alerte
  « dépassé ») et **Oublier**. Tests : `tests/test_mail_brouillons.py` (12), `suitePrevue.test.tsx`.

### Étape 5 — Résumé du matin et file « À décider » — **faite, v1.379.0**
- Un seul événement de cloche par jour et par personne (« N reçus, N traités seuls, N à décider »), lien vers
  `/mails?vue=a_decider` ; respect des réglages d'alertes existants (cloche, mail).
- Vue « À décider » : la raison, et les boutons « Faire quand même » / « Ne rien faire ».
- **Acceptation** : deux relèves dans la journée ne donnent qu'un résumé ; zéro mail = pas de résumé.
- **Dépend de** : étapes 2 à 4.
- **Fait (24/12/2026)** : `services/mail/resume.py` — `signaler(db, utilisateur_id)` appelé en fin de chaque passe
  `traitement.calculer` (même sans suite nouvelle) : clé `mail-resume:<personne>:<jour>`, type d'alerte
  **`mail_traitement_resume`** (coupable dans Paramètres › Alertes, heures de silence et mail récapitulatif existants
  respectés) ; tant que le résumé du jour n'est pas lu, la passe suivante le **met à jour** (`notifier._ecrire`
  remplace la non lue) ; lu → plus rien ce jour-là ; **zéro reçu → rien**. Fenêtre = depuis le résumé précédent
  (48 h au plus ; 24 h sans précédent) ; « reçus » = mails relevés hors indésirables, « traités seuls » = mails
  avec une suite faite en mode actif, « à décider » = file ouverte à l'instant. Le destinataire est **la personne
  de la boîte** seule (`notifier.notifier_personne`, nouveau), jamais « tout le monde ». **« Faire quand même »** :
  `execution.forcer` + `POST /mail/actions/{id}/faire` — la ligne `a_decider` (ou `prevue` à blanc) passe `actif`,
  `decide_par` posé, `objet_lie.force` ; marquer traité fait tout de suite, pièce rangée **sans la règle A2** (le
  clic vaut validation), tâche / RDV / brouillon remis en file (si l'IA ne lit toujours pas de date, la ligne
  revient « à décider » : les boutons Tâche / Rendez-vous restent le recours). **« Ne rien faire »** = la route
  d'annulation existante. Écran : boutons sur chaque suite à décider dans `SuitePrevue`, `?vue=a_decider` lu par
  `MailsPage` (le lien de la cloche ouvre la file). Tests : `tests/test_mail_resume.py` (10), `suitePrevue.test.tsx`.

### Étape 6 — Recette, aide, livraison — **faite, v1.380.0**
- Banc de bout en bout sur pile jetable (boîte fictive, IA simulée) ; contrôle sur téléphone ; aide
  `docs/aide/mails.md` complétée et publiée au wiki ; ROADMAP ; essai réel par Thomas, catégorie par catégorie.
- **Dépend de** : étapes 1 à 5.
- **Fait (24/12/2026)** : banc de bout en bout `backend/tests/test_mail_traitement_bout_en_bout.py` — une boîte
  fictive, cinq mails (facture d'un expéditeur validé avec pièce, lettre d'info, rendez-vous, mail de famille « à
  répondre », facture d'un inconnu avec pièce), IA locale et CalDAV simulés ; il déroule à blanc → actif → jobs →
  résumé du jour → Faire quand même / Ne rien faire / Annuler / Refuser / Oublier → rejeu, et vérifie que les
  étapes 1 à 5 s'emboîtent (rien de fait à blanc, 6 suites faites en actif dont la pièce de l'inconnu à décider,
  objets « proposés » sur le serveur, un seul résumé, refus gardé au rejeu). Plus : boîte fermée jamais traitée,
  une catégorie ouverte ne fait que celle-là. Il tourne sur SQLite dans la suite pytest : pas de pile jetable à
  monter pour le rejouer, et il fait foi à chaque livraison.
  Aide : page `docs/aide/mails-traitement-automatique.md` (nouvelle page plutôt que `mails.md`, qui n'existe
  pas : la page du tri est `mails-tri-pj.md`), titre exact « Comment Matothèque traite vos mails toute seule »,
  à publier dans *Matothèque › Utilisation* ; la suite prévue d'un mail y mène par « Comment ça marche ? »
  (recherche de titre, comme la page du tri). La publication au wiki est une étape applicative de la 1.380.0.
- **Reste à faire (Thomas)** : l'essai réel — *Paramètres › Communication › Traitement automatique des mails* en
  mode **À blanc**, cocher sa boîte dans *Mes mails › Mes boîtes*, relire les suites une semaine ; puis mode
  **Actif** avec *Lettres d'info* seule, et ouvrir les catégories une à une. Pour les tâches et rendez-vous : un
  agenda Matothèque en écriture et une liste de tâches par défaut. Le contrôle sur téléphone (tâche ou rendez-vous
  « proposé » qui apparaît, puis disparaît au refus) se fait à ce moment-là, sur de vrais mails.

## 7. Ordre et effort

0 → 1 → 2 → (3 et 4 en parallèle) → 5 → 6. L'étape 1 est la plus utile seule : une semaine « à blanc » sur de
vrais mails dit si la méthode est juste avant qu'elle ne touche à quoi que ce soit.

## 8. Risques

- **Mauvais tri → mauvaise suite** : d'où le mode à blanc, le seuil, et les interrupteurs par catégorie.
- **Charge GPU** (carte partagée avec JARVIS et Foulée) : tout en lot de fond, dans la plage horaire, après le tri.
- **Doublons d'actions** (2 processus, relèves répétées) : clé unique (mail, action) en base.
- **Confiance mal calibrée** : mesurer pendant le mode à blanc avant de fixer le seuil par défaut.
- **Confidentialité** : la raison affichée et le journal ne recopient pas le corps du mail.
