/**
 * Tests — Publier sur le wiki : case « Mettre en forme selon le Modèle de tuto » (26/12/2026).
 * Cochée pour un contenu rédigé (rapport, tuto), décochée pour le texte d'un document ; envoyée
 * au serveur (`gabarit_tuto`) seulement si cochée. Rendu réel, API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({
  targets: vi.fn(), titreExiste: vi.fn(), publication: vi.fn(), publish: vi.fn(), suggest: vi.fn(),
}))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ bookstackApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import PublishBookStackModal from '../../components/common/PublishBookStackModal'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const caseGabarit = () => Array.from(hote.querySelectorAll('label'))
  .find(l => (l.textContent ?? '').includes('Modèle de tuto'))?.querySelector('input') as HTMLInputElement | undefined

async function ouvrir(props: { markdown?: string; documentId?: string }) {
  await act(async () => {
    racine.render(<PublishBookStackModal isOpen onClose={() => {}} defaultTitle="Tuto fictif" {...props} />)
  })
  await attendre()
}

beforeEach(() => {
  window.localStorage.clear()
  api.targets.mockResolvedValue({ books: [{ id: 3, name: 'Maison' }], chapters: [], shelves: [] })
  api.titreExiste.mockResolvedValue({ pages: [] })
  api.publication.mockResolvedValue(null)
  api.publish.mockResolvedValue({ success: true, page_id: 1, page_url: 'https://wiki.exemple.test/p', mode: 'creee' })
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
  vi.clearAllMocks()
})

async function publier() {
  const select = hote.querySelector('select[aria-label="Emplacement de publication"]') as HTMLSelectElement
  await act(async () => {
    const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')!.set!
    setter.call(select, 'book:3')
    select.dispatchEvent(new Event('change', { bubbles: true }))
  })
  const bouton = Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === 'Publier')!
  await act(async () => { bouton.click() })
  await attendre()
}

describe('Publier sur le wiki — Modèle de tuto', () => {
  it('cochée pour un rapport, et envoyée au serveur', async () => {
    await ouvrir({ markdown: '## Installer\n\nTexte.' })
    expect(caseGabarit()?.checked).toBe(true)
    await publier()
    expect(api.publish).toHaveBeenCalledWith(expect.objectContaining({ gabarit_tuto: true, book_id: 3 }))
  })

  it('décochée pour le texte d’un document, et absente de l’envoi', async () => {
    await ouvrir({ documentId: 'doc-fictif' })
    expect(caseGabarit()?.checked).toBe(false)
    await publier()
    expect(api.publish.mock.calls[0][0]).not.toHaveProperty('gabarit_tuto')
  })

  it('décochée à la main pour un rapport : publié tel quel', async () => {
    await ouvrir({ markdown: 'Texte.' })
    await act(async () => { caseGabarit()!.click() })
    expect(caseGabarit()?.checked).toBe(false)
    await publier()
    expect(api.publish.mock.calls[0][0]).not.toHaveProperty('gabarit_tuto')
  })
})
