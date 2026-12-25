# Référence API — DocFlow AI

Base URL : `http://NAS:8000/api`

---

## Upload & Extraction

### POST /upload

Upload un ou plusieurs fichiers. Déclenche l'extraction en arrière-plan.

**Content-Type :** `multipart/form-data`

| Champ | Type | Description |
|-------|------|-------------|
| `files` | File[] | Fichiers à uploader (PDF, DOCX, PPTX, PPSX, XLSX, ODT, ODS, ODP, ZIP) |
| `folder_tag` | string | (optionnel) Tag à appliquer à tous les fichiers (nom du dossier source) |

**Réponse 200 :**
```json
{
  "jobs": [
    {"fichier": "cv.pdf", "job_id": "uuid", "statut": "en_attente"},
    {"fichier": "bad.txt", "statut": "rejeté", "raison": "Extension .txt non supportée"}
  ]
}
```

### POST /upload/zip

Upload d'un fichier ZIP → extraction automatique de chaque fichier contenu.

**Content-Type :** `multipart/form-data`  
**Champ :** `file` (UploadFile)

**Réponse 200 :**
```json
{"fichier": "archive.zip", "job_id": "uuid", "statut": "en_attente"}
```

---

## Documents

### GET /documents

Liste paginée des documents avec filtres.

**Paramètres query :**
| Param | Type | Description |
|-------|------|-------------|
| `page` | int | Page (défaut : 1) |
| `page_size` | int | Résultats par page, max 100 (défaut : 20) |
| `statut` | string | `pending` / `extracted` / `enriched` / `error` |
| `extension` | string | `pdf`, `docx`… |
| `source` | string | `watch` / `upload` / `drag_drop` |
| `q` | string | Recherche dans le nom |
| `tag` | string | Filtrer par tag exact |

**Réponse :**
```json
{
  "total": 42,
  "page": 1,
  "page_size": 20,
  "pages": 3,
  "documents": [
    {
      "id": "uuid",
      "nom": "rapport.pdf",
      "extension": "pdf",
      "taille_octets": 204800,
      "statut": "enriched",
      "source": "upload",
      "date_import": "2024-11-15T10:23:00Z",
      "tags": ["RH", "OFFRE_MARTIN"]
    }
  ]
}
```

### GET /documents/stats

Statistiques globales sur les documents.

**Réponse :**
```json
{
  "total": 156,
  "par_statut": {"enriched": 148, "extracted": 5, "pending": 2, "error": 1},
  "taille_totale_octets": 524288000,
  "top_categories": [
    {"categorie": "Ressources humaines", "nb": 45},
    {"categorie": "Finance", "nb": 32}
  ]
}
```

### GET /documents/{id}

Détail complet d'un document.

### GET /documents/{id}/text

Texte brut extrait par Tika.

**Réponse :**
```json
{"document_id": "uuid", "nom": "rapport.pdf", "texte": "...", "nb_caracteres": 12500}
```

### GET /documents/{id}/metadata

Métadonnées IA enrichies.

**Réponse :**
```json
{
  "categorie": "Finance",
  "sous_categorie": "Rapport annuel",
  "tags": ["finance", "2024", "BILAN"],
  "resume": "Rapport financier annuel de l'exercice 2024...",
  "langue": "fr",
  "entites": {
    "personnes": ["Jean Dupont"],
    "organisations": ["Entreprise XYZ"],
    "dates": ["2024-12-31"],
    "lieux": ["Paris"]
  },
  "mots_cles": ["chiffre d'affaires", "résultat net", "EBITDA"],
  "niveau_confidentialite": "confidentiel"
}
```

### PATCH /documents/{id}/metadata

Mise à jour partielle des métadonnées IA.

**Body :**
```json
{
  "tags": ["RH", "CV", "senior"],
  "categorie": "Ressources humaines",
  "resume": "Résumé corrigé manuellement.",
  "niveau_confidentialite": "confidentiel",
  "mots_cles": ["Python", "FastAPI"]
}
```

Seuls les champs fournis sont mis à jour.

### GET /documents/{id}/versions

Historique des versions détectées.

### GET /documents/{id}/jobs

Jobs d'extraction/enrichissement associés au document.

### DELETE /documents/{id}

Supprime le document de l'index (DB + embeddings + métadonnées en cascade). Le fichier source n'est pas supprimé.

