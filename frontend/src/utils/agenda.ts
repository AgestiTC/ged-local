/**
 * Calculs de calendrier de l'écran Agenda (plan mails/agenda, D5) — purs, testés.
 * Semaine du lundi au dimanche ; dates LOCALES du navigateur, sauf la journée entière : sa date est
 * celle du serveur (00:00 UTC), pour qu'un « 24 décembre » ne devienne jamais le 23 selon le fuseau.
 */

export type Vue = 'mois' | 'semaine'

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

/** Période à charger pour une vue : [début, fin[ en dates locales. */
export function periode(vue: Vue, ref: Date): { debut: Date; fin: Date } {
  if (vue === 'semaine') {
    const l = debutSemaine(ref)
    return { debut: l, fin: ajouterJours(l, 7) }
  }
  const g = grilleMois(ref)
  return { debut: g[0], fin: ajouterJours(g[41], 1) }
}

/** Avancer / reculer d'une période. */
export function decaler(vue: Vue, ref: Date, sens: 1 | -1): Date {
  return vue === 'semaine' ? ajouterJours(ref, 7 * sens) : new Date(ref.getFullYear(), ref.getMonth() + sens, 1)
}

export function libellePeriode(vue: Vue, ref: Date): string {
  if (vue === 'mois') return ref.toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' })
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
