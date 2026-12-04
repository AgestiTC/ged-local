/**
 * Tests — Paramètres › Sources : un bloc par partage (plan partages NAS, étape 6, 04/12/2026).
 * Rendu réel, API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const sources = vi.hoisted(() => ({ partages: vi.fn(), reglerPartage: vi.fn(), syncPartage: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ sourcesApi: sources, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
const confirmer = vi.hoisted(() => vi.fn((_m: string, _b?: string) => Promise.resolve(true)))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: confirmer }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import PartagesSource, { bilanPartage, resumePartages } from '../../components/ged/PartagesSource'
import type { PartageSource, Source, TableauPartages } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const partage = (champs: Partial<PartageSource>): PartageSource => ({
  partage: 'homes', suivi: true, suivi_par: null, sur_nas: true, fiches: 1200, volume: 5 * 1024 ** 3,
  absentes: 0, erreurs: 0, intervalle_minutes: null, profil: 'complet', etat: 'ok', erreur: null,
  erreur_depuis: null, dernier_sync: null, recap: null, en_cours: 0, ...champs,
})
const TABLEAU: TableauPartages = {
  nas_joignable: true, erreur_nas: null, intervalle_source: 60,
  partages: [
    partage({ recap: { nouveaux: 3, modifies: 0, deplaces: 1, absents: 0, revenus: 0, echecs: 2,
                       nb_dossiers_illisibles: 0, date: null, perimetres: 4 } }),
    partage({ partage: 'Scans_Epson', etat: 'injoignable', erreur: "Le partage n'existe plus", sur_nas: false, fiches: 4 }),
    partage({ partage: 'Formation', suivi: false, suivi_par: 'svc-ged', fiches: 0 }),
    partage({ partage: 'docker', suivi: false, fiches: 0 }),
  ],
}
const SRC = { id: 's1', libelle: 'NAS-MATO', type: 'smb' } as Source

describe('logique', () => {
  it('le bilan dit les échecs d\'abord', () => {
    expect(bilanPartage(TABLEAU.partages[0])).toBe('⚠ 2 en échec · +3 · 1 déplacé(s)')
    expect(bilanPartage(partage({}))).toBeNull()
  })
  it('le résumé replié nomme les partages en panne', () => {
    expect(resumePartages(TABLEAU)).toEqual({ texte: '2 partage(s) suivi(s) sur 4 · 1 en panne : Scans_Epson', panne: true })
    expect(resumePartages({ ...TABLEAU, partages: [TABLEAU.partages[0]] }).panne).toBe(false)
  })
})

let conteneur: HTMLDivElement
let racine: Root

beforeEach(() => {
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
  for (const f of [...Object.values(sources), toast.success, toast.error, confirmer]) f.mockReset()
  confirmer.mockResolvedValue(true)
  sources.partages.mockResolvedValue(TABLEAU)
  sources.reglerPartage.mockResolvedValue({})
  sources.syncPartage.mockResolvedValue({ job_ids: ['j'], nb: 3, message: 'Synchronisation de « homes » lancée' })
})

afterEach(() => {
  act(() => racine.unmount())
  conteneur.remove()
})

async function rendreOuvert() {
  await act(async () => { racine.render(<PartagesSource source={SRC} />) })
  await act(async () => { conteneur.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click() })
}
const parLabel = <T extends Element>(l: string) => conteneur.querySelector<T>(`[aria-label="${l}"]`)

describe('bloc des partages', () => {
  it('replié, il annonce la panne ; ouvert, une ligne par partage', async () => {
    await act(async () => { racine.render(<PartagesSource source={SRC} />) })
    expect(conteneur.textContent).toContain('1 en panne : Scans_Epson')
    expect(conteneur.querySelectorAll('tbody tr')).toHaveLength(0)
    await act(async () => { conteneur.querySelector<HTMLButtonElement>('button[aria-expanded]')!.click() })
    expect(conteneur.querySelectorAll('tbody tr')).toHaveLength(4)
    expect(conteneur.textContent).toContain('par svc-ged')
    expect(parLabel('Suivre Formation')).toBeNull()                 // suivi par une autre source : pas de case
    expect(conteneur.textContent).toContain('5 Go')
  })

  it('ne plus suivre demande confirmation et rappelle que les fiches restent', async () => {
    await rendreOuvert()
    confirmer.mockResolvedValueOnce(false)
    await act(async () => { parLabel<HTMLInputElement>('Suivre homes')!.click() })
    expect(confirmer.mock.calls[0][0]).toContain('restent dans l\'index')
    expect(sources.reglerPartage).not.toHaveBeenCalled()
    await act(async () => { parLabel<HTMLInputElement>('Suivre homes')!.click() })
    expect(sources.reglerPartage).toHaveBeenCalledWith('s1', 'homes', { suivi: false })
  })

  it('suivre un partage ne demande rien ; synchroniser lance le partage seul', async () => {
    await rendreOuvert()
    await act(async () => { parLabel<HTMLInputElement>('Suivre docker')!.click() })
    expect(confirmer).not.toHaveBeenCalled()
    expect(sources.reglerPartage).toHaveBeenCalledWith('s1', 'docker', { suivi: true })
    await act(async () => { parLabel<HTMLButtonElement>('Synchroniser homes')!.click() })
    expect(sources.syncPartage).toHaveBeenCalledWith('s1', 'homes')
    expect(toast.success).toHaveBeenCalledWith('Synchronisation de « homes » lancée')
  })

  it('le profil de traitement se règle sans confirmation et ne vaut que pour ce qui arrive', async () => {
    await rendreOuvert()
    const choix = parLabel<HTMLSelectElement>('Traitement de homes')!
    expect(choix.value).toBe('complet')
    expect(parLabel('Traitement de docker')).toBeNull()
    await act(async () => {
      choix.value = 'sans_ia'
      choix.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(confirmer).not.toHaveBeenCalled()
    expect(sources.reglerPartage).toHaveBeenCalledWith('s1', 'homes', { profil: 'sans_ia' })
    expect(toast.success.mock.calls[0][0]).toContain("rien de déjà indexé n'est retraité")
  })
})
