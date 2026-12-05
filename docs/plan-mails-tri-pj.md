# Plan — Mails : indésirables, abonnements, pièces jointes rangées, vue remplie
> **État :** terminé (v1.261.0) — plan M1 à M7.

> **Demandé le 25/11/2026** par Thomas (capture de « Mes mails » : 85 mails, 78 non lus, **0 à
> traiter, 0 à répondre, 0 traités**). Ce plan **détaille l'étape D3** (tri IA et règles) et
> **l'étape 17** (PJ vers la GED) du plan [mails, agenda, contacts, tâches](plan-mails-agenda-contacts-taches.md),
> sans en changer les décisions. Aucune ligne de code ici.
>
> ⚠️ Le module mails est aussi porté par une autre session : coordonner avant de coder (une branche
> par étape, rebase fréquent).

## 1. La demande

1. Trouver les **courriers indésirables**.
2. Trouver les courriers venant d'**abonnements** (lettres d'info, notifications commerciales).
3. Proposer un **classement des pièces jointes** dans les dossiers appropriés, avec l'IA et
   l'**arborescence de référence**.
4. **Remplir correctement la vue des mails** : aujourd'hui les tuiles « À traiter », « À répondre »,
   « Traités » restent à 0.

## 2. Constat (code au 25/11, v1.241.0)

| Ce qu'on voit | Pourquoi |
|---|---|
| Tuiles à 0 | Le **statut** n'est posé que par un clic de l'utilisateur ; rien ne le propose. |
| Pas de catégorie | Le tri D3 (`mail_tri`) n'est **pas codé**. La liste fermée D-10 existe sur le papier. |
| Indésirables invisibles | La relève ne lit que **INBOX** et **7 en-têtes** (`FROM TO CC SUBJECT DATE MESSAGE-ID CONTENT-TYPE`) : ni `X-Spam-*`, ni `Authentication-Results`, ni le dossier Spam du fournisseur. |
| Abonnements indiscernables | `List-Unsubscribe`, `List-Id`, `Precedence`, `Auto-Submitted` ne sont **pas relevés**. |
| PJ approximatives | `a_pj` = « Content-Type commence par multipart/mixed » : ni le nom, ni le type, ni la taille des pièces, et des faux positifs (signatures, images intégrées). |

## 3. Décisions déjà prises (rappel, plan D)

- **D-8** : l'IA des mails est **locale uniquement** (usages `mail_tri`, `mail_extraction`) et
  **refusée à GECO** — un mail est une donnée personnelle.
- **D-10** : catégories en **liste fermée** : *Prioritaire, Famille, Administratif, Factures,
  Banque, Santé, Crèche / école, Commandes, Rendez-vous, Supervision, Information, Lettres d'info,
  Indésirable*.
- **D3** : **règles d'abord** (expéditeur, domaine, objet, en-têtes), **IA sinon** ; une correction à la
  main est mémorisée comme exemple et **jamais réécrite** par l'IA ; tri en **lot de fond**.
- Rien n'est **écrit dans la boîte** (déplacement, étiquette, suppression) sans un clic : la boîte est
  ouverte en lecture seule par la relève.

## 4. Décisions de Thomas (« go » du 25/11/2026 : les cinq propositions retenues)

| Réf | Question | Proposé |
|---|---|---|
| T-1 | Les indésirables sont-ils **déplacés** dans le dossier Spam de la boîte ? | **Non par défaut** : ils sont marqués et masqués de la vue principale dans Matothèque. Déplacer = option par boîte, une écriture IMAP confirmée. |
| T-2 | **Désinscription** d'un abonnement | Un bouton « Se désinscrire » qui ouvre le lien de l'expéditeur (ou envoie le `mailto:`) **après confirmation** — c'est une sortie Internet. Jamais automatique, jamais en masse sans liste relue. |
| T-3 | **Arborescence de référence** des pièces jointes | Le **plan de classement du Rangement** (nœuds validés) **et** les **profils de scan** de l'utilisateur, en liste fermée comme pour les scans (v1.236.0). |
| T-4 | Une lettre d'info ou une notification est-elle « traitée » d'office ? | **Non** : catégorie *Lettres d'info* ou *Information*, statut vide ; elle sort des tuiles « à traiter ». |
| T-5 | Relever aussi le **dossier Spam** du fournisseur ? | **Oui, en lecture**, sur la même fenêtre de N jours : un mail que Gmail a mis en Spam est déjà un indice fort, et un faux positif s'y repère. |

