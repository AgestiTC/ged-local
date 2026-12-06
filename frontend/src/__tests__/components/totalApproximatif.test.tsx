/**
 * Tests — 17 bis : le total de documents porte « ≈ » quand le serveur l'estime (`total_approx`),
 * avec un `title` qui explique pourquoi ; exact sinon.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import TotalDocuments, { TITRE_TOTAL_ESTIME, formaterTotal } from '../../components/ged/TotalDocuments'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('TotalDocuments', () => {
  it('estimé : « ≈ » devant le nombre et title explicatif', () => {
    act(() => racine.render(<TotalDocuments total={546000} approx />))
    expect(hote.textContent).toContain('≈ 546000 documents indexés')
    expect(hote.querySelector('[title]')?.getAttribute('title')).toBe('total estimé (comptage exact trop long)')
    expect(TITRE_TOTAL_ESTIME).toContain('estimé')
  })

  it('exact : ni « ≈ » ni title', () => {
    act(() => racine.render(<TotalDocuments total={1} />))
    expect(hote.textContent).toBe('1 document indexé')
    expect(hote.querySelector('[title]')).toBeNull()
  })

  it('filtré : pas de « indexé »', () => {
    act(() => racine.render(<TotalDocuments total={3} filtre />))
    expect(hote.textContent).toBe('3 documents')
  })

  it('formaterTotal', () => {
    expect(formaterTotal(12, true)).toBe('≈ 12')
    expect(formaterTotal(12, false)).toBe('12')
  })
})
