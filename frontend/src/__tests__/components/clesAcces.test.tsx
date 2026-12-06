/**
 * Tests — clés d'accès (passkeys) : écran de connexion et « Mes clés ». Rendu réel, API et
 * `navigator.credentials` simulés, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
vi.mock('../../api', () => ({ authApi: { urlBase: () => '/api' } }))
vi.mock('../../api/clesAcces', () => ({
  clesAccesApi: {
    optionsConnexion: vi.fn(), connexion: vi.fn(), lister: vi.fn(), optionsAjout: vi.fn(), ajouter: vi.fn(),
    renommer: vi.fn(), retirer: vi.fn(),
  },
}))
const toast = { success: vi.fn(), error: vi.fn() }
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { clesAccesApi } from '../../api/clesAcces'
import BoutonCleAcces from '../../components/auth/BoutonCleAcces'
import EcranConnexion from '../../components/auth/EcranConnexion'
import { ConfirmationProvider } from '../../components/common/Confirmation'
import MesClesAcces from '../../components/settings/MesClesAcces'
import { useAuthStore } from '../../stores/authStore'
import { clesPossibles, messageEchecCle, versB64url, versOctets } from '../../utils/clesAcces'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const api = vi.mocked(clesAccesApi)
const credentials = { get: vi.fn(), create: vi.fn() }
const octets = (...o: number[]) => new Uint8Array(o).buffer
let hote: HTMLDivElement
let racine: Root

function navigateur(possible: boolean) {
  Object.defineProperty(window, 'isSecureContext', { value: possible, configurable: true })
  Object.defineProperty(window, 'PublicKeyCredential', { value: possible ? function () {} : undefined, configurable: true })
  Object.defineProperty(navigator, 'credentials', { value: possible ? credentials : undefined, configurable: true })
}
const rendre = (el: JSX.Element) => act(async () => { racine.render(<ConfirmationProvider>{el}</ConfirmationProvider>) })
const bouton = (texte: string) => Array.from(document.querySelectorAll('button'))
  .find(b => b.textContent?.includes(texte) || b.getAttribute('aria-label') === texte)
const cliquer = async (texte: string) => {
  const b = bouton(texte)
  expect(b, texte).toBeTruthy()
  await act(async () => { b!.click() })
}
const erreurDom = (nom: string) => new DOMException('x', nom)

beforeEach(() => {
  vi.clearAllMocks()
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  useAuthStore.setState({
    authActive: true, adresseConnexion: window.location.origin, sessionExpiree: false, wikiUrl: null,
    utilisateur: { identifiant: 'fictif', nom: 'Fictif', email: null, role: 'utilisateur' },
  })
  navigateur(true)
  api.optionsConnexion.mockResolvedValue({ challenge: 'AQID', rpId: 'localhost' })
  api.optionsAjout.mockResolvedValue({
    challenge: 'AQID', rp: { name: 'Matothèque' }, user: { id: 'BAU', name: 'fictif', displayName: 'Fictif' },
    pubKeyCredParams: [], excludeCredentials: [{ id: 'Bgc', type: 'public-key' }],
  })
})
afterEach(() => { act(() => racine.unmount()); hote.remove(); navigateur(false) })

describe('utils/clesAcces', () => {
  it('base64url dans les deux sens, sans bourrage', () => {
    for (const n of [0, 1, 2, 3, 255]) {
      const brut = new Uint8Array(Array.from({ length: n }, (_, i) => 255 - i))
      const texte = versB64url(brut.buffer)
      expect(texte).not.toMatch(/[+/=]/)
      expect(Array.from(versOctets(texte))).toEqual(Array.from(brut))
    }
  })

  it('possible seulement en contexte sécurisé, par l\'adresse de connexion', () => {
    expect(clesPossibles(window.location.origin)).toBe(true)
    expect(clesPossibles('https://ailleurs.test.invalid')).toBe(false)
    expect(clesPossibles(null)).toBe(false)
    navigateur(false)
    expect(clesPossibles(window.location.origin)).toBe(false)
  })

  it('annulation = silence ; sinon le message du serveur, jamais l\'erreur brute', () => {
    expect(messageEchecCle(erreurDom('NotAllowedError'))).toBeNull()
    expect(messageEchecCle(erreurDom('AbortError'))).toBeNull()
    expect(messageEchecCle(erreurDom('InvalidStateError'))).toContain('déjà')
    expect(messageEchecCle({ response: { data: { detail: 'Refusé.' } } })).toBe('Refusé.')
    expect(messageEchecCle(new Error('boum'))).not.toContain('boum')
  })
})

describe('Écran de connexion', () => {
  it('clé possible : bouton principal, compte du NAS juste dessous', async () => {
    await rendre(<EcranConnexion />)
    expect(bouton("Se connecter avec une clé d'accès")).toBeTruthy()
    const lien = hote.querySelector('a[href^="/api/auth/login"]')!
    expect(lien.textContent).toContain('Se connecter avec le compte du NAS')
    expect(bouton("Se connecter avec une clé d'accès")!.nextElementSibling).toBe(lien)
    expect(credentials.get).not.toHaveBeenCalled()   // rien ne part sans un clic
  })

  it('route http du LAN : exactement l\'écran d\'avant', async () => {
    navigateur(false)
    await rendre(<EcranConnexion />)
    expect(bouton("clé d'accès")).toBeUndefined()
    const lien = hote.querySelector('a[href^="/api/auth/login"]')!
    expect(lien.textContent?.trim()).toBe('Se connecter')
    expect(lien.className).toContain('bg-blue-600')
    expect(hote.textContent).toContain('Connectez-vous avec votre compte du NAS pour continuer.')
    expect(hote.textContent).not.toContain("Clé d'accès")
  })

  it('connexion : réponse en base64url, puis retour donné par le SERVEUR', async () => {
    credentials.get.mockResolvedValue({
      id: 'CAk', rawId: octets(8, 9), type: 'public-key',
      response: { clientDataJSON: octets(1), authenticatorData: octets(2), signature: octets(255), userHandle: octets(4) },
    })
    api.connexion.mockResolvedValue('/ged?q=a')
    const aller = vi.fn()
    await rendre(<BoutonCleAcces aller={aller} />)
    await cliquer('clé d\'accès')
    const demande = credentials.get.mock.calls[0][0].publicKey
    expect(Array.from(demande.challenge)).toEqual([1, 2, 3])
    expect(demande.allowCredentials).toEqual([])
    expect(api.connexion).toHaveBeenCalledWith({
      id: 'CAk', rawId: 'CAk', type: 'public-key',
      response: { clientDataJSON: 'AQ', authenticatorData: 'Ag', signature: '_w', userHandle: 'BA' },
    })
    expect(aller).toHaveBeenCalledWith('/ged?q=a')
  })

  it('annulée par la personne : aucun message, on peut recommencer', async () => {
    credentials.get.mockRejectedValue(erreurDom('NotAllowedError'))
    await rendre(<BoutonCleAcces aller={vi.fn()} />)
    await cliquer('clé d\'accès')
    expect(hote.querySelector('[role=alert]')).toBeNull()
    expect(bouton('clé d\'accès')!.disabled).toBe(false)
    expect(api.connexion).not.toHaveBeenCalled()
  })

  it('refusée par le serveur : son message', async () => {
    credentials.get.mockResolvedValue({ id: 'a', rawId: octets(1), type: 'public-key',
      response: { clientDataJSON: octets(1), authenticatorData: octets(1), signature: octets(1), userHandle: null } })
    api.connexion.mockRejectedValue({ response: { data: { detail: 'reconnectez-vous une fois avec le compte du NAS' } } })
    const aller = vi.fn()
    await rendre(<BoutonCleAcces aller={aller} />)
    await cliquer('clé d\'accès')
    expect(hote.querySelector('[role=alert]')?.textContent).toContain('compte du NAS')
    expect(aller).not.toHaveBeenCalled()
  })
})

describe('Mes clés d\'accès', () => {
  const cle = { id: 'c1', nom: 'Téléphone', creee: '2026-12-01T10:00:00Z', derniere_utilisation: null }
  const etat = (o = {}) => api.lister.mockResolvedValue({ cles: [cle], maximum: 10, ajout_possible: true, ...o })

  it('liste et ajoute une clé nommée', async () => {
    etat()
    credentials.create.mockResolvedValue({ id: 'CAk', rawId: octets(8, 9), type: 'public-key',
      response: { clientDataJSON: octets(1), attestationObject: octets(2) } })
    await rendre(<MesClesAcces />)
    expect(hote.textContent).toContain('Téléphone')
    expect(hote.textContent).toContain('dernière connexion : jamais')
    const champ = hote.querySelector('input')!
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(champ, '  Portable ')
      champ.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await cliquer("Ajouter une clé d'accès")
    const demande = credentials.create.mock.calls[0][0].publicKey
    expect(Array.from(demande.user.id)).toEqual([4, 5])
    expect(Array.from(demande.excludeCredentials[0].id)).toEqual([6, 7])
    expect(api.ajouter).toHaveBeenCalledWith('Portable', {
      id: 'CAk', rawId: 'CAk', type: 'public-key', response: { clientDataJSON: 'AQ', attestationObject: 'Ag' } })
    expect(toast.success).toHaveBeenCalled()
  })

  it('session trop ancienne ou ouverte par une clé : renvoi vers le compte du NAS, retrait possible', async () => {
    etat({ ajout_possible: false })
    await rendre(<MesClesAcces />)
    expect(bouton("Ajouter une clé d'accès")).toBeUndefined()
    expect(hote.querySelector('a')!.getAttribute('href')).toContain('/api/auth/login?retour=')
    expect(bouton('Retirer Téléphone')).toBeTruthy()
  })

  it('retirer demande confirmation', async () => {
    etat()
    await rendre(<MesClesAcces />)
    await cliquer('Retirer Téléphone')
    expect(api.retirer).not.toHaveBeenCalled()
    await cliquer('Annuler')
    expect(api.retirer).not.toHaveBeenCalled()
    await cliquer('Retirer Téléphone')
    await act(async () => {
      Array.from(document.querySelectorAll('[role=alertdialog] button')).find(b => b.textContent === 'Retirer')!
        .dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    expect(api.retirer).toHaveBeenCalledWith('c1')
  })

  it('route http : ajout impossible, l\'adresse sécurisée est donnée', async () => {
    etat()
    navigateur(false)
    useAuthStore.setState({ adresseConnexion: 'https://ged.test.invalid' })
    await rendre(<MesClesAcces />)
    expect(hote.textContent).toContain('https://ged.test.invalid')
    expect(bouton("Ajouter une clé d'accès")).toBeUndefined()
  })
})
