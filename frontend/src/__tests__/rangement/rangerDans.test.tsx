/**
 * Rangement › Carte — colonne « Ranger dans » (28/11/2026) : Zootopie, « bien placé » dans DVD, doit pouvoir
 * partir dans Dessins Animes. Logique pure + rendu réel du menu, API simulée, données fictives.
 */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { PlanProposition } from '../../api/inventaire'
import { choixRangerDans, decisionRangerDans, dossierActuel, LAISSER_ICI, valeurRangerDans } from '../../components/rangement/choixRangement'

vi.unmock('react')

const decider = vi.fn()
const succes = vi.fn()
vi.mock('../../api/inventaire', () => ({ planApi: { decider: (...a: unknown[]) => decider(...a) } }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: succes, error: vi.fn() }) }))

import RangerDans from '../../components/rangement/RangerDans'

const prop = (champs: Partial<PlanProposition>): PlanProposition => ({
  id: 7, emplacement_id: 1, chemin: 'DVD/Zootopie.2016.mkv', est_dossier: false, taille: 1, destination: 'DVD',
  noeud_id: 1, regle_id: null, par: 'ia', raison: null, confiance: 0.8, statut: 'en_place',
  valide_par: null, valide_le: null, calcule_le: null, ...champs,
})

describe('logique du menu', () => {
  it('dossier actuel', () => {
    expect(dossierActuel('DVD/Zootopie.mkv')).toBe('DVD')
    expect(dossierActuel('roman.epub')).toBe('')
  })
  it('un élément bien placé affiche « laisser ici »', () => {
    expect(valeurRangerDans(prop({}))).toBe(LAISSER_ICI)
    expect(valeurRangerDans(prop({ statut: 'proposee', destination: 'Films' }))).toBe('')
    expect(valeurRangerDans(prop({ statut: 'validee', destination: 'Films' }))).toBe('Films')
  })
  it('Zootopie bien placé dans DVD → Dessins Animes : corrigé et validé', () => {
    expect(decisionRangerDans(prop({}), 'Dessins Animes')).toEqual({ statut: 'validee', destination: 'Dessins Animes' })
  })
  it('rechoisir son propre dossier ne fait rien', () => {
    expect(decisionRangerDans(prop({}), 'DVD')).toBeNull()
    expect(decisionRangerDans(prop({}), LAISSER_ICI)).toBeNull()
  })
  it('accepter la proposition la valide telle quelle (elle peut viser une saison)', () => {
    const p = prop({ statut: 'proposee', destination: 'Series/Dark/S01', chemin: 'Films/Dark.S01E01.mkv' })
    expect(decisionRangerDans(p, 'Series/Dark/S01')).toEqual({ statut: 'validee' })
    expect(decisionRangerDans(p, LAISSER_ICI)).toEqual({ statut: 'refusee' })
    expect(choixRangerDans(p.destination, ['Series', 'Films'])).toEqual(['Series/Dark/S01', 'Films', 'Series'])
  })
})

let conteneur: HTMLDivElement
let racine: Root

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
  decider.mockReset()
  succes.mockReset()
})

afterEach(() => {
  act(() => racine.unmount())
  conteneur.remove()
})

describe('menu « Ranger dans »', () => {
  it('envoie Zootopie dans Dessins Animes et prévient que le lot fera le déplacement', async () => {
    const maj = prop({ statut: 'validee', destination: 'Dessins Animes', par: 'humain' })
    decider.mockResolvedValue(maj)
    const apres = vi.fn()
    await act(async () => {
      racine.render(<RangerDans proposition={prop({})} noeuds={['DVD', 'Dessins Animes', 'Films']} apresDecision={apres} />)
    })
    const menu = conteneur.querySelector('select') as HTMLSelectElement
    expect(menu.value).toBe(LAISSER_ICI)
    expect(menu.textContent).toContain('Laisser ici (DVD)')
    await act(async () => {
      menu.value = 'Dessins Animes'
      menu.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(decider).toHaveBeenCalledWith(7, 'validee', 'Dessins Animes')
    expect(apres).toHaveBeenCalledWith(maj)
    expect(succes.mock.calls[0][0]).toContain('prochain lot')
  })
})
