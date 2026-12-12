/**
 * Tests — « Ce qu'elle voit » (Paramètres › Utilisateurs) et « Partager avec… » (fiche d'un document), plan accès
 * par dossier, étapes 2 et 6. Rendu réel, API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const auth = vi.hoisted(() => ({ acces: vi.fn(), ouvrirAcces: vi.fn(), fermerAcces: vi.fn(), partages: vi.fn() }))
const docs = vi.hoisted(() => ({ emplacementsGed: vi.fn(), dossierGed: vi.fn() }))
const recherche = vi.hoisted(() => ({ getCategories: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ authApi: auth, documentsApi: docs, searchApi: recherche, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import CeQuElleVoit, { libelleOuverture, ouvertureDuDossier, serveurEntier } from '../../components/settings/CeQuElleVoit'
import PartagerAvec from '../../components/ged/PartagerAvec'
import type { OuvertureAcces } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const NAS = 'smb://nas.test'
const ouv = (id: string, type: OuvertureAcces['type'], valeur: string): OuvertureAcces => ({ id, type, valeur, cree_par: 'admin', cree_le: null })

describe('règles', () => {
  const liste = [ouv('1', 'dossier', `${NAS}/homes/MLB`), ouv('2', 'dossier', 'wiki:'), ouv('3', 'categorie', 'Recettes')]
  it('un dossier ouvert couvre le dessous, jamais un voisin au nom proche', () => {
    expect(ouvertureDuDossier(`${NAS}/homes/MLB`, liste)).toMatchObject({ directe: true })
    expect(ouvertureDuDossier(`${NAS}/homes/MLB/2024`, liste)).toMatchObject({ directe: false })
    expect(ouvertureDuDossier(`${NAS}/homes/MLBis`, liste)).toBeNull()
    expect(ouvertureDuDossier(`${NAS}/homes`, liste)).toBeNull()
  })
  it('le wiki s\'ouvre d\'un bloc', () => {
    expect(ouvertureDuDossier('wiki://', liste)).toMatchObject({ directe: true })
    expect(ouvertureDuDossier('wiki://12', liste)).toMatchObject({ directe: false })
  })
  it('un serveur entier ne se propose pas', () => {
    expect([NAS, `${NAS}/`, `${NAS}/homes`, 'wiki://'].map(serveurEntier)).toEqual([true, true, false, false])
  })
  it('libellés lisibles', () => {
    expect(libelleOuverture({ type: 'document', valeur: 'x', nom: 'a.pdf' })).toBe('a.pdf')
    expect(libelleOuverture(liste[0])).toBe('homes/MLB')
    expect(libelleOuverture(liste[1])).toBe('Tout le wiki')
    expect(libelleOuverture(liste[2])).toBe('Recettes')
  })
})

let conteneur: HTMLDivElement
let racine: Root
const rendre = async (el: React.ReactElement) => { await act(async () => { racine.render(<MemoryRouter>{el}</MemoryRouter>) }) }
const cliquer = async (sel: string) => {
  const b = conteneur.querySelector<HTMLElement>(sel)
  if (!b) throw new Error(`introuvable : ${sel}\n${conteneur.textContent}`)
  await act(async () => { b.click() })
}

beforeEach(() => {
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
  for (const f of [...Object.values(auth), ...Object.values(docs), recherche.getCategories, toast.success, toast.error]) f.mockReset()
  docs.emplacementsGed.mockResolvedValue({ emplacements: [{ chemin: `${NAS}/homes`, libelle: 'homes', documents: 10 }] })
  docs.dossierGed.mockResolvedValue({ dossiers: [{ chemin: `${NAS}/homes/MLB`, nom: 'MLB', documents: 4 }], fichiers: [] })
  recherche.getCategories.mockResolvedValue({ total: 1, categories: [{ categorie: 'Recettes', nb_documents: 3 }] })
  auth.ouvrirAcces.mockResolvedValue({})
  auth.fermerAcces.mockResolvedValue({})
})
afterEach(() => { act(() => racine.unmount()); conteneur.remove() })

const acces = (ouvertures: OuvertureAcces[], documents = 0) => ({
  role: 'enfant', voit_tout: false, ouvertures,
  apercu: { documents, detail: ouvertures.map(o => ({ type: o.type, valeur: o.valeur, documents })) },
})

describe('Ce qu\'elle voit', () => {
  it('rien d\'ouvert : le dit, puis ouvre un dossier et une catégorie', async () => {
    auth.acces.mockResolvedValue(acces([]))
    await rendre(<CeQuElleVoit personneId="p1" nom="Léa" onFermer={() => {}} />)
    expect(conteneur.textContent).toContain('Aucun document')
    await cliquer('button[aria-label="Ouvrir homes"]')
    expect(auth.ouvrirAcces).toHaveBeenCalledWith('p1', 'dossier', `${NAS}/homes`)
    const onglet = [...conteneur.querySelectorAll('button')].find(b => b.textContent === 'Catégories')!
    await act(async () => { onglet.click() })
    await cliquer('button[aria-label="Ouvrir Recettes"]')
    expect(auth.ouvrirAcces).toHaveBeenCalledWith('p1', 'categorie', 'Recettes')
  })
  it('montre le nombre de documents et retire un accès', async () => {
    auth.acces.mockResolvedValue(acces([ouv('o1', 'dossier', `${NAS}/homes`)], 10))
    await rendre(<CeQuElleVoit personneId="p1" nom="Léa" onFermer={() => {}} />)
    expect(conteneur.querySelector('[role="status"]')?.textContent).toContain('10 documents')
    await cliquer('button[aria-label="Retirer homes"]')
    expect(auth.fermerAcces).toHaveBeenCalledWith('p1', 'o1')
  })
  it('un refus du serveur se voit, et l\'écran relit l\'état', async () => {
    auth.acces.mockResolvedValue(acces([]))
    auth.ouvrirAcces.mockRejectedValue(new Error('non'))
    await rendre(<CeQuElleVoit personneId="p1" nom="Léa" onFermer={() => {}} />)
    await cliquer('button[aria-label="Ouvrir homes"]')
    expect(toast.error).toHaveBeenCalled()
    expect(auth.acces).toHaveBeenCalledTimes(2)
  })
})

describe('Partager avec…', () => {
  const p = (o: object) => ({ id: 'p1', nom: 'Léa', role: 'enfant', bloque: false, ouverture_id: null, par_regle: false, ...o })
  it('partage, puis retire', async () => {
    auth.partages.mockResolvedValueOnce([p({})]).mockResolvedValue([p({ ouverture_id: 'o9' })])
    await rendre(<PartagerAvec documentId="d1" nom="recette.pdf" onFermer={() => {}} />)
    await cliquer('input[type="checkbox"]')
    expect(auth.ouvrirAcces).toHaveBeenCalledWith('p1', 'document', 'd1')
    expect(conteneur.querySelector('input')!.checked).toBe(true)
    await cliquer('input[type="checkbox"]')
    expect(auth.fermerAcces).toHaveBeenCalledWith('p1', 'o9')
  })
  it('déjà visible par son dossier : rien à partager', async () => {
    auth.partages.mockResolvedValue([p({ par_regle: true })])
    await rendre(<PartagerAvec documentId="d1" nom="recette.pdf" onFermer={() => {}} />)
    expect(conteneur.querySelector('input')!.disabled).toBe(true)
    expect(conteneur.textContent).toContain('voit déjà ce document')
  })
})
