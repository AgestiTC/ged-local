/**
 * Tests — en-tête intégré à la barre colorée : fond transparent, boutons en carrés translucides,
 * libellés réduits, bonnet de Père Noël sur l'avatar en thème « noel » ; non intégré inchangé (blanc).
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

// Toute l'API est neutralisée : chaque méthode répond une promesse vide (rien ne part sur le réseau).
vi.mock('../../api', async (importOriginal) => {
  const reel = await importOriginal<Record<string, unknown>>()
  const neutre = () => new Proxy({}, { get: () => vi.fn(() => Promise.resolve({})) })
  return Object.fromEntries(Object.keys(reel).map(k => [k, neutre()]))
})

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import Header from '../../components/layout/Header'
import { useAuthStore } from '../../stores/authStore'
import { useMailsEnteteStore } from '../../stores/mailsEnteteStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const rendre = async (integre: boolean, theme?: string) => {
  await act(async () => {
    racine.render(<MemoryRouter><Header integre={integre} theme={theme} /></MemoryRouter>)
  })
}
const entete = () => hote.querySelector('header') as HTMLElement
const compte = () => hote.querySelector('[aria-label^="Mon compte"]') as HTMLElement

beforeEach(() => {
  localStorage.clear()
  window.matchMedia = vi.fn().mockReturnValue({ matches: true }) as unknown as typeof window.matchMedia
  useAuthStore.setState({ authActive: true, utilisateur: { identifiant: 'x', nom: 'Thomas', email: null, role: 'admin' } as never })
  useMailsEnteteStore.setState({ compteurs: { boites: 1, prioritaires: 2, non_lus: 5 } as never, relire: vi.fn() as never })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => {
  act(() => racine.unmount()); hote.remove()
  useAuthStore.setState({ authActive: false, utilisateur: null })
})

describe('Header intégré', () => {
  it('perd le fond blanc, l\'ombre, l\'arrondi et la bordure dès md', async () => {
    await rendre(true)
    const c = entete().className
    expect(c).toContain('md:bg-transparent')
    expect(c).toContain('md:shadow-none')
    expect(c).not.toContain('md:rounded-lg')
    expect(c).not.toContain('md:shadow-sm')
  })

  it('boutons-icônes en carrés translucides clairs', async () => {
    await rendre(true)
    for (const sel of ['[aria-label="Notifications"]', '[aria-label^="Mes mails"]', '[aria-label^="État des services"]', '[aria-label^="Mon compte"]', '[title="Briefing du jour"]']) {
      const b = hote.querySelector(sel) as HTMLElement | null
      expect(b, sel).not.toBeNull()
      expect(b!.className, sel).toContain('md:bg-white/15')
      expect(b!.className, sel).toContain('md:text-white')
      expect(b!.className, sel).toContain('md:focus-visible:ring-white')
    }
  })

  it('libellés en 11 px et pastille du compteur de mails rouge', async () => {
    await rendre(true)
    const services = hote.querySelector('[aria-label^="État des services"]') as HTMLElement
    expect(services.className).toContain('md:text-[11px]')
    const mails = hote.querySelector('[aria-label^="Mes mails"]') as HTMLElement
    expect(mails.querySelector('span')!.className).toContain('bg-red-600')
  })

  it('les menus déroulants gardent fond blanc et texte sombre', async () => {
    await rendre(true)
    await act(async () => { compte().click() })
    const menu = hote.querySelector('[role="menu"]') as HTMLElement
    expect(menu.className).toContain('bg-white')
    expect(menu.className).not.toContain('text-white')
    await act(async () => { (hote.querySelector('[aria-label^="État des services"]') as HTMLElement).click() })
    const dialogue = hote.querySelector('[role="dialog"]') as HTMLElement
    expect(dialogue.className).toContain('bg-white')
    expect(dialogue.className).not.toContain('text-white')
  })

  it('bonnet de Père Noël sur l\'avatar en thème noel seulement', async () => {
    await rendre(true, 'noel')
    expect(hote.querySelector('[data-testid="bonnet-noel"]')).not.toBeNull()
    await rendre(true, 'paques')
    expect(hote.querySelector('[data-testid="bonnet-noel"]')).toBeNull()
    await rendre(false, 'noel')
    expect(hote.querySelector('[data-testid="bonnet-noel"]')).toBeNull()
  })
})

describe('Header non intégré', () => {
  it('reste blanc, texte gris, sans classe d\'intégration', async () => {
    await rendre(false, 'noel')
    const c = entete().className
    expect(c).toContain('bg-white')
    expect(c).not.toContain('md:bg-transparent')
    expect(hote.innerHTML).not.toContain('md:bg-white/15')
    expect(hote.querySelector('[aria-label="Notifications"]')!.className).toContain('text-gray-400')
  })
})