### POST /documents/purge-duplicates

Supprime les doublons (même hash SHA256 ou même chemin). Conserve le document le mieux enrichi.

**Réponse :**
```json
{"supprimes": 3, "message": "3 doublon(s) supprimé(s)"}
```

---

## Recherche

### GET /search

Recherche dans les documents indexés.

**Paramètres query :**
| Param | Type | Description |
|-------|------|-------------|
| `q` | string | Requête (obligatoire) |
| `type` | string | `hybrid` (défaut) / `text` / `semantic` |
| `limit` | int | Résultats max (défaut : 20, max : 100) |
| `offset` | int | Décalage pour pagination |
| `categorie` | string | Filtrer par catégorie |
| `extension` | string | Filtrer par extension |

**Stratégie hybride :** `score = 0.4 × score_texte + 0.6 × score_sémantique`

### GET /search/tags

Tous les tags avec leur fréquence.

**Réponse :**
```json
{"total": 25, "tags": [{"tag": "RH", "nb_documents": 12}, ...]}
```

### GET /search/categories

Toutes les catégories avec leur fréquence.

---

## Génération de rapports

### POST /generate/report

Génère un rapport libre à partir de documents sélectionnés.

**Body :**
```json
{
  "document_ids": ["uuid1", "uuid2"],
  "prompt": "Rédige une synthèse des compétences présentées.",
  "model": "mixtral:latest",
  "output_format": "markdown"
}
```

### POST /generate/fill-template

Remplit un template DOCX avec les données extraites des documents.

**Body :**
```json
{
  "document_ids": ["uuid1"],
  "template_id": "uuid-template",
  "instructions": "Sois concis.",
  "model": "mistral:latest"
}
```

### POST /generate/compare

Lance un rapport comparatif multi-groupes → Excel.

**Body :**
```json
{
  "groupes": [
    {"nom": "OFFRE_MASSON", "document_ids": ["uuid1", "uuid2"]},
    {"nom": "OFFRE_DUPONT", "document_ids": ["uuid3"]}
  ],
  "template_id": "uuid-template-xlsx",
  "model": "mistral:latest",
  "instructions": "Sois synthétique."
}
```

**Réponse 202 :**
```json
{
  "job_id": "uuid",
  "statut": "en_attente",
  "nb_groupes": 2,
  "colonnes": ["Nom", "Expérience", "Compétences"],
  "stream_url": "/api/generate/compare/stream/{job_id}"
}
```

### GET /generate/compare/stream/{job_id}

Flux SSE de progression (text/event-stream).

**Événements :**
```
data: {"groupe": "OFFRE_MASSON", "statut": "running", "index": 1, "total": 2}
data: {"groupe": "OFFRE_MASSON", "statut": "done", "index": 1, "total": 2}
data: {"statut": "complete", "download_url": "/api/generate/compare/download/{job_id}"}
```

### GET /generate/compare/download/{job_id}

Télécharge le fichier Excel généré.

---

## Templates

### GET /templates

Liste tous les templates disponibles.

### POST /templates

Upload d'un template DOCX ou XLSX. Les champs sont détectés automatiquement.

**Content-Type :** `multipart/form-data`  
**Champ :** `file`

### GET /templates/{id}

Détail d'un template avec la liste des champs détectés.

### DELETE /templates/{id}

Supprime le template (DB + fichier disque).

---

## Dossiers surveillés

### GET /folders

Liste les dossiers configurés en surveillance.

### POST /folders

Ajoute un dossier à surveiller.

**Body :**
```json
{
  "chemin": "/mnt/documents/offres",
  "nom_affichage": "Dossier Offres",
  "recursive": true,
  "extensions_filtrees": ["pdf", "docx"],
  "intervalle_scan_secondes": 300
}
```

### POST /folders/{id}/scan

Force un scan immédiat du dossier.

### DELETE /folders/{id}

Retire le dossier de la surveillance.

---

## Prompts pré-enregistrés

### GET /prompts

Liste tous les prompts sauvegardés.

### POST /prompts

Crée un nouveau prompt.

**Body :**
```json
{
  "nom": "Synthèse RH",
  "description": "Synthèse des compétences d'un candidat",
  "prompt_text": "Rédige une fiche synthèse du candidat en 5 points clés...",
  "categorie": "rapport",
  "modele_prefere": "mixtral:latest"
}
```

