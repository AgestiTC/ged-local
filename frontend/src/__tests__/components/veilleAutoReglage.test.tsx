/**
 * Tests — Paramètres › Demandes Mise à jour internet › relevé automatique de la veille (étape 2, 26/12/2026).
 * Allumer demande confirmation (refus = rien n'est envoyé) ; couper, non ; la liste montre ce qui sort, vers où.
 * Rendu réel, API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ lireVeilleAuto: vi.fn(), reglerVeilleAuto: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
const confirmer = vi.hoisted(() => ({ reponse: true, appels: 0 }))
vi.mock('../../api', () => ({ dossiersApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({
  confirmerTexte: async () => { confirmer.appels += 1; return confirmer.reponse },
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import VeilleAutoReglage from '../../components/settings/VeilleAutoReglage'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const ETAT = (active: boolean) => ({
  active, heures: 6,
  dossiers: [{
    id: 'd1', slug: 'veille-fictive', titre: 'Veille fictive', veille_auto_le: null,
    flux: [{ id: 'f1', url: 'https://flux.exemple.test/rss', titre: null, actif: true, dernier_fetch: null,
      dernier_etat: 'erreur: HTTP 403', erreurs_suivies: 10, en_pause: true }],
  }],
})

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const interrupteur = () => hote.querySelector('input[role="switch"]') as HTMLInputElement

async function monter() {
  await act(async () => { racine.render(<VeilleAutoReglage />) })
  await attendre()
}

beforeEach(() => {
  confirmer.reponse = true
  confirmer.appels = 0
  api.lireVeilleAuto.mockResolvedValue(ETAT(false))
  api.reglerVeilleAuto.mockImplementation(async (d: { active?: boolean }) => ETAT(d.active ?? false))
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
  vi.clearAllMocks()
})

describe('Relevé automatique de la veille', () => {
  it('montre ce qui sort, et vers où', async () => {
    await monter()
    expect(hote.textContent).toContain('Veille fictive')
    expect(hote.textContent).toContain('https://flux.exemple.test/rss')
    expect(hote.textContent).toContain('en pause')
    expect(interrupteur().checked).toBe(false)
  })

  it('allumer demande confirmation ; un refus n\'envoie rien', async () => {
    confirmer.reponse = false
    await monter()
    await act(async () => { interrupteur().click() })
    await attendre()
    expect(confirmer.appels).toBe(1)
    expect(api.reglerVeilleAuto).not.toHaveBeenCalled()
  })

  it('allumer après confirmation, puis couper sans confirmation', async () => {
    await monter()
    await act(async () => { interrupteur().click() })
    await attendre()
    expect(api.reglerVeilleAuto).toHaveBeenLastCalledWith({ active: true })
    expect(interrupteur().checked).toBe(true)

    await act(async () => { interrupteur().click() })
    await attendre()
    expect(confirmer.appels).toBe(1)
    expect(api.reglerVeilleAuto).toHaveBeenLastCalledWith({ active: false })
  })
})
