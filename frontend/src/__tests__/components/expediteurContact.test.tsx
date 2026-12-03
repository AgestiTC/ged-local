/**
 * Tests — l'expéditeur d'un mail et MES contacts (plan mails/agenda, D2 + D4) : connu → sa fiche,
 * inconnu → « Créer le contact » pré-rempli, lecture impossible → rien. API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ parEmail: vi.fn() }))
vi.mock('../../api', () => ({ contactsApi: api }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import ExpediteurContact from '../../components/mails/ExpediteurContact'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const rendre = async (email: string | null, nom: string | null = 'Crèche Les Lutins') => {
  await act(async () => { racine.render(<MemoryRouter><ExpediteurContact email={email} nom={nom} /></MemoryRouter>) })
  await attendre()
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  api.parEmail.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('expéditeur ↔ contacts', () => {
  it('connu : lien vers SA fiche', async () => {
    api.parEmail.mockResolvedValue({ id: 'c1', nom_affiche: 'Direction des Lutins' })
    await rendre('direction@lutins.test')
    expect(api.parEmail).toHaveBeenCalledWith('direction@lutins.test')
    const a = hote.querySelector('a') as HTMLAnchorElement
    expect(a.textContent).toContain('Direction des Lutins')
    expect(a.getAttribute('href')).toBe('/contacts?id=c1&q=direction%40lutins.test')
  })

  it('inconnu : « Créer le contact », nom et e-mail pré-remplis', async () => {
    api.parEmail.mockResolvedValue(null)
    await rendre('direction@lutins.test')
    const a = hote.querySelector('a') as HTMLAnchorElement
    expect(a.textContent).toContain('Créer le contact')
    const q = new URLSearchParams(a.getAttribute('href')!.split('?')[1])
    expect([q.get('nouveau'), q.get('email'), q.get('nom')]).toEqual(['1', 'direction@lutins.test', 'Crèche Les Lutins'])
  })

  it('lecture impossible, ou mail sans expéditeur : rien', async () => {
    api.parEmail.mockRejectedValue(new Error('409'))
    await rendre('direction@lutins.test')
    expect(hote.querySelector('a')).toBeNull()
    await rendre(null)
    expect(hote.querySelector('a')).toBeNull()
  })
})
