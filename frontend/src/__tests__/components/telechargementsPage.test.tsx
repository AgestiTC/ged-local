/** Tests — page Téléchargements (SeedMover, lecture) : non réglé, état lu, panne qui garde la dernière lecture. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { lire, actions, toasts, conf } = vi.hoisted(() => ({
  lire: vi.fn(),
  actions: { pause: vi.fn(), annuler: vi.fn(), activer: vi.fn(), essai: vi.fn(), lancer: vi.fn() },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
  conf: { confirmerTexte: vi.fn() },
}))
vi.mock('../../api/telechargements', () => ({ lireEtatTelechargements: lire, seedmoverActions: actions }))
vi.mock('../../api', () => ({ extractApiError: (_e: unknown, d = 'erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))
vi.mock('../../components/common/Confirmation', () => conf)
vi.mock('../../stores/iaDestinationStore', () => ({ useIaDestinationStore: (f: (s: unknown) => unknown) => f({ destination: 'local' }) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import TelechargementsPage, { pourcentage, quand } from '../../pages/TelechargementsPage'
import type { Transfert } from '../../api/telechargements'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
beforeEach(() => { vi.resetAllMocks(); hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })
const rendre = () => act(async () => { racine.render(<MemoryRouter><TelechargementsPage /></MemoryRouter>) })

const T: Transfert = { id: 7, nom: 'Film fictif', statut: 'running', source: 'Seedbox', destination: 'NAS', chemin_destination: '/Films',
  octets_faits: 50, octets_total: 200, mis_en_file: '2026-12-16 10:00:00', debut: null, fin: null, erreur: null }
const ETAT = { reglee: true, url: 'http://192.168.0.10:8780', version: '0.10.0', erreur: null, en_pause: false, file: [T],
  historique: [{ ...T, id: 6, statut: 'error', erreur: 'disque plein', fin: '2026-12-15 22:05:00' }],
  regles: [{ id: 1, nom: 'Films', active: true, source: 'Seedbox › films', filtre: '.*', destination: 'NAS › /Films', si_existe: 'skip', deja_vus: 3 }],
  connexions: [{ id: 'sb', nom: 'Seedbox', type: 'sftp', lecture_seule: true }] }

describe('page Téléchargements', () => {
  it('non réglé : renvoie vers les Paramètres', async () => {
    lire.mockResolvedValue({ reglee: false })
    await rendre()
    expect(hote.textContent).toContain("SeedMover n'est pas encore réglé")
    expect(hote.querySelector('a[href="/settings?section=set-telechargements"]')).not.toBeNull()
  })

  it('affiche la file, la progression, l\'échec et la règle', async () => {
    lire.mockResolvedValue(ETAT)
    await rendre()
    expect(hote.querySelector('[role=progressbar]')!.getAttribute('aria-valuenow')).toBe('25')
    expect(hote.textContent).toContain('disque plein')
    expect(hote.textContent).toContain('3 éléments déjà récupérés')
    expect(hote.querySelector('a[href="http://192.168.0.10:8780"]')).not.toBeNull()
  })

  it('panne de SeedMover : message, et la dernière lecture reste', async () => {
    vi.useFakeTimers()
    try {
      lire.mockResolvedValueOnce(ETAT).mockResolvedValue({ reglee: true, url: ETAT.url, erreur: 'SeedMover : base verrouillée' })
      await rendre()
      await act(async () => { await vi.advanceTimersByTimeAsync(6000) })   // transfert en cours : relu toutes les 5 s
      expect(lire).toHaveBeenCalledTimes(2)
      expect(hote.textContent).toContain('base verrouillée')
      expect(hote.textContent).toContain('dernière lecture affichée')
      expect(hote.textContent).toContain('Film fictif')
    } finally { vi.useRealTimers() }
  })
})

describe('actions', () => {
  const bouton = (t: string) => Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes(t)) as HTMLButtonElement
  beforeEach(() => { lire.mockResolvedValue(ETAT) })

  it('met la file en pause', async () => {
    actions.pause.mockResolvedValue({ en_pause: true })
    await rendre()
    await act(async () => { bouton('Mettre en pause').click() })
    expect(actions.pause).toHaveBeenCalledWith(true)
    expect(toasts.success).toHaveBeenCalledWith('File en pause')
  })

  it('annule un transfert seulement après confirmation', async () => {
    conf.confirmerTexte.mockResolvedValueOnce(false).mockResolvedValueOnce(true)
    actions.annuler.mockResolvedValue({ id: 7, statut: 'cancelled' })
    await rendre()
    const x = hote.querySelector<HTMLButtonElement>('button[aria-label="Annuler Film fictif"]')!
    await act(async () => { x.click() })
    expect(actions.annuler).not.toHaveBeenCalled()
    await act(async () => { x.click() })
    expect(actions.annuler).toHaveBeenCalledWith(7)
  })

  it('essai à blanc : rien ne part avant la confirmation de sortie internet', async () => {
    actions.essai.mockResolvedValue({ erreur: null, elements: [{ nom: 'Nouveau film', taille: 10, destination: '/Films/Nouveau', rangement_par_defaut: false }] })
    await rendre()
    await act(async () => { bouton('Essai à blanc').click() })
    expect(actions.essai).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('SeedMover va lister la seedbox')
    await act(async () => { await new Promise(r => setTimeout(r, 350)) })
    await act(async () => { bouton('Annuler').click() })
    expect(actions.essai).not.toHaveBeenCalled()
    await act(async () => { bouton('Essai à blanc').click() })
    await act(async () => { await new Promise(r => setTimeout(r, 350)) })   // clics ignorés juste après l'ouverture
    await act(async () => { bouton('Continuer').click() })
    expect(actions.essai).toHaveBeenCalledWith(1)
    expect(hote.textContent).toContain('Nouveau film')
  })

  it('lancer maintenant : bilan lisible', async () => {
    actions.lancer.mockResolvedValue({ trouves: 3, ajoutes: 1, deja_vus: 2, deja_presents: 0, erreurs: [] })
    await rendre()
    await act(async () => { bouton('Lancer maintenant').click() })
    await act(async () => { await new Promise(r => setTimeout(r, 350)) })
    await act(async () => { bouton('Continuer').click() })
    expect(toasts.success).toHaveBeenCalledWith('1 ajouté à la file sur 3 trouvés (2 déjà récupérés)')
  })
})

it('pourcentage et date lisibles', () => {
  expect(pourcentage(T)).toBe(25)
  expect(pourcentage({ ...T, octets_total: 0 })).toBeNull()
  expect(quand('2026-12-16 10:01:00')).toBe('16/12 10:01')
})
