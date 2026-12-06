/**
 * Placement des rendez-vous dans la vue « Jour » de l'agenda — pur, testé.
 * Minutes lues sur l'horloge LOCALE (0 = minuit, 1440 = minuit suivant) : un jour de changement d'heure garde
 * ses 24 lignes, et un RDV de 9 h reste en face de 9 h.
 */
import { ajouterJours, debutJour, duJour, type EvenementVue } from './agenda'

export const MINUTES_JOUR = 24 * 60
/** Hauteur minimale d'un bloc : un RDV de 5 min reste lisible et cliquable. */
export const DUREE_MIN = 30

export interface RdvPlace<T> {
  ev: T
  /** Minutes depuis minuit : position et bas du bloc affiché. */
  haut: number
  bas: number
  /** RDV simultanés : colonne de ce bloc, sur combien. */
  colonne: number
  colonnes: number
}

export function minutesDuJour(d: Date): number {
  return d.getHours() * 60 + d.getMinutes()
}

/** Un RDV à l'heure, coupé à ce jour. */
function bornes(ev: EvenementVue, jour: Date): { debut: number; fin: number } {
  const a = new Date(ev.debut)
  const b = new Date(ev.fin)
  return {
    debut: a < debutJour(jour) ? 0 : minutesDuJour(a),
    fin: b >= ajouterJours(jour, 1) ? MINUTES_JOUR : minutesDuJour(b),
  }
}

/** Les RDV du jour : en bandeau (journée entière, ou RDV qui couvre les 24 h) et placés sur les heures. */
export function placerJour<T extends EvenementVue>(evs: T[], jour: Date): { bandeau: T[]; places: RdvPlace<T>[] } {
  const bandeau: T[] = []
  const places: RdvPlace<T>[] = []
  for (const ev of duJour(evs, jour)) {
    if (ev.journee) { bandeau.push(ev); continue }
    const { debut, fin } = bornes(ev, jour)
    if (debut === 0 && fin === MINUTES_JOUR) { bandeau.push(ev); continue }
    const haut = Math.min(debut, MINUTES_JOUR - DUREE_MIN)
    places.push({ ev, haut, bas: Math.max(fin, haut + DUREE_MIN), colonne: 0, colonnes: 1 })
  }
  places.sort((x, y) => x.haut - y.haut || y.bas - x.bas)

  // Un groupe = des blocs qui se chevauchent de proche en proche : ils se partagent la largeur.
  let groupe: RdvPlace<T>[] = []
  let finGroupe = 0
  let basColonnes: number[] = []
  const clore = () => {
    groupe.forEach(p => { p.colonnes = basColonnes.length })
    groupe = []
    basColonnes = []
  }
  for (const p of places) {
    if (p.haut >= finGroupe) { clore(); finGroupe = 0 }
    const libre = basColonnes.findIndex(bas => bas <= p.haut)
    p.colonne = libre === -1 ? basColonnes.length : libre
    basColonnes[p.colonne] = p.bas
    groupe.push(p)
    finGroupe = Math.max(finGroupe, p.bas)
  }
  clore()
  return { bandeau, places }
}

/** Minute à montrer en haut à l'ouverture : un peu avant maintenant si c'est aujourd'hui, sinon 7 h — et jamais
 *  après le premier RDV d'un autre jour. */
export function minuteDeDepart(premier: number | null, maintenant: number | null): number {
  if (maintenant !== null) return Math.max(0, maintenant - 120)
  return Math.max(0, Math.min(7 * 60, (premier ?? MINUTES_JOUR) - 30))
}
