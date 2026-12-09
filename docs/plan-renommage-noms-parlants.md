# Plan — Renommer les médias avec des noms parlants
> **État :** ✅ livré en **v1.312.0** (09/12/2026), étapes 1 à 5. Deux écarts assumés : le dossier d'un
> film et sa vidéo se renomment en **deux temps** (dossier d'abord, vidéo au calcul suivant — un même lot
> casserait le chemin de la vidéo) ; un nom pas sûr n'a pas de ligne grisée, il est **compté** dans le compte
> rendu de la tâche. Code : `services/rangement/noms.py`, `noms_parlants.py`, tâche `plan_noms_parlants`.

> Demande de Thomas (24/11/2026), **pour plus tard** : plus de mots durs (« MULTI », « TRUEFRENCH »,
> « FullBlu-Ray », « x264 », « DTS-HD », les points…) dans les noms de fichiers. **Seulement le nom** de
> l'œuvre, pour les films, dessins animés, épisodes de séries, spectacles…
>
> Exemple vu dans *Rangement › Plan* : `Dessins Animes/Zootopie.2016.MULTI.TRUEFRENCH.FullBlu-Ray.x264.DTS-HD.iso`
> est proposé « déjà rangé » (confiance 100 %) — bien placé, mais son nom reste illisible.
> Attendu : `Zootopie (2016).iso`.

## Ce qui existe déjà (ne pas refaire)

- `services/rangement/nommage.py` **constate** les noms sales (étiquettes techniques, points) par
  catégorie — formats Plex : films `Titre (Année)`, épisodes `Série - S01E01 - Titre`. Ne renomme rien.
- `services/rangement/series.py` : `nettoyer_titre`, `_MARQUEURS` (titre arrêté au premier marqueur).
- Épisodes : renommage d'après Plex déjà livré (v1.187.0, `nouveau_nom` sur `PlanProposition`),
  validable par série (v1.188.0). **Le chantier porte donc sur tout ce qui n'est pas un épisode.**
- Deux listes d'étiquettes divergentes (`series._MARQUEURS`, `nommage._ETIQUETTES`) ; aucune ne connaît
  `FullBlu-Ray`, `DTS-HD`, `iso`/`full`, `custom`…

## Principes

- **Proposer, jamais renommer seul** : une proposition `nouveau_nom` comme les épisodes ; Thomas valide
  et range lui-même (« Ranger ce lot », annulable).
- **100 % local** : titre officiel par Plex (LAN) si l'œuvre y est, sinon nettoyage par règles, l'IA
  locale seulement en dernier recours. Aucune base en ligne.
- Un nom dont on n'est pas sûr (titre vide, année douteuse) n'est **pas** proposé.

## Étapes

### Étape 1 — Une seule liste d'étiquettes et un nettoyeur de nom de « release »
Fonction pure `titre_parlant(nom) -> (titre, annee | None)` dans un module partagé, utilisée par
`series.py` et `nommage.py`. Liste unique enrichie (`fullbluray`, `full`, `dts-hd`, `dtshd`, `ma`,
`truehd`, `atmos`, `custom`, `iso`, groupes de fin `-XXX`…). Tests : Zootopie → « Zootopie », 2016 ;
« 22.11.63 » intact ; titre contenant une année (« 1917 ») ; nom déjà propre inchangé.

### Étape 2 — Propositions de renommage pour films, dessins animés, spectacles
Dans le calcul du plan (`plan.py`) : pour une vidéo d'une rubrique Films / Dessins animés / Spectacles
(catégories de `nommage.py`, à étendre), si le nom n'est pas au format choisi, poser `nouveau_nom`
= `Titre (Année).ext` — **y compris quand l'élément est « déjà rangé »** (cas de la capture). Une
décision humaine existante est gardée. **Le dossier d'un film** (pack au nom de téléchargement, ex.
`Zootopie.2016.MULTI…-GRP/`) **est renommé lui aussi** : `Zootopie (2016)/` — décision de Thomas du
24/11/2026. Même mécanisme que le renommage proposé d'un dossier de série (v1.190.0) : une proposition
pour le dossier, et le fichier qu'il contient garde son propre renommage ; les deux se valident ensemble.
Un dossier qui contient plusieurs œuvres (collection, « Films 2016 ») n'est PAS renommé.

### Étape 3 — Titre officiel par Plex quand il existe
`plex.py` sait déjà relier un fichier à son élément Plex : prendre titre + année de Plex en priorité
(accents, majuscules justes), le nettoyage de l'étape 1 sinon. Tests avec un Plex simulé.

### Étape 4 — Écran : voir et valider les renommages
*Rangement › Plan* : « Renommer en `Zootopie (2016).iso` » sur la ligne, filtre « Renommages », validation
en bloc par rubrique (comme « Valider les N renommages » des séries). Grisé avec la raison quand aucun
nom sûr n'a été trouvé.

### Étape 5 — Documentation
CHANGELOG, ROADMAP, page d'aide du wiki (Rangement › renommages).

**Hors champ** : renommer sans validation ; interroger une base en ligne (TMDB…) ; convertir les `.iso`.