### PUT /prompts/{id}

Modifie un prompt existant.

### DELETE /prompts/{id}

Supprime un prompt.

---

## Export

### POST /export/pdf

Convertit du contenu Markdown en fichier PDF.

**Body :** `{"content": "# Rapport\n...", "title": "Mon rapport"}`

### POST /export/docx

Convertit du contenu Markdown en fichier DOCX.

---

## Tâches

### POST /taches/listes/{lid}/synchroniser

Synchronise UNE liste de tâches avec son serveur distant. Rôle : utilisateur ; ses propres listes seulement (404 sinon).

**Réponse :** `{"ok": true, "erreur": null, "liste": {...}}` (`ok` est faux et `erreur` renseigné si la synchronisation échoue).

Pas de client dans l'interface : elle appelle `POST /taches/synchroniser` (toutes les listes actives). Route gardée pour un client futur.

---

## Clés d'accès (passkeys)

Connexion par empreinte, visage ou code de l'appareil (WebAuthn). Origine attendue : celle de `oidc_redirect_uri` (https).

| Route | Accès | Rôle |
|-------|-------|------|
| `POST /auth/cle/options` | sans session | Démarre une connexion : `{"retour": "/ged"}` → `{"publicKey": {...}}` + cookie qui lie le défi au navigateur (5 min, usage unique). 429 au-delà de 20 demandes par minute et par adresse (limite commune au SSO), 503 sans adresse https. |
| `POST /auth/cle/connexion` | sans session | `{"credential": {...}}` → ouvre la session, `{"retour": "/ged"}`. 403 : clé refusée, ou dernière connexion par le NAS de plus de 30 jours. |
| `GET /auth/cles` | connecté | Mes clés : `{"cles": [{id, nom, creee, derniere_utilisation}], "maximum": 10, "ajout_possible": true}`. |
| `POST /auth/cles/options` | connecté | Démarre l'ajout d'une clé. 403 si la session ne vient pas du NAS ou a plus de 15 min, 409 à 10 clés. |
| `POST /auth/cles` | connecté | `{"nom": "Mon téléphone", "credential": {...}}` → 201, la clé ajoutée. |
| `PATCH /auth/cles/{cle_id}` | connecté | `{"nom": "..."}` ; 404 sur la clé d'un autre. |
| `DELETE /auth/cles/{cle_id}` | connecté | Retire une de mes clés ; 404 sur la clé d'un autre. |

---

## Lien de connexion par mail

Secours quand le SSO échoue. Éteint par défaut.

| Route | Accès | Rôle |
|-------|-------|------|
| `POST /auth/mail/demande` | sans session | `{"adresse": "...", "retour": "/ged"}` → toujours `{"demande": true}`, adresse connue ou non. |
| `POST /auth/mail/connexion` | sans session | `{"jeton": "..."}` (reçu par mail, 15 min, usage unique) → ouvre la session, `{"retour": "/ged"}`. |
| `GET /auth/mail/adresse` | connecté | Mon adresse, et si cette session peut la changer. |
| `POST /auth/mail/adresse` | connecté | `{"adresse": "..."}` → envoie un code. Session du NAS de moins de 15 min. |
| `POST /auth/mail/adresse/confirmer` | connecté | `{"code": "..."}` → enregistre l'adresse. |
| `DELETE /auth/mail/adresse` | connecté | Retire mon adresse. |
| `GET` et `PUT /auth/mail/reglages` | administrateur | Lire ou écrire `{"active": true, "compte_id": "..."}` (une de ses boîtes, avec SMTP). |
| `DELETE /auth/mail/reglages/personnes/{utilisateur_id}` | administrateur | Retire l'adresse d'une personne. |

---

## PLAUD

Enregistrements lus dans OpenPlaud. Administrateur seul, interdit aux jetons d'automates. La clé d'API n'est jamais rendue.

