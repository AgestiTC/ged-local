/** Tests — Agenda, vue « Jour » : la page réelle, API simulée, données fictives. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const agenda = vi.hoisted(() => ({ sources: vi.fn(), evenements: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ agendaApi: agenda, extractApiError: () => 'Erreur' }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import AgendaPage from '../../pages/AgendaPage'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const ev = (id: string, jour: number, h: number) => ({
  id, source_id: 's1', source: 'Perso', couleur: '#2563eb', titre: `RDV ${id}`, journee: false, recurrent: false,
  debut: new Date(2026, 11, jour, h).toISOString(), fin: new Date(2026, 11, jour, h + 1).toISOString(),
  lieu: null, description: null, supprimable: false,
})
let conteneur: HTMLDivElement
let racine: Root
const boutons = () => [...document.querySelectorAll('button')]
const bouton = (t: string) => boutons().find(b => b.textContent?.trim() === t || b.getAttribute('aria-label') === t)
const clic = (t: string) => act(async () => { bouton(t)!.click() })
const monter = (ecriture: boolean) => {
  agenda.sources.mockResolvedValue({ sources: [{ id: 's1', type: 'caldav', libelle: 'Perso', couleur: '#2563eb', actif: true, ecriture }] })
  return act(async () => racine.render(<MemoryRouter initialEntries={['/agenda?jour=2026-12-07']}><AgendaPage /></MemoryRouter>))
}

beforeEach(() => {
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
  agenda.evenements.mockReset().mockResolvedValue({ evenements: [ev('lundi', 7, 9), ev('mardi', 8, 9)], anniversaires: false })
})
afterEach(() => { act(() => racine.unmount()); conteneur.remove() })

describe('Agenda › Jour', () => {
  it("n'affiche que le jour choisi ; ‹ › avancent d'un jour ; Aujourd'hui revient", async () => {
    await monter(false)
    await clic('jour')
    expect(bouton('jour')!.getAttribute('aria-pressed')).toBe('true')
    expect(conteneur.textContent).toContain('lundi 7 décembre 2026')
    expect(conteneur.textContent).toContain('RDV lundi')
    expect(conteneur.textContent).not.toContain('RDV mardi')
    await clic('Période suivante')
    expect(conteneur.textContent).toContain('RDV mardi')
    expect(conteneur.querySelector('[data-testid=maintenant]')).toBeNull()
    await clic("Aujourd'hui")
    expect(conteneur.querySelector('[data-testid=maintenant]')).not.toBeNull()
    expect(bouton('Nouveau rendez-vous à 14:00')).toBeUndefined()
  })

  it('un créneau ouvre le formulaire à cette heure, ce jour-là', async () => {
    await monter(true)
    await clic('jour')
    await clic('Nouveau rendez-vous à 14:00')
    const v = (t: string) => [...document.querySelectorAll<HTMLInputElement>(`input[type=${t}]`)].map(i => i.value)
    expect(v('date')).toEqual(['2026-12-07'])
    expect(v('time')).toEqual(['14:00', '15:00'])
  })

  it('une réponse en retard ne remplace pas la période affichée', async () => {
    await monter(false)
    await clic('jour')
    let lente: (r: unknown) => void = () => {}
    agenda.evenements.mockReturnValueOnce(new Promise(r => { lente = r }))
    await clic('Période suivante')
    agenda.evenements.mockResolvedValueOnce({ evenements: [ev('lundi', 7, 9)], anniversaires: false })
    await clic('Période précédente')
    await act(async () => lente({ evenements: [], anniversaires: false }))
    expect(conteneur.textContent).toContain('RDV lundi')
  })
})
