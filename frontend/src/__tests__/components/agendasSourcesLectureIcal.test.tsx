/**
 * Tests — Paramètres › Agendas : relire un agenda CalDAV par son lien iCal (30/11/2026, PRO-MIS). API simulée,
 * données fictives. Rien ne part sans confirmation (sortie Internet) ; « CalDAV » et non plus « Synology ».
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ sources: vi.fn(), modifier: vi.fn(), retirer: vi.fn(), synchroniserSource: vi.fn(),
  ajouterIcs: vi.fn(), lectureIcal: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
const confirmer = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ agendaApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: confirmer }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import AgendasSources from '../../components/settings/AgendasSources'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const source = (lecture_ical: boolean) => ({
  id: 's1', type: 'caldav', libelle: 'PRO-MIS', couleur: '#2563eb', actif: true, ecriture: true, dav_compte_id: 'c1',
  url: 'https://mis.exemple.test/cal/', intervalle_minutes: 30, erreur: null, derniere_synchro: null,
  jalons_dossiers: [], lecture_ical,
})

let hote: HTMLDivElement
let racine: Root
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === t)

beforeEach(() => {
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  Object.values(api).forEach(f => f.mockReset()); confirmer.mockReset(); toast.success.mockReset()
  api.lectureIcal.mockResolvedValue({ erreur: null })
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('AgendasSources — relecture par lien iCal', () => {
  it('confirme la sortie Internet, puis règle le lien', async () => {
    api.sources.mockResolvedValue({ sources: [source(false)], disponibles: [], dossiers: [] })
    await act(async () => { racine.render(<AgendasSources />) })
    expect(hote.textContent).toContain('CalDAV')
    expect(hote.textContent).not.toContain('Synology')
    const champ = hote.querySelector('[aria-label="Lien iCal de relecture de PRO-MIS"]') as HTMLInputElement
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(champ, 'https://mis.exemple.test/ics.php?token=x')
      champ.dispatchEvent(new Event('input', { bubbles: true }))
    })
    confirmer.mockResolvedValue(false)
    await act(async () => { bouton('Utiliser ce lien')!.click() })
    expect(api.lectureIcal).not.toHaveBeenCalled()                     // refus de la sortie Internet : rien ne part
    confirmer.mockResolvedValue(true)
    await act(async () => { bouton('Utiliser ce lien')!.click() })
    expect(confirmer.mock.calls[1][0]).toContain('mis.exemple.test')
    expect(api.lectureIcal).toHaveBeenCalledWith('s1', 'https://mis.exemple.test/ics.php?token=x')
    expect(toast.success).toHaveBeenCalledWith('Agenda relu par son lien iCal')
  })

  it('un agenda déjà relu par iCal peut revenir au CalDAV, sans confirmation', async () => {
    api.sources.mockResolvedValue({ sources: [source(true)], disponibles: [], dossiers: [] })
    await act(async () => { racine.render(<AgendasSources />) })
    expect(hote.textContent).toContain('CalDAV · relu par iCal')
    await act(async () => { bouton('Revenir à la relecture CalDAV')!.click() })
    expect(confirmer).not.toHaveBeenCalled()
    expect(api.lectureIcal).toHaveBeenCalledWith('s1', '')
  })
})

describe('AgendasSources — renommer un agenda (02/12/2026)', () => {
  const saisir = async (el: HTMLInputElement, v: string) => act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(el, v)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  })

  it('renomme dans Matothèque, et Échap annule sans rien envoyer', async () => {
    api.sources.mockResolvedValue({ sources: [{ ...source(false), libelle: 'tclement' }], disponibles: [], dossiers: [] })
    api.modifier.mockResolvedValue({})
    await act(async () => { racine.render(<AgendasSources />) })
    const crayon = () => hote.querySelector('[aria-label="Renommer tclement"]') as HTMLButtonElement
    // Échap : rien n'est envoyé.
    await act(async () => { crayon().click() })
    const champ = () => hote.querySelector('[aria-label="Nouveau nom de tclement"]') as HTMLInputElement
    await saisir(champ(), 'Autre')
    await act(async () => { champ().dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })) })
    expect(champ()).toBeNull()
    expect(api.modifier).not.toHaveBeenCalled()
    // Renommer pour de bon.
    await act(async () => { crayon().click() })
    await saisir(champ(), '  PRO-MIS ')
    await act(async () => { (hote.querySelector('[aria-label="Enregistrer le nom"]') as HTMLButtonElement).click() })
    expect(api.modifier).toHaveBeenCalledWith('s1', { libelle: 'PRO-MIS' })
    expect(toast.success).toHaveBeenCalledWith('« tclement » s\'appelle maintenant « PRO-MIS »')
  })
})
