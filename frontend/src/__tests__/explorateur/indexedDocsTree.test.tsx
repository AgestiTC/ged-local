/**
 * Tests — IndexedDocsTree sur l'explorateur commun (étape 8) : le picker « Parcourir » de la page Créer.
 * Vrai store de documents (remis à zéro), API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({
  tree: vi.fn(), treeFlat: vi.fn(), list: vi.fn(), lancerDossier: vi.fn(), suivreJob: vi.fn(),
}))
vi.mock('../../api', () => ({
  documentsApi: { tree: api.tree, treeFlatComplet: api.treeFlat, list: api.list },
  sourcesApi: { lancerDossier: api.lancerDossier },
  suivreJob: api.suivreJob,
  extractApi: {},
  extractApiError: (e: unknown, d: string) => (e as Error)?.message || d,
}))
vi.mock('../../hooks/useDossiersSurveilles', () => ({
  useDossiersSurveilles: () => ({ surveillance: () => null }),
  RepereSurveille: () => null,
}))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import IndexedDocsTree from '../../components/files/IndexedDocsTree'
import { useDocumentStore } from '../../stores/documentStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const fichier = (id: string, extra: Record<string, unknown> = {}) =>
  ({ id, nom: `${id}.pdf`, extension: 'pdf', statut: 'enriched', taille_octets: 2048, chemin: `/x/${id}.pdf`, texte_longueur: 100, ...extra })
const plat = (fichiers: Array<Record<string, unknown>>, tronque = false) => ({ fichiers, tronque })
const niveauRacine = {
  prefixe: '', dossiers: [{ chemin: 'smb://nas/homes', nom: 'homes', nb: 2 }],
  fichiers: [fichier('f1'), fichier('f2', { exploitable: false })],
}

let hote: HTMLDivElement
let racine: Root
const flush = () => act(async () => { await Promise.resolve() })
const monter = async (props: { onDossierCoche?: (c: string, n: string) => Promise<boolean> } = {}) => {
  await act(async () => { racine.render(<IndexedDocsTree {...props} />) })
  await flush()
}
const case_ = (libelle: string) => hote.querySelector<HTMLInputElement>(`input[aria-label="${libelle}"]`)
const cocher = async (libelle: string) => { await act(async () => { case_(libelle)!.click() }); await flush() }
const bouton = (texte: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === texte)
const selection = () => Array.from(useDocumentStore.getState().selectedIds).sort()

beforeEach(() => {
  for (const f of [...Object.values(api), ...Object.values(toast)]) f.mockReset()
  api.tree.mockImplementation(async (prefixe: string) =>
    prefixe === '' ? niveauRacine : { prefixe, dossiers: [], fichiers: [fichier('f3')] })
  api.treeFlat.mockResolvedValue(plat([{ id: 'a', nom: 'a.pdf' }, { id: 'b', nom: 'b.pdf' }]))
  useDocumentStore.setState({ selectedIds: new Set(), metaSelection: {} })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('IndexedDocsTree', () => {
  it('cocher un fichier le met dans la sélection du rapport', async () => {
    await monter()
    await cocher('Cocher f1.pdf')
    expect(selection()).toEqual(['f1'])
    await cocher('Cocher f1.pdf')
    expect(selection()).toEqual([])
  })

  it('un fichier sans texte est affiché, annoncé, mais sans case', async () => {
    await monter()
    expect(case_('Cocher f2.pdf')).toBeNull()
    expect(hote.textContent).toContain('f2.pdf')
    expect(hote.textContent).toContain('sans texte')
  })

  it('cocher un dossier coche tout son contenu (treeFlat), recocher le décoche', async () => {
    await monter()
    await cocher('Cocher homes')
    expect(api.treeFlat).toHaveBeenCalledWith('smb://nas/homes')
    expect(selection()).toEqual(['a', 'b'])
    expect(case_('Cocher homes')!.checked).toBe(true)
    await cocher('Cocher homes')
    expect(selection()).toEqual([])
  })

  it('un dossier à moitié coché est « indéterminé »', async () => {
    await monter()
    await cocher('Cocher homes')
    await act(async () => { useDocumentStore.getState().toggleSelect('a') })
    // Le setup de test coupe l'abonnement de Zustand : on redessine à la main après un changement du store.
    await act(async () => { racine.render(<IndexedDocsTree />) })
    expect(case_('Cocher homes')!.indeterminate).toBe(true)
    expect(case_('Cocher homes')!.checked).toBe(false)
  })

  it('onDossierCoche qui prend en charge le dossier : rien n’est coché', async () => {
    const onDossierCoche = vi.fn(async () => true)
    await monter({ onDossierCoche })
    await cocher('Cocher homes')
    expect(onDossierCoche).toHaveBeenCalledWith('smb://nas/homes', 'homes')
    expect(selection()).toEqual([])
  })

  it('descend dans un dossier puis remonte par le fil d’Ariane', async () => {
    await monter()
    await act(async () => { bouton('homes')!.click() })
    await flush()
    expect(api.tree).toHaveBeenLastCalledWith('smb://nas/homes', false)
    expect(hote.querySelector('[aria-current="page"]')?.textContent).toBe('homes')
    expect(case_('Cocher f3.pdf')).not.toBeNull()
    await act(async () => { bouton('Dossiers indexés')!.click() })
    await flush()
    expect(api.tree).toHaveBeenLastCalledWith('', false)
    expect(case_('Cocher f1.pdf')).not.toBeNull()
  })

  it('mémorise la taille des fichiers chargés pour l’estimation du contexte', async () => {
    await monter()
    expect(useDocumentStore.getState().metaSelection.f1).toMatchObject({ nom: 'f1.pdf', taille_octets: 2048, texte_longueur: 100 })
  })

  it('cocher un dossier entier enregistre taille et longueur de texte de tous ses fichiers', async () => {
    api.treeFlat.mockResolvedValue(plat([
      { id: 'a', nom: 'a.pdf', taille_octets: 5000, texte_longueur: 300 },
      { id: 'b', nom: 'b.pdf', taille_octets: 7000, texte_longueur: 0 },
    ]))
    await monter()
    await cocher('Cocher homes')
    expect(selection()).toEqual(['a', 'b'])
    const meta = useDocumentStore.getState().metaSelection
    expect(meta.a).toEqual({ nom: 'a.pdf', taille_octets: 5000, texte_longueur: 300 })
    expect(meta.b).toEqual({ nom: 'b.pdf', taille_octets: 7000, texte_longueur: 0 })
  })

  it('le registre survit au changement de niveau (sélection faite ailleurs)', async () => {
    await monter()
    await cocher('Cocher f1.pdf')
    await act(async () => { bouton('homes')!.click() })
    await flush()
    expect(selection()).toEqual(['f1'])
    expect(useDocumentStore.getState().metaSelection.f1).toMatchObject({ taille_octets: 2048, texte_longueur: 100 })
  })

  it('cocher puis décocher un dossier vide la sélection mais garde le registre', async () => {
    api.treeFlat.mockResolvedValue(plat([{ id: 'a', nom: 'a.pdf', taille_octets: 5000, texte_longueur: 300 }]))
    await monter()
    await cocher('Cocher homes')
    expect(selection()).toEqual(['a'])
    await cocher('Cocher homes')
    expect(selection()).toEqual([])
    expect(useDocumentStore.getState().metaSelection.a).toEqual({ nom: 'a.pdf', taille_octets: 5000, texte_longueur: 300 })
    expect(api.treeFlat).toHaveBeenCalledTimes(1)   // la 2ᵉ fois, la liste vient du cache
  })

  it('course : un 2ᵉ clic pendant que la liste arrive est ignoré (ni appel en double, ni recochage)', async () => {
    let fin: (v: unknown) => void = () => undefined
    api.treeFlat.mockImplementation(() => new Promise(res => { fin = res }))
    useDocumentStore.setState({ selectedIds: new Set(['a', 'b']) })   // le dossier est déjà coché
    await monter()
    await cocher('Cocher homes')       // veut décocher : liste lente
    await cocher('Cocher homes')       // clic impatient
    expect(api.treeFlat).toHaveBeenCalledTimes(1)
    await act(async () => { fin(plat([{ id: 'a', nom: 'a.pdf' }, { id: 'b', nom: 'b.pdf' }])) })
    await flush()
    expect(selection()).toEqual([])
    expect(api.treeFlat).toHaveBeenCalledTimes(1)
  })

  it('dossier trop gros : avertit mais coche quand même les documents reçus', async () => {
    api.treeFlat.mockResolvedValue(plat([{ id: 'a', nom: 'a.pdf' }], true))
    await monter()
    await cocher('Cocher homes')
    expect(selection()).toEqual(['a'])
    expect(toast.info).toHaveBeenCalledWith(expect.stringContaining('Dossier trop gros'))
  })

  it('niveau tronqué : ligne « et d’autres fichiers » ; absente sinon', async () => {
    await monter()
    expect(hote.textContent).not.toContain("et d'autres fichiers")
    api.tree.mockImplementation(async (prefixe: string) => ({ ...niveauRacine, prefixe, tronque: true }))
    await act(async () => { hote.querySelector<HTMLButtonElement>('button[title="Actualiser"]')!.click() })
    await flush()
    expect(hote.textContent).toContain("et d'autres fichiers (affichage limité à 2 000)")
  })

  it('actualiser et changer le filtre « texte » vident le cache des listes récursives', async () => {
    await monter()
    await cocher('Cocher homes'); await cocher('Cocher homes')
    expect(api.treeFlat).toHaveBeenCalledTimes(1)
    await act(async () => { hote.querySelector<HTMLButtonElement>('button[title="Actualiser"]')!.click() })
    await flush()
    await cocher('Cocher homes')
    expect(api.treeFlat).toHaveBeenCalledTimes(2)
    await cocher('Cocher homes')
    await act(async () => { hote.querySelector<HTMLInputElement>('label input[type="checkbox"]')!.click() })
    await flush()
    await cocher('Cocher homes')
    expect(api.treeFlat).toHaveBeenCalledTimes(3)
  })

  it('une recherche plate coche un document et enregistre sa taille', async () => {
    api.list.mockResolvedValue({ documents: [{ id: 'p1', nom: 'p1.pdf', extension: 'pdf', taille_octets: 4096 }] })
    await monter()
    vi.useFakeTimers()
    try {
      await act(async () => {
        const champ = hote.querySelector<HTMLInputElement>('input[type="search"]')!
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(champ, 'p1')
        champ.dispatchEvent(new Event('input', { bubbles: true }))
      })
      await act(async () => { await vi.advanceTimersByTimeAsync(400) })
    } finally { vi.useRealTimers() }
    await flush()
    await cocher('Sélectionner p1.pdf')
    expect(selection()).toEqual(['p1'])
    expect(useDocumentStore.getState().metaSelection.p1).toMatchObject({ nom: 'p1.pdf', taille_octets: 4096 })
  })

  it('l’interrupteur « Masquer les documents sans texte » relit l’arbre avec texte=true', async () => {
    await monter()
    await act(async () => { hote.querySelector<HTMLInputElement>('label input[type="checkbox"]')!.click() })
    await flush()
    expect(api.tree).toHaveBeenLastCalledWith('', true)
  })
})

describe('IndexedDocsTree — états de chargement', () => {
  it('pas de faux « Aucun document indexé » pendant la première lecture', async () => {
    let fin: (v: unknown) => void = () => undefined
    api.tree.mockImplementation(() => new Promise(res => { fin = res }))
    await act(async () => { racine.render(<IndexedDocsTree />) })
    expect(hote.textContent).not.toContain('Aucun document indexé')
    await act(async () => { fin(niveauRacine) })
    expect(hote.textContent).toContain('f1.pdf')
  })

  it('une lecture en échec montre la cause, pas « Aucun document indexé »', async () => {
    api.tree.mockRejectedValue(new Error('Serveur injoignable'))
    await monter()
    expect(hote.textContent).toContain('Serveur injoignable')
    expect(hote.textContent).not.toContain('Aucun document indexé')
    expect(toast.error).toHaveBeenCalled()
  })

  it('un fichier sans texte n’a pas de bouton cliquable', async () => {
    await monter()
    expect(bouton('f2.pdf')).toBeUndefined()
    expect(bouton('f1.pdf')).toBeDefined()
  })

  it('le focus va sur la dernière étape du fil après une descente', async () => {
    await monter()
    await act(async () => { bouton('homes')!.click() })
    await flush()
    expect(document.activeElement?.getAttribute('aria-current')).toBe('page')
  })
})
