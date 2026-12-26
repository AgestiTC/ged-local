# Plan — Veille thématique (informatique, eau et assainissement)

> **État :** plan écrit le 26/12/2026, à la demande de Thomas (relayée par la session NetSight le 25/12,
> précisée le 26/12 : **« la veille va lire internet »**, sortie seule, personne n'y accède depuis
> internet). **D1 à D7 validées par Thomas le 26/12/2026, telles que recommandées.** Format prêt pour
> `/ecc:plan-orchestrate`. **Un déploiement par étape.**
> **Étape 1 FAITE le 26/12/2026** (v1.407.0) : `services/veille_lectures.py`, tables `veille_abonnements` et
> `veille_lectures`, bouton « Suivre cette veille », `tests/test_veille_par_personne.py`. Écart assumé : pas
> de recopie de l'ancien « lu » ; la colonne commune sert de valeur par défaut quand une personne n'a pas de
> ligne (même effet, et une personne arrivée plus tard n'a pas d'anciens articles à lire).
>
> **Étape 2 FAITE le 26/12/2026** (v1.412.0) : `services/veille_auto.py` (planificateur `veille_auto`, un tour
> toutes les 15 min), migration 0032, routes administrateur `GET`/`PUT /api/dossiers/veille/auto` et
> `PUT /api/dossiers/{ref}/veille/releve-auto`, `tests/test_veille_releve_auto.py`. Écarts assumés :
> - **réservation atomique** du dossier (`veille_auto_le`) au lieu du verrou d'avis des autres boucles :
>   `rafraichir_dossier` committe, ce qui aurait relâché un verrou transactionnel en cours de route ;
> - la **pause** (10 erreurs de suite) ne vaut que pour le relevé automatique : « Rafraîchir la veille »
>   retente le flux, et un succès le relance ; pas de bouton de réactivation à ajouter ;
> - le **plafond de 5 Mo** vaut pour la veille ; un catalogue de podcast (liste des épisodes) garde un
>   garde-fou de 50 Mo, pour ne pas couper les émissions longues ;
> - le **journal** est une ligne « Veille relevée » (origine, dossier, état et nouveaux par flux) dans les
>   Journaux, pour le manuel comme pour l'automatique.
>
> **Étape 3 FAITE le 26/12/2026** (v1.414.0) : `services/veille_notifications.py`, appelé par
> `veille_auto.passe` ; type `veille_nouveautes` (rattaché au menu « Dossiers » : masqué et non envoyé à qui
> ce menu est fermé) ; `tests/test_veille_notification.py`. Écarts assumés :
> - **une notification par veille, remplacée tant qu'elle n'est pas lue** (clé `veille:<dossier>`) : titre =
>   nouveaux de CE relevé, texte = total à lire ; pas une alerte de plus toutes les 6 heures ;
> - **le relevé manuel ne prévient pas** (la personne qui clique voit arriver les articles) ;
> - le lien mène au **dossier** : « Ma veille » filtrée n'existera qu'à l'étape 4 (lien à reprendre alors).
>
> **Étape 4 FAITE le 26/12/2026** (v1.415.0) : routes `GET /api/dossiers/veille/moi` et
> `POST /api/dossiers/veille/moi/lu-tout` (filtre `veille=<slug>`), `components/dossiers/MaVeille.tsx`, onglets
> « Dossiers » / « Ma veille » de la page Dossiers gardés dans l'adresse (`?onglet=ma-veille&veille=…`) ; la
> notification de l'étape 3 y mène désormais. Ouvrir un article le marque lu pour moi. Suivante : étape 5.

## 0. Le besoin, en une phrase

Suivre l'actualité de deux domaines, **informatique** et **eau et assainissement**. Les articles arrivent
seuls. Chacun **choisit les veilles qu'il suit** et reçoit une **notification** quand il y a du nouveau.
Le tout **sans ouvrir Matothèque à internet** : elle va lire, rien n'entre.

## 1. Ce qui existe (code au 26/12/2026, v1.406.0)

