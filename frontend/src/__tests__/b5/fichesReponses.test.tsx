/**
 * Réponses validées proposées pour une question proche (plan RAG, B5) : l'en-tête du chat se lit,
 * la fiche s'affiche « Déjà répondu le … d'après … », et vient EN TÊTE du mode Question. Fictif.
 */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.unmock('react')

import { lireEntetesGed, type QAReponse } from '../../api'
import FicheValidee from '../../components/ia/FicheValidee'
import AnswerCard from '../../components/ged/AnswerCard'

const entetes = (h: Record<string, string>) => ({ get: (k: string) => h[k] ?? null })

describe('en-tête X-Rag-Fiche', () => {
  it('se lit, même sans source GED', () => {
    const f = { question_id: 'q1', date: '2026-11-12T10:00:00+00:00', corrigee: true, sources: ['licence-fictive.pdf'] }
    const meta = lireEntetesGed(entetes({ 'X-Ged-Utilise': '0', 'X-Rag-Fiche': encodeURIComponent(JSON.stringify(f)) }))
    expect(meta.fiche).toEqual(f)
    expect(meta.gedUtilise).toBe(false)
  })

  it('corrompu : ignoré sans casser le reste', () => {
    const meta = lireEntetesGed(entetes({ 'X-Rag-Question': 'j1', 'X-Rag-Fiche': '%E0%A4%A' }))
    expect(meta.fiche).toBeUndefined()
    expect(meta.journalId).toBe('j1')
  })
})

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

describe('FicheValidee', () => {
  it('annonce la date, la correction et les sources', async () => {
    await act(async () => {
      racine.render(<FicheValidee fiche={{ date: '2026-11-12T10:00:00+00:00', corrigee: true, sources: ['a.pdf', 'b.pdf'] }} />)
    })
    expect(conteneur.textContent).toContain('Déjà répondu le 12/11/2026')
    expect(conteneur.textContent).toContain('(réponse corrigée)')
    expect(conteneur.textContent).toContain("d'après a.pdf, b.pdf")
  })
})

describe('AnswerCard (mode Question)', () => {
  it('la réponse validée vient en tête, avant la réponse du moment', async () => {
    const answer = {
      question: 'Numéro de licence de Léa ?', intent: { intent: 'autre', personnes: [], organisations: [], type_piece: [] },
      reponse: '', confiance: 'Faible', documents: [], approchant: true, journal_id: null,
      fiche: { question_id: 'q1', question: 'Numéro de licence de Léa ?', reponse: 'Le numéro fictif est 0042.',
        corrigee: false, date: '2026-11-12T10:00:00+00:00', sources: [{ id: 'd1', nom: 'licence-fictive.pdf' }], proximite: 0.97 },
    } as QAReponse
    await act(async () => { racine.render(<AnswerCard answer={answer} loading={false} query="licence" />) })
    const texte = conteneur.textContent ?? ''
    expect(texte).toContain('Le numéro fictif est 0042.')
    expect(texte.indexOf('Déjà répondu')).toBeLessThan(texte.indexOf('Aucun document trouvé'))
  })
})
