# Plan — Factures des tiers dans la GED (EDF, Foncia, Free, CDC, Veolia, Amazon…)

> **État :** plan écrit le 26/12/2026, à la demande de Thomas : « Dans la GED prévoir le pull des
> factures de tiers comme EDF, Foncia, free, CDC, Veolia, amazon.... Pouvoir intégrer des Tiers depuis
> les paramètres ». **D1 à D6 et D8 validées par Thomas le 26/12/2026, telles que recommandées.**
> **D7 reste ouverte** : qui est « CDC » (elle n'avait pas de recommandation). Rien n'est codé ; l'étape 1
> peut commencer, D7 ne la bloque pas (la catégorie d'un tiers prérempli se corrige dans Paramètres).
>
> **Étape 1 FAITE le 26/12/2026** (v1.416.0) : `models/tiers.py`, `services/tiers.py`, `routers/tiers.py`
> (`/api/tiers`, administrateur), migration 0033 (six tiers préremplis, désactivés, sans expéditeurs),
> section **Paramètres › Intégrations › Tiers et factures** (`TiersFactures.tsx`), `tests/test_tiers.py`.
> Écarts assumés :
> - **lecture par le propriétaire reportée à l'étape 5** (fiche du tiers) : avant elle, aucun écran ne la
>   montre à un non-administrateur ; toutes les routes sont donc réservées aux administrateurs ;
> - **colonnes du portail non créées** : elles arrivent à l'étape 4, avec leur garde (une colonne de secret
>   vide en attendant ne sert à rien) ;
> - **expéditeurs non préremplis** : une adresse devinée rattacherait de faux mails à l'étape 2 ;
> - la migration 0033 est **PostgreSQL seulement**, comme toutes sauf l'amorçage réseau ; le préremplissage
>   est essayé directement par les tests.
> Suivante : étape 2 (voie mail).
> Format prêt pour `/ecc:plan-orchestrate`. **Un déploiement par étape.**

## 0. Le besoin, en une phrase

Chaque facture d'un fournisseur du foyer (énergie, eau, logement, télécom, achats) arrive **seule** dans
la GED, au bon dossier, bien nommée, rattachée à son **tiers** — et un mois manquant se voit.

## 1. Ce qui existe déjà (code au 26/12/2026, v1.413.0)

| Brique | Où | Ce qu'elle fait déjà pour les factures |
|---|---|---|
| Tri des mails | `services/mail/tri.py` (v1.253.0) | catégorie **Factures** en liste fermée, règles par domaine d'expéditeur puis IA locale |
| PJ rangées | `services/mail/pieces.py` (M5, v1.260.0) | une PJ utile est proposée dans un dossier (contrat `scan_proposition`), ClamAV, rangée d'un clic, indexée |
| Traitement automatique | `plan-mails-traitement-automatique.md` (v1.387.0) | catégorie Factures : PJ rangée **si la proposition est sûre**, tâche créée avec l'échéance lue |
| Nommage | `plan-noms-documents.md` | `2026-11-12_EDF_facture-electricite.pdf` : date, émetteur, objet lus par l'IA locale |
| Règles de classement | `models/regle_classement.py` | catégorie/tags posés d'après le chemin |
| Secrets en base | `services/crypto.py` (Fernet) | identifiants chiffrés (déjà utilisé pour SMB, boîtes mail) |
| Sortie internet autorisée | veille, étape 2 (v1.412.0) | modèle « autorisation permanente, éteinte par défaut, interrupteur général, journal, pause après 10 erreurs » |

**Conséquence :** la plupart des factures (EDF, Free, Veolia, Amazon) **arrivent déjà par mail**, souvent en
PJ ou avec un lien. Le gain le plus sûr est de **reconnaître le tiers** et de ranger de façon fiable ;
aller chercher sur les sites des fournisseurs ne vient qu'ensuite, et seulement là où le mail ne suffit pas.

## 2. À trancher (recommandations)

- **D1 — Trois voies de récupération, dans cet ordre.** *Reco :* (1) **mail** — PJ et liens des mails du
  tiers, rien de nouveau côté réseau ; (2) **dépôt** — un dossier par tiers où l'on glisse les PDF
  téléchargés à la main, rattachés et renommés ; (3) **portail** — connexion à l'espace client du tiers,
  **un connecteur à la fois**, seulement pour un tiers dont le mail ne porte pas la facture.
- **D2 — Où se règlent les Tiers.** *Reco :* **Paramètres › Intégrations › Tiers et factures** (thème
  Intégrations : comptes externes). Fiche d'un tiers : nom, catégorie (énergie, eau, logement, télécom,
  achats, banque/assurance, autre), voie(s) de récupération, expéditeurs et domaines reconnus, dossier GED
  cible, périodicité attendue (mensuelle, bimestrielle, annuelle, à l'achat), propriétaire (qui le voit),
  actif. Liste **préremplie** (EDF, Foncia, Free, CDC, Veolia, Amazon) **désactivée**, à compléter.
- **D3 — Un tiers relève-t-il des Contacts ?** *Reco :* **non**, table propre `tiers` : un contact est une
  personne synchronisée (CardDAV), un tiers est un émetteur de documents. Lien facultatif vers un contact.
- **D4 — Les portails sortent sur internet.** *Reco :* même garde que la veille : **autorisation
  permanente par tiers, éteinte par défaut**, interrupteur général « Récupération des factures en ligne »,
  journal de chaque connexion, pause après 5 échecs, **jamais de nouvel essai sur une double
  authentification** (on prévient, on n'insiste pas — un compte bloqué coûte plus cher qu'une facture).
  Inscrit dans *Paramètres › Demandes Mise à jour internet*.
- **D5 — Identifiants des portails.** *Reco :* chiffrés en base (`crypto.py`), jamais relus en clair
  dans l'écran, jamais dans les journaux ; **aucun identifiant** pour les tiers en voie mail ou dépôt.
  Bitwarden reste la référence de Thomas ; pas de lecture automatique du coffre.
- **D6 — Comment écrire un connecteur portail.** *Reco :* l'étape 4 commence par un **banc** : évaluer un
  outil libre qui couvre déjà des fournisseurs français (à vérifier : *woob*, Python ; connecteurs libres
  de *Cozy Cloud*) plutôt qu'un robot de navigation maison, fragile. Un connecteur qui exige un navigateur
  complet ou un captcha est **refusé**. **Amazon** : probablement refusé (double authentification,
  conditions d'utilisation) — voie mail (« votre facture ») ou dépôt.
- **D7 — « CDC », c'est qui ?** *À préciser par Thomas* : Caisse des Dépôts (retraite, épargne), CDC
  Habitat (bailleur) ou autre. Le choix change la catégorie et la voie probable.
- **D8 — Factures manquantes.** *Reco :* d'après la périodicité attendue, la fiche du tiers montre les
  **mois sans facture** ; une notification (type `facture_manquante`, coupable par personne) seulement
  après un délai de grâce de 10 jours. Pas de lecture du montant à ce stade (idée pour plus tard).

## 2 bis. Règle commune : jamais deux fois la même facture (demande de Thomas, 26/12/2026)

> « Comme il y aura 2 entrées pour les factures, soit par mail soit par récupération, il faudra vérifier si
> elle n'est pas déjà présente sur le NAS avant de la récupérer. »

Une même facture peut arriver par le mail **et** par le portail (ou le dépôt). Avant de récupérer ou de
ranger, chaque voie vérifie qu'elle n'est **pas déjà sur le NAS** :
- **contrôle par contenu** : empreinte SHA-256 du fichier comparée aux fiches de la GED **et** à l'inventaire
  du NAS (fichiers non indexés compris) — déjà présent → simple rattachement au tiers, aucune copie ;
- **portail, avant téléchargement** : la liste des factures du site (numéro, date, montant quand il est
  donné) est comparée aux factures déjà connues du tiers ; seules les manquantes sont téléchargées. Si le site
  ne donne rien de comparable, le fichier est téléchargé en zone temporaire, comparé par empreinte, puis
  jeté s'il existe déjà ;
- **contrôle par sens** : même tiers, même date, même référence lue → « probable doublon », montré, jamais
  rangé tout seul (un PDF régénéré par le site n'a pas la même empreinte) ;
- chaque doublon évité est compté dans le journal de la voie.

Cette règle s'applique aux étapes 2, 3 et 4 ; ses tests font partie de leur acceptation.

## 3. Sécurité : ce que la récupération fait, et ne fait pas

- Voies mail et dépôt : **aucune nouvelle sortie réseau** (la boîte est déjà relevée ; le dépôt est local).
- Voie portail : sortie **seule**, vers l'adresse déclarée du tiers, par le garde réseau existant ;
  rien n'entre depuis internet ; aucun mot de passe en clair hors du processus qui se connecte.
- Tout fichier récupéré passe par **ClamAV** puis Tika, comme une PJ de mail.
- Les factures d'un tiers ne sont visibles que par son propriétaire et les personnes à qui le dossier
  GED est ouvert (filtre « Ce qu'elle voit »).

## Étape 1 — Registre des Tiers (Paramètres)

**Intention :** déclarer les tiers depuis les Paramètres, sans aucune récupération encore.

- Table `tiers` (migration numérotée) : `nom`, `categorie` (liste fermée D2), `voies` (mail, depot,
  portail), `expediteurs` (adresses et domaines), `dossier_cible`, `periodicite`, `proprietaire_id`,
  `actif` ; colonnes du portail (adresse, identifiant chiffré, autorisation) réservées à l'étape 4.
- Routes `/api/tiers` (CRUD, administrateur ; lecture pour le propriétaire), classées dans le catalogue
  des modules (`services/modules_acces.py`) et la référence `tests/data/routes_utilisateur.txt`.
- Section **Paramètres › Intégrations › Tiers et factures** (`groupe: 'integrations'`, mots de recherche
  « factures, fournisseurs, EDF, eau… ») ; préremplissage des 6 tiers cités, désactivés.
- Tests : CRUD, refus d'un non-propriétaire, préremplissage idempotent, section rattachée à un thème.

**Acceptation :** Thomas crée, modifie, désactive un tiers depuis Paramètres ; aucun appel réseau.

## Étape 2 — Voie mail : reconnaître le tiers et ranger ses factures

**Intention :** un mail d'un expéditeur déclaré est rattaché à son tiers, sa facture rangée au bon dossier.

- Le tri (`mail/tri.py`) consulte les `expediteurs` des tiers **avant** l'IA : catégorie Factures,
  `tiers_id` posé sur le mail et sur ses `mail_pieces`.
- La proposition de rangement d'une PJ d'un tiers vise son `dossier_cible`, nom
  `AAAA-MM-JJ_<Tiers>_facture.pdf` (règle de `plan-noms-documents.md`) ; confiance « sûre » → le
  traitement automatique la range (règle A2 existante), sinon clic.
- Facture en **lien** (mail sans PJ) : le lien est montré « à télécharger » sur la fiche du tiers ;
  **pas** de téléchargement automatique à cette étape (il passerait par la voie portail, étape 4).
- Rattrapage : « Rattacher le stock » relit les mails déjà relevés et les documents GED dont l'émetteur
  lu correspond au tiers (sans nouvel appel IA).
- Tests : expéditeur connu → tiers et dossier ; domaine voisin non déclaré → rien ; PJ déjà dans la GED
  (`deja`) → simple rattachement.

**Acceptation :** sur 10 mails fictifs (EDF, Free, Veolia, Amazon, un inconnu), les PJ des tiers
déclarés sont proposées dans leur dossier, bien nommées ; l'inconnu suit le tri habituel. Une facture déjà sur le NAS
(même empreinte, même hors GED) n'est pas recopiée (§ 2 bis).

## Étape 3 — Voie dépôt : glisser les PDF téléchargés à la main

**Intention :** pour un tiers sans mail utile, on dépose ses factures ; Matothèque fait le reste.

- Sur la fiche du tiers, zone de dépôt (`react-dropzone`) et dossier d'arrivée surveillé
  `…/Factures/_depot/<tiers>/` : ClamAV, Tika, nom normalisé, rangement dans `dossier_cible`, `tiers_id`.
- Doublon (même empreinte) : ignoré et signalé, jamais une seconde fiche.

**Acceptation :** trois PDF déposés pour Foncia arrivent rangés, nommés, rattachés ; un doublon est signalé.

## Étape 4 — Voie portail : banc, cadre commun, puis un tiers pilote

**Intention :** aller chercher les factures sur l'espace client d'**un** tiers choisi par Thomas, sous garde.

- **4a — Banc (sans code de prod)** : pour chaque tiers voulu, constater ce que le portail permet
  (connexion simple, double authentification, export, outil libre existant — D6) ; résultat consigné ici.
- **4b — Cadre** : autorisation par tiers + interrupteur général (D4), identifiants chiffrés (D5), journal
  « Factures récupérées », pause après 5 échecs, arrêt net sur double authentification, plafond de taille,
  tâche durable `tiers_releve` (worker ; aucun appel IA ici).
- **4c — Pilote** : un connecteur, pour le tiers retenu au banc ; les fichiers suivent la chaîne de
  l'étape 3.
- Tests : connecteur simulé (succès, mauvais mot de passe, double authentification, portail muet),
  interrupteur coupé = aucun appel, secret absent des journaux.

**Acceptation :** le tiers pilote, autorisé, ramène ses factures du mois ; coupé, il ne sort jamais ;
une facture déjà arrivée par mail n'est pas téléchargée de nouveau (§ 2 bis).

## Étape 5 — Fiche du tiers et factures manquantes

**Intention :** voir d'un coup d'œil, par tiers, les factures présentes et les mois qui manquent (D8).

- Fiche du tiers (Paramètres et GED) : factures par mois, voie d'arrivée, trous d'après la périodicité ;
  notification `facture_manquante` après 10 jours de grâce.
- Tests : périodicité mensuelle avec un mois absent → un trou ; annuelle → pas de faux trou.

**Acceptation :** un mois sans facture EDF apparaît, et ne prévient qu'une fois.

## Étape 6 — Autres connecteurs, l'aide et la recette

**Intention :** étendre tiers par tiers, sur preuve, et documenter.

- Un connecteur de plus = une sous-étape avec son banc (4a) ; un refus est consigné ici avec sa raison.
- Aide : page BookStack « Factures des tiers » (emplacement à demander à Thomas), lien depuis la section
  de Paramètres.
- Recette dans `docs/recette-en-attente.md` : un tiers par voie (mail, dépôt, portail).

**Acceptation :** l'aide est publiée et liée ; la recette est inscrite.

## Ce qui reste à Thomas

- Répondre à **D7** (qui est « CDC »). D1 à D6 et D8 sont validées (26/12/2026).
- Donner, pour chaque tiers, la voie souhaitée et l'adresse d'expédition de ses factures.
- Choisir le **tiers pilote** du portail (étape 4) après le banc.
