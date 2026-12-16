/** Tests — Paramètres › Téléchargements (SeedMover) : le secret n'est envoyé que saisi, et redemandé si le compte change. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { api, toasts } = vi.hoisted(() => ({
  api: { reglages: vi.fn(), regler: vi.fn(), tester: vi.fn(), oublier: vi.fn() },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('../../api/telechargements', () => ({ telechargementsApi: api }))
vi.mock('../../api', () => ({ extractApiError: (_e: unknown, d = 'erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import TelechargementsReglages from '../../components/settings/TelechargementsReglages'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
const R = { url: 'http://192.168.42.83:8780', mode: 'compte', compte: 'matotheque', secret_defini: true,
  session_ouverte: false, version: null, dernier_essai: null, dernier_etat: null }
beforeEach(() => {
  vi.resetAllMocks()
  api.reglages.mockResolvedValue({ reglages: R }); api.regler.mockResolvedValue({ reglages: R })
  api.tester.mockResolvedValue({ ok: true, message: 'Connexion réussie : SeedMover 2.1.0.', reglages: { ...R, dernier_etat: 'ok' } })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = () => act(async () => { racine.render(<TelechargementsReglages />) })
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes(t)) as HTMLButtonElement
const champs = () => Array.from(hote.querySelectorAll<HTMLInputElement>('input'))
const ecrire = (el: HTMLInputElement, v: string) => act(async () => {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!.set!.call(el, v)
  el.dispatchEvent(new Event('input', { bubbles: true }))
})

describe('réglages SeedMover', () => {
  it('n\'envoie le mot de passe que s\'il est saisi, vide le champ, puis teste', async () => {
    await rendre()
    await act(async () => { bouton('Enregistrer').click() })
    expect(api.regler.mock.calls[0][0]).toEqual({ url: R.url, mode: 'compte', compte: 'matotheque' })
    const mdp = hote.querySelector<HTMLInputElement>('input[type=password]')!
    await ecrire(mdp, 'fictif')
    await act(async () => { bouton('Enregistrer').click() })
    expect(api.regler.mock.calls[1][0].secret).toBe('fictif')
    expect(mdp.value).toBe('')
    expect(hote.querySelector('[role=status]')!.textContent).toContain('SeedMover 2.1.0')
  })

  it('compte changé : le mot de passe est redemandé', async () => {
    await rendre()
    await ecrire(champs()[1], 'autre')
    expect(hote.textContent).toContain('ressaisis le mot de passe')
    expect(bouton('Enregistrer').disabled).toBe(true)
  })

  it('premier réglage : rien sans compte ni mot de passe', async () => {
    api.reglages.mockResolvedValue({ reglages: null })
    await rendre()
    expect(bouton('Tester')).toBeUndefined()
    await ecrire(champs()[0], 'http://192.168.42.83:8780')
    expect(bouton('Enregistrer').disabled).toBe(true)
    await ecrire(champs()[1], 'matotheque')
    await ecrire(hote.querySelector<HTMLInputElement>('input[type=password]')!, 'fictif')
    expect(bouton('Enregistrer').disabled).toBe(false)
  })
})
