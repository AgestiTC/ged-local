# Plan — Rangement : cartouche « Métadonnées », remplir en masse (années, lieux…)

> **État :** en cours. Décisions D1 à D6 validées par Thomas le 21/12/2026 (recommandations gardées). Étape 1 codée,
> pas encore en prod.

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
| D4 | Trouver la commune | **Hors ligne**, avec une liste de communes embarquée (GeoNames) : aucune position ne sort de la maison | Service internet : écarté |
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
- [ ] **2. Lire les photos.** Les 12 100 déjà lues : depuis `tika_metadata`, sans toucher au NAS. Les autres : tâche de
  nuit qui ne lit que le **début** du fichier par SMB (`session.lire(chemin, début, taille)` existe déjà pour les copies).
  À 256 Ko par photo, environ 27 Go pour les JPEG et HEIC, étalés sur plusieurs nuits. Ni Tika, ni IA, ni GPU. Le HEIC est
  à essayer : son EXIF n'est pas toujours au début. Une copie reçoit la date et la position de son original
  (`_enregistrer_copie`). Bilan chiffré à la fin du premier passage.
- [ ] **3. Cartouche.** Comptes par champ, « Voir », valider par dossier, lancer la lecture. Année des documents lue dans
  leur texte.
- [ ] **4. Remplir en masse.** Fenêtre de saisie, aperçu, lot annulable. Étiquettes et personnes **ajoutées** à celles de
  l'IA et protégées par `corrections.py`.
- [ ] **5. Lieux.** Communes hors ligne, photos voisines, noms de dossiers.
- [ ] **6. S'en servir.** Filtres « Année » et « Lieu » dans la GED, lieu et évènement dans la recherche.
- [ ] **7. Noms des photos (si D5).** Propositions dans le Plan ; la règle « Photos » de *Paramètres › Rangement* existe
  déjà, éteinte. La fiche suit son fichier (`suivre_fiche`).
- [ ] **8. Aide.** Page wiki, CHANGELOG, ROADMAP.

## Garde-fous

- Aucun fichier du NAS n'est modifié avant l'étape 7, et là seulement par un lot validé.
- « Remplacer » ne touche une valeur saisie à la main que si la case prévue est cochée ; l'aperçu en donne le nombre.
- Les copies (`doublon_de`) reçoivent la date et la position de leur original ; l'évènement vient de leur propre dossier.
- Fichier changé ou déplacé : les valeurs à la main suivent la fiche, l'EXIF est relu.

**Hors champ :** reconnaissance des visages, écriture dans les fichiers, musique et films (déjà traités à part).
