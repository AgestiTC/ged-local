/**
 * Calendrier des fêtes — étape 5 du plan docs/plan-navbar-themes-saisons.md (décision T3)
 * ======================================================================================
 * Les dates sont CALCULÉES, jamais laissées à l'IA (elle peut se tromper sur Pâques) :
 *  - Pâques par le comput grégorien (algorithme de Meeus/Jones/Butcher) ;
 *  - Mardi gras = Pâques − 47 jours ; les autres fêtes sont à date fixe.
 * Chaque thème a une PLAGE (début → fin, bornes incluses) modifiable par l'utilisateur. Une borne est
 * soit une date fixe (mois/jour), soit un décalage en jours par rapport à Pâques. Une plage dont la fin
 * précède le début enjambe le 1er janvier (Jour de l'an : 31 déc. → 2 janv.).
 *
 * Côté serveur, la tâche de nuit (étape 7) s'appuie sur `_paques` de services/conges/regles.py : les
 * deux calculs sont tenus par les mêmes dates de Pâques de référence dans leurs tests.
 */

export type Borne =
  | { type: 'fixe'; mois: number; jour: number } // mois 1-12
  | { type: 'paques'; decalage: number }          // jours après Pâques (négatif = avant)

export interface Plage {
  debut: Borne
  fin: Borne
}

/** Plages par défaut (tableau « Les thèmes proposés » du plan). Neutre n'en a pas : c'est le repli. */
export const PLAGES_PAR_DEFAUT: Record<string, Plage> = {
  'nouvel-an': { debut: { type: 'fixe', mois: 12, jour: 31 }, fin: { type: 'fixe', mois: 1, jour: 2 } },
  epiphanie: { debut: { type: 'fixe', mois: 1, jour: 3 }, fin: { type: 'fixe', mois: 1, jour: 10 } },
  chandeleur: { debut: { type: 'fixe', mois: 2, jour: 1 }, fin: { type: 'fixe', mois: 2, jour: 3 } },
  'mardi-gras': { debut: { type: 'paques', decalage: -52 }, fin: { type: 'paques', decalage: -47 } },
  paques: { debut: { type: 'paques', decalage: -7 }, fin: { type: 'paques', decalage: 1 } },
  ete: { debut: { type: 'fixe', mois: 6, jour: 21 }, fin: { type: 'fixe', mois: 8, jour: 20 } },
  rentree: { debut: { type: 'fixe', mois: 8, jour: 21 }, fin: { type: 'fixe', mois: 9, jour: 15 } },
  halloween: { debut: { type: 'fixe', mois: 10, jour: 24 }, fin: { type: 'fixe', mois: 11, jour: 1 } },
  noel: { debut: { type: 'fixe', mois: 12, jour: 1 }, fin: { type: 'fixe', mois: 12, jour: 30 } },
}

export const THEME_HORS_FETE = 'neutre'

/** Date « civile » sans heure (minuit UTC) : évite les pièges de fuseau et de changement d'heure. */
function jourCivil(annee: number, mois: number, jour: number): Date {
  return new Date(Date.UTC(annee, mois - 1, jour))
}

const UN_JOUR = 86_400_000

/** Dimanche de Pâques (calendrier grégorien) — mois 1-12. */
export function paques(annee: number): { mois: number; jour: number } {
  const a = annee % 19
  const b = Math.floor(annee / 100)
  const c = annee % 100
  const d = Math.floor(b / 4)
  const e = b % 4
  const f = Math.floor((b + 8) / 25)
  const g = Math.floor((b - f + 1) / 3)
  const h = (19 * a + b - d - g + 15) % 30
  const i = Math.floor(c / 4)
  const k = c % 4
  const l = (32 + 2 * e + 2 * i - h - k) % 7
  const m = Math.floor((a + 11 * h + 22 * l) / 451)
  const mois = Math.floor((h + l - 7 * m + 114) / 31)
  const jour = ((h + l - 7 * m + 114) % 31) + 1
  return { mois, jour }
}

