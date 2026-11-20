/**
 * Corrections faites à la main sur la fiche d'un document (plan RAG, B7) : la catégorie se corrige,
 * la marque « corrigé à la main » s'affiche et « Rendre à l'IA » la lève. Rendu réel, API simulée. Fictif.
 */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.unmock('react')

const patchMetadata = vi.fn()
const getCategories = vi.fn()
vi.mock('../../api', () => ({
  documentsApi: { patchMetadata: (...a: unknown[]) => patchMetadata(...a) },
  searchApi: { getCategories: (...a: unknown[]) => getCategories(...a) },
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn() }) }))

import CategorieFiche from '../../components/ged/CategorieFiche'
import type { MetadonneeIA } from '../../types'

const META = (extra: Partial<MetadonneeIA> = {}): MetadonneeIA => ({
  id: 'm1', document_id: 'd1', niveau_confidentialite: 'normal', categorie: 'note', corrige_main: [], ...extra,
})

let conteneur: HTMLDivElement
let racine: Root

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
  patchMetadata.mockReset()
  getCategories.mockReset().mockResolvedValue({ total: 0, categories: [], liste: ['contrat', 'facture', 'autre'] })
})
afterEach(() => {
  act(() => racine.unmount())
  conteneur.remove()
})

const afficher = async (meta: MetadonneeIA) => {
  const onMeta = vi.fn()
  await act(async () => { racine.render(<CategorieFiche documentId="d1" meta={meta} onMeta={onMeta} />) })
  return onMeta
}
const bouton = (texte: string) =>
  [...conteneur.querySelectorAll('button')].find(b => b.textContent?.includes(texte))!
const cliquer = async (b: HTMLElement) => { await act(async () => { b.click() }) }
const saisir = async (el: HTMLInputElement, v: string) => {
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(el, v)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

describe('CategorieFiche', () => {
  it('sans correction : pas de marque', async () => {
    await afficher(META())
    expect(conteneur.querySelector('[data-testid="marque-correction"]')).toBeNull()
    expect(conteneur.textContent).toContain('note')
  })

  it('« Corriger » propose la liste fermée et enregistre catégorie + sous-catégorie', async () => {
    const corrigee = META({ categorie: 'facture', sous_categorie: 'eau', corrige_main: ['categorie', 'sous_categorie'] })
    patchMetadata.mockResolvedValue(corrigee)
    const onMeta = await afficher(META())
    await cliquer(bouton('Corriger'))
    expect([...conteneur.querySelectorAll('datalist option')].map(o => (o as HTMLOptionElement).value))
      .toEqual(['contrat', 'facture', 'autre'])
    const [cat, sous] = conteneur.querySelectorAll('input')
    await saisir(cat as HTMLInputElement, 'facture')
    await saisir(sous as HTMLInputElement, 'eau')
    await cliquer(bouton('Enregistrer'))
    expect(patchMetadata).toHaveBeenCalledWith('d1', { categorie: 'facture', sous_categorie: 'eau' })
    expect(onMeta).toHaveBeenCalledWith(corrigee)
  })

  it('corrigée : marque affichée, « Rendre à l\'IA » envoie les deux champs', async () => {
    patchMetadata.mockResolvedValue(META({ categorie: 'facture' }))
    const onMeta = await afficher(META({ categorie: 'facture', corrige_main: ['categorie', 'sous_categorie'] }))
    expect(conteneur.textContent).toContain('corrigé à la main')
    await cliquer(bouton('Rendre à l'))
    expect(patchMetadata).toHaveBeenCalledWith('d1', { rendre_a_ia: ['categorie', 'sous_categorie'] })
    expect(onMeta).toHaveBeenCalled()
  })
})