| Route | Rôle |
|-------|------|
| `GET /plaud/reglages` | Réglage en place (`cle_definie`, dernier essai, dernier état) |
| `PUT /plaud/reglages` | `{url, cle?, actif, intervalle_minutes}` ; adresse du réseau local seulement ; une nouvelle adresse exige de ressaisir la clé (`400`) |
| `DELETE /plaud/reglages` | Oublie l'adresse et la clé ; les documents restent |
| `POST /plaud/reglages/tester` | `{ok, message, …}` |
| `POST /plaud/synchroniser` | `202 {job_id}` ; `409` si une synchronisation est déjà en cours |
| `GET /plaud/enregistrements?q=&limite=&decalage=` | Liste, recherche dans titre, résumé et transcription |
| `GET /plaud/enregistrements/{id}` | Fiche : résumé, points clés, actions, transcription par `passages` numérotés, `locuteurs` (`cle`, `prises`, `nom`), `synthese` (+ `synthese_en_cours`, `synthese_possible`) |
| `PUT /plaud/enregistrements/{id}/locuteurs` | `{noms: {"Participant 1": "Marie", …}}` ; nom vide = retiré ; `400` si une étiquette n'est plus dans la transcription ; le document GED est réécrit, sans nouvelle version |
| `POST /plaud/enregistrements/{id}/synthese` | `202 {job_id}` ; synthèse par l'IA (usage *rapport*, suit IA LOCAL \| IA GECO) ; `409` si transcription trop courte ou synthèse déjà en file |
| `GET /plaud/enregistrements/{id}/fiche.pdf` | La fiche de réunion en PDF (chiffres clés, thèmes, décisions, interlocuteurs, transcription numérotée) |
| `GET /plaud/enregistrements/{id}/audio` | Le son, relayé depuis OpenPlaud (`Range` accepté) ; `503` si OpenPlaud est éteint |
| `POST /plaud/enregistrements/{id}/relire` | Relit cet enregistrement tout de suite |
| `POST /plaud/enregistrements/{id}/transcrire` | `202` ; transcription locale, seulement s'il n'y en a pas (`409` sinon) |
| `POST /plaud/enregistrements/{id}/publier` | Remet dans la GED le document qui en a été supprimé |
| `POST /plaud/actions/{id}/tache` | Crée la tâche dans la liste par défaut ; rejouer n'en crée pas deux |
| `PUT /plaud/actions/{id}/ecartee` | `{ecartee: true\|false}` |

---

## NetSight (MATO)

Comptes, groupes et droits des partages du NAS, **lus dans NetSight** (route `export-droits`, NetSight ≥ 0.4.217) : Matothèque
ne lit jamais DSM elle-même (plan Partages & droits, D1). Administrateur seul, interdit aux jetons d'automates. La clé de lecture
est chiffrée en base et n'est jamais rendue.

| Route | Rôle |
|-------|------|
| `GET /netsight/reglages` | `{reglages: {url, site_id, cle_definie, dernier_essai, dernier_etat} \| null, dernier_releve: résumé \| null}` |
| `PUT /netsight/reglages` | `{url, site_id, cle?}` ; adresse du réseau local seulement ; une nouvelle adresse exige de ressaisir la clé (`400`) |
| `DELETE /netsight/reglages` | Oublie l'adresse et la clé ; les relevés restent |
| `POST /netsight/reglages/tester` | Lit NetSight sans rien garder : `{ok, message, …}` ; `dernier_etat` = `ok`, `injoignable`, `refuse`, `sans_cle` ou `erreur : …` |
| `POST /netsight/releve` | Lit NetSight et garde le relevé : `{nouveau, releve}` ; `nouveau: false` si le NAS n'a pas changé (même empreinte) ; `503` NetSight injoignable, `502` clé refusée ou relevé illisible, `409` rien de réglé |
| `POST /netsight/releve/import` | Multipart `fichier` : le JSON téléchargé depuis NetSight, quand NetSight est arrêté (repli D1) ; `400` si ce n'est pas un relevé (`schema` 1), `413` au-delà de 16 Mio |
| `GET /netsight/releves?limite=` | L'historique (résumés : source, dates, hostname, site, nombre de comptes / groupes / partages, alertes du diagnostic) |
| `GET /netsight/releves/{id}/donnees` | Un relevé entier, tel que NetSight l'a rendu |

---

## RAG pour les applis (`/rag/*`)

Une autre appli locale interroge la GED avec un jeton d'automate de portée lecture, dans le périmètre coché pour ce jeton
(sources, partages, catégories) ; refus par défaut. JSON complet, jamais de flux ; GECO jamais sollicitée. Contrat, exemples et
refus : **[api-rag-applis.md](api-rag-applis.md)**.

