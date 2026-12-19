# Plan — Bascule automatique sur IA GECO quand PC-GAME est arrêté

> Demande de Thomas (19/12/2026) : « J'ai confiance en IA GECO. Si PC-GAME est arrêté, passer en
> IA GECO automatiquement, laisser la pastille IA GECO active dans ce cas, et mettre une pastille
> devant le service IA qui est sur IA GECO. Avec l'AIGUILLEUR, on ne devrait plus avoir de service
> en rouge. »
>
> Constat (capture du 19/12) : voyant « 2 services en panne » — **Ollama** (« IA injoignable depuis
> 3551 min », libellé lu chez l'AIGUILLEUR) et **Transcription audio**. Bouton IA LOCAL actif.

## Pourquoi c'est encore rouge malgré l'AIGUILLEUR

- Le voyant Ollama lit `GET {aiguilleur_url}/status` (`routers/system_services.py::_sonde_ollama`).
  Ce `/status` décrit **l'Ollama de PC-GAME** : PC-GAME éteint ⇒ `etat: "indisponible"` ⇒ rouge.
  C'est **juste** : l'AIGUILLEUR ne bascule pas de lui-même vers GECO (la bascule GECO est une
  décision de Matothèque, gardée par des verrous serveur — `modeles_externes.resoudre_modele_interactif`).
- La transcription locale (Voxtral, proxy 8012 sur PC-GAME) tombe avec PC-GAME : rouge aussi.
- Donc la correction est **côté Matothèque** : quand le local manque et que GECO répond, le service
  est **servi par GECO** — ni rouge, ni « en panne ».

## Décisions (recommandations appliquées par défaut — à contredire si besoin)

| # | Question | Retenu |
|---|---|---|
| D1 | Les traitements de fond (enrichissement, analyses, embeddings) basculent-ils aussi ? | **Non.** Ils attendent PC-GAME (comme « IA en pause »). Les embeddings ne peuvent PAS changer de modèle (vecteurs incompatibles). Seules les demandes **interactives** basculent — verrou déjà posé le 11/12. |
| D2 | Pour qui ? | **Administrateur seul**, comme aujourd'hui (`acteur_administrateur`). Les autres comptes restent locaux. |
| D3 | Retour au local quand PC-GAME revient ? | **Oui, automatique — seulement si la bascule était automatique.** Un choix manuel « IA GECO » n'est jamais annulé par la machine. |
| D4 | Anti-battement | Bascule après **2 lectures « indisponible » consécutives** (~40 s, la sonde AIGUILLEUR tourne toutes les 20 s) ; retour après 2 lectures « disponible ». « inconnu » (passerelle muette) **ne déclenche rien**. |
| D5 | Interrupteur | Réglage `geco_bascule_auto` (Paramètres › **Services & modèles IA**), **activé** (Thomas l'a demandé). |

## Étapes

### Étape 1 — Destination effective « auto » côté serveur (backend)

Ajouter la notion de **destination effective** : `geco` si le bouton est sur IA GECO (manuel) **ou**
si `geco_bascule_auto` est actif ET l'IA locale est confirmée indisponible (D4) ET la liste GECO
répond. Un petit état partagé **en base** (jamais en mémoire : `uvicorn --workers 2`) porte
`ia_bascule_auto_depuis` + le compteur de lectures. `destination_ia()` et la barrière d'envoi
(`ollama_service.destination_en_base`) lisent la destination effective. `GET /system/ia/destination`
renvoie en plus `motif: "manuel" | "auto"` et `depuis`. Retour automatique au local (D3).
Verrous inchangés : admin seul, interactif seul, embeddings jamais.

Acceptation : PC-GAME « indisponible » 2 fois de suite ⇒ « Auto » d'une route interactive admin résout
un modèle `geco/…` ; un compte utilisateur reste local ; un job de fond n'est jamais routé vers GECO ;
retour au local après 2 lectures « disponible » si `motif=auto`, jamais si `motif=manuel`.

### Étape 2 — Transcription interactive suit la même bascule (backend)

« Transcrire maintenant » (PLAUD et autres transcriptions demandées à l'écran) passe par GECO quand la
destination effective est GECO et que le serveur local ne répond pas. La transcription automatique
(30 min) reste locale et attend (D1).

Acceptation : Voxtral injoignable + bascule auto ⇒ la transcription demandée à l'écran part sur
`transcription_geco_modele` avec la garde GECO existante ; la tâche automatique ne part pas sur GECO.

### Étape 3 — Voyant « servi par IA GECO » au lieu de rouge (backend + frontend)

`GET /system/services` : pour **ollama** et **transcription**, si le local est `down` mais que la
destination effective est GECO et que GECO répond ⇒ `etat: "geco"` + libellé « PC-GAME arrêté — relayé
par IA GECO depuis HH:MM ». Frontend `VoyantServices` : nouvel état `geco` (pastille aux couleurs du
bouton IA GECO, mot « sur IA GECO »), **qui ne compte pas comme une panne** dans `resumeServices`. Dans la
liste, une **pastille « IA GECO »** devant le service concerné.

Acceptation : capture du 19/12 rejouée (PC-GAME éteint, GECO joignable) ⇒ voyant **sans aucun rouge**,
Ollama et Transcription marqués « IA GECO » ; GECO aussi injoignable ⇒ rouge comme avant.

### Étape 4 — Bouton IA LOCAL | IA GECO reflète la bascule auto (frontend)

`BoutonIaDestination` lit `motif` : en bascule auto, **IA GECO reste allumé** avec un petit repère
« auto » et l'info-bulle « PC-GAME arrêté depuis HH:MM — bascule automatique ; retour au local dès son
retour ». Cliquer « IA LOCAL » pendant une bascule auto est permis (choix manuel, prime sur l'auto).

Acceptation : tests vitest du bouton (manuel / auto / local) ; aucun appel direct à `navigator.clipboard`
ni `crypto.randomUUID` (règle HTTP).

### Étape 5 — Réglage, notification, documentation

Interrupteur `geco_bascule_auto` dans Paramètres › Services & modèles IA (thème existant). Une
notification (cloche) à chaque bascule et à chaque retour. Aide utilisateur (README-UTILISATEUR §7 +
page wiki IA GECO), CHANGELOG, ROADMAP.

Acceptation : réglage persistant en base et relu à chaud ; une notification par bascule (pas une par
lecture) ; doc à jour.

### Étape 6 — Recette et livraison

`/verify` (pile jetable, AIGUILLEUR simulé « indisponible » puis « disponible »), revue, puis `/livrer`
(déploiement vérifié par `verifier-deploiement.ps1`). Contrôle en prod : PC-GAME éteint ⇒ aucun rouge.
