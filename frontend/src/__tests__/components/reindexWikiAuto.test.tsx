/**
 * Tests — réindexation automatique du wiki (03/12/2026). API simulée, données fictives.
 * Le libellé dit quand et comment le wiki a été indexé ; l'administrateur coupe ou rallume.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const wiki = vi.hoisted(() => ({ indexEtat: vi.fn() }))
const systeme = vi.hoisted(() => ({ updateConfig: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ wikiApi: wiki, systemApi: systeme, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import ReindexWikiAuto, { libelleDerniere } from '../../components/wiki/ReindexWikiAuto'
import { useAuthStore } from '../../stores/authStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  wiki.indexEtat.mockReset(); systeme.updateConfig.mockReset(); toast.success.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('libelleDerniere', () => {
  it('jamais, automatique avec détail, ou en échec', () => {
    expect(libelleDerniere({ actif: true, heure: '03:30', dernier: null })).toBe("jamais indexé pour l'instant")
    const auto = libelleDerniere({ actif: true, heure: '03:30', dernier: { date: '2026-12-03T02:31:00Z', statut: 'completed', auto: true, resultat: { indexes: 12 } } })
    expect(auto).toMatch(/automatique, 12 page\(s\) mise\(s\) à jour/)
    expect(libelleDerniere({ actif: true, heure: '03:30', dernier: { date: null, statut: 'failed', auto: false, resultat: null } }))
      .toMatch(/à la main\) — en échec/)
  })
})

describe('ReindexWikiAuto', () => {
  it('l\'administrateur coupe la réindexation automatique', async () => {
    useAuthStore.setState({ authActive: false } as never)                 // auth éteinte = interface admin
    wiki.indexEtat.mockResolvedValue({ actif: true, heure: '03:30', dernier: null })
    systeme.updateConfig.mockResolvedValue({})
    await act(async () => { racine.render(<ReindexWikiAuto />) })
    expect(hote.textContent).toContain('Réindexé automatiquement chaque nuit à 03:30')
    await act(async () => { (hote.querySelector('input[type="checkbox"]') as HTMLInputElement).click() })
    expect(systeme.updateConfig).toHaveBeenCalledWith({ wiki_reindex_actif: 'false' })
    expect(toast.success).toHaveBeenCalledWith('Réindexation automatique du wiki coupée')
  })

  it('un utilisateur voit l\'état, sans les réglages', async () => {
    useAuthStore.setState({ authActive: true, suspensionJusqua: null,
      utilisateur: { id: 'u', identifiant: 'mlb', nom: 'Mlb', email: null, role: 'utilisateur' } } as never)
    wiki.indexEtat.mockResolvedValue({ actif: true, heure: '03:30', dernier: null })
    await act(async () => { racine.render(<ReindexWikiAuto />) })
    expect(hote.textContent).toContain('chaque nuit à 03:30')
    expect(hote.querySelector('input[type="checkbox"]')).toBeNull()
  })
})
