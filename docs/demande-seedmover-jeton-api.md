# Demande à la session SeedMover — un jeton d'API pour Matothèque

> **Pour** : une session Claude ouverte sur le dépôt de SeedMover.
> **De la part de** : Matothèque (dépôt GED-LOCAL), plan
> [`plan-integration-lycostorrent-seedmover.md`](plan-integration-lycostorrent-seedmover.md), étape 8.
> **Rédigée le** 22/12/2026, d'après ce que le client de Matothèque appelle aujourd'hui
> (`backend/services/telechargements/`). **Le code de SeedMover n'a pas été relu pour cette demande** :
> les noms de fichiers et de décorateurs sont à choisir par la session SeedMover.

## Le contexte en quatre lignes

Matothèque (la GED de la maison, même LXC) est **cliente** de SeedMover (`http://192.168.42.83:8780`,
0.11.2 au 22/12/2026). Faute de jeton, elle se connecte **comme un navigateur** : formulaire `/login`
avec le jeton CSRF lu dans la page, cookie de session gardé chiffré en base, jeton CSRF de la session
relu dans `<meta name="csrf-token">` et envoyé en `X-CSRF-Token` sur toute écriture. C'est fragile
(mise en page de `/login`, 5 connexions par minute, mot de passe d'un compte stocké chez Matothèque).
lycostorrent a déjà réglé la question avec une clé d'API (`X-Api-Key`).

## Ce qui est demandé

### 1. Un jeton d'API pour un client machine

- En-tête attendu : **`Authorization: Bearer <jeton>`**. C'est la forme que Matothèque envoie déjà en mode
  « jeton » (codé et testé de son côté, proposé dans son écran de réglages) : rien à changer chez elle.
  Si SeedMover préfère un autre en-tête (par exemple `X-Api-Key`, comme lycostorrent), le dire : Matothèque
  s'adaptera.
- Avec un jeton valide : **pas de session, pas de CSRF, pas de limite « 5 connexions par minute »** (il n'y
  a plus de connexion). Une limite de débit raisonnable sur les appels reste bienvenue.
- Le jeton se **génère, se régénère et se révoque** dans l'écran de SeedMover (Paramètres), réservé à
  l'administrateur. Il est **montré une seule fois** à la création et gardé **haché** (ou chiffré), jamais
  en clair ; il n'apparaît dans aucun journal.
- Comparaison à **temps constant**. Sans jeton, ou avec un jeton faux ou révoqué : **401** en JSON
  (`{"ok": false, "error": …}`), pas de redirection vers `/login`.
- Le **SSO** et la connexion par mot de passe du navigateur ne changent pas.

### 2. Les routes à ouvrir au jeton

Ce sont exactement celles que Matothèque appelle aujourd'hui avec sa session. L'enveloppe
`{"ok": true, "data": …}` / `{"ok": false, "error": …}` est conservée.

| Route | Usage côté Matothèque |
|---|---|
| `GET /api/version` | bouton « Tester » |
| `GET /api/connections` | noms des connexions, destinations possibles d'une règle |
| `GET /api/queue` | file des transferts, état « en pause » |
| `GET /api/history?limit=…` | historique, et relève toutes les 5 minutes (cloche) |
| `GET /api/auto-download/rules` | liste des règles |
| `GET /api/auto-download/strategies` | choix proposés à la création d'une règle |
| `POST /api/transfer/pause` | pause / reprise de la file |
| `POST /api/transfer/<id>/cancel` | annuler un transfert |
| `POST /api/auto-download/rules` | créer une règle |
| `PUT /api/auto-download/rules/<id>` | modifier une règle, l'activer ou l'arrêter |
| `DELETE /api/auto-download/rules/<id>` | supprimer une règle |
| `POST /api/auto-download/rules/<id>/dry-run` | essai à blanc |
| `POST /api/auto-download/rules/<id>/run-now` | lancer maintenant |

Si la liste des routes réelles diffère (nom, méthode), le dire plutôt que d'ajouter des alias.

### 3. Portée du jeton (au choix de la session SeedMover)

Le plus simple : un jeton qui a les **droits de l'administrateur sur ces routes seulement**. Rien d'autre
n'est demandé : ni la gestion des comptes, ni les réglages de SeedMover, ni la création ou la
modification des connexions (seedbox, NAS), ni leurs secrets. Si SeedMover sait distinguer **lecture** et
**écriture**, deux portées suffisent ; Matothèque a besoin des deux.

### 4. Contraintes à garder

- **Journal d'audit** : chaque écriture faite par jeton y est inscrite, avec une origine reconnaissable
  (« jeton d'API », nom du jeton), comme une action faite à l'écran.
- **Navigateur inchangé** : avec une session, le comportement et le CSRF restent ceux d'aujourd'hui.
- **Réseau local** : Matothèque n'appelle SeedMover que sur le LAN, en HTTP ; le jeton ne sort jamais du
  réseau de la maison.

### 5. Tests attendus côté SeedMover

Pour chaque route ouverte :
- 200 avec un jeton valide, **sans** cookie ni `X-CSRF-Token`, y compris sur les écritures ;
- 401 sans jeton, avec un jeton faux, et avec un jeton **révoqué** ;
- comportement inchangé avec une session navigateur (CSRF exigé sur les écritures).

Et pour le jeton lui-même : il n'est rendu qu'une fois, n'est pas lisible en base, ne figure dans aucun
journal, et une régénération invalide l'ancien.

## Plus tard, si utile (pas demandé maintenant)

Une route « transferts terminés depuis telle date ou tel identifiant », pour que la relève de 5 minutes
ne relise pas les 100 derniers transferts à chaque passage.

## Une fois livré

Dire à Thomas la **version** de SeedMover qui porte le jeton, **où le générer**, et les éventuels écarts
par rapport à ce document. Côté Matothèque, il n'y aura rien à coder si l'en-tête est
`Authorization: Bearer` : Thomas choisira « Jeton d'API » dans Paramètres › Intégrations › Téléchargements,
collera le jeton, puis « Enregistrer » et « Tester ». Le compte et le mot de passe saisis auparavant
seront alors oubliés par Matothèque.
