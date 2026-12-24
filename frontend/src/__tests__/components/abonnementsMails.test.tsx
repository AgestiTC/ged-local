/**
 * Tests — Mes abonnements (plan mails-tri-pj, M3). Rendu réel, API simulée, données fictives.
 * La désinscription est une sortie Internet : jamais sans accord ; en un clic, le serveur s'en charge ;
 * sinon le lien s'ouvre chez l'utilisateur.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ abonnements: vi.fn(), marquerLus: vi.fn(), desinscrire: vi.fn(), desinscrireLot: vi.fn(), supprimerMails: vi.fn() }))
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

  it('étape 6 : badge « à décider », cases, UNE confirmation pour le lot, puis corbeille proposée', async () => {
    const second = abonnement({ compte_id: 'c1', expediteur: 'promo@boutique.test', expediteur_nom: 'Boutique', message_id: 'p1',
      ids: ['p1', 'p2'], desinscription: { un_clic: false, lien: false, mailto: true } })
    api.abonnements.mockResolvedValue({ total: 2, abonnements: [abonnement({ a_decider: true }), second] })
    api.desinscrireLot.mockResolvedValue({ faits: 1, resultats: [
      { message_id: 'm1', expediteur: 'news@exemple.test', mode: 'un_clic', fait: true, statut_http: 200 },
      { message_id: 'p1', expediteur: 'promo@boutique.test', mode: null, fait: false, erreur: 'pas de SMTP' },
    ] })
    api.supprimerMails.mockResolvedValue({ supprimes: 3, actions: [], dossier: null })
    await rendre()
    expect(hote.textContent).toContain('jamais ouvertes — se désinscrire ?')
    expect(hote.textContent).toContain('1 désinscription proposée')
    expect(bouton('Se désinscrire de la sélection')).toBeUndefined()        // rien de coché : pas de bouton de lot
    const cases = Array.from(hote.querySelectorAll('input[type=checkbox]')) as HTMLInputElement[]
    await act(async () => { cases[0].click() }); await act(async () => { cases[1].click() }); await attendre()
    await cliquer('Se désinscrire de la sélection (2)')
    expect(confirmations.messages).toHaveLength(1)                          // UNE confirmation pour tout le lot
    expect(confirmations.messages[0]).toContain('Internet')
    expect(confirmations.messages[0]).toContain('Lettre fictive, Boutique')
    expect(api.desinscrireLot).toHaveBeenCalledWith(['m1', 'p1'])
    expect(toast.success).toHaveBeenCalledWith('1 désinscription envoyée')
    expect(toast.error).toHaveBeenCalledWith('promo@boutique.test : pas de SMTP')
    // la corbeille est proposée pour les lettres de l'expéditeur désinscrit seulement (3 ids), et reste à décider
    await cliquer('Mettre à la corbeille ses 3 lettres')
    expect(api.supprimerMails).toHaveBeenCalledWith(['m1', 'm2', 'm3'])
  })

  it('étape 6 : « désabonné le » affiché, case grisée ; le mailto est envoyé par le serveur', async () => {
    api.abonnements.mockResolvedValue({ total: 1, abonnements: [abonnement({ desabonne_le: '2026-12-20T10:00:00Z', desabonne_mode: 'mailto',
      desinscription: { un_clic: false, lien: false, mailto: true } })] })
    api.desinscrire.mockResolvedValue({ mode: 'mailto', fait: true, envoye_a: 'desabo@exemple.test' })
    const ouvrir = vi.spyOn(window, 'open').mockReturnValue(null)
    await rendre()
    expect(hote.textContent).toContain('désabonné le')
    expect((hote.querySelector('input[type=checkbox]') as HTMLInputElement).disabled).toBe(true)
    await cliquer('Se désinscrire')
    expect(confirmations.messages[0]).toContain('depuis votre boîte')
    expect(ouvrir).not.toHaveBeenCalled()
    expect(toast.success).toHaveBeenCalledWith('Mail de désinscription envoyé à desabo@exemple.test')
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
