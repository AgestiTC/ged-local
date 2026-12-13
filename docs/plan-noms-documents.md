# Plan — Donner un nom aux documents mal nommés

> **État :** livré en **v1.322.1** (13/12/2026), étapes 1 à 5. Rang 6 de l'ordre de priorité de Thomas.

`SCAN_0001.pdf` devient `2026-11-12_EDF_facture-electricite.pdf` : date, émetteur, objet, lus par l'IA locale dans
le texte que la GED a déjà. Toujours une **proposition** : Thomas valide, corrige ou refuse, range par lot, annule.

## Décisions (13/12/2026, prises par Claude sur délégation, toutes réversibles)

| # | Question | Choix | Pour changer |
|---|---|---|---|
| N1 | Quels fichiers ? | Seulement les noms qui **ne disent rien** (numéro de scanner, horodatage, code, « document (3) », type seul). Un nom choisi à la main n'est jamais touché. | `noms_documents._VIDES` |
| N2 | Quelle convention ? | Celle des **scans** (`AAAA-MM-JJ_Emetteur_objet`) ; variante lisible avec espaces et accents | Paramètres › Rangement › Documents |
| N3 | Croire l'IA ? | Non : date et émetteur doivent être **écrits dans le texte**, sinon ils sont retirés. Confiance < 0,5, ou ni date ni émetteur sans une confiance de 0,8 : à nommer à la main | `noms_documents.nom_voulu` |
| N4 | Combien à la fois ? | 200 documents par passage, dossier au choix ; relancer continue sans relire les précédents | `noms_documents_plan.PAR_PASSAGE` |
| N5 | Automatique ? | Non : lancé par un clic. Une relance de nuit est possible plus tard, si les propositions se révèlent bonnes | — |

## Étapes

1. Règles pures : nom vague, dates du texte, vérification, convention (`noms_documents.py`).
2. Calcul et tâche `plan_noms_documents` (classe GPU, en lot : pause IA et plage horaire respectées).
3. **La fiche de la GED suit son fichier** (`suivre_fiche`) : la synchronisation reconnaît un fichier à son nom et
   sa taille ; renommé, il repartait de zéro (étiquettes, corrections et partages perdus). Vaut pour tout lot.
4. Écran *Rangement › Plan* : bouton, validation par dossier, « Corriger le nom ».
5. Aide, CHANGELOG, ROADMAP.

**Hors champ** : fichiers déposés dans l'application (hors NAS), photos, renommage sans validation.
