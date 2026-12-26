/**
 * Définition du menu principal — donnée PURE (plan cohérence, étape 7)
 * ====================================================================
 * Le menu suit les thèmes de Paramètres (utils/themes.ts). Cette définition n'a aucune dépendance
 * à React : un test la compare aux routes de App.tsx (chaque page a son entrée, chaque entrée sa page).
 * Sidebar.tsx n'a plus qu'à la dessiner.
 *
 * Un seul nom par page : `/doc-applications` s'appelle « Réception des docs » partout, sous Intégrations › Wiki.
 *
 * Chaque entrée SANS `admin: true` est un MODULE qu'on peut fermer à une personne (plan menus par personne) :
 * son `id` doit figurer dans `backend/services/modules_acces.py` avec ses routes d'API — un test backend
 * (`tests/test_modules_acces.py`) compare les deux listes. Garder `{ id: '…', to: '…', … }` sur une ligne.
 */
import {
  BookOpen, BookText, BookUser, Boxes, CalendarDays, CheckSquare, Copy, Download, FolderOpen, HardDrive, Layers,
  LayoutGrid, Library, Link2, Mail, Mic, Notebook, PenSquare, ScanLine, ScrollText, Search, Settings, Tablet, Upload, Wrench,
  type LucideIcon,
} from 'lucide-react'
import { themeParId } from '../../utils/themes'

/** Ce qui conditionne l'affichage : rôle et services configurés. */
export interface ContexteMenu {
  admin: boolean
  /** Rôle « enfant » : les entrées `adulte` disparaissent (CHEMINS_FERMES_ENFANTS). */
  enfant?: boolean
  bookstack: boolean       // BookStack configuré (lien du wiki connu)
  huggingface: boolean     // jeton HuggingFace présent
  pageAdmin: boolean       // liens d'administration ou aide à la déclaration disponibles
  /** Menus fermés à la personne (plan menus par personne) : leurs entrées disparaissent. */
  modulesFermes?: readonly string[]
}

interface SousEntree { to: string; label: string; Icon: LucideIcon; bookstack?: boolean; titre?: string }

export interface EntreeMenu {
  id: string
  to: string
  label: string
  Icon: LucideIcon
  /** Réservée aux admins : doit rester alignée sur CHEMINS_ADMIN (utils/acces.ts) — un test le vérifie. */
  admin?: boolean
  /** Fermée au rôle « enfant » : doit rester alignée sur CHEMINS_FERMES_ENFANTS (utils/acces.ts). */
  adulte?: boolean
  condition?: 'huggingface' | 'pageAdmin'
  /** Liens de l'entrée dépliable (Wiki). */
  sousEntrees?: SousEntree[]
}

interface GroupeMenu {
  id: string
  libelle: string
  Icon: LucideIcon
  /** Groupe sans en-tête ni repli : l'entrée est directement au premier niveau (Créer). */
  seul?: boolean
  entrees: EntreeMenu[]
}

const theme = (id: Parameters<typeof themeParId>[0]) => {
  const t = themeParId(id)
  return { libelle: t.libelle, Icon: t.Icon }
}

