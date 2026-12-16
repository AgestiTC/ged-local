/**
 * Tests — barre de navigation en haut (thèmes des saisons, étape 3) : mêmes droits que le menu latéral,
 * un menu déroulant par groupe, clavier (↓, Échap), Wiki et « Ouvrir WIKI », tiroir gardé sur téléphone.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const hoisted = vi.hoisted(() => ({ cfg: {} as Record<string, unknown> }))
vi.mock('../../api', () => ({
  dossiersApi: { list: vi.fn().mockResolvedValue([]), get: vi.fn() },
  fiscaliteApi: { disponible: vi.fn().mockResolvedValue({ disponible: false }) },
  systemApi: { version: vi.fn().mockResolvedValue({ version: '1.0.0' }), getConfig: vi.fn(() => Promise.resolve(hoisted.cfg)) },
}))
vi.mock('../../components/ia/BadgesIa', () => ({ MentionSidebar: () => null }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import BarreNavigation from '../../components/layout/BarreNavigation'
import Sidebar from '../../components/layout/Sidebar'
import { useAuthStore } from '../../stores/authStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const rendre = async (chemin = '/ged') => {
  await act(async () => {
    racine.render(<MemoryRouter initialEntries={[chemin]}><BarreNavigation><span>entete</span></BarreNavigation></MemoryRouter>)
  })
}
const lien = (nom: string) => Array.from(hote.querySelectorAll('a')).find(a => a.textContent?.trim() === nom)
const groupe = (nom: string) =>
  hote.querySelector<HTMLButtonElement>(`button[aria-haspopup="menu"][title="${nom}"]`) ?? undefined
const role = (r: 'admin' | 'utilisateur') =>
  useAuthStore.setState({ authActive: true, utilisateur: { identifiant: 'x', nom: 'X', email: null, role: r } as never })
const touche = (el: Element, key: string) =>
  act(() => { el.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })) })

beforeEach(() => {
  localStorage.clear()
  hoisted.cfg = {}
  window.matchMedia = vi.fn().mockReturnValue({ matches: true }) as unknown as typeof window.matchMedia
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => {
  act(() => racine.unmount()); hote.remove()
  useAuthStore.setState({ authActive: false, utilisateur: null, wikiUrl: null })
})

describe('barre de navigation en haut', () => {
  it('calque décoratif : neige dans la barre derrière le menu, sans clic ; rien sans thème', async () => {
    await act(async () => {
      racine.render(<MemoryRouter><BarreNavigation theme="noel" particules scenes><span>entete</span></BarreNavigation></MemoryRouter>)
    })
    const calque = hote.querySelector('[data-calque-barre]')!
    expect(calque.className).toMatch(/pointer-events-none/)
    expect(calque.className).toMatch(/overflow-hidden/)
    expect(calque.className).toMatch(/hidden md:block/)
    expect(calque.getAttribute('aria-hidden')).toBe('true')
    expect(calque.querySelector('[data-particules="neige"][data-zone="barre"]')).not.toBeNull()
    expect(hote.querySelector('nav')!.className).toContain('relative')   // peint après le calque
    await rendre('/')
    expect(hote.querySelector('[data-calque-barre]')).toBeNull()
  })

  it('un bouton par groupe, Créer en lien direct, l’en-tête à droite', async () => {
    await rendre('/ged')
    for (const g of ['Documents', 'Communication', 'Intégrations']) expect(groupe(g)).toBeDefined()
    expect(lien('Créer')?.getAttribute('href')).toBe('/')
    expect(groupe('Créer')).toBeUndefined()
    expect(hote.textContent).toContain('entete')
    // Fermés par défaut : aucune entrée de groupe n'est dans la page.
    expect(lien('GED')).toBeUndefined()
  })

  it('admin : Administration contient Journaux et Paramètres', async () => {
    role('admin')
    await rendre('/')
    await act(async () => { groupe('Administration')!.click() })
    expect(lien('Journaux')?.getAttribute('href')).toBe('/logs')
    expect(lien('Paramètres')?.getAttribute('href')).toBe('/settings')
  })

  it('utilisateur : pas de groupe Administration, pas de Doublons', async () => {
    role('utilisateur')
    await rendre('/')
    expect(groupe('Administration')).toBeUndefined()
    await act(async () => { groupe('Documents')!.click() })
    expect(lien('GED')).toBeDefined()
    expect(lien('Doublons')).toBeUndefined()
  })

  it('un seul menu ouvert à la fois ; le groupe de la page en cours est marqué', async () => {
    await rendre('/agenda')
    expect(groupe('Communication')!.className).toContain('bg-white/20')
    await act(async () => { groupe('Documents')!.click() })
    expect(lien('GED')).toBeDefined()
    await act(async () => { groupe('Communication')!.click() })
    expect(lien('GED')).toBeUndefined()
    expect(lien('Agenda')?.getAttribute('aria-current')).toBe('page')
  })

  it('clavier : ↓ ouvre et donne le focus à la 1re entrée, ↓ avance, Échap referme et rend le focus', async () => {
    await rendre('/ged')
    const b = groupe('Communication')!
    b.focus()
    await touche(b, 'ArrowDown')
    expect(document.activeElement?.textContent?.trim()).toBe('Mails')
    await touche(document.activeElement!, 'ArrowDown')
    expect(document.activeElement?.textContent?.trim()).toBe('Agenda')
    await touche(document.activeElement!, 'End')
    expect(document.activeElement?.textContent?.trim()).toBe('Contacts')
    await touche(document.activeElement!, 'Escape')
    expect(lien('Agenda')).toBeUndefined()
    expect(document.activeElement).toBe(b)
  })

  it('un clic hors de la barre referme le menu', async () => {
    await rendre('/ged')
    await act(async () => { groupe('Documents')!.click() })
    expect(lien('GED')).toBeDefined()
    await act(async () => { document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true })) })
    expect(lien('GED')).toBeUndefined()
  })

  it('Wiki avec BookStack : ses pages et « Ouvrir WIKI » dans Intégrations', async () => {
    hoisted.cfg = { bookstack_url: { valeur: 'https://wiki.test.invalid' } }
    await rendre('/ged')
    await act(async () => { groupe('Intégrations')!.click() })
    for (const n of ['Liste des livres', 'Publier', 'Réception des docs', 'Ouvrir WIKI']) expect(lien(n)).toBeDefined()
    expect(lien('Ouvrir WIKI')!.getAttribute('target')).toBe('_blank')
  })

  it('sans BookStack : Intégrations n’offre que « Réception des docs »', async () => {
    await rendre('/ged')
    await act(async () => { groupe('Intégrations')!.click() })
    expect(lien('Réception des docs')).toBeDefined()
    expect(lien('Publier')).toBeUndefined()
    expect(lien('Ouvrir WIKI')).toBeUndefined()
  })
})

describe('menu latéral en tiroir seulement (barre en haut choisie)', () => {
  it('caché sur ordinateur, jamais réduit', async () => {
    localStorage.setItem('mtq_menu_reduit', 'true')
    await act(async () => {
      racine.render(<MemoryRouter initialEntries={['/ged']}><Sidebar tiroirSeulement /></MemoryRouter>)
    })
    const nav = hote.querySelector('nav')!
    expect(nav.className).toContain('md:hidden')
    expect(nav.className).not.toContain('md:w-14')
    // Non réduit : les libellés sont visibles (pas de md:sr-only).
    expect(lien('GED')?.querySelector('span')?.className ?? '').not.toContain('md:sr-only')
  })
})
