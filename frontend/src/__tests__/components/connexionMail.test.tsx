/**
 * Tests — connexion par un lien reçu par mail : demande, page du lien, mon adresse, réglage. Rendu réel, API simulée,
 * données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
vi.mock('../../api', () => ({ authApi: { urlBase: () => '/api' } }))
vi.mock('../../api/connexionMail', () => ({
  connexionMailApi: {
    demander: vi.fn(), connexion: vi.fn(), monAdresse: vi.fn(), proposer: vi.fn(), confirmer: vi.fn(), retirer: vi.fn(),
    reglages: vi.fn(), regler: vi.fn(), retirerPersonne: vi.fn(),
  },
}))
const toast = { success: vi.fn(), error: vi.fn() }
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { connexionMailApi } from '../../api/connexionMail'
import EcranConnexion from '../../components/auth/EcranConnexion'
import EcranLienMail from '../../components/auth/EcranLienMail'
import { ConfirmationProvider } from '../../components/common/Confirmation'
import ConnexionMailAdmin from '../../components/settings/ConnexionMailAdmin'
import MonAdresseConnexion from '../../components/settings/MonAdresseConnexion'
import { useAuthStore } from '../../stores/authStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const api = vi.mocked(connexionMailApi)
let hote: HTMLDivElement
let racine: Root
const rendre = (el: JSX.Element) => act(async () => { racine.render(<ConfirmationProvider>{el}</ConfirmationProvider>) })
const bouton = (texte: string) => Array.from(document.querySelectorAll('button'))
  .find(b => b.textContent?.includes(texte) || b.getAttribute('aria-label') === texte)
const cliquer = async (texte: string) => {
  const b = bouton(texte)
  expect(b, texte).toBeTruthy()
  await act(async () => { b!.click() })
}
const saisir = async (valeur: string) => {
  const champ = document.querySelector('input')!
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(champ, valeur)
    champ.dispatchEvent(new Event('input', { bubbles: true }))
  })
}
const refus = (detail: string) => ({ response: { data: { detail } } })

beforeEach(() => {
  vi.clearAllMocks()
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  useAuthStore.setState({ authActive: true, adresseConnexion: window.location.origin, wikiUrl: null, connexionMail: true,
    sessionExpiree: false, utilisateur: null, charger: async () => {} })
})
afterEach(() => { act(() => racine.unmount()); document.body.innerHTML = ''; window.history.replaceState(null, '', '/') })

describe('écran de connexion', () => {
  it('ne propose rien quand l’option est éteinte', async () => {
    useAuthStore.setState({ connexionMail: false })
    await rendre(<EcranConnexion />)
    expect(hote.textContent).not.toContain('par mail')
  })

  it('demande un lien sans dire si l’adresse est connue', async () => {
    api.demander.mockResolvedValue(undefined)
    window.history.replaceState(null, '', '/ged?q=x&auth_erreur=echange_refuse')
    await rendre(<EcranConnexion />)
    expect(hote.querySelector('[role=alert]')?.textContent).toContain('refusé la connexion plusieurs fois')
    await cliquer('Recevoir un lien de connexion par mail')
    await saisir('camille@exemple.test')
    await cliquer('Envoyer le lien')
    expect(api.demander).toHaveBeenCalledWith('camille@exemple.test', '/ged?q=x')
    expect(hote.querySelector('[role=status]')?.textContent).toContain('Si cette adresse est enregistrée')
  })

  it('montre le refus du serveur et garde la saisie', async () => {
    api.demander.mockRejectedValue(refus("Trop de demandes, réessayez dans un quart d'heure."))
    await rendre(<EcranConnexion />)
    await cliquer('Recevoir un lien')
    await saisir('camille@exemple.test')
    await cliquer('Envoyer le lien')
    expect(hote.textContent).toContain('Trop de demandes')
    expect(hote.querySelector('input')?.value).toBe('camille@exemple.test')
  })
})

describe('page du lien', () => {
  it('n’utilise le jeton que sur un clic, et le retire de l’adresse', async () => {
    api.connexion.mockResolvedValue('/ged')
    window.history.replaceState(null, '', '/connexion-mail#jeton-fictif')
    const aller = vi.fn()
    await rendre(<EcranLienMail aller={aller} />)
    expect(window.location.hash).toBe('')
    expect(api.connexion).not.toHaveBeenCalled()
    await cliquer('Ouvrir ma session')
    expect(api.connexion).toHaveBeenCalledWith('jeton-fictif')
    expect(aller).toHaveBeenCalledWith('/ged')
  })

  it('dit qu’un lien est périmé ou incomplet', async () => {
    api.connexion.mockRejectedValue(refus('Ce lien a expiré ou a déjà servi. Demandez-en un nouveau.'))
    window.history.replaceState(null, '', '/connexion-mail#vieux')
    await rendre(<EcranLienMail aller={vi.fn()} />)
    await cliquer('Ouvrir ma session')
    expect(hote.textContent).toContain('a déjà servi')
    act(() => racine.unmount()); racine = createRoot(hote)
    await rendre(<EcranLienMail aller={vi.fn()} />)
    expect(hote.textContent).toContain('incomplet')
  })
})

describe('mon adresse', () => {
  const etat = { active: true, adresse: null, adresse_nas: null, ajout_possible: true }

  it('se confirme par un code', async () => {
    api.monAdresse.mockResolvedValueOnce(etat).mockResolvedValue({ ...etat, adresse: 'camille@exemple.test' })
    api.proposer.mockResolvedValue('camille@exemple.test')
    api.confirmer.mockResolvedValue('camille@exemple.test')
    await rendre(<MonAdresseConnexion lienNas="/api/auth/login" />)
    await saisir('camille@exemple.test')
    await cliquer('Recevoir un code')
    await saisir('ABCD 2345')
    await cliquer('Confirmer')
    expect(api.confirmer).toHaveBeenCalledWith('ABCD 2345')
    expect(bouton('Retirer mon adresse')).toBeTruthy()
  })

  it('reste cachée quand l’option est éteinte, et demande une connexion récente sinon', async () => {
    api.monAdresse.mockResolvedValueOnce({ ...etat, active: false })
    await rendre(<MonAdresseConnexion lienNas="/api/auth/login" />)
    expect(hote.querySelector('section')).toBeNull()
    act(() => racine.unmount()); racine = createRoot(hote)
    api.monAdresse.mockResolvedValueOnce({ ...etat, ajout_possible: false })
    await rendre(<MonAdresseConnexion lienNas="/api/auth/login" />)
    expect(hote.querySelector('input')).toBeNull()
    expect(hote.querySelector('a')?.getAttribute('href')).toBe('/api/auth/login')
  })
})

describe('réglage', () => {
  const r = { active: false, compte_id: null, compte_a_un_autre: false, personnes: [],
    boites: [{ id: 'b1', libelle: 'Foyer', adresse: 'foyer@exemple.test' }] }

  it('active avec la boîte choisie', async () => {
    api.reglages.mockResolvedValue(r)
    api.regler.mockResolvedValue({ ...r, active: true, compte_id: 'b1' })
    await rendre(<ConnexionMailAdmin />)
    await cliquer('Activer')
    expect(api.regler).toHaveBeenCalledWith(true, 'b1')
    expect(bouton('Désactiver')).toBeTruthy()
    expect(hote.textContent).toContain('Ajouter la mienne')
  })

  it('explique quoi faire sans boîte capable d’envoyer', async () => {
    api.reglages.mockResolvedValue({ ...r, boites: [] })
    await rendre(<ConnexionMailAdmin />)
    expect(hote.textContent).toContain('Aucune de vos boîtes ne sait envoyer')
    expect(bouton('Activer')).toBeUndefined()
  })
})
