# Rangement — premier lot `homes/Tom` : ce qui bloque, et la décision à prendre

*Écrit le 11/12/2026, la nuit, après l'étape 12 de l'épic Rangement (bascule de la prod). Rien n'a
été rangé ni ajouté au plan : le rangement et le plan de classement sont validés par **Thomas**.*

## 1. L'étape 12 est faite

- `/opt/rangement` (ancienne appli, image `ghcr.io/agestitc/rangement:0.1.0`) **arrêtée** le 11/12/2026
  par `docker compose down`. Constaté avant l'arrêt : aucun montage NAS, trois bases SQLite vides
  (12 Ko), **aucune requête en 72 h**, aucun appelant (ni Matothèque, ni cron, ni proxy : l'entrée
  NPMplus sur le port 8096 est `gecogo.tclement.fr` → NAS `192.168.42.200`, sans rapport).
- Archive avant arrêt : `/root/archives/rangement-avant-arret-20261211.tgz` sur le LXC (compose,
  `.env`, données). L'image est gardée. **Retour arrière** : `cd /opt/rangement && docker compose up -d`.
- Dépôt GitHub `AgestiTC/rangement` **archivé** (lecture seule). Le seul commit jamais poussé
  (`ad5429a`, méthode de comparaison des copies + prototype) a été poussé avant, sur la branche
  `feature/comparaison`. Désarchiver : *Settings › Danger Zone › Unarchive*.

## 2. Pourquoi le premier lot `homes/Tom` n'existe pas encore

État lu en prod le 11/12/2026 (lecture seule) :

| Constat | Valeur |
|---|---|
| Emplacement `Home-TOM` (id 3, `smb://…/homes/Tom`) | déclaré, actif, scanné chaque nuit (274 307 fichiers, ~1 To, 0 erreur) |
| Rubriques du plan pour le partage `homes` | **aucune** (les 9 rubriques existantes sont toutes dans `media`) |
| Propositions pour l'emplacement 3 | **0** |
| Lots | 1 essai du 15/11, annulé |

Sans rubrique de destination, ni les règles ni l'IA ne peuvent rien proposer. Et la destination
prévue par la conception ne se range pas aujourd'hui :

- **C10** (conception du plan, § 9) : le premier lot va de `homes/Tom` **vers
  `fam-documents/Thomas/`**, c'est-à-dire **d'un partage à un autre**.
- `services/rangement/deplacements.py` ne fait qu'un **renommage dans le même partage** ; entre deux
  partages il **refuse**, par principe (« déplacer, jamais copier puis effacer »).
- La conception exige aussi, avant tout déplacement hors des homes, de **prouver sur une copie de
  prod** que la synchro de la GED reconnaît un déplacement d'un partage à l'autre (~185 000 fiches
  changent d'adresse).

## 3. Les options

| Option | Ce que c'est | Code à écrire | Risque |
|---|---|---|---|
| **A — Rester dans `homes/Tom`** (recommandée) | Plan du partage `homes` = **ta numérotation actuelle** (`01.Agesti`, `02-données`, `03-W`, `05-donnees-remarkable`, `10-medical`, `40-Formations`, `90-Projets Informatique`…), verrouillée. Premier lot = un petit morceau de **`@@-trier URGENT`** (1 236 fichiers, 528 Go) rangé dans ces dossiers. | Petit : un « modèle de départ » pour `homes` qui reprend les dossiers de 1er niveau existants (comme `charger_modele_media`), testé. | Faible : même partage, `rename` instantané, annulable, chemins GED mis à jour par la synchro comme pour `media`. |
| B — Faire C10 tel quel | Déplacement entre partages par copie, vérification (taille + empreinte), puis mise à la corbeille de l'original. | Important : nouveau mode de déplacement, banc sur copie de prod, synchro GED inter-partages. | Revient sur le principe « jamais copier puis effacer » ; volume et durée sans commune mesure avec un `rename`. |
| C — Attendre | Rien tant que le plan NAS-MATO (`fam-documents`) n'est pas fini. | Aucun | Le chantier reste ouvert. |

**Recommandation : A**, puis B plus tard, quand le partage `fam-documents` existera et que A aura
servi de test grandeur nature (annulation, synchro GED, cloche).

## 4. Ce qu'il faut de Thomas

1. Choisir A, B ou C.
2. Si A : confirmer que ta numérotation de 1er niveau dans `homes/Tom` est bien le plan voulu, et
   choisir le premier sous-dossier de `@@-trier URGENT` à ranger (petit, pour commencer).
3. Le rangement lui-même reste à toi, dans *Rangement › Plan de classement* (calcul, validation,
   lot, annulation possible).

## 5. Décision (Thomas, 12/12/2026) : **A**, en commençant par un petit dossier de `@@@-trier URGENT`

Livré dans le code (v1.318.0) :

- *Rangement › Plan de classement*, emplacement **Home-TOM** : bouton **« Reprendre les dossiers actuels
  comme plan »** (`POST /inventaire/plan/modele/3`). Tes 23 dossiers de 1er niveau non cachés deviennent
  des rubriques **verrouillées** (rien n'est renommé), `@@@-trier URGENT` compris ; pas de `00-A-TRIER`
  en plus. Aucune règle de départ.
- Un dossier dont le nom contient « trier » est une **file d'attente** : l'IA sait que son contenu n'est
  pas rangé et lui cherche une vraie place ; une réponse « reste à trier » donne **sans place**, plus
  « en place ».
- Le 1er lot : calcul **limité au dossier** (« Limiter au dossier », 14/11) sur `@@@-trier URGENT`.

Contenu de `@@@-trier URGENT` (inventaire du 11/12) — 11 éléments : 9 fichiers isolés (≈ 68 Mo :
documents d'exploitation et d'audit clients, un tableur, un installeur, une archive ZIP, une clé de
récupération BitLocker), `@@_perso` (786 fichiers, 13 Go) et `IMB` (441 fichiers, 515 Go).
**Premier lot conseillé : les 9 fichiers isolés** (le plus petit, et tous annulables d'un clic).
`IMB` (515 Go) en dernier.

À noter : la clé BitLocker ne devrait pas rester en clair sur le NAS (la ranger dans Bitwarden puis
la supprimer), plutôt que de la classer.

