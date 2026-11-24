/**
 * Rangement › Carte — « Renommer ces fichiers » (24/11/2026) : le bouton n'apparaît que s'il y a des fichiers
 * mal nommés, et mène au Plan de classement limité au dossier affiché. Rendu réel, API simulée, données fictives.
 */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.unmock('react')

const nommage = vi.fn()
vi.mock('../../api/inventaire', () => ({ inventaireApi: { nommage: (...a: unknown[]) => nommage(...a) } }))

import NomsFichiers from '../../components/rangement/NomsFichiers'

const bilan = (mal_nommes: number) => ({
  analyses: 10, mal_nommes, octets_mal_nommes: mal_nommes * 1000,
  categories: [{ code: 'episodes', libelle: 'Épisodes de séries', actif: true, fichiers: 10, mal_nommes }],
  raisons: [],
})

let conteneur: HTMLDivElement
let racine: Root

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
  nommage.mockReset()
})

afterEach(() => {
  act(() => racine.unmount())
  conteneur.remove()
})

async function rendre() {
  await act(async () => {
    racine.render(<MemoryRouter><NomsFichiers emplacementId={3} chemin="Series/NCIS" relecture={0} /></MemoryRouter>)
  })
}

describe('Renommer ces fichiers', () => {
  it('mène au Plan de classement limité au dossier affiché', async () => {
    nommage.mockResolvedValue(bilan(4))
    await rendre()
    const lien = [...conteneur.querySelectorAll('a')].find(a => a.textContent?.includes('Renommer ces fichiers'))
    expect(lien?.getAttribute('href')).toBe('/rangement?onglet=plan&emplacement=3&sous=Series%2FNCIS')
  })
  it("n'apparaît pas quand tout est bien nommé", async () => {
    nommage.mockResolvedValue(bilan(0))
    await rendre()
    expect(conteneur.textContent).toContain('0 mal nommé')
    expect(conteneur.textContent).not.toContain('Renommer ces fichiers')
  })
})
