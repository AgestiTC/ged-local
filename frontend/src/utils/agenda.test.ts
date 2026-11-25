import { describe, expect, it } from 'vitest'
import {
  cleJour, debutSemaine, decaler, duJour, grilleMois, instantLocal, joursSemaine, periode, plage, touche,
} from './agenda'

describe("calculs de l'agenda", () => {
  it('commence la semaine le lundi', () => {
    expect(cleJour(debutSemaine(new Date(2026, 10, 26)))).toBe('2026-11-23')   // jeudi 26 → lundi 23
    expect(cleJour(debutSemaine(new Date(2026, 10, 29)))).toBe('2026-11-23')   // dimanche 29
    expect(joursSemaine(new Date(2026, 10, 26)).map(cleJour)).toEqual(
      ['2026-11-23', '2026-11-24', '2026-11-25', '2026-11-26', '2026-11-27', '2026-11-28', '2026-11-29'])
  })

  it('construit la grille du mois sur 6 semaines', () => {
    const g = grilleMois(new Date(2026, 10, 15))
    expect(g).toHaveLength(42)
    expect(cleJour(g[0])).toBe('2026-10-26')        // le lundi avant le 1er novembre (dimanche)
    expect(cleJour(g[41])).toBe('2026-12-06')
    const p = periode('mois', new Date(2026, 10, 15))
    expect(cleJour(p.debut)).toBe('2026-10-26')
    expect(cleJour(p.fin)).toBe('2026-12-07')
  })

  it('avance et recule', () => {
    expect(cleJour(decaler('semaine', new Date(2026, 10, 26), 1))).toBe('2026-12-03')
    expect(cleJour(decaler('mois', new Date(2026, 11, 26), 1))).toBe('2027-01-01')
  })

  it('place une journée entière sur ses dates, sans glisser', () => {
    const noel = { debut: '2026-12-24T00:00:00+00:00', fin: '2026-12-26T00:00:00+00:00', journee: true }
    expect(touche(noel, new Date(2026, 11, 23))).toBe(false)
    expect(touche(noel, new Date(2026, 11, 24))).toBe(true)
    expect(touche(noel, new Date(2026, 11, 25))).toBe(true)
    expect(touche(noel, new Date(2026, 11, 26))).toBe(false)
    expect(plage(noel)).toMatch(/24 déc.*25 déc/)
    expect(plage({ ...noel, fin: '2026-12-25T00:00:00+00:00' })).toBe('Journée')
  })

  it('range les RDV du jour : journées entières puis par heure', () => {
    const j = new Date(2026, 10, 26)
    const a = (h: number) => new Date(2026, 10, 26, h).toISOString()
    const evs = [
      { id: 'b', debut: a(14), fin: a(15), journee: false },
      { id: 'a', debut: a(9), fin: a(10), journee: false },
      { id: 'j', debut: '2026-11-26T00:00:00+00:00', fin: '2026-11-27T00:00:00+00:00', journee: true },
      { id: 'hier', debut: new Date(2026, 10, 25, 9).toISOString(), fin: new Date(2026, 10, 25, 10).toISOString(), journee: false },
    ]
    expect(duJour(evs, j).map(e => e.id)).toEqual(['j', 'a', 'b'])
  })

  it('compose un instant depuis le formulaire', () => {
    expect(new Date(instantLocal('2026-12-03', '14:30')).getHours()).toBe(14)
    expect(new Date(instantLocal('2026-12-03', '14:30')).getMinutes()).toBe(30)
  })
})
