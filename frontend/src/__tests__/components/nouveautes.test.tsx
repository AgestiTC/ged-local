/**
 * Tests — écran « Nouveautés » (26/12/2026) : un clic sur le numéro de version sous « Matothèque »
 * ouvre le journal des versions, dix à la fois, la version installée signalée. API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ nouveautes: vi.fn() }))
vi.mock('../../api', () => ({ systemApi: api }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MentionSidebar } from '../../components/ia/BadgesIa'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const note = (n: number) => ({ version: `1.${n}.0`, date: '2026-12-26', titre: `Titre ${n}`, contenu: `- **Changement** ${n}` })
const boutons = () => Array.from(document.body.querySelectorAll('button'))

async function cliquer(b: HTMLElement) {
  await act(async () => { b.click() })
  await attendre()
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
  vi.clearAllMocks()
})

describe('Nouveautés', () => {
  it('sans version connue : simple mention, rien à cliquer', async () => {
    await act(async () => { racine.render(<MentionSidebar version="" destination="local" />) })
    expect(hote.querySelector('button')).toBeNull()
    expect(hote.textContent).toContain('100% local')
  })

  it('le numéro de version ouvre les notes, la version installée est signalée, « précédentes » charge la suite', async () => {
    api.nouveautes
      .mockResolvedValueOnce({ total: 12, versions: Array.from({ length: 10 }, (_, i) => note(12 - i)) })
      .mockResolvedValueOnce({ total: 12, versions: [note(2), note(1)] })
    await act(async () => { racine.render(<MentionSidebar version="1.11.0" destination="local" />) })
    const mention = hote.querySelector('button')!
    expect(mention.textContent).toBe('v1.11.0 — 100% local')
    expect(api.nouveautes).not.toHaveBeenCalled()

    await cliquer(mention)
    expect(api.nouveautes).toHaveBeenCalledWith(0, 10)
    const fenetre = document.body.querySelector('[role="dialog"]')!
    expect(fenetre.textContent).toContain('Nouveautés')
    expect(fenetre.querySelectorAll('section')).toHaveLength(10)
    expect(fenetre.querySelector('section[aria-label="Version 1.11.0"]')!.textContent).toContain('installée')
    expect(fenetre.querySelector('section[aria-label="Version 1.12.0"]')!.textContent).not.toContain('installée')
    expect(fenetre.querySelector('strong')!.textContent).toBe('Changement')   // Markdown rendu
    expect(fenetre.textContent).toContain('26/12/2026')

    await cliquer(boutons().find(b => (b.textContent ?? '').includes('versions précédentes'))!)
    expect(api.nouveautes).toHaveBeenLastCalledWith(10, 10)
    expect(document.body.querySelectorAll('[role="dialog"] section')).toHaveLength(12)
    expect(boutons().some(b => (b.textContent ?? '').includes('versions précédentes'))).toBe(false)
  })

  it('serveur sans CHANGELOG : un message, pas une fenêtre vide', async () => {
    api.nouveautes.mockResolvedValueOnce({ total: 0, versions: [] })
    await act(async () => { racine.render(<MentionSidebar version="1.0.0" destination="local" />) })
    await cliquer(hote.querySelector('button')!)
    expect(document.body.querySelector('[role="dialog"]')!.textContent).toContain('Aucune note de version')
  })
})
