/** Tests — Doublons › Copies sur disque « Par dossier ». Rendu réel, API simulée, données fictives. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
const api = vi.hoisted(() => ({ copiesParDossier: vi.fn() }))
vi.mock('../../api', () => ({ duplicatesApi: api, extractApiError: (_e: unknown, m: string) => m }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import CopiesParDossier from '../../components/doublons/CopiesParDossier'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const ligne = (p: object) => ({ emplacement_id: 3, chemin: '', nom: 'x', est_dossier: true, octets: 1024, fichiers: 1, ...p })
const niveau = (...lignes: object[]) => ({ lignes, reste: 0, octets: 1024, fichiers: lignes.length })
let hote: HTMLDivElement
let racine: Root
const ouvrir = (texte: string) => act(async () => {
  Array.from(hote.querySelectorAll('button')).find(b => b.textContent === texte)!.click()
})

beforeEach(() => {
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  vi.clearAllMocks()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('Copies par dossier', () => {
  it("descend de l'emplacement au fichier et dit où sont les autres copies", async () => {
    api.copiesParDossier.mockImplementation((e?: number, c?: string) => Promise.resolve(
      e === undefined ? niveau(ligne({ nom: 'Médiathèque' }))
        : c === '' ? niveau(ligne({ nom: 'Films : 2020', chemin: 'Films : 2020' }))
          : niveau(ligne({ nom: 'a.mkv', chemin: `${c}/a.mkv`, est_dossier: false, nb_autres: 5,
            autres: [{ emplacement: 'NAS 2', chemin: 'Sauvegarde/a.mkv' }] }))))
    await act(async () => { racine.render(<CopiesParDossier />) })
    await ouvrir('Médiathèque')
    await ouvrir('Films : 2020')
    expect(api.copiesParDossier.mock.calls).toEqual([[], [3, ''], [3, 'Films : 2020']])
    expect(hote.textContent).toContain('aussi dans NAS 2 › Sauvegarde/a.mkv')
    expect(hote.textContent).toContain('et 4 autre(s) exemplaire(s)')
    await ouvrir('Tous les emplacements')
    expect(hote.textContent).toContain('Médiathèque')
  })

  it("dit l'échec au lieu d'afficher « aucune copie »", async () => {
    api.copiesParDossier.mockRejectedValue(new Error('503'))
    await act(async () => { racine.render(<CopiesParDossier />) })
    expect(toast.error).toHaveBeenCalledWith('Lecture des copies impossible')
    expect(hote.textContent).toContain('Lecture impossible.')
    expect(hote.textContent).not.toContain('Aucune copie ici.')
  })
})
