# Plan — Rangement : cartouche « Métadonnées », remplir en masse (années, lieux…)

> **État :** en cours. Décisions D1 à D6 validées par Thomas le 21/12/2026 (recommandations gardées). Étapes 1 et 2
> livrées en v1.351.1, étape 3 en v1.352.0, étape 4 en v1.353.0, étape 5 en v1.355.0, étape 6 en v1.356.0, étape 8 en v1.356.1. Reste l'étape 7.

## Cible

Dans *Rangement › Plan*, à côté des renommages, un cartouche qui suit le champ « Limiter au dossier » :

```
┌ Métadonnées — « Photos/2019 Bretagne » ─────────── 412 photos · 38 documents ┐
│              connues   proposées   inconnues                                 │
│  Année         310         64          38     [Valider les 64]  [Voir]       │
│  Lieu           41        120         251     [Valider les 120] [Voir]       │
│  Évènement       0        450           0     [Valider les 450] [Voir]       │
│                                                                              │
│  [Lire les photos]   [Remplir en masse…]                 Dernier lot [Annuler]│
└──────────────────────────────────────────────────────────────────────────────┘
```

*(Les nombres de la maquette sont fictifs.)*

**Remplir en masse…** : on choisit les champs à poser (année ou date, lieu, évènement, étiquettes, personnes),
puis « remplir les vides » (par défaut) ou « remplacer ». Un aperçu montre avant → après, et le lot s'annule d'un clic.
La portée est le dossier affiché, ou les fichiers cochés dans « Voir ».

## Ce que la GED sait aujourd'hui (mesuré en prod le 21/12/2026, lecture seule)

| Constat | Nombre |
|---|---|
| Images présentes dans la GED | environ 142 900, dont 105 000 dans `homes/Tom` et 31 300 dans `homes/tclement` |
| Images dont les métadonnées ont été lues | environ 12 100 (8 %) |
| Images seulement « cataloguées » : nom et taille, rien d'autre | environ 130 800, dont 104 400 JPEG ou HEIC |
| Images dans un dossier dont le nom contient une année | environ 51 500 (36 %) |
| Images dont le nom contient une date complète | environ 24 000 (17 %) |

Sur un échantillon de 831 photos déjà lues : 54 % portent une date de prise de vue, 10 % une position GPS.
Les photos cataloguées peuvent être différentes : l'étape 2 le mesurera avant d'aller plus loin.

**Conséquence :** il faut d'abord lire l'en-tête des photos. L'année se remplira largement toute seule ; le lieu, non :
il viendra surtout des dossiers et de la saisie en masse.

## D'où vient chaque valeur

La première source qui répond gagne. La source est gardée et affichée ; une valeur saisie à la main n'est jamais écrasée.

