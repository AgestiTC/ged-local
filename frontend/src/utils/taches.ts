/**
 * Tâches — regroupement par échéance, libellés, aller-retour du formulaire (plan mails/agenda, D6)
 * ===============================================================================================
 * Fonctions PURES (testées). Une échéance « jour » (`echeance_journee`) est portée à 00:00 UTC de sa
 * date : on lit sa date telle quelle, sans fuseau, pour qu'elle ne glisse jamais d'un jour.
 */
import type { Tache } from '../api'

export type GroupeTache = 'retard' | 'aujourdhui' | 'semaine' | 'plus-tard' | 'sans' | 'fait'

const LIBELLES: Record<GroupeTache, string> = {
  retard: 'En retard', aujourdhui: "Aujourd'hui", semaine: '7 prochains jours', 'plus-tard': 'Plus tard',
  sans: 'Sans échéance', fait: 'Terminées récemment',
}
const ORDRE: GroupeTache[] = ['retard', 'aujourdhui', 'semaine', 'plus-tard', 'sans', 'fait']

const deux = (n: number) => String(n).padStart(2, '0')

/** « AAAA-MM-JJ » d'une date, en heure locale. */
export function jourIso(d: Date): string {
  return `${d.getFullYear()}-${deux(d.getMonth() + 1)}-${deux(d.getDate())}`
}

/** Le jour (local) de l'échéance d'une tâche, ou null. */
export function jourEcheance(t: Pick<Tache, 'echeance' | 'echeance_journee'>): string | null {
  if (!t.echeance) return null
  return t.echeance_journee ? t.echeance.slice(0, 10) : jourIso(new Date(t.echeance))
}

function ecartJours(a: string, b: string): number {
  return Math.round((Date.parse(`${a}T00:00:00Z`) - Date.parse(`${b}T00:00:00Z`)) / 86_400_000)
}

export function groupeDe(t: Tache, aujourdhui: string): GroupeTache {
  if (t.fait) return 'fait'
  const j = jourEcheance(t)
  if (!j) return 'sans'
  const e = ecartJours(j, aujourdhui)
  if (e < 0) return 'retard'
  if (e === 0) return 'aujourdhui'
  return e <= 7 ? 'semaine' : 'plus-tard'
}

/** Les groupes NON VIDES, dans l'ordre d'affichage ; l'ordre des tâches (celui du serveur) est gardé. */
export function grouper(taches: Tache[], aujourdhui: string): { cle: GroupeTache; libelle: string; taches: Tache[] }[] {
  const par = new Map<GroupeTache, Tache[]>()
  for (const t of taches) {
    const g = groupeDe(t, aujourdhui)
    par.set(g, [...(par.get(g) ?? []), t])
  }
  return ORDRE.filter(g => par.has(g)).map(g => ({ cle: g, libelle: LIBELLES[g], taches: par.get(g)! }))
}

/** « Aujourd'hui », « Demain », « Hier », sinon « lun. 1 déc. » ; « · 09:00 » si l'échéance a une heure. */
export function libelleEcheance(t: Pick<Tache, 'echeance' | 'echeance_journee'>, aujourdhui: string): string | null {
  const j = jourEcheance(t)
  if (!j || !t.echeance) return null
  const e = ecartJours(j, aujourdhui)
  let texte = e === 0 ? "Aujourd'hui" : e === 1 ? 'Demain' : e === -1 ? 'Hier'
    : new Date(`${j}T12:00:00`).toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })
  if (!t.echeance_journee) {
    const d = new Date(t.echeance)
    texte += ` · ${deux(d.getHours())}:${deux(d.getMinutes())}`
  }
  return texte
}

/** Priorité iCalendar → niveau affiché (1-4 haute, 5 moyenne, 6-9 basse, 0 aucune). */
export function niveauPriorite(p: number): 'haute' | 'moyenne' | 'basse' | null {
  if (!p) return null
  return p <= 4 ? 'haute' : p === 5 ? 'moyenne' : 'basse'
}

/** Champs du formulaire → valeur envoyée : date seule « AAAA-MM-JJ », avec heure un instant ISO, vide → null. */
export function echeanceVersApi(jour: string, heure: string): string | null {
  if (!jour) return null
  if (!heure) return jour
  return new Date(`${jour}T${heure}:00`).toISOString()
}

/** Tâche → champs du formulaire (jour et heure locaux). */
export function echeanceVersFormulaire(t: Pick<Tache, 'echeance' | 'echeance_journee'>): { jour: string; heure: string } {
  if (!t.echeance) return { jour: '', heure: '' }
  if (t.echeance_journee) return { jour: t.echeance.slice(0, 10), heure: '' }
  const d = new Date(t.echeance)
  return { jour: jourIso(d), heure: `${deux(d.getHours())}:${deux(d.getMinutes())}` }
}
