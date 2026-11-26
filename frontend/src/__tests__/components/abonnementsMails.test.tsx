/**
 * Tests — Mes abonnements (plan mails-tri-pj, M3). Rendu réel, API simulée, données fictives.
 * La désinscription est une sortie Internet : jamais sans accord ; en un clic, le serveur s'en charge ;
 * sinon le lien s'ouvre chez l'utilisateur.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ abonnements: vi.fn(), marquerLus: vi.fn(), desinscrire: vi.fn() }))
const confirmations = vi.hoisted(() => ({ reponses: [] as boolean[], messages: [] as string[] }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({
  confirmerTexte: vi.fn((m: string) => {
    confirmations.messages.push(m)
    return Promise.resolve(confirmations.reponses.length ? confirmations.reponses.shift() as boolean : true)
  }),
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import AbonnementsMails from '../../components/mails/AbonnementsMails'
import { libelleCategorie } from '../../utils/mails'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const abonnement = (champs: Record<string, unknown> = {}) => ({
  compte_id: 'c1', expediteur: 'news@exemple.test', expediteur_nom: 'Lettre fictive', nb: 3, non_lus: 2,
  dernier: '2026-11-25T08:00:00Z', dernier_objet: 'Promo', message_id: 'm1', ids: ['m1', 'm2', 'm3'],
  desinscription: { un_clic: true, lien: true, mailto: false }, ...champs,
})

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const bouton = (texte: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').includes(texte))
async function cliquer(texte: string) {
  await act(async () => { bouton(texte)!.click() })
  await attendre(); await attendre()
}
async function rendre() {
  await act(async () => { racine.render(<AbonnementsMails onChange={vi.fn()} onFermer={vi.fn()} />) })
  await attendre(); await attendre()
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(api).forEach(f => f.mockReset())
  confirmations.reponses = []
  confirmations.messages = []
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('Mes abonnements', () => {
  it('libellés des catégories', () => {
    expect(libelleCategorie('lettres_info')).toBe("Lettre d'info")
    expect(libelleCategorie('information')).toBe('Information')
    expect(libelleCategorie('autre_chose')).toBe('autre_chose')
    expect(libelleCategorie(null)).toBe('')
  })

  it('un expéditeur par ligne ; refuser la confirmation n’appelle rien', async () => {
    api.abonnements.mockResolvedValue({ total: 1, abonnements: [abonnement()] })
    await rendre()
    expect(hote.textContent).toContain('Lettre fictive')
    expect(hote.textContent).toContain('3 mails, dont 2 non lus')
    confirmations.reponses = [false]
    await cliquer('Se désinscrire')
    expect(confirmations.messages[0]).toContain('Internet')
    expect(api.desinscrire).not.toHaveBeenCalled()
  })

  it('en un clic : le serveur s’en charge, rien ne s’ouvre', async () => {
    api.abonnements.mockResolvedValue({ total: 1, abonnements: [abonnement()] })
    api.desinscrire.mockResolvedValue({ mode: 'un_clic', fait: true, statut_http: 200 })
    const ouvrir = vi.spyOn(window, 'open').mockReturnValue(null)
    await rendre()
    await cliquer('Se désinscrire')
    expect(confirmations.messages[0]).toContain("prévient l'expéditeur directement")
    expect(api.desinscrire).toHaveBeenCalledWith('m1')
    expect(ouvrir).not.toHaveBeenCalled()
    expect(toast.success).toHaveBeenCalled()
    ouvrir.mockRestore()
  })

  it('sans un clic : la page de désinscription s’ouvre dans un onglet', async () => {
    api.abonnements.mockResolvedValue({ total: 1, abonnements: [abonnement({ desinscription: { un_clic: false, lien: true, mailto: false } })] })
    api.desinscrire.mockResolvedValue({ mode: 'lien', url: 'https://lettre.exemple.test/desabo', mailto: null })
    const ouvrir = vi.spyOn(window, 'open').mockReturnValue(null)
    await rendre()
    await cliquer('Se désinscrire')
    expect(confirmations.messages[0]).toContain('nouvel onglet')
    expect(ouvrir).toHaveBeenCalledWith('https://lettre.exemple.test/desabo', '_blank', 'noopener,noreferrer')
    ouvrir.mockRestore()
  })

  it('pas de moyen de désinscription : bouton grisé ; « Tout marquer lu » envoie les ids', async () => {
    api.abonnements.mockResolvedValue({ total: 1, abonnements: [abonnement({ desinscription: null, message_id: null })] })
    api.marquerLus.mockResolvedValue({ marques: 2, erreurs: [] })
    await rendre()
    expect((bouton('Se désinscrire') as HTMLButtonElement).disabled).toBe(true)
    await cliquer('Tout marquer lu')
    expect(api.marquerLus).toHaveBeenCalledWith(['m1', 'm2', 'm3'])
  })
})
