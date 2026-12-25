# Plan — Menu « PLAUD » : enregistrer une réunion, recevoir le rapport (27/11/2026)

> Côté Matothèque. Le côté Voxtral (pont Bluetooth `plaud-bridge`, proxy `/v1/jobs`, n8n) est
> décrit dans `O:\Github\voxtral\docs\plan\plaud-ble-local.md` et réalisé par la session Voxtral.
> **Statut : abandonné le 25/12/2026 par Thomas** — la récupération par le cloud de Plaud (Riffado, [plan-connecteur-plaud.md](plan-connecteur-plaud.md)) lui suffit. Ancien statut : proposé, pas encore validé (voir « Décisions »). Rien n'est codé avant
> le succès de l'**étape P0** (essai Bluetooth sur le vrai boîtier).

## Objectif

En réunion :
- démarrer et arrêter l'enregistrement du boîtier PLAUD depuis Matothèque ;
- suivre la transcription ;
- trouver à la fin un **rapport de réunion** rangé dans la GED, dont les **actions** deviennent
  des tâches après validation.

Tout est local : le boîtier parle en Bluetooth au pont, et le pont au proxy Voxtral. Matothèque
ne parle qu'au pont et au proxy, sur le réseau local.

```
Matothèque (menu PLAUD) ──► plaud-bridge ──BLE──► boîtier PLAUD
   Démarrer / Arrêter ───► POST /record/start · /record/stop
   État du boîtier ──────► GET /device
   Réglages du pont ─────► GET /scan · GET/PUT /config
   Suivi ────────────────► proxy GET /v1/jobs?depuis=… · GET /v1/jobs/{id}
   Rapport ◄───────────── JSON structuré + PDF → document GED « Réunion » + tâches proposées
```

## Décisions

