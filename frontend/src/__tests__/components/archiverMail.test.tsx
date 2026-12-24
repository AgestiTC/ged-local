/**
 * Tests — « Archiver dans la GED » un mail (plan mails-ecrire-boite, étape 2) : dossier proposé (B7) et nom
 * modifiable, « Autre dossier… » dans les profils de rangement, rien d'écrit sans clic, déjà archivé, état sous le
 * mail et annulation (quarantaine). API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({
  archivage: vi.fn(), archiver: vi.fn(), annulerArchive: vi.fn(), destinationsPieces: vi.fn(),
}))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
const confirmer = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (e: unknown, d = 'Erreur') => (e as Error)?.message ?? d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: confirmer }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import ArchiverMail, { ArchiveDuMail } from '../../components/mails/ArchiverMail'
import type { MailArchive, MailResume } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const MAIL = { id: 'm1', objet: 'Votre facture', expediteur: 'factures@edf.test', expediteur_nom: 'EDF' } as MailResume
let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const bouton = (texte: string) => [...hote.querySelectorAll('button')].find(b => b.textContent?.includes(texte)) as HTMLButtonElement
const champ = (aria: string) => hote.querySelector(`[aria-label="${aria}"]`) as HTMLInputElement

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(api).forEach(f => f.mockReset())
  Object.values(toast).forEach(f => f.mockReset())
  confirmer.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = async (onDemande = vi.fn(), onFermer = vi.fn()) => {
  await act(async () => {
    racine.render(<MemoryRouter><ArchiverMail mail={MAIL} onFermer={onFermer} onDemande={onDemande} /></MemoryRouter>)
  })
  await attendre()
  return { onDemande, onFermer }
}

describe('ArchiverMail', () => {
  it('dossier proposé à côté des pièces jointes, nom modifiable, rien d’écrit avant le clic', async () => {
    api.archivage.mockResolvedValue({ archive: null, dossier_propose: 'smb://nas/Documents/Factures/2026', origine: 'pieces',
      nom_propose: '2026-11-27_EDF_Votre facture.eml', racine_reglee: false })
    api.archiver.mockResolvedValue({ archive: { id: 'a1', statut: 'en_cours' }, job_id: 'j1' })
    const { onDemande, onFermer } = await rendre()
    expect(api.archivage).toHaveBeenCalledWith('m1')
    expect(hote.textContent).toContain('à côté des pièces jointes')
    expect(hote.textContent).toContain('smb://nas/Documents/Factures/2026')
    expect(champ('Nom du fichier').value).toBe('2026-11-27_EDF_Votre facture.eml')
    expect(api.archiver).not.toHaveBeenCalled()
    expect(api.destinationsPieces).not.toHaveBeenCalled()

    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    await act(async () => {
      setter.call(champ('Nom du fichier'), 'facture EDF novembre.eml')
      champ('Nom du fichier').dispatchEvent(new Event('input', { bubbles: true }))
    })
    await act(async () => { bouton('Archiver').click() })
    await attendre()
    expect(api.archiver).toHaveBeenCalledWith('m1', { nom: 'facture EDF novembre.eml' })
    expect(toast.success).toHaveBeenCalled()
    expect(onDemande).toHaveBeenCalled()
    expect(onFermer).toHaveBeenCalled()
  })

  it('sans dossier proposé : « Autre dossier… » s’ouvre seul, profil + dossier envoyés', async () => {
    api.archivage.mockResolvedValue({ archive: null, dossier_propose: null, origine: 'aucun', nom_propose: 'x.eml', racine_reglee: false })
    api.destinationsPieces.mockResolvedValue([{ id: 'p1', nom: 'Facture', dossiers: ['smb://nas/Documents/Factures', 'smb://nas/Documents/Factures/2026'] }])
    api.archiver.mockResolvedValue({ archive: { id: 'a1', statut: 'en_cours' }, job_id: 'j1' })
    await rendre()
    expect(hote.textContent).toContain('Aucun dossier proposé')
    expect(api.destinationsPieces).toHaveBeenCalled()
    const dossier = champ('Dossier') as unknown as HTMLSelectElement
    expect(dossier.value).toBe('smb://nas/Documents/Factures')
    await act(async () => {
      dossier.value = 'smb://nas/Documents/Factures/2026'
      dossier.dispatchEvent(new Event('change', { bubbles: true }))
    })
    await act(async () => { bouton('Archiver').click() })
    await attendre()
    expect(api.archiver).toHaveBeenCalledWith('m1', { profil_id: 'p1', dossier: 'smb://nas/Documents/Factures/2026', nom: 'x.eml' })
  })

  it('déjà archivé : on le dit, pas de bouton', async () => {
    api.archivage.mockResolvedValue({ archive: { id: 'a1', statut: 'archive', chemin: 'smb://nas/x.eml' }, dossier_propose: 'smb://nas/Archives/Mails/Factures/2026',
      origine: 'racine', nom_propose: 'x.eml', racine_reglee: true })
    await rendre()
    expect(hote.textContent).toContain('déjà archivé')
    expect(bouton('Archiver')).toBeUndefined()
  })

  it('refus du serveur : le motif, la fenêtre reste', async () => {
    api.archivage.mockResolvedValue({ archive: null, dossier_propose: 'smb://nas/A', origine: 'racine', nom_propose: 'x.eml', racine_reglee: true })
    api.archiver.mockRejectedValue(new Error('Ce dossier n’est ni à côté des pièces jointes…'))
    const { onFermer } = await rendre()
    await act(async () => { bouton('Archiver').click() })
    await attendre()
    expect(toast.error).toHaveBeenCalled()
    expect(onFermer).not.toHaveBeenCalled()
  })
})

describe('ArchiveDuMail', () => {
  const rendreEtat = async (archive: MailArchive | null, onChange = vi.fn()) => {
    await act(async () => { racine.render(<MemoryRouter><ArchiveDuMail archive={archive} onChange={onChange} /></MemoryRouter>) })
    return onChange
  }
  const base = { id: 'a1', mail_id: 'm1', dossier: 'smb://nas/A', nom: 'x.eml', erreur: null, archive_le: null } as const

  it('rien sans archive ; en cours ; en erreur avec le motif', async () => {
    await rendreEtat(null)
    expect(hote.textContent).toBe('')
    await rendreEtat({ ...base, statut: 'en_cours', chemin: null, document_id: null })
    expect(hote.textContent).toContain('en cours')
    await rendreEtat({ ...base, statut: 'erreur', chemin: null, document_id: null, erreur: 'Menace détectée par l’antivirus : Eicar' })
    expect(hote.textContent).toContain('Eicar')
  })

  it('archivé : lien vers la fiche, « Annuler » après confirmation', async () => {
    api.annulerArchive.mockResolvedValue({ archive: { ...base, statut: 'annule' } })
    confirmer.mockResolvedValue(false)
    const onChange = await rendreEtat({ ...base, statut: 'archive', chemin: 'smb://nas/A/x.eml', document_id: 'd1' })
    expect(hote.querySelector('a')?.getAttribute('href')).toBe('/ged?doc=d1')
    await act(async () => { bouton('Annuler').click() })
    await attendre()
    expect(confirmer).toHaveBeenCalled()
    expect(api.annulerArchive).not.toHaveBeenCalled()
    confirmer.mockResolvedValue(true)
    await act(async () => { bouton('Annuler').click() })
    await attendre()
    expect(api.annulerArchive).toHaveBeenCalledWith('a1')
    expect(onChange).toHaveBeenCalled()
  })
})
