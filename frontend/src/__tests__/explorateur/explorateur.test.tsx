/**
 * Tests — explorateur de dossiers commun (plan explorateur, étape 1). Rendu réel, données fictives.
 * Fil d'Ariane qui remonte, tri par poids stable, case d'en-tête à moitié cochée, colonnes fournies par l'écran.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { Folder } from 'lucide-react'
import ExplorateurDossiers from '../../components/explorateur/ExplorateurDossiers'
import { etatEnTete, trierParPoids } from '../../components/explorateur/TableauDossiers'
import type { Colonne, LigneDossier } from '../../components/explorateur/types'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

type L = LigneDossier & { documents: number }
const ligne = (nom: string, poids: number, est_dossier = true): L =>
  ({ chemin: `/nas/${nom}`, nom, est_dossier, poids, pourcent: poids, documents: poids })

let hote: HTMLDivElement
let racine: Root
const bouton = (texte: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === texte)

beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('trierParPoids', () => {
  it('trie par poids décroissant, garde l’ordre reçu à poids égal', () => {
    const l = [ligne('a', 5), ligne('b', 9), ligne('c', 5), ligne('d', 1)]
    expect(trierParPoids(l).map(x => x.nom)).toEqual(['b', 'a', 'c', 'd'])
  })
  it('dossiers d’abord sur demande', () => {
    const l = [ligne('fichier', 50, false), ligne('dossier', 2)]
    expect(trierParPoids(l, true).map(x => x.nom)).toEqual(['dossier', 'fichier'])
    expect(trierParPoids(l).map(x => x.nom)).toEqual(['fichier', 'dossier'])
  })
})

describe('etatEnTete', () => {
  it('aucun, partiel, tous', () => {
    expect(etatEnTete(['a', 'b'], new Set())).toBe('aucun')
    expect(etatEnTete(['a', 'b'], new Set(['a']))).toBe('partiel')
    expect(etatEnTete(['a', 'b'], new Set(['a', 'b', 'z']))).toBe('tous')
  })
})

describe('ExplorateurDossiers', () => {
  const colonnes: Colonne<L>[] = [{ cle: 'docs', titre: 'Documents', rendu: l => `${l.documents} doc.` }]
  const cartes = [{ id: 'nas', libelle: 'NAS-MATO', adresse: '//nas/partage', Icone: Folder, valeur: '120 documents', pourcent: 100 }]

  it('remonte par le fil d’Ariane, descend dans un dossier, rend les colonnes fournies', async () => {
    const onAller = vi.fn()
    await act(async () => {
      racine.render(<ExplorateurDossiers<L> cartes={cartes} choisi="nas" onChoisir={() => {}} onAller={onAller}
        fil={[{ libelle: 'NAS-MATO', chemin: '' }, { libelle: 'Factures', chemin: '/nas/Factures' }]}
        tableau={{ lignes: [ligne('2025', 30), ligne('2026', 70)], colonnes }} />)
    })
    expect(hote.textContent).toContain('70 doc.')
    expect(hote.querySelector('[aria-current="page"]')?.textContent).toBe('Factures')
    await act(async () => { bouton('NAS-MATO')!.click() })
    expect(onAller).toHaveBeenLastCalledWith('')
    await act(async () => { bouton('2026')!.click() })
    expect(onAller).toHaveBeenLastCalledWith('/nas/2026')
    // Le plus lourd d'abord, et la part écrite en %.
    const noms = Array.from(hote.querySelectorAll('tbody tr')).map(tr => tr.querySelector('td')?.textContent)
    expect(noms).toEqual(['2026', '2025'])
    expect(hote.textContent).toContain('70 %')
  })

  it('sélection multiple : case d’en-tête à moitié cochée, puis tout cocher', async () => {
    const onChanger = vi.fn()
    const rendre = (choisis: Set<string>) => racine.render(
      <ExplorateurDossiers<L> cartes={cartes} choisi="nas" onChoisir={() => {}} onAller={() => {}} fil={[{ libelle: 'NAS-MATO', chemin: '' }]}
        tableau={{ lignes: [ligne('A', 2), ligne('B', 1)], colonnes, mode: 'multiple', selection: { choisis, onChanger } }} />)
    await act(async () => { rendre(new Set(['/nas/A'])) })
    const enTete = hote.querySelector('[aria-label="Tout cocher dans ce dossier"]') as HTMLInputElement
    expect(enTete.indeterminate).toBe(true)
    await act(async () => { enTete.click() })
    expect([...onChanger.mock.calls.at(-1)![0]].sort()).toEqual(['/nas/A', '/nas/B'])
    await act(async () => { (hote.querySelector('[aria-label="Cocher A"]') as HTMLInputElement).click() })
    expect([...onChanger.mock.calls.at(-1)![0]]).toEqual([])
  })

  it('un fichier ne s’ouvre que si l’écran le permet', async () => {
    const onFichier = vi.fn()
    await act(async () => {
      racine.render(<ExplorateurDossiers<L> cartes={cartes} choisi="nas" onChoisir={() => {}} onAller={() => {}} fil={[{ libelle: 'NAS-MATO', chemin: '' }]}
        tableau={{ lignes: [ligne('devis.pdf', 1, false)], colonnes, onFichier }} />)
    })
    await act(async () => { bouton('devis.pdf')!.click() })
    expect(onFichier).toHaveBeenCalledWith(expect.objectContaining({ nom: 'devis.pdf' }))
  })
})
