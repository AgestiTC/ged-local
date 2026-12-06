/**
 * Tests — GenerationEstimate : l'estimation lit le registre `metaSelection` (par identifiant de document),
 * donc elle reste juste quel que soit le niveau d'arbre affiché. Données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
vi.mock('../../api', () => ({ extractApi: {} }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import GenerationEstimate from '../../components/reports/GenerationEstimate'
import { useDocumentStore } from '../../stores/documentStore'
import { useReportStore } from '../../stores/reportStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const rendre = async () => { await act(async () => { racine.render(<GenerationEstimate modelEffectif="llama3.1:latest" />) }) }

beforeEach(() => {
  useDocumentStore.setState({ selectedIds: new Set(), metaSelection: {} })
  useReportStore.setState({ prompt: '' })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('GenerationEstimate', () => {
  it('ne montre rien sans sélection', async () => {
    await rendre()
    expect(hote.textContent).toBe('')
  })

  it('compte les tokens sur la longueur du texte, pas sur la taille du fichier', async () => {
    useDocumentStore.setState({
      selectedIds: new Set(['a', 'b']),
      metaSelection: { a: { nom: 'a', taille_octets: 5_000_000, texte_longueur: 2000 }, b: { nom: 'b', taille_octets: 1000, texte_longueur: 2000 } },
    })
    await rendre()
    expect(hote.textContent).toContain('2 docs')
    expect(hote.textContent).toContain('1.0 k tokens')   // (2000 + 2000) / 4
    expect(hote.textContent).not.toContain('approx')
  })

  it('reste juste après navigation : l’estimation suit les identifiants cochés, pas le niveau affiché', async () => {
    const { memoriserMeta, selectMany } = useDocumentStore.getState()
    // « Niveau 1 » puis « niveau 2 » : deux lots de métadonnées enregistrés à des moments différents.
    memoriserMeta([{ id: 'n1', nom: 'n1.pdf', taille_octets: 100, texte_longueur: 400 }])
    selectMany(['n1'])
    memoriserMeta([{ id: 'n2', nom: 'n2.pdf', taille_octets: 100, texte_longueur: 800 }, { id: 'jamais', nom: 'x', texte_longueur: 99999 }])
    selectMany(['n2'])
    await rendre()
    expect(hote.textContent).toContain('2 docs')
    expect(hote.textContent).toContain('300 tokens')     // (400 + 800) / 4 ; le document non coché ne compte pas
  })

  it('longueur de texte inconnue (null) : repli sur la taille du fichier, marqué approximatif', async () => {
    useDocumentStore.setState({
      selectedIds: new Set(['a']), metaSelection: { a: { nom: 'a', taille_octets: 4000, texte_longueur: null } },
    })
    await rendre()
    expect(hote.textContent).toContain('1.0 k tokens')   // 4000 / 4, et non 0
    expect(hote.textContent).toContain('approx')
  })

  it('un document coché sans métadonnées compte, mais l’estimation est signalée approximative', async () => {
    useDocumentStore.setState({ selectedIds: new Set(['inconnu']), metaSelection: {} })
    await rendre()
    expect(hote.textContent).toContain('1 doc')
    expect(hote.textContent).toContain('approx')
  })
})
