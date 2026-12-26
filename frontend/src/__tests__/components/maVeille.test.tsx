/**
 * Tests — onglet « Ma veille » (plan-veille-thematique, étape 4, 26/12/2026) : liste, filtre, marquer lu,
 * tout marquer lu sur le filtre. Rendu réel, API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ maVeille: vi.fn(), maVeilleToutLu: vi.fn(), markItemLu: vi.fn(), promouvoirItem: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ dossiersApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import MaVeille from '../../components/dossiers/MaVeille'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const article = (id: string, veille: string, lu = false) => ({
  id, flux_id: 'f', source: 'Flux fictif', titre: `Article ${id}`, url: `https://exemple.test/${id}`, auteur: null,
  resume: null, date_pub: '2026-12-26T08:00:00Z', lu, promu: false, veille_slug: veille, veille_titre: `Veille ${veille}`,
})
const VEILLES = [
  { dossier_id: '1', slug: 'info', titre: 'Veille info', non_lus: 2 },
  { dossier_id: '2', slug: 'eau', titre: 'Veille eau', non_lus: 1 },
]

let hote: HTMLDivElement
let racine: Root
const onVeille = vi.fn()
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const bouton = (texte: string) => Array.from(hote.querySelectorAll('button'))
  .find(b => (b.textContent ?? '').includes(texte)) as HTMLButtonElement

async function monter(veille = '') {
  await act(async () => {
    racine.render(<MemoryRouter><MaVeille veille={veille} onVeille={onVeille} /></MemoryRouter>)
  })
  await attendre()
}

beforeEach(() => {
  api.maVeille.mockResolvedValue({ veilles: VEILLES, items: [article('a', 'info'), article('b', 'info'), article('c', 'eau')],
    nb: 3, non_lus: 3 })
  api.markItemLu.mockResolvedValue({ lu: true })
  api.maVeilleToutLu.mockResolvedValue({ marques: 1 })
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
  vi.clearAllMocks()
})

describe('Ma veille', () => {
  it('liste les articles de mes veilles, avec leur veille et leur compteur', async () => {
    await monter()
    expect(api.maVeille).toHaveBeenCalledWith({ veille: undefined, non_lus: true })
    expect(hote.querySelectorAll('li')).toHaveLength(3)
    expect(hote.textContent).toContain('Veille eau')
    expect(hote.textContent).toContain('3 à lire')
    const options = Array.from(hote.querySelectorAll('option')).map(o => o.textContent)
    expect(options).toEqual(['Toutes mes veilles', 'Veille info (2)', 'Veille eau (1)'])
  })

  it('le filtre passe la veille choisie à la page (adresse) ; filtrée, la liste est demandée pour elle', async () => {
    await monter()
    const select = hote.querySelector('select') as HTMLSelectElement
    await act(async () => {
      select.value = 'eau'
      select.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(onVeille).toHaveBeenCalledWith('eau')

    act(() => racine.unmount())
    racine = createRoot(hote)
    await monter('eau')
    expect(api.maVeille).toHaveBeenLastCalledWith({ veille: 'eau', non_lus: true })
  })

  it('marquer lu, puis tout marquer lu sur le filtre en cours', async () => {
    await monter('eau')
    await act(async () => { bouton('Marquer lu').click() })
    await attendre()
    expect(api.markItemLu).toHaveBeenCalledWith('a', true)

    await act(async () => { bouton('Tout marquer lu').click() })
    await attendre()
    expect(api.maVeilleToutLu).toHaveBeenCalledWith('eau')
  })

  it('aucune veille suivie : dit comment en suivre une', async () => {
    api.maVeille.mockResolvedValue({ veilles: [], items: [], nb: 0, non_lus: 0 })
    await monter()
    expect(hote.textContent).toContain('Suivre cette veille')
  })
})
