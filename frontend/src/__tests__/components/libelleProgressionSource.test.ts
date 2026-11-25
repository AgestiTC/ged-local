// Barre d'indexation d'une source — un parcours SMB indexe AU FIL de l'énumération (25/11/2026) :
// tant que le total n'est pas connu, la barre dit ce qui est trouvé et déjà traité.
import { describe, expect, it } from 'vitest'
import { libelleProgression } from '../../components/ged/IndexedSourcesSummary'

const base = { en_cours: true, total: 0, fait: 0 }

describe('libelleProgression', () => {
  it('en file', () => {
    expect(libelleProgression({ ...base, phase: 'attente' })).toBe('En file d’attente…')
  })
  it('énumération sans fichier encore trouvé', () => {
    expect(libelleProgression({ ...base, phase: 'enumeration' })).toBe('Énumération des fichiers…')
  })
  it('parcours SMB au fil de l’eau : trouvés et traités', () => {
    expect(libelleProgression({ ...base, phase: 'enumeration', trouves: 40, traites_en_parcours: 12 }))
      .toBe('Parcours en cours — 12 traité(s) sur 40 trouvé(s)')
  })
  it('indexation : fait borné par le total', () => {
    expect(libelleProgression({ ...base, phase: 'indexation', total: 10, fait: 12 })).toBe('Indexation : 10 / 10')
  })
})
