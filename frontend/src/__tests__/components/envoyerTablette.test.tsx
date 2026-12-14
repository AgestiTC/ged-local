/** Tests — « Envoyer sur la reMarkable » (fiche d'un document). Rendu réel, API simulée. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
const suivreJob = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ suivreJob, extractApiError: (_e: unknown, m: string) => m }))
const envoyer = vi.hoisted(() => vi.fn())
vi.mock('../../api/remarkable', () => ({ remarkableApi: { envoyer } }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
const confirmer = vi.hoisted(() => vi.fn())
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: confirmer }))
const acces = vi.hoisted(() => ({ admin: true }))
vi.mock('../../stores/authStore', () => ({ useAuthStore: (f: (s: unknown) => unknown) => f({}) }))
vi.mock('../../utils/acces', () => ({ estAdmin: () => acces.admin }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import EnvoyerTablette from '../../components/remarkable/EnvoyerTablette'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
const rendre = (extension: string) => act(async () => {
  racine.render(<EnvoyerTablette documentId="d1" nom="a.pdf" extension={extension} />)
})
const cliquer = () => act(async () => { hote.querySelector('button')!.click() })

beforeEach(() => {
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  vi.clearAllMocks(); acces.admin = true; confirmer.mockResolvedValue(true); envoyer.mockResolvedValue('j1')
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('Envoyer sur la reMarkable', () => {
  it("n'apparaît que pour un PDF ou un EPUB, et pour un administrateur", async () => {
    await rendre('docx'); expect(hote.querySelector('button')).toBeNull()
    await rendre('epub'); expect(hote.querySelector('button')).not.toBeNull()
    acces.admin = false
    await rendre('pdf'); expect(hote.querySelector('button')).toBeNull()
  })

  it("n'envoie rien sans confirmation, et prévient pour le cloud", async () => {
    confirmer.mockResolvedValue(false)
    await rendre('pdf'); await cliquer()
    expect(confirmer.mock.calls[0][0]).toContain('cloud de reMarkable')
    expect(envoyer).not.toHaveBeenCalled()
  })

  it('montre le message de la tâche, réussie ou non', async () => {
    suivreJob.mockResolvedValueOnce({ statut: 'completed', resultat: { message: 'Document envoyé' }, erreur: null })
    await rendre('pdf'); await cliquer()
    expect(envoyer).toHaveBeenCalledWith('d1')
    expect(toast.success).toHaveBeenCalledWith('Document envoyé')
    suivreJob.mockResolvedValueOnce({ statut: 'failed', resultat: null, erreur: 'La tablette ne répond pas' })
    await cliquer()
    expect(toast.error).toHaveBeenCalledWith('« a.pdf » : La tablette ne répond pas')
    expect(hote.querySelector('button')!.disabled).toBe(false)
  })
})
