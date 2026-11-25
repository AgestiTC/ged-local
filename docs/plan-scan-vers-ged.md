# Plan — Scanner directement dans la GED (Canon G3570 + Brother ADS-1200)

> **État au 18/11/2026** : phases 0 à 2 **livrées** en v1.103.0 (+ correctifs v1.103.1 → v1.104.4) ; phase 3 (Brother) en partie ; phase 4 non planifiée.
> **25/11/2026** : ajout de la **phase 5** — proposition de rangement par l'IA (locale automatique, GECO en second avis sur clic), à coder.

> **État : phases 0, 1 et 2 codées le 11/09/2026** (guide : [setup-scanners.md](setup-scanners.md)) ;
> à brancher sur le matériel (§8). Demandé le 11/09/2026.
> Référencé depuis [ROADMAP.md](../ROADMAP.md).
> Question posée : *« Est-il possible de proposer un module dans Matothèque pour scanner
> directement dans la GED ? Scanner et déposer les scans directement dans le bon répertoire,
> avec les bons tags et déjà indexés. »*

---

## 1. Verdict en trois phrases

**Oui, c'est faisable, et 100 % local.** La partie « bon répertoire, bons tags, déjà indexé »
est déjà là aux trois quarts : c'est le pipeline d'ingestion existant (Tika + Tesseract →
catégorie/tags IA → embeddings), auquel il manque seulement une notion de **profil de scan**
(où ranger, quels tags, quel nom). La partie « déclencher le scan depuis Matothèque » dépend
du matériel : le **Canon est en réseau** et se pilote directement depuis le backend (protocole
eSCL, sans pilote) ; le **Brother est USB seulement** et passe donc forcément par le PC qui
l'héberge (soit son bouton physique + un dossier surveillé, soit un partage réseau du scanner).

---

## 2. Le matériel, ce qu'il permet vraiment