## 5. Étapes

### M1 — Relève enrichie (socle, sans IA)
> ✅ **Fait le 25/11** (en-têtes de tri `entetes_tri`, vraies PJ `pieces` par `BODYSTRUCTURE` dans une requête à part, `a_pj` recalculé ; `services/mail/structure.py`). Le **dossier Spam** est sorti en **M1b** (il faut un suivi UIDVALIDITY / dernier UID par dossier). Les colonnes du tri arrivent avec les étapes qui les remplissent (M2-M4).

- Relever en plus les en-têtes `LIST-UNSUBSCRIBE LIST-UNSUBSCRIBE-POST LIST-ID PRECEDENCE
  AUTO-SUBMITTED REPLY-TO X-SPAM-FLAG X-SPAM-STATUS AUTHENTICATION-RESULTS`, gardés dans une colonne
  `mail_messages.entetes_tri` (JSONB, bornée).
- Les **pièces jointes** par `BODYSTRUCTURE` (nom, type, taille, numéro de partie), sans télécharger :
  colonne `mail_messages.pieces` (JSONB) ; `a_pj` recalculé (sans les images intégrées ni les signatures).
- Le **dossier Spam** du fournisseur (`\Junk` par SPECIAL-USE, sinon nom connu) relevé en lecture
  (T-5), messages marqués `dossier = "Spam"`.
- Colonnes du tri : `categorie`, `categorie_par` (`regle` | `ia` | `utilisateur`), `tri_raison`,
  `indesirable` (bool), `abonnement` (JSONB : liste, lien de désinscription, un clic RFC 8058 ou non).
- **Acceptation** : sur une boîte de test (GreenMail/Dovecot jetable), les en-têtes et les PJ sont
  relevés ; une relève sans nouveauté n'écrit rien ; aucune écriture dans la boîte.

