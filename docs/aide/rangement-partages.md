# Rangement › Partages & droits

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact (l'onglet
> « Partages & droits » retrouve l'aide par son titre). Texte rédigé le 22/12/2026 pour la v1.365.0 ; publié le 22/12 (page 299).

L'onglet **Partages & droits** du menu **Rangement** (réservé aux administrateurs) met face à face ce que le NAS
**a** aujourd'hui (ses partages, ses comptes, ses groupes et leurs droits, relevés par NetSight) et ce qu'il
**devrait avoir** : la cible. Vous décidez ligne par ligne, puis Matothèque vous remet de quoi appliquer la cible
vous-même.

**Rien n'est appliqué au NAS depuis Matothèque** : ni dans DSM, ni dans NetSight, ni sur un poste. On télécharge,
on relit, on applique à la main. **Rien ne sort de la maison** : la lecture se fait sur le réseau local, et l'IA est
celle de la maison.

## 1. Avant de commencer : brancher NetSight

Une fois, dans **Paramètres › Intégrations › NetSight (MATO) — comptes et droits du NAS** :

1. **Adresse** du serveur NetSight sur le réseau local (`http://192.168.…:8095`).
2. **Numéro du site** dont le NAS est lu (le site MATO).
3. **Clé de lecture** : dans NetSight, *Paramètres › Intégrations › Lecture par Matothèque*, choisissez le site et
   **Générez la clé**. Collez-la ici. Elle n'ouvre qu'une seule porte, la lecture des comptes et des droits de ce
   site, et elle n'est jamais réaffichée.
4. **Tester**, puis **Relever maintenant**.

Si NetSight est arrêté, **Déposer un relevé JSON** prend le fichier exporté depuis NetSight. Le relevé dit de quel NAS
il vient, quand le proxy l'a lu, et combien d'alertes son diagnostic a levées. Deux relevés identiques n'en font
qu'un : « Rien de nouveau » signifie que le NAS n'a pas changé.

## 2. D'où vient la cible

Trois sources, qui se cumulent. Chaque ligne porte son origine : *Plan du 13/11*, *Par une règle*, *Proposé par
l'IA locale* ou *Décidé à la main*.

- **Charger le gabarit du 13/11** : le plan de réorganisation du NAS tel qu'il a été écrit et discuté — les groupes
  (`grp-famille`, `grp-medias`, `grp-pro`…), la matrice des droits, la correspondance entre les partages actuels et les
  partages cibles (`Partage-Nas-Mato` devient `fam-documents`…), les lecteurs réseau du poste de Thomas. Rejouable
  autant de fois qu'on veut : il n'ajoute que ce qui manque et ne touche jamais une ligne déjà décidée.
- **Proposer (règles + IA locale)** : à partir du **relevé**, des règles fixes d'abord (retirer `everyone`, remplacer
  les personnes nommées par leur groupe, cantonner les comptes de service, retirer les lecteurs qui pointent sur
  `homes`…), puis l'IA locale pour ce que les règles ne savent pas dire (une description de partage, un domaine).
  Un nom inventé par l'IA est rejeté. **Jamais GECO** : les droits du NAS ne quittent pas la maison.
- **Règles seules** : la même chose sans l'IA, tout de suite, sans carte graphique.

« Proposer » recalcule les propositions à chaque passage, mais **ne touche ni une ligne validée, ni une refusée, ni
une corrigée**. Il a besoin d'un relevé : sans relevé, le bouton reste gris.

## 3. Les volets

Les compteurs au-dessus des volets donnent, pour toute la cible : **À décider**, **Validées**, **Refusées**.

**Arborescence.** Deux angles : **Cible**, les partages que le NAS devrait avoir, dans l'ordre de la feuille de route,
avec leur domaine (famille, pro, système, sauvegardes, DSM), ce qu'ils **reprennent** de l'actuel et leurs dossiers de
premier niveau ; **Actuel**, les partages relevés par NetSight, chacun avec les entrées de sa liste d'accès et ce qu'il
**devient**. Un partage que personne ne reprend est signalé.

**Droits.** La matrice **groupe × partage** : **É** écriture, **L** lecture, **—** rien. Une case **pleine** est validée,
en **pointillé** à décider, **barrée** refusée. Un clic sur une case l'ouvre dessous : d'où elle vient, pourquoi, et les
boutons. Un clic sur un groupe montre ses **membres**, avec la personne de Matothèque en face du compte DSM
(« Tom — Thomas »), et permet de les corriger. Les ACL de la cible ne citent que des groupes, jamais des personnes : les
groupes d'application (Photos, Drive, Matothèque…) sont listés à part, dans aucune ACL. Les comptes de service qui ont
un droit en propre (`svc-ged`, `svc-rangement`…) ont leur ligne.

**Lecteurs réseau.** Par personne, les lettres à **garder**, à **monter** sur un nouveau chemin ou à **retirer**. Ils
sont **déclarés**, pas relevés : lettre et chemin viennent du plan et de vos corrections, pas d'un poste.

**Écarts.** Ce qui sépare le NAS relevé de la cible, en quatre cartes : partages à créer ou à renommer et actuels
que la cible ne reprend pas ; groupes à créer et membres qui changent ; droits à ajouter et à retirer ; lecteurs à
monter et à retirer. Les lignes refusées n'y comptent pas. C'est un aperçu : l'ordre des gestes est dans les
**Sorties**.

