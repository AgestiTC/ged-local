/**
 * Calculs de calendrier de l'écran Agenda (plan mails/agenda, D5) — purs, testés.
 * Semaine du lundi au dimanche ; dates LOCALES du navigateur, sauf la journée entière : sa date est
 * celle du serveur (00:00 UTC), pour qu'un « 24 décembre » ne devienne jamais le 23 selon le fuseau.
 */

export type Vue = 'mois' | 'semaine' | 'jour'

export interface EvenementVue {
  debut: string
  fin: string
  journee: boolean
}

/** « 2026-11-26 » d'une date LOCALE. */
export function cleJour(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

export function debutJour(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate())
}

export function ajouterJours(d: Date, n: number): Date {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate() + n)
}

/** Le lundi de la semaine de `d`. */
export function debutSemaine(d: Date): Date {
  const jour = (d.getDay() + 6) % 7          // lundi = 0
  return ajouterJours(debutJour(d), -jour)
}

/** Les 7 jours de la semaine de `d`. */
export function joursSemaine(d: Date): Date[] {
  const l = debutSemaine(d)
  return Array.from({ length: 7 }, (_, i) => ajouterJours(l, i))
}

/** Grille du mois : 6 semaines (42 jours) à partir du lundi qui précède le 1er. */
export function grilleMois(d: Date): Date[] {
  const l = debutSemaine(new Date(d.getFullYear(), d.getMonth(), 1))
  return Array.from({ length: 42 }, (_, i) => ajouterJours(l, i))
}

/** Période à charger pour une vue : [début, fin[ en dates locales. Le jour charge sa semaine : passer au lendemain
 *  l'affiche aussitôt. */
export function periode(vue: Vue, ref: Date): { debut: Date; fin: Date } {
  if (vue !== 'mois') {
    const l = debutSemaine(ref)
    return { debut: l, fin: ajouterJours(l, 7) }
  }
  const g = grilleMois(ref)
  return { debut: g[0], fin: ajouterJours(g[41], 1) }
}

/** Avancer / reculer d'une période. */
export function decaler(vue: Vue, ref: Date, sens: 1 | -1): Date {
  if (vue === 'jour') return ajouterJours(ref, sens)
  return vue === 'semaine' ? ajouterJours(ref, 7 * sens) : new Date(ref.getFullYear(), ref.getMonth() + sens, 1)
}

export function libellePeriode(vue: Vue, ref: Date): string {
  if (vue === 'mois') return ref.toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' })
  if (vue === 'jour') return ref.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
  const j = joursSemaine(ref)
  const fin = j[6].toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })
  const debut = j[0].toLocaleDateString('fr-FR',
    j[0].getMonth() === j[6].getMonth() ? { day: 'numeric' } : { day: 'numeric', month: 'short' })
  return `${debut} – ${fin}`
}

/** Un RDV touche-t-il ce jour (local) ? Journée entière : comparaison des DATES du serveur. */
export function touche(ev: EvenementVue, jour: Date): boolean {
  if (ev.journee) {
    const k = cleJour(jour)
    return ev.debut.slice(0, 10) <= k && k < ev.fin.slice(0, 10)
  }
  const a = new Date(ev.debut).getTime()
  const b = new Date(ev.fin).getTime()
  const j0 = debutJour(jour).getTime()
  const j1 = ajouterJours(jour, 1).getTime()
  return a < j1 && (b > j0 || (a === b && a >= j0))
}

/** Les RDV d'un jour : journées entières d'abord, puis par heure de début. */
export function duJour<T extends EvenementVue>(evs: T[], jour: Date): T[] {
  return evs.filter(e => touche(e, jour)).sort((x, y) =>
    Number(y.journee) - Number(x.journee) || x.debut.localeCompare(y.debut))
}

export function heure(iso: string): string {
  return new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
}

