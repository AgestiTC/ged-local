/**
 * Tests — ExplorerSource (Paramètres › Sources › Explorer) : cases de partages entiers, persistance des
 * cases entre niveaux, indexation du partage ou du dossier, cases vidées après l'action.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ browse: vi.fn(), shares: vi.fn(), index: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() }))
vi.mock('../../api', () => ({ sourcesApi: api, extractApiError: (e: unknown, d: string) => (e as Error)?.message || d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import ExplorerSource from '../../components/ged/ExplorerSource'
import type { Source } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const smb = { id: 's1', libelle: 'NAS', type: 'smb', hote: 'nas', secret_defini: true, actif: true } as Source
let hote: HTMLDivElement
let racine: Root
const flush = () => act(async () => { await Promise.resolve() })
const case_ = (l: string) => hote.querySelector<HTMLInputElement>(`input[aria-label="${l}"]`)
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === t)
const clic = async (el: HTMLElement | null | undefined) => { await act(async () => { el!.click() }); await flush() }

beforeEach(() => {
  for (const f of [...Object.values(api), ...Object.values(toast)]) f.mockReset()
  api.shares.mockResolvedValue(['homes'])
  api.browse.mockResolvedValue([{ nom: 'Tom', dossier: true, taille: 0 }, { nom: 'a.txt', dossier: false, taille: 1 }])
  api.index.mockResolvedValue({})
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const monter = async () => {
  await act(async () => { racine.render(<ExplorerSource source={smb} onClose={() => undefined} onModifier={() => undefined} />) })
  await flush()
}

describe('ExplorerSource', () => {
  it('un partage coché entier est indexé à la racine', async () => {
    await monter()
    await clic(case_('Cocher homes'))
    await clic(bouton('Indexer 1 partage(s) entier(s)'))
    expect(api.index).toHaveBeenCalledWith('s1', '/', 'homes')
    expect(case_('Cocher homes')!.checked).toBe(false)
  })

  it('les cases d’un niveau survivent à la descente puis au retour', async () => {
    await monter()
    await clic(case_('Cocher homes'))
    await clic(bouton('homes'))
    expect(case_('Cocher a.txt')).toBeNull()   // un fichier n’est pas cochable
    expect(case_('Cocher Tom')!.checked).toBe(false)
    await clic(bouton('Partages'))
    expect(case_('Cocher homes')!.checked).toBe(true)
  })

  it('indexer la sélection d’un dossier vide les cases', async () => {
    await monter()
    await clic(bouton('homes'))
    await clic(case_('Cocher Tom'))
    await clic(bouton('Indexer la sélection (1)'))
    expect(api.index).toHaveBeenCalledWith('s1', '/Tom', 'homes')
    expect(case_('Cocher Tom')!.checked).toBe(false)
    expect(bouton('Indexer ce dossier')).toBeDefined()
  })
})
