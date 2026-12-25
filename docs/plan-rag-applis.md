# Plan — RAG de la GED ouvert aux autres applis locales (piste C : NetSight MATO en premier)

> **État :** plan écrit le 25/12/2026, après le cadrage D1 à D4 validé par Thomas
> ([plan-prompts-et-rag-apprenant.md](plan-prompts-et-rag-apprenant.md) §7.4). Format prêt pour
> **Étape 1 FAITE le 25/12/2026 (v1.394.0)** : table `jetons_perimetre`, `services/rag_perimetre.py`, `services/rag_extraits.py`, `routers/rag.py`, routes admin du périmètre, règle `LECTURE_PAR_POST`.
> **Étape 2 FAITE le 25/12/2026 (v1.395.0)** : volet « Périmètre GED » dans Paramètres › Utilisateurs › Jetons (`PerimetreJeton.tsx`), `GET /api/rag/perimetre`, `GET /api/auth/perimetre-ged/choix`, compte de documents visibles.
> **Étape 3 FAITE le 25/12/2026 (v1.396.0)** : `POST /api/rag/question` (réponse ancrée, IA locale, usage `rag_applis`, prompt `rag.applis.reponse`, jamais GECO), `services/rag_reponse.py`, journal origine `rag_applis` route `question`.
> **Étape 4 FAITE le 25/12/2026 (v1.397.0)** : Journaux (origine « Autres applis »), `docs/api-rag-applis.md`, README §8, banc `scripts/banc-rag-applis/lancer.sh`. **PLAN TERMINÉ côté code** ; reste à Thomas : créer le jeton « NetSight MATO », cocher son périmètre, remettre le contrat à la session NetSight.
> `/ecc:plan-orchestrate`. **Un déploiement par étape.** Le client côté NetSight MATO est l'affaire de la
> session netsight-mato (dépôt `AgestiTC/NetSight`) ; NetSight-GECO est exclu.

## Tranché (25/12/2026)

- **D1 Sens** : NetSight MATO **interroge** la GED. La GED n'indexe pas NetSight.
- **D2 Périmètre** : **par jeton**, réglé dans Paramètres : sources, partages et catégories GED autorisés.
  **Refus par défaut** : un jeton sans périmètre ne voit rien. Les papiers personnels restent hors de portée
  (rien n'est coché pour eux ; le `homes` du NAS est signalé comme personnel dans l'écran).
- **D3 Applis** : NetSight MATO seul dans cette version ; le mécanisme est générique (une appli = un jeton),
  les suivantes s'ajoutent sans code.
