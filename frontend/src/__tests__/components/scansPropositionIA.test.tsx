/**
 * Tests — boîte à scans avec la proposition de l'IA (plan scans, phase 5.4).
 * Rendu réel (createRoot + act), API simulée, données fictives. Rien ne se range sans un clic ; GECO
 * n'est proposé qu'à l'administrateur bouton GECO activé ; un scan sensible demande un second accord.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const prop = (champs: Record<string, unknown> = {}) => ({
  reconnaissance: { type: 'Facture', emetteur: 'Énergie fictive', objet: 'électricité', date: '2026-11-12' },
  profil_id: 'p1', profil_nom: 'Facture', destination: 'smb://nas/Documents/Factures/2026/Énergie',
  destination_rejetee: null, nom: '2026-11-12_Energie_facture.pdf', nom_par: 'ia', tags: ['énergie'],
  nouveau_profil: null, confiance: 0.9, raison: 'en-tête fictif', par: 'local', modele: 'llama3.1:latest',
  cree_le: '2026-11-25T10:00:00Z', pour_utilisateur_id: null, mots_cles: null, accord_mots_cles: true, ...champs,
})
const scan = (id: string, champs: Record<string, unknown> = {}) => ({
  id, statut: 'indexe', origine: 'boite', nb_pages: 1, erreur: null, reglages: {},
  created_at: '2026-11-25T09:00:00Z', range_at: null, profil_id: null, scanner_id: null,
  document: { id: `d-${id}`, nom: `${id}.pdf`, chemin: `smb://nas/Scans/${id}.pdf`, statut: 'enriched', categorie: null, tags: [], resume: '' },
  proposition: null, ...champs,
})

const api = vi.hoisted(() => ({
  inbox: vi.fn(),
  profils: vi.fn(),
  ranger: vi.fn(),
  proposerIA: vi.fn(),
  rangerSures: vi.fn(),
  retirer: vi.fn(),
}))
const confirmations = vi.hoisted(() => ({ messages: [] as string[], reponses: [] as boolean[] }))

vi.mock('../../api', () => ({
  scanApi: api,
  suivreJob: vi.fn(() => Promise.resolve({ statut: 'completed', resultat: { nom: 'x.pdf' } })),
  extractApiError: (e: unknown, d = 'Erreur') => ((e as { message?: string })?.message ?? d),
}))
// Objet STABLE, comme le vrai `useToast` : `charger` en dépend, un objet neuf à chaque rendu relancerait
// le chargement en boucle.
const toast = vi.hoisted(() => ({ success: () => {}, error: () => {}, info: () => {} }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({
  // Réponses dans l'ordre (`reponses`), « oui » par défaut ; chaque message est noté.
  confirmerTexte: vi.fn((m: string) => {
    confirmations.messages.push(m)
    return Promise.resolve(confirmations.reponses.length ? confirmations.reponses.shift() as boolean : true)
  }),
}))
vi.mock('../../components/ged/ScanModal', () => ({ default: () => null }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import ScansPage, { PAGE_AIDE_SCANS } from '../../pages/ScansPage'
import { useAuthStore } from '../../stores/authStore'
import { useIaDestinationStore } from '../../stores/iaDestinationStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root

// Laisse se résoudre les appels simulés (Promise.all du chargement, puis les mises à jour d'état).
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
async function rendre() {
  await act(async () => { racine.render(<MemoryRouter><ScansPage /></MemoryRouter>) })
  await attendre(); await attendre()
}
const boutons = (texte: string) => Array.from(hote.querySelectorAll('button')).filter(b => (b.textContent ?? '').includes(texte))
async function cliquer(el: Element | undefined) {
  expect(el).toBeTruthy()
  await act(async () => { (el as HTMLElement).click() })
  await attendre(); await attendre()
}
function adminGeco(role: 'admin' | 'utilisateur', destination: 'local' | 'geco') {
  useAuthStore.setState({ authActive: true, utilisateur: { role } as never })
  useIaDestinationStore.setState({ destination } as never)
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(api).forEach(f => f.mockReset())
  confirmations.messages = []
  confirmations.reponses = []
  api.profils.mockResolvedValue([{ id: 'p1', nom: 'Facture', icone: null, destination: 'smb://nas/Documents/Factures/{annee}', tags: [],
    mots_cles: [], modele_nom: null, reglages: {}, scanner_id: null, classement: 'ia_confirme', position: 0, actif: true }])
  api.ranger.mockResolvedValue({ scan_id: 'a', job_id: 'j1' })
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
  useAuthStore.setState({ authActive: false, utilisateur: null })
  useIaDestinationStore.setState({ destination: 'local' } as never)
})

describe('Boîte à scans — proposition de l’IA', () => {
  it('affiche le nom et le dossier proposés ; « Confirmer » range avec ce nom et ce dossier', async () => {
    api.inbox.mockResolvedValue({ scans: [scan('a', { proposition_ia: { local: prop() }, proposition_sure: true })],
      nouveaux: 0, boite_chemin: 'smb://nas/Scans', seuil_sure: 0.8 })
    await rendre()
    expect(hote.textContent).toContain('Facture · Énergie fictive · 12/11/2026 · électricité')
    expect(hote.textContent).toContain('Documents/Factures/2026/Énergie')
    expect(hote.textContent).toContain('2026-11-12_Energie_facture.pdf')
    expect(api.ranger).not.toHaveBeenCalled()                       // rien sans clic
    await cliquer(boutons('Confirmer')[0])
    expect(api.ranger).toHaveBeenCalledWith('a', { profil_id: 'p1', nom: '2026-11-12_Energie_facture.pdf',
      dossier: 'smb://nas/Documents/Factures/2026/Énergie' })
  })

  it('« Valider les propositions sûres » ne compte que les sûres, et demande confirmation', async () => {
    api.inbox.mockResolvedValue({ scans: [
      scan('a', { proposition_ia: { local: prop() }, proposition_sure: true }),
      scan('b', { proposition_ia: { local: prop({ confiance: 0.4 }) }, proposition_sure: false }),
    ], nouveaux: 0, boite_chemin: '', seuil_sure: 0.8 })
    api.rangerSures.mockResolvedValue({ jobs: [{ scan_id: 'a', job_id: 'j1' }], ignores: 0 })
    await rendre()
    const bouton = boutons('Valider les propositions sûres (1)')[0]
    confirmations.reponses = [false]
    await cliquer(bouton)
    expect(api.rangerSures).not.toHaveBeenCalled()
    await cliquer(bouton)
    expect(api.rangerSures).toHaveBeenCalledWith(['a'])
  })

  it('« Modifier » pré-remplit la saisie à la main avec la proposition', async () => {
    api.inbox.mockResolvedValue({ scans: [scan('a', { proposition_ia: { local: prop() } })], nouveaux: 0, boite_chemin: '' })
    await rendre()
    await cliquer(boutons('Modifier')[0])
    const dossier = hote.querySelector('input[aria-label="Dossier de rangement"]') as HTMLInputElement
    const nom = hote.querySelector('input[aria-label="Nom du fichier"]') as HTMLInputElement
    expect(dossier.value).toBe('smb://nas/Documents/Factures/2026/Énergie')
    expect(nom.value).toBe('2026-11-12_Energie_facture.pdf')
  })

  it('pas de bouton GECO pour un utilisateur', async () => {
    api.inbox.mockResolvedValue({ scans: [scan('a', { proposition_ia: { local: prop() } })], nouveaux: 0, boite_chemin: '' })
    adminGeco('utilisateur', 'geco')
    await rendre()
    expect(boutons("Demander l'avis de GECO")).toHaveLength(0)
  })

  it('pas de bouton GECO pour un administrateur bouton sur LOCAL', async () => {
    api.inbox.mockResolvedValue({ scans: [scan('a', { proposition_ia: { local: prop() } })], nouveaux: 0, boite_chemin: '' })
    adminGeco('admin', 'local')
    await rendre()
    expect(boutons("Demander l'avis de GECO")).toHaveLength(0)
  })

  it('GECO sur un scan sensible : premier accord, avertissement du serveur, second accord, puis envoi', async () => {
    api.inbox.mockResolvedValue({ scans: [scan('a', { proposition_ia: { local: prop() } })], nouveaux: 0, boite_chemin: '' })
    adminGeco('admin', 'geco')
    api.proposerIA
      .mockRejectedValueOnce({ response: { status: 409, data: { detail: { code: 'consentement_requis', message: 'Scan « santé » (fictif)' } } } })
      .mockResolvedValueOnce({ scan_id: 'a', par: 'geco', proposition: prop({ par: 'geco' }), sensible: true })
    await rendre()
    await cliquer(boutons("Demander l'avis de GECO")[0])
    expect(confirmations.messages[0]).toContain('hors de votre réseau')
    expect(confirmations.messages[1]).toContain('Scan « santé » (fictif)')
    expect(api.proposerIA).toHaveBeenNthCalledWith(1, 'a', { destination: 'geco' })
    expect(api.proposerIA).toHaveBeenNthCalledWith(2, 'a', { destination: 'geco', consentement: true })
  })

  it('GECO : refus au premier accord = aucun appel ; refus au second = un seul appel, sans consentement', async () => {
    api.inbox.mockResolvedValue({ scans: [scan('a', { proposition_ia: { local: prop() } })], nouveaux: 0, boite_chemin: '' })
    adminGeco('admin', 'geco')
    await rendre()
    confirmations.reponses = [false]
    await cliquer(boutons("Demander l'avis de GECO")[0])
    expect(api.proposerIA).not.toHaveBeenCalled()

    api.proposerIA.mockRejectedValueOnce({ response: { status: 409, data: { detail: { code: 'consentement_requis', message: 'sensible' } } } })
    confirmations.reponses = [true, false]
    await cliquer(boutons("Demander l'avis de GECO")[0])
    expect(api.proposerIA).toHaveBeenCalledTimes(1)
    expect(api.proposerIA).toHaveBeenCalledWith('a', { destination: 'geco' })
  })

  it('suggestion de profil : lien « Créer ce profil », rien n’est créé', async () => {
    api.inbox.mockResolvedValue({ scans: [scan('a', { proposition_ia: { local: prop({
      profil_id: null, profil_nom: null, destination: null,
      nouveau_profil: { nom: 'Administratif', destination: 'Documents/Administratif/{annee}' } }) } })],
      nouveaux: 0, boite_chemin: '' })
    await rendre()
    const lien = Array.from(hote.querySelectorAll('a')).find(a => a.textContent === 'Créer ce profil')
    expect(lien?.getAttribute('href')).toContain('nouveauProfil=Administratif')
    expect(hote.textContent).toContain('à classer à la main')
    expect(hote.textContent).not.toContain('confiance')
  })

  it('lien « Comment ça marche ? » vers la page d’aide du wiki, seulement si le wiki est connu', async () => {
    api.inbox.mockResolvedValue({ scans: [], nouveaux: 0, boite_chemin: '' })
    await rendre()
    expect(Array.from(hote.querySelectorAll('a')).some(a => a.textContent === 'Comment ça marche ?')).toBe(false)
    act(() => racine.unmount()); racine = createRoot(hote)
    useAuthStore.setState({ wikiUrl: 'https://wiki.example.test/' } as never)
    await rendre()
    const lien = Array.from(hote.querySelectorAll('a')).find(a => a.textContent === 'Comment ça marche ?')
    expect(decodeURIComponent(lien?.getAttribute('href') ?? '')).toContain(`"${PAGE_AIDE_SCANS}"`)
    useAuthStore.setState({ wikiUrl: null } as never)
  })

  it('re-scan probable : bandeau avec le document déjà présent et le lien pour le voir', async () => {
    api.inbox.mockResolvedValue({ scans: [scan('a', { proposition_ia: { local: prop(),
      doublon: { document_id: 'd-ancien', nom: 'facture-origine.pdf', chemin: 'smb://nas/Documents/Factures/2026/x.pdf', similarite: 0.91 } } })],
      nouveaux: 0, boite_chemin: '' })
    await rendre()
    const bandeau = hote.querySelector('[role="status"]')
    expect(bandeau?.textContent).toContain('déjà présent')
    expect(bandeau?.textContent).toContain('91 %')
    expect(bandeau?.textContent).toContain('facture-origine.pdf')
    expect(bandeau?.querySelector('a')?.getAttribute('href')).toBe('/ged?doc=d-ancien')
    expect(api.retirer).not.toHaveBeenCalled()                      // rien n'est retiré tout seul
  })

  it('sans proposition de l’IA : message d’attente et saisie à la main', async () => {
    api.inbox.mockResolvedValue({ scans: [scan('a')], nouveaux: 0, boite_chemin: '' })
    await rendre()
    expect(hote.textContent).toContain("L'IA locale lit ce scan")
    expect(hote.querySelector('select[aria-label="Profil de rangement"]')).toBeTruthy()
  })
})
