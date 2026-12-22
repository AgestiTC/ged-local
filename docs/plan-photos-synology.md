# Plan — Photos : lien vers Synology Photos, et rangement dans les bons dossiers

> **État :** terminé (22/12/2026). Recommandations P1 à P6 validées par Thomas le 21/12/2026. Étape 1 livrée en v1.359.0, étape 2 en v1.361.0, étape 3 en v1.363.0, étape 4 en v1.366.0, étape 5 en v1.367.0. Fait suite à
> [plan-metadonnees-en-masse.md](plan-metadonnees-en-masse.md), dont l'étape 7 (renommer les photos) est abandonnée.

## Cible

Synology Photos reste l'outil des photos. Matothèque les retrouve, y mène, et propose de ranger celles qui traînent ailleurs :

| Photos | Dossier | Dans Synology Photos |
|---|---|---|
| communes (famille, sorties, voyages) | partage `photo` | espace partagé |
| de Thomas | `homes/Tom/Photos` | espace personnel de Thomas |
| de Marie-Laure | `homes/MLB/Photos` | espace personnel de Marie-Laure |

Le nom du fichier est gardé. Une photo déjà dans un de ces trois dossiers **n'est jamais déplacée** : elle peut être dans un album.

## Ce qu'on sait (mesuré en prod le 21/12/2026, lecture seule ; JPEG et HEIC)

| Endroit | Images | dont date de l'appareil connue | |
|---|---|---|---|
| `photo` | 2 556 | 2 269 | en place |
| `homes/Tom/Photos` | 55 576 | 680 (lecture à finir) | en place |
| `homes/MLB/Photos` | 260 | 248 | en place |
| `homes/Tom`, ailleurs | environ 39 250 | 1 475 | **à trier** : beaucoup d'images de travail et de sites web |
| `homes/MLB/ML` | 941 | 579 | **à trier** (« 2024-10 Canada », « Album Morgane et Alexis ») |
| `homes/tclement/0-Trier-hdd-1TB` | 11 154 | 0 (jamais lues) | **à trier** |
| `Partage-Nas-Mato` | 1 348 | 460 | **à trier** |

- Une image n'est pas forcément une photo : logos, scans et images de sites ne doivent pas aller dans Synology Photos.
- Un lot ne sait déplacer que **dans un même emplacement**. `homes/Tom/…` → `homes/Tom/Photos` marche déjà ;
  `homes` → `photo` change de partage et reste à coder.
- `homes/MLB` n'est pas déclaré dans le Rangement, et `svc-rangement` n'a que la lecture sur `photo`.
- **L'empreinte d'une image cataloguée est celle de son chemin et de sa taille, pas de son contenu** (104 501 images sur
  116 735 le 21/12) : elle ne trouve pas les doublons. L'étape 2 compare la taille et la seconde de prise de vue ; les étapes 3
  et 4 doivent comparer les **contenus** avant d'écarter une photo (P6).
- L'adresse d'une photo précise dans Synology Photos contient un numéro interne que Matothèque ne connaît pas.

## Décisions — validées le 21/12/2026

| # | Question | Choix | Autre choix |
|---|---|---|---|
| P1 | Où mène le lien ? | **À l'accueil de Synology Photos**, avec le dossier de la photo affiché et copiable à côté | La photo exacte : il faudrait un compte du NAS et son API non documentée |
| P2 | Quelle adresse ? | **Un réglage**, saisi par Thomas (l'adresse change entre la maison et l'extérieur) | — |
| P3 | Qu'est-ce qu'une « photo » à ranger ? | **Un appareil a écrit la date de prise de vue** ; le reste n'est pas proposé | Toutes les images : trop de logos et de scans |
| P4 | À qui est la photo ? | **Au compte où elle se trouve** ; « commune » se choisit par dossier. Pas de reconnaissance des visages | Tout proposer en commun |
| P5 | Unité de rangement | **Le dossier entier**, nom gardé (« 2024-10 Canada »), pour ne pas éclater un évènement ; les photos isolées vont dans `AAAA/AAAA-MM` | Photo par photo |
| P6 | Photo déjà présente à destination (même contenu) ? | **Signalée comme doublon**, pas déplacée | Une seconde copie |