| # | Sujet | Proposition | Statut |
|---|---|---|---|
| P-1 | Source des enregistrements | Le boîtier par le pont Bluetooth. Le micro du navigateur (voie A, HTTPS) est le secours. | proposé |
| P-2 | Recevoir le rapport | Matothèque **interroge** le proxy (worker, état en base). Aucun appel entrant : pas de route ouverte sans session. | proposé |
| P-3 | Forme | PDF et JSON structuré ; un document GED par réunion (catégorie « Réunion ») ; actions = **tâches proposées**, créées seulement après validation. | proposé |
| P-4 | Authentification | Jeton Bearer vers le pont et vers le proxy, chiffrés en base (Fernet) comme les autres secrets. | proposé |
| P-5 | Réglages du pont | Écran **PLAUD › Réglages**, qui passe par `/scan` et `/config` du pont. Les secrets du pont (jeton de liaison, identité de chiffrement) sont **écrits** mais jamais relus : le pont répond `defini: true`. Matothèque ne les garde pas. | demandé par Thomas |
| P-6 | IA | Le résumé vient de Voxtral et n8n (LLM local via AIGUILLEUR). Matothèque n'appelle aucune IA en plus, et rien ne part vers GECO. | proposé |
| P-7 | Paramètres Matothèque | Une carte « PLAUD — pont Bluetooth » au thème **Intégrations** : adresse et jeton du pont, adresse et jeton du proxy (repris de « Transcription audio » si c'est le même). | proposé |

## Contrats d'API — acceptés par la session Voxtral le 27/11/2026

> Repris à l'identique dans `O:\Github\voxtral\docs\plan\plaud-ble-local.md`, section 6. Jobs du proxy
> gardés au moins 7 jours, en SQLite (ils survivent à un redémarrage).

### Pont `plaud-bridge`

Toutes les routes exigent `Authorization: Bearer …`.

- `GET /device` → `{connecte, modele, serie, batterie, espace_libre, enregistre, depuis, firmware}`.
- `POST /record/start` → `{ok, recording_id}`.
- `POST /record/stop` → `{ok, recording_id, job_id|null}` (le `job_id` est présent si la synchronisation automatique part).
- Codes d'erreur : **409** si le boîtier est occupé (application du téléphone connectée), **503** s'il est hors de portée.
- `GET /scan` → `[{adresse, nom, serie, modele, rssi}]`.
- `GET /config` → réglages, avec les secrets sous la forme `{defini: bool}` seulement.
- `PUT /config` → n'écrit que les champs envoyés ; un secret vide n'efface rien.
- `GET /probe` → diagnostic sans effet de bord.

### Proxy Voxtral, transcription en arrière-plan

`GET /v1/jobs/{id}` renvoie :

| Champ | Contenu |
|---|---|
| `job_id`, `statut` | `en_file`, `transcription`, `rapport`, `termine` ou `erreur` |
| `progression` | `{morceaux_faits, morceaux_total}` |
| `source`, `recording_id`, `ref_externe` | `ref_externe` est renvoyé tel quel (l'id de réunion Matothèque) |
| `debut_enregistrement`, `duree_s`, `langue` | |
| `texte` | transcription avec les intervenants |
| `rapport` | `{titre, resume, participants[], sujets[], actions[{texte, responsable, echeance}]}` |
| `pdf` | URL servie **par le proxy** (`GET /v1/jobs/{id}/pdf`) ; Matothèque, sur le LXC, ne lit pas `C:\…` |
| `erreur`, `cree_le`, `maj_le` | |

À ajouter côté proxy :
- `GET /v1/jobs?depuis=<iso>&source=plaud-ble` : les jobs lancés par la **synchronisation
  automatique** du pont, que Matothèque n'a pas demandés, doivent aussi apparaître ;
- une conservation d'au moins 7 jours.

## Étapes

### P0 — Faisabilité Bluetooth (Voxtral + Thomas, rien côté Matothèque)
> **27/11/2026 au soir — en pause à la demande de Thomas.** Boîtier = **Note Pro**, firmware 1.8.1
> (chiffrement géré par les outils existants : voie BLE toujours faisable). Blocage : la recherche BLE de
> PC-GAME (Intel AX211) ne voit rien. Pistes : réglage Windows, pilote, clé USB BT 5, ou pont sur un
> **Raspberry Pi Linux** (recommandé par Voxtral → pare-feu .83 → Pi). P1 à P5 attendent.

1. Thomas relève le n° de série du boîtier.
2. La session Voxtral déroule son étape 0 : scan, jeton de liaison, téléchargement, START/STOP.
- **Acceptation** : un enregistrement démarré et arrêté depuis le pont arrive transcrit au proxy.
  Si l'essai échoue, on passe à la voie A (étape P5) seule.

### P1 — Réglages et clients (backend)
- `runtime_config` : `plaud_bridge_url` et `plaud_bridge_jeton` (chiffré), `voxtral_jobs_url` et `voxtral_jobs_jeton` (chiffré) ; carte de Paramètres au thème Intégrations, avec un bouton « Tester ».
- `services/plaud/bridge.py` : `device`, `demarrer`, `arreter`, `scan`, `lire_config`, `ecrire_config`, `probe` (httpx, délais courts, erreurs en français, transport remplaçable pour les tests).
- `services/plaud/jobs.py` : `job(id)`, `jobs(depuis)`, `pdf(id)`.
- Contrôle d'accès : `/api/plaud/*` ouvert aux UTILISATEURS et **interdit aux jetons d'automates** ; réglages du pont réservés à l'administrateur.
- **Acceptation** : tests contre un faux pont et un faux proxy ; pont injoignable → message, pas d'exception ; aucun secret du pont relu.

### P2 — Réunions et suivi (backend, état en base)
- Table `reunions` : id, utilisateur_id, titre, source (`plaud-ble` ou `navigateur`), recording_id, job_id, statut, progression, debut, duree_s, texte, rapport (JSON), document_id, erreur, timestamps. Elle est unique par (source, recording_id).
- Job durable `plaud_suivi` (classe io) :
  - il interroge `GET /v1/jobs?depuis=…` (découverte) puis chaque job en cours ;
  - le rythme est de 15 s pendant qu'une réunion est active, 5 min sinon ;
  - il s'arrête quand le statut est final.
- Démarrer ou arrêter crée ou complète la réunion ; un job découvert sans réunion en crée une.
- **Acceptation** : deux processus API (`--workers 2`) voient le même état ; un job déjà vu n'est pas réimporté.

### P3 — Rapport dans la GED et tâches proposées
- Quand le job est `termine` :
  - le PDF est importé comme document (source `plaud`, catégorie « Réunion ») ;
  - le JSON va dans les métadonnées ;
  - la transcription est indexée pour la recherche.
- Participants ↔ contacts : rapprochement par nom ou adresse (comme les participants d'agenda, v1.252).
- Actions : listées « à valider ». « Créer la tâche » écrit dans la liste de tâches par défaut (D6), avec l'échéance proposée.
- **Acceptation** :
  - un rapport crée exactement un document ;
  - une action ne devient tâche que par un clic ;
  - un rapport sans action ne crée rien.

### P4 — Écran « PLAUD »
- Entrée « Réunions » dans le menu, avec deux onglets.
- **En direct** :
  - état du boîtier (batterie, enregistrement en cours depuis…) ;
  - gros boutons Démarrer / Arrêter ;
  - réunions en cours avec leur progression.
- **Réunions** : la liste, avec le résumé, le PDF, la transcription et les actions à valider.
- **Réglages** :
  - choix du boîtier par `/scan` ;
  - jeton de liaison et identité de chiffrement (champs à écriture seule, saisie ou import de fichier) ;
  - adresse et jeton du proxy ;
  - synchronisation automatique (oui/non, intervalle) ;
  - suppression sur le boîtier après envoi (oui/non) ;
  - langue, diarisation, vocabulaire métier.
  - Le modèle du boîtier est affiché, déduit du n° de série.
- **Acceptation** :
  - scénario complet contre un faux pont et un faux proxy, sans erreur dans la console ;
  - en HTTP (`http://192.168.42.83:3003`), rien ne casse (aucune API réservée au contexte sécurisé).

### P5 — Voie A : micro du navigateur (secours)
- Seulement si `window.isSecureContext` (route HTTPS). Sinon, `<input type="file" accept="audio/*" capture>`.
- MediaRecorder → envoi → `POST /v1/jobs` (source `ged`, `ref_externe` = id de la réunion) → même suivi qu'en P2.
- **Acceptation** :
  - un enregistrement de 30 s, données fictives, aboutit à un rapport ;
  - en HTTP, le bouton propose l'enregistreur du système au lieu de planter.

### P6 — Livraison
- CHANGELOG avec les étapes applicatives : adresses et jetons, choix du boîtier, règle de pare-feu `.83 → pont`.
- Déploiement vérifié, constat réel par Thomas lors d'une vraie réunion.

## Risques

| Risque | Parade |
|---|---|
| Firmware mis à jour → protocole cassé | Bloquer les mises à jour automatiques du boîtier ; la voie A reste disponible |
| Application du téléphone connectée (une seule liaison Bluetooth) | Le pont répond 409, l'écran dit « fermez l'application Plaud » |
| Pont sur une autre machine que le LXC | Règle de pare-feu dédiée, jeton obligatoire, LAN seulement |
| Réunion confidentielle | Aucun envoi vers GECO ; document créé avec les droits de la personne qui enregistre |
