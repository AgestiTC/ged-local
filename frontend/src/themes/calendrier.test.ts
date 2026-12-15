/**
 * Calendrier des fêtes (étape 5) : Pâques 2024-2035 connues, fêtes mobiles, plage qui enjambe le
 * 1er janvier, chevauchement Mardi gras / Chandeleur, plages modifiées par l'utilisateur.
 */
import { describe, it, expect } from 'vitest'
import {
  paques, themeDuCalendrier, dansLaPlage, plagesEffectives, estPlage, libelleBorne, PLAGES_PAR_DEFAUT,
} from './calendrier'
import { THEMES } from './palettes.js'

/** Jour LOCAL (comme l'appareil de l'utilisateur), à midi pour rester loin de minuit. */
const j = (a: number, m: number, d: number) => new Date(a, m - 1, d, 12)

// Dates de Pâques de référence (calendrier grégorien) — les mêmes tiennent le calcul serveur.
const PAQUES: [number, number, number][] = [
  [2024, 3, 31], [2025, 4, 20], [2026, 4, 5], [2027, 3, 28], [2028, 4, 16], [2029, 4, 1],
  [2030, 4, 21], [2031, 4, 13], [2032, 3, 28], [2033, 4, 17], [2034, 4, 9], [2035, 3, 25],
]

describe('Pâques', () => {
  it.each(PAQUES)('%i : %i/%i', (a, m, d) => {
    expect(paques(a)).toEqual({ mois: m, jour: d })
  })
})

describe('thème du calendrier', () => {
  it('chaque plage par défaut correspond à un thème du catalogue', () => {
    const ids = THEMES.map((t) => t.id)
    for (const id of Object.keys(PLAGES_PAR_DEFAUT)) expect(ids).toContain(id)
  })

  it('jours du plan de recette', () => {
    expect(themeDuCalendrier(j(2027, 1, 6))).toBe('epiphanie')
    expect(themeDuCalendrier(j(2026, 2, 17))).toBe('mardi-gras') // Pâques 5 avril 2026 − 47 j
    expect(themeDuCalendrier(j(2026, 4, 5))).toBe('paques')
    expect(themeDuCalendrier(j(2026, 10, 31))).toBe('halloween')
    expect(themeDuCalendrier(j(2026, 12, 24))).toBe('noel')
  })

  it('Jour de l’an enjambe le 1er janvier', () => {
    expect(themeDuCalendrier(j(2026, 12, 31))).toBe('nouvel-an')
    expect(themeDuCalendrier(j(2027, 1, 1))).toBe('nouvel-an')
    expect(themeDuCalendrier(j(2027, 1, 2))).toBe('nouvel-an')
    expect(themeDuCalendrier(j(2027, 1, 3))).toBe('epiphanie')
    expect(themeDuCalendrier(j(2026, 12, 30))).toBe('noel')
  })

  it('bornes incluses, puis Neutre hors fête', () => {
    expect(themeDuCalendrier(j(2026, 6, 21))).toBe('ete')
    expect(themeDuCalendrier(j(2026, 8, 20))).toBe('ete')
    expect(themeDuCalendrier(j(2026, 8, 21))).toBe('rentree')
    expect(themeDuCalendrier(j(2026, 9, 15))).toBe('rentree')
    expect(themeDuCalendrier(j(2026, 9, 16))).toBe('neutre')
    expect(themeDuCalendrier(j(2026, 11, 2))).toBe('neutre')
    expect(themeDuCalendrier(j(2026, 5, 15))).toBe('neutre')
  })

  it('Mardi gras suit Pâques d’une année à l’autre', () => {
    expect(themeDuCalendrier(j(2027, 2, 9))).toBe('mardi-gras')  // Pâques 28 mars 2027
    expect(themeDuCalendrier(j(2030, 3, 5))).toBe('mardi-gras')  // Pâques 21 avril 2030
    expect(themeDuCalendrier(j(2030, 3, 6))).toBe('neutre')
  })

  it('chevauchement : la plage la plus courte gagne (Chandeleur sur Mardi gras, Pâques tôt)', () => {
    // 2035 : Pâques 25 mars → Mardi gras 6 févr., plage 1er → 6 févr. ; Chandeleur 1er → 3 févr.
    expect(themeDuCalendrier(j(2035, 2, 2))).toBe('chandeleur')
    expect(themeDuCalendrier(j(2035, 2, 4))).toBe('mardi-gras')
  })
})

describe('plages modifiées par l’utilisateur', () => {
  it('une plage valide remplace le défaut, une plage mal formée ou inconnue est ignorée', () => {
    const p = plagesEffectives({
      noel: { debut: { type: 'fixe', mois: 12, jour: 15 }, fin: { type: 'fixe', mois: 12, jour: 26 } },
      halloween: { debut: { type: 'fixe', mois: 13, jour: 1 }, fin: { type: 'fixe', mois: 11, jour: 1 } },
      inconnu: { debut: { type: 'fixe', mois: 1, jour: 1 }, fin: { type: 'fixe', mois: 1, jour: 2 } },
    })
    expect(themeDuCalendrier(j(2026, 12, 10), p)).toBe('neutre')
    expect(themeDuCalendrier(j(2026, 12, 20), p)).toBe('noel')
    expect(p.halloween).toEqual(PLAGES_PAR_DEFAUT.halloween)
    expect(p).not.toHaveProperty('inconnu')
    expect(plagesEffectives(null)).toEqual(PLAGES_PAR_DEFAUT)
  })

  it('estPlage refuse les formes douteuses', () => {
    expect(estPlage({ debut: { type: 'paques', decalage: -7 }, fin: { type: 'paques', decalage: 1 } })).toBe(true)
    expect(estPlage({ debut: { type: 'paques', decalage: 1.5 }, fin: { type: 'paques', decalage: 1 } })).toBe(false)
    expect(estPlage({ debut: { type: 'lune' }, fin: { type: 'paques', decalage: 1 } })).toBe(false)
    expect(estPlage(null)).toBe(false)
  })

  it('dansLaPlage gère une plage modifiée qui enjambe l’année', () => {
    const p = { debut: { type: 'fixe' as const, mois: 12, jour: 20 }, fin: { type: 'fixe' as const, mois: 1, jour: 6 } }
    expect(dansLaPlage(p, j(2027, 1, 5))).toBe(true)
    expect(dansLaPlage(p, j(2026, 12, 25))).toBe(true)
    expect(dansLaPlage(p, j(2027, 1, 7))).toBe(false)
  })
})

describe('libellés', () => {
  it('bornes fixes et relatives à Pâques', () => {
    expect(libelleBorne({ type: 'fixe', mois: 12, jour: 31 })).toBe('31 déc.')
    expect(libelleBorne({ type: 'fixe', mois: 2, jour: 1 })).toBe('1er févr.')
    expect(libelleBorne({ type: 'paques', decalage: -47 })).toBe('Pâques − 47 j')
    expect(libelleBorne({ type: 'paques', decalage: 1 })).toBe('Pâques + 1 j')
    expect(libelleBorne({ type: 'paques', decalage: 0 })).toBe('Pâques')
  })
})