| Champ | Sources, de la plus sûre à la moins sûre | Traitement |
|---|---|---|
| **Année / date** | 1. prise de vue (EXIF) · 2. date dans le nom du fichier · 3. année dans le nom du dossier | 1 posée d'office (D2), 2 et 3 proposées |
| **Lieu** | 1. position GPS → commune · 2. photos voisines (même dossier, moins de 2 h d'écart) · 3. commune dans le nom du dossier | 1 posée d'office (D2), 2 et 3 proposées |
| **Évènement** | nom du dossier nettoyé (« 2019 Bretagne » → « Bretagne ») | proposé |
| **Documents : année** | date lue dans le texte (`noms_documents.dates_du_texte`) | proposée ; `annee_fiscale` n'est pas touchée |

- La **date du fichier** ne sert jamais seule : une copie la change. Elle est montrée comme indice.
- Une date EXIF impossible (avant 1990, dans le futur, 1er janvier à minuit) ou contraire à l'année du dossier n'est pas
  posée : elle est « à vérifier ».
- **Pas de lieu deviné par l'IA** à partir de l'image : les modèles de vision inventent quand ils ne savent pas.

## Décisions — validées le 21/12/2026

| # | Question | Choix | Autre choix |
|---|---|---|---|
| D1 | Où écrire ? | **Dans la base seulement** : les originaux restent intacts | Aussi dans le fichier (EXIF) : visible dans les autres logiciels, mais chaque photo change d'empreinte et repart en indexation et en sauvegarde |
| D2 | Faut-il valider l'EXIF et le GPS ? | **Non, posés d'office** : c'est l'appareil qui l'a écrit. Tout le reste se valide | Tout valider |
| D3 | Précision du lieu | **Commune et pays** ; la position exacte reste en base, montrée sur la fiche seulement | Adresse exacte |
| D4 | Trouver la commune | **Hors ligne**, avec une liste de communes embarquée (GeoNames ; contours officiels pour la France, voir l'étape 5) : aucune position ne sort de la maison | Service internet : écarté |
| D5 | Renommer les photos ensuite ? | **Oui, en option** : `2019-07-14 Quiberon - IMG_1234.jpg`, numéro d'origine gardé, par les lots existants | Ne jamais renommer |
| D6 | Par où commencer ? | **`photo`** (2 557 images, presque toutes déjà lues), puis `homes/Tom` | `homes/Tom` directement |

> **À confirmer avant D5 :** si Synology Photos utilise ces dossiers, renommer peut défaire des albums. À essayer sur un
> petit dossier d'abord.

## Étapes

Chaque étape est livrable seule.

- [x] **1. Socle** *(21/12/2026)*. Table `documents_infos` (une ligne par fiche : date et précision, lieu, position, évènement, avec la
  source et l'état de chacun) et table des lots, pour annuler. À part de `metadonnees_ia` : une photo cataloguée n'a pas
  de fiche IA, et en créer une la ferait passer pour enrichie. Règles pures et tests. Accès par personne (RLS) identique
  à celui du document. Code : `models/document_infos.py`, `services/rangement/infos_documents.py`.
  **Essai des règles sur les 112 537 JPEG et HEIC de la prod** (lecture seule, rien d'écrit) : date posée pour 4 080,
  proposée pour 54 334 (nom 22 511, dossier 31 823), à vérifier pour 168, inconnue pour 53 955. Évènement proposé pour
  19 677 photos, 403 noms différents.
- [x] **2. Lire les photos** *(21/12/2026, v1.351.1)*. Chaque nuit à 02:30 (3 h au plus, 60 000 photos au plus), JPEG et HEIC
  seulement. Les photos déjà lues par Tika viennent de `tika_metadata`, sans toucher au NAS ; une copie reçoit ainsi la date
  et la position de son original. Les autres : le début du fichier par SMB, le partage `photo` en premier. Ni Tika, ni IA,
  ni GPU. Code : `services/rangement/entete_photo.py`, `services/rangement/lecture_photos.py`. Réglages (pas encore à
  l'écran) : `photos_lecture_heure`, `photos_lecture_plafond` (0 = coupé).
  **Essai sur 650 vraies photos de `homes`** (rien d'écrit) : HEIC, 150 sur 150 avec date et 104 avec position ; JPEG, 261 sur
  500 avec date et 42 avec position. 59 Ko et 0,034 s par photo : environ 6 Go et 1 h pour les 104 400 photos.
  Ignorés : les partages `music` et `video` (pochettes, affiches), et les formats RAW, TIFF et PNG.
- [x] **3. Cartouche** *(21/12/2026, v1.352.0)*. Dans *Rangement › Plan*, sous « Limiter au dossier » : comptes par champ, « Voir »
  dossier par dossier, valider ou refuser un dossier ou tout, annuler le dernier lot, « Lire maintenant ». La date des
  documents vient du nom, sinon du texte, sinon du dossier (une date de naissance n'est jamais retenue) ; elle est
  toujours **proposée**. Code : `services/rangement/cartouche_infos.py`, `routers/inventaire_infos.py`.
  Une valeur changée depuis un lot est gardée quand on annule ce lot.
  **Limite** : le cartouche ne montre que les emplacements déclarés. Le partage `photo` et `homes/tclement` n'en sont pas.
- [x] **4. Remplir en masse** *(21/12/2026, v1.353.0)*. « Remplir en masse… » pour le dossier affiché, « Corriger… » pour une
  ligne de « Voir ». Date (2019, 07/2019 ou 14/07/2019), commune et pays, évènement, étiquettes, personnes. Aperçu
  obligatoire (200 premiers fichiers, à cocher ou décocher), puis un lot annulable. Code :
  `services/rangement/remplissage_infos.py`, `RemplirEnMasse.tsx`.
  - **Trois niveaux** au lieu de deux : seulement les vides (par défaut) · aussi les propositions · tout, avec une case à
    part pour ce qui a été saisi à la main. Par défaut, une année saisie n'écrase donc pas une date précise proposée.
  - Étiquettes et personnes **ajoutées**, protégées par `corrections.py`. Une photo sans fiche IA en reçoit une, retirée
    à l'annulation si elle est restée vide.
  - L'aperçu prévient si des photos n'ont pas encore été lues, ou portent une position GPS : la saisie passerait devant.
  - Mesuré sur 60 000 photos fictives : aperçu 2,5 s ; 170 000 à 180 000 valeurs écrites en 11 à 34 s, annulées en 10 à 14 s.
- [x] **5. Lieux** *(21/12/2026, v1.355.0)*. Recalculés en base à la fin de chaque lecture (nuit ou « Lire maintenant ») ; seules les
  différences s'écrivent. Code : `services/rangement/communes.py`, `services/rangement/lieux_photos.py`.
  - **Écart à D4** : la France utilise les **contours officiels** des communes (Etalab, d'après l'IGN), pas GeoNames. Mesuré :
    le lieu habité le plus proche donne la bonne commune dans 73 % des cas (Pessac devient Mérignac), les contours dans
    98,5 %. Toujours hors ligne. GeoNames sert pour l'étranger : nom d'origine (« London »), pays en français. Fichiers dans
    `backend/donnees/` (7 Mo), refaits par `scripts/construire-communes.mjs`.
  - **Photos voisines** : deux communes différentes dans les 2 h, rien n'est proposé.
  - **Dossiers** : la commune se cherche parmi les mots du nom (« vacances hyeres aout 2007 »), 4 lettres et 2 000 habitants au
    moins, sauf une liste de noms ambigus (Orange, Doubs, La Montagne…). Rien pour un pays ou une région (« Irlande »).
  - L'heure de prise de vue est gardée (`prise_le`) : les photos lues avant la v1.355.0 sont relues une fois.
  - **Essai sur la prod** (lecture seule) : 920 positions sur 925 nommées ; 2 569 photos situées par leur dossier.
    100 000 photos fictives : 8,5 s la première fois, 3 à 4 s ensuite, 300 Mo de mémoire pendant ce temps.
- [x] **6. S'en servir** *(21/12/2026, v1.356.0)*. Filtres « Année » et « Lieu » dans la GED, lieu, évènement et année dans la
  recherche, affichage sur les cartes et la fiche. Code : `services/infos_ged.py`, `components/ged/FiltresInfos.tsx`,
  migration `0027` (index de mots).
  - Seules les valeurs **posées** filtrent et se cherchent. Une année tapée seule (« 2019 ») ne ramène pas les photos : des
    milliers noieraient les documents, et le filtre fait mieux.
  - Page GED seulement : l'assistant et les questions à l'IA ne cherchent pas les photos par leur lieu.
  - 150 000 photos fictives : filtres comptés en 90 ms, liste filtrée en moins de 40 ms, recherche inchangée (environ 100 ms).
- [ ] **7. Noms des photos (si D5).** Propositions dans le Plan ; la règle « Photos » de *Paramètres › Rangement* existe
  déjà, éteinte. La fiche suit son fichier (`suivre_fiche`).
- [x] **8. Aide** *(21/12/2026, v1.356.1)*. Page « Retrouver ses photos par date et par lieu » (`docs/aide/photos-dates-lieux.md`),
  ouverte depuis le cartouche ; pages « Comment Matothèque range vos disques » et « Recherche & GED » complétées.
  À compléter si l'étape 7 se fait.

## Garde-fous

- Aucun fichier du NAS n'est modifié avant l'étape 7, et là seulement par un lot validé.
- « Remplacer » ne touche une valeur saisie à la main que si la case prévue est cochée ; l'aperçu en donne le nombre.
- Les copies (`doublon_de`) reçoivent la date et la position de leur original ; l'évènement vient de leur propre dossier.
- Fichier changé ou déplacé : les valeurs à la main suivent la fiche, l'EXIF est relu.

**Hors champ :** reconnaissance des visages, écriture dans les fichiers, musique et films (déjà traités à part).
