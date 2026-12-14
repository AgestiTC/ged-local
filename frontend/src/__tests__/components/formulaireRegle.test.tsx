/** Tests — Plan de classement › ajouter une règle (catégorie GED). Rendu réel, API simulée, données fictives. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
const getCategories = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ searchApi: { getCategories }, extractApiError: (_e: unknown, m: string) => m }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn() }) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import FormulaireRegle from '../../components/rangement/FormulaireRegle'
import type { PlanNoeud } from '../../api/inventaire'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const NOEUDS = [{ id: 7, chemin: '10-ADMIN' }, { id: 8, chemin: '40-PRO' }] as PlanNoeud[]
let hote: HTMLDivElement
let racine: Root
const champ = (nom: string) => hote.querySelector<HTMLInputElement | HTMLSelectElement>(`[aria-label="${nom}"]`)!
const saisir = (nom: string, valeur: string) => act(async () => {
  const c = champ(nom)
  const proto = c instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value')!.set!.call(c, valeur)
  c.dispatchEvent(new Event(c instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }))
})
const envoyer = () => act(async () => {
  hote.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
})

beforeEach(() => {
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  getCategories.mockReset().mockResolvedValue({ total: 2, liste: ['Impôts', 'Autre'],
    categories: [{ categorie: 'Impôts', nb_documents: 9 }, { categorie: 'Vieux nom', nb_documents: 1 }] })
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('FormulaireRegle', () => {
  it('la catégorie se choisit dans la liste, sans doublon, et part avec le dossier', async () => {
    const ajouter = vi.fn().mockResolvedValue(true)
    await act(async () => { racine.render(<FormulaireRegle noeuds={NOEUDS} occupe={false} ajouter={ajouter} />) })
    expect(getCategories).not.toHaveBeenCalled()
    await saisir('Type de règle', 'categorie_ged')
    expect(Array.from(champ('Valeur de la règle').querySelectorAll('option')).map(o => o.textContent))
      .toEqual(['Choisir une catégorie…', 'Impôts', 'Autre', 'Vieux nom'])
    await saisir('Valeur de la règle', 'Impôts')
    await envoyer()
    expect(ajouter).toHaveBeenCalledWith({ type: 'categorie_ged', valeur: 'Impôts', noeud_id: 7, priorite: 50 })
    expect(champ('Valeur de la règle').value).toBe('')
  })

  it("garde la saisie si l'enregistrement échoue", async () => {
    const ajouter = vi.fn().mockResolvedValue(false)
    await act(async () => { racine.render(<FormulaireRegle noeuds={NOEUDS} occupe={false} ajouter={ajouter} />) })
    await saisir('Valeur de la règle', '*facture*')
    await envoyer()
    expect(ajouter).toHaveBeenCalled()
    expect(champ('Valeur de la règle').value).toBe('*facture*')
  })
})
