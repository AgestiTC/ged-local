# Interroger la GED depuis une autre appli — `/api/rag/*`

> Plan : [plan-rag-applis.md](plan-rag-applis.md) (D1 à D4 tranchées par Thomas le 25/12/2026). Première appli
> cliente : **NetSight MATO**. Tout est local : les questions ne quittent jamais la maison, GECO n'est jamais
> sollicitée par ces routes, quel que soit l'état du bouton « IA GECO ».

## 1. Ce qu'il faut côté Matothèque (administrateur, dans l'interface)

1. *Paramètres › Utilisateurs › Jetons d'automates* → **Créer un jeton** : nom `NetSight MATO`, portée
   **lecture**, rôle utilisateur. Le jeton en clair (`mato_…`) n'est montré qu'une fois : le coller dans la
   configuration de l'appli cliente.
2. Sur la ligne du jeton → **Périmètre GED** : cocher les **lieux** (une source entière, ou des partages d'une
   source SMB) et, si besoin, les **catégories** qui restreignent ces lieux. Enregistrer. Le volet dit alors
   « Enregistré : … · N documents visibles ».
   - Sans lieu coché, le jeton ne voit **rien** : refus par défaut (`403 perimetre_vide`).
   - Les partages personnels (`homes`) sont marqués « personnel » et ne sont jamais cochés d'eux-mêmes.
3. Facultatif : *Paramètres › Services & modèles IA › Modèle par usage* → ligne **« Questions des autres applis
   (RAG, local seulement) »** : un modèle local, ou « Choisi par l'AIGUILLEUR » (`usage:rag_applis`). Sans
   réglage, le modèle par défaut répond.

## 2. Authentification

`Authorization: Bearer mato_…` sur chaque appel. Pas de cookie, pas de CSRF. Les réponses sont du JSON complet,
jamais un flux. Une personne connectée (cookie de session) peut appeler les mêmes routes : son périmètre est
alors celui du filtre d'accès par dossier, et `perimetre` vaut `null`.

| Code | Sens |
|------|------|
| `401` | jeton absent, inconnu, révoqué ou expiré |
| `403 perimetre_vide : …` | rien n'est coché pour ce jeton (refus par défaut) |
| `403` | jeton de **poste** (portée `agent`) : confiné à `/api/agent` |
| `409` | l'usage `rag_applis` vise un modèle GECO : refusé avant tout envoi (à corriger dans Paramètres) |
| `422` | question < 3 ou > 500 caractères, `nb` ou `taille` hors bornes |
| `502` | l'IA locale n'a pas répondu (`/rag/question` seulement) : les passages restent disponibles |

## 3. Les routes

### `GET /api/rag/perimetre` — ce que ce jeton peut lire

```json
{ "mode": "jeton", "jeton": "NetSight MATO", "vide": false,
  "entrees": [ { "type": "partage", "valeur": "<source_id>:docker" }, { "type": "categorie", "valeur": "Technique" } ],
  "resume": { "source": 0, "partage": 1, "categorie": 1 }, "nb_documents": 1248 }
```

Rendu même quand le périmètre est vide (`"vide": true`, `"nb_documents": 0`) : l'appli peut l'afficher.

### `POST /api/rag/passages` — les extraits, sans génération

```json
{ "question": "quel service expose le port 8008 ?", "nb": 5, "taille": 1500 }
```

`nb` ≤ 10 documents, `taille` 200 à 3000 caractères par extrait. Réponse :

```json
{ "question": "…",
  "passages": [ { "document_id": "…", "nom": "compose.yml", "extension": "yml",
                  "chemin": "\\\\nas\\docker\\matotheque\\compose.yml", "categorie": "Technique",
                  "extrait": "services:\n  backend:\n    ports: [\"8008:8000\"] …",
                  "score": 0.82, "pertinence": "élevée", "chunks": [3] } ],
  "perimetre": { "entrees": [...], "vide": false, "resume": {...} },
  "journal_id": "…" }
```

Seuls les documents du périmètre sortent, même si la recherche en a trouvé d'autres (seconde barrière après la
recherche). C'est la route à préférer quand l'appli a sa propre IA.

### `POST /api/rag/question` — une réponse ancrée, rédigée par l'IA locale

```json
{ "question": "quel service expose le port 8008 ?", "nb": 5, "taille": 1500 }
```

`nb` ≤ 8 (le contexte du modèle est borné). Réponse :

```json
{ "question": "…",
  "reponse": "Selon compose.yml, c'est le service backend qui publie le port 8008 (vers 8000 dans le conteneur).",
  "ancree": true,
  "sources": [ { "document_id": "…", "nom": "compose.yml", "extension": "yml",
                 "chemin": "\\\\nas\\docker\\matotheque\\compose.yml", "chunks": [3] } ],
  "modele": "ministral-3:14b", "perimetre": {...}, "journal_id": "…" }
```

- `ancree: false` : aucun document du périmètre ne répond ; `reponse` le dit en clair, `sources` est vide, et
  **aucun appel à l'IA** n'a eu lieu (`modele: null`).
- L'IA ne voit que les extraits du périmètre et la question ; elle doit citer le nom des documents et ne rien
  inventer (prompt `rag.applis.reponse` du registre, consultable dans *Paramètres › Prompts*).

## 4. Exemple

```bash
JETON='mato_…'
curl -s -H "Authorization: Bearer $JETON" https://ged.tclement.fr/api/rag/perimetre
curl -s -H "Authorization: Bearer $JETON" -H 'Content-Type: application/json' \
  -d '{"question":"quel service expose le port 8008 ?","nb":3}' https://ged.tclement.fr/api/rag/question
```

En LAN direct : `http://192.168.42.83:8008/api/…` (même backend, sans TLS).

## 5. Ce qui est journalisé

Chaque appel laisse une ligne dans *Journaux › Questions à l'IA* (origine **« Autres applis (RAG) »**, auteur
`jeton:<nom>`) : la question, les sources retenues, le modèle qui a répondu, la durée, le statut `ok` ou
`erreur`. L'administrateur peut juger la réponse (👍/👎) et la corriger comme celles des personnes ; un jeton,
lui, ne juge pas (pas d'écriture par `/api/rag/*`).

## 6. Refus assumés (plan §4)

Pas de flux SSE ; pas d'écriture ; pas de périmètre document par document (sources, partages, catégories
suffisent) ; pas d'indexation de l'appli cliente par la GED ; jamais GECO.

## 7. Banc

`bash scripts/banc-rag-applis/lancer.sh` monte une pile jetable (PostgreSQL éphémère, backend du code de la
branche, authentification active), crée deux jetons aux périmètres différents et vérifie 401 / 403 / 200 et
l'étanchéité des périmètres sur les deux routes. Sans IA locale joignable, `/rag/question` doit rendre 502 ;
avec `OLLAMA_URL=http://192.168.42.130:11434`, une vraie réponse ancrée.
