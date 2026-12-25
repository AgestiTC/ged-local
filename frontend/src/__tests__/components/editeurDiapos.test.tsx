/**
 * Tests — EditeurDiapos (visionneuse › Modifier) : réordonner, supprimer, ajouter, enregistrer la liste
 * complète, confirmation à la fermeture quand il y a des changements. API et boîtes simulées.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const modifier = vi.fn()
const confirmerTexte = vi.fn<(m: string, c?: string, a?: string) => Promise<boolean>>()
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() }
vi.mock('../../api', () => ({
  presentationsApi: {
    modifier: (...a: unknown[]) => modifier(...(a as [])),
    illustrationUrl: (id: string, doc: string) => `/api/presentations/${id}/illustrations/${doc}`,
  },
  extractApiError: (e: unknown) => (e as { message?: string })?.message ?? 'erreur',
}))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: (...a: unknown[]) => confirmerTexte(...(a as [string])) }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import EditeurDiapos from '../../components/presentations/EditeurDiapos'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const PRES = {
  id: 'p1', titre: 'Bilan fictif', theme: 'Essai',
  slides: [{ titre: 'Contexte', points: ['Un', 'Deux'] }, { titre: 'Chiffres', points: ['Trois'] }, { titre: 'Fin', points: [] }],
  documents: [
    { id: 'doc-pdf', nom: 'bilan.pdf', extension: 'pdf', illustrable: true },
    { id: 'doc-docx', nom: 'note.docx', extension: 'docx', illustrable: false },
  ],
}

let hote: HTMLDivElement
let racine: Root
const onEnregistre = vi.fn()
const onFermer = vi.fn()
beforeEach(() => {
  vi.clearAllMocks()
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = async () => {
  await act(async () => { racine.render(<EditeurDiapos presentation={PRES} onEnregistre={onEnregistre} onFermer={onFermer} />) })
}
const bouton = (label: string) => hote.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!
const parTexte = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes(t))!
const titres = () => Array.from(hote.querySelectorAll<HTMLInputElement>('input[aria-label^="Titre de la diapo"]')).map(i => i.value)
const cliquer = async (b: HTMLButtonElement) => { await act(async () => { b.click() }) }

describe('EditeurDiapos', () => {
  it('affiche les diapos ; monter / descendre bornés aux extrémités', async () => {
    await rendre()
    expect(titres()).toEqual(['Contexte', 'Chiffres', 'Fin'])
    expect(bouton('Monter la diapo 1').disabled).toBe(true)
    expect(bouton('Descendre la diapo 3').disabled).toBe(true)
    await cliquer(bouton('Descendre la diapo 1'))
    expect(titres()).toEqual(['Chiffres', 'Contexte', 'Fin'])
  })

  it('supprime, ajoute, puis enregistre la liste complète nettoyée et remonte le résultat', async () => {
    const retour = { ...PRES, slides: [{ titre: 'Chiffres', points: ['Trois'] }] }
    modifier.mockResolvedValueOnce(retour)
    await rendre()
    await cliquer(bouton('Supprimer la diapo 1'))
    await cliquer(bouton('Supprimer la diapo 2'))
    await cliquer(parTexte('Ajouter une diapo'))
    expect(titres()).toEqual(['Chiffres', ''])
    await cliquer(parTexte('Enregistrer'))
    expect(modifier).toHaveBeenCalledWith('p1', {
      titre: 'Bilan fictif', theme: 'Essai',
      slides: [{ titre: 'Chiffres', points: ['Trois'], document_id: null }, { titre: '', points: [], document_id: null }],
    })
    expect(toast.success).toHaveBeenCalled()
    expect(onEnregistre).toHaveBeenCalledWith(retour)
  })

  it('refus du serveur → toast d\'erreur, rien remonté', async () => {
    modifier.mockRejectedValueOnce(new Error('Présentation introuvable'))
    await rendre()
    await cliquer(bouton('Supprimer la diapo 3'))
    await cliquer(parTexte('Enregistrer'))
    expect(toast.error).toHaveBeenCalledWith('Enregistrement refusé : Présentation introuvable')
    expect(onEnregistre).not.toHaveBeenCalled()
  })

  it('fermer sans changement : direct ; avec changements : confirmation, et « non » garde l\'éditeur', async () => {
    await rendre()
    await cliquer(bouton("Fermer l'éditeur"))
    expect(confirmerTexte).not.toHaveBeenCalled()
    expect(onFermer).toHaveBeenCalledTimes(1)

    await cliquer(bouton('Supprimer la diapo 3'))
    confirmerTexte.mockResolvedValueOnce(false)
    await cliquer(bouton("Fermer l'éditeur"))
    expect(confirmerTexte).toHaveBeenCalledTimes(1)
    expect(onFermer).toHaveBeenCalledTimes(1)
    confirmerTexte.mockResolvedValueOnce(true)
    await cliquer(parTexte('Fermer'))
    expect(onFermer).toHaveBeenCalledTimes(2)
  })
})

describe('illustrations', () => {
  const choix = (n: number) => hote.querySelector<HTMLSelectElement>(`select[aria-label="Illustration de la diapo ${n}"]`)!

  it('propose les seuls documents illustrables, montre l\'aperçu, et envoie document_id', async () => {
    modifier.mockResolvedValueOnce(PRES)
    await rendre()
    const options = Array.from(choix(1).options).map(o => o.textContent)
    expect(options).toEqual(['Sans image', 'bilan.pdf'])                 // note.docx n'y est pas
    expect(hote.querySelector('img')).toBeNull()
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')!.set!
      setter.call(choix(1), 'doc-pdf')
      choix(1).dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(hote.querySelector('img')?.getAttribute('src')).toBe('/api/presentations/p1/illustrations/doc-pdf')
    await cliquer(parTexte('Enregistrer'))
    expect(modifier.mock.calls[0][1].slides.map((s: { document_id: string | null }) => s.document_id))
      .toEqual(['doc-pdf', null, null])
  })

  it('sans document illustrable : pas de sélecteur', async () => {
    await act(async () => {
      racine.render(<EditeurDiapos presentation={{ ...PRES, documents: [] }} onEnregistre={onEnregistre} onFermer={onFermer} />)
    })
    expect(hote.querySelector('select')).toBeNull()
  })
})