## Étapes

- [x] **1. Le lien** *(21/12/2026, v1.359.0)*. Réglage « Adresse de Synology Photos » (*Paramètres*). « Ouvrir Synology Photos » sur la fiche d'une photo qui
  est dans l'un des trois dossiers, dans la GED quand les résultats contiennent des photos, et dans le cartouche Métadonnées.
  Pas de réglage, pas de lien.
- [x] **2. Repérer les photos à ranger** *(21/12/2026, v1.361.0)*. *Rangement › Photos* : dossier par dossier, nombre, dates, lieux,
  doublons probables, autres images du dossier. Lecture seule. La liste se remplit avec la lecture de nuit.
- [x] **3. Ranger dans son propre dossier** *(21/12/2026, v1.363.0)*. Pour le dossier affiché : *Thomas*, *Marie-Laure*,
  *Photos communes* ou *Laisser ici* (table `photos_decisions`, héritée par les sous-dossiers). « Préparer » en tire des
  propositions validées du plan (`par = "photos"`), photo par photo ; le lot de Rangement (aperçu limité au dossier affiché et à
  l'origine « photos », annulation) les range. Les doublons probables restent en place. Marche quand le compte est un
  emplacement déclaré et que la cible y est (`homes/Tom` → `homes/Tom/Photos`) ; sinon la décision attend (emplacement à
  déclarer, ou étape 4).
- [x] **4. Ranger d'un compte ou d'un partage à l'autre** *(22/12/2026, v1.366.0)*. Quand le départ ET l'arrivée sont des
  emplacements déclarés (`homes/tclement` → `homes/Tom/Photos`, n'importe quel compte → `photo`, `homes/Tom` → `homes/MLB/Photos`),
  « Préparer » donne à la proposition l'adresse `smb://` d'arrivée, et le lot (`transferts_smb`) : **copie** la photo, la
  **relit** depuis le NAS et compare son empreinte SHA-256 à l'original, puis seulement **déplace l'original** dans
  `DOUBLON-MATOTEQUE/<son chemin>` à la racine de son emplacement (quarantaine, déjà ignorée par l'inventaire et par l'onglet).
  Rien n'est supprimé. Copie différente, écriture refusée ou coupure : l'original reste. Un nom pris à l'arrivée (sans casse)
  donne `_(2)` : une écriture SMB écraserait. La fiche GED suit la copie. Journal : `rangement_copie` + `rangement`.
  **Annuler** remet l'original, puis met la copie de côté (corbeille DSM `#recycle` de son partage si elle existe — Synology
  Photos indexe tout `photo` —, sinon quarantaine), seulement si l'original est revenu. Vider la quarantaine reste un geste
  de Thomas.
- [x] **5. Aide** *(22/12/2026, v1.367.0)*. Page du wiki « Retrouver ses photos par date et par lieu » complétée d'une
  partie 6, « Ranger ses photos dans Synology Photos » (texte source `docs/aide/photos-dates-lieux.md`), et renvoi depuis
  la page « Rangement ». L'onglet *Rangement › Photos* y mène par « Comment ça marche ? ».

**À faire par Thomas, pour les étapes concernées :** l'adresse de Synology Photos (1) ; droit d'écriture de `svc-rangement` sur
`homes/MLB` (3), puis sur `photo` (4) seulement.

## Garde-fous

- Rien ne bouge sans un lot validé par Thomas dans l'application.
- Essai de l'étape 3 sur **un petit dossier** d'abord : vérifier que Synology Photos l'affiche, et à la bonne personne (le fichier
  déplacé doit rester lisible par le compte concerné).
- Les sauvegardes de téléphone (`MobileBackup`) ne sont jamais touchées : le téléphone renverrait ses photos.
