/**
 * Tests — pièces jointes à ranger (plan mails-tri-pj, M5). Rendu réel, API simulée, données fictives.
 * Rien n'est rangé sans un clic ; « Autre dossier… » choisit dans la liste fermée ; une copie exacte est liée.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({
  pieces: vi.fn(), destinationsPieces: vi.fn(), rangerPiece: vi.fn(), rangerPiecesSures: vi.fn(),
  ignorerPiece: vi.fn(), reproposerPiece: vi.fn(),
}))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
const confirmer = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: confirmer }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import PiecesARanger, { CartePiece, enAttente } from '../../components/mails/PiecesMail'
import type { MailPiece } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const piece = (champs: Partial<MailPiece> = {}): MailPiece => ({
  id: 'p1', compte_id: 'c1', mail_id: 'm1', nom: 'facture.pdf', type: 'application/pdf', taille: 80_000,
  expediteur: 'EDF', objet: 'Votre facture', date_mail: null, statut: 'a_ranger', erreur: null,
  document_id: null, chemin: null, range_le: null, sure: true,
  proposition: { profil_id: 'pf1', profil_nom: 'Facture', destination: 'smb://nas/Factures/2026/Énergie',
    nom: '2026-11-12_EDF_facture.pdf', tags: ['edf'], confiance: 0.92, raison: 'en-tête EDF' },
  ...champs,
})

let hote: HTMLDivElement
let racine: Root
const bouton = (texte: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === texte)

async function rendre(p: MailPiece) {
  const onChange = vi.fn()
  await act(async () => { racine.render(<MemoryRouter><CartePiece key={p.id + p.statut} piece={p} onChange={onChange} /></MemoryRouter>) })
  return onChange
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(api).forEach(f => f.mockReset())
  toast.success.mockReset(); toast.error.mockReset(); confirmer.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('CartePiece', () => {
  it('montre la proposition et ne range qu’au clic', async () => {
    api.rangerPiece.mockResolvedValue({ piece_id: 'p1', job_id: 'j1' })
    const onChange = await rendre(piece())
    expect(hote.textContent).toContain('smb://nas/Factures/2026/Énergie')
    expect(hote.textContent).toContain('2026-11-12_EDF_facture.pdf')
    expect(hote.textContent).toContain('92 %')
    expect(api.rangerPiece).not.toHaveBeenCalled()
    await act(async () => { bouton('Ranger')!.click() })
    expect(api.rangerPiece).toHaveBeenCalledWith('p1')
    expect(onChange).toHaveBeenCalled()
  })

  it('« Autre dossier… » choisit un profil et un dossier de la liste fermée', async () => {
    api.destinationsPieces.mockResolvedValue([
      { id: 'pf1', nom: 'Facture', dossiers: ['smb://nas/Factures/2026', 'smb://nas/Factures/2026/Téléphone'] },
    ])
    api.rangerPiece.mockResolvedValue({ piece_id: 'p1', job_id: 'j1' })
    await rendre(piece({ proposition: { profil_id: 'pf1', destination: 'smb://nas/Factures/2026', nom: null } }))
    await act(async () => { bouton('Autre dossier…')!.click() })
    const selects = hote.querySelectorAll('select')
    expect(Array.from(selects[1].options).map(o => o.value))
      .toEqual(['smb://nas/Factures/2026', 'smb://nas/Factures/2026/Téléphone'])
    await act(async () => {
      selects[1].value = 'smb://nas/Factures/2026/Téléphone'
      selects[1].dispatchEvent(new Event('change', { bubbles: true }))
    })
    await act(async () => { bouton('Ranger ici')!.click() })
    expect(api.rangerPiece).toHaveBeenCalledWith('p1',
      { profil_id: 'pf1', dossier: 'smb://nas/Factures/2026/Téléphone', nom: undefined })
  })

  it('une copie exacte se lie à sa fiche ; une pièce refusée ne se range pas', async () => {
    api.rangerPiece.mockResolvedValue({ piece_id: 'p1', job_id: 'j1' })
    await rendre(piece({ proposition: { deja: { document_id: 'd1', nom: 'f.pdf', chemin: 'smb://nas/f.pdf' } } }))
    expect(hote.textContent).toContain('Déjà dans la GED')
    expect(bouton('Ranger')).toBeUndefined()
    await act(async () => { bouton('Lier à la fiche')!.click() })
    expect(api.rangerPiece).toHaveBeenCalledWith('p1')

    await rendre(piece({ statut: 'refuse', erreur: "Menace détectée par l'antivirus : Eicar", sure: false }))
    expect(hote.textContent).toContain('Eicar')
    expect(bouton('Ranger')).toBeUndefined()
    expect(bouton('Autre dossier…')).toBeUndefined()
  })
})

describe('PiecesARanger', () => {
  it('« Valider les PJ sûres » ne range que les sûres, après confirmation', async () => {
    api.pieces.mockResolvedValue({ pieces: [piece(), piece({ id: 'p2', nom: 'annexe.pdf', sure: false })], seuil: 0.8, sures: 1 })
    api.rangerPiecesSures.mockResolvedValue({ jobs: [{ piece_id: 'p1', job_id: 'j1' }], ignorees: 0 })
    confirmer.mockResolvedValueOnce(false).mockResolvedValueOnce(true)
    await act(async () => {
      racine.render(<MemoryRouter><PiecesARanger onChange={vi.fn()} onFermer={vi.fn()} /></MemoryRouter>)
    })
    expect(hote.textContent).toContain('annexe.pdf')
    await act(async () => { bouton('Valider les PJ sûres (1)')!.click() })
    expect(api.rangerPiecesSures).not.toHaveBeenCalled()
    await act(async () => { bouton('Valider les PJ sûres (1)')!.click() })
    expect(api.rangerPiecesSures).toHaveBeenCalledWith(['p1'])
  })

  it('enAttente : une proposition ou un rangement en route', () => {
    expect(enAttente([piece()])).toBe(false)
    expect(enAttente([piece(), piece({ statut: 'en_cours' })])).toBe(true)
    expect(enAttente([piece({ statut: 'a_proposer' })])).toBe(true)
  })
})
