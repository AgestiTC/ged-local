/**
 * Tests — JobsIndicator : UN seul appel (`/jobs/summary`) par tick, plus list + list + stats.
 * Rendu réel, faux minuteurs, API simulée. Données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
vi.unmock('use-sync-external-store/shim/with-selector.js')

const { summary, list, stats } = vi.hoisted(() => ({ summary: vi.fn(), list: vi.fn(), stats: vi.fn() }))
vi.mock('../../api', () => ({ jobsApi: { summary, list, stats, cancel: vi.fn() } }))
vi.mock('../../components/common/Toast', () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() }),
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import { signalerNouveauJob } from '../../stores/jobsStore'
import JobsIndicator from '../../components/layout/JobsIndicator'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root

const job = (id: string, statut: string, progress = 0) => ({
  id, type: 'analyze', statut, progress, progress_message: null, document_id: null, parametres: null,
  resultat: null, erreur: null, created_at: '2026-12-05T12:00:00Z', started_at: null, completed_at: null,
})
const resume = (over = {}) => ({
  en_cours: 1, en_attente: 2, echecs_recents: 0,
  derniers: [job('a', 'running', 40)], actifs: [job('a', 'running', 40)], ...over,
})

beforeEach(() => {
  vi.useFakeTimers()
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => false })
  summary.mockReset(); list.mockReset(); stats.mockReset()
  summary.mockResolvedValue(resume())
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove(); vi.useRealTimers() })

describe('JobsIndicator', () => {
  it('émet une seule requête (summary) par tick et aucune autre', async () => {
    await act(async () => { racine.render(<JobsIndicator />) })
    expect(summary).toHaveBeenCalledTimes(1)
    await act(async () => { await vi.advanceTimersByTimeAsync(2500) })
    expect(summary).toHaveBeenCalledTimes(2)
    expect(list).not.toHaveBeenCalled()
    expect(stats).not.toHaveBeenCalled()
  })

  it('affiche les compteurs du résumé', async () => {
    await act(async () => { racine.render(<JobsIndicator />) })
    expect(hote.textContent).toContain('1 en cours')
    expect(hote.textContent).toContain('2 en file')
    expect(hote.textContent).toContain('40%')
  })

  it("ralentit quand rien ne tourne (rythme au repos)", async () => {
    summary.mockResolvedValue(resume({ en_cours: 0, en_attente: 0, derniers: [], actifs: [] }))
    await act(async () => { racine.render(<JobsIndicator />) })
    await act(async () => { await vi.advanceTimersByTimeAsync(2500) })
    expect(summary).toHaveBeenCalledTimes(1)
    await act(async () => { await vi.advanceTimersByTimeAsync(2500) })
    expect(summary).toHaveBeenCalledTimes(2)
  })

  it("une tâche créée depuis l'UI déclenche un relevé immédiat", async () => {
    summary.mockResolvedValue(resume({ en_cours: 0, en_attente: 0, derniers: [], actifs: [] }))
    await act(async () => { racine.render(<JobsIndicator />) })
    expect(summary).toHaveBeenCalledTimes(1)
    await act(async () => { signalerNouveauJob() })
    expect(summary).toHaveBeenCalledTimes(2)   // aucun temps ne s'est écoulé
  })

  it('bandeau rouge : seulement tant que des tâches sont encore en échec', async () => {
    summary.mockResolvedValue(resume({ echecs_recents: 1 }))
    await act(async () => { racine.render(<MemoryRouter><JobsIndicator /></MemoryRouter>) })
    await act(async () => { (hote.querySelector('button') as HTMLElement).click() })
    expect(hote.textContent).toContain('1 tâche toujours en échec')
    summary.mockResolvedValue(resume())
    await act(async () => { await vi.advanceTimersByTimeAsync(2500) })
    expect(hote.textContent).not.toContain('en échec')
  })

  it('le menu montre les 10 tâches récentes renvoyées par le serveur (pas 5)', async () => {
    const recents = Array.from({ length: 10 }, (_, i) => job(`r${i}`, 'completed', 100))
    summary.mockResolvedValue(resume({ en_cours: 0, en_attente: 0, derniers: recents, actifs: [] }))
    await act(async () => { racine.render(<JobsIndicator />) })
    await act(async () => { (hote.querySelector('button') as HTMLElement).click() })
    const lignes = Array.from(hote.querySelectorAll('span')).filter(s => s.textContent === 'OK')
    expect(lignes).toHaveLength(10)
  })
})
