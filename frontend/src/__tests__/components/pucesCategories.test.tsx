/**
 * Tests — puces de catégories de « Mes mails » (plan mails-tri-pj, M6). Rendu réel, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import PucesCategories from '../../components/mails/PucesCategories'
import { lettresMasquees, masquerLettres, pucesCategories } from '../../utils/mails'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const COMPTE = { factures: 3, prioritaire: 1, sans: 2, lettres_info: 7, famille: 3, banque: 0 }

describe('pucesCategories', () => {
  it('Prioritaire en tête, Non triés en dernier, le reste par nombre puis par nom ; les vides écartées', () => {
    expect(pucesCategories(COMPTE).map(p => `${p.label}:${p.n}`))
      .toEqual(['Prioritaire:1', "Lettre d'info:7", 'Factures:3', 'Famille:3', 'Non triés:2'])
    expect(pucesCategories(undefined)).toEqual([])
  })

  it('le choix de masquer les lettres d\'info est mémorisé', () => {
    masquerLettres(true)
    expect(lettresMasquees()).toBe(true)
    masquerLettres(false)
    expect(lettresMasquees()).toBe(false)
  })
})

describe('PucesCategories', () => {
  it('filtre par catégorie et bascule le masquage des lettres d\'info', async () => {
    const onChoisir = vi.fn()
    const onSansLettres = vi.fn()
    await act(async () => {
      racine.render(<PucesCategories compte={COMPTE} choisie="factures" sansLettres={false} inactif={false}
        onChoisir={onChoisir} onSansLettres={onSansLettres} />)
    })
    const boutons = Array.from(hote.querySelectorAll('button'))
    expect(boutons.map(b => b.textContent)).toContain('Factures 3')
    expect(boutons.find(b => b.textContent === 'Factures 3')!.getAttribute('aria-pressed')).toBe('true')
    await act(async () => { boutons.find(b => b.textContent === 'Famille 3')!.click() })
    expect(onChoisir).toHaveBeenCalledWith('famille')
    await act(async () => { hote.querySelector<HTMLInputElement>('input[type=checkbox]')!.click() })
    expect(onSansLettres).toHaveBeenCalledWith(true)
  })

  it('rien à afficher sans catégorie', async () => {
    await act(async () => {
      racine.render(<PucesCategories compte={{}} choisie="" sansLettres={false} inactif={false}
        onChoisir={() => {}} onSansLettres={() => {}} />)
    })
    expect(hote.textContent).toBe('')
  })
})
