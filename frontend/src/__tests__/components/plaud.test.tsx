/** Tests — écran PLAUD : états expliqués, recherche, actions en tâches, son indisponible, réglage. API simulée. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { api, ia, jobs, toasts } = vi.hoisted(() => ({
  ia: { destination: 'local' },
  api: { lister: vi.fn(), detail: vi.fn(), urlSon: (id: string) => `/api/son/${id}`, creerTache: vi.fn(), ecarter: vi.fn(), publier: vi.fn(),
    relire: vi.fn(), transcrire: vi.fn(), synchroniser: vi.fn(), reglages: vi.fn(), regler: vi.fn(), tester: vi.fn() },
  jobs: { suivreJob: vi.fn() },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('../../api/plaud', () => ({ plaudApi: api }))
vi.mock('../../api', () => ({ suivreJob: jobs.suivreJob, extractApiError: (_e: unknown, d = 'erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))
vi.mock('../../stores/iaDestinationStore', () => ({ useIaDestinationStore: (f: (s: unknown) => unknown) => f(ia) }))
vi.mock('../../stores/authStore', () => ({ useAuthStore: (f: (s: unknown) => unknown) => f({ wikiUrl: null }) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import PlaudPage from '../../pages/PlaudPage'
import PlaudReglages from '../../components/settings/PlaudReglages'
import { duree } from '../../components/plaud/format'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  vi.resetAllMocks(); vi.useFakeTimers(); ia.destination = 'local'
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove(); vi.useRealTimers() })

const rendre = (x: JSX.Element, url = '/plaud') => act(async () => { racine.render(<MemoryRouter initialEntries={[url]}>{x}</MemoryRouter>) })
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes(t))!
const cliquer = (t: string) => act(async () => { bouton(t).click() })
const ecrire = (el: HTMLInputElement, v: string) => act(async () => {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!.set!.call(el, v)
  el.dispatchEvent(new Event('input', { bubbles: true }))
})
const avancer = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

const R = { url: 'http://192.168.1.9:3002', cle_definie: true, actif: true, intervalle_minutes: 15, dernier_essai: null, derniere_synchro: null, dernier_etat: 'ok' }
const E = { id: 'e1', titre: 'Point chantier', enregistre_le: '2026-12-01T09:00:00Z', duree_ms: 754_000, appareil: 'NotePro', statut: 'transcrit',
  erreur: null, presente: true, document_id: 'd1', publie: true, actions_a_valider: 1 }
const liste = (c: object = {}) => ({ total: 1, enregistrements: [E], synchro_en_cours: false, reglages: R, voxtral: true, ...c })
const FICHE = { ...E, resume: 'Chaudière choisie.', points_cles: ['Budget validé'], transcription: 'Bonjour à tous.', origine_texte: 'openplaud',
  langue: 'fr', transcription_en_cours: false, transcription_en_boucle: false, transcription_a_trous: false, actions: [{ id: 'a1', texte: 'Commander', etat: 'proposee' }],
  locuteurs: [], passages: [{ cle: null, texte: 'Bonjour à tous.' }], synthese: null, synthese_en_cours: false, synthese_possible: false }

describe('liste', () => {
  it('pas encore réglé : mène au réglage, pas de bouton Synchroniser', async () => {
    api.lister.mockResolvedValue(liste({ total: 0, enregistrements: [], reglages: null }))
    await rendre(<PlaudPage />)
    expect(hote.querySelector('a[href="/settings?section=set-plaud"]')).toBeTruthy()
    expect(bouton('Synchroniser')).toBeUndefined()
  })

  it.each([['injoignable', 'PC-GAME éteint', 'amber'], ['cle_refusee', 'refuse la clé', 'red'], ['erreur : bizarre', 'bizarre', 'red']])(
    'état « %s » expliqué, la liste reste lisible', async (etat, texte, couleur) => {
      api.lister.mockResolvedValue(liste({ reglages: { ...R, dernier_etat: etat } }))
      await rendre(<PlaudPage />)
      expect(Array.from(hote.querySelectorAll('p')).find(p => p.textContent?.includes(texte))!.className).toContain(couleur)
      expect(hote.textContent).toContain('1 action(s) à valider')
    })

  it('recherche : une seule demande après la frappe', async () => {
    api.lister.mockResolvedValue(liste())
    await rendre(<PlaudPage />)
    const champ = hote.querySelector<HTMLInputElement>('input[type=search]')!
    await ecrire(champ, 'chau'); await ecrire(champ, 'chaudière')
    await avancer(400)
    expect(api.lister.mock.calls.filter(([q]) => q)).toEqual([['chaudière', 50]])
  })

  it('synchroniser avec le PC éteint : information, pas erreur', async () => {
    api.lister.mockResolvedValue(liste()); api.synchroniser.mockResolvedValue('j')
    jobs.suivreJob.mockResolvedValue({ statut: 'completed', resultat: { statut: 'injoignable', message: 'Éteint' } })
    await rendre(<PlaudPage />)
    await cliquer('Synchroniser')
    expect(toasts.info).toHaveBeenCalledWith('Éteint')
    expect(toasts.error).not.toHaveBeenCalled()
  })
})

describe('fiche', () => {
  beforeEach(() => { api.lister.mockResolvedValue(liste()); api.detail.mockResolvedValue(FICHE) })
  const ouvrir = () => rendre(<PlaudPage />, '/plaud?id=e1')

  it('montre tout, et le son passe par Matothèque', async () => {
    await ouvrir()
    for (const t of ['Chaudière choisie.', 'Budget validé', 'Bonjour à tous.', 'faite par OpenPlaud', '12 min']) expect(hote.textContent).toContain(t)
    expect(hote.querySelector('audio')!.getAttribute('src')).toBe('/api/son/e1')
    expect(hote.querySelector('a[href="/ged?doc=d1"]')).toBeTruthy()
  })

  it('une action devient une tâche au clic seulement', async () => {
    api.creerTache.mockResolvedValue({ id: 'a1', texte: 'Commander', etat: 'creee' })
    await ouvrir()
    expect(api.creerTache).not.toHaveBeenCalled()
    await cliquer('Créer la tâche')
    expect(api.creerTache.mock.calls).toEqual([['a1']])
    expect(bouton('Créer la tâche')).toBeUndefined()
    expect(hote.querySelector('a[href="/taches"]')).toBeTruthy()
  })

  it('écarter, puis reprendre', async () => {
    api.ecarter.mockImplementation(async (id: string, e: boolean) => ({ id, texte: 'Commander', etat: e ? 'ecartee' : 'proposee' }))
    await ouvrir()
    await cliquer('Écarter'); await cliquer('Reprendre')
    expect(api.ecarter.mock.calls).toEqual([['a1', true], ['a1', false]])
    expect(bouton('Créer la tâche')).toBeTruthy()
  })

  it('son indisponible : expliqué, on peut réessayer', async () => {
    await ouvrir()
    await act(async () => { hote.querySelector('audio')!.dispatchEvent(new Event('error')) })
    expect(hote.textContent).toContain('Son indisponible')
    await cliquer('Réessayer')
    expect(hote.querySelector('audio')).toBeTruthy()
  })

  it('supprimé à la source et de la GED : plus de son, « Remettre dans la GED »', async () => {
    api.detail.mockResolvedValue({ ...FICHE, presente: false, document_id: null })
    api.publier.mockResolvedValue({ ...FICHE, presente: false, document_id: 'd2' })
    await ouvrir()
    expect(hote.textContent).toContain('supprimé à la source')
    expect(hote.querySelector('audio')).toBeNull()
    await cliquer('Remettre dans la GED')
    expect(hote.querySelector('a[href="/ged?doc=d2"]')).toBeTruthy()
  })

  it('« Voix plus claire » : choix gardé, son branché seulement quand il est demandé', async () => {
    const noeud = () => ({ connect: vi.fn(), disconnect: vi.fn(), gain: {}, frequency: {}, Q: {}, threshold: {}, ratio: {}, attack: {}, release: {}, knee: {} })
    const source = noeud(), sortie = {}, fermer = vi.fn()
    const ouvrirContexte = vi.fn(() => ({ destination: sortie, createBiquadFilter: noeud, createDynamicsCompressor: noeud, createGain: noeud,
      createMediaElementSource: () => source, resume: vi.fn(), close: fermer }))
    vi.stubGlobal('AudioContext', function () { return ouvrirContexte() })
    localStorage.removeItem('plaud-voix-claire')
    try {
      await ouvrir()
      const jouer = () => act(async () => { hote.querySelector('audio')!.dispatchEvent(new Event('play')) })
      await jouer()
      expect(ouvrirContexte).not.toHaveBeenCalled()      // éteint : le lecteur du navigateur, intact
      await cliquer('Voix plus claire')
      expect(bouton('Voix plus claire').getAttribute('aria-pressed')).toBe('true')
      expect(localStorage.getItem('plaud-voix-claire')).toBe('1')
      expect(source.connect.mock.lastCall![0]).not.toBe(sortie)
      await cliquer('Voix plus claire')
      expect(source.connect.mock.lastCall![0]).toBe(sortie)
      await jouer()
      expect(ouvrirContexte).toHaveBeenCalledTimes(1)    // un lecteur ne se branche qu'une fois
      await act(async () => { racine.render(<span />) })
      expect(fermer).toHaveBeenCalledTimes(1)
    } finally { vi.unstubAllGlobals(); localStorage.removeItem('plaud-voix-claire') }
  })

  it('sans transcription ni Voxtral : le dit, sans bouton qui échouerait', async () => {
    api.lister.mockResolvedValue(liste({ voxtral: false }))
    api.detail.mockResolvedValue({ ...FICHE, transcription: null, origine_texte: null, statut: 'a_transcrire' })
    await ouvrir()
    expect(hote.textContent).toContain("Voxtral) n'est pas réglée")
    expect(bouton('Transcrire maintenant')).toBeUndefined()
  })

  it('le bouton dit qui va transcrire, selon IA LOCAL | IA GECO', async () => {
    api.detail.mockResolvedValue({ ...FICHE, transcription: null, origine_texte: null, statut: 'a_transcrire' })
    await ouvrir()
    expect(bouton("Transcrire maintenant avec l'IA locale")).toBeTruthy()
    expect(hote.textContent).not.toContain('trop occupé')          // passage automatique coupé
    Object.assign(ia, { basculeAuto: true, gecoModele: 'geco/m' })
    await act(async () => { racine.render(<span />) })
    await ouvrir()
    expect(hote.textContent).toContain('Si PC-GAME est trop occupé, le son part sur IA GECO.')
    ia.destination = 'geco'
    await act(async () => { racine.render(<span />) })
    api.lister.mockResolvedValue(liste({ voxtral: false }))
    await ouvrir()
    await cliquer('Transcrire maintenant avec IA GECO')
    expect(api.transcrire).toHaveBeenCalledWith('e1')
  })

  it("en boucle : le dit, garde l'ancien texte et propose de la refaire", async () => {
    ia.destination = 'local'
    api.detail.mockResolvedValue({ ...FICHE, origine_texte: 'voxtral', transcription_en_boucle: true })
    await ouvrir()
    expect(hote.textContent).toContain('répéter le même passage')
    expect(hote.textContent).toContain('Bonjour à tous.')
    await cliquer("Refaire la transcription avec l'IA locale")
    expect(api.transcrire).toHaveBeenCalledWith('e1')
  })

  it('passages manquants : le dit et propose de la refaire', async () => {
    api.detail.mockResolvedValue({ ...FICHE, origine_texte: 'geco', transcription_a_trous: true })
    await ouvrir()
    expect(hote.textContent).toContain('Il manque des passages')
    expect(hote.textContent).not.toContain('répéter le même passage')
    expect(bouton('Refaire la transcription')).toBeTruthy()
  })

  it('en boucle : rien de tel sur une transcription normale', async () => {
    api.detail.mockResolvedValue(FICHE)
    await ouvrir()
    expect(bouton('Refaire la transcription')).toBeUndefined()
  })
})

describe('réglage', () => {
  beforeEach(() => {
    api.reglages.mockResolvedValue({ reglages: R, voxtral: true }); api.regler.mockResolvedValue({ reglages: R, voxtral: true })
    api.tester.mockResolvedValue({ ok: true, message: 'Connexion réussie', reglages: R, voxtral: true })
  })

  it('n\'envoie la clé que si elle est saisie, vide le champ, puis teste', async () => {
    await rendre(<PlaudReglages />)
    await cliquer('Enregistrer')
    expect(api.regler.mock.calls[0][0]).not.toHaveProperty('cle')
    const cle = hote.querySelector<HTMLInputElement>('input[type=password]')!
    await ecrire(cle, 'op_fictive')
    await cliquer('Enregistrer')
    expect(api.regler.mock.calls[1][0].cle).toBe('op_fictive')
    expect(cle.value).toBe('')
    expect(hote.querySelector('[role=status]')!.textContent).toBe('Connexion réussie')
  })

  it('adresse changée : la clé est redemandée', async () => {
    await rendre(<PlaudReglages />)
    await ecrire(hote.querySelector<HTMLInputElement>('input:not([type=password])')!, 'http://192.168.1.10:3002')
    expect(hote.textContent).toContain('ressaisis la clé')
    expect((bouton('Enregistrer') as HTMLButtonElement).disabled).toBe(true)
  })
})

it('durées lisibles', () => {
  expect([9_000, 754_000, 3_900_000].map(duree)).toEqual(['9 s', '12 min', '1 h 05'])
})