- **D4 Réponse** : deux routes. `POST /api/rag/passages` rend les passages seuls (l'appli génère) ;
  `POST /api/rag/question` rend une réponse ancrée et ses sources, générée par l'IA **locale** sous un usage
  dédié confié à l'AIGUILLEUR. Jamais GECO sur ces routes.

## 1. Ce qui existe (code au 25/12/2026, v1.393.0)

| Brique | Fichier | Réemploi |
|---|---|---|
| Jetons d'automates `mato_…` : empreinte SHA-256, rôle, portée `lecture` / `ecriture` / `agent`, échéance obligatoire, révocation | `services/jetons_api.py`, `models/auth.py` (`JetonApi`), `routers/auth.py` (`/auth/jetons`) | un jeton **lecture** par appli ; le jeton ne peut pas toucher `/api/auth/*`, donc pas son propre périmètre |
| Contrôle d'accès : `INTERDIT_AUX_JETONS`, `ADMIN_POUR_JETON`, jeton lecture = GET/HEAD/OPTIONS seulement, `request.state.jeton`, auteur `jeton:<nom>` | `services/acces.py` l.121-153, l.660-700 | il faut une **exception** : un `POST /api/rag/*` ne modifie rien, un jeton lecture doit y entrer |
| Écran des jetons dans Paramètres › Utilisateurs | `components/settings/JetonsAdmin.tsx`, `authApi.jetons/creerJeton/revoquerJeton` | y accrocher le périmètre |
| LA recherche : `recherche_hybride` → `Hybride`, `rechercher` (gate de pertinence, apprentissage, `sans_docs_wiki`) ; `_filtre_sql` filtre AVANT la limite | `services/search_service.py` | ajouter un filtre **périmètre** dans `_filtre_sql` (préfixes de chemin + catégories) |
| Extraits pour le chat : mots-clés de la question → `rechercher` (pertinents) → `passages.meilleurs_passages` + `extrait_pour` | `routers/generate.py` (`_contexte_ged`, `_requete_mots_cles`, `_recherche_mots_cles`), `services/passages.py` | base de `/rag/passages` ; à **extraire** de `generate.py` (781 lignes, plafond 800) vers un service |
| Chemins des documents : `smb://hôte/partage/…` pour les sources SMB ; filtre par préfixe indexé (`~>=~` / `~<~`) | `services/indexation_sources.py` l.158, `services/acces_base.py` l.184 | le périmètre « source » ou « partage » = un préfixe de chemin |
| Sources et partages : `Source` (`usage` = ged / rangement), `SourcePartage` ; `GET /sources`, `GET /sources/{id}/partages` | `models/source.py`, `routers/sources.py` | listes à cocher dans l'écran |
| Catégories : `GET /search/categories`, `services/categories` | `routers/search.py`, `services/categories.py` | liste à cocher ; comparaison insensible à la casse comme `_filtre_sql` |
| Journal des questions : `ouvrir` / `clore`, `auteur_de(request)` → `jeton:<nom>`, origine `chat` / `question` | `services/journal_questions.py`, `models/rag_question.py` | nouvelle origine `rag_applis` ; visible dans Journaux |
| Usage IA déclaré par fonction (`@avec_usage`), `USAGES` des prompts, `model_for(usage)` (repli sur le modèle par défaut), `usage:<intention>` relayé à l'AIGUILLEUR | `services/ollama_service.py`, `services/prompts.py` l.46, `services/runtime_config.py` | usage **`rag_applis`** ; appel local direct (patron `services/partages/proposer.py`, D6 : jamais GECO) |
| Colonnes et tables créées seules au démarrage | `database.py` (`garantir_colonnes`) | la table du périmètre suit le même chemin (`Base.metadata.create_all`) |
| Tests figés : nombre de routes (679), routes ouvertes au rôle utilisateur, prompts d'origine, usage déclaré, longueur des fonctions | `tests/test_routes_resolution.py`, `tests/data/routes_utilisateur.txt`, `test_prompts_registre.py`, `test_usage_declare.py`, `test_longueur_fonctions.py` | à mettre à jour à chaque étape |

## 2. Contrat pour les applis (stable dès l'étape 1)

Authentification : `Authorization: Bearer mato_…` (jeton **lecture**, rôle utilisateur). Réponses JSON, jamais de flux.

```
POST /api/rag/passages
  { "question": "…", "nb": 5, "taille": 1500 }          nb ≤ 10, taille ≤ 3000 caractères
  → { "question": "…", "passages": [ { "document_id", "nom", "extension", "chemin", "extrait",
        "score", "pertinence": "élevée|moyenne", "chunks": [int…] } ],
      "perimetre": { "sources": [...], "partages": [...], "categories": [...] }, "journal_id": "…" }

POST /api/rag/question                                   (étape 3)
  { "question": "…", "nb": 5 }
  → { "question", "reponse", "ancree": true|false, "sources": [ { "document_id", "nom", "chunks" } ],
      "modele", "journal_id" }

GET  /api/rag/perimetre                                  (étape 2) — ce que CE jeton peut voir
```

Refus : `401` jeton invalide ; `403 perimetre_vide` quand rien n'est coché pour le jeton (refus par défaut) ;
`403` pour un jeton `ecriture` ou `agent` ? Non : `ecriture` passe aussi (il sait déjà lire), `agent` reste
confiné à `/api/agent`. Une **session** (personne connectée) peut appeler les mêmes routes : son périmètre est
celui du filtre d'accès par dossier (RLS), rien de plus.

## 3. Étapes

### Étape 1 — Socle : périmètre par jeton, règles d'accès, `POST /api/rag/passages` (v1.394.0)

**Intention.** Une appli munie d'un jeton obtient les passages pertinents de la GED, et **seulement** ceux de
son périmètre ; sans périmètre, elle n'obtient rien. Aucune génération : embeddings seuls.

- `models/auth.py` : table `jetons_perimetre` (`jeton_id` FK CASCADE, `type` ∈ source | partage | categorie,
  `valeur`, `cree_par`, `cree_le` ; unique (jeton, type, valeur)). Pas de colonne nouvelle sur `jetons_api`.
- `services/rag_perimetre.py` : `Perimetre` (préfixes de chemin résolus depuis sources/partages + catégories),
  `charger(db, jeton_id)`, `vide`, `filtre_sql()` (préfixes par `~>=~` / `~<~`, catégories par `lower(…)`),
  `admet(document, categorie)` (seconde barrière en Python avant tout envoi).
- `services/search_service.py` : paramètre `perimetre` sur `recherche_hybride` / `rechercher`, appliqué dans
  `_filtre_sql` (avant la limite, comme la catégorie).
- `services/rag_extraits.py` : `requete_mots_cles`, `rechercher_pertinents`, `extraits_pour(question, nb,
  taille, perimetre)` — extraits de `routers/generate.py`, que `_contexte_ged` appelle désormais.
- `routers/rag.py` : `POST /rag/passages` ; journal origine `rag_applis` (sources figées, `statut`, durée).
- `services/acces.py` : `LECTURE_PAR_POST = ("/api/rag/*",)` (POST qui lisent : tolérés au jeton lecture),
  `("*", "/api/rag/*", UTILISATEUR)`, `NON_TRACEES` + `POST /api/rag/passages`.
- `routers/auth.py` : `GET/PUT /auth/jetons/{id}/perimetre` (admin ; remplace la liste entière ; audit
  `auth_jeton_perimetre`). Un jeton `agent` n'a pas de périmètre (422).
- Tests : `test_rag_perimetre.py` (filtre SQL sur SQLite et Python ; vide → 403 ; chemin hors préfixe jamais
  rendu ; catégorie hors liste jamais rendue ; comparaison insensible à la casse), `test_rag_passages.py`
  (jeton lecture → 200 ; sans Bearer → 401 ; jeton `agent` → 403 ; session utilisateur → 200 sous RLS),
  `test_auth_protection.py` (jeton lecture POST `/api/rag/passages` accepté, PUT périmètre refusé au jeton),
  routes figées (681 + routes_utilisateur), `test_architecture`, longueur des fonctions.
- Acceptation : un jeton sans périmètre reçoit `403 perimetre_vide` ; avec le seul partage `docker` coché,
  aucun passage d'un autre partage ne sort, même si la recherche le trouve ; `generate.py` perd ~80 lignes
  et le chat garde le même comportement (tests existants verts).

### Étape 2 — Écran Paramètres « Périmètre GED » du jeton + `GET /api/rag/perimetre` (v1.395.0)

**Intention.** Thomas coche, sans code, ce qu'une appli peut lire ; l'appli peut afficher ce qu'elle voit.

- `JetonsAdmin.tsx` : sous chaque jeton actif (hors `agent`), un volet « Périmètre GED » : sources GED
  (`usage = ged`), leurs partages (`GET /sources/{id}/partages`), catégories (`GET /search/categories`) ;
  cases à cocher, bouton Enregistrer, compteur « N documents visibles » (`GET /auth/jetons/{id}/perimetre`
  rend le compte). Le partage `homes` (et `home`, `homes/…`) porte la mention « personnel » et n'est pas coché
  par défaut. Libellé du jeton : « · périmètre : 2 partages, 3 catégories » ou « · aucun périmètre ».
- Backend : `GET /auth/jetons/{id}/perimetre` enrichi du compte de documents ; `GET /rag/perimetre` (jeton ou
  session : le périmètre effectif).
- Tests : `jetonsPerimetre.test.tsx` (rendu, cases, enregistrement, mention personnel), `test_rag_perimetre`
  (compte), routes figées.
- Acceptation : créer un jeton « NetSight MATO », cocher un partage, voir le compte ; `GET /rag/perimetre`
  avec ce jeton rend exactement ce qui est coché.

### Étape 3 — `POST /api/rag/question` : réponse ancrée, IA locale, usage `rag_applis` (v1.396.0)

**Intention.** L'appli obtient une réponse en français qui cite ses sources, ou l'aveu honnête qu'elles ne
disent rien ; la génération reste locale et passe par l'AIGUILLEUR sous un usage qu'il connaît.

- `services/prompts.py` : prompt `rag.applis.reponse` (usage `rag_applis`, sortie texte, contenu externe
  encadré : extraits + question) ; `USAGES` + `rag_applis` ; `runtime_config._USAGE_FAMILLE["rag_applis"] =
  "texte"` ; réglage `usage_models.rag_applis` (par défaut `usage:rag_applis` confié à l'AIGUILLEUR, cf.
  [feedback pas de modèle en dur]).
- `services/rag_reponse.py` : `@avec_usage("rag_applis")` `repondre(question, perimetre, nb)` →
  `OllamaService().generate(..., model=runtime_config.model_for("rag_applis"), think=False)`, **sans**
  `modeles_externes` (jamais GECO, comme `partages/proposer.py`). `ancree = False` quand aucun extrait.
- `routers/rag.py` : `POST /rag/question`, journal origine `rag_applis` (prompts_cles, modèle, réponse).
- `test_usage_declare.py` : `("services.rag_reponse", "repondre", "rag_applis", True)` ; `test_prompts_*` ;
  `test_rag_question.py` (sans extrait → `ancree: false`, pas d'appel IA ; avec extraits → appel local, GECO
  jamais sollicité même activé ; périmètre vide → 403).
- Acceptation : la même question, posée avec deux jetons de périmètres différents, cite des sources
  différentes ; le journal de l'AIGUILLEUR voit l'usage `rag_applis`, pas « autre ».

### Étape 4 — Journaux, aide, banc, contrat remis à NetSight MATO (v1.397.0)

**Intention.** Ce qui est demandé par les applis se voit et se juge comme les questions des personnes ; la
façon de s'y brancher est écrite une fois.

- Journaux : filtre d'origine `rag_applis` (auteur `jeton:<nom>`), retours 👍/👎 utilisables (B3) ; chiffres
  dans `GET /journaux/questions/stats` si présents.
- `docs/api-rag-applis.md` : le contrat du §2, un exemple `curl`, les refus, la marche à suivre dans
  Paramètres (créer le jeton, cocher le périmètre) ; renvoi depuis `README-UTILISATEUR.md` et la page wiki
  des jetons (BookStack, via la passerelle : à confirmer avec Thomas où la placer, cf. [[bookstack-documentation]]).
- Banc : `scripts/banc-rag-applis.sh` (pile jetable `/verify`, jeton créé par l'API, deux périmètres, les deux
  routes, 401/403/200).
- Message à la session netsight-mato : lien vers `docs/api-rag-applis.md`, nom du jeton attendu, rien d'autre
  (le client est leur code).
- Acceptation : banc vert sur la pile jetable ; doc relue ; ROADMAP piste C cochée.

## 4. Refus assumés

- Pas de flux SSE sur `/api/rag/*` : une appli veut un JSON complet.
- Pas d'écriture par ces routes (ni retours 👍/👎 par jeton dans cette version : B3 reste aux personnes).
- Pas de périmètre « document par document » pour un jeton : sources, partages, catégories suffisent (D2).
- Pas d'indexation de NetSight par la GED (D1).
- GECO n'est jamais sollicité par `/api/rag/*`, quel que soit l'état du bouton « IA GECO ».

## 5. Suivi

- [x] Étape 1 — socle + `/rag/passages` *(25/12/2026, v1.394.0)*
- [x] Étape 2 — écran Paramètres + `/rag/perimetre` *(25/12/2026, v1.395.0)*
- [x] Étape 3 — `/rag/question` *(25/12/2026, v1.396.0)*
- [x] Étape 4 — journaux, aide, banc, contrat remis à NetSight MATO *(25/12/2026, v1.397.0 ; remise du contrat = docs/api-rag-applis.md, à transmettre par Thomas à la session NetSight)*
