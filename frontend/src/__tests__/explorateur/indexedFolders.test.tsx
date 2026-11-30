/**
 * Tests — Sources › dossiers indexés dans l'explorateur (plan explorateur, étape 4). API simulée, données fictives.
 * Descente dans l'arbre, sélection multiple, sous-dossiers « compris dans la sélection », confirmation avant
 * retrait, même API de désindexation (dossiers de tête seulement : le serveur retire tout ce qui est dessous).
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ indexed: vi.fn(), deindex: vi.fn(), syncDossiers: vi.fn(), reglerSyncDossier: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ sourcesApi: api }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../hooks/useDossiersSurveilles', () => ({
  RepereSurveille: () => null, libelleFrequence: (m: number) => `${m} min`, phraseFrequence: (m: number) => `toutes les ${m} min`,
  rafraichirDossiersSurveilles: vi.fn(), useDossiersSurveilles: () => ({ surveillance: () => null }),
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import IndexedFolders, { ancetreCoche, dossiersDeTete, indexerArbre } from '../../components/ged/IndexedFolders'
import type { IndexedNode, Source } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const n = (chemin: string, nb: number, enfants: IndexedNode[] = []): IndexedNode => ({ chemin, nom: chemin.split('/').pop()!, nb, enfants })
const ARBRE = [
  n('smb://nas/home', 10, [n('smb://nas/home/Factures', 7, [n('smb://nas/home/Factures/2025', 4)]), n('smb://nas/home/Photos', 3)]),
  n('smb://nas/media', 2),
]
const SOURCE = { id: 's1', libelle: 'NAS-MATO' } as Source

describe('règles pures', () => {
  const { parents } = indexerArbre(ARBRE)
  it('un sous-dossier part avec un ancêtre coché', () => {
    expect(ancetreCoche('smb://nas/home/Factures/2025', parents, new Set(['smb://nas/home']))).toBe('smb://nas/home')
    expect(ancetreCoche('smb://nas/home', parents, new Set(['smb://nas/home']))).toBeNull()
  })
  it('seuls les dossiers de tête sont envoyés', () => {
    expect(dossiersDeTete(new Set(['smb://nas/home', 'smb://nas/home/Photos', 'smb://nas/media']), parents).sort())
      .toEqual(['smb://nas/home', 'smb://nas/media'])
  })
})

describe('IndexedFolders', () => {
  let hote: HTMLDivElement
  let racine: Root
  const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === t)
  const caseDe = (nom: string) => hote.querySelector(`[aria-label="Cocher ${nom}"]`) as HTMLInputElement | null

  beforeEach(() => {
    hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
    Object.values(api).forEach(f => f.mockReset()); toast.success.mockReset()
    api.indexed.mockResolvedValue({ racine: 'smb://nas', nb_documents: 12, arbre: ARBRE })
    api.syncDossiers.mockResolvedValue({ defaut_minutes: 0, dossiers: [] })
    api.deindex.mockResolvedValue({ retires: 10 })
  })
  afterEach(() => { act(() => racine.unmount()); hote.remove() })

  it('descend, montre ce qui est compris dans la sélection, confirme, désindexe les dossiers de tête', async () => {
    await act(async () => { racine.render(<IndexedFolders source={SOURCE} onClose={() => {}} />) })
    expect(hote.textContent).toContain('83 %')                    // home : 10 documents sur 12
    await act(async () => { caseDe('home')!.click() })
    await act(async () => { bouton('home')!.click() })                  // on descend dans home
    expect(hote.querySelector('[aria-current="page"]')?.textContent).toBe('home')
    expect(caseDe('Factures')).toBeNull()                               // compris dans la sélection : pas de case
    expect(hote.textContent).toContain('compris dans la sélection')
    await act(async () => { bouton('NAS-MATO')!.click() })              // retour à la racine par le fil d'Ariane
    await act(async () => { caseDe('media')!.click() })
    await act(async () => { bouton("Retirer de l'index (2)")!.click() })
    expect(api.deindex).not.toHaveBeenCalled()                          // rien sans confirmation
    expect(hote.textContent).toContain('environ 12 document(s)')
    const dialogue = hote.querySelector('[role="dialog"]')!
    await act(async () => { Array.from(dialogue.querySelectorAll('button')).find(b => b.textContent?.trim() === 'Retirer')!.click() })
    expect(api.deindex).toHaveBeenCalledWith('s1', expect.arrayContaining(['smb://nas/home', 'smb://nas/media']))
    expect(api.deindex.mock.calls[0][1]).toHaveLength(2)
    expect(toast.success).toHaveBeenCalledWith("10 document(s) retiré(s) de l'index")
  })
})
