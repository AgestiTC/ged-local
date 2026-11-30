/**
 * Tests — GED › vue « Dossiers » (plan explorateur, étape 3). Rendu réel, API simulée, données fictives.
 * Le premier emplacement s'ouvre, un dossier se descend (URL mise à jour), un fichier ouvre sa fiche ;
 * l'état se lit en mots, jamais par la couleur seule.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ emplacementsGed: vi.fn(), dossierGed: vi.fn() }))
vi.mock('../../api', () => ({ documentsApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter, useLocation } from 'react-router-dom'
import DossiersGED, { emplacementDe, etatLigne, lignesNiveau } from '../../components/ged/DossiersGED'
import type { NiveauGED } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const NAS = 'smb://10.0.0.1'
const compteurs = (documents: number, extra: Partial<{ sans_texte: number; en_cours: number; erreurs: number }> = {}) =>
  ({ documents, sans_texte: 0, en_cours: 0, erreurs: 0, ...extra })
const niveau = (chemin: string, fil: string[], dossiers: { nom: string; documents: number }[], fichiers: { id: string; nom: string }[]): NiveauGED => ({
  chemin,
  fil: fil.map((libelle, i) => ({ libelle, chemin: i === 0 ? NAS : `${NAS}/${fil.slice(1, i + 1).join('/')}` })),
  totaux: { ...compteurs(dossiers.reduce((s, d) => s + d.documents, 0) + fichiers.length), dossiers: dossiers.length, fichiers: fichiers.length },
  dossiers: dossiers.map(d => ({ ...compteurs(d.documents), nom: d.nom, chemin: `${chemin}/${d.nom}` })),
  fichiers: fichiers.map(f => ({ ...f, chemin: `${chemin}/${f.nom}`, statut: 'enriched', extension: 'pdf', exploitable: true })),
  reste_fichiers: 0,
})

describe('règles pures', () => {
  it('état d’un dossier et d’un fichier, en mots', () => {
    expect(etatLigne({ est_dossier: true, ...compteurs(4, { erreurs: 2 }) }).texte).toBe('2 en erreur')
    expect(etatLigne({ est_dossier: true, ...compteurs(4, { en_cours: 1 }) }).texte).toBe('1 en cours')
    expect(etatLigne({ est_dossier: true, ...compteurs(3, { sans_texte: 3 }) }).texte).toBe('sans texte')
    expect(etatLigne({ est_dossier: true, ...compteurs(3) })).toEqual({ ton: 'vert', texte: 'indexé' })
    expect(etatLigne({ est_dossier: false, ...compteurs(1), statut: 'error' }).texte).toBe('erreur')
    expect(etatLigne({ est_dossier: false, ...compteurs(1), statut: 'enriched', exploitable: false }).texte).toBe('sans texte')
  })
  it('la part se mesure en documents du niveau', () => {
    const l = lignesNiveau(niveau(`${NAS}/home`, ['NAS-MATO', 'home'], [{ nom: 'Factures', documents: 3 }], [{ id: 'd1', nom: 'a.pdf' }]))
    expect(l.map(x => [x.nom, x.pourcent, x.est_dossier])).toEqual([['Factures', 75, true], ['a.pdf', 25, false]])
  })
  it('emplacement qui contient un chemin : le plus long préfixe, pas un faux ami', () => {
    const e = [{ chemin: NAS }, { chemin: 'smb://10.0.0.10' }, { chemin: 'wiki://' }]
    expect(emplacementDe(`${NAS}/home/x`, e)).toBe(NAS)
    expect(emplacementDe('smb://10.0.0.10/y', e)).toBe('smb://10.0.0.10')
    expect(emplacementDe('wiki://', e)).toBe('wiki://')
  })
})

describe('DossiersGED', () => {
  let hote: HTMLDivElement
  let racine: Root
  let url = ''
  const Url = () => { url = useLocation().search; return null }
  const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === t)

  beforeEach(() => {
    hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
    api.emplacementsGed.mockReset(); api.dossierGed.mockReset()
    api.emplacementsGed.mockResolvedValue({ chemin: '', totaux: compteurs(5), emplacements: [
      { chemin: NAS, libelle: 'NAS-MATO', ...compteurs(4) }, { chemin: 'wiki://', libelle: 'Wiki', ...compteurs(1) }] })
    api.dossierGed.mockImplementation(async (c: string) => c === NAS
      ? niveau(NAS, ['NAS-MATO'], [{ nom: 'home', documents: 4 }], [])
      : niveau(`${NAS}/home`, ['NAS-MATO', 'home'], [], [{ id: 'doc-1', nom: 'devis.pdf' }]))
  })
  afterEach(() => { act(() => racine.unmount()); hote.remove() })

  it('ouvre le premier emplacement, descend, ouvre la fiche d’un fichier', async () => {
    const ouvrir = vi.fn()
    await act(async () => {
      racine.render(<MemoryRouter initialEntries={['/ged?vue=dossiers']}><DossiersGED onOuvrirDocument={ouvrir} /><Url /></MemoryRouter>)
    })
    expect(api.dossierGed).toHaveBeenCalledWith(NAS)
    expect(new URLSearchParams(url).get('chemin')).toBe(NAS)
    expect(hote.textContent).toContain('4 documents')
    await act(async () => { bouton('home')!.click() })
    expect(new URLSearchParams(url).get('chemin')).toBe(`${NAS}/home`)
    expect(new URLSearchParams(url).get('vue')).toBe('dossiers')
    expect(hote.querySelector('[aria-current="page"]')?.textContent).toBe('home')
    await act(async () => { bouton('devis.pdf')!.click() })
    expect(ouvrir).toHaveBeenCalledWith('doc-1')
    expect(hote.textContent).toContain('indexé')
  })

  it('un lien partagé ouvre directement le dossier', async () => {
    await act(async () => {
      racine.render(<MemoryRouter initialEntries={[`/ged?vue=dossiers&chemin=${encodeURIComponent(`${NAS}/home`)}`]}>
        <DossiersGED onOuvrirDocument={() => {}} /><Url /></MemoryRouter>)
    })
    expect(api.dossierGed).toHaveBeenCalledTimes(1)
    expect(api.dossierGed).toHaveBeenCalledWith(`${NAS}/home`)
    expect(hote.querySelector('[aria-pressed="true"]')?.textContent).toContain('NAS-MATO')
  })
})