| | Canon PIXMA G3570 (MegaTank) | Brother ADS-1200 |
|---|---|---|
| Nature | multifonction jet d'encre grand public | scanner de documents dédié |
| Chargeur (ADF) | **non** — vitre A4 uniquement | **oui**, 20 feuilles, **recto-verso**, ~25 ppm |
| Connexion | **Wi-Fi** (réseau) + USB | **USB 3.0 uniquement** (le modèle Wi-Fi est l'ADS-1250W) |
| Pilotable sans PC ? | **oui** : protocole **eSCL / AirScan** (le « scan » d'AirPrint et Mopria), ou WSD — *à vérifier en 5 min, cf. §8* | **non** : toujours attaché à un ordinateur |
| Bouton physique | « Scan vers ordinateur » : demande le logiciel Canon sur un PC allumé | bouton **Start** : déclenche un profil **Brother iPrint&Scan** (PDF vers un dossier, recto-verso, page blanche ignorée…) |
| Scan vers dossier réseau depuis l'appareil | non (gamme grand public) | non (pas de réseau) |
| Pilotes | Windows (IJ Scan Utility, WIA), Linux (SANE via eSCL) | Windows TWAIN/WIA, Linux SANE (pilote Brother) |
| Son rôle dans Matothèque | la **page isolée**, le livret, la carte, ce qui ne passe pas dans un chargeur | la **liasse** : factures, courrier, contrats, relevés |

**Conséquence de conception** : les deux appareils n'appellent pas la même mécanique. Le Canon
se pilote « en direct » depuis le backend (le conteneur parle HTTP à l'imprimante sur le LAN).
Le Brother, lui, produit des PDF sur le PC ; la question est seulement **comment ces PDF
arrivent dans Matothèque** avec le bon rangement.

---

## 3. Ce qu'on ne fera PAS, et pourquoi

- ❌ **Scanner depuis le navigateur.** Aucun navigateur n'expose TWAIN/WIA ; WebUSB ne parle pas
  aux scanners et les SDK « scan dans la page » sont payants et non locaux. Le scan se déclenche
  depuis l'UI, mais c'est le **backend** qui parle au scanner.
- ❌ **Installer le pilote Brother dans le conteneur backend.** Il faudrait faire traverser l'USB
  au LXC puis à Docker : fragile, et le scanner est physiquement à côté du PC, pas du serveur.
- ❌ **Passer par les apps constructeur cloud** (Canon PRINT, Brother Mobile Connect). Tout reste
  sur le LAN ; l'invariant « 100 % local » du projet tient sans effort : eSCL est du HTTP local.
- ❌ **Réécrire un OCR.** Tika + Tesseract est déjà en place (`ocrStrategy=auto`, 300 dpi,
  `fra+eng`, cf. `storage/tika-config/tika-config.xml`) avec repli vision. Un scan est un PDF
  image comme un autre : il est OCRisé au passage.
- ❌ **Un scan silencieux qui range tout seul sans regard.** Comme pour la réorganisation
  d'arborescence : l'IA propose, l'utilisateur confirme quand le rangement n'est pas décidé à
  l'avance. Déplacer un fichier sur le NAS reste une action journalisée et annulable.

---

## 4. Ce qui existe déjà et qu'on réutilise

| Brique | Où | Ce qu'elle apporte au scan |
|---|---|---|
| Ingestion d'un fichier avec **tag pré-appliqué** | `backend/routers/upload.py` (`folder_tag`) → `services/extraction.py::process_file(folder_tag, chemin_logique, mtime_fichier)` | le scan entre par la même porte que le glisser-déposer ; `chemin_logique` permet de l'enregistrer sous son chemin NAS final |
| OCR Tesseract via Tika + repli vision | `storage/tika-config/tika-config.xml`, `extraction.py::_ocr_fallback` | texte du scan, sans code nouveau |
| Enrichissement IA (catégorie, sous-catégorie, tags, résumé, entités) | `extraction.py` (modèle par défaut `llama3.1`) | tags « métier » automatiques en plus des tags du profil ; base du mode « l'IA propose le rangement » |
| Sources local / SMB, **écriture** SMB | `services/smb_service.py` (`storeFile`, `rename`, `createDirectory`) | déposer le PDF dans le bon dossier du NAS |
| Déplacement physique journalisé + **undo** | `routers/organize.py`, `services/job_handlers.py` (`reorg_apply`, `reorg_undo`) | ranger a posteriori, sans rien perdre |
| Dossiers surveillés + synchronisation des sources | `services/folder_watcher.py`, `routers/sources.py` (`sync`) | la « boîte à scans » alimentée par le bouton du Brother |
| Tâches durables avec progression | `services/job_worker.py` (`@register`) | un scan multi-pages est un job : suivi, reprise, erreur propre |
| Antivirus à l'indexation | `services/clamav_service.py` | s'applique aux scans comme au reste |
| Pattern **connecteur** + section Paramètres | `services/connectors/base.py`, `SettingsPage.tsx` (« Sources de fichiers », « Connecteurs cloud ») | modèle pour une section « Scanners » (déclarer, tester, pastille) |
| Version d'un document (même chemin, contenu différent) | `process_file`, étape 2 | re-scanner une pièce en meilleure qualité crée une version, pas un doublon |

---

## 5. Architecture cible

```
   Canon G3570 (Wi-Fi)                Brother ADS-1200 (USB, sur le PC)
          │ eSCL (HTTP, LAN)                     │
          │                          ┌───────────┴────────────┐
          │                          │ bouton Start           │ NAPS2 « partage de
          │                          │ → iPrint&Scan → PDF    │ scanner » = serveur eSCL
          │                          │ → dossier « Scans/ »   │ sur le PC
          │                          │   (source SMB, sync)   │
          ▼                          ▼                        ▼ eSCL
   ┌──────────────────────────────────────────────────────────────────┐
   │ backend — services/scan_service.py                               │
   │   escl_client (capabilities · ScanJobs · NextDocument)           │
   │   boîte à scans (table `scans`)  ·  profils (table `scan_profils`)│
   └───────────────┬──────────────────────────────────────────────────┘
                   │ PDF + profil (destination, tags, nom)
                   ▼
   écrit à destination (source SMB / locale)  →  process_file(folder_tag=…, chemin_logique=…)
                   ▼
   OCR Tesseract → catégorie/tags/résumé IA → embeddings → GED (déjà là)
```

### Les trois objets nouveaux

**Scanner** — une entrée de configuration, comme une source : `nom`, `type` (`escl` ; plus tard
`hot_folder`), `url` (`http://192.168.42.x:80/eSCL`), capacités lues sur l'appareil (vitre /
chargeur, recto-verso, résolutions, couleur), pastille « joignable », bouton « Tester ».
La découverte mDNS/Bonjour ne traverse pas Docker : **IP saisie à la main**, avec une
**réservation DHCP** conseillée (sinon l'imprimante change d'adresse et le scanner passe rouge).

**Profil de scan** — c'est la réponse à « bon répertoire, bons tags ». Exemples : *Facture*,
*Courrier administratif*, *Santé*, *Assmat / Pajemploi*.

| champ | rôle |
|---|---|
| `nom`, `icone` | ce que l'utilisateur choisit dans la modale |
| `destination` | source (SMB/locale) + sous-dossier, ex. `smb://NAS-MATO/Documents/Factures/{annee}` |
| `tags` | liste pré-appliquée, comme `folder_tag` aujourd'hui (à généraliser en liste) |
| `modele_nom` | `{date}_{profil}_{n}.pdf` ; plus tard `{emetteur}` proposé par l'IA |
| `reglages` | dpi (300 par défaut), couleur / gris, recto-verso, format (PDF), scanner par défaut |
| `classement` | `fixe` (le profil décide) · `ia_confirme` (le scan attend en boîte, l'IA propose un profil à partir du texte OCR, l'utilisateur confirme) |
| `dossier_id` (optionnel) | rattacher automatiquement le scan à un Dossier thématique (ex. « Devenir parent ») |

**Boîte à scans** — chaque scan y passe (`recu → ocr → indexe → range`), avec sa vignette, son
profil, son nom modifiable. Elle sert à corriger avant rangement, à rattraper un scan mal
profilé, et c'est la vue « Scans » de la GED. Un scan « rangé » est un document GED comme un
autre ; la ligne `scans` garde l'origine (scanner, profil, pages, durée).

### API (esquisse)

```
GET/POST/PUT/DELETE  /api/scan/scanners            # CRUD scanners
POST   /api/scan/scanners/{id}/test                 # joignabilité + capacités
GET/POST/PUT/DELETE  /api/scan/profils              # CRUD profils
POST   /api/scan/jobs   {scanner_id, profil_id, reglages?}   # lance un scan → job durable
POST   /api/scan/jobs/{id}/page-suivante            # vitre : page suivante du même document
POST   /api/scan/jobs/{id}/terminer                 # vitre : assembler le PDF et ranger
GET    /api/scan/inbox                              # boîte à scans (statuts, vignettes)
POST   /api/scan/inbox/{id}/ranger  {profil_id?, nom?}   # (re)ranger, confirmer une proposition IA
```

### UI

- **Bouton « Scanner »** dans la GED (à côté du glisser-déposer) et dans la fiche d'un Dossier :
  modale *scanner → profil → réglages* → progression → vignette de la page → sur vitre :
  « Ajouter une page » / « Terminer » → « Rangé dans … avec les tags … ».
- **Paramètres → « Scanners »** : section jumelle de « Sources de fichiers » (liste, test,
  pastille, réglages par défaut) + gestion des profils.
- **Vue « Boîte à scans »** dans la GED : les derniers scans, leur statut, corriger / ranger.
- À vérifier par la route **HTTP** (`http://192.168.42.83:3003`) : aucun `crypto.randomUUID` ni
  `navigator.clipboard` direct — helpers `utils/uuid.ts` et `utils/clipboard.ts` (cf. CLAUDE.md).

---

## 6. Plan par phases

### Phase 0 — Aujourd'hui, zéro code : le dossier « Scans/ » surveillé

Mise en route sans toucher au code, utile dès la première semaine :

1. Créer un partage (ou sous-dossier) **`Scans/`** sur NAS-MATO, le déclarer dans **Paramètres →
   Sources de fichiers** (SMB) avec **synchronisation** activée.
2. **Brother** : dans iPrint&Scan, profil « Scan vers dossier » → `\\NAS-MATO\…\Scans`, PDF,
   300 dpi, recto-verso, **ignorer les pages blanches** ; associer au bouton **Start**.
   Geste : poser la liasse, appuyer, c'est indexé.
3. **Canon** : IJ Scan Utility → même dossier (ou depuis l'écran « Scan vers ordinateur »).

Résultat : chaque scan est **OCRisé, catégorisé, tagué par l'IA, cherchable**. Ce qui manque :
le répertoire final (tout est dans `Scans/`), les tags décidés par l'utilisateur, le nom
propre. Livrable : **`docs/setup-scanners.md`** (guide utilisateur des deux appareils).
Effort : ½ journée.

### Phase 1 — Boîte à scans + profils (le « bon répertoire, bons tags »)

Sans piloter le matériel : tout ce qui arrive dans la boîte est rangé selon un profil.

- Migration : tables `scan_profils`, `scans` (+ `scanners` vide pour la phase 2).
- La source `Scans/` devient une **boîte à scans** : tout PDF qui y arrive crée une ligne
  `scans` et est indexé (comme aujourd'hui) ; le rangement suit.
- **Rangement par profil** : déplacement SMB via le code de `reorg_apply` (journal + undo),
  nom normalisé, tags pré-appliqués (`folder_tag` → liste), `chemin_logique` mis à jour
  (pas de doublon, pas de ré-OCR).
- **Mode `ia_confirme`** : à partir de la catégorie/sous-catégorie déjà calculées, proposer le
  profil ; l'utilisateur confirme dans la vue Scans. Aucun déplacement sans clic.
- UI : vue « Boîte à scans » + gestion des profils dans Paramètres.
- Tests pytest : nommage, choix de destination, proposition IA (sans matériel).

Effort : 2 à 3 jours. **C'est la phase qui apporte le plus** : elle vaut pour les deux
appareils, et pour tout PDF déposé à la main.

### Phase 2 — Piloter le Canon G3570 depuis Matothèque (eSCL)

- `services/escl_client.py` (httpx, XML) : `ScannerCapabilities`, `ScannerStatus`, `POST
  ScanJobs`, `GET NextDocument` en boucle, formats JPEG/PDF. Aucun pilote, aucune dépendance
  lourde ; le protocole est le même que celui de `sane-airscan`.
- Job durable `scan_escl` : progression par page, timeout par page (un scan 300 dpi couleur
  peut prendre 30 à 60 s), erreurs lisibles (« capot ouvert », « occupé »).
- **Vitre = une page par passage** : le backend assemble le PDF multi-pages (img2pdf/pikepdf)
  jusqu'à « Terminer » ; la modale enchaîne « Ajouter une page ».
- Paramètres → Scanners : déclarer l'IP, tester, lire les capacités.
- Tests : faux serveur eSCL (réponses XML enregistrées) → aucun matériel en CI.

Effort : 2 à 3 jours. Prérequis : §8, points 1 et 2.

### Phase 3 — Le Brother ADS-1200, trois options (garder A + B)

| Option | Principe | Coût | Limite |
|---|---|---|---|
| **A. NAPS2 « partage de scanner »** *(recommandée)* | NAPS2 (libre, Windows) tourne sur le PC hôte et **publie le Brother en eSCL** sur le LAN → Matothèque le pilote **avec le même client que le Canon** : zéro code backend, le Brother apparaît comme un scanner de plus, on lance une liasse depuis l'UI | ~1 jour (config + tests) | le PC doit être allumé |
| **B. Bouton physique → boîte à scans** *(à garder aussi)* | c'est la Phase 0/1 : poser la liasse, appuyer sur Start, le PDF tombe dans `Scans/`, la boîte range | ½ jour | pas de choix du profil au moment du scan (mode `ia_confirme` ou rangement après coup) |
| C. **Brother branché sur le Proxmox** (USB/IP ou USB direct → LXC x86 → pilote Brother → AirSane) | rend le Brother indépendant du PC, exposé en eSCL, piloté par le même client que le Canon — **détail ci-dessous, retenu pour plus tard** | 1 à 2 jours + boîtier USB/IP (25 à 250 €) | matériel supplémentaire, pilote Brother à valider en USB/IP |

**Décision du 11/09/2026 : on garde la phase 2 (eSCL) comme voie principale dans un premier temps**, avec
3B pour le Brother. Le branchement du Brother sur le Proxmox (option C) est **documenté ici pour plus
tard**, pas planifié.

#### Plus tard : brancher le Brother sur le Proxmox (option C, détaillée)

Deux contraintes fixent le montage :

- **Le pilote Linux Brother (`brscan4` / `brscan5`) n'existe qu'en x86.** Un Raspberry Pi ne peut
  pas héberger le scanner lui-même ; le **LXC Proxmox est en x86**, c'est lui le bon hôte.
- **Le scanner n'est pas à côté du serveur.** Un câble USB 3 se limite à ~3 m ; il faut soit
  transporter l'USB sur le réseau (USB/IP), soit rapprocher le scanner du Proxmox.

```
   Brother ADS-1200 ──USB──▶ serveur USB/IP près du scanner        (ou : USB direct sur l'hôte pve)
                             (Raspberry Pi Zero 2 W + usbipd,
                              VirtualHere, ou boîtier Silex DS-600/700)
                                        │ LAN (USB/IP)
                                        ▼
                    LXC x86 dédié « scanners » sur Proxmox
                      usbip attach  →  pilote Brother SANE  →  AirSane (serveur eSCL)
                                        │ eSCL
                                        ▼
                    Matothèque (client eSCL de la phase 2, zéro code en plus)
```

| Élément | Rôle | Coût |
|---|---|---|
| Serveur USB/IP près du scanner | expose l'ADS-1200 sur le LAN | 25 € (Pi Zero 2 W) à ~250 € (Silex) |
| LXC dédié x86 (`usbip` client + `brscan` + AirSane) | attache le scanner, le publie en eSCL ; **pas dans le conteneur backend** | 0 € |
| Variante sans boîtier : USB direct sur l'hôte pve + passage USB au LXC (`lxc.cgroup2.devices.allow` / `lxc.mount.entry`) | même chose, si le scanner peut vivre près du serveur | 0 € |
| `brscan-skey` dans le LXC | capte le **bouton Start** → dépose dans la boîte à scans (3B sans PC) | 0 € |

Résultat : plus de PC allumé, le Brother devient un scanner réseau comme le Canon, l'ADF
recto-verso se pilote depuis l'UI.

**Checklist avant d'acheter / de monter :**

1. ❌ **Pas un « serveur d'impression »** (type PM1115U2 : LPR/RAW/IPP, impression seule, « no
   scan »). La fiche doit dire **USB over IP / USB device server / USB redirector**.
2. **Alimentation** : l'ADS-1200 sur son adaptateur secteur, pas sur le bus du boîtier.
3. **Pilote Brother pour ADS-1200** sur la page support Linux de Brother (`brscan4` ou
   `brscan5`, paquet amd64), puis test `scanimage -L` dans le LXC **à travers USB/IP** avant de
   figer le montage (les scanners passent bien en USB/IP — transferts bulk — mais ça se vérifie).
4. **Débit** : 25 ppm en 300 dpi gris passe sur un Pi Zero 2 W en Wi-Fi ; un Pi filaire ou un
   Silex est plus confortable.
5. **Alternative sans bricolage** si le scanner est un jour remplacé : l'**ADS-1250W** (même
   appareil, Wi-Fi + eSCL natif) s'ajoute comme le Canon, sans boîtier ni pilote.

Pour une liasse, **B est souvent le geste le plus naturel** (on ne va pas chercher une UI pour
appuyer sur un bouton) ; A sert quand on veut choisir le profil avant, ou scanner sans se lever.

### Phase 4 — Confort (non planifié, à cadrer plus tard)

- **Séparation de liasse** : page blanche ou feuille séparatrice QR → un PDF par pièce.
- **Nommage par l'IA** : `{date}_{emetteur}_{type}` lus dans le texte OCR, proposés, jamais imposés.
- ✅ *(livré le 25/11, v1.240.0 : `services/scan_doublon.py` — candidats par l'index plein texte sur les numéros distinctifs (OU), ressemblance mots + nombres ≥ 0,8 ; bandeau sur la carte, exclu de « Valider les propositions sûres », rien de supprimé)* **Doublon de re-scan** : deux scans de la même pièce n'ont pas le même SHA256 ; il faudra une
  similarité de texte (le `pertinence.py` existant peut servir) pour dire « déjà là ».
- **Scan dégradé** : contrôle croisé OCR + vision (`qwen2.5vl:7b`), cf. plan qualité OCR.
- **Scan → contributeurs** : une facture d'assmat scannée dans le profil *Pajemploi* alimente le
  contributeur `emploi-domicile` de l'aide à la déclaration.
- Redressement / rotation : laisser au pilote (NAPS2 et iPrint&Scan le font très bien).

> Le **nommage par l'IA** ci-dessus est repris et cadré dans la **phase 5**.

### Phase 5 — Proposition de rangement par l'IA (locale, et GECO en second avis) — *demandée le 25/11/2026*

> Demande : *« pour les scans (`/scans`), prévoir une proposition de rangement en fonction de la
> reconnaissance du scan par l'IA locale et/ou GECO. Laisser la gestion des modèles comme
> existante, mais la reconnaissance et l'aide à la proposition de rangement par IA est un gros
> plus. »*

**Constat (code au 25/11, v1.230.0).** La « proposition » du mode `ia_confirme`
(`scan_service.proposer_profil`) **n'appelle aucune IA** : elle compte les mots-clés du profil
retrouvés dans la catégorie, les tags et le texte. Elle est rapide et explicable, mais muette
tant que les profils n'ont pas de mots-clés, et elle ne sait choisir **qu'un profil** : ni le
sous-dossier, ni le nom, ni l'émetteur. La phase 5 ajoute une vraie **reconnaissance** du scan
(type de pièce, émetteur, date, objet) et en tire une **proposition de rangement complète**,
que l'utilisateur confirme, corrige ou refuse. Les invariants de §3 ne bougent pas : **aucun
déplacement sans clic**, journal `reorg_moves`, annulable.

#### Ce que l'IA propose, pour chaque scan de la boîte

| Élément | Exemple | Garde-fou du code |
|---|---|---|
| **Reconnaissance** | « Facture · EDF · 12/11/2026 · électricité oct. 2026 » | champs vides acceptés ; date relue par le code (format `AAAA-MM-JJ`, sinon ignorée) |
| **Profil** | *Facture* | doit être un profil **actif** existant, sinon rejeté |
| **Destination** | `Factures/2026/Énergie` | **liste fermée** : destinations des profils + leurs sous-dossiers réels (liste SMB bornée) ; hors liste = rejeté, comme `rangement.plan` |
| **Nom** | `2026-11-12_edf_facture-electricite-octobre.pdf` | **proposé par l'IA** (décision du 25/11), nettoyé par le code (ASCII, `[A-Za-z0-9_-]`, 80 car. au plus, extension d'origine gardée) ; réponse vide ou inutilisable → gabarit du profil (`modele_nom`, avec `{emetteur}` / `{type}` / `{objet}`) |
| **Tags** | `énergie`, `edf` | fusionnés à ceux du profil, jamais à leur place |
| **Confiance + raison** | 0,86 · « en-tête EDF, montant TTC, échéance » | affichées ; servent au seuil « proposition sûre » |
| **Nouveau profil** *(si aucun ne va)* | « Créer le profil *Impôts* → `Administratif/Impôts/{annee}` ? » | **jamais créé seul** : ouvre le formulaire de profil pré-rempli |

Les mots-clés actuels **restent** : ils tournent d'abord (gratuits, instantanés) et l'IA les
reçoit comme indice. Quand les deux s'accordent, la carte l'affiche (« mots-clés et IA
d'accord ») ; quand ils divergent, les deux propositions sont montrées.

#### Gestion des modèles : rien ne change

- **Aucun nouveau réglage de modèle.** Le calcul local passe par
  `runtime_config.model_for("classement_plan")` — l'usage qui choisit déjà une destination dans
  une liste fermée pour le Rangement — avec le repli « même famille » existant. Changer le
  modèle se fait là où on le fait aujourd'hui (Paramètres › Services & modèles IA).
- **La consigne** est une clé du registre (`scan.rangement` dans `services/prompts.py`) :
  versionnée et modifiable dans *Paramètres › Prompts système*, garde-fous `json_strict`,
  `ne_rien_inventer`, `francais`, budget de texte par `utils/contexte_ia.budget_documents` (le
  début du prompt ne doit pas être coupé par `num_ctx`).
- **Le passage par la file IA** est celui des autres tâches : priorité lot, plage horaire des
  tâches de fond respectée, rien de neuf côté GPU.

#### IA locale et IA GECO : qui fait quoi

| | IA **locale** (par défaut) | IA **GECO** (second avis) |
|---|---|---|
| Quand | **automatiquement**, à l'arrivée du scan dans la boîte, après l'OCR et l'enrichissement | **uniquement sur un clic** « Demander l'avis de GECO » sur une carte |
| Qui | tout utilisateur qui voit la boîte | **administrateur**, bouton *IA GECO* activé (règles de `ollama_service` : liste blanche, lecture de `ia_destination` en base, journal `sortie_geco` **avant** l'envoi) |
| Ce qui sort | rien (100 % local) | l'extrait OCR borné + la liste des destinations — montré dans la fenêtre de confirmation avant l'envoi |
| Scans sensibles | — | **autorisé avec avertissement et consentement** (décision du 25/11) : pour un scan de catégorie *santé* ou de confidentialité ≠ `normal`, la fenêtre l'annonce en clair et exige une case « J'accepte d'envoyer ce document à GECO » ; sans elle la route refuse ; le consentement est écrit au journal |
| Résultat | `scans.proposition_ia` (`par: "local"`) | même format, `par: "geco"` ; la carte montre les deux et signale l'accord ou le désaccord |

Un traitement de fond ne peut **jamais** passer par GECO (il n'ouvre pas
`sortie_geco_autorisee`) : la proposition automatique est locale par construction, même quand
le bouton général est sur *IA GECO* — même règle que « Auto reste LOCAL » du mode courrier.

#### Étapes

1. ✅ **5.1 — Contrat, stockage, validation (sans IA)** *(codée le 25/11, `services/scan_proposition.py`, branche `feat/scan-rangement-ia`)*. Colonne `scans.proposition_ia` (JSONB :
   `par`, `modele`, `version_prompt`, `cree_le`, reconnaissance, profil, destination, nom, tags,
   confiance, raison), ajoutée à chaud par `database.py`. Clé `scan.rangement` au registre.
   Fonction **pure** `valider_proposition(brut, profils, destinations)` : profil actif, destination
   dans la liste fermée, date relue, nom nettoyé, tags bornés. Construction de la liste des
   destinations candidates (destinations des profils + sous-dossiers réels, profondeur et nombre
   bornés, cache court). Tests pytest sans modèle ni NAS.
1b. ✅ **5.1b — Par utilisateur + nom par l'IA** *(codée le 25/11)*. Colonnes `scan_profils.proprietaire_id`,
   `scans.utilisateur_id` ; `{utilisateur}` dans la destination ; filtre des profils visibles ;
   nom proposé par l'IA, nettoyé, repli sur le gabarit ; clé `scan_seuil_sure` (0,8).
2. ✅ **5.2 — Proposition locale automatique** *(codée le 25/11 ; essai réel `llama3.1` : 7,9 s, facture fictive reconnue, `Factures/2026/Énergie`, nom `2026-11-12_ENERGIE_DU_SUD_facture-octobre.pdf`)*. Job durable `scan_proposition` (type de fond, file
   IA en lot) déclenché quand un scan de la boîte passe `indexe` (reconnaissance + nom, et
   dossier si le scan a déjà un utilisateur) ; à la 1ʳᵉ ouverture de la boîte, attribution du scan
   à l'utilisateur et calcul du dossier pour lui ; relance possible
   (« Reproposer ») ; échec de l'IA = carte sans proposition IA, les mots-clés restent. Fusion
   mots-clés + IA (accord / désaccord). Tests avec un faux `OllamaService`.
3. ✅ **5.3 — Second avis GECO, interactif, administrateur** *(codée le 25/11 : calculé PENDANT la requête, la route seule ouvre la sortie ; aucune tâche de fond ne peut envoyer vers GECO ; consentement tracé par `emit_strict` AVANT le journal `sortie_geco` — vérifié de bout en bout avec un faux AIGUILLEUR)*. Route
   `POST /api/scan/{id}/proposer-ia` `{destination: "local" | "geco"}` ; pour GECO : contrôle admin,
   scan sensible = avertissement + `consentement: true` exigé (journalisé), `sortie_geco_autorisee("/api/scan/proposer-ia")`, journal.
   Tests : refus non-admin, refus bouton sur LOCAL, refus d'un scan sensible sans consentement, rien n'est envoyé dans ces cas.
4. ✅ **5.4 — Boîte à scans (`/scans`)** *(codée le 25/11 : carte `PropositionScanIA`, « Valider les propositions sûres (N) » = `POST /api/scan/ranger-sures` (recontrôle chaque scan), `ranger` accepte un sous-dossier (refusé hors du profil), seuil réglable dans Paramètres › Scanners & profils (`PUT /api/scan/config {seuil_sure}`), case « Profil à moi » (un profil privé est invisible et inutilisable pour les autres) ; vu sur pile jetable)*. Carte enrichie : reconnaissance, destination + nom
   proposés, confiance, « pourquoi », badge local / GECO / accord. Gestes : **Confirmer**,
   **Modifier** (profil / sous-dossier / nom pré-remplis), **Ignorer**, « Demander l'avis de
   GECO » (admin seulement), **« Valider les propositions sûres (N) »** (confiance ≥ seuil,
   mêmes règles que « Valider tout » du Rangement). Vérifié par la route HTTP (helpers
   `utils/uuid.ts`, `utils/clipboard.ts`).
5. ✅ **5.5 — Apprendre des corrections + suggérer un profil** *(codée le 25/11 : `scans.correction_ia` notée par `ranger` quand le choix diffère de la proposition à jour ; 5 dernières corrections du MÊME utilisateur, sur des profils montrés à l'IA, dans la variable `{exemples}` de `scan.rangement` ; « Créer ce profil » ouvre le formulaire pré-rempli)*. Quand l'utilisateur change la
   destination ou le profil proposé, la correction est notée ; les dernières servent d'exemples
   à la consigne (même mécanique que les corrections d'enrichissement, B7). Si aucun profil ne
   va, l'IA propose un profil à créer (formulaire pré-rempli, jamais créé seul).
6. [~] **5.6 — Documentation** *(guide `setup-scanners.md` à jour le 25/11 (§ 2 bis) ; page d'aide rédigée : `docs/aide/scans-proposition-ia.md`, lien « Comment ça marche ? » dans la page Scans (trouvée par son titre) ; reste : Thomas la publie dans Matothèque › Utilisation)*. `docs/setup-scanners.md` (le mode `ia_confirme` devient le mode
   conseillé), page d'aide BookStack « Comment l'IA propose où ranger un scan », CHANGELOG,
   ROADMAP.

Effort : **3 à 4 jours** (5.1-5.2 : 1,5 j ; 5.3 : ½ j ; 5.4 : 1 j ; 5.5-5.6 : 1 j). Aucune
dépendance matérielle : testable avec n'importe quel PDF déposé dans la boîte.

**Décisions de Thomas (25/11/2026)** :

- **(a) Seuil « proposition sûre » : 0,8, réglable** dans *Paramètres › Scanners & profils*
  (clé `scan_seuil_sure`, base > env, à chaud). « Valider les propositions sûres » reste un clic.
- **(b) GECO sur un scan sensible : autorisé, avec avertissement + consentement explicite**
  (voir le tableau ci-dessus). GECO reste réservé à l'administrateur (règle du plan IA GECO).
- **(c) Proposition sur chaque scan, validée par l'utilisateur.** L'IA **nomme le fichier** et
  **propose où le classer, en fonction de l'utilisateur connecté** :
  - **profils « à moi » ou « partagés »** : `scan_profils.proprietaire_id` (NULL = partagé) ; un
    utilisateur ne se voit proposer que ses profils et les profils partagés ;
  - **dossier perso** : `{utilisateur}` dans la destination d'un profil (compte DSM de la personne,
    `utilisateurs.identifiant`, nettoyé), ex. `smb://NAS/homes/{utilisateur}/Factures/{annee}` →
    `homes/Tom/Factures/2026` pour Tom ; sans utilisateur connu, ce profil n'est pas proposable ;
  - **scan arrivé seul** (bouton du Brother, dépôt dans `Scans/`) : l'IA le **reconnaît et le
    nomme dès l'arrivée** (ça ne dépend de personne) ; le **dossier est proposé au premier
    utilisateur qui ouvre la boîte**, et le scan lui est alors attribué (`scans.utilisateur_id`).
    Un scan lancé depuis l'UI (eSCL) appartient d'office à celui qui l'a lancé.

---

## 7. Effort et ordre recommandé

| Phase | Effort | Dépend de | Valeur |
|---|---|---|---|
| 0 — dossier surveillé | ½ j | rien | indexé + OCR + tags IA dès maintenant |
| 1 — boîte + profils | 2-3 j | rien (aucun matériel) | **le cœur de la demande** : bon répertoire, bons tags |
| 2 — Canon eSCL | 2-3 j | §8 (1)(2) | scan d'une page depuis l'UI, sans PC |
| 3A — Brother via NAPS2 | 1 j | phase 2, PC hôte | liasse depuis l'UI |
| 3B — Brother bouton | ½ j | phase 1 | liasse d'un geste |
| 5 — rangement proposé par l'IA | 3-4 j | phase 1 (aucun matériel) | le scan arrive **déjà reconnu**, avec dossier et nom proposés ; un clic pour ranger |

Ordre retenu le 11/09/2026 : **0 → 1 → 2 → 3B → 3A**, l'option C (Brother sur le Proxmox)
documentée pour plus tard. Les phases 0 et 1 rendent déjà le service demandé ; la phase 2 est la
voie principale (eSCL) et sert ensuite telle quelle au Brother, quel que soit son hôte.

---

## 8. À vérifier AVANT de coder la phase 2 (15 minutes, avec le matériel)

1. **Le Canon parle-t-il eSCL ?** Depuis un PC du LAN (ports 80, 443 ou 8080 selon firmware) :
   ```
   curl -s http://<ip-du-canon>/eSCL/ScannerCapabilities
   ```
   Un XML `<scan:ScannerCapabilities>` = feu vert. Sinon : WSD (plus lourd) ou le pilote Canon
   sur PC, et la phase 2 devient « Canon via NAPS2 partagé », comme le Brother.
2. **Le conteneur backend joint-il l'imprimante ?** Depuis le LXC :
   ```
   docker compose -f /opt/docflow/docker-compose.yml exec -T backend \
     python -c "import httpx;print(httpx.get('http://<ip-du-canon>/eSCL/ScannerCapabilities',timeout=5).status_code)"
   ```
3. **Sur vitre, quel format rend le Canon ?** (JPEG par page attendu ; PDF direct = tant mieux.)
4. **NAPS2 partage bien le Brother en eSCL** (menu *Partager*), et le pilote Brother est vu
   (TWAIN ou WIA) sur le PC hôte.
5. **Où ranger physiquement** : quel partage NAS-MATO, quelle arborescence de départ pour les
   profils (Factures / Administratif / Santé / Enfant…). À décider avec l'utilisateur ; les
   profils sont modifiables ensuite.

---

## 9. Risques et limites, dits avant

- **Canon sans chargeur** : une page par passage, on ne scanne pas une liasse dessus.
- **Brother = PC allumé**, tant que l'option C (Brother sur le Proxmox, §6) n'est pas montée.
- **Adresse IP** : pas de découverte automatique depuis Docker ; réservation DHCP obligatoire
  pour ne pas perdre le scanner.
- **Variantes eSCL** : chaque constructeur a ses écarts (formats, `InputSource`, `ColorMode`) ;
  le client doit lire les capacités plutôt que supposer.
- **Taille des PDF** : 300 dpi couleur = lourd ; les profils « texte » passent en gris.
- **Re-scans** : le SHA256 ne repère pas un doublon de scan (Phase 4).
- **Rien de nouveau côté sortie Internet** : eSCL, SMB et NAPS2 sont sur le LAN ; seule
  l'installation de NAPS2 / iPrint&Scan est un téléchargement, fait par l'utilisateur.
