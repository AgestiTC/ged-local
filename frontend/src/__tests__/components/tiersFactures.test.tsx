/**
 * Tests — Paramètres › Intégrations › Tiers et factures (plan factures-tiers, étape 1).
 * Rendu réel, API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ lister: vi.fn(), creer: vi.fn(), modifier: vi.fn(), supprimer: vi.fn() }))
const auth = vi.hoisted(() => ({ utilisateurs: vi.fn() }))
vi.mock('../../api/tiers', () => ({ tiersApi: api }))
vi.mock('../../api', () => ({ authApi: auth, extractApiError: (_e: unknown) => 'Erreur simulée' }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: vi.fn(async () => true) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import TiersFactures, { lireExpediteurs } from '../../components/settings/TiersFactures'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const LISTES = {
  categories: ['energie', 'eau', 'logement', 'telecom', 'achats', 'banque_assurance', 'autre'],
  voies: ['mail', 'depot', 'portail'],
  periodicites: ['mensuelle', 'annuelle', 'a_l_achat'],
}
const EDF = {
  id: 't1', nom: 'EDF', categorie: 'energie', voies: ['mail'], expediteurs: [], dossier_cible: null,
  periodicite: null, proprietaire_id: 'p1', actif: false,
}

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const bouton = (texte: string) =>
  Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === texte)!
const saisir = async (el: HTMLInputElement, valeur: string) => {
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(el, valeur)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

beforeEach(async () => {
  api.lister.mockResolvedValue({ ...LISTES, tiers: [EDF] })
  api.creer.mockResolvedValue({})
  api.modifier.mockResolvedValue({})
  auth.utilisateurs.mockResolvedValue([{ id: 'p1', nom: 'Marie', identifiant: 'marie', email: null }])
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  await act(async () => { racine.render(<TiersFactures />) })
  await attendre()
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
  vi.clearAllMocks()
})

describe('Tiers et factures', () => {
  it('liste un tiers prérempli : désactivé, expéditeurs et dossier à compléter, propriétaire nommé', () => {
    const texte = hote.textContent ?? ''
    expect(texte).toContain('EDF')
    expect(texte).toContain('Énergie')
    expect(texte).toContain('(désactivé)')
    expect(texte).toContain('à compléter')
    expect(texte).toContain('dossier à choisir')
    expect(texte).toContain('à Marie')
  })

  it('la case « Actif » réenvoie la fiche entière, activée', async () => {
    const caseActif = hote.querySelector('input[aria-label="Activer EDF"]') as HTMLInputElement
    await act(async () => { caseActif.click() })
    expect(api.modifier).toHaveBeenCalledWith('t1', {
      nom: 'EDF', categorie: 'energie', voies: ['mail'], expediteurs: [], dossier_cible: null,
      periodicite: null, proprietaire_id: 'p1', actif: true,
    })
  })

  it('ajouter un tiers : expéditeurs lus de la saisie, voies cochées', async () => {
    await act(async () => { bouton('Ajouter un tiers').click() })
    const fiche = hote.querySelector('[aria-label="Fiche du tiers"]')!
    const champs = fiche.querySelectorAll('input:not([type="checkbox"])') as NodeListOf<HTMLInputElement>
    await saisir(champs[0], 'Veolia')
    await saisir(champs[1], 'veolia.fr, factures@eau.example')
    const depot = Array.from(fiche.querySelectorAll('label')).find(l => (l.textContent ?? '').trim() === 'Dépôt')!
    await act(async () => { (depot.querySelector('input') as HTMLInputElement).click() })
    await act(async () => { bouton('Enregistrer').click() })
    await attendre()
    expect(api.creer).toHaveBeenCalledWith(expect.objectContaining({
      nom: 'Veolia', voies: ['mail', 'depot'], expediteurs: ['veolia.fr', 'factures@eau.example'], actif: false,
    }))
    expect(hote.querySelector('[aria-label="Fiche du tiers"]')).toBeNull()
  })

  it('une erreur du serveur s\'affiche et garde la fiche ouverte', async () => {
    api.creer.mockRejectedValueOnce(new Error('409'))
    await act(async () => { bouton('Ajouter un tiers').click() })
    const nom = hote.querySelector('[aria-label="Fiche du tiers"] input') as HTMLInputElement
    await saisir(nom, 'EDF')
    await act(async () => { bouton('Enregistrer').click() })
    await attendre()
    expect(hote.textContent).toContain('Erreur simulée')
    expect(hote.querySelector('[aria-label="Fiche du tiers"]')).not.toBeNull()
  })
})

describe('lireExpediteurs', () => {
  it('virgules, points-virgules, espaces et retours à la ligne', () => {
    expect(lireExpediteurs(' edf.fr,free.fr ; a@b.fr\nveolia.fr ,, ')).toEqual(['edf.fr', 'free.fr', 'a@b.fr', 'veolia.fr'])
  })
})
