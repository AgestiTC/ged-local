/**
 * Rangement › Plan de classement — encart « Sagas » (plan sagas, étape 3, 28/11/2026). Logique pure + rendu
 * réel, API simulée, données fictives.
 */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { SagaFilms } from '../../api/inventaire'

vi.unmock('react')

const lister = vi.fn()
const renommer = vi.fn()
const accepter = vi.fn()
const ignorer = vi.fn()
const succes = vi.fn()
vi.mock('../../api/inventaire', () => ({
  sagasApi: {
    lister: (...a: unknown[]) => lister(...a), renommer: (...a: unknown[]) => renommer(...a),
    accepter: (...a: unknown[]) => accepter(...a), ignorer: (...a: unknown[]) => ignorer(...a),
    chercher: vi.fn(), reprendre: vi.fn(),
  },
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: succes, error: vi.fn() }) }))

import SagasFilms, { bandeauSagas, libelleSource } from '../../components/rangement/SagasFilms'

const saga = (champs: Partial<SagaFilms> = {}): SagaFilms => ({
  id: 3, emplacement_id: 1, rubrique: 'Films', nom: 'Dune', dossier: 'Films/Dune', collection: 'Dune Collection',
  source: 'plex', confiance: null, raison: null, statut: 'proposee', nb_films: 3, nb_ranges: 1,
  membres: [
    { chemin: 'Films/Dune (1984)', titre: 'Dune', annee: 1984, range: false },
    { chemin: 'Films/Dune (2021)', titre: 'Dune', annee: 2021, range: false },
    { chemin: 'Films/Dune/Dune Part Two (2024)', titre: 'Dune 2', annee: 2024, range: true },
  ], ...champs,
})

describe('logique', () => {
  it('libellé de la source', () => {
    expect(libelleSource({ source: 'plex', confiance: null })).toBe('Plex')
    expect(libelleSource({ source: 'ia', confiance: 0.78 })).toBe('IA · 78 %')
  })
  it('bandeau : Plex absent, IA en attente de la nuit', () => {
    expect(bandeauSagas(true, {})).toBeNull()
    expect(bandeauSagas(false, {})).toContain("Plex n'est pas configuré")
    expect(bandeauSagas(true, { plan_sagas_ia: { statut: 'pending', message: null, cree_le: null } })).toContain('cette nuit')
    expect(bandeauSagas(true, { plan_sagas: { statut: 'completed', message: 'jeton Plex refusé (401)', cree_le: null } }))
      .toContain('401')
  })
})

let conteneur: HTMLDivElement
let racine: Root

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
  for (const f of [lister, renommer, accepter, ignorer, succes]) f.mockReset()
  lister.mockResolvedValue({ sagas: [saga(), saga({ id: 4, nom: 'Bond', dossier: 'Films/Bond', statut: 'ignoree' })],
    derniers: {}, plex_configure: true })
})

afterEach(() => {
  act(() => racine.unmount())
  conteneur.remove()
})

async function rendre(apres = vi.fn()) {
  await act(async () => { racine.render(<SagasFilms emplacementId={1} apresChangement={apres} />) })
  return apres
}

describe('encart « Sagas »', () => {
  it('liste les sagas proposées, cache les ignorées', async () => {
    await rendre()
    expect(conteneur.textContent).toContain('3 films (dont 1 déjà rangé)')
    expect(conteneur.textContent).toContain('Plex')
    expect(conteneur.textContent).toContain('Voir les 1 saga(s) ignorée(s)')
    expect(conteneur.textContent).not.toContain('Films/Bond')
  })

  it('renomme puis crée le dossier, et prévient que les films sont dans « Ranger dans »', async () => {
    accepter.mockResolvedValue({ saga: saga({ statut: 'acceptee' }), dossier: 'Films/Dune - Arrakis', proposees: 2,
      deja_decidees: 0, introuvables: 0, deja_rangees: 1 })
    renommer.mockResolvedValue(saga({ nom: 'Dune - Arrakis' }))
    const apres = await rendre()
    const champ = conteneur.querySelector('input[aria-label^="Nom du dossier"]') as HTMLInputElement
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
      setter.call(champ, 'Dune - Arrakis')
      champ.dispatchEvent(new Event('input', { bubbles: true }))
    })
    const bouton = [...conteneur.querySelectorAll('button')].find(b => b.textContent?.includes('Créer le dossier'))!
    await act(async () => { bouton.click() })
    expect(renommer).toHaveBeenCalledWith(3, 'Dune - Arrakis')
    expect(accepter).toHaveBeenCalledWith(3)
    expect(apres).toHaveBeenCalled()
    expect(succes.mock.calls[0][0]).toContain('Ranger dans')
  })

  it('ignorer une saga', async () => {
    ignorer.mockResolvedValue(saga({ statut: 'ignoree' }))
    await rendre()
    const bouton = [...conteneur.querySelectorAll('button')].find(b => b.textContent?.includes('Ignorer'))!
    await act(async () => { bouton.click() })
    expect(ignorer).toHaveBeenCalledWith(3)
  })
})
