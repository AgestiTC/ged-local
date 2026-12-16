/** Tests — Paramètres › Recherche de médias (lycostorrent) : la clé d'API n'est envoyée que saisie, jamais réaffichée. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { api, toasts } = vi.hoisted(() => ({
  api: { reglages: vi.fn(), regler: vi.fn(), tester: vi.fn(), oublier: vi.fn() },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('../../api/medias', () => ({ mediasApi: api }))
vi.mock('../../api', () => ({ extractApiError: (_e: unknown, d = 'erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import MediasReglages from '../../components/settings/MediasReglages'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
const R = { url: 'http://192.168.42.83:5002', cle_definie: true, nb_trackers: null, dernier_essai: null, dernier_etat: null }
beforeEach(() => {
  vi.resetAllMocks()
  api.reglages.mockResolvedValue({ reglages: R }); api.regler.mockResolvedValue({ reglages: R })
  api.tester.mockResolvedValue({ ok: true, message: 'Connexion réussie : lycostorrent répond, 3 trackers interrogeables.', reglages: { ...R, dernier_etat: 'ok' } })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = () => act(async () => { racine.render(<MediasReglages />) })
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes(t)) as HTMLButtonElement
const champs = () => Array.from(hote.querySelectorAll<HTMLInputElement>('input'))
const ecrire = (el: HTMLInputElement, v: string) => act(async () => {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!.set!.call(el, v)
  el.dispatchEvent(new Event('input', { bubbles: true }))
})

describe('réglages lycostorrent', () => {
  it('aucune adresse préremplie quand rien n\'est réglé', async () => {
    api.reglages.mockResolvedValue({ reglages: null })
    await rendre()
    expect(champs()[0].value).toBe('')
    expect(champs()[0].placeholder).toBe('http://192.168.…:5002')
    expect(bouton('Enregistrer').disabled).toBe(true)
  })

  it('n\'envoie la clé que si elle est saisie, vide le champ, puis teste', async () => {
    await rendre()
    expect(champs()[1].value).toBe('')                                 // jamais réaffichée
    expect(hote.textContent).toContain('Enregistré (chiffré en base)')
    await act(async () => { bouton('Enregistrer').click() })
    expect(api.regler).toHaveBeenLastCalledWith({ url: 'http://192.168.42.83:5002' })
    await ecrire(champs()[1], ' nouvelle-cle ')
    await act(async () => { bouton('Enregistrer').click() })
    expect(api.regler).toHaveBeenLastCalledWith({ url: 'http://192.168.42.83:5002', cle: 'nouvelle-cle' })
    expect(champs()[1].value).toBe('')
    expect(api.tester).toHaveBeenCalled()
    expect(hote.textContent).toContain('3 trackers')
  })

  it('adresse changée : la clé est redemandée', async () => {
    await rendre()
    await ecrire(champs()[0], 'http://192.168.42.99:5002')
    expect(hote.textContent).toContain('ressaisis')
    expect(bouton('Enregistrer').disabled).toBe(true)
    await ecrire(champs()[1], 'k')
    expect(bouton('Enregistrer').disabled).toBe(false)
  })

  it('essai refusé : message lisible', async () => {
    api.tester.mockResolvedValue({ ok: false, message: "lycostorrent refuse la clé d'API", reglages: { ...R, dernier_etat: 'refuse' } })
    await rendre()
    await act(async () => { bouton('Tester').click() })
    expect(hote.textContent).toContain("refuse la clé d'API")
  })
})
