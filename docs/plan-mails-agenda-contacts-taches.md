# Plan — Mails, agenda unique, contacts, tâches et assistant vocal
> **État :** en cours (reste : Mailjet ; boîte commune = [plan-boite-commune.md](plan-boite-commune.md), étapes 1 à 3 en v1.401.0, sources Google et Microsoft). Voir l'index des trois plans mails en tête de fichier.

## Les trois plans mails (index)

Le chantier mails est découpé en trois plans, numérotés chacun de son côté. Celui-ci garde la vision d'ensemble (agenda, contacts, tâches, assistant vocal) et ses étapes D0 à D9. Les deux autres détaillent le reste :

- [plan-integration-rangement-mails.md](plan-integration-rangement-mails.md) : étapes 13 à 19 (relève des boîtes, réponses, pièces jointes, aide), intégrées à Matothèque.
- [plan-mails-tri-pj.md](plan-mails-tri-pj.md) : étapes M1 à M7 (indésirables, abonnements, pièces jointes rangées, vue remplie). Terminé en v1.261.0.

Les numéros ne se recouvrent pas : D pour ce plan, étapes 13 à 19 pour l'intégration, M pour le tri des PJ.

## 1. La demande, reformulée

1. **Unifier toutes les boîtes mail** — plusieurs fournisseurs et une boîte locale à son nom de
   domaine ; **plusieurs boîtes par utilisateur** ; une **boîte commune** à plusieurs utilisateurs.
