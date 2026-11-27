import { describe, expect, it } from 'vitest'
import { grouperSources, originePreparation } from './briefing'

describe('grouperSources', () => {
  it('regroupe par type en gardant l’ordre du briefing', () => {
    const g = grouperSources([
      { type: 'rdv', titre: 'Dentiste', detail: '09:30', lien: '/agenda' },
      { type: 'tache', titre: 'Pain', detail: "aujourd'hui", lien: '/taches' },
      { type: 'rdv', titre: 'Congés', detail: 'journée', lien: '/agenda' },
    ])
    expect(g.map(x => [x.libelle, x.items.length])).toEqual([['Rendez-vous', 2], ['Tâches', 1]])
  })

  it('rien → aucun groupe', () => {
    expect(grouperSources([])).toEqual([])
  })
})

describe('originePreparation', () => {
  const sixHeures = '2026-11-27T05:12:00+00:00'   // 6 h 12 à Paris
  it('IA locale, avec l’heure de Paris', () => {
    expect(originePreparation({ par: 'ia', repli: null, cree_le: sixHeures })).toBe("Préparé à 6 h 12 par l'IA locale")
  })
  it('sans IA, avec la raison', () => {
    expect(originePreparation({ par: 'liste', repli: 'IA indisponible', cree_le: sixHeures }))
      .toBe('Sans IA (6 h 12) : IA indisponible')
  })
  it('pas encore préparé', () => {
    expect(originePreparation({ par: 'liste', repli: "pas encore préparé aujourd'hui", cree_le: null }))
      .toMatch(/^Pas encore préparé/)
  })
})