| Brique | Fichier | Réemploi |
|---|---|---|
| Flux RSS/Atom abonnés à un **dossier thématique**, articles reçus (`flux_rss`, `veille_items`), dédoublonnés par `guid` | `models/flux_rss.py` | tel quel : une veille = un dossier |
| Routes : ajouter/retirer un flux, « Rafraîchir la veille », lister, marquer lu, **promouvoir** un article en ressource du dossier | `routers/dossiers_veille.py` | tel quel ; nouvelles routes sous `/api/dossiers/…` |
| Relevé d'un dossier, flux par flux (un flux en panne n'arrête pas les autres), 3 essais sur 404/429/5xx, 15 s de délai | `services/rss_service.py` (`fetch_flux`, `rafraichir_dossier`) | appelé tel quel par le relevé automatique |
| **Garde anti-SSRF** : chaque requête, redirections comprises, doit viser une adresse **publique**, jamais le LAN ni le backend | `services/destination_publique.py` (`transport_garde`, `crochet_requete`) | déjà branchée sur `fetch_flux` |
| HTML des articles retiré (`_sans_html`) : seul du texte est stocké et affiché | `services/rss_service.py` | rien à changer |
| Confirmation avant sortie réseau + recensement dans *Paramètres › Demandes Mise à jour internet* (rubrique « Veille RSS ») | `components/settings/DemandesInternet.tsx` l.138, `ConfirmationSortieInternet.tsx` | y ajouter l'**autorisation permanente** et son interrupteur |
| Cloche : `TYPES`, préférences par personne (types coupés, heures de silence), `destinataires(…, proprietaire=)` vise une personne | `services/notifier.py` | nouveau type `veille_nouveautes`, envoyé à chaque abonné |
| Boucle horaire des rappels | `services/scheduler/echeances.py` | patron de la boucle de relevé |
| Module `dossiers` du catalogue par personne (fermé aux enfants) | `services/modules_acces.py` (v1.406.0) | la veille **appartient au module `dossiers`** : fermer Dossiers à quelqu'un lui ferme la veille |

