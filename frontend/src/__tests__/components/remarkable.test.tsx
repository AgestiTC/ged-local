/** Tests — écran REMARKABLE : statuts, correction enregistrée seule, différences IA, page changée, réglage. API simulée. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { api, jobs, toasts } = vi.hoisted(() => ({
  api: { lister: vi.fn(), detail: vi.fn(), corriger: vi.fn(), proposerCorrection: vi.fn(), urlImage: () => 'image.png', ranger: vi.fn(), verifiee: vi.fn(),
    appareil: vi.fn(), regler: vi.fn(), tester: vi.fn(), synchroniser: vi.fn() },
  jobs: { suivreJob: vi.fn() },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('../../api/remarkable', () => ({ remarkableApi: api }))
vi.mock('../../api', () => ({ suivreJob: jobs.suivreJob, extractApiError: (_e: unknown, d = 'erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))
vi.mock('../../stores/authStore', () => ({ useAuthStore: (f: (s: unknown) => unknown) => f({ wikiUrl: null }) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import RemarkablePage from '../../pages/RemarkablePage'
import TexteDePage from '../../components/remarkable/TexteDePage'
import RemarkableTablette from '../../components/settings/RemarkableTablette'
import type { PageRemarkable } from '../../api/remarkable'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  vi.clearAllMocks(); vi.useFakeTimers()
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove(); vi.useRealTimers() })

const rendre = (x: JSX.Element) => act(async () => { racine.render(<MemoryRouter>{x}</MemoryRouter>) })
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes(t))!
const cliquer = (t: string) => act(async () => { bouton(t).click() })
const ecrire = (el: HTMLTextAreaElement | HTMLInputElement, v: string) => act(async () => {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!.set!.call(el, v)
  el.dispatchEvent(new Event('input', { bubbles: true }))
})
const avancer = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

const PAGE: PageRemarkable = { numero: 1, vide: false, lue: true, texte: 'Réunon mardi', texte_brut: 'Réunon mardi', corrigee: false,
  texte_precedent: null, modele: 'qwen', empreinte: 'abc', doute: null, texte_relu: null, modele_relu: null }
const note = (c: object) => ({ id: 'n', nom: 'Note', dossier: null, type: 'notebook', origine: 'tablette', nb_pages: 3, modifie_tablette: null,
  statut: 'transcrite', erreur: null, suivie: true, presente: true, document_id: null, pages_lues: 3, pages_corrigees: 0, pages_a_revoir: 0, pages_a_verifier: 0, rangement: null, ...c })

describe('correction d\'une page', () => {
  beforeEach(() => { api.corriger.mockImplementation(async (_n, _p, t) => ({ texte: t ?? 'Réunon mardi', corrigee: t !== null })) })

  it('s\'enregistre seule après la frappe, une fois', async () => {
    const change = vi.fn()
    await rendre(<TexteDePage noteId="n" page={PAGE} onChange={change} />)
    await ecrire(hote.querySelector('textarea')!, 'Réunion')
    await ecrire(hote.querySelector('textarea')!, 'Réunion mardi')
    expect(api.corriger).not.toHaveBeenCalled()
    await avancer(1500)
    expect(api.corriger.mock.calls).toEqual([['n', 1, 'Réunion mardi']])
    expect(change).toHaveBeenCalledWith({ texte: 'Réunion mardi', corrigee: true, texte_precedent: null })
  })

  it('quitter la page avant l\'échéance enregistre quand même', async () => {
    await rendre(<TexteDePage noteId="n" page={PAGE} onChange={() => {}} />)
    await ecrire(hote.querySelector('textarea')!, 'Réunion')
    await rendre(<p>autre</p>)
    expect(api.corriger).toHaveBeenCalledWith('n', 1, 'Réunion')
  })

  it('proposition de l\'IA : rien ne part sans clic, seules les différences acceptées sont écrites', async () => {
    api.proposerCorrection.mockResolvedValue('j')
    jobs.suivreJob.mockResolvedValue({ statut: 'completed', resultat: { propose: 'Réunion jeudi' } })
    await rendre(<TexteDePage noteId="n" page={{ ...PAGE, texte: 'Réunon le mardi', texte_brut: 'Réunon le mardi' }} onChange={() => {}} />)
    jobs.suivreJob.mockResolvedValue({ statut: 'completed', resultat: { propose: 'Réunion le jeudi' } })
    await cliquer('Proposer une correction')
    expect(hote.textContent).toContain('2 correction(s)')
    expect((bouton('Appliquer') as HTMLButtonElement).disabled).toBe(true)
    expect(api.corriger).not.toHaveBeenCalled()
    await cliquer('Réunon')
    await cliquer('Appliquer')
    expect(api.corriger.mock.calls).toEqual([['n', 1, 'Réunion le mardi']])
  })

  it('page changée : on choisit, et l\'ancienne correction n\'est pas perdue par une frappe', async () => {
    const p = { ...PAGE, texte_precedent: 'Ma correction' }
    await rendre(<TexteDePage noteId="n" page={p} onChange={() => {}} />)
    expect(hote.querySelector('textarea')!.disabled).toBe(true)
    await cliquer('Reprendre ma correction')
    expect(api.corriger.mock.calls).toEqual([['n', 1, 'Ma correction']])
  })

  it('reprendre une correction identique à la nouvelle lecture ferme bien la question', async () => {
    await rendre(<TexteDePage noteId="n" page={{ ...PAGE, texte_precedent: PAGE.texte }} onChange={() => {}} />)
    await cliquer('Reprendre ma correction')
    expect(api.corriger).toHaveBeenCalledTimes(1)
  })
})

describe('page à vérifier', () => {
  const douteuse = { ...PAGE, texte: 'contrat 71 vu', texte_brut: 'contrat 71 vu', doute: "Un nombre n'est pas lu pareil.", texte_relu: 'contrat 77 vu', modele_relu: 'ministral' }
  beforeEach(() => { api.corriger.mockImplementation(async (_n, _p, t) => ({ texte: t, corrigee: true })); api.verifiee.mockResolvedValue({}) })

  it('dit pourquoi ; la seconde lecture se prend mot à mot, sans lever la marque', async () => {
    const change = vi.fn()
    await rendre(<TexteDePage noteId="n" page={douteuse} onChange={change} />)
    for (const t of ['À vérifier', "Un nombre n'est pas lu pareil", 'contrôlée par ministral']) expect(hote.textContent).toContain(t)
    await cliquer('Choisir mot à mot')
    expect(hote.textContent).toContain('1 différence(s) avec la seconde lecture')
    await cliquer('71')
    await cliquer('Appliquer')
    expect(api.corriger.mock.calls).toEqual([['n', 1, 'contrat 77 vu']])
    expect(api.verifiee).not.toHaveBeenCalled()
    expect(change.mock.calls.every(([c]) => !('doute' in c))).toBe(true)
  })

  it('« C\'est vérifié » lève la marque après avoir enregistré la frappe', async () => {
    const change = vi.fn(), ordre: string[] = []
    api.corriger.mockImplementation(async (_n, _p, t) => { ordre.push('texte'); return { texte: t, corrigee: true } })
    api.verifiee.mockImplementation(async () => { ordre.push('verifiee') })
    await rendre(<TexteDePage noteId="n" page={douteuse} onChange={change} />)
    await ecrire(hote.querySelector('textarea')!, 'contrat 77')
    await cliquer('C\'est vérifié')
    expect(ordre).toEqual(['texte', 'verifiee'])
    expect(change).toHaveBeenLastCalledWith({ doute: null })
  })

  it('aucun texte lu mais un doute : la page ne passe pas pour vide', async () => {
    await rendre(<TexteDePage noteId="n" page={{ ...douteuse, vide: true, texte: '', texte_brut: '' }} onChange={() => {}} />)
    expect(hote.textContent).toContain('À vérifier')
  })
})

describe('liste des notes', () => {
  it('sans tablette : mène au réglage, pas de bouton Synchroniser', async () => {
    api.lister.mockResolvedValue({ notes: [], appareil: null, synchro_en_cours: false })
    await rendre(<RemarkablePage />)
    expect(hote.querySelector('a[href="/settings?section=set-remarkable"]')).toBeTruthy()
    expect(bouton('Synchroniser')).toBeUndefined()
  })

  it('range par dossier et dit où en est chaque note', async () => {
    api.lister.mockResolvedValue({ appareil: null, synchro_en_cours: false, notes: [
      note({ id: 'a', nom: 'A', dossier: 'Travail', statut: 'rendue', pages_lues: 1 }), note({ id: 'b', nom: 'B', dossier: 'Travail', pages_a_revoir: 1 }),
      note({ id: 'c', nom: 'C', rangement: 'range' }), note({ id: 'd', nom: 'D', origine: 'depot', suivie: false }), note({ id: 'e', nom: 'E', pages_a_verifier: 2, rangement: 'range' })] })
    await rendre(<RemarkablePage />)
    for (const t of ['Travail (2)', 'lecture 1/3', '1 page(s) à revoir', '2 page(s) à vérifier', 'rangée', 'Déposées à la main (1)', 'non suivie']) expect(hote.textContent).toContain(t)
  })
})

describe('réglage de la tablette', () => {
  it('n\'envoie le mot de passe que s\'il est saisi, et vide le champ', async () => {
    const a = { nom: 'reMarkable 2', adresse: '192.168.1.9', port: 22, mot_de_passe_defini: true, cle_connue: true, actif: true,
      intervalle_minutes: 30, dernier_essai: null, derniere_synchro: null, dernier_etat: null }
    api.appareil.mockResolvedValue(a); api.regler.mockResolvedValue(a)
    await rendre(<RemarkableTablette />)
    await cliquer('Enregistrer')
    expect(api.regler.mock.calls[0][0]).not.toHaveProperty('mot_de_passe')
    const mdp = hote.querySelector<HTMLInputElement>('input[type=password]')!
    await ecrire(mdp, 'secret')
    await cliquer('Enregistrer')
    expect(api.regler.mock.calls[1][0].mot_de_passe).toBe('secret')
    expect(mdp.value).toBe('')
  })

  it('tablette en veille : dit sans alarme', async () => {
    api.appareil.mockResolvedValue({ nom: 'r', adresse: '192.168.1.9', port: 22, mot_de_passe_defini: true, actif: true, intervalle_minutes: 30 })
    api.tester.mockResolvedValue({ ok: false, en_veille: true, message: 'En veille', appareil: null })
    await rendre(<RemarkableTablette />)
    await cliquer('Tester')
    expect(hote.querySelector('[role=status]')!.className).toContain('amber')
  })
})