### M1b — Dossier Spam du fournisseur, en lecture (T-5)
> ✅ **Fait le 26/11** : dossier trouvé par `\Junk` sinon par nom connu (`trouver_spam`), relevé en lecture seule par la même fonction que la réception (`_releve_dossier`), suivi sur la boîte (`mail_comptes.spam_dossier / spam_uidvalidity / spam_dernier_uid` — plus simple qu'une table pour un seul dossier), mails `dossier = "Spam"` écartés de la liste et des compteurs, comptés à part (`compteurs.spam`). Toutes les requêtes de la relève sont bornées au dossier.

Suivi par dossier (`mail_dossiers` : compte, nom, UIDVALIDITY, dernier UID), dossier trouvé par SPECIAL-USE `\Junk` sinon par nom connu, même fenêtre de N jours, messages `dossier = "Spam"`, hors de la vue principale.
- **Acceptation** : un serveur jetable avec un dossier Junk : ses mails sont relevés en lecture, sans écriture ; un dossier Spam absent n'est pas une erreur.

### M2 — Indésirables
> ✅ **Fait le 26/11** : `services/mail/indesirables.py` — verdict à la relève (liste blanche > liste noire > dossier Spam > `X-Spam-Flag`/`X-Spam-Status` > DMARC en échec avec `p=reject|quarantine` > SPF en échec sans DKIM valide > nom affiché montrant une autre adresse) ; indices faibles (DMARC sans politique, SPF/DKIM en échec, organisme sensible imité sans DKIM) = **douteux**, tranchés par l'IA LOCALE en lot de fond (job `mail_indesirables`, consigne `mail.indesirable`, usage `enrichissement`, GECO refusé, le doute profite au mail). Colonnes `indesirable / indesirable_par / indesirable_raison`, table `mail_listes_expediteurs` (adresse ou `@domaine`), gestes « Ce n'est pas indésirable » / « Toujours indésirable » (`POST /api/mail/messages/{id}/indesirable`, autres mails de l'expéditeur rejugés), tuile « Indésirables », bandeau « pourquoi ». Un mail du Spam du fournisseur jugé sain revient dans la vue ; la lecture d'un mail du Spam ouvre son dossier en lecture seule. Rien n'est écrit dans la boîte. Pas d'écran de gestion des listes (les gestes suffisent pour l'instant).

- **Règles d'abord** (sans IA) : `X-Spam-Flag: YES` du fournisseur ; mail venu du dossier Spam ;
  échec `spf`/`dkim`/`dmarc` dans `Authentication-Results` ; nom affiché qui usurpe une adresse
  (« Ma Banque » <x@domaine-inconnu>) ; listes noire/blanche de l'utilisateur.
- **IA locale** (`mail_tri`) pour les cas douteux seulement (en-têtes + objet + début du texte, borné).
- Sur la carte : **« Indésirable — pourquoi »**, gestes **« Ce n'est pas indésirable »** (liste
  blanche de l'expéditeur) et **« Toujours indésirable »** (liste noire). Masqués de la vue par défaut,
  tuile « Indésirables (N) » pour les revoir.
- **Acceptation** : sur un jeu fictif (mails `X-Spam-Flag`, SPF en échec, usurpation, mails sains),
  chaque cas est bien rangé ; un mail en liste blanche n'est jamais indésirable ; rien n'est déplacé
  dans la boîte (T-1).

### M3 — Abonnements
> ✅ **Fait le 26/11** : `services/mail/abonnements.py` (règles sur les en-têtes, adresse « ne pas répondre » → *Information*), catégorie posée à la relève + rattrapage des mails relevés depuis M1, colonnes `categorie / categorie_par / tri_raison / abonnement`, `GET /api/mail/abonnements` (par expéditeur), `POST /api/mail/abonnements/desinscrire` (accord exigé ; un clic RFC 8058 = POST serveur vers une adresse publique vérifiée, journal avant envoi ; sinon lien/mailto ouvert par le navigateur), panneau « Mes abonnements » et étiquette de catégorie dans la liste. « Garder » non fait (rien à garder tant que M6 ne masque pas les lettres d'info).

- **Signaux** : `List-Unsubscribe` / `List-Id` / `Precedence: bulk|list` / `Auto-Submitted`,
  expéditeurs `no-reply`, plateformes d'envoi connues (liste réglable). Pas d'IA quand l'en-tête parle.
- Catégorie **Lettres d'info** (abonnement) ou **Information** (notification d'un service).
- Vue **« Mes abonnements »** : un expéditeur par ligne, nombre de mails sur 30 jours, dernier reçu,
  **« Se désinscrire »** (T-2 : confirmation, sortie Internet déclarée, journal), **« Garder »**,
  **« Tout marquer lu »** pour cet expéditeur.
- **Acceptation** : un mail avec `List-Unsubscribe` est reconnu sans IA ; la désinscription n'émet
  aucune requête sans confirmation (test) ; le lien RFC 8058 n'est jamais appelé sans clic.

### M4 — Tri : catégorie et statut proposés (D3)
> ✅ **Fait le 27/11** : `services/mail/tri.py` — règles d'abord (lettre d'info par en-têtes > domaine connu : banques, impôts/administrations, santé, école/académies, commerçants et transporteurs, supervision > objet ou pièce : facture, invitation `text/calendar`, commande, alerte > message automatique = Information), un mail couvert n'appelle jamais l'IA et les tris par règle sont rejoués à chaque relève (ceux de M3 profitent des nouvelles règles) ; sinon IA LOCALE en lot de fond (job `mail_tri`, consigne `mail.tri`, usage `enrichissement`, GECO refusé, catégorie hors liste refusée, statut sous 0,6 de confiance non proposé, échec = `ia_echec` sans nouvel essai). Colonne `statut_propose` distincte de `statut` : la vue affiche le statut posé, sinon le proposé « à confirmer » (pointillés) ; « À traiter » / « À répondre » comptent le statut affiché ; tuile **« Proposés »** (pas encore confirmés) ; « N en attente du tri ». Volet de lecture : choix de la catégorie, « Confirmer » / « Rien à faire ». Corriger la catégorie ou le statut **fige** le tri (`categorie_par = utilisateur`) et l'enregistre en exemple (table `mail_tri_exemples`, 200 par personne, 6 montrés à l'IA) — hors du cache des mails, qui oublie la fenêtre. « Traité » et confirmer ne sont pas des corrections.

- Pour chaque mail relevé : **catégorie** de la liste fermée D-10 (règles → IA locale), **statut
  proposé** : *à répondre* (une question adressée à moi), *à traiter* (facture, échéance, rendez-vous,
  action demandée), rien pour l'information (T-4). Le statut proposé est **distinct** du statut posé
  à la main (`statut_par` reste celui de la personne) : tuile « Proposés par l'IA ».
- Consigne au **registre** (`mail.tri`, Paramètres › Prompts), budget de contexte, **lot de fond**
  (plage horaire), modèle de l'usage déclaré — **aucun nouveau réglage de modèle**.
- **Corrections** : changer la catégorie ou le statut d'un mail devient un **exemple** pour les
  suivants (même mécanique que les scans, v1.237.0) ; une correction n'est jamais réécrite.
- **Acceptation** : sur un jeu fictif, chaque mail reçoit une catégorie de la liste ; un mail couvert
  par une règle n'appelle pas l'IA ; une correction manuelle survit à un nouveau tri.

### M5 — Pièces jointes rangées (étape 17)
> ✅ **Fait le 27/11** : `services/mail/pieces.py` + `routers/mail_pieces.py`. Inventaire à la relève (table `mail_pieces`, PJ utiles seulement : PDF, bureautique, images ≥ 40 Ko sans nom de décoration ; jamais celles d'un indésirable ; une PJ non rangée dont le mail sort de la fenêtre est oubliée, une PJ rangée garde son lien). Proposition en lot de fond (`mail_pj`, classe GPU, retenue comme les autres lots ; « Reproposer » = `mail_pj_direct`, interactif) : pièce relue en LECTURE SEULE (`BODY.PEEK`, dossier `readonly`), ClamAV, copie exacte → `deja` sans IA, sinon Tika puis IA LOCALE au contrat des scans (`scan_proposition` : profils visibles, liste fermée, `valider_proposition`, `noter_correction`, `texte_exemples`, seuil `scan_seuil_sure`), consigne `mail.pj_rangement`, usage `classement_plan`, GECO refusé ; texte presque identique → `proche` (v1.240.0). Rangement au clic (`mail_pj_ranger`) : relue, ClamAV de nouveau, `scan_service.deplacer` (SMB ou local, nom libre), `process_file` (origine `mail`, ajoutée au CHECK), tags proposition + profil ; une copie exacte est **liée**, pas réécrite ; écrite mais non indexée = rangée avec une note (pas de 2ᵉ copie). Écran : tuile **« PJ à ranger »** (panneau À ranger / Rangées / Ignorées, « Valider les PJ sûres (N) »), cartes dans le volet de lecture, ligne « Reçu par mail » dans la fiche (seule la personne à qui appartient la boîte la voit). Arborescence de référence = **profils de scan** (T-3) ; les nœuds du plan de classement du Rangement n'y sont pas encore (Rangement porté plus tard dans Matothèque).

- Pour chaque PJ utile (PDF, bureautique, images de document ; pas les logos ni les signatures) :
  **proposition de rangement** par l'IA locale, en **liste fermée** dans l'arborescence de référence
  (T-3) : dossier, **nom** de fichier proposé, tags, confiance, raison — même contrat que la
  proposition des scans (`scan_proposition`, v1.236.0), réutilisé plutôt que recopié.
- **Doublon** : une PJ déjà dans la GED (même SHA-256 → copie liée `doublon_de` ; texte proche →
  bandeau « déjà présent », v1.240.0).
- Geste **« Ranger cette PJ »** / **« Valider les PJ sûres (N) »** : téléchargement de la pièce,
  **ClamAV**, écriture dans le dossier choisi (SMB), indexation (`process_file`), **lien
  PJ ↔ document** dans la fiche et dans le mail. Rien sans clic.
- **Acceptation** : sur 20 mails fictifs, une facture en PJ est proposée dans le bon dossier avec un
  nom parlant ; une PJ infectée est refusée ; une PJ déjà indexée devient une copie liée.

### M6 — Vue « Mes mails » remplie
> ✅ **Fait le 27/11** : tuile **« Prioritaires »** ; **puces de catégories** avec compteurs (Prioritaire en tête, « Non triés » en dernier), filtre par catégorie **combinable** avec une tuile de statut (`GET /api/mail/messages?categorie=`, « sans » = pas encore trié) ; case **« Masquer les lettres d'info »** (mémorisée dans le navigateur, `sans_lettres`) : les tuiles et la pastille ✉ suivent la vue affichée, la puce *Lettre d'info* reste pour y revenir ; nombre de pièces jointes à côté du trombone (`nb_pj`, depuis l'inventaire M1). Les compteurs suivent déjà les gestes (M4). La tuile « PJ à ranger » est venue avec M5 ; « Abonnements » reste le bouton de l'en-tête avec son compteur (M3) plutôt qu'une tuile.

- Tuiles : **Non lus · Prioritaires · À traiter · À répondre · Proposés par l'IA · PJ à ranger ·
  Abonnements · Indésirables · Total (N j)** ; **puces de catégories** avec compteurs ; filtre par
  catégorie ; colonne catégorie + icône PJ (avec le nombre) dans la liste.
- Les indésirables et (au choix) les lettres d'info **hors de la vue principale** par défaut.
- Les compteurs suivent les gestes sans recharger ; la pastille ✉ de l'en-tête compte les non-lus
  **hors indésirables**.
- **Acceptation** : sur la boîte réelle de Thomas (85 mails / 7 j), les tuiles ne sont plus à 0 et
  chaque chiffre se vérifie en cliquant la tuile ; un geste met à jour les compteurs.

### M7 — Documentation et aide
> ✅ **Fait le 27/11** : page [docs/aide/mails-tri-pj.md](aide/mails-tri-pj.md) (« Comment Matothèque trie vos mails et range leurs pièces jointes »), à publier par Thomas dans *Matothèque › Utilisation* ; lien « Comment ça marche ? » dans l'en-tête de « Mes mails », trouvé par le titre (`lienAideWiki`, comme les scans). **Le plan mails-tri-pj est terminé.**

- Guide d'utilisation (dépôt) + page d'aide BookStack *Matothèque › Utilisation*, rédigée et publiée
  par Thomas (comme l'aide des scans).

## 6. Ordre et effort

| Étape | Effort | Dépend de |
|---|---|---|
| M1 relève enrichie | 1 j | — |
| M2 indésirables | 1 j | M1 |
| M3 abonnements | 1 j | M1 |
| M4 tri D3 | 2 j | M1 |
| M5 PJ rangées | 2 j | M1, M4 (catégorie), scans 5.x (réutilisé) |
| M6 vue remplie | 1 j | M2, M3, M4 (M5 pour « PJ à ranger ») |
| M7 aide | ½ j | tout |

Ordre proposé : **M1 → M3 → M2 → M4 → M6 → M5 → M7**. M3 d'abord parce que les abonnements se
reconnaissent **sans IA** et vident déjà la moitié de la vue ; M6 avant M5 pour que la vue serve
dès que le tri marche.

## 7. Risques

- **Faux positif indésirable** (une vraie facture masquée) : jamais de suppression, tuile pour
  revoir, liste blanche d'un clic, raison affichée.
- **Charge** : tri en lot de fond ; règles avant l'IA ; texte borné.
- **Vie privée** : IA locale seulement (D-8) ; désinscription = sortie Internet confirmée.
- **Boîtes partagées** (D-7) : catégorie et statut proposés sont communs, les corrections restent
  celles de la personne qui les fait (comme les scans).