| Route | Rôle |
|-------|------|
| `GET /rag/perimetre` | Ce que le jeton peut lire (rendu même vide) ; `{"mode": "session"}` pour une personne connectée |
| `POST /rag/passages` | `{question, nb ≤ 10, taille ≤ 3000}` → les extraits pertinents du périmètre, sans génération |
| `POST /rag/question` | `{question, nb ≤ 8, taille}` → réponse ancrée rédigée par l'IA locale (usage `rag_applis`), `ancree`, `sources`, `modele` ; `502` si l'IA ne répond pas, `409` si l'usage vise GECO |
| `GET` et `PUT /auth/jetons/{id}/perimetre` | Administrateur : lire ou remplacer le périmètre d'un jeton (`{entrees: [{type, valeur}]}`), avec le compte de documents visibles |
| `GET /auth/perimetre-ged/choix` | Administrateur : sources, partages (mention `personnel`) et catégories proposés à l'écran |

---

## Rangement › Partages & droits — la cible

La cible du NAS (plan du 13/11, étape 3 du plan *Partages & droits*) : partages cibles et leurs dossiers de premier niveau,
groupes et leurs membres, matrice des droits (É / L) par partage et groupe ou compte, lecteurs réseau par personne. Chaque
ligne porte un **statut** (`proposee`, `validee`, `refusee`), son **origine** (`par` : `gabarit`, `regle`, `ia`, `humain`), une
`raison`, et, une fois décidée, `decide_par` / `decide_le`. Tables `partages_cible`, `partages_cible_dossiers`, `groupes_cible`,
`droits_cible`, `lecteurs_cible` (créées au démarrage). Administrateur seul, interdit aux jetons d'automates. Aucune de ces
routes n'écrit dans DSM ni dans NetSight. Volets : `partages`, `dossiers`, `groupes`, `droits`, `lecteurs`.

| Route | Rôle |
|-------|------|
| `GET /rangement/partages` | Tout : `{partages: [{…, dossiers: […]}], groupes, droits (avec `partage` et `groupe` en clair), lecteurs, releve: résumé du dernier relevé NetSight \| null, compte: {proposee, validee, refusee}}` |
| `POST /rangement/partages/gabarit` | Charge (ou recharge) le gabarit du 13/11 comme propositions `par=gabarit` ; idempotent : une ligne validée, refusée ou corrigée à la main n'est pas touchée ; rend `{bilan: {volet: {ajoutes, mis_a_jour, intacts}}, …tout}` |
| `PUT /rangement/partages/{volet}/{id}/decision` | `{statut, raison?}` ; `validee` ou `refusee` signe (`decide_par` = compte courant, `decide_le`) ; `proposee` efface la signature ; `400` statut inconnu, `404` volet ou ligne |
| `PATCH /rangement/partages/{volet}/{id}` | Correction humaine d'un ou plusieurs champs du volet (nom, domaine, membres, droit, chemin…) ; la ligne passe `par=humain`, `statut=validee`, signée ; `400` champ non corrigible, valeur hors liste ou vide |
| `POST /rangement/partages/{volet}/valider-tout` | **« Tout valider ce volet »** (étape 5) : `{ids?: [...]}` ; les propositions ouvertes du volet (toutes, ou seulement celles des ids donnés) passent `validee`, signées comme une décision une à une ; une ligne déjà décidée ne bouge pas ; rend `{validees, …tout}` |
| `POST /rangement/partages/{volet}/remise-a-zero` | `{tout: false}` efface les propositions du volet ; `{tout: true}` efface aussi les lignes décidées ; un partage emporte ses dossiers et ses droits, un groupe ses droits ; rend `{effacees, …tout}` |
| `GET /rangement/partages/sorties` | **Sorties** (étape 6), lignes **validées** seules : `{compte, releve: bool, feuille: {total, phases: [{numero, titre, gestes: [{phase, type, titre, partage, detail, justification, dependances, reversible}]}]}, reference: {partages, groupes, comptes}, lecteurs: [{personne, monter, retirer, poste}]}` ; rien n'est exécuté |
| `GET /rangement/partages/sorties/feuille-de-route?format=md\|pdf` | La **feuille de route DSM** ordonnée (§ 10 du plan NAS du 13/11 : everyone d'abord, groupes créés puis **ajoutés** aux ACL avant tout retrait, GED sur `svc-ged` avant l'ACE `Tom` de `homes`, renommages simples puis branchés, lecteurs, bilan), chaque geste avec la ligne validée qui le justifie ; pièce jointe Markdown ou PDF (paysage) ; `400` autre format |
| `GET /rangement/partages/sorties/reference-netsight` | La cible validée au format `acces_nas_reference` de NetSight (D5) : `{format, version, genere_le, par, site, releve_le, avertissement, lignes, regles, reference: {comptes: {nom: {actif}}, groupes: {nom: [membres]}, droits: {partage: {"g:x"\|"u:x": RW\|RO}}, acl: {partage: {…: LE\|L}}}}` ; seuls les partages dont la matrice est décidée y figurent, nommés comme la cible |
| `GET /rangement/partages/sorties/lecteurs/{personne}` | Le script `net use` de la personne (`.cmd`, ASCII, CRLF : `@echo off`, `rem`, puis `net use X: /delete /y` et `net use X: \\NAS\partage /persistent:yes`) ; lignes validées seules ; `404` si rien n'est validé pour elle ; **jamais exécuté** par Matothèque |
| `POST /rangement/partages/proposer?ia=` | **« Proposer »** (étape 4) : tâche du worker `partages_proposer` (règles R1–R7 sur le dernier relevé NetSight, puis l'IA locale de l'usage `classement_plan`) ou `partages_regles` (`ia=false` : règles seules, sans GPU, tout de suite) ; `202 {job_id, statut: demarre \| deja_en_file}` ; `409` sans relevé. Jamais lancée sans ce clic. L'IA ne passe jamais par GECO (D6) ; une ligne qui cite un compte, un groupe ou un partage absent du relevé est rejetée (liste dans `resultat.ia.rejets`). Une ligne validée, refusée, corrigée à la main, ou posée par le gabarit, n'est pas touchée ; les propositions `regle`/`ia` non reproduites disparaissent au recalcul |