**Ce qui manque :** le relevé **automatique** (aujourd'hui, tout relevé est un clic), les **abonnements par
personne**, le **« lu » par personne** (aujourd'hui, un article lu l'est pour tout le monde), la
**notification**, et un écran qui regroupe **mes** veilles.

## 2. À trancher (recommandations)

- **D1 Une veille = un dossier thématique.** On crée deux dossiers, « Veille informatique » et « Eau et
  assainissement », avec leurs flux. On ne crée pas de nouvelle table de veille, ni de conteneur séparé
  (décision du 03/09/2026 confirmée : la sortie est de lecture seule et passe par la garde anti-SSRF).
  *Recommandé : oui.*
- **D2 Relevé automatique = autorisation permanente, éteinte par défaut.**
  - Chaque dossier porte une case **« Relever automatiquement »**, cochée seulement par un administrateur.
  - Un **interrupteur général** dans *Demandes Mise à jour internet* coupe tout relevé automatique d'un clic.
  - Cette rubrique liste les flux concernés, avec leur adresse et leur dernier relevé : on voit toujours **ce
    qui sort, et vers où**.
  - Le relevé manuel garde sa confirmation.

  *Recommandé : oui.* C'est la seule entorse à la règle « toute sortie est confirmée », et elle reste
  visible et réversible.
- **D3 Fréquence.** Un relevé **toutes les 6 heures** (4 par jour), avec un réglage unique. L'actualité de
  ces deux domaines n'est pas à la minute, et un rythme lent ménage les sites lus.
  *Recommandé : 6 h.*
- **D4 Abonnements par personne.** Une personne **suit** ou ne suit pas une veille (bouton « Suivre »
  dans le dossier). Personne n'est abonné d'office : chacun choisit. Un abonnement ne donne aucun droit
  de plus : il faut avoir accès au module Dossiers.
  *Recommandé : oui, rien d'office.* Variante possible : abonner d'office les administrateurs.
- **D5 « Lu » par personne.**
  - Chaque personne a ses propres articles lus : ce que Thomas a lu reste « à lire » pour MLB.
  - **Promouvoir** un article reste commun : la ressource appartient au dossier.
  - L'ancien « lu » commun est repris comme « lu » de tous à la mise en service, pour ne pas faire
    réapparaître des centaines d'articles déjà vus.

  *Recommandé : oui.*
- **D6 Notification.**
  - **Une notification par relevé et par abonné**, résumée, par exemple « Veille informatique :
    7 nouveaux articles ». Jamais une notification par article.
  - Nouveau type `veille_nouveautes` dans la cloche, actif par défaut, coupable par chacun dans ses
    préférences, et respectueux de ses heures de silence.
  - Rien n'est envoyé quand un relevé n'apporte rien.

  *Recommandé : oui.*
- **D7 Où lire.** Un onglet **« Ma veille »** dans la page Dossiers. Il regroupe les articles à lire de
  toutes **mes** veilles, avec un filtre par veille, « Marquer lu », « Tout marquer lu » et « Garder »
  (promouvoir). On n'ajoute pas d'entrée au menu : la veille reste dans le module `dossiers`, ce qui
  évite de toucher au catalogue des menus par personne.
  *Recommandé : onglet dans Dossiers.*

**Hors de ce plan, à décider plus tard :**

- tri ou résumé des articles par l'IA locale (« pertinent pour moi ? ») ;
- filtres par mots-clés ;
- veille d'une page web sans flux RSS ;
- envoi par mail.

## 3. Sécurité : ce que la veille fait, et ne fait pas

- **Sortie seule, vers les adresses des flux déclarés.** Rien n'est envoyé : ni document, ni nom, ni tag.
  Une requête de flux ne porte que l'en-tête d'un lecteur RSS.
- **Aucune entrée depuis internet** : pas de port ouvert, pas de webhook, pas de page publique.
- **Garde anti-SSRF déjà en place** : un flux, ou sa redirection, qui viserait le LAN, le NAS ou le
  backend est refusé.
- **Contenu reçu = texte non fiable**, réduit à du texte (HTML retiré) et affiché comme du texte. Les
  liens s'ouvrent dans un nouvel onglet, sans transmettre la page d'origine.
- **À ajouter à l'étape 2** : un **plafond de taille** de la réponse (5 Mo), lu en flux et coupé au-delà,
  pour qu'un flux piégé ou démesuré ne remplisse pas la mémoire. Plus le **journal** de chaque relevé
  automatique (heure, flux, état, nouveaux) dans *Journaux*.
- **Coupure en un clic** (D2) ; un flux en erreur répétée (plus de 10 relevés de suite) est mis en pause
  et signalé, plutôt que d'être réessayé sans fin.

## Étape 1 — Abonnements et « lu » par personne

**Intention :** chaque personne suit les veilles de son choix et a ses propres articles lus (D4, D5).

- Tables `veille_abonnements` (utilisateur, dossier, date) et `veille_lectures` (utilisateur, article),
  créées au démarrage (`database.py`). Reprise de l'ancien `lu` commun comme « lu » de chaque personne
  existante.
- Routes sous `/api/dossiers/` : `POST/DELETE /dossiers/{ref}/abonnement`, `GET /dossiers/veille/abonnements`.
  `PATCH` de l'article et la liste lisent et écrivent le « lu » **de la personne connectée**.
- Frontend : bouton « Suivre cette veille » / « Ne plus suivre » dans le panneau de veille d'un dossier.
- Tests : deux personnes, lu chez l'une et pas chez l'autre ; reprise de l'ancien « lu » ; un enfant ou
  une personne sans le module Dossiers reçoit un refus (403) ; routes figées (`routes_utilisateur.txt`,
  nombre de routes), modèles déclarés dans `models/__init__.py`.

**Acceptation :** deux comptes voient chacun leurs propres articles lus ; rien ne change pour qui ne
s'abonne pas ; suite complète verte.

## Étape 2 — Relevé automatique, autorisé et visible

**Intention :** les flux des dossiers autorisés sont relevés toutes les 6 heures, sans clic, avec un
interrupteur général et un journal (D2, D3).

- Colonne `releve_auto` (booléen, faux par défaut) sur le dossier ; réglages `veille_auto_active`
  (interrupteur général, faux par défaut) et `veille_auto_heures` (6).
- Boucle dans `services/scheduler/` (patron d'`echeances.py`), qui ne tourne que dans **un seul**
  processus (le backend en a deux : reprendre le verrou des autres boucles). Elle appelle
  `rafraichir_dossier` pour chaque dossier autorisé dont le dernier relevé date de plus de 6 h.
- Plafond de 5 Mo par réponse ; mise en pause d'un flux après 10 erreurs de suite ; une ligne de journal
  par relevé.
- *Demandes Mise à jour internet* : interrupteur général, liste des dossiers et des flux autorisés (adresse,
  dernier relevé, état). Dans le dossier : case « Relever automatiquement », réservée aux administrateurs.
- Tests : rien ne part si l'interrupteur est éteint ou la case décochée ; un dossier relevé il y a moins de
  6 h n'est pas relu ; plafond de taille ; pause après 10 erreurs (transport simulé, aucune vraie sortie).

**Acceptation :** interrupteur éteint = aucune requête ; allumé, seul un dossier coché est relevé ; chaque
relevé est visible dans *Journaux*.

## Étape 3 — Notification des abonnés

**Intention :** un relevé qui apporte du nouveau prévient chaque abonné, une fois, en résumé (D6).

- Type `veille_nouveautes` dans `TYPES` (`admin: False`, `defaut: True`). Après un relevé automatique,
  chaque abonné reçoit **une** notification par veille : le nombre d'articles nouveaux **qu'il n'a pas
  lus**, lien vers « Ma veille » filtrée sur cette veille.
- Rien n'est envoyé pour un relevé sans nouveauté ; les préférences, dont les heures de silence, sont
  respectées (`notifier.accepte`).
- Tests : deux abonnés, un non-abonné qui ne reçoit rien ; type coupé = rien ; relevé vide = rien ;
  liste figée des types non-admin (`test_notifier_cloche.py`).

**Acceptation :** seuls les abonnés sont prévenus, une seule fois par relevé et par veille.

## Étape 4 — Onglet « Ma veille »

**Intention :** lire en un seul endroit les articles de toutes mes veilles (D7).

- Route `GET /api/dossiers/veille/moi?veille=&non_lus=` : les articles de mes abonnements, du plus
  récent au plus ancien, avec le nom de la veille et du flux.
- Onglet « Ma veille » dans la page Dossiers : filtre par veille, compteur d'articles à lire, « Marquer
  lu », « Tout marquer lu » (sur le filtre en cours), « Garder » (promouvoir), lien vers l'article.
  Utilisable sur téléphone.
- Tests vitest de l'onglet (liste, filtre, marquer lu) ; test backend de la route (mes abonnements
  seulement).

**Acceptation :** un abonné à deux veilles voit les deux, filtrables, et le compteur suit ses lectures.

## Étape 5 — Les deux veilles, l'aide et la recette

**Intention :** mettre en service les deux veilles demandées, avec des flux **choisis par Thomas**.

- Je propose une liste de flux de départ pour chaque veille. Thomas la valide. Chaque adresse est
  essayée par un relevé **manuel confirmé** avant d'être retenue. Pistes, à vérifier à ce moment-là :
  - informatique : CERT-FR (alertes et avis de sécurité), ANSSI, presse informatique française ;
  - eau et assainissement : sources publiques du secteur (Eaufrance, OFB, ASTEE) et réglementation.
- Création des deux dossiers et de leurs flux depuis l'appli. On n'ajoute rien au pré-rempli, pour ne pas
  imposer ces veilles à une autre installation.
- Aide : une page wiki « Suivre une veille » (livre Matothèque › Utilisation), lien depuis l'onglet.
- Banc de bout en bout, avec un faux serveur de flux : abonnement, relevé automatique, notification,
  lecture.

**Acceptation :** deux veilles actives en prod, Thomas abonné ; une notification reçue après un relevé ;
aide publiée.

## Ce qui reste à Thomas

1. Valider D1 à D7, ou les corriger.
2. À l'étape 5 : choisir les flux de chaque veille, et dire qui d'autre s'abonne.
3. Allumer l'interrupteur général, puis cocher « Relever automatiquement » sur les deux dossiers.