**Sorties.** Voir le § 5.

## 4. Décider

Sous chaque ligne :

- **Valider** ou **Refuser**. Une ligne refusée reste visible, barrée : on ne perd rien, et « Proposer » ne la
  remettra pas.
- **Corriger** (le nom d'un partage, son domaine, une lettre de lecteur, les membres d'un groupe, ou
  **Plutôt : É L —** sur une case) : la correction **vaut validation**, signée de votre nom.
- **Remettre en question** une ligne décidée : elle redevient une proposition, la signature s'efface.
- **Tout valider ce volet** accepte d'un coup toutes les propositions du volet affiché, après confirmation.
- **Effacer les propositions** retire les lignes encore à décider du volet ; les lignes validées, refusées ou
  corrigées restent. Le gabarit ou « Proposer » les remettront.

Chaque décision garde **qui** l'a prise et **quand**.

## 5. Les sorties : appliquer la cible soi-même

Le volet **Sorties** ne prend que les lignes **validées**. Il dit combien de lignes restent à décider : elles
n'apparaissent dans aucun fichier.

**La feuille de route DSM** (`.md` ou `.pdf`). Les gestes à faire dans DSM, par phases, **dans un ordre qui ne casse
rien** :

1. retirer `everyone` des partages qu'il ouvre (`docker` en premier, pile par pile) ;
2. créer les groupes et y mettre les comptes ;
3. créer les partages nouveaux ;
4. **ajouter** les groupes et les comptes de service aux listes d'accès, **sans rien retirer encore** ;
5. retirer ensuite les personnes nommées, les groupes d'application et les membres en trop ;
6. la GED : donner la lecture à `svc-ged` dossier par dossier, puis basculer la source ;
7. retirer l'entrée `Tom` de la racine de `homes`, **en dernier** (avant, la GED perdrait des dizaines de milliers
   de fiches) ;
8. les renommages sans dépendance, puis ceux branchés à un service (Hybrid Share, licitis, Home Assistant…) avec le
   réglage du service ;
9. les lecteurs, poste par poste ; le bilan.

Chaque geste cite la **ligne validée** qui le justifie, ses dépendances, et s'il est réversible. Sans relevé NetSight,
la feuille ne peut pas comparer à l'actuel : les retraits manquent, et elle le dit.

**La référence NetSight** (`.json`). La cible validée au format de la référence que NetSight sait surveiller :
comptes, groupes, droits et listes d'accès par partage, partages nommés comme la cible. Elle sert **une fois les
gestes faits** : NetSight signale alors tout écart. Seuls les partages dont la matrice est décidée y figurent.
*Aujourd'hui, NetSight ne sait pas encore charger ce fichier : il sert à comparer, et c'est « Approuver » dans
NetSight, après les gestes, qui pose la référence.*

**Le script `net use`** (`.cmd`), un par personne. Il détache les lettres à retirer, puis remonte les autres sur le
nouveau chemin. À lancer **sur le poste de la personne, avec son compte**. Il ne contient que des `net use` ;
Matothèque ne l'exécute jamais.

## 6. Ce que Matothèque ne fait pas

- **Écrire dans DSM, dans NetSight ou sur un poste.** La clé NetSight ne sait que lire.
- **Appliquer une ligne à décider ou refusée.** Seul le validé sort.
- **Envoyer les droits du NAS à GECO.** « Proposer » n'utilise que l'IA de la maison.
- **Créer une ligne à la main.** Une case vide de la matrice n'est pas cliquable : le gabarit ou « Proposer » posent
  les lignes, vous les corrigez.
- **Toucher à `administrators`** : il garde lecture et écriture sur chaque partage. Ni à une interdiction (`deny`).

## Questions fréquentes

- **« Proposer » est gris.** Il n'y a pas de relevé NetSight. Réglez la connexion dans Paramètres › Intégrations, puis
  **Relever (NetSight)** ici, ou déposez un relevé JSON là-bas. Le gabarit, lui, se charge sans relevé.
- **« Gabarit déjà en place : rien d'ajouté. »** Tout ce que le plan du 13/11 apporte est déjà là, décidé ou non.
- **Le volet Sorties dit « Rien de validé pour l'instant ».** Validez des lignes, ou **Tout valider ce volet**.
- **Pourquoi la feuille retire `Tom` de `homes` si tard ?** C'est cette entrée qui donne aujourd'hui à la GED l'accès
  aux dossiers personnels. La retirer avant la bascule sur `svc-ged` ferait passer ces fiches en « absent ».
- **Un partage actuel est « repris par aucune cible ».** Ni le gabarit ni « Proposer » ne savent quoi en faire :
  décrivez-le à la main en corrigeant un partage cible, ou laissez-le tel quel.
- **La référence ne contient pas tous mes partages.** Un partage sans aucun droit décidé n'y entre pas : décidez sa
  matrice d'abord.
- **Le `.cmd` ne fait rien sur mon poste.** Il doit tourner avec le compte de la personne concernée, et le NAS doit
  déjà porter les nouveaux noms de partages (phase des renommages de la feuille).
