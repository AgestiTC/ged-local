# Plan — Intégrer « lycostorrent » et « SeedMover » à Matothèque

> **État :** proposé le 15/12/2026, **décisions D1 à D7 à valider par Thomas** avant toute ligne de code.
> Modèle suivi : [plan-integration-rangement-mails.md](plan-integration-rangement-mails.md) (le code
> est **porté** dans `backend/` et `frontend/`, les dépôts d'origine sont archivés à la fin).

## Les deux applis aujourd'hui

| | **lycostorrent-sf** (v0.73.1, 09/10/2026) | **SeedMover** (v0.10.0, 08/10/2026) |
|---|---|---|
| Rôle | Chercher des films, séries, émissions et musique sur les indexeurs ; **Nouveautés** et **Découvrir** (TMDB, Deezer) ; **Veille** de titres ; envoi au client torrent ; index Plex anti-doublon ; flux RSS ; API pour music-release | Gestionnaire de fichiers à **deux panneaux** + **file de copie** entre connexions (SFTP, FTP/FTPS, dossier local) ; **règles de récupération automatique** avec rangement (`flat`, `movie_by_letter`, `series_episodic`, `music_artist_album`, sinon `_à_trier`) |
| Code métier | ~8 500 lignes Python (`app/lyco`, 50 fichiers), ~4 000 lignes HTML/JS vanilla, 284 tests métier | ~3 900 lignes Python, 1 700 lignes JS, ~249 tests métier |
| Base | SQLite, 10 migrations (`lyco_connection`, `lyco_indexer`, `lyco_watch`, `lyco_watch_match`, `lyco_cache`, `lyco_plex_item`…) | SQLite, 1 migration (`connections`, `transfers`, `auto_download_rules`, `auto_download_seen`, `user_prefs`) |
| Sorties | Jackett/Prowlarr/Torznab, sites des trackers (`.torrent`), qBittorrent/Transmission, TMDB, Deezer, Plex, Discord/Telegram | Seedbox en SFTP/FTP/FTPS |
| Secrets | `runtime.env` **en clair** (chmod 600) | `connections/<id>.env` **en clair** (chmod 600) |
| Tâches de fond | Veille (h:07 et h:37), cache Nouveautés, synchro Plex ; recherches dans des **threads en mémoire** | File de transferts (1 à la fois, **sans reprise**), interrogation des sources toutes les 60 s |
| Hébergement | LXC 102, port 5002, Dockge | NAS Synology, port 8780, Dockge |

**Le circuit réel passe par les fichiers :** lycostorrent envoie au client torrent de la seedbox, puis SeedMover
récupère le dossier terminé et le range sur le NAS. Les deux applis ne s'appellent pas.
`lycostorrent` (v0.78.0, AgestiTC) est **arrêté** depuis le 09/10/2026 ; son Replay TV et ses podcasts ne
sont **pas** dans ce plan. `seedmover-sf` est l'ancêtre de SeedMover : ignoré.

## Décisions à valider (D1 à D7)

| # | Sujet | Recommandation | Autre choix possible |
|---|---|---|---|
| D1 | **Porter ou piloter** | **Porter** les deux dans Matothèque (comme Rangement) ; une seule appli, une seule connexion, des secrets chiffrés | Garder les deux applis et faire de Matothèque un **client** de leur API (moins de travail, mais deux secrets en clair et deux applis à suivre) |
| D2 | **Ordre** | **SeedMover d'abord** (plus petit, se branche sur Rangement et le NAS), lycostorrent ensuite | Les deux en parallèle |
| D3 | **Sorties Internet** | Chaque connexion (seedbox, indexeur, client, TMDB, Deezer, Plex, notifieur) est **déclarée et confirmée à l'ajout** dans *Demandes Mise à jour internet*, comme les boîtes mail. Les tâches planifiées n'utilisent que les connexions confirmées, et on peut les couper | Confirmer **chaque** recherche et chaque rafraîchissement (sûr, mais lourd à l'usage) |
| D4 | **Envoi automatique au client torrent** par la Veille | **Coupé par défaut** : la Veille **propose**, Thomas clique « Envoyer ». Envoi automatique seulement si Thomas l'allume veille par veille | Garder l'envoi automatique actuel |
| D5 | **Destination des copies** | **Partage SMB du NAS** (pas de montage) ; le rangement passe par `services/rangement/deplacements.py` et le **plan de classement** (films, séries, musique déjà rangés par Rangement) au lieu des 4 stratégies fixes | Garder les 4 stratégies de SeedMover telles quelles |
| D6 | **Plex** | Un **seul** index Plex : celui de Matothèque (musique d'après Plex), étendu aux films et séries ; l'index `lyco_plex_*` n'est pas repris | Garder deux index |
| D7 | **Ce qui n'est pas repris** | Pas l'API pour music-release ni le flux RSS **tant que music-release n'est pas confirmé utilisé** ; contenu adulte **masqué par défaut**, comme aujourd'hui | Tout reprendre |

Questions à Thomas qui ne sont pas des choix techniques :

- le dépôt `taverne/guigui/lycostorrent-sf` est sur une autre forge : **qui le maintient** ? Le porter dans
  Matothèque le sort du socle Flask commun ;
- SeedMover tourne-t-il encore sur le NAS (port 8780), et avec quelle seedbox ?

## Points de vigilance transverses

- **100 % local** : aucune tâche de fond ne sort sans connexion confirmée (D3). Le garde anti-SSRF de
  lycostorrent (`netguard.py`) est porté tel quel pour les `.torrent` téléchargés côté serveur.
- **Secrets chiffrés** avec `services/crypto.py` (Fernet), jamais rendus par l'API (masqués `***`),
  jamais écrits dans les journaux.
- **État en base, jamais en mémoire** (uvicorn `--workers 2`) : recherches, transferts et veilles passent
  par le **worker durable** (`job_worker`). Les threads en mémoire de lycostorrent et le leader SQLite de
  SeedMover disparaissent.
- **Reprise des transferts** : SeedMover recommence un fichier de zéro après un redémarrage ; on reprend
  à partir des octets déjà écrits quand le protocole le permet (SFTP, FTP `REST`).
- **Contexte non sécurisé (HTTP LAN)** : `copierTexte()` et `uuid()`, jamais `navigator.clipboard` ni
  `crypto.randomUUID`.
- **Paramètres par thème** : les nouvelles sections vont dans **Intégrations** (connexions) et
  **Documents** (règles de rangement des téléchargements).
- **Dev ne déplace jamais de vrais fichiers** : fausse seedbox et faux indexeur pour les tests.

## Schéma des modules (proposé)

```text
backend/models/
├── telechargements.py   tl_connexions, tl_transferts, tl_regles, tl_vus
└── medias_recherche.py  mr_connexions, mr_indexeurs, mr_categories, mr_filtres,
                         mr_veilles, mr_veille_resultats, mr_cache
backend/services/
├── telechargements/
│   ├── fs/              interface commune + sftp.py (paramiko, empreinte d'hôte mémorisée),
│   │                    ftp.py (FTP/FTPS), smb.py (via smb_service)
│   ├── transferts.py    file durable, reprise, annulation, progression en base
│   ├── regles.py        règles, déjà-vus, essai à blanc
│   └── placement.py     porté de SeedMover, branché sur le plan de classement
└── medias_recherche/
    ├── indexeurs/       jackett, prowlarr, torznab
    ├── clients/         qbittorrent, transmission
    ├── metadonnees/     tmdb, deezer
    ├── netguard.py      garde anti-SSRF
    ├── analyse_release.py · recherche.py · nouveautes.py · veille.py
frontend/src/pages/  TelechargementsPage.tsx · RechercheMediasPage.tsx
```

## Étapes

### Étape 1 — Cadrage : valider D1 à D7
Thomas tranche les décisions ci-dessus et répond aux deux questions. Le plan est corrigé en conséquence.
*Hors champ : tout code.*

### Étape 2 — SeedMover : données et connexions
Tables `tl_*`, connexions seedbox (SFTP, FTP/FTPS) avec secrets chiffrés, bouton « Tester », déclaration
dans *Demandes Mise à jour internet* à l'ajout (D3). Section **Intégrations › Téléchargements**.

### Étape 3 — SeedMover : systèmes de fichiers
Interface commune (lister, lire par blocs, écrire par blocs, créer un dossier, renommer, supprimer) et
ses trois greffons : SFTP, FTP/FTPS, SMB du NAS. Tests sur une fausse seedbox.

### Étape 4 — SeedMover : file de transferts durable
Jobs `telechargement` dans le worker : un transfert à la fois, reprise après redémarrage, pause,
annulation (copie partielle retirée), progression lue en base par l'écran.

### Étape 5 — SeedMover : règles de récupération et rangement
Règles (source, filtre sur le nom, tailles, destination, conduite si le fichier existe), « déjà vus »,
essai à blanc, « lancer maintenant ». Le rangement passe par le plan de classement (D5).

### Étape 6 — SeedMover : écran Téléchargements
Double panneau React (un seul sur téléphone), file, historique, règles. Remplace l'interface JS vanilla.

### Étape 7 — lycostorrent : connexions et garde réseau
Tables `mr_*`, connexions indexeurs, clients, TMDB, Deezer, notifieurs, secrets chiffrés, `netguard.py`
porté, déclaration de chaque connexion (D3). Section **Intégrations › Recherche de médias**.

### Étape 8 — lycostorrent : recherche multi-indexeurs
Recherche en job durable, analyse des noms de release (qualité, codec, audio, langue), filtres par
catégorie et tracker, contenu adulte masqué par défaut (D7), résultats paginés.

### Étape 9 — lycostorrent : envoi au client torrent
Envoi sur clic vers qBittorrent ou Transmission (catégories et tags). Le dossier terminé du client
devient une **source** de règle SeedMover : le circuit recherche → seedbox → NAS se fait dans une appli.

### Étape 10 — lycostorrent : Nouveautés et Découvrir
Cache en base, enrichissement TMDB et Deezer, marque « déjà possédé » d'après l'index Plex de
Matothèque (D6). Reprend l'idée de la ROADMAP « envoyer une liste de films et séries » (16/11/2026).

### Étape 11 — lycostorrent : Veille
Vérifications planifiées sur connexions confirmées, propositions à valider, envoi automatique seulement
si allumé pour la veille (D4), notification par la cloche de Matothèque.

### Étape 12 — lycostorrent : écran Recherche de médias
Pages React Recherche, Nouveautés, Découvrir, Veille.

### Étape 13 — Reprise des données
Import des deux bases SQLite (connexions, règles, veilles, historique). Les secrets sont **ressaisis**
par Thomas, ou importés et chiffrés aussitôt, jamais copiés en clair dans Matothèque.

### Étape 14 — Recette et aide
Parcours de bout en bout sur une pile jetable (fausse seedbox, faux indexeur, faux client torrent),
aide utilisateur (`docs/aide/telechargements.md`, `docs/aide/recherche-medias.md`) à publier au wiki.

### Étape 15 — Bascule et arrêt des deux applis
Après l'essai de Thomas : arrêt de lycostorrent-sf (LXC 102, port 5002) et de SeedMover (NAS, port
8780), archivage des dépôts. Comme l'étape 12 de Rangement, **rien ne s'arrête sans l'accord de Thomas**.