export const MENU: readonly GroupeMenu[] = [
  { id: 'creer', libelle: 'Créer', Icon: PenSquare, seul: true, entrees: [
    { id: 'creer', to: '/', label: 'Créer', Icon: PenSquare },
  ] },
  { id: 'documents', ...theme('documents'), entrees: [
    { id: 'ged', to: '/ged', label: 'GED', Icon: FolderOpen },
    { id: 'scans', to: '/scans', label: 'Scans', Icon: ScanLine },
    { id: 'remarkable', to: '/remarkable', label: 'REMARKABLE', Icon: Tablet, admin: true },
    { id: 'plaud', to: '/plaud', label: 'PLAUD', Icon: Mic, admin: true },
    { id: 'regroupements', to: '/regroupements', label: 'Regroupements', Icon: Layers },
    { id: 'liens', to: '/liens', label: 'Liens', Icon: Link2 },
    { id: 'doublons', to: '/doublons', label: 'Doublons', Icon: Copy, admin: true },
    { id: 'rangement', to: '/rangement', label: 'Rangement', Icon: HardDrive, admin: true },
  ] },
  { id: 'communication', ...theme('communication'), entrees: [
    { id: 'mails', to: '/mails', label: 'Mails', Icon: Mail, adulte: true },
    { id: 'agenda', to: '/agenda', label: 'Agenda', Icon: CalendarDays, adulte: true },
    { id: 'taches', to: '/taches', label: 'Tâches', Icon: CheckSquare, adulte: true },
    { id: 'contacts', to: '/contacts', label: 'Contacts', Icon: BookUser, adulte: true },
  ] },
  { id: 'personnel', ...theme('personnel'), entrees: [
    { id: 'dossiers', to: '/dossiers', label: 'Dossiers', Icon: Notebook, adulte: true },
  ] },
  { id: 'integrations', ...theme('integrations'), entrees: [
    // Sans BookStack, seule « Réception des docs » subsiste : elle ne dépend pas du wiki pour recevoir.
    { id: 'wiki', to: '/wiki/livres', label: 'Wiki', Icon: BookOpen, sousEntrees: [
      { to: '/wiki/livres', label: 'Liste des livres', Icon: Library, bookstack: true },
      { to: '/wiki', label: 'Publier', Icon: Upload, bookstack: true },
      { to: '/doc-applications', label: 'Réception des docs', Icon: BookText,
        titre: 'Docs déposées par les applications : publication dans le wiki, versions' },
    ] },
    { id: 'huggingface', to: '/huggingface', label: 'HuggingFace', Icon: Boxes, admin: true, condition: 'huggingface' },
    // Téléchargements : groupe à part du 23/12 au 24/12 (v1.373.0), remis sous Intégrations à la demande de Thomas.
    // Une seule page derrière les deux entrées : /medias l'ouvre sur lycostorrent, /telechargements sur SeedMover.
    { id: 'medias', to: '/medias', label: 'Chercher un média — lycostorrent', Icon: Search, admin: true },
    { id: 'telechargements', to: '/telechargements', label: 'Téléchargements — SeedMover', Icon: Download, admin: true },
  ] },
  { id: 'administration', libelle: 'Administration', Icon: Wrench, entrees: [
    // Ouverte au rôle utilisateur : la page porte l'aide à la déclaration (décision v1.147.0, MLB y accède).
    { id: 'admin', to: '/admin', label: 'Administration', Icon: LayoutGrid, adulte: true, condition: 'pageAdmin' },
    { id: 'logs', to: '/logs', label: 'Journaux', Icon: ScrollText, admin: true },
    { id: 'settings', to: '/settings', label: 'Paramètres', Icon: Settings, admin: true },
  ] },
]

/** Entrées d'un groupe visibles dans ce contexte (rôle, services). Un groupe vide n'est pas dessiné. */
export function entreesVisibles(groupe: GroupeMenu, ctx: ContexteMenu): EntreeMenu[] {
  return groupe.entrees
    .filter(e => (ctx.admin || !e.admin) && !(ctx.enfant && e.adulte) && (!e.condition || ctx[e.condition])
      && !(ctx.modulesFermes ?? []).includes(e.id))
    .map(e => e.sousEntrees ? { ...e, sousEntrees: e.sousEntrees.filter(s => ctx.bookstack || !s.bookstack) } : e)
    .filter(e => !e.sousEntrees || e.sousEntrees.length > 0)
}

/** Tous les chemins que le menu propose (entrées + sous-entrées) — pour comparer aux routes. */
export function cheminsDuMenu(): string[] {
  return MENU.flatMap(g => g.entrees.flatMap(e => e.sousEntrees ? e.sousEntrees.map(s => s.to) : [e.to]))
}

/** Une entrée est active sur son chemin et sous ses sous-routes (« / » exclu : il ne couvrirait tout). */
export function cheminActif(pathname: string, to: string): boolean {
  return pathname === to || (to !== '/' && pathname.startsWith(to + '/'))
}

/** La page courante dépend-elle de cette entrée ? (Wiki : toutes ses pages ; Dossiers : tous les dossiers.) */
export function entreeContient(e: EntreeMenu, pathname: string): boolean {
  if (e.sousEntrees) return e.sousEntrees.some(s => cheminActif(pathname, s.to)) || pathname.startsWith('/wiki')
  return cheminActif(pathname, e.to)
}

// ─── Menus par personne (plan docs/plan-menus-par-personne.md, étape 3) ─────────────────────────

/** Modules qu'on peut fermer à une personne : les entrées sans `admin` (même liste que modules_acces.py). */
export const MODULES: readonly EntreeMenu[] = MENU.flatMap(g => g.entrees.filter(e => !e.admin))

/**
 * Le module dont relève une page (« /mails/boites » → mails, « /wiki/livres/3 » → wiki), ou null pour une
 * page commune (apparence, clés d'accès, page inconnue). « / » n'est Créer que pour lui-même. PURE.
 */
export function moduleDuChemin(pathname: string): string | null {
  return MODULES.find(e => entreeContient(e, pathname))?.id ?? null
}

/**
 * Ce module est-il ouvert à la personne ? Faux s'il lui est fermé, ou s'il est `adulte` et qu'elle est enfant.
 * Sert à masquer, DANS une page, les blocs d'un autre module (liens de la fiche, « Tâche » depuis un mail…),
 * qui répondraient 403. Confort seulement : le serveur refuse de toute façon. PURE.
 */
export function moduleOuvert(id: string, ctx: { enfant?: boolean; modulesFermes?: readonly string[] }): boolean {
  if ((ctx.modulesFermes ?? []).includes(id)) return false
  return !(ctx.enfant && MODULES.find(e => e.id === id)?.adulte)
}
