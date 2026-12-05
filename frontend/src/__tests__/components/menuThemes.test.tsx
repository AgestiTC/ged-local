/**
 * Tests — rendu du menu par thèmes (plan cohérence, étape 7) : Journaux visibles pour l'admin seulement,
 * groupes repliables et mémorisés, groupe de la page active ouvert d'office, mode réduit conservé.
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
import Sidebar from '../../components/layout/Sidebar'
import { useAuthStore } from '../../stores/authStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const rendre = async (chemin = '/ged') => {
  await act(async () => { racine.render(<MemoryRouter initialEntries={[chemin]}><Sidebar /></MemoryRouter>) })
}
const lien = (nom: string) => Array.from(hote.querySelectorAll('a')).find(a => a.textContent?.trim() === nom)
const entete = (nom: string) =>
  Array.from(hote.querySelectorAll('button[aria-expanded]')).find(b => b.textContent?.trim() === nom) as HTMLButtonElement | undefined
const role = (r: 'admin' | 'utilisateur') =>
  useAuthStore.setState({ authActive: true, utilisateur: { identifiant: 'x', nom: 'X', email: null, role: r } as never })

beforeEach(() => {
  localStorage.clear()
  hoisted.cfg = {}
  window.matchMedia = vi.fn().mockReturnValue({ matches: true }) as unknown as typeof window.matchMedia
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => {
  act(() => racine.unmount()); hote.remove()
  useAuthStore.setState({ authActive: false, utilisateur: null })
})

describe('menu par thèmes', () => {
  it('admin : Journaux est dans le groupe Administration, avec /logs', async () => {
    role('admin')
    await rendre('/')
    expect(entete('Administration')).toBeDefined()
    expect(lien('Journaux')?.getAttribute('href')).toBe('/logs')
    expect(lien('Paramètres')?.getAttribute('href')).toBe('/settings')
  })

  it('utilisateur : ni Journaux, ni groupe Administration', async () => {
    role('utilisateur')
    await rendre('/')
    expect(lien('Journaux')).toBeUndefined()
    expect(entete('Administration')).toBeUndefined()
    expect(lien('GED')).toBeDefined()
  })

  it('Créer est seul, hors groupe', async () => {
    await rendre('/ged')
    expect(lien('Créer')?.getAttribute('href')).toBe('/')
    expect(entete('Créer')).toBeUndefined()
  })

  it('un groupe se replie, et le choix est mémorisé', async () => {
    await rendre('/ged')
    expect(lien('Agenda')).toBeDefined()                 // Communication ouvert par défaut
    await act(async () => { entete('Communication')!.click() })
    expect(lien('Agenda')).toBeUndefined()
    expect(localStorage.getItem('mtq_menu_groupe_communication')).toBe('false')
    // Rechargement : toujours replié
    act(() => racine.unmount()); racine = createRoot(hote)
    await rendre('/ged')
    expect(lien('Agenda')).toBeUndefined()
    await act(async () => { entete('Communication')!.click() })
    expect(lien('Agenda')).toBeDefined()
    expect(localStorage.getItem('mtq_menu_groupe_communication')).toBe('true')
  })

  it('le groupe de la page active reste ouvert même mémorisé replié', async () => {
    localStorage.setItem('mtq_menu_groupe_communication', 'false')
    await rendre('/agenda')
    expect(lien('Agenda')).toBeDefined()
    expect(lien('Agenda')!.className).toContain('bg-blue-600')
  })

  it('sans BookStack, Intégrations n\'affiche que « Réception des docs »', async () => {
    await rendre('/ged')
    expect(lien('Réception des docs')?.getAttribute('href')).toBe('/doc-applications')
    expect(lien('Doc des applis')).toBeUndefined()
    expect(lien('Publier')).toBeUndefined()
    expect(lien('Liste des livres')).toBeUndefined()
  })

  it('avec BookStack : Livres, Publier, Réception des docs, Ouvrir le wiki', async () => {
    hoisted.cfg = { bookstack_url: { valeur: 'https://wiki.test.invalid' } }
    await rendre('/ged')
    for (const n of ['Liste des livres', 'Publier', 'Réception des docs', 'Ouvrir WIKI']) expect(lien(n)).toBeDefined()
  })

  it('plus de faux voyant « Ollama · Tika · pgvector »', async () => {
    await rendre('/ged')
    expect(hote.textContent).not.toContain('pgvector')
  })

  it('mode réduit : les entrées restent accessibles même groupe replié, icône de groupe titrée', async () => {
    localStorage.setItem('mtq_menu_reduit', 'true')
    localStorage.setItem('mtq_menu_groupe_communication', 'false')
    await rendre('/ged')
    expect(lien('Agenda')?.title).toBe('Agenda')
    expect(hote.querySelector('[title="Communication"]')).not.toBeNull()
  })

  it("cliquer l'en-tête du groupe de la page active ne change ni l'état ni le stockage", async () => {
    await rendre('/agenda')
    const b = entete('Communication')!
    expect(b.getAttribute('aria-disabled')).toBe('true')
    expect(b.title).toBe('Page en cours')
    await act(async () => { b.click() })
    expect(entete('Communication')!.getAttribute('aria-expanded')).toBe('true')
    expect(lien('Agenda')).toBeDefined()
    expect(localStorage.getItem('mtq_menu_groupe_communication')).toBeNull()
  })

  it('utilisateur avec lien du wiki (authStore) : Wiki complet, sans appel à getConfig', async () => {
    const { systemApi } = await import('../../api')
    vi.mocked(systemApi.getConfig).mockClear()
    role('utilisateur')
    useAuthStore.setState({ wikiUrl: 'https://wiki.test.invalid/' })
    await rendre('/ged')
    expect(systemApi.getConfig).not.toHaveBeenCalled()
    for (const n of ['Liste des livres', 'Publier', 'Réception des docs', 'Ouvrir WIKI']) expect(lien(n)).toBeDefined()
    useAuthStore.setState({ wikiUrl: null })
  })
})
