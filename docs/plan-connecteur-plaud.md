# Plan — Connecteur « PLAUD » : les réunions enregistrées arrivent dans la GED

> **État :** étapes 1 à 7 livrées en v1.326.0 (13/12/2026), avec les décisions recommandées C1 à C7.
> **Attend de Thomas :** une clé d'API OpenPlaud, saisie dans Paramètres › Intégrations › PLAUD, puis l'essai sur de vrais
> enregistrements. Tout a été vérifié contre un **faux** OpenPlaud : les deux points « à confirmer » ci-dessous le restent.

## Écarts avec le plan

- Réglages dans la table `plaud_connecteurs`, pas dans la config générale : la clé reste hors de `/api/system/config`.
- La liste d'OpenPlaud est relue en entier (100 fiches par requête), sans `updated_since` : c'est ce qui montre les
  suppressions. Seules les fiches changées sont relues en détail.
- Actions dans leur propre table `plaud_actions` : chacune a un état et une clé, donc ne revient pas.
- Écarter une action ne refait pas le document tout de suite : il suit à sa prochaine mise à jour.
- Voxtral attend 30 minutes (OpenPlaud transcrit souvent lui-même) et respecte la pause IA et la plage des lots.
- C6 : les tâches PLAUD n'utilisent que l'IA locale, mais une question posée à la main avec IA GECO y envoie les passages
  utiles, comme pour tout document.

## Besoin

Les enregistrements du boîtier PLAUD apparaissent dans Matothèque : titre, date, transcription, résumé, actions.
Ils sont cherchables comme un document, et une action devient une tâche d'un clic.

## Pourquoi passer par OpenPlaud

Le pilotage du boîtier en Bluetooth ([plan-menu-plaud.md](plan-menu-plaud.md)) est en pause depuis le 27/11/2026 : le
Bluetooth de PC-GAME ne voit pas le Note Pro. OpenPlaud, lui, tourne déjà sur PC-GAME et reçoit les enregistrements.
Vérifié le 13/12/2026 : la prod (`.83`) joint `http://192.168.42.130:3002` (réponse 401, il ne manque que la clé).

Ce connecteur n'empêche pas le pont Bluetooth : le jour où il marche, il devient une seconde source des mêmes réunions.

## L'API d'OpenPlaud (image `riffado` 0.6.4, relevée dans son code)

- `Authorization: Bearer op_…` : clé créée dans les réglages d'OpenPlaud, en lecture seule, révocable.
- `GET /api/v1/recordings?limit=1..100&updated_since=<iso>&has_transcription=true|false&cursor=…`, du plus récemment
  modifié au plus ancien. Chaque fiche : `id`, `title`, `recorded_at`, `updated_at`, `duration_ms`, `filesize_bytes`,
  `device {serial_number, name, model}`, `has_transcription`, `has_summary`, `links`.
- `GET /api/v1/recordings/{id}` ajoute `transcript`, `transcripts[]` (`source`, `language`, `text`, `provider`, `model`)
  et `summary {text, action_items[], key_points[]}`.
- `GET /api/v1/recordings/{id}/audio` : le son.
- 600 requêtes par minute et par clé ; au-delà, 429 avec `Retry-After`.
- **À confirmer à l'étape 1, avec la vraie clé** : le nom du champ qui porte le curseur suivant, et le contenu de
  `action_items`.

## Décisions (recommandations, à valider par Thomas)

| # | Sujet | Recommandation |
|---|---|---|
| C1 | Source | OpenPlaud seul en v1. Pas d'appel direct au cloud Plaud depuis Matothèque. |
| C2 | Transcription | Celle d'OpenPlaud faite en local si elle existe, sinon celle de Plaud. S'il n'y en a aucune, Voxtral transcrit (service déjà réglé dans Paramètres). |
| C3 | Son | Pas copié dans la GED : il reste dans OpenPlaud, écoutable depuis la fiche. |
| C4 | Qui voit | L'administrateur seul ; partage document par document avec « Partager avec… » (v1.321.0). |
| C5 | Actions | Proposées, jamais créées sans un clic. |
| C6 | IA | Locale par défaut. **Depuis la v1.327.0 (demande de Thomas, 13/12)** : « Transcrire maintenant » suit le bouton IA LOCAL \| IA GECO ; la transcription automatique reste locale. |
| C7 | Suppression | Un enregistrement supprimé dans OpenPlaud reste dans la GED, avec la mention « supprimé à la source ». |

## Étapes

### Étape 1 — Réglages et client OpenPlaud

- Réglages `openplaud_url` et `openplaud_cle` (chiffrée, jamais réaffichée), interrupteur `plaud_actif` ; carte dans
  Paramètres, thème **Intégrations**, avec « Tester ».
