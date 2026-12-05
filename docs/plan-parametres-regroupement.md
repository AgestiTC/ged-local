# Plan — Paramètres : regrouper les sections par thème
> **État :** terminé (v1.239.0) — Paramètres rangés en 7 thèmes.

> 25/11/2026 · base = `gitea/main` v1.236.0 (`frontend/src/pages/SettingsPage.tsx`, `SETTINGS_SECTIONS`).
> La branche `feat/ia-geco` est en retard (19 sections) : **travailler dans un worktree neuf tiré de `gitea/main`**.

## Constat

Le tableau de bord de Paramètres aligne **24 cartes à plat**, dans l'ordre historique d'ajout :
« Boîtes mail » est à côté d'« Antivirus », « Prompts système » est séparé de « Services & modèles IA »,
« Utilisateurs » est à côté d'« À propos ». On ne s'y retrouve qu'avec la recherche.

## Regroupement proposé (24 sections → 7 thèmes)

| Thème | Sections (ids) |
|---|---|
| **Documents** | Sources & indexation (`set-sources`) · Recherche & pertinence (`set-recherche`) · Rangement — règles de nommage (`set-nommage`) |
| **Intelligence artificielle** | Services & modèles IA (`set-services`) · Génération — prompts & templates (`set-generation`) · Prompts système (`set-prompts-systeme`) · HuggingFace (`set-hf`) |
| **Communication** | Boîtes mail (`set-mails`) · Mailing (Mailjet) (`set-mailjet`) · Agendas et contacts (`set-dav`) · Notifications (`set-notifications`) |
| **Personnel & foyer** | Vos coordonnées (`set-profil`) · Dossiers — Parents (`set-dossiers`) · Maison — diffusion (`set-maison`) |
| **Intégrations** | Wiki BookStack (`set-wiki`) · Administration — liens (`set-admin`) |
| **Sécurité & accès** | Authentification (SSO) (`set-authentification`) · Utilisateurs (`set-utilisateurs`) · Antivirus (`set-antivirus`) |
| **Système** | Maintenance (`set-maintenance`) · Statistiques (`set-stats`) · Logs & historique (`set-logs`) · Demandes Mise à jour internet (`set-internet`) · À propos (`set-apropos`) |

Règles d'affichage :
- un intertitre par thème (icône + libellé), la grille actuelle (`auto-fill, minmax(210px,1fr)`) sous chacun ;
- la recherche filtre toujours sur titre + `mots` ; **un thème sans carte visible disparaît** (intertitre compris) ;
- « Utilisateurs » reste masqué si l'authentification est éteinte ;
- les liens profonds `?section=<id>` et les ids **ne changent pas** (aucun lien existant cassé) ;
- le fil d'ariane devient « Tous les paramètres / <Thème> / <Section> ».

## Étapes

### Step 1 — Données : rattacher chaque section à un thème

Ajouter un champ `groupe` à chaque entrée de `SETTINGS_SECTIONS` et une constante `SETTINGS_GROUPES`
(id, libellé, icône, ordre). Écrire une fonction pure `grouperSections(sections, groupes)` dans
`frontend/src/utils/` (ordre des thèmes et des sections conservé, thèmes vides retirés), testée en vitest.
Un test garantit que **chaque** section a un thème connu (une section ajoutée plus tard sans thème fait échouer le test).

### Step 2 — Interface : grille groupée avec intertitres

Rendre le tableau de bord par thème à partir de `grouperSections(sectionsVisibles, SETTINGS_GROUPES)` :
intertitre + grille par thème, message « Aucune section ne correspond » inchangé quand tout est filtré.
Fil d'ariane enrichi du thème. Mettre à jour le commentaire « l'ordre correspond à l'ordre de rendu ».
Out of scope: le contenu des sections (CollapsibleSection) et leur ordre de rendu dans le JSX.

### Step 3 — Vérifier et documenter

`/verify` sur pile jetable : capture du tableau de bord, recherche « mail » (seul le thème Communication
reste), recherche « dropbox » (Documents via `mots`), lien `?section=set-dav`, auth éteinte → Utilisateurs absent.
CHANGELOG (version mineure), ROADMAP si un item correspond, page d'aide BookStack Paramètres si elle décrit la grille.
