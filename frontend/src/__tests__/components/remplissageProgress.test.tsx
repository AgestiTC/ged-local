/**
 * Tests — « Remplir un modèle » suivi dans le panneau Résultat (25/11/2026) : attente, avancement,
 * lien de téléchargement qui reste affiché, échec. Rendu réel (createRoot + act), API simulée,
 * données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
const suivreJob = vi.fn()
vi.mock('../../api', () => ({
  suivreJob: (...a: unknown[]) => suivreJob(...a),
  generateApi: { fillTemplateDownloadUrl: (id: string) => `/api/generate/fill-template/download/${id}` },
}))
vi.mock('../../components/common/FileIA', () => ({ default: () => <div>file-ia-fictive</div> }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import RemplissageProgress from '../../components/reports/RemplissageProgress'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const termines: string[] = []
const echecs: string[] = []

const job = (statut: string, extra: Record<string, unknown> = {}) => ({
  id: 'j1', type: 'fill_template', statut, progress: 0, progress_message: null, document_id: null,
  parametres: null, resultat: null, erreur: null, created_at: null, started_at: null, completed_at: null,
  ...extra,
})

async function rendre() {
  await act(async () => {
    racine.render(<RemplissageProgress jobId="j1"
      onTermine={j => termines.push(j.id)} onEchec={m => echecs.push(m)} />)
  })
}

beforeEach(() => {
  suivreJob.mockReset()
  termines.length = 0; echecs.length = 0
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
})

describe('Remplir un modèle — panneau Résultat', () => {
  it("montre l'attente avec la raison (FileIA), puis l'avancement", async () => {
    let progres: (j: unknown) => void = () => {}
    suivreJob.mockImplementation((_id: string, cb: (j: unknown) => void) => {
      progres = cb
      return new Promise(() => {})   // jamais fini pendant ce test
    })
    await rendre()
    expect(hote.textContent).toContain("En attente de l'IA")
    expect(hote.textContent).toContain('file-ia-fictive')

    await act(async () => { progres(job('running', { progress: 25, progress_message: 'Remplissage du modèle (IA)…' })) })
    expect(hote.textContent).toContain('Remplissage du modèle (IA)…')
    expect(hote.querySelector('[role="progressbar"]')?.getAttribute('aria-valuenow')).toBe('25')
    expect(termines).toEqual([])
  })

  it('une fois fini, garde un lien de téléchargement du .docx et prévient une seule fois', async () => {
    suivreJob.mockResolvedValue(job('completed', { resultat: { filename: 'fictif-rempli.docx' } }))
    await rendre()
    const lien = hote.querySelector('a') as HTMLAnchorElement
    expect(lien.getAttribute('href')).toBe('/api/generate/fill-template/download/j1')
    expect(lien.textContent).toContain('Télécharger le .docx')
    expect(hote.textContent).toContain('fictif-rempli.docx')
    expect(termines).toEqual(['j1'])
    expect(echecs).toEqual([])
  })

  it("dit pourquoi en cas d'échec, sans lien", async () => {
    suivreJob.mockResolvedValue(job('failed', { erreur: 'modèle fictif introuvable' }))
    await rendre()
    expect(hote.textContent).toContain('Remplissage échoué : modèle fictif introuvable')
    expect(hote.querySelector('a')).toBeNull()
    expect(echecs).toEqual(['Remplissage échoué : modèle fictif introuvable'])
  })

  it('serveur injoignable : le dit, sans prétendre que la tâche a échoué', async () => {
    suivreJob.mockRejectedValue(new Error('réseau'))
    await rendre()
    expect(hote.textContent).toContain('le remplissage continue peut-être')
    expect(echecs).toEqual(['Suivi du remplissage impossible (serveur ?)'])
  })
})