/** « 09:00 – 10:30 », « Journée », ou sur plusieurs jours « 24 déc. → 25 déc. ». */
export function plage(ev: EvenementVue): string {
  if (ev.journee) {
    const d0 = new Date(`${ev.debut.slice(0, 10)}T12:00:00`)
    const d1 = ajouterJours(new Date(`${ev.fin.slice(0, 10)}T12:00:00`), -1)
    if (cleJour(d0) === cleJour(d1)) return 'Journée'
    const f = (d: Date) => d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
    return `${f(d0)} → ${f(d1)}`
  }
  return ev.debut === ev.fin ? heure(ev.debut) : `${heure(ev.debut)} – ${heure(ev.fin)}`
}

/** Pour le formulaire : une date locale « AAAA-MM-JJ » + « HH:MM » → instant ISO (UTC). */
export function instantLocal(jour: string, hhmm: string): string {
  const [a, m, j] = jour.split('-').map(Number)
  const [h, mi] = hhmm.split(':').map(Number)
  return new Date(a, m - 1, j, h, mi).toISOString()
}

/** Champs du formulaire de rendez-vous (création et modification). Dates et heures LOCALES. */
export interface ValeursRdv {
  titre: string
  journee: boolean
  jour: string
  /** Dernier jour (inclus). Un RDV à l'heure qui déborde sur le lendemain (22 h → 1 h) le garde. */
  jourFin: string
  heure: string
  heureFin: string
  lieu: string
  description: string
}

export interface RdvExistant extends EvenementVue {
  titre: string
  lieu: string | null
  description: string | null
}

