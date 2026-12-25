# Veille — récupérer les enregistrements PLAUD sans le cloud de Plaud

> **Close le 25/12/2026 par Thomas** : la récupération par le cloud de Plaud (Riffado) lui suffit ; l'essai
> `plaude-hla` n'est pas prévu. Ouverte le 19/12/2026 à sa demande. Les flux de veille créés dans Matothèque restent
> en place tant qu'il ne les retire pas.
> Lié à : [plan-connecteur-plaud.md](plan-connecteur-plaud.md) (en service) et
> [plan-menu-plaud.md](plan-menu-plaud.md) (pont Bluetooth, en pause depuis le 27/11/2026).

## Ce qui est vérifié (19/12/2026)

**OpenPlaud passe bien par le cloud de Plaud.** Constaté dans le code du conteneur qui tourne sur PC-GAME
(`ghcr.io/riffado/riffado:0.6.4`, projet renommé Riffado) :
- il appelle `https://api.plaud.ai` et ses variantes régionales (`api-euc1`, `api-apse1`…) avec un jeton
  `Bearer` du compte Plaud ;
- `/device/list` donne les boîtiers, `/file/temp-url/<id>` donne une adresse de téléchargement du son ;
- sa synchronisation automatique (`BACKGROUND_SYNC_ENABLED`, toutes les heures chez nous) relit donc le cloud ;
- aucun code Bluetooth trouvé : OpenPlaud ne parle jamais au boîtier.

Conséquence : chaque réunion passe aujourd'hui par les serveurs de Plaud **avant** d'arriver chez nous. Le
« 100 % local » de Matothèque est vrai à partir d'OpenPlaud, pas en amont. La transcription, elle, reste
locale (Voxtral).

**Pourquoi pas le Bluetooth aujourd'hui** : le Bluetooth de PC-GAME ne voit pas le Note Pro (constat du
27/11/2026, cause du gel du pont `plaud-bridge`).

## Ce qui existe ailleurs (premier relevé, 19/12/2026, NON vérifié chez nous)

**Offre officielle de Plaud** (docs.plaud.ai) :
- SDK embarqués iOS et Android, pour connecter une appli à un boîtier (bêta en mai 2026, puis v1.0.14) ;
- API REST pour partenaires (jetons, transcription), sur contrat, tarif « à venir ».
- **Aucune API pour lire son propre compte** : Plaud la dit « en développement », avec une inscription pour
  être prévenu. C'est le point à surveiller en premier.

**Projets libres qui lisent le Note Pro en Bluetooth (protocole retrouvé par rétro-ingénierie)** :
- `plaude-archiver` : protocole du Note Pro documenté (balayage, déverrouillage, échange chiffré, liste,
  téléchargement, déchiffrement en Ogg Opus). **Le compte Plaud reste nécessaire une première fois** pour
  obtenir les clés du boîtier ; ensuite, les transferts se font en Bluetooth.
- `plaude-hla` : paquet Python et outil Go pour un **PC Linux**. C'est la piste la plus proche de notre
  installation (un pont sur Linux plutôt que sous Windows).
- `OpenPlod`, `plaud-bridge`, `plaudlocal` : applis macOS ou iPhone. Elles montrent que le transfert
  direct marche, mais ne servent pas chez nous.

**Prudence** : ces projets ont un ou deux auteurs, et le protocole dépend du firmware du boîtier (une mise
à jour peut tout casser). Leur usage peut aller contre les conditions de Plaud : à lire avant de s'en servir.

## Ce qu'on surveille

1. **Une API officielle pour son propre compte** chez Plaud, ou un mode d'export local.
2. **`plaude-hla` et `plaude-archiver`** : support Linux stable, compatibilité avec le firmware de notre
   Note Pro, et surtout la question de la première clé (peut-on s'en passer, ou la garder une fois pour toutes).
3. **Riffado (ex-OpenPlaud)** : un changement d'API Plaud qui casserait la synchronisation, ou l'arrivée
   d'une source Bluetooth.
4. **Le Bluetooth de PC-GAME** : une clé USB Bluetooth récente, ou un petit appareil Linux près des réunions,
   pourrait débloquer le pont. À tester avant tout code (étape P0 du plan du menu PLAUD).

## Flux suivis

À ajouter dans un Dossier « Veille PLAUD » de Matothèque (Dossiers › Veille). Le relevé des flux sort sur
Internet et se confirme donc à l'écran, comme toute veille.

| Sujet | Flux |
|---|---|
| Riffado (ex-OpenPlaud), versions | `https://github.com/riffado/riffado/releases.atom` |
| plaude-archiver, versions | `https://github.com/roopen219/plaude-archiver/releases.atom` |
| plaude-archiver, changements | `https://github.com/roopen219/plaude-archiver/commits.atom` |
| plaude-hla, changements | `https://github.com/hardware-liberation-army/plaude-hla/commits.atom` |
| SDK officiel Plaud, journal | page `https://docs.plaud.ai/plaud-embedded/changelog` (sans flux : à relire à la main) |
| Plateforme développeur Plaud | page `https://www.plaud.ai/pages/developer-platform` (sans flux : à relire à la main) |

## Décision à prendre (Thomas)

Rien ne change tant qu'aucune piste n'est **essayée sur notre boîtier**. Le premier essai utile coûte peu,
sans toucher à Matothèque : `plaude-hla` sur un PC Linux avec un Bluetooth récent, pour lister les
enregistrements du Note Pro. S'il réussit, le plan du menu PLAUD reprend à son étape P0 (pont local), et
OpenPlaud devient une source de secours.

## Sources du premier relevé

- [plaude-archiver (roopen219)](https://github.com/roopen219/plaude-archiver) et son
  [protocole du Note Pro](https://github.com/roopen219/plaude-archiver/blob/main/PLAUD_NOTE_PRO_PROTOCOL.md)
- [plaude-hla](https://github.com/hardware-liberation-army/plaude-hla)
- [OpenPlod](https://github.com/devmera/OpenPlod) · [plaud-bridge](https://github.com/byescaleira/plaud-bridge) ·
  [plaudlocal](https://github.com/scottsanchez/plaudlocal)
- [Plateforme développeur Plaud](https://www.plaud.ai/pages/developer-platform) ·
  [docs.plaud.ai — vue d'ensemble de l'API](https://docs.plaud.ai/api_guide/api_intro/overview) ·
  [journal du SDK embarqué](https://docs.plaud.ai/plaud-embedded/changelog)
- [Versions de Riffado](https://newreleases.io/project/github/riffado/riffado/release/v0.5.4)
