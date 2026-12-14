/**
 * Tests — petit écran : menu du compte replié, barre de retour des volets plein écran, liens vers Paramètres.
 * La mise en page elle-même (largeurs) se contrôle dans un vrai navigateur : jsdom ne calcule aucune taille.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import BarreRetour from '../../components/common/BarreRetour'
import MenuUtilisateur from '../../components/layout/MenuUtilisateur'
import { useAuthStore } from '../../stores/authStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('menu du compte sur téléphone', () => {
  const deconnecter = vi.fn(async () => {})
  beforeEach(() => {
    useAuthStore.setState({
      authActive: true, deconnecter,
      utilisateur: { identifiant: 'camille.fictif', nom: 'Camille Fictif', role: 'admin', email: null },
    } as never)
  })
  const icone = () => hote.querySelector<HTMLButtonElement>('button[aria-label="Mon compte : Camille Fictif"]')!
  const entree = (t: string) => Array.from(hote.querySelectorAll<HTMLElement>('.sm\\:hidden button, .sm\\:hidden a'))
    .find(e => e.textContent?.includes(t))

  it('replie thème, clés d\'accès et déconnexion derrière une icône', async () => {
    await act(async () => { racine.render(<MemoryRouter><MenuUtilisateur /></MemoryRouter>) })
    expect(entree('Se déconnecter')).toBeUndefined()
    await act(async () => { icone().click() })
    expect(icone().getAttribute('aria-expanded')).toBe('true')
    expect(entree('Thème')).toBeTruthy()
    expect(entree("Mes clés d'accès")?.getAttribute('href')).toBe('/cles-acces')
    await act(async () => { entree('Se déconnecter')!.click() })
    expect(deconnecter).toHaveBeenCalledOnce()
  })
})

describe('barre de retour', () => {
  it('ramène à la liste', async () => {
    const retour = vi.fn()
    await act(async () => { racine.render(<BarreRetour libelle="Mes mails" onRetour={retour} className="lg:hidden" />) })
    const b = hote.querySelector('button')!
    expect(b.textContent).toContain('Mes mails')
    await act(async () => { b.click() })
    expect(retour).toHaveBeenCalledOnce()
  })
})

describe('liens vers une section de Paramètres', () => {
  it('passent par ?section= (la page ne lit pas l\'ancre) et visent une section qui existe', () => {
    const src = join(process.cwd(), 'src')
    const fichiers = (readdirSync(src, { recursive: true }) as string[]).filter(f => f.endsWith('.tsx') && !f.includes('__tests__'))
    const page = readFileSync(join(src, 'pages', 'SettingsPage.tsx'), 'utf8')
    let vus = 0
    for (const f of fichiers) {
      const code = readFileSync(join(src, f), 'utf8')
      expect(/["'`]\/settings#/.test(code), f).toBe(false)
      for (const [, id] of code.matchAll(/\/settings\?section=(set-[a-z-]+)/g)) {
        vus++
        expect(page.includes(`id: '${id}'`), `${f} → ${id}`).toBe(true)
      }
    }
    expect(vus).toBeGreaterThan(0)
  })
})
