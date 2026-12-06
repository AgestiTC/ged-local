/**
 * Tests — documentStore (Zustand)
 * =================================
 * Teste la sélection, la désélection, toggleSelect, deselectAll, le registre de métadonnées.
 * Les appels API sont mockés avec vi.mock.
 */

import { describe, it, expect, beforeEach, vi } from 'vitest'

// Mock de l'API avant d'importer le store
vi.mock('../../api', () => ({
  extractApi: {
    relancer: vi.fn().mockResolvedValue({ job_id: 'job-123' }),
  },
}))

import { useDocumentStore } from '../../stores/documentStore'

describe('documentStore — sélection', () => {
  beforeEach(() => {
    // Remettre le store à l'état initial avant chaque test
    useDocumentStore.setState({ selectedIds: new Set(), metaSelection: {} })
  })

  it('sélectionner un document', () => {
    useDocumentStore.getState().selectDocument('doc-1')
    expect(useDocumentStore.getState().selectedIds.has('doc-1')).toBe(true)
    expect(useDocumentStore.getState().selectedIds.size).toBe(1)
  })

  it('désélectionner un document', () => {
    useDocumentStore.setState({ selectedIds: new Set(['doc-1', 'doc-2']) })
    useDocumentStore.getState().deselectDocument('doc-1')
    expect(useDocumentStore.getState().selectedIds.has('doc-1')).toBe(false)
    expect(useDocumentStore.getState().selectedIds.has('doc-2')).toBe(true)
  })

  it('toggleSelect — sélectionne si absent', () => {
    useDocumentStore.getState().toggleSelect('doc-2')
    expect(useDocumentStore.getState().selectedIds.has('doc-2')).toBe(true)
  })

  it('toggleSelect — désélectionne si présent', () => {
    useDocumentStore.setState({ selectedIds: new Set(['doc-2']) })
    useDocumentStore.getState().toggleSelect('doc-2')
    expect(useDocumentStore.getState().selectedIds.has('doc-2')).toBe(false)
  })

  it('deselectAll — vide la sélection', () => {
    useDocumentStore.setState({ selectedIds: new Set(['doc-1', 'doc-2', 'doc-3']) })
    useDocumentStore.getState().deselectAll()
    expect(useDocumentStore.getState().selectedIds.size).toBe(0)
  })

  it('isSelected retourne true/false correctement', () => {
    useDocumentStore.setState({ selectedIds: new Set(['doc-1']) })
    expect(useDocumentStore.getState().isSelected('doc-1')).toBe(true)
    expect(useDocumentStore.getState().isSelected('doc-2')).toBe(false)
  })
})

describe('documentStore — registre de métadonnées', () => {
  it('memoriserMeta n\'efface pas une valeur connue par une entrée plus pauvre', () => {
    const { memoriserMeta } = useDocumentStore.getState()
    memoriserMeta([{ id: 'd', nom: 'd.pdf', taille_octets: 10, texte_longueur: 4 }])
    memoriserMeta([{ id: 'd', nom: 'd.pdf' }])
    expect(useDocumentStore.getState().metaSelection.d).toEqual({ nom: 'd.pdf', taille_octets: 10, texte_longueur: 4 })
    memoriserMeta([{ id: 'd', nom: 'd.pdf', texte_longueur: 9 }])
    expect(useDocumentStore.getState().metaSelection.d?.texte_longueur).toBe(9)
  })

  it('memoriserMeta garde nom, taille et longueur de texte par identifiant', () => {
    useDocumentStore.getState().memoriserMeta([{ id: 'doc-9', nom: 'x.pdf', taille_octets: 10, texte_longueur: 4 }])
    expect(useDocumentStore.getState().metaSelection['doc-9']).toEqual({ nom: 'x.pdf', taille_octets: 10, texte_longueur: 4 })
  })
})

describe('documentStore — relaunchExtraction', () => {
  it('appelle extractApi.relancer sans suivi', async () => {
    const { extractApi } = await import('../../api')
    await useDocumentStore.getState().relaunchExtraction('doc-1')
    expect(extractApi.relancer).toHaveBeenCalledWith('doc-1')
  })
})