function hhmm(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getHours())}:${p(d.getMinutes())}`
}

/** Le formulaire pré-rempli : vide sur `jour` (une heure à partir de `heure`), ou avec le RDV à modifier. */
export function valeursRdv(jour: string, ev?: RdvExistant | null, heure = '09:00'): ValeursRdv {
  if (!ev) {
    const [h, m] = heure.split(':')
    const heureFin = Number(h) >= 23 ? '23:59' : `${String(Number(h) + 1).padStart(2, '0')}:${m}`
    return { titre: '', journee: false, jour, jourFin: jour, heure, heureFin, lieu: '', description: '' }
  }
  const commun = { titre: ev.titre, lieu: ev.lieu ?? '', description: ev.description ?? '' }
  if (ev.journee) {
    const d0 = ev.debut.slice(0, 10)
    const d1 = cleJour(ajouterJours(new Date(`${ev.fin.slice(0, 10)}T12:00:00`), -1))
    return { ...commun, journee: true, jour: d0, jourFin: d1 < d0 ? d0 : d1, heure: '09:00', heureFin: '10:00' }
  }
  const a = new Date(ev.debut)
  const b = new Date(ev.fin)
  return { ...commun, journee: false, jour: cleJour(a), jourFin: cleJour(b), heure: hhmm(a), heureFin: hhmm(b) }
}

/** D5c : le formulaire pré-rempli par la proposition de l'IA (valeurs LOCALES). Une date absente → aujourd'hui,
 *  9 h – 10 h : la personne choisit (le motif affiché le lui dit). */
export function valeursDepuisMail(p: {
  titre: string; journee: boolean; jour: string | null; jour_fin: string | null
  heure: string | null; heure_fin: string | null; lieu: string | null; note: string | null
}, aujourdhui: string): ValeursRdv {
  const jour = p.jour ?? aujourdhui
  const jourFin = p.jour_fin && p.jour_fin >= jour ? p.jour_fin : jour
  return {
    titre: p.titre, journee: Boolean(p.jour) && p.journee, jour, jourFin,
    heure: p.heure ?? '09:00', heureFin: p.heure_fin ?? (p.heure ? p.heure : '10:00'),
    lieu: p.lieu ?? '', description: p.note ?? '',
  }
}

/** Changer le jour de début emporte la fin : un RDV d'un jour reste d'un jour, la fin ne précède jamais. */
export function changerJour(v: ValeursRdv, jour: string): ValeursRdv {
  const jourFin = v.jourFin === v.jour || v.jourFin < jour ? jour : v.jourFin
  return { ...v, jour, jourFin }
}

/** Ce que l'API attend : journée entière en « AAAA-MM-JJ » (fin incluse), sinon instants ISO. */
export function envoiRdv(v: ValeursRdv): {
  titre: string; journee: boolean; debut: string; fin: string; lieu: string | null; description: string | null
} {
  const base = { titre: v.titre.trim(), lieu: v.lieu.trim() || null, description: v.description.trim() || null }
  const jourFin = v.jourFin < v.jour ? v.jour : v.jourFin
  if (v.journee) return { ...base, journee: true, debut: v.jour, fin: jourFin }
  const heureFin = jourFin === v.jour && v.heureFin < v.heure ? v.heure : v.heureFin
  return { ...base, journee: false, debut: instantLocal(v.jour, v.heure), fin: instantLocal(jourFin, heureFin) }
}

// ─── Participants ↔ contacts ───────────────────────────────────────────────────────────

export interface ParticipantVue {
  nom: string | null
  email: string | null
  organisateur: boolean
  reponse: string | null
  moi?: boolean
  contact_id?: string | null
  contact_nom?: string | null
}

const REPONSES: Record<string, string> = {
  accepte: 'a accepté', refuse: 'a refusé', 'peut-etre': 'peut-être', 'en-attente': 'sans réponse',
}

/** Le nom à afficher : celui de la fiche contact d'abord (c'est le vôtre), puis celui de l'invitation. */
export function nomParticipant(p: ParticipantVue): string {
  return p.contact_nom || p.nom || p.email || 'Participant'
}

/** « organise », « a accepté »… ; vide si l'agenda ne dit rien. */
export function etatParticipant(p: ParticipantVue): string {
  if (p.organisateur) return 'organise'
  return (p.reponse && REPONSES[p.reponse]) || ''
}

/** Organisateur d'abord, puis l'ordre de l'invitation. */
export function trierParticipants<T extends ParticipantVue>(ps: T[]): T[] {
  return [...ps].sort((a, b) => Number(b.organisateur) - Number(a.organisateur))
}

/**
 * Où mène un participant : sa fiche s'il est connu (la recherche par e-mail la garde dans la liste,
 * même au-delà des 200 premières), sinon une fiche NOUVELLE pré-remplie ; rien pour vous-même.
 */
export function lienParticipant(p: ParticipantVue): string | null {
  if (p.moi) return null
  const q = new URLSearchParams()
  if (p.contact_id) {
    q.set('id', p.contact_id)
    if (p.email) q.set('q', p.email)
    return `/contacts?${q}`
  }
  if (!p.email) return null
  q.set('nouveau', '1')
  q.set('email', p.email)
  if (p.nom) q.set('nom', p.nom)
  return `/contacts?${q}`
}

/** « ?jour=2026-12-03 » → la date à afficher (midi local) ; null si absent ou invalide. */
export function jourDepuisUrl(v: string | null): Date | null {
  if (!v || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return null
  const d = new Date(`${v}T12:00:00`)
  return Number.isNaN(d.getTime()) || cleJour(d) !== v ? null : d
}

/** Ce qu'il faut d'un agenda pour savoir si Matothèque peut y poser un rendez-vous. */
export interface AgendaOuvrable {
  id: string
  type: 'caldav' | 'ics'
  libelle: string
  actif: boolean
  ecriture: boolean
  inscriptible?: boolean
}

/**
 * Les agendas où poser un rendez-vous : affichés, CalDAV, et soit l'agenda Matothèque, soit ouverts
 * aux rendez-vous dans Paramètres. L'agenda Matothèque vient en premier : c'est le choix par défaut.
 */
export function agendasOuverts<T extends AgendaOuvrable>(sources: T[]): T[] {
  return sources
    .filter(s => s.actif && s.type === 'caldav' && (s.ecriture || !!s.inscriptible))
    .sort((a, b) => Number(b.ecriture) - Number(a.ecriture))
}