/** Date d'une borne pour une année donnée. */
function dateDeBorne(b: Borne, annee: number): Date {
  if (b.type === 'fixe') return jourCivil(annee, b.mois, b.jour)
  const p = paques(annee)
  return new Date(jourCivil(annee, p.mois, p.jour).getTime() + b.decalage * UN_JOUR)
}

/** Occurrences [début, fin] de la plage qui peuvent contenir un jour de `annee` (gère le 1er janvier enjambé). */
function occurrences(plage: Plage, annee: number): [Date, Date][] {
  const res: [Date, Date][] = []
  for (const an of [annee - 1, annee]) {
    const debut = dateDeBorne(plage.debut, an)
    let fin = dateDeBorne(plage.fin, an)
    if (fin < debut) fin = dateDeBorne(plage.fin, an + 1)
    res.push([debut, fin])
  }
  return res
}

/** Le jour LOCAL de l'appareil, ramené à une date civile. */
function civil(jour: Date): Date {
  return jourCivil(jour.getFullYear(), jour.getMonth() + 1, jour.getDate())
}

/** Occurrence de la plage qui contient ce jour, ou null. */
function occurrenceContenant(plage: Plage, jour: Date): [Date, Date] | null {
  const j = civil(jour)
  return occurrences(plage, j.getUTCFullYear()).find(([d, f]) => j >= d && j <= f) ?? null
}

/** La plage contient-elle ce jour ? */
export function dansLaPlage(plage: Plage, jour: Date): boolean {
  return occurrenceContenant(plage, jour) !== null
}

/**
 * Thème du calendrier pour un jour (date LOCALE de l'appareil). Si deux plages se chevauchent (Mardi gras
 * qui tombe sur la Chandeleur quand Pâques est très tôt), la plus COURTE gagne : c'est la plus précise.
 * À durée égale, l'ordre de `plages` départage. Aucun thème → Neutre.
 */
export function themeDuCalendrier(jour: Date, plages: Record<string, Plage> = PLAGES_PAR_DEFAUT): string {
  let meilleur: string = THEME_HORS_FETE
  let meilleureDuree = Infinity
  for (const [id, plage] of Object.entries(plages)) {
    const o = occurrenceContenant(plage, jour)
    if (!o) continue
    const d = o[1].getTime() - o[0].getTime()
    if (d < meilleureDuree) {
      meilleur = id
      meilleureDuree = d
    }
  }
  return meilleur
}

/** Plages de l'utilisateur fusionnées sur les défauts (une plage absente ou mal formée garde son défaut). */
export function plagesEffectives(perso: Record<string, unknown> | null | undefined): Record<string, Plage> {
  const res: Record<string, Plage> = { ...PLAGES_PAR_DEFAUT }
  if (!perso) return res
  for (const [id, p] of Object.entries(perso)) {
    if (id in PLAGES_PAR_DEFAUT && estPlage(p)) res[id] = p
  }
  return res
}

function estBorne(b: unknown): b is Borne {
  if (!b || typeof b !== 'object') return false
  const o = b as Record<string, unknown>
  if (o.type === 'fixe') {
    const mois = o.mois as number, jour = o.jour as number
    return Number.isInteger(mois) && Number.isInteger(jour) && mois >= 1 && mois <= 12 && jour >= 1 && jour <= 31
  }
  if (o.type === 'paques') return Number.isInteger(o.decalage) && Math.abs(o.decalage as number) <= 120
  return false
}

export function estPlage(p: unknown): p is Plage {
  return !!p && typeof p === 'object' && estBorne((p as Plage).debut) && estBorne((p as Plage).fin)
}

const MOIS_COURTS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']

/** Libellé court d'une borne : « 31 déc. », « 1er févr. », « Pâques − 47 j ». */
export function libelleBorne(b: Borne): string {
  if (b.type === 'fixe') return `${b.jour === 1 ? '1er' : b.jour} ${MOIS_COURTS[b.mois - 1]}`
  if (b.decalage === 0) return 'Pâques'
  return `Pâques ${b.decalage < 0 ? '−' : '+'} ${Math.abs(b.decalage)} j`
}
