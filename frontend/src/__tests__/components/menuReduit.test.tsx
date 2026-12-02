/**
 * Tests — menu principal réduit (02/12/2026). Rendu réel, API simulée.
 * Logo → menu réduit à ses icônes (noms en infobulle), mémorisé ; ⟩ le rouvre ; sur téléphone, le logo ne réduit pas.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

vi.mock('../../api', () => ({
  dossiersApi: { list: vi.fn().mockResolvedValue([]), get: vi.fn() },
  fiscaliteApi: { disponible: vi.fn().mockResolvedValue({ disponible: false }) },
  systemApi: { version: vi.fn().mockResolvedValue({ version: '1.0.0' }), getConfig: vi.fn().mockResolvedValue({}) },
}))
vi.mock('../../components/ia/BadgesIa', () => ({ MentionSidebar: () => null }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import Sidebar, { CLE_MENU_REDUIT } from '../../components/layout/Sidebar'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const ecran = (large: boolean) => {
  window.matchMedia = vi.fn().mockReturnValue({ matches: large }) as unknown as typeof window.matchMedia
}
const rendre = async () => {
  await act(async () => { racine.render(<MemoryRouter initialEntries={['/agenda']}><Sidebar /></MemoryRouter>) })
}
const nav = () => hote.querySelector('nav') as HTMLElement
const lien = (nom: string) => Array.from(hote.querySelectorAll('a')).find(a => a.textContent?.trim() === nom) as HTMLAnchorElement

beforeEach(() => {
  localStorage.clear()
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('Menu principal réduit', () => {
  it('logo → réduit (mémorisé), icônes avec leur nom en infobulle ; ⟩ → rouvert', async () => {
    ecran(true)
    await rendre()
    expect(nav().className).toContain('md:w-52')
    expect(hote.querySelector('[aria-label="Rouvrir le menu"]')).toBeNull()
    await act(async () => { (hote.querySelector('[aria-label="Réduire le menu"]') as HTMLButtonElement).click() })
    expect(nav().className).toContain('md:w-14')
    expect(localStorage.getItem(CLE_MENU_REDUIT)).toBe('true')
    expect(lien('Agenda').title).toBe('Agenda')                          // nom au survol
    expect(lien('Agenda').querySelector('span')?.className).toContain('md:sr-only')
    expect(lien('Agenda').className).toContain('bg-blue-600')            // la page en cours reste repérée
    await act(async () => { (hote.querySelector('[aria-label="Rouvrir le menu"]') as HTMLButtonElement).click() })
    expect(nav().className).toContain('md:w-52')
    expect(localStorage.getItem(CLE_MENU_REDUIT)).toBe('false')
  })

  it('le choix est repris au chargement suivant', async () => {
    ecran(true)
    localStorage.setItem(CLE_MENU_REDUIT, 'true')
    await rendre()
    expect(nav().className).toContain('md:w-14')
    expect(hote.querySelector('[aria-label="Rouvrir le menu"]')).not.toBeNull()
  })

  it('sur téléphone, le logo du tiroir ne réduit pas le menu', async () => {
    ecran(false)
    await rendre()
    await act(async () => { (hote.querySelector('[aria-label="Réduire le menu"]') as HTMLButtonElement).click() })
    expect(nav().className).toContain('md:w-52')
    expect(localStorage.getItem(CLE_MENU_REDUIT)).toBeNull()
  })
})
