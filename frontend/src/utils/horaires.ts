/**
 * horaires — la grille d'une intervenante, côté écran (25/11/2026).
 * Même règle que le serveur (`services/emploi_domicile/horaires.py`), qui reste juge : ici on ne
 * fait que COMPTER pendant la saisie et signaler tôt une plage impossible.
 */
import type { GrilleHoraires, PlageHoraire } from '../api'

export const JOURS = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'] as const

const HEURE = /^([01]\d|2[0-3]):([0-5]\d)$/

export function minutes(heure: string): number | null {
  const m = HEURE.exec(heure)
  return m ? Number(m[1]) * 60 + Number(m[2]) : null
}

/** Motif en français si la plage ne peut pas être vraie, sinon null. */
export function erreurPlage(p: PlageHoraire): string | null {
  const d = minutes(p.debut), f = minutes(p.fin)
  if (d === null || f === null) return 'heure incomplète'
  return f <= d ? 'finit avant de commencer' : null
}

/** Total de la semaine en heures, arrondi au quart d'heure ; plages invalides ignorées. */
export function heuresSemaine(grille: GrilleHoraires | null | undefined): number {
  let total = 0
  for (const jour of JOURS) {
    for (const p of grille?.[jour] ?? []) {
      if (erreurPlage(p)) continue
      total += (minutes(p.fin) as number) - (minutes(p.debut) as number)
    }
  }
  return Math.round(total / 15) * 15 / 60
}

/** « 37,5 h » — format français. */
export function formatHeures(h: number): string {
  return `${h.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} h`
}

/** Plage suivante proposée : après la dernière du jour (pause d'1 h), sinon 09:00–12:00. */
export function plageSuivante(plages: PlageHoraire[]): PlageHoraire {
  const fin = plages.length ? minutes(plages[plages.length - 1].fin) : null
  if (fin === null || fin + 60 + 180 > 23 * 60 + 59) return { debut: '09:00', fin: '12:00' }
  const hhmm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
  return { debut: hhmm(fin + 60), fin: hhmm(fin + 60 + 180) }
}
