/**
 * Rangement — aperçu du futur nom des épisodes (24/11/2026) : la liste « nom actuel → nom prévu » sous une
 * proposition, et ce qu'elle dit selon que les titres de Plex sont déjà là ou non. Données fictives.
 */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.unmock('react')

import NomsPrevus, { resumeNomsPrevus } from '../../components/rangement/NomsPrevus'

let conteneur: HTMLDivElement
let racine: Root

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
})

afterEach(() => {
  act(() => racine.unmount())
  conteneur.remove()
})

describe('aperçu du futur nom', () => {
  it('dit si les titres de Plex sont déjà là', () => {
    expect(resumeNomsPrevus({ par: 'plex', noms: [['a.mkv', 'A - S01E01 - Titre.mkv']] }))
      .toEqual({ titre: 'Nom après « Titres des épisodes » : 1 fichier', note: 'Avec les titres de Plex.' })
    expect(resumeNomsPrevus({ par: 'regle', noms: [['a.mkv', 'A - S01E01.mkv'], ['b.mkv', 'A - S01E02.mkv']] }).note)
      .toContain('« Titres des épisodes (Plex) » les ajoute')
  })

  it('liste chaque fichier, du nom actuel au nom prévu', async () => {
    await act(async () => {
      racine.render(<NomsPrevus prevus={{ par: 'plex', noms: [
        ['NCIS.2003.S09E18.MULTi.1080p.mkv', 'NCIS - S09E18 - Le Fantôme.mkv'],
        ['NCIS.S09E19.mkv', 'NCIS - S09E19.mkv'],
      ] }} />)
    })
    const lignes = [...conteneur.querySelectorAll('li')].map(l => l.textContent)
    expect(lignes).toEqual([
      'NCIS.2003.S09E18.MULTi.1080p.mkv → NCIS - S09E18 - Le Fantôme.mkv',
      'NCIS.S09E19.mkv → NCIS - S09E19.mkv',
    ])
    expect(conteneur.textContent).toContain('2 fichiers')
  })
})
