/** Rangement › Plan — encart « Musique » (06/12/2026). Logique pure + rendu réel, API simulée, données fictives. */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { LigneMusique } from '../../api/inventaire'

vi.unmock('react')
const api = { lister: vi.fn(), chercher: vi.fn(), accepter: vi.fn(), ignorer: vi.fn(), reprendre: vi.fn(), corriger: vi.fn() }
const confirmer = vi.fn()
vi.mock('../../api/inventaire', () => ({ musiqueApi: new Proxy({}, { get: (_, k: string) => (...a: unknown[]) => api[k as keyof typeof api](...a) }) }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn() }) }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: (...a: unknown[]) => confirmer(...a) }))

import MusiqueAlbums, { bandeauMusique, parArtiste } from '../../components/rangement/MusiqueAlbums'

const ligne = (c: Partial<LigneMusique> = {}): LigneMusique => ({
  id: 1, emplacement_id: 4, type: 'album', chemin: 'Musiques/Rock/x', fichiers: null, artiste: 'Air', album: 'Moon Safari', annee: 1998,
  compilation: false, destination: 'Musiques/Air/Moon Safari (1998)', source: 'etiquettes', confiance: 1, raison: null, nb_pistes: 10,
  taille: 1000, corrige: false, statut: 'proposee', ...c,
})
const LIGNES = [ligne(), ligne({ id: 2, album: 'Talkie Walkie' }), ligne({ id: 3, artiste: '', album: 'Hits', compilation: true }),
  ligne({ id: 4, type: 'copie', chemin: 'ten56', artiste: '', album: '' }), ligne({ id: 5, statut: 'ignoree' })]

describe('logique', () => {
  it('par artiste, compilations à la fin, filtre', () => {
    const l = [ligne({ id: 9, compilation: true }), ligne({ id: 8, artiste: 'Zazie' }), ligne()]
    expect(parArtiste(l).map(g => g.artiste)).toEqual(['Air', 'Zazie', 'Compilations'])
    expect(parArtiste(l, 'zaz').map(g => g.artiste)).toEqual(['Zazie'])
  })
  it('bandeau', () => {
    expect(bandeauMusique({})).toBeNull()
    expect(bandeauMusique({ plan_musique: { statut: 'running', resultat: {} } })).toContain('en cours')
    expect(bandeauMusique({ plan_musique_ia: { statut: 'pending', resultat: {} } })).toContain('cette nuit')
    expect(bandeauMusique({ plan_musique: { statut: 'completed', resultat: { message: 'lance un scan' } } })).toContain('lance un scan')
  })
})

let el: HTMLDivElement
let racine: Root
const apres = vi.fn()
const monter = async () => { await act(async () => { racine.render(<MusiqueAlbums emplacementId={4} apresChangement={apres} />) }) }
const cliquer = async (nom: string) => {
  const b = [...el.querySelectorAll('button')].find(x => (x.getAttribute('aria-label') ?? x.textContent ?? '').trim().startsWith(nom))
  if (!b) throw new Error(`bouton absent : ${nom}`)
  await act(async () => { b.click() })
}

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  el = document.createElement('div'); document.body.appendChild(el); racine = createRoot(el)
  for (const f of [...Object.values(api), confirmer, apres]) f.mockReset()
  api.lister.mockResolvedValue({ concerne: true, musique: true, lignes: LIGNES, derniers: {} })
  api.accepter.mockResolvedValue({ acceptees: 2, elements: 2, deja_decides: 0, introuvables: 0 })
  confirmer.mockResolvedValue(true)
})
afterEach(() => { act(() => racine.unmount()); el.remove() })

describe('encart', () => {
  it('absent quand l’emplacement n’a pas de musique', async () => {
    api.lister.mockResolvedValue({ concerne: false, musique: false, lignes: [], derniers: {} })
    await monter()
    expect(el.textContent).toBe('')
  })
  it('accepter un artiste : confirmation, puis ses seuls albums', async () => {
    await monter()
    expect(el.textContent).toContain('3 albums, 2 artistes, 30 pistes')
    await cliquer('Accepter Air')
    expect(confirmer).toHaveBeenCalledOnce()
    expect(api.accepter).toHaveBeenCalledWith(4, [1, 2])
    expect(apres).toHaveBeenCalled()
  })
  it('refuser la confirmation ne fait rien', async () => {
    confirmer.mockResolvedValue(false)
    await monter(); await cliquer('Tout accepter')
    expect(api.accepter).not.toHaveBeenCalled()
  })
  it('« Tout accepter » ne prend jamais les copies, et « Tout mettre de côté » jamais les albums', async () => {
    await monter()
    await cliquer('Tout accepter'); expect(api.accepter).toHaveBeenLastCalledWith(4, [1, 2, 3])
    await cliquer('Tout mettre de côté'); expect(api.accepter).toHaveBeenLastCalledWith(4, [4])
  })
  it('déplier montre la destination, corriger envoie la saisie, reprendre une ignorée', async () => {
    api.corriger.mockResolvedValue(LIGNES[0]); api.reprendre.mockResolvedValue({ reprises: 1, deja_rangees: 0 })
    await monter(); await cliquer('Air')
    expect(el.textContent).toContain('→ Musiques/Air/Moon Safari (1998)')
    await cliquer('Corriger'); await cliquer('Enregistrer')
    expect(api.corriger).toHaveBeenCalledWith(4, 1, { artiste: 'Air', album: 'Moon Safari', annee: 1998, compilation: false })
    await cliquer('Voir les'); await cliquer('Reprendre')
    expect(api.reprendre).toHaveBeenCalledWith(4, [5])
  })
})