`GET /rangement/partages` porte aussi `proposition: {en_cours, derniere}` — la tâche « Proposer » en attente ou en cours
(`progress`, `message`) et la dernière terminée (`resultat: {statut ok \| partiel \| echec, regles: bilan, ia: {bilan, retenues, rejets}, message}`).

---

## Routes sans client dans l'interface

Ces routes existent dans `backend/routers/` (vérifié) mais l'interface web ne les appelle pas : elles servent
à des scripts, à n8n ou à des intégrations. Les retirer demande donc de vérifier ces usages d'abord.

| Route | Usage |
|-------|-------|
| `POST /upload/zip` | Alias de `POST /upload` pour une archive ZIP (extraction de chaque fichier) ; pratique pour un script ou un flux n8n qui ne dépose que des ZIP. L'interface passe par `/upload`. |
| `POST /jobs/demo` | Met en file un job de démonstration (`{"etapes": 5}`) pour valider le pipeline durable (worker, suivi dans « Tâches ») ; outil de développement. |
| `POST /links` | Crée un lien manuel entre deux documents (`source_document_id`, `cible_document_id`) ; pour un script de reprise ou une intégration. L'interface lit les liens (`GET /links`) sans en créer. |
| `GET /generate/status/{job_id}` | Statut d'un job de génération sans son contenu ; l'interface suit la génération par le flux SSE `/generate/stream/{job_id}`. Utile pour un script qui scrute sans flux. |
| `GET /extract/jobs` | Liste les jobs récents (filtres `statut`, `type`, `limit`) pour du monitoring externe ; l'interface passe par `/jobs/summary`. |
| `GET /extract/status/{job_id}` | Statut d'un job d'extraction ; l'interface suit les jobs par `/jobs/{id}` et `/jobs/summary`. |
| `POST /folders` | Ajoute un dossier à surveiller et lance un premier scan ; l'interface gère les sources depuis `/sources` (Paramètres › Sources), `/folders` reste le point d'entrée des intégrations et de n8n. |

---

## Codes de retour HTTP

| Code | Signification |
|------|---------------|
| 200 | Succès |
| 201 | Créé |
| 202 | Accepté (traitement asynchrone) |
| 400 | Requête invalide (paramètre manquant, format incorrect) |
| 404 | Ressource non trouvée |
| 500 | Erreur serveur interne |
