# Demande à la session lycostorrent — ouvrir Nouveautés, Découvrir et Veille à la clé d'API

> **Pour** : une session Claude ouverte sur le dépôt `lycostorrent-sf`.
> **De la part de** : Matothèque (dépôt GED-LOCAL), étape 7b du plan
> [`plan-integration-lycostorrent-seedmover.md`](plan-integration-lycostorrent-seedmover.md).
> **Rédigée le** 16/12/2026, d'après le code de lycostorrent lu à cette date (rien n'y a été modifié).

## Le contexte en quatre lignes

Matothèque (la GED de la maison, même LXC) est **cliente** de lycostorrent. Elle s'authentifie
**uniquement** par l'en-tête `X-Api-Key` = `LYCO_API_KEY` (décorateur `api_or_token` de
`app/lyco/api_auth.py`). Elle sait déjà chercher (`/api/lyco/search/*`), lister les trackers et les
clients, et **envoyer** (`POST /api/lyco/download`). Elle ne peut pas afficher les **Nouveautés**,
**Découvrir** ni la **Veille** : leurs routes sont en `@login_required`, donc refusées à la clé.

## Ce qui est demandé

### 1. Nouveautés et Découvrir : passer les routes JSON en `api_or_token`

Remplacer `@login_required` par `@api_or_token` (et `@json_api` → `@json_api(csrf=False)` si c'est la
forme déjà utilisée pour les routes à jeton, comme `/api/lyco/download`) sur :

| Route | Fichier |
|---|---|
| `GET /api/lyco/latest/<module_id>` | `app/lyco/blueprints/latest.py` |
| `GET /api/lyco/discover/<category>` | `app/lyco/blueprints/discover.py` |
| `GET /api/lyco/discover/torrents/<media_type>/<tmdb_id>` | idem |
| `GET /api/lyco/discover/detail/<media_type>/<tmdb_id>` | idem |

Plus une petite route pour savoir **quels modules** de Nouveautés sont actifs, aujourd'hui passés
seulement au gabarit HTML :

- `GET /api/lyco/latest/modules` → `{"modules": [{"id": "movies", "label": "Films", "media_type": "movie"}, …]}`
  (ce que rend `latest_mod.enabled_modules(db)`), en `api_or_token`. Attention à l'ordre des routes :
  `/latest/modules` ne doit pas être pris pour `<module_id>`.

**Pour envoyer un torrent des Nouveautés**, Matothèque n'a besoin d'aucune nouvelle route : elle relira
le groupe côté serveur et appellera `POST /api/lyco/download` avec le lien. Il faut seulement que
chaque torrent d'un groupe porte un **identifiant stable** (`guid`, comme dans la recherche) pour que
Matothèque le retrouve. Le dire s'il n'y en a pas.

### 2. Veille : des routes JSON de lecture et de validation

Aujourd'hui la Veille n'a que des pages HTML et des formulaires (`/veille/*`). Matothèque a besoin de
**voir** les veilles et leurs propositions, et de **valider** une proposition (D4 : Matothèque n'envoie
jamais tout seul, c'est Thomas qui clique). Routes demandées, toutes en `api_or_token` :

| Route | Rôle |
|---|---|
| `GET /api/lyco/veille/watches` | Les veilles, avec pour chacune `id, title, year, media_type, status, continuous, last_checked_at, matched_at, download_client_id` et ses dernières propositions : `id, matched_at, title, info_url, indexer, seeders, size, send_state`. |
| `POST /api/lyco/veille/match/<mid>/send` | Corps `{client_id, category?, tags?}` : envoie le lien de la proposition au client (même code que `_auto_send` / `/api/lyco/download`), puis passe `send_state` à `done`. Réponse `{"client": label}`. Renvoie 404 si la proposition n'existe pas et 409 si elle est déjà envoyée. |
| `POST /api/lyco/veille/<wid>/check` | Vérifier une veille maintenant (sort sur Internet : Matothèque le confirme avant). |
| `POST /api/lyco/veille/<wid>/pause` · `/resume` | Mettre en pause, reprendre. |

**Ne pas renvoyer le champ `download`** dans `GET …/watches` : comme le rappelle la docstring de
`match_torrent`, l'URL réelle peut porter la clé d'API de l'indexeur. Matothèque ne veut que des
identifiants, et l'envoi se fait côté lycostorrent par `…/match/<mid>/send`.

Création, modification et suppression d'une veille : **pas demandées**. Elles restent dans l'écran de
lycostorrent (Matothèque met un lien « Ouvrir lycostorrent »).

### 3. Contraintes à garder

- **Contenu adulte** : les réponses à la clé ne contiennent jamais de catégorie adulte, comme
  aujourd'hui pour la recherche (`cat == "adult"` seulement sur demande explicite). Matothèque refiltre
  de son côté (Torznab 6000-6999, libellés « xxx/adult ») par défense en profondeur.
- **Navigateur inchangé** : avec une session, le comportement et le CSRF restent ceux d'aujourd'hui. C'est
  ce que garantit déjà `api_or_token`.
- **Sans session ni clé** : 401 (pas de redirection vers `/login` sur ces routes JSON). Matothèque sait
  aussi lire une redirection vers `/login`.
- **Journal d'audit** : envoyer une proposition écrit une ligne `audit.log`, comme `lyco.download`.

### 4. Tests attendus côté lycostorrent

Pour chaque route ouverte :
- 200 avec `X-Api-Key` valide ;
- 401 sans clé ou avec une fausse clé ;
- 200 avec une session navigateur, CSRF exigé sur les POST.

Pour la Veille :
- `…/watches` ne contient aucun champ `download` ;
- `…/send` envoie le bon lien au client (plugin simulé), met `send_state` à `done`, puis refuse un second
  envoi (409).

## Une fois livré

Dire à Thomas la **version** de lycostorrent qui porte ces routes, et les éventuels changements de forme
par rapport à ce document. Matothèque codera alors les onglets **Nouveautés**, **Découvrir** et **Veille**
de sa page Téléchargements, sur le modèle de la Recherche : lecture par la clé, envoi par le serveur,
confirmation Internet, « Déjà dans Plex ».
