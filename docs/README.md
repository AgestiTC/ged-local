# Documentation de Matothèque

Ce dossier contient les **plans** de chantier (un fichier `plan-*.md` par chantier) et quelques guides.
Chaque plan commence par une ligne **État** ; le contrôle `python scripts/verifier-plans.py` échoue si
elle manque. Ce qui reste à faire, toutes thématiques confondues, est dans la [ROADMAP](../ROADMAP.md) :
en cas de doute, la ROADMAP et le [CHANGELOG](../CHANGELOG.md) font foi sur les plans.

État de cet index : version **1.289.0** (fichier `VERSION`), 05/12/2026.

## 1. Créer

| Plan | État |
|---|---|
| [plan-comparatif-rao.md](plan-comparatif-rao.md) | terminé (v1.144.0) |
| [plan-page-creer-rendu.md](plan-page-creer-rendu.md) | terminé (v1.25.0) |
| [plan-projets-creer.md](plan-projets-creer.md) | terminé (v1.136.0) |
| [plan-picker-arborescence-creer.md](plan-picker-arborescence-creer.md) | terminé (16/07/2026) |

## 2. Documents & GED

| Plan | État |
|---|---|
| [plan-analyse-media-smb.md](plan-analyse-media-smb.md) | terminé (« Forcer l'analyse », au plus tard v1.204.0) |
| [plan-copies-reconnues.md](plan-copies-reconnues.md) | terminé (v1.133.0) |
| [plan-explorateur-dossiers.md](plan-explorateur-dossiers.md) | terminé (v1.272.0) |
| [plan-indexation-continue.md](plan-indexation-continue.md) | terminé (v1.133.0) |
| [plan-ocr-qualite.md](plan-ocr-qualite.md) | abandonné (dépassé : OCR par Tesseract dans Tika) |
| [plan-partages-nas.md](plan-partages-nas.md) | terminé (v1.289.0) |
| [plan-recherche-pertinence-seuil.md](plan-recherche-pertinence-seuil.md) | terminé (16/07/2026) |
| [plan-scan-vers-ged.md](plan-scan-vers-ged.md) | en cours (phase 3 en partie, phase 5 à coder) |

## 3. Intelligence artificielle

| Plan | État |
|---|---|
| [plan-amelioration-discussion-ia.md](plan-amelioration-discussion-ia.md) | terminé (v1.160.1) |
| [plan-assistant-questions-reponses.md](plan-assistant-questions-reponses.md) | dormant depuis le 20/11/2026 (phase 1 livrée) |
| [plan-catalogue-huggingface.md](plan-catalogue-huggingface.md) | terminé (connecteur v1.59.6, catalogue fusionné) |
| [plan-file-ia-priorites.md](plan-file-ia-priorites.md) | terminé (v1.152.1) |
| [plan-fix-modele-defaut-generation.md](plan-fix-modele-defaut-generation.md) | abandonné (corrigé le 17/07/2026, hors plan) |
| [plan-liste-modeles.md](plan-liste-modeles.md) | terminé (v1.171.0) |
| [plan-lots-ia-par-modele.md](plan-lots-ia-par-modele.md) | terminé (v1.170.0) |
| [plan-prompts-et-rag-apprenant.md](plan-prompts-et-rag-apprenant.md) | terminé pour les pistes A et B (piste C non commencée) |
| [plan-routage-llm-usage.md](plan-routage-llm-usage.md) | terminé (01/07/2026) |

## 4. Rangement

| Plan | État |
|---|---|
| [plan-bouton-renommage-saisie-dossier.md](plan-bouton-renommage-saisie-dossier.md) | terminé (v1.216.0) |
| [plan-integration-rangement-mails.md](plan-integration-rangement-mails.md) | en cours (reste l'étape 12 : bascule et archivage) |
| [plan-rangement-sources-smb.md](plan-rangement-sources-smb.md) | terminé (v1.184.1) |
| [plan-renommage-noms-parlants.md](plan-renommage-noms-parlants.md) | jamais commencé (pour plus tard) |
| [plan-reorganisation-arborescence.md](plan-reorganisation-arborescence.md) | abandonné (remplacé par Rangement) |
| [plan-reorganisation-nas-mato.md](plan-reorganisation-nas-mato.md) | terminé (v1.289.0, réalisé via plan-partages-nas) |
| [plan-sagas-films.md](plan-sagas-films.md) | en cours (reste la recette Dune par Thomas) |

## 5. Communication

| Plan | État |
|---|---|
| [plan-mails-agenda-contacts-taches.md](plan-mails-agenda-contacts-taches.md) | en cours (reste D2 boîte commune, Mailjet, Google et Microsoft) |
| [plan-mails-tri-pj.md](plan-mails-tri-pj.md) | terminé (v1.261.0) |

## 6. Personnel & foyer

| Plan | État |
|---|---|
| [plan-aide-declaration-impots.md](plan-aide-declaration-impots.md) | terminé (v1.102.0) |
| [plan-dossiers-import-sous-dossier-geco.md](plan-dossiers-import-sous-dossier-geco.md) | terminé (v1.242.0) |
| [plan-ged-dossiers.md](plan-ged-dossiers.md) | dormant depuis le 06/09/2026 |
| [plan-nounou.md](plan-nounou.md) | terminé (v1.105.0) |
| [plan-podcast-diffusion.md](plan-podcast-diffusion.md) | terminé (v1.85.0) |

## 7. Intégrations

| Plan | État |
|---|---|
| [plan-bookstack-socle.md](plan-bookstack-socle.md) | terminé (socle de la passerelle wiki et de la doc des applis) |
| [plan-passerelle-wiki-multiprojets.md](plan-passerelle-wiki-multiprojets.md) | en cours (lots 4 et 5, hors GED-LOCAL) |
| [plan-doc-applis-vers-bookstack.md](plan-doc-applis-vers-bookstack.md) | suspendu (étape 4, décision du 03/12/2026) |
| [plan-reception-doc-applications.md](plan-reception-doc-applications.md) | terminé (v1.195.0), essai de bout en bout à faire |
| [plan-remarkable.md](plan-remarkable.md) | livré (v1.323.0, v1.324.0), essai sur la vraie tablette à faire |
| [plan-connecteur-plaud.md](plan-connecteur-plaud.md) | livré (v1.326.0), essai sur de vrais enregistrements à faire |
| [plan-connecteurs-cloud-multicomptes.md](plan-connecteurs-cloud-multicomptes.md) | dormant depuis le 23/07/2026 |
| [plan-wiki-livres-ged-pertinence.md](plan-wiki-livres-ged-pertinence.md) | terminé (v1.13.0) |

## 8. Sécurité & accès

| Plan | État |
|---|---|
| [plan-authentification.md](plan-authentification.md) | terminé (v1.162.0, SSO du NAS actif en production) |

## 9. Système

| Plan | État |
|---|---|
| [plan-audit-2026-09.md](plan-audit-2026-09.md) | terminé (v1.123.0) |
| [plan-coherence-structure-2026-12.md](plan-coherence-structure-2026-12.md) | en cours (étape 4 ; lots A à E à faire) |
| [plan-observabilite-logs.md](plan-observabilite-logs.md) | terminé (v1.27.0 ; archive des logs en v1.165.0) |
| [plan-parametres-regroupement.md](plan-parametres-regroupement.md) | terminé (v1.239.0) |
| [plan-perf-2026-09.md](plan-perf-2026-09.md) | en cours (repris en lot E du plan de cohérence) |
| [plan-suite-roadmap.md](plan-suite-roadmap.md) | abandonné (photographie dépassée ; la ROADMAP fait foi) |

## Autres documents

- [fonctionnement.md](fonctionnement.md), [import-documents.md](import-documents.md), [ged.md](ged.md), [api.md](api.md) : fonctionnement de l'application (à relire, certains sont anciens).
- [deployment.md](deployment.md), [synology-deployment.md](synology-deployment.md), [proxmox-deployment.md](proxmox-deployment.md) : installation selon la cible.
- [ia-locale-pc-game.md](ia-locale-pc-game.md), [passerelle-ia-locale.md](passerelle-ia-locale.md) : IA locale et passerelle AIGUILLEUR.
- [faisabilite-bookstack.md](faisabilite-bookstack.md) : étude détaillée de l'intégration BookStack.
- [rapport-audit-2026-09.md](rapport-audit-2026-09.md) : rapport complet de l'audit du 28/09/2026.
