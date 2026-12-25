/**
 * Tests — AssistantInput, entrée « depuis une liste » : bascule, bouton grisé tant qu'aucune pièce,
 * appel de l'API liste (sans IA, sans garde d'envoi) et propositions posées dans le store.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const liste = vi.fn()
const pieces = vi.fn()
const refusEnvoiIa = vi.fn(async () => null)
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() }
vi.mock('../../api', () => ({
  assistantApi: { liste: (...a: unknown[]) => liste(...(a as [])), pieces: (...a: unknown[]) => pieces(...(a as [])) },
}))
vi.mock('../../utils/gardeEnvoiIa', () => ({ refusEnvoiIa: () => refusEnvoiIa(), RefusEnvoiIa: class extends Error {} }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

vi.unmock('react')
// Le store doit RE-RENDRE le composant quand il change : on lève aussi la simulation du shim de zustand
vi.unmock('use-sync-external-store/shim/with-selector.js')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import AssistantInput from '../../components/reports/AssistantInput'
import { useReportAssistantStore } from '../../stores/reportAssistantStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  vi.clearAllMocks()
  useReportAssistantStore.setState({ mode: 'besoin', besoin: '', liste: '', pieces: null, legende: '', loading: false })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = async () => { await act(async () => { racine.render(<AssistantInput />) }) }
const onglet = (t: string) => Array.from(hote.querySelectorAll<HTMLButtonElement>('[role="tab"]')).find(b => b.textContent?.includes(t))!
const action = () => Array.from(hote.querySelectorAll('button')).find(b => b.getAttribute('role') !== 'tab')!
const saisir = async (el: HTMLTextAreaElement, v: string) => {
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!.call(el, v)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

describe('entrée depuis une liste', () => {
  it('démarre sur l\'idée ; la bascule montre la liste et grise le bouton tant qu\'aucune pièce', async () => {
    await rendre()
    expect(hote.querySelector('textarea[aria-label="Besoin"]')).not.toBeNull()
    await act(async () => { onglet('Depuis une liste').click() })
    const zone = hote.querySelector<HTMLTextAreaElement>('textarea[aria-label="Liste des pièces"]')!
    expect(zone).not.toBeNull()
    expect(action().disabled).toBe(true)
    await saisir(zone, '- Bail\n\nQuittances')
    expect(action().disabled).toBe(false)
    expect(action().textContent).toContain('Chercher 2 pièces')
  })

  it('cherche les pièces nettoyées sans IA ni garde d\'envoi, et remplit le store', async () => {
    const retour = { besoin: 'liste de 2 pièces', pieces: [
      { libelle: 'Bail', documents: [{ id: 'a', nom: 'bail.pdf', extension: 'pdf', score: 0.9 }] },
      { libelle: 'Quittances', documents: [] },
    ] }
    liste.mockResolvedValueOnce(retour)
    await rendre()
    await act(async () => { onglet('Depuis une liste').click() })
    await saisir(hote.querySelector<HTMLTextAreaElement>('textarea[aria-label="Liste des pièces"]')!, '1. Bail\n2. Quittances\nBail')
    await act(async () => { action().click() })
    expect(liste).toHaveBeenCalledWith(['Bail', 'Quittances'])
    expect(pieces).not.toHaveBeenCalled()
    expect(refusEnvoiIa).not.toHaveBeenCalled()
    expect(useReportAssistantStore.getState().pieces).toEqual(retour.pieces)
    expect(useReportAssistantStore.getState().legende).toBe('liste de 2 pièces')
    expect(toast.success).toHaveBeenCalledWith('1 fichier(s) proposé(s) → voir « Documents proposés » à droite.')
  })

  it('recherche en échec → toast d\'erreur, store vide', async () => {
    liste.mockRejectedValueOnce(new Error('503'))
    await rendre()
    await act(async () => { onglet('Depuis une liste').click() })
    await saisir(hote.querySelector<HTMLTextAreaElement>('textarea[aria-label="Liste des pièces"]')!, 'Bail')
    await act(async () => { action().click() })
    expect(toast.error).toHaveBeenCalledWith('Recherche indisponible')
    expect(useReportAssistantStore.getState().pieces).toBeNull()
  })
})