- `services/plaud/client.py` : `lister(depuis)`, `detail(id)`, `audio(id)` ; délais courts, respect de `Retry-After`,
  erreurs en français, pages suivies jusqu'au bout.
- Adresse du réseau local seulement (garde réseau existante) ; redirection refusée ; la clé n'est jamais journalisée.
- `/api/plaud/*` réservé à l'administrateur, interdit aux jetons d'automates.
- **Acceptation** : tests contre un faux OpenPlaud (401, 429, délai dépassé, 3 pages) ; adresse publique refusée ; clé
  absente de toute réponse et de tout journal.
- **Hors périmètre** : le Bluetooth et le pilotage du boîtier.

### Étape 2 — Données et synchronisation durable

- Table `plaud_enregistrements` : identifiant OpenPlaud (unique), titre, date, durée, appareil, `maj_source`, statut,
  document lié, résumé, points clés, actions (JSON), erreur. Migration 0022, reprise sans erreur si déjà jouée.
- Tâche durable `plaud_synchro` (classe io) : à la demande et toutes les 15 minutes, depuis la dernière date vue moins
  une marge ; l'état est en base, jamais en mémoire.
- OpenPlaud éteint (PC arrêté) : état « non joignable », pas d'erreur ni d'alerte.
- **Acceptation** : rejouer la synchro n'ajoute rien ; deux processus n'en lancent pas deux ; un titre modifié à la
  source met à jour la ligne ; migration jouée deux fois sur PostgreSQL.

### Étape 3 — Un document GED par enregistrement

- Document source `plaud`, catégorie « Réunion », daté du jour de l'enregistrement : résumé, points clés, actions et
  transcription, dans un PDF lisible. Même circuit que les notes reMarkable (`services/remarkable/notes.py`, `publier`).
- Texte indexé (plein texte et sémantique), au plus `TEXTE_MAX` caractères.
- Sans transcription : son téléchargé dans un fichier temporaire, transcrit par Voxtral (verrou GPU existant), effacé.
- Transcription changée à la source : le document est mis à jour, pas doublé.
- **Acceptation** : un enregistrement = exactement un document ; le fichier temporaire disparaît même en cas d'échec ;
  un compte utilisateur ne trouve pas le document tant qu'il n'est pas partagé.

### Étape 4 — Actions proposées en tâches

- Chaque action du résumé est affichée « à valider » ; « Créer la tâche » l'écrit dans la liste par défaut avec un lien
  vers le document. « Écarter » la retire.
- Une resynchronisation ne propose pas de nouveau une action déjà traitée.
- **Acceptation** : aucune tâche sans clic ; un double clic ne crée qu'une tâche ; une action écartée ne revient pas.

### Étape 5 — Écran « PLAUD »

- Entrée « PLAUD » dans le menu, sous REMARKABLE : liste (titre, date, durée, statut, recherche) et fiche avec résumé,
  points clés, actions, transcription, lecteur audio (servi par Matothèque, la clé reste au serveur).
- États vides et pannes expliqués : connecteur éteint, clé refusée, PC-GAME arrêté.
- **Acceptation** : aucun débordement à 360 px ; tout marche par `http://192.168.42.83:3003` ; aucune erreur dans la
  console.

### Étape 6 — Banc de bout en bout

- `scripts/e2e-plaud/lancer.sh` sur pile jetable : PostgreSQL, 2 processus API, worker, faux OpenPlaud, données fictives.
- Parcours : réglage → synchro → document trouvé par la recherche → action → tâche → mise à jour à la source.
- **Acceptation** : banc vert deux fois de suite ; il échoue si l'unicité des documents est retirée.

### Étape 7 — Documentation

- CHANGELOG avec les étapes applicatives, ROADMAP, `docs/api.md`, aide `docs/aide/plaud.md` (où créer la clé, ce qui est
  copié, qui voit quoi).
- **Acceptation** : chaque route est dans `docs/api.md` ; l'aide ne contient ni clé ni vrai nom.

Puis livraison par `/livrer`, et constat de Thomas sur un vrai enregistrement.

## Risques

| Risque | Parade |
|---|---|
| OpenPlaud change son API (0.5 → 0.6 l'a déjà fait évoluer) | Version épinglée ; réponse inattendue = message clair, rien n'est écrasé |
| Réunion confidentielle | Visible de l'administrateur seul ; jamais envoyée hors du réseau |
| Transcription fausse | Le son reste écoutable depuis la fiche |
| PC-GAME arrêté | Synchro reportée, documents déjà reçus toujours lisibles |