2. **Un écran équivalent à « Mes mails »** : compteurs (prioritaires, non lus, à traiter, à
   répondre, traités par l'IA, à ranger, total), puces de catégories, liste triée par l'IA, volet de
   lecture avec actions (Répondre, Transférer, Tâche, RDV), « Relever maintenant », « Connecter ma
   boîte » ; une **icône boîte aux lettres** dans l'en-tête avec le nombre de mails prioritaires.
3. **Une tasse de café** dans l'en-tête : un **briefing** (tâches du jour, agenda, mails importants).
4. **Un gestionnaire de tâches**, que Home Assistant voit aussi (aujourd'hui : liste de courses HA).
5. **Une base commune de contacts**, **synchronisée avec l'agenda**.
6. **Un seul agenda** regroupant toutes les adresses, visible sur Android dans **Business Calendar**.
7. **Des rappels de rendez-vous dictés par l'assistant vocal, seulement quand le téléphone est à la
   maison.**
8. Tout se **règle dans Paramètres** (chaque boîte, chaque agenda) et se branche à **Home Assistant
   par API**.
9. **Un lien avec l'IA** à chaque étage — locale, toujours.

## 2. Décisions — **D0 tranchée par Thomas le 25/11/2026**

| n° | Décision retenue |
|---|---|
| D-1 | **Le Synology de Thomas** fait la base commune : **Synology Calendar** (CalDAV : agendas VEVENT, tâches VTODO) et **Synology Contacts** (CardDAV), comptes DSM par utilisateur, agendas partagés natifs, déjà sauvegardé. Proposé par Thomas (« le serveur de Synology que j'ai, ou un tiers comme tu recommandes ») ; retenu parce qu'il n'ajoute aucun service au LXC (mémoire, incident du 22/11). **Radicale** n'est plus que le **repli** si un test échoue (tâches CalDAV depuis HA, par exemple) et le **serveur jetable des tests**. Matothèque parle le standard (CalDAV/CardDAV), pas une API Synology : changer de serveur ne touche pas le code. |
| D-3 | **Route HTTPS** pour le téléphone hors de la maison (sous-domaine derrière le proxy TLS, authentifié). |
| D-5 | **Liste commune DAV** pour les tâches ; HA s'y branche en CalDAV ; la liste de courses HA est reprise une fois. |
| 06/09 | **Rouverte** : les jalons des dossiers sont **publiés** dans l'agenda Matothèque (étape D5). |
| D-2, D-4, D-6 à D-10 | Retenues telles que proposées ci-dessous. |

**Reste à fournir par Thomas** (texte libre) : la liste des boîtes mail (fournisseur, protocole,
mot de passe d'application ou OAuth), des agendas externes, la boîte commune et ses membres ; et
confirmer que **Synology Calendar** et **Synology Contacts** sont installés (MailPlus héberge-t-il la
boîte du domaine ?).

### Propositions d'origine (pour mémoire)

| n° | Sujet | Proposition | Pourquoi |
|---|---|---|---|
| D-1 | **Où vivent agenda, contacts et tâches** | Un serveur **CalDAV/CardDAV local : Radicale** (conteneur à côté de Matothèque, licence GPL-3, service séparé). Agenda = VEVENT, tâches = VTODO, contacts = vCard. **Matothèque en est le client principal** et garde un cache en base pour chercher et relier. | C'est le seul format que **les trois** savent lire sans code spécifique : **Android** (via DAVx⁵ → Business Calendar et Contacts), **Home Assistant** (intégration CalDAV native : calendriers ET listes de tâches), **Matothèque**. Un format maison obligerait à écrire un pont par client. |
| D-2 | **Android / Business Calendar** | **DAVx⁵** (libre, F-Droid) synchronise Radicale vers les agendas et contacts Android ; Business Calendar affiche les agendas Android tels quels. | Business Calendar n'a pas d'API propre : il lit les agendas du système. Rien à développer côté téléphone. |
| D-3 | **Téléphone hors de la maison** | Synchro DAV **par la route HTTPS** (`ged.tclement.fr` ou un sous-domaine dédié, derrière le proxy TLS et l'authentification), sinon par le VPN. Hors ligne, Business Calendar montre la dernière copie. | Sans route extérieure, un rendez-vous pris dehors n'arrive qu'au retour. **Décision d'exposition à Thomas.** |
| D-4 | **Agendas des fournisseurs** | **v1 en LECTURE** : chaque agenda externe (Google, Microsoft, CalDAV du domaine, ICS) est relu et fusionné dans la vue unique. Les nouveaux rendez-vous s'écrivent dans l'agenda **Matothèque** (Radicale). Écriture vers les fournisseurs : v2, sur preuve du besoin. | La synchro bidirectionnelle à N fournisseurs est la première source de doublons et de rendez-vous fantômes. |
| D-5 | **Tâches et Home Assistant** | Listes de tâches = **VTODO dans Radicale** ; HA s'y branche par son **intégration CalDAV** (entités `todo`). La liste de courses HA actuelle est **reprise une fois** (lecture `todo.get_items`), puis HA pointe sur la liste CalDAV. | Une seule source ; HA n'a rien à héberger. ⚠️ À vérifier sur la version de HA de Thomas : l'écriture (ajout/coche) sur une liste CalDAV depuis HA. Repli : Matothèque pilote la liste HA par `todo.add_item` / `todo.update_item`. |
| D-6 | **« Seulement quand le téléphone est à la maison »** | Décidé **par Home Assistant**, jamais par Matothèque : automatisation sur l'agenda CalDAV (déclencheur « début d'événement − N min »), condition `person.thomas = home` (application compagnon), action : annonce vocale. Matothèque **fournit** l'automatisation prête à coller (blueprint). | Matothèque n'a pas à connaître la position de quelqu'un. La présence est déjà dans HA. |
| D-7 | **Boîte commune** | `mail_comptes.partage` + `mail_compte_acces(utilisateur, droit lecture / traitement / envoi)` (déjà prévus au schéma de la phase C) ; chaque message garde **qui l'a traité** et quand. | La capture le montre : « traité · par X » est ce qui évite que deux personnes répondent au même client. |
| D-8 | **IA** | **Locale uniquement**, nouveaux usages déclarés à l'AIGUILLEUR : `mail_tri`, `mail_extraction`, `mail_reponse` (déjà prévu), `briefing`. **Refusés à GECO** comme les usages de fond (un mail est une donnée personnelle par nature). Prompts au **registre** (Paramètres › Prompts). | Même règle que le courrier (v1.227.0) : les données personnelles ne sortent pas. |
| D-9 | **Sorties Internet** | Chaque boîte et chaque agenda externe est une **sortie déclarée** dans *Demandes Mise à jour internet*, confirmée à l'ajout ; images distantes des mails bloquées par défaut (phase C). La boîte du domaine local, Radicale et HA restent sur le LAN. | Règle du 100 % local. |
| D-10 | **Catégories des mails** | **Liste fermée**, réglable, comme les catégories de la GED. Proposition pour un foyer : *Prioritaire, Famille, Administratif, Factures, Banque, Santé, Crèche / école, Commandes, Rendez-vous, Supervision (NAS, alertes), Information, Lettres d'info, Indésirable*. | Une liste fermée se compte (puces de la capture) ; une liste libre se fragmente. |

**Ce que cela rouvre** : la décision du 06/09/2026 « Abonnement au calendrier — on n'en fait pas »
(ROADMAP). La demande d'un agenda unique synchronisé sur le téléphone la dépasse : les jalons des
dossiers (« Devenir parent ») seront **publiés dans l'agenda Matothèque** au lieu d'être exportés en
`.ics` — à confirmer par Thomas avec D0.

## 3. Architecture

```text
                       ┌──────────── Matothèque (backend + worker) ────────────┐
 Boîtes IMAP ─────────►│ mail/synchro → mail_messages ─► tri IA (mail_tri)     │
 (fournisseurs,        │                                  extraction (RDV,     │
  domaine local)       │                                  tâche, contact)      │
                       │ agenda/sources → fusion → vue unique                  │
 Agendas externes ────►│ contacts/sources → dédoublonnage → base commune       │
 (Google, M365,        │ taches/ ↔ VTODO          briefing (IA, 6 h + demande) │
  CalDAV, ICS)         └───────┬───────────────────────────────┬──────────────┘
                               │ CalDAV / CardDAV (client)     │ API REST (jeton)
                        ┌──────▼──────┐                 ┌──────▼──────────────┐
                        │  Radicale   │◄── CalDAV ──────│   Home Assistant    │
                        │ agenda VEVENT│                │ calendrier + todo   │
                        │ tâches VTODO │                │ person.thomas=home  │
                        │ contacts vCard│               │ → annonce vocale    │
                        └──────▲──────┘                 └─────────────────────┘
                               │ DAVx⁵ (LAN, ou route HTTPS / VPN)
                        ┌──────┴──────┐
                        │  Android    │ Business Calendar, Contacts
                        └─────────────┘
```

**Modules** (s'ajoutent à ceux de la phase C) :

```text
backend/models/  contacts.py  (contacts_cache, contact_adresses_mail, contact_liens → intervenant / dossier)
                 agenda.py    (agenda_sources, agenda_evenements_cache)
                 taches.py    (taches_cache, liste_dav)
                 briefing.py  (briefings : date, utilisateur, texte, sources)
backend/services/dav/        client.py (caldav + vobject), radicale.py (comptes, collections)
backend/services/contacts/   sources.py, dedoublonnage.py, liens.py
backend/services/agenda/     sources.py (CalDAV, ICS, Google, Microsoft), fusion.py, jalons.py
backend/services/taches/     listes.py, depuis_mail.py, ha_reprise.py
backend/services/assistant/  briefing.py, ha.py (client REST HA), blueprint.py
backend/routers/             contacts.py, agenda.py, taches.py, assistant.py (/api/assistant/briefing)
frontend/src/pages/          MailPage (tableau de bord), AgendaPage, ContactsPage, TachesPage
frontend/src/components/layout/  IconeBoiteAuxLettres, TasseBriefing (en-tête)
frontend/src/components/settings/ ComptesMailSection, AgendasSection, ContactsSection, HomeAssistantSection
```

Tâches durables (`job_worker`) : `mail_synchro` (io), `mail_tri` (gpu, lot), `agenda_synchro` (io),
`contacts_synchro` (io), `briefing_matin` (gpu, planifié 6 h), `taches_rappels` (io).

## 4. Le lien avec l'IA, étage par étage

| Où | Ce que fait l'IA locale | Garde-fou |
|---|---|---|
| Tri des mails | Catégorie (liste fermée D-10), priorité, « à répondre ? », action suggérée | **Règles d'abord** (expéditeur connu, supervision) — « tri par règle, sans IA » comme la capture ; l'IA seulement sinon ; correction manuelle = règle apprise (comme B7). |
| Extraction | Date/heure/lieu d'un RDV, tâche (« rappeler X avant vendredi »), coordonnées depuis une signature | Proposé, **jamais créé sans clic** ; JSON strict au registre. |
| Brouillon de réponse | Étape 18 existante | Aucun envoi sans clic. |
| Contacts | Rapprochement de doublons (même personne, deux adresses) | Proposé, fusion validée à la main. |
| Briefing (tasse de café) | Résumé du jour : agenda, tâches en retard / du jour, mails prioritaires, jalons des dossiers, échéances | Texte court, lisible à voix haute ; sources listées ; régénéré à 6 h et à la demande. |
| Question à la GED | Le RAG existant cherche aussi dans les mails rangés en GED (PJ) | Aucune nouvelle sortie. |

## 5. Étapes

Ordre d'insertion dans la phase C : **D0 → D1 → 13 → 14 → 15 + D2 → D3 → D4 → D5 → D6 → D7 → D8 →
D9 → 16 → 17 → 18 → 19**. Chaque étape est livrée, déployée et vérifiée avant la suivante.

### Étape D0 — Décisions de Thomas
Valider D-1 à D-10 ; dresser la liste des boîtes (fournisseur, protocole, OAuth ou mot de passe
d'application), des agendas externes, de la boîte commune et de ses membres ; choisir l'exposition
de Radicale pour le téléphone (D-3) ; confirmer la réouverture de la décision du 06/09.
- **Acceptation** : décisions consignées dans ce document (tableau § 2 mis à jour) et dans la ROADMAP.

### Étape D1 — Socle DAV : Radicale à côté de Matothèque
Service `radicale` dans les composes (dépôt, NAS, prod), stockage persistant **sauvegardé** avec la
base, plafond mémoire, authentification (un compte par utilisateur + compte de service Matothèque,
secrets chiffrés), collections créées par Matothèque (agenda personnel, agenda famille, tâches
« Maison », carnet d'adresses commun). Paramètres › **Agendas et contacts** : état, adresse DAV,
guide DAVx⁵ pas à pas (lien à copier via `copierTexte`).
- **Acceptation** : Matothèque crée et relit un événement, une tâche et un contact dans Radicale ; DAVx⁵ (téléphone de test) les affiche dans Business Calendar ; la sauvegarde contient Radicale ; aucun secret dans les journaux.

### Étapes 13, 14, 15 (phase C)
Comptes mail (par utilisateur **ou partagés**, D-7), relève IMAP par le worker, lecture sécurisée.

**Étape 13 — le formulaire « Connecter ma boîte »**, précisé par Thomas le 25/11 (capture de son
outil professionnel, à reproduire) :

- En tête, une phrase qui dit le contrat : *« Matothèque lit les nouveaux mails (extrait, 7 jours),
  les trie par l'IA et pose la catégorie sur la boîte. Les mails restent dans votre boîte ; rien
  n'est envoyé sans votre action. »*
- Un bouton **« Connecter ma boîte Microsoft 365 »** (OAuth2 — M365 et Outlook.com l'imposent).
- **Boîte IMAP (autre hébergeur)** : serveur IMAP, **port + chiffrement** (993 / SSL par défaut,
  143 / STARTTLS), case **« vérifier le certificat »** (cochée par défaut), identifiant, mot de
  passe, **adresse de la boîte**.
- **Envoi (SMTP de la boîte, facultatif)** — pour « Envoyer maintenant » : serveur SMTP, port +
  chiffrement (587 / STARTTLS par défaut, 465 / SSL).
- Un seul bouton **« Tester et connecter »** : il teste IMAP (et SMTP s'il est rempli) avant
  d'enregistrer, et dit précisément ce qui échoue.
- Sous le bouton : *« Les identifiants sont chiffrés sur le serveur et jamais renvoyés au
  navigateur. »*
- **Fenêtre de relève** réglable (7 jours par défaut) : on ne rapatrie pas dix ans d'archives.
- **« Poser la catégorie sur la boîte »** : la catégorie de l'IA est écrite comme **étiquette
  IMAP** (mot-clé `$Matotheque-Factures`, catégorie Outlook côté M365), pour qu'elle se voie aussi
  dans les autres clients mail — **option, éteinte par défaut** (c'est une écriture dans la boîte).

### Étape D2 — Écran « Mes mails » : tableau de bord unifié
Toutes les boîtes accessibles à l'utilisateur dans **une seule liste** (filtre par boîte) ;
**tuiles de compteurs** (prioritaires, non lus, à traiter, à répondre, traités par l'IA, à ranger,
total sur N jours) ; **puces de catégories** avec compteurs ; statut par message (*à traiter / à
répondre / traité*, **par qui**, quand) ; « Marquer la liste lue / traitée » ; « Relever
maintenant » ; « Connecter ma boîte » (→ Paramètres) ; volet de lecture avec **Répondre,
Transférer, Tâche, RDV**, « Expéditeur inconnu → créer le contact ».
- **Acceptation** : deux boîtes de test + une boîte partagée apparaissent dans la même liste ; un mail traité par A s'affiche « traité · A » chez B ; les compteurs suivent les actions sans recharger.

### Étape D3 — Tri IA et règles
Usage `mail_tri` (local, refusé à GECO) ; **règles d'abord** (expéditeur, domaine, objet —
« supervision » sans IA), IA sinon ; liste fermée de catégories (D-10) réglable ; correction à la
main mémorisée comme exemple (mécanisme B7) ; tri en **lot de fond** (plage horaire des lots).
- **Acceptation** : sur un jeu de mails fictifs, chaque mail reçoit une catégorie de la liste ; un mail couvert par une règle n'appelle pas l'IA ; une correction manuelle n'est jamais réécrite par l'IA.

### Étape D4 — Contacts : la base commune
> ✅ **Liens faits le 04/12/2026 (v1.283.0)** : sans table de liaison — une fiche est reliée à ce qui porte
> le même e-mail ou le même téléphone (`services/contacts/liens.py`, numéros de moins de 8 chiffres ignorés).
> `GET /contacts/{id}/liens` : intervenants Nounou (et leur dossier, lien `?onglet=visites&personne=`),
> 5 derniers mails de MES boîtes (vue principale). `GET /contacts/correspondance` : l'inverse, pour la fiche
> d'un intervenant (« Dans vos contacts » / « Ajouter aux contacts » pré-rempli). Les « dossiers » au-delà de
> l'emploi à domicile : sans objet (aucun autre objet de dossier ne porte une personne). **Reste** : sources
> Google / Microsoft (sortie Internet confirmée, comptes) — attend Thomas.
Carnet **commun** (foyer) + carnets **personnels** dans Radicale ; cache `contacts_cache` pour la
recherche ; **sources** importées (CardDAV du domaine, Google, Microsoft — lecture, sortie
confirmée) ; **dédoublonnage** (même e-mail, même téléphone ; l'IA propose les cas flous) ; liens :
**expéditeurs des mails**, **intervenants** du module Nounou (téléphone, e-mail), **dossiers**.
Écran Contacts ; Paramètres › Contacts (sources).
- **Acceptation** : un contact créé dans Matothèque apparaît sur Android (DAVx⁵) et inversement ; un expéditeur connu n'est plus « inconnu » dans le volet de lecture ; deux fiches de la même personne sont proposées à la fusion, jamais fusionnées seules.

### Étape D5 — Agenda unique
> ✅ **D5c fait le 03/12/2026 (v1.279.0)** : « Rendez-vous » dans le volet d'un mail
> (`services/mail/depuis_mail.py`, `routers/mail_depuis.py`, `components/mails/DepuisMail.tsx`). Usage
> **`rapport`** (ministral-3:14b) et non un usage `mail_extraction` : mesuré sur le vrai Ollama, llama3.1
> abîme les accents (séquences `\u00XX` fausses), et une demande interactive ne porte pas un usage de fond.
> Lien gardé dans `mail_liens` (par UID iCalendar : survit aux synchros et au cache des mails) + ligne
> « Depuis le mail … » dans la note. Le « lien vers le contact » passe par l'expéditeur affiché, pas par un
> participant ajouté au RDV : un ATTENDEE écrit sur le Synology pourrait déclencher une invitation.

**Sources** externes en lecture (CalDAV, ICS, Google, Microsoft ; sortie confirmée, intervalle
réglable) fusionnées avec l'agenda **Matothèque** (écriture, Radicale) ; vue **Agenda** (jour /
semaine / mois, filtre par source, couleur par source) ; **RDV depuis un mail** (usage
`mail_extraction` : date, heure, lieu, participants proposés, validés d'un clic) ; **participants ↔
contacts** ; anniversaires des contacts ; **jalons des dossiers** publiés dans l'agenda Matothèque
(remplace l'export `.ics`, cf. décision du 06/09). Paramètres › Agendas (une ligne par source).
- **Acceptation** : un RDV de chaque source apparaît une seule fois dans la vue unique et dans Business Calendar ; un RDV créé depuis un mail garde le lien vers le mail et le contact ; supprimer une source retire ses événements de la vue sans toucher à l'agenda Matothèque.

### Étape D6 — Tâches
> ✅ **D6c fait le 03/12/2026 (v1.279.0)** : « Tâche » dans le volet d'un mail, même mécanique que D5c
> (consigne `mail.tache` : titre à l'infinitif, échéance, priorité haute / moyenne / basse, note).

Listes **VTODO** (personnelles, « Maison » partagée) ; écran **Tâches** (échéance, priorité, liste,
lien mail / contact / dossier) ; **tâche depuis un mail** (extraction IA, validée d'un clic) ;
échéances dans la **cloche** (`notifier.py`) ; **reprise unique de la liste de courses HA** ; HA
branché sur la liste CalDAV (D-5).
- **Acceptation** : une tâche cochée dans HA est cochée dans Matothèque et sur Android ; la liste HA d'avant est reprise sans doublon ; une tâche issue d'un mail garde son lien.

### Étape D7 — Home Assistant : rappels vocaux, seulement à la maison
Paramètres › **Home Assistant** (réglages `ha_url` / `ha_token` existants, entité personne, lecteur
d'annonce, délai avant RDV, plage silencieuse) avec **« Tester »** (annonce d'essai) ; Matothèque
**génère le blueprint** d'automatisation (déclencheur calendrier, **condition présence = maison**,
annonce) à importer dans HA ; aucun suivi de position côté Matothèque. LAN uniquement.
- **Acceptation** : en test, un RDV dans 15 min est annoncé quand `person.thomas = home` et **pas** annoncé quand il est absent ; « Tester » échoue proprement si HA est injoignable (message, pas d'exception).

### Étape D8 — Briefing « tasse de café »
Service `briefing` (usage `briefing`, IA locale) : agenda du jour, tâches en retard / du jour,
mails prioritaires non traités, jalons et échéances des dossiers ; texte court, sources citées ;
généré à **6 h** par le worker et à la demande ; **icône tasse** dans l'en-tête (panneau) ;
**`GET /api/assistant/briefing`** (jeton en lecture) pour que **HA le lise à voix haute** — par
exemple au premier mouvement du matin si Thomas est à la maison (blueprint fourni).
- **Acceptation** : le briefing ne cite que des éléments réels (test : base vide → « rien de prévu », jamais d'invention) ; HA récupère le texte avec un jeton `lecture` ; IA indisponible → briefing **sans IA** (liste brute), pas d'écran vide.

### Étape D9 — Icône boîte aux lettres dans l'en-tête
> ✅ **Fait le 03/12/2026 (v1.278.0)** : le ✉ de l'en-tête (non-lus depuis le 25/11) porte une pastille
> rouge des prioritaires non traités et ouvre *Mes mails* sur `?categorie=prioritaire`. Compteurs
> (`routers/mail.compteurs_entete`) servis dans la réponse de `/notifications` (clé `mails`) : le ✉ ne
> s'interroge plus seul (`stores/mailsEnteteStore.ts`). Les boîtes partagées comptent dès que la
> boîte commune (D2) existera — le filtre est « mes boîtes » aujourd'hui.
Icône avec le nombre de mails **prioritaires non traités** (toutes boîtes accessibles), lien vers
*Mes mails* filtré ; rafraîchie par la cloche existante (pas d'interrogation supplémentaire).
- **Acceptation** : le compteur baisse quand un mail est traité, sans recharger ; il ne compte que les boîtes de l'utilisateur et les boîtes partagées dont il est membre.

### Étapes 16 et 18 — « Répondre » : la fenêtre de réponse, précisée par Thomas le 27/11
> ✅ **Fait le 27/11 (v1.262.0)** : `services/mail/reponse.py` + `routers/mail_reponse.py`, fenêtre `FenetreRepondre.tsx`. Mail d'origine relu en lecture seule ; IA locale sur l'usage `rapport` (la belle écriture française, au lieu d'un usage `mail_reponse` à créer), consigne `mail.reponse`, le nom signé par l'IA en dernière ligne est retiré ; brouillon = APPEND `\Draft` (dossier `\Drafts`, sinon nom connu, sinon créé) ; envoi SMTP de la boîte, journal `mail_envoi` AVANT l'envoi (sans le corps), copie Envoyés sauf Gmail/Microsoft/Yahoo/iCloud, mail « traité » ; signature `mail_comptes.signature`. Vérifié sur un GreenMail jetable (brouillon, réception, `In-Reply-To`/`References`, journal). Reste à l'étape 16 : nouveau mail, transfert, PJ en réponse, modèles.

> ✅ **Étape 16 terminée le 29/11 (v1.271.0)** : répondre à tous, transférer (PJ d'origine jointes), nouveau mail, pièces jointes ajoutées depuis le poste (R-3 levée), modèles de mail (`services/mail/modeles.py`, `routers/mail_modeles.py` : défauts retouchables + ↺, modèles personnels, marqueurs `[[PRENOM]]` `[[NOM]]` `[[DATE]]` `[[EXPEDITEUR]]` `[[OBJET]]`, inconnu refusé). Gestion dans *Mes mails › Modèles*, pas dans Paramètres (réservé aux admins).

Capture de son outil professionnel, **à reproduire** (même disposition, mêmes gestes). Les deux
étapes livrent une seule fenêtre : la rédaction et l'envoi (16), et le brouillon de l'IA (18).

**La fenêtre « ↩ Répondre — *objet du mail* »**, de haut en bas :

1. **Répondre à** : l'adresse, pré-remplie par `Reply-To` sinon `From`, modifiable.
2. **Consigne pour l'IA** : un champ d'une ligne (« tutoie la cliente et appelle-la par son
   prénom… ») et un bouton violet **« ✨ Rédiger »**. Sans consigne, l'IA répond au mail tel quel.
3. **Bandeau d'origine** (fond violet clair), dès qu'un texte vient de l'IA : *« Réponse préparée
   par l'IA locale le JJ/MM/AAAA HH:MM au nom de Prénom NOM : relisez et adaptez avant d'envoyer.
   « Rédiger » en produit une nouvelle version avec votre consigne. »*
4. **Le texte de la réponse**, grand champ modifiable, librement corrigé à la main. « Rédiger »
   de nouveau remplace le texte (après confirmation s'il a été modifié à la main).
5. **Signature ajoutée automatiquement** : affichée en dessous, non modifiable ici, ajoutée à
   l'envoi. Dans Matothèque, elle vient de la **boîte** (Paramètres › Mes boîtes, nouveau champ
   « Signature »), sinon du nom de la personne connectée.
6. Une ligne d'aide : *« Brouillon = déposé dans votre boîte, à relire et envoyer depuis votre
   client mail. « Envoyer maintenant » part immédiatement (journalisé). »*
7. Trois boutons : **Annuler** (gris) · **« ✎ Créer le brouillon »** (vert canard) ·
   **« ➤ Envoyer maintenant »** (rouge).

**Ce que fait chaque bouton :**

| Bouton | Effet | Garde-fous |
|---|---|---|
| ✨ Rédiger | IA **LOCALE** (usage `mail_reponse`, consigne au registre `mail.reponse`) : mail d'origine (borné) + consigne + nom de la personne → texte de réponse. | Jamais GECO (D-8) ; rien n'est envoyé ; on peut rédiger sans IA (champ vide, on écrit soi-même). |
| Créer le brouillon | `IMAP APPEND` dans le dossier **Brouillons** de la boîte (SPECIAL-USE `\Drafts`, sinon nom connu), drapeau `\Draft`, en-têtes `In-Reply-To` / `References` pour rester dans la conversation. | Une écriture dans la boîte, faite par un clic ; journalisée. |
| Envoyer maintenant | SMTP de la boîte (réglé à l'étape 13), même en-têtes, copie déposée dans **Envoyés** (`\Sent`) si le serveur ne le fait pas lui-même. Le mail d'origine passe « traité · par qui ». | Bouton absent si la boîte n'a pas de SMTP ; **journal d'envoi** (qui, quand, à qui, objet — jamais le corps) ; un seul envoi par clic (bouton désactivé pendant l'envoi). |

**Acceptation** : sur une boîte de test (GreenMail/Dovecot jetable) :
- « Rédiger » produit un texte, et le bandeau donne la date et le nom ;
- « Créer le brouillon » dépose un mail dans Brouillons, avec les bons `In-Reply-To` et `References` ;
- « Envoyer maintenant » envoie une seule fois et écrit la ligne du journal ;
- une boîte sans SMTP n'offre que le brouillon ;
- un modèle GECO pour `mail_reponse` est refusé.

**Décisions (« go » de Thomas, 27/11/2026 : les trois propositions retenues)** :
- **R-1** — La signature est propre à chaque **boîte** (Paramètres › Mes boîtes), sinon le nom de la personne.
- **R-2** — « Envoyer maintenant » part **sans confirmation** : le bouton rouge et la ligne d'aide
  suffisent, comme sur la capture.
- **R-3** — Les **pièces jointes** en réponse et le transfert avec PJ viendront plus tard (hors 16/18).

### Étapes 17 et 19 (phase C)
PJ vers la GED (faite par le plan mails-tri-pj, M5, v1.260.0) ; tests de bout en bout et
documentation — la doc couvre aussi D1 à D9 (guide DAVx⁵, blueprints HA).

## 6. Risques

| Risque | Parade |
|---|---|
| Doublons d'événements entre sources | v1 en lecture seule côté fournisseurs (D-4) ; UID conservés ; fusion par UID puis (date, titre) |
| Exposition de Radicale hors de la maison | Route HTTPS authentifiée ou VPN, décision D-3 ; jamais en HTTP sur Internet |
| OAuth Google en mode test (jeton 7 jours) | Mot de passe d'application quand le fournisseur l'accepte (déjà relevé en phase C) |
| Écriture CalDAV depuis HA non prise en charge | Repli D-5 : Matothèque pilote la liste HA par son API |
| Mémoire du LXC (incident du 22/11) | Radicale est léger ; plafond mémoire comme Tika/ClamAV ; tri IA en lots de nuit, pas en continu |
| Données personnelles vers GECO | Usages `mail_*` et `briefing` refusés à GECO dans `modeles_externes` (test dédié) |
| Annonce vocale gênante | Plage silencieuse et délai réglables ; jamais hors présence |
