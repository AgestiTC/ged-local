/**
 * Tests — progression du comparatif PAR CRITÈRE (25/11/2026, demande du 01/10/2026) : avec une
 * grille, la barre restait à 0 % pendant tout le 1er candidat. Données fictives.
 */
import { describe, it, expect, vi } from 'vitest'

vi.mock('../../api', () => ({ compareApi: {}, suivreJob: vi.fn() }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn() }) }))
vi.mock('../../components/common/FileIA', () => ({ default: () => null }))

import { appliquerRunning, avancement } from '../../components/reports/CompareProgress'

const attente = (nom: string) => ({ nom, statut: 'pending' as const })

describe('Comparatif — avancement par critère', () => {
  it('sans grille : compte les candidats, comme avant', () => {
    expect(avancement([{ nom: 'A', statut: 'done' }, attente('B')])).toEqual({ faits: 1, total: 2 })
  })

  it('avec une grille : la barre bouge dès le 1er critère du 1er candidat', () => {
    let a = appliquerRunning(attente('A'), { statut: 'running', groupe: 'A', message: 'A — Délais', pas: 0, pas_total: 4 })
    expect(avancement([a, attente('B')])).toEqual({ faits: 0, total: 8 })
    a = appliquerRunning(a, { statut: 'running', groupe: 'A', critere_fait: 'Délais', note: 3, note_max: 5, ok: true, pas: 1, pas_total: 4 })
    expect(avancement([a, attente('B')])).toEqual({ faits: 1, total: 8 })
    // candidat fini = tous ses critères, même en échec
    expect(avancement([{ ...a, statut: 'error' }, attente('B')])).toEqual({ faits: 4, total: 8 })
  })

  it("garde l'étape en cours et coche chaque critère avec sa note", () => {
    let a = appliquerRunning(attente('A'), { statut: 'running', groupe: 'A', message: 'A — Prix', pas: 1, pas_total: 2 })
    expect(a.etape).toBe('A — Prix')
    a = appliquerRunning(a, { statut: 'running', groupe: 'A', critere_fait: 'Prix', note: 4, note_max: 5, ok: true, pas: 2, pas_total: 2 })
    expect(a.faits).toEqual([{ critere: 'Prix', note: 4, sur: 5, ok: true }])
    expect(a.etape).toBe('A — Prix')     // un critère fait sans message ne vide pas l'étape
  })

  it('un critère repêché au nouvel essai remplace son échec, sans doublon', () => {
    let a = appliquerRunning(attente('A'), { statut: 'running', groupe: 'A', critere_fait: 'Délais', note: null, ok: false, pas: 1, pas_total: 2 })
    a = appliquerRunning(a, { statut: 'running', groupe: 'A', critere_fait: 'Prix', note: 2, note_max: 5, ok: true, pas: 2, pas_total: 2 })
    a = appliquerRunning(a, { statut: 'running', groupe: 'A', message: 'A — Délais (nouvel essai)' })
    expect(a.pas).toBe(2)                 // un message sans « pas » ne fait pas reculer la barre
    a = appliquerRunning(a, { statut: 'running', groupe: 'A', critere_fait: 'Délais', note: 3, note_max: 5, ok: true, pas: 2, pas_total: 2 })
    expect(a.faits?.map(f => [f.critere, f.ok])).toEqual([['Prix', true], ['Délais', true]])
  })
})
