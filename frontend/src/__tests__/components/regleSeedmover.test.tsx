/** Tests — formulaire de règle SeedMover : destination prise dans le plan de classement (D5), règle créée arrêtée. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { regles, toasts } = vi.hoisted(() => ({
  regles: { options: vi.fn(), creer: vi.fn(), modifier: vi.fn(), supprimer: vi.fn() },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('../../api/telechargements', () => ({ seedmoverRegles: regles }))
vi.mock('../../api', () => ({ extractApiError: (_e: unknown, d = 'erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import FormulaireRegle from '../../components/telechargements/FormulaireRegle'
import type { RegleRecuperation } from '../../api/telechargements'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
const OPTIONS = {
  connexions: [{ id: 'sb', nom: 'Seedbox', type: 'sftp', lecture_seule: true }, { id: 'nas', nom: 'NAS', type: 'sftp', lecture_seule: false },
    { id: 'disque', nom: 'Disque', type: 'local', lecture_seule: false }],
  strategies: [{ id: 'flat', libelle: 'Plat' }, { id: 'movie_by_letter', libelle: 'Films — par lettre' }],
  destinations: [{ connexion: 'nas', noeud_id: 3, chemin: '/video/Films', libelle: 'video › Films', description: null },
    { connexion: 'nas', noeud_id: 4, chemin: '/video/Séries', libelle: 'video › Séries', description: null }],
  plan_vide: false,
}
beforeEach(() => {
  vi.resetAllMocks(); regles.options.mockResolvedValue(OPTIONS); regles.creer.mockResolvedValue({ id: 5, active: false })
  regles.modifier.mockResolvedValue({ id: 1, active: true })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const fait = vi.fn()
const rendre = (regle: RegleRecuperation | null) => act(async () => {
  racine.render(<MemoryRouter><FormulaireRegle regle={regle} onFermer={() => {}} onFait={fait} /></MemoryRouter>)
})
const bouton = (t: string) => Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes(t)) as HTMLButtonElement
const selects = () => Array.from(document.querySelectorAll<HTMLSelectElement>('select'))
const choisir = (el: HTMLSelectElement, v: string) => act(async () => {
  el.value = v; el.dispatchEvent(new Event('change', { bubbles: true }))
})
const ecrire = (el: HTMLInputElement, v: string) => act(async () => {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!.set!.call(el, v)
  el.dispatchEvent(new Event('input', { bubbles: true }))
})

describe('nouvelle règle', () => {
  it('source = seedbox, destination = un dossier du plan ; envoie le dossier, pas un chemin', async () => {
    await rendre(null)
    const [source, dest, dossier] = selects()
    expect(source.value).toBe('sb')
    expect(dest.value).toBe('nas')
    expect(Array.from(dest.options).map(o => o.textContent)).not.toContain('Seedbox')   // lecture seule : pas une destination
    expect(bouton('Créer la règle').disabled).toBe(true)
    await ecrire(document.querySelector<HTMLInputElement>('input')!, 'Films')
    await choisir(dossier, '3')
    expect(document.body.textContent).toContain('SeedMover copiera dans /video/Films')
    await act(async () => { bouton('Créer la règle').click() })
    expect(regles.creer).toHaveBeenCalledWith(expect.objectContaining({ nom: 'Films', source_conn: 'sb', dest_conn: 'nas', noeud_id: 3 }))
    expect(fait).toHaveBeenCalled()
  })

  it('connexion sans dossier du plan visible : expliqué, rien à choisir', async () => {
    await rendre(null)
    await choisir(selects()[1], 'disque')
    expect(document.body.textContent).toContain("Aucun dossier du plan n'est visible")
    expect(selects()[2].disabled).toBe(true)
  })
})

describe('modification', () => {
  const R: RegleRecuperation = { id: 1, nom: 'Séries', active: true, source: 'Seedbox › series', filtre: 'S\\d{2}', destination: 'NAS › /video/Séries',
    si_existe: 'skip', deja_vus: 2, source_conn: 'sb', sous_dossier: 'series', dest_conn: 'nas', dest_root: '/video/Séries', strategie: 'flat' }

  it('retrouve le dossier du plan de la destination actuelle', async () => {
    await rendre(R)
    expect(selects()[2].value).toBe('4')
    await act(async () => { bouton('Enregistrer').click() })
    expect(regles.modifier).toHaveBeenCalledWith(1, expect.objectContaining({ noeud_id: 4, filtre: 'S\\d{2}', sous_dossier: 'series' }))
  })

  it('destination hors plan : signalée, à choisir', async () => {
    await rendre({ ...R, dest_root: '/ailleurs' })
    expect(document.body.textContent).toContain("n'est pas un dossier du plan")
    expect(bouton('Enregistrer').disabled).toBe(true)
  })
})
