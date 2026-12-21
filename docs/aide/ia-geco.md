# IA GECO : l'IA de secours quand PC-GAME est arrêté

> 🔄 **Mise à jour du 21/12/2026** (v1.354.0) — Matothèque passe **seule** sur IA GECO quand
> PC-GAME est arrêté, et revient seule à l'IA locale quand il redémarre. Si PC-GAME tourne mais que sa
> carte est **saturée**, la demande qu'il ne peut pas prendre part elle aussi sur IA GECO.

Par défaut, toute l'IA de Matothèque tourne sur **PC-GAME**, à la maison. **IA GECO** est une IA
de confiance hébergée chez GECO : elle prend le relais pour les **demandes de l'administrateur**
quand il le choisit, ou automatiquement quand PC-GAME ne répond plus.

## Le bouton IA LOCAL / IA GECO

Il se trouve dans l'en-tête, et **seul l'administrateur le voit**.

| Ce que montre le bouton | Ce que ça veut dire |
|---|---|
| **IA LOCAL** allumé | Tout passe par PC-GAME. Situation normale. |
| **IA GECO** allumé | Tu as choisi GECO à la main. Ça reste ainsi tant que tu ne recliques pas sur **IA LOCAL**. |
| **IA GECO** allumé avec le repère **« auto »** | PC-GAME est arrêté : Matothèque est passée sur GECO toute seule. Survole le bouton pour voir depuis quelle heure. |

## Quand PC-GAME s'arrête

1. Au bout d'environ **40 secondes** sans réponse de PC-GAME, tes demandes partent sur IA GECO.
2. Le bouton s'allume sur **IA GECO « auto »** et une **notification** (cloche) te prévient.
3. Le voyant des services, en haut, **reste vert** : une pastille **IA GECO** s'affiche devant
   *Ollama* (et devant *Transcription* si un modèle de transcription GECO est réglé), avec par
   exemple « PC-GAME arrêté — relayé par IA GECO depuis 14:32 ».
4. Dès que PC-GAME répond de nouveau, Matothèque **revient seule** sur l'IA locale, et une
   seconde notification te le dit.

**À savoir :**

- **Le retour automatique ne touche jamais un choix fait à la main.** Si tu as cliqué toi-même sur
  IA GECO, Matothèque y reste. Pour profiter de la bascule automatique, laisse le bouton sur
  **IA LOCAL** : c'est la machine qui passera sur GECO et en reviendra.
- Cliquer **IA LOCAL** pendant une bascule automatique l'**arrête** : Matothèque ne repassera pas
  sur GECO avant que PC-GAME soit revenu puis reparti.
- Une simple coupure de quelques secondes ne déclenche rien : il faut **deux relevés de suite**
  dans le même sens pour basculer.

## Quand PC-GAME est saturé

PC-GAME tourne, mais sa carte graphique est occupée (transcription, jeu, vidéo…) et il ne peut pas prendre
ta demande. Matothèque l'envoie alors sur IA GECO, **elle seulement** : la suivante essaie de nouveau
PC-GAME d'abord. Le bouton reste sur **IA LOCAL**, et une notification te prévient, une fois par heure au plus.

Une **transcription PLAUD** que tu lances depuis sa fiche passe elle aussi le relais : si PC-GAME met plus de
5 minutes sur une partie du son, IA GECO transcrit le reste. Si IA GECO échoue, PC-GAME reprend.

Restent toujours sur PC-GAME, même saturé : les **courriers**, les transcriptions automatiques, un modèle local choisi à
la main, les autres utilisateurs et les traitements de fond.

L'attente avant le relais dépend de l'AIGUILLEUR. Aujourd'hui elle peut aller jusqu'à **5 minutes** ; elle
deviendra presque nulle quand il saura refuser tout de suite une demande.

## Ce qui part chez GECO, et ce qui attend PC-GAME

| Part chez GECO | Attend le retour de PC-GAME |
|---|---|
| Tes questions dans la discussion | L'indexation des nouveaux documents |
| Les rapports, comparatifs, regroupements, présentations que **tu** lances | L'enrichissement (catégories, tags, résumés) |
| Les extraits et documents joints à ces demandes | La recherche sémantique (embeddings) |
| | La lecture d'images, les traitements de nuit |
| | Les demandes des autres utilisateurs et des scripts |

Rien n'est perdu pendant l'arrêt : les traitements de fond reprennent d'eux-mêmes au retour de
PC-GAME. Un modèle local choisi à la main dans une liste reste local, même quand le bouton est
sur GECO.

## Le réglage

*Paramètres › Services & modèles IA*, sous **« Modèle GECO utilisé »** :

- **« Passer automatiquement sur IA GECO quand PC-GAME est arrêté ou saturé »** — coché par défaut.
  Décoche-le pour que Matothèque attende PC-GAME sans jamais basculer.
- Le **modèle GECO** doit être choisi : sans lui, aucune bascule (le voyant redevient rouge,
  comme avant).

## Les garde-fous

- **Administrateur seulement**, et **authentification active** : si l'authentification est
  suspendue ou éteinte (accès de secours), rien ne part chez GECO, ni à la main ni en automatique.
- Si GECO ne répond pas non plus, le message d'erreur le dit ; rien n'est renvoyé en local à ta
  place. Matothèque réinterroge GECO au plus toutes les 2 minutes.
- **Traçabilité** : chaque envoi laisse une ligne dans *Journaux › Traçabilité* (qui, quand,
  modèle, taille), **jamais le texte** envoyé. Chaque bascule et chaque retour y figurent aussi.
- GECO reçoit **du texte seulement**, 32 Mio au plus par demande.

## Mise en service (une fois)

Déjà faite en production. Pour mémoire :

- [ ] *Paramètres › Services & modèles IA › Modèles GECO / AIGUILLEUR* :
      `http://192.168.42.67:21450/modeles/externes`
- [ ] Au même endroit, choisir le **modèle GECO**
- [ ] Vérifier que l'authentification est active

## Pourquoi l'AIGUILLEUR dit « indisponible »

L'AIGUILLEUR décrit l'état de **PC-GAME**. Quand PC-GAME est éteint, il a raison de dire
« indisponible ». C'est **Matothèque** qui décide alors de passer par GECO, ce qui explique la
pastille IA GECO à la place du rouge.

Voir aussi : *IA locale : AIGUILLEUR, PC-GAME et modèles* (chapitre Exploiter).
