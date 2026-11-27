import { describe, expect, it } from 'vitest'
import type { Tache } from '../api'
import {
  echeanceVersApi, echeanceVersFormulaire, groupeDe, grouper, jourEcheance, libelleEcheance, niveauPriorite,
} from './taches'

const AUJ = '2026-11-27'

function t(champs: Partial<Tache>): Tache {
  return {
    id: champs.titre ?? 'x', liste_id: 'l', liste: 'Maison', couleur: '#2563eb', titre: 'Tâche fictive',
    description: null, echeance: null, echeance_journee: false, priorite: 0, statut: 'NEEDS-ACTION', fait: false,
    termine_le: null, recurrent: false, modifiable: true, ...champs,
  }
}

describe('tâches — groupes', () => {
  it("place chaque tâche dans son groupe, échéance « jour » lue sans fuseau", () => {
    expect(groupeDe(t({ echeance: '2026-11-26T00:00:00+00:00', echeance_journee: true }), AUJ)).toBe('retard')
    expect(groupeDe(t({ echeance: '2026-11-27T00:00:00+00:00', echeance_journee: true }), AUJ)).toBe('aujourdhui')
    expect(groupeDe(t({ echeance: '2026-12-04T00:00:00+00:00', echeance_journee: true }), AUJ)).toBe('semaine')
    expect(groupeDe(t({ echeance: '2026-12-05T00:00:00+00:00', echeance_journee: true }), AUJ)).toBe('plus-tard')
    expect(groupeDe(t({}), AUJ)).toBe('sans')
    expect(groupeDe(t({ fait: true, echeance: '2026-11-01T00:00:00+00:00', echeance_journee: true }), AUJ)).toBe('fait')
  })

  it('rend les groupes non vides dans l’ordre, en gardant l’ordre des tâches', () => {
    const g = grouper([
      t({ titre: 'b', fait: true }), t({ titre: 'a' }),
      t({ titre: 'c', echeance: '2026-11-20T00:00:00+00:00', echeance_journee: true }), t({ titre: 'd' }),
    ], AUJ)
    expect(g.map(x => x.cle)).toEqual(['retard', 'sans', 'fait'])
    expect(g[1].taches.map(x => x.titre)).toEqual(['a', 'd'])
    expect(g[0].libelle).toBe('En retard')
  })
})

describe('tâches — libellés', () => {
  it('dit aujourd’hui, demain, hier, sinon la date ; ajoute l’heure si elle existe', () => {
    expect(libelleEcheance({ echeance: '2026-11-27T00:00:00+00:00', echeance_journee: true }, AUJ)).toBe("Aujourd'hui")
    expect(libelleEcheance({ echeance: '2026-11-28T00:00:00+00:00', echeance_journee: true }, AUJ)).toBe('Demain')
    expect(libelleEcheance({ echeance: '2026-11-26T00:00:00+00:00', echeance_journee: true }, AUJ)).toBe('Hier')
    expect(libelleEcheance({ echeance: '2026-12-01T00:00:00+00:00', echeance_journee: true }, AUJ)).toMatch(/1 déc/)
    const avecHeure = new Date(2026, 10, 27, 9, 5).toISOString()
    expect(libelleEcheance({ echeance: avecHeure, echeance_journee: false }, AUJ)).toBe("Aujourd'hui · 09:05")
    expect(libelleEcheance({ echeance: null, echeance_journee: false }, AUJ)).toBeNull()
  })

  it('traduit la priorité iCalendar', () => {
    expect([0, 1, 4, 5, 6, 9].map(niveauPriorite)).toEqual([null, 'haute', 'haute', 'moyenne', 'basse', 'basse'])
  })
})

describe('tâches — formulaire', () => {
  it('envoie une date seule, ou un instant quand une heure est saisie', () => {
    expect(echeanceVersApi('', '')).toBeNull()
    expect(echeanceVersApi('2026-12-05', '')).toBe('2026-12-05')
    expect(echeanceVersApi('2026-12-05', '09:30')).toBe(new Date(2026, 11, 5, 9, 30).toISOString())
  })

  it('relit une tâche dans les champs du formulaire (aller-retour)', () => {
    expect(echeanceVersFormulaire({ echeance: '2026-12-05T00:00:00+00:00', echeance_journee: true }))
      .toEqual({ jour: '2026-12-05', heure: '' })
    const iso = echeanceVersApi('2026-12-05', '09:30')!
    expect(echeanceVersFormulaire({ echeance: iso, echeance_journee: false })).toEqual({ jour: '2026-12-05', heure: '09:30' })
    expect(jourEcheance({ echeance: iso, echeance_journee: false })).toBe('2026-12-05')
    expect(echeanceVersFormulaire({ echeance: null, echeance_journee: false })).toEqual({ jour: '', heure: '' })
  })
})
