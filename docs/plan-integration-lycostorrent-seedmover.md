# Plan — Piloter « SeedMover » et « lycostorrent » depuis Matothèque

> **État :** terminé côté code — décisions D1 à D7 **validées par Thomas le 16/12/2026** ; étapes 1 à 8 livrées (v1.336.0 → v1.347.0, recette v1.346.0) ; en prod, lycostorrent et SeedMover connectés le 22/12/2026 (jeton d'API) ; reste à Thomas le premier envoi réel. Changement sur D1 :
> **Matothèque est cliente** des deux applis (elle les pilote par leur API) au lieu de reprendre leur code.
> Ordre : **SeedMover d'abord**. Le déplacement éventuel des deux applis (« les passer » ailleurs) est
> traité par Thomas directement avec les sessions de ces applis : hors de ce plan.

## Les deux applis aujourd'hui

| | **lycostorrent-sf** | **SeedMover** |
|---|---|---|
| Rôle | Chercher sur les indexeurs ; **Nouveautés**, **Découvrir** (TMDB, Deezer) ; **Veille** ; envoi au client torrent de la seedbox ; index Plex anti-doublon | Gestionnaire de fichiers à deux panneaux + **file de copie** (SFTP, FTP/FTPS, local) ; **règles de récupération** automatiques avec rangement |
| Adresse (constat du 16/12) | `http://192.168.42.83:5002` (LXC 102, à côté de Matothèque) | `http://192.168.42.83:8780` (LXC 102 ; n'est plus sur le NAS) |
| Connexion | compte + mot de passe, session Flask | compte + mot de passe, session Flask, **jeton anti-CSRF** sur toute écriture, **5 connexions par minute au plus** |

**Le circuit réel passe par les fichiers :** lycostorrent envoie au client torrent de la seedbox, puis
SeedMover récupère le dossier terminé et le range sur le NAS. Les deux applis ne s'appellent pas.

## Décisions (validées le 16/12/2026)

| # | Sujet | Décision |
|---|---|---|
| D1 | Porter ou piloter | **Piloter** : Matothèque est **cliente** de l'API des deux applis, qui continuent de tourner. Leur code n'est pas repris |
| D2 | Ordre | **SeedMover d'abord**, lycostorrent ensuite |
| D3 | Sorties Internet | Matothèque ne parle qu'aux deux applis, **sur le LAN** : rien ne sort d'elle. Mais une action qui fait sortir une appli (lancer une règle, rechercher sur les indexeurs, envoyer au client torrent) passe par la **confirmation Internet** habituelle de Matothèque. La relève périodique ne fait que **lire** l'état des applis |
| D4 | Envoi automatique par la Veille | **Coupé par défaut** ; Matothèque montre les propositions, Thomas clique « Envoyer » |
| D5 | Destination des copies | En mode client, le rangement reste celui de SeedMover. À la création ou la modification d'une règle depuis Matothèque, la **destination est choisie dans le plan de classement** du Rangement (films, séries, musique) plutôt que tapée à la main |
| D6 | Plex | lycostorrent garde son index. Matothèque marque « déjà possédé » d'après **son** index Plex, sans en créer un second chez elle |
| D7 | Ce qui n'est pas repris | Ni l'API pour music-release ni le flux RSS ; contenu adulte **masqué par défaut** dans les écrans de Matothèque |

## Ce qui est demandé aux applis (via leurs sessions, par Thomas)

- **Un jeton d'API** (en-tête `Authorization: Bearer …`) pour un client machine, sans CSRF ni limite de
  connexion. **En attendant**, Matothèque se connecte comme un navigateur (formulaire `/login`, cookie de
  session, jeton CSRF lu dans la page) et **réutilise** sa session : elle ne se reconnecte qu'après un 401.
  Demande rédigée le 22/12/2026, prête à donner à une session SeedMover :
  [`demande-seedmover-jeton-api.md`](demande-seedmover-jeton-api.md).
- Plus tard, si utile : une route « transferts depuis telle date » pour ne pas relire tout l'historique.

## Points de vigilance

- **Secrets chiffrés** (`services/crypto.py`) : mot de passe ou jeton de chaque appli, jamais rendus par
  l'API de Matothèque (`***`), jamais journalisés. Réglages réservés à l'**administrateur**.
- **Le cookie de session de l'appli est gardé en base, chiffré**, pas en mémoire : le backend tourne en
  `--workers 2` et le worker est un autre processus ; sans cela, chaque processus se reconnecterait et
  la limite de 5 connexions par minute serait vite atteinte.
- **Appli injoignable** : écran lisible (« SeedMover ne répond pas »), jamais une page blanche ; la
  relève périodique note l'échec et n'insiste pas.
- **Contexte non sécurisé (HTTP LAN)** : `copierTexte()` et `uuid()`, jamais les API modernes en direct.
- **Paramètres par thème** : section **Intégrations › Téléchargements** (puis **› Recherche de médias**).
- **Tests sans les vraies applis** : un faux SeedMover reproduit login, CSRF et 401.

## Schéma des modules

```text
backend/services/telechargements/
├── client.py        connexion à SeedMover (jeton ou session + CSRF), relance après 401, erreurs claires
├── reglages.py      adresse, compte, secret chiffré, session gardée en base
└── releve.py        relève périodique : transferts finis ou en échec → cloche
backend/routers/telechargements.py   /api/telechargements/* (réservé à l'admin)
frontend/src/pages/TelechargementsPage.tsx · components/telechargements/*
(lycostorrent, plus tard : services/medias_recherche/ sur le même modèle)
```

## Étapes

### Étape 1 — Cadrage
**Fait le 16/12/2026** : D1 à D7 tranchées (D1 = cliente), plan réécrit.

### Étape 2 — SeedMover : connexion
Réglages (adresse, compte, mot de passe ou jeton, chiffrés), client HTTP (jeton si fourni, sinon session
+ CSRF gardée en base, reconnexion après 401), bouton **Tester** (version de SeedMover). Section
**Intégrations › Téléchargements**.

### Étape 3 — SeedMover : écran Téléchargements (lecture)
Page **Téléchargements** : file en cours (progression), historique, règles de récupération, connexions de
SeedMover (sans leurs secrets). Rafraîchissement régulier. Lien « Ouvrir SeedMover » pour le reste.

### Étape 4 — SeedMover : actions
Pause et reprise de la file, annulation d'un transfert, activer ou couper une règle, **essai à blanc** et
**lancer maintenant** (confirmation Internet, D3), création et modification d'une règle avec la
destination choisie dans le plan de classement (D5).

### Étape 5 — SeedMover : relève et cloche
Job de relève (lecture seule, toutes les 5 min) : un transfert terminé ou en échec arrive dans la cloche
de Matothèque, une seule fois.

### Étape 6 — lycostorrent : connexion et recherche
Même client que l'étape 2 ; recherche multi-indexeurs depuis Matothèque (confirmation Internet), adulte
masqué (D7), « déjà possédé » d'après l'index Plex de Matothèque (D6).

**Fait le 16/12/2026 (v1.344.0).** Constats et choix :
- lycostorrent accepte déjà une **clé d'API** (`X-Api-Key` = `LYCO_API_KEY` de son environnement) : pas de
  CSRF ni de limite de connexion. Matothèque n'utilise **que** cette clé (pas de repli sur la session :
  `/login` peut exiger la double authentification). **Tester** lit `/api/lyco/trackers` (la route de version
  de lycostorrent exige une session).
- Recherche en deux temps (`/api/lyco/search/start` puis `/results`) : la clé de recherche est celle de
  lycostorrent, le navigateur la relit toutes les 2 s (rien en mémoire chez Matothèque).
- **Adulte** : catégorie refusée (422), résultats Torznab 6000-6999 ou libellés « xxx/adult » retirés, aucune
  option à l'écran.
- **Liens** : seuls les `magnet:` vont au navigateur (les URL d'indexeur peuvent porter leur `apikey`) ;
  l'étape 7 enverra côté serveur, à partir de la clé de recherche et du `guid`.
- **« Déjà dans Plex » (D6)** : Matothèque n'avait pas d'index Plex stocké. Un **cache de titres** (films :
  titre normalisé + année ; séries : titre) est rafraîchi par le worker (planificateur `plex_titres`, au plus
  toutes les 6 h, un seul processus à la fois) ; la recherche ne lit jamais Plex. Séries : badge « Série dans
  Plex » (la saison n'est pas vérifiée).

### Étape 7 — lycostorrent : envoi, Nouveautés, Veille
Envoi au client torrent sur clic ; Nouveautés et Découvrir ; Veille avec propositions à valider, envoi
automatique coupé par défaut (D4).

- **7a — Envoi : fait (16/12/2026, v1.345.0).** `POST /api/medias/envoi {cle, guid, client_id, categorie?}` :
  le serveur relit la recherche chez lycostorrent, retrouve le résultat par `guid`, refuse l'adulte, puis
  appelle `POST /api/lyco/download`. Le lien (magnet ou adresse d'indexeur) ne passe jamais par le navigateur.
  Confirmation Internet (D3) avant l'envoi. Une recherche de plus de 15 min a expiré chez lycostorrent (410).
- **7b — Nouveautés, Découvrir, Veille : fait (19/12/2026, v1.347.0)** après lycostorrent 0.74.0 (routes ouvertes à la clé, déployée le 17/12). Identifiant d'envoi = sha256(indexeur|guid), repli empreinte du lien ; 409 si ambigu ; affiches non relayées (sortie Internet) ; fiche Découvrir confirmée. Historique : Leurs routes
  (`/api/lyco/latest/…`, `/api/lyco/discover/…`, `/veille/…`) n'acceptent que la session navigateur
  (`@login_required`), pas la clé d'API. À demander à la session lycostorrent (via Thomas) : les ouvrir en
  `api_or_token`, et pour la Veille ajouter des routes JSON de lecture des propositions et de validation.
  Demande rédigée, prête à donner à une session lycostorrent : [`demande-lycostorrent-etape-7b.md`](demande-lycostorrent-etape-7b.md).

### Étape 8 — Recette et aide
Pile jetable avec faux SeedMover et faux lycostorrent ; aide `docs/aide/telechargements.md` à publier au
wiki. Essai réel par Thomas sur ses deux applis.

**Recette faite le 16/12/2026 (v1.346.0)** : `bash scripts/e2e-telechargements/lancer.sh` — pile jetable
(PostgreSQL éphémère, API en 2 processus + worker réel), faux SeedMover (login, CSRF, 401, limite de
connexions) et faux lycostorrent (`X-Api-Key`, recherche, envoi) : **56 contrôles verts**, aucun défaut trouvé
dans Matothèque. Aide `docs/aide/telechargements.md` publiée au wiki. **Essai réel validé par Thomas le 23/12/2026** (recherche, envoi au client, confirmation de sortie Internet) : plan terminé.
