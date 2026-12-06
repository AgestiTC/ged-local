/**
 * Tests — étape 2 du plan cohérence/sécurité : bandeau rouge « authentification éteinte » (AuthGate) et
 * champ « Hôtes du réseau local autorisés » (Paramètres › Authentification). API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({
  authApi: { me: vi.fn(), logout: vi.fn(), urlBase: vi.fn(() => '/api') },
  systemApi: { getConfig: vi.fn(), updateConfig: vi.fn() },
}))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => api)
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import AuthGate from '../../components/auth/AuthGate'
import AuthentificationAdmin from '../../components/settings/AuthentificationAdmin'
import { useAuthStore, reinitialiserAuth } from '../../stores/authStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  api.authApi.me.mockReset(); api.systemApi.getConfig.mockReset(); api.systemApi.updateConfig.mockReset()
  toast.success.mockReset(); toast.error.mockReset()
  reinitialiserAuth()
  useAuthStore.setState({ charge: false, connu: false, authActive: false, utilisateur: null, alerte: null,
    suspensionJusqua: null, nonConnecte: false } as never)
})
afterEach(() => { act(() => racine.unmount()); hote.remove(); reinitialiserAuth() })

const ME_ETEINT = { auth_active: false, adresse_connexion: null, wiki_url: null, utilisateur: null,
  alerte: 'authentification éteinte' }

describe('bandeau « authentification éteinte »', () => {
  it('est visible par tous quand /me porte une alerte', async () => {
    api.authApi.me.mockResolvedValue(ME_ETEINT)
    await useAuthStore.getState().charger()      // /me → le store porte l'alerte
    expect(useAuthStore.getState().alerte).toBe('authentification éteinte')
    await act(async () => { racine.render(<AuthGate><p>appli</p></AuthGate>) })
    const bandeau = hote.querySelector('[role="alert"]')
    expect(bandeau?.textContent).toBe(
      "Authentification éteinte : toute l'API est ouverte sur le réseau. Paramètres › Authentification.")
    expect(hote.textContent).toContain('appli')
  })

  it("n'apparaît pas quand l'authentification est active", async () => {
    api.authApi.me.mockResolvedValue({ auth_active: true, adresse_connexion: null, wiki_url: null,
      utilisateur: { id: 'u', identifiant: 'mlb', nom: 'Mlb', email: null, role: 'utilisateur' } })
    await useAuthStore.getState().charger()
    await act(async () => { racine.render(<AuthGate><p>appli</p></AuthGate>) })
    await act(async () => { await new Promise(r => setTimeout(r, 0)) })
    expect(hote.querySelector('[role="alert"]')).toBeNull()
    expect(useAuthStore.getState().alerte).toBeNull()
  })
})

describe('champ « Hôtes du réseau local autorisés »', () => {
  const config = (valeur: string) => ({ config: {
    oidc_issuer: { valeur: '', source: 'env' }, oidc_client_id: { valeur: '', source: 'env' },
    reseau_hotes_autorises: { valeur, source: 'base' } } })

  it('affiche la valeur, son aide, et l\'enregistre', async () => {
    api.systemApi.getConfig.mockResolvedValue(config('192.168.42.200').config)
    api.systemApi.updateConfig.mockResolvedValue(config('192.168.42.200, nas.maison'))
    await act(async () => { racine.render(<AuthentificationAdmin />) })
    expect(hote.textContent).toContain('Hôtes du réseau local autorisés')
    expect(hote.textContent).toContain('« hôte » (tous ports) ou « hôte:port ». Vide = seuls les hôtes publics')
    const champ = Array.from(hote.querySelectorAll('label')).find(l => l.textContent?.includes('Hôtes du réseau local'))!
      .querySelector('input') as HTMLInputElement
    expect(champ.value).toBe('192.168.42.200')
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    await act(async () => { setter.call(champ, ' 192.168.42.200, nas.maison '); champ.dispatchEvent(new Event('input', { bubbles: true })) })
    await act(async () => { (hote.querySelector('form') as HTMLFormElement).dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })) })
    expect(api.systemApi.updateConfig).toHaveBeenCalledWith({ reseau_hotes_autorises: '192.168.42.200, nas.maison' })
  })
})
