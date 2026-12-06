# Plan — Rangement : ranger la musique par artiste et album
> **État :** validé par Thomas et livré le 06/12/2026 (v1.309.0) : *Rangement › Plan de classement › Musique*. Reste : Thomas accepte et range, par lots.

## Constat (comptages en base, 06/12/2026)

| Zone | Pistes | Étiquettes artiste + album | Remarque |
|---|---|---|---|
| `music/Musiques` | 13 731 | 12 329 (90 %) | 290 dossiers de 1er niveau : genres, artistes, « A ranger »… |
| `music/` (racine) | 141 | 51 | toutes déjà présentes à l'identique dans `Musiques` |
| `homes/tclement/0-Trier-hdd-1TB` | 5 465 | 5 360 | 5 361 déjà présentes à l'identique dans `Musiques` (54 Go) |
| `homes/Tom` | 411 | 348 | dispersées (anciens disques, sauvegardes de logiciels) |
| `music/Livres Audio` | 23 114 | 17 666 | autre logique (auteur / titre) : HORS de ce plan |

Les étiquettes sont déjà en base (`documents.tika_metadata` : `xmpDM:artist`, `xmpDM:albumArtist`, `xmpDM:album`,
`xmpDM:trackNumber`, `dc:title`) : ni relecture des fichiers, ni Internet, ni IA pour l'essentiel.
« Artiste de l'album » ne manque que sur la moitié des pistes ; un album à plus de 3 artistes = compilation (58 albums).

## Cible

```
music/Musiques/Pink Floyd/The Wall (1979)/01 - In the Flesh.mp3
music/Musiques/Compilations/Les 100 titres cultes/01 - Artiste - Titre.flac
music/Musiques/_A identifier/…            ← sans étiquettes suffisantes
```

Le genre reste une étiquette, pas un dossier : un artiste en traverse plusieurs, et Plex filtre déjà par genre.

## Étapes

1. **Copies d'abord** : proposer la mise à l'écart des copies identiques (`0-Trier-hdd-1TB`, racine de `music`).
   Quarantaine, jamais d'effacement direct.
2. **Proposer** : par DOSSIER d'album (pas piste par piste), calculer artiste / album depuis les étiquettes, unifier les
   orthographes (« Beatles » / « The Beatles »), reconnaître les compilations. Écran comme les sagas : accepter / ignorer.
3. **Ranger** : lots de Rangement existants (aperçu, déplacement SMB, annulation). Thomas valide chaque lot. Pochettes
   et fichiers joints suivent l'album.
4. **Le reste (environ 10 %)** : nom du fichier et du dossier, puis IA locale la nuit ; toujours en proposition.

## Décisions 🧑‍⚖️

| # | Question | Recommandation |
|---|---|---|
| D1 | Structure | Artiste / Album (Année) |
| D2 | Dossiers personnels (« Favoris », « Nostalgie »…) | les garder tels quels au début ; plus tard, des listes de lecture |
| D3 | Copies identiques | quarantaine, en gardant l'exemplaire de `music/Musiques` |
| D4 | Renommer les pistes « 01 - Titre » | **fait le 06/12/2026 (v1.310.0)** : d'abord les dossiers, puis *Titres des morceaux (Plex)* ; Plex passe aussi avant les étiquettes |
