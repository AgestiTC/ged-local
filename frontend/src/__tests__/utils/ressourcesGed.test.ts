import { describe, expect, it } from 'vitest'
import { libelleIndexation, lienDossier } from '../../utils/ressourcesGed'

describe('lienDossier', () => {
  it('mène au dossier de la ressource, filtré sur son titre', () => {
    expect(lienDossier({ titre: 'La Matrescence', dossier: { slug: 'devenir-parent' } }))
      .toBe('/dossiers/devenir-parent?chercher=La%20Matrescence')
  })
  it('encode les caractères qui casseraient l’adresse', () => {
    expect(lienDossier({ titre: 'A & B ?', dossier: { slug: 'x' } })).toBe('/dossiers/x?chercher=A%20%26%20B%20%3F')
  })
})

describe('libelleIndexation', () => {
  it('dit ce qui reste à faire', () => {
    expect(libelleIndexation(null)).toBe('')
    expect(libelleIndexation({ total: 0, a_jour: 0, a_indexer: 0 })).toBe('Aucune ressource à indexer.')
    expect(libelleIndexation({ total: 25, a_jour: 25, a_indexer: 0 })).toContain('Les 25 ressources')
    expect(libelleIndexation({ total: 25, a_jour: 0, a_indexer: 25 })).toContain('que par leurs mots')
    expect(libelleIndexation({ total: 25, a_jour: 20, a_indexer: 5 })).toBe('20 sur 25 indexées — 5 à (re)faire.')
  })
})
