/**
 * Tests — fin de D4 : la fiche contact montre l'intervenant Nounou (lien vers SA fiche dans le dossier) et
 * les derniers mails ; la fiche d'un intervenant mène à son contact, ou propose de le créer pré-rempli.
 * API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ liens: vi.fn(), correspondance: vi.fn() }))
vi.mock('../../api', () => ({ contactsApi: api }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import LiensDuContact from '../../components/contacts/LiensDuContact'
import ContactIntervenant from '../../components/dossiers/ContactIntervenant'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const rendre = async (n: ReactNode) => {
  await act(async () => { racine.render(<MemoryRouter>{n}</MemoryRouter>) })
  await act(async () => { await new Promise(r => setTimeout(r, 0)) })
}
const liens = () => [...hote.querySelectorAll('a')].map(a => [a.textContent?.trim(), a.getAttribute('href')])

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  api.liens.mockReset()
  api.correspondance.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('fiche contact → liens', () => {
  it("l'intervenant mène à SA fiche dans le dossier, les mails au mail", async () => {
    api.liens.mockResolvedValue({
      intervenants: [{ id: 'i1', nom: 'Exemple', prenom: 'Alice', profil: 'assmat', statut: 'entretien',
                       raisons: ['téléphone'], dossier: { slug: 'devenir-parent', titre: 'Devenir parent' } }],
      dossiers: [{ slug: 'devenir-parent', titre: 'Devenir parent' }],
      mails: [{ id: 'm1', objet: 'Disponibilités', date: '2026-12-01T08:00:00Z', statut: null }], nb_mails: 7,
    })
    await rendre(<LiensDuContact contactId="c1" />)
    expect(api.liens).toHaveBeenCalledWith('c1')
    const [nounou, mail] = liens()
    expect(nounou[1]).toBe('/dossiers/devenir-parent?onglet=visites&personne=i1')
    expect(nounou[0]).toContain('Alice Exemple')
    expect(nounou[0]).toContain('même téléphone')
    expect(mail[1]).toBe('/mails?mail=m1')
    expect(hote.textContent).toContain('1 derniers sur 7')
  })

  it('rien de relié : rien affiché', async () => {
    api.liens.mockResolvedValue({ intervenants: [], dossiers: [], mails: [], nb_mails: 0 })
    await rendre(<LiensDuContact contactId="c1" />)
    expect(hote.textContent).toBe('')
  })
})

describe('fiche intervenant → contact', () => {
  it('connu : « Dans vos contacts » mène à sa fiche', async () => {
    api.correspondance.mockResolvedValue([{ id: 'c1', nom_affiche: 'Alice Exemple', raisons: ['téléphone'] }])
    await rendre(<ContactIntervenant nom="Alice Exemple" email={null} telephone="06 12 34 56 78" />)
    expect(api.correspondance).toHaveBeenCalledWith({ email: null, telephone: '06 12 34 56 78' })
    expect(liens()).toEqual([['Dans vos contacts', '/contacts?id=c1&q=Alice%20Exemple']])
  })

  it('inconnu : « Ajouter aux contacts » pré-rempli (nom, téléphone)', async () => {
    api.correspondance.mockResolvedValue([])
    await rendre(<ContactIntervenant nom="Alice Exemple" email={null} telephone="06 12 34 56 78" />)
    const [[texte, href]] = liens()
    expect(texte).toContain('Ajouter aux contacts')
    const q = new URLSearchParams(href!.split('?')[1])
    expect([q.get('nouveau'), q.get('nom'), q.get('telephone'), q.get('email')])
      .toEqual(['1', 'Alice Exemple', '06 12 34 56 78', null])
  })

  it('ni e-mail ni téléphone, ou question impossible : rien', async () => {
    await rendre(<ContactIntervenant nom="Alice" email={null} telephone={null} />)
    expect(api.correspondance).not.toHaveBeenCalled()
    expect(hote.querySelector('a')).toBeNull()
    api.correspondance.mockRejectedValue(new Error('401'))
    await rendre(<ContactIntervenant nom="Alice" email="a@exemple.test" telephone={null} />)
    expect(hote.querySelector('a')).toBeNull()
  })
})
