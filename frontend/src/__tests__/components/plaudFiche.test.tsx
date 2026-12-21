/** Tests — fiche PLAUD : noms des interlocuteurs, synthèse, PDF. API simulée. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { api, ia, toasts } = vi.hoisted(() => ({
  ia: { destination: 'local' },
  api: { detail: vi.fn(), urlSon: (id: string) => `/api/son/${id}`, nommer: vi.fn(), synthetiser: vi.fn(), telechargerFiche: vi.fn(),
    creerTache: vi.fn(), ecarter: vi.fn(), publier: vi.fn(), relire: vi.fn(), transcrire: vi.fn() },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('../../api/plaud', () => ({ plaudApi: api }))
vi.mock('../../api', () => ({ extractApiError: (_e: unknown, d = 'erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))
vi.mock('../../stores/iaDestinationStore', () => ({ useIaDestinationStore: (f: (s: unknown) => unknown) => f(ia) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import FicheEnregistrement from '../../components/plaud/FicheEnregistrement'
import { nommerProse } from '../../components/plaud/locuteurs'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
beforeEach(() => { vi.resetAllMocks(); ia.destination = 'local'; hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = () => act(async () => {
  racine.render(<MemoryRouter><FicheEnregistrement id="e1" version="v" voxtral onFermer={() => {}} onChange={() => {}} /></MemoryRouter>)
})
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes(t))!
const cliquer = (t: string) => act(async () => { bouton(t).click() })
const ecrire = (el: HTMLInputElement, v: string) => act(async () => {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!.set!.call(el, v)
  el.dispatchEvent(new Event('input', { bubbles: true }))
})

const FICHE = {
  id: 'e1', titre: 'Bilan 2026', enregistre_le: '2026-12-18T11:13:00Z', duree_ms: 2_760_000, appareil: 'Note Pro', statut: 'transcrit',
  erreur: null, presente: true, document_id: 'd1', publie: true, actions_a_valider: 0, actions: [], resume: 'Participant 1 ouvre la séance.',
  points_cles: [], transcription: '[Participant 1] Bonjour.\n[Participant 2] Le CA fait 451 000 €.', origine_texte: 'openplaud', langue: 'fr',
  transcription_en_cours: false, synthese_en_cours: false, synthese_possible: true, synthese: null,
  locuteurs: [{ cle: 'Participant 1', nom: '', prises: 1 }, { cle: 'Participant 2', nom: 'Marie', prises: 1 }],
  passages: [{ cle: 'Participant 1', texte: 'Bonjour.' }, { cle: 'Participant 2', texte: 'Le CA fait 451 000 €.' }],
}
const SYNTHESE = {
  accroche: 'Bilan et forfaits.', accroche_verifiee: true, modele: 'ministral-3:14b', faite_le: '2026-12-21T10:00:00Z', depassee: false,
  indicateurs: [{ libelle: "Chiffre d'affaires", valeur: '451 000 €', detail: 'Geco et Geco Pro', renvois: [2], verifie: true },
    { libelle: 'Marge', valeur: '90 %', detail: '', renvois: [], verifie: false }],
  sections: [{ titre: 'Marges', points: [{ titre: 'Hausse', texte: 'Marie annonce une hausse.', renvois: [2], verifie: true }] }],
  decisions: [{ texte: 'Relever les forfaits en 2027.', renvois: [2], verifie: true }],
}

describe('interlocuteurs', () => {
  it('noms appliqués à la transcription et au résumé ; renommer envoie tous les champs', async () => {
    api.detail.mockResolvedValue(FICHE)
    api.nommer.mockResolvedValue({ ...FICHE, locuteurs: [{ cle: 'Participant 1', nom: 'Thomas', prises: 1 }, { cle: 'Participant 2', nom: 'Marie', prises: 1 }] })
    await rendre()
    expect(hote.textContent).toContain('Marie : Le CA fait')
    expect(hote.textContent).toContain('Participant 1 : Bonjour.')
    await cliquer('Nommer les interlocuteurs')
    await ecrire(hote.querySelector<HTMLInputElement>('input[aria-label="Nom pour Participant 1"]')!, 'Thomas')
    await cliquer('Enregistrer les noms')
    expect(api.nommer).toHaveBeenCalledWith('e1', { 'Participant 1': 'Thomas', 'Participant 2': 'Marie' })
    expect(hote.textContent).toContain('Thomas : Bonjour.')
    expect(hote.textContent).toContain('Thomas ouvre la séance.')
  })

  it('nommerProse ne touche pas « Participant 10 »', () => {
    expect(nommerProse('Participant 1, Participant 10 et Participant 2', { 'Participant 1': 'Léa' })).toBe('Léa, Participant 10 et Participant 2')
  })
})

describe('synthèse', () => {
  it('se demande au clic, dit qui la fait, et se relit pendant qu’elle tourne', async () => {
    api.detail.mockResolvedValueOnce(FICHE).mockResolvedValue({ ...FICHE, synthese_en_cours: true })
    api.synthetiser.mockResolvedValue('j1')
    await rendre()
    await cliquer("Créer la synthèse avec l'IA locale")
    expect(api.synthetiser).toHaveBeenCalledWith('e1')
    expect(hote.textContent).toContain('en cours…')
    expect(bouton('Créer la synthèse')).toBeUndefined()
  })

  it('affiche chiffres, thèmes, décisions avec les noms choisis, signale un chiffre douteux, renvoie au passage', async () => {
    api.detail.mockResolvedValue({ ...FICHE, synthese: SYNTHESE })
    await rendre()
    for (const t of ['451 000 €', 'Geco et Geco Pro', 'Marges', 'Relever les forfaits', 'Refaire la synthèse']) expect(hote.textContent).toContain(t)
    expect(hote.textContent).toContain('Marie annonce une hausse.')
    expect(hote.textContent).toContain('à vérifier')
    const passage = hote.querySelector<HTMLElement>('[data-passage="2"]')!
    passage.scrollIntoView = vi.fn()
    await act(async () => { hote.querySelector<HTMLButtonElement>('button[title="Passage 2 de la transcription"]')!.click() })
    expect(passage.scrollIntoView).toHaveBeenCalled()
    expect(document.activeElement).toBe(passage)
  })

  it('dépassée : le dit ; GECO : prévient que tout part', async () => {
    ia.destination = 'geco'
    api.detail.mockResolvedValue({ ...FICHE, synthese: { ...SYNTHESE, depassee: true } })
    await rendre()
    expect(hote.textContent).toContain('La transcription a changé depuis cette synthèse')
    expect(bouton('Refaire la synthèse avec IA GECO')).toBeTruthy()
  })

  it('pas assez de texte : pas de bouton', async () => {
    api.detail.mockResolvedValue({ ...FICHE, synthese_possible: false })
    await rendre()
    expect(bouton('Créer la synthèse')).toBeUndefined()
  })
})

describe('PDF', () => {
  it('télécharge la fiche sous le titre de la réunion', async () => {
    api.detail.mockResolvedValue(FICHE); api.telechargerFiche.mockResolvedValue(undefined)
    await rendre()
    await cliquer('PDF')
    expect(api.telechargerFiche).toHaveBeenCalledWith('e1', 'Bilan 2026')
  })
})
