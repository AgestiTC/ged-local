/**
 * Tests — « Périmètre GED » d'un jeton (Paramètres › Utilisateurs › Jetons), plan RAG ouvert aux applis, étape 2.
 * Rendu réel, API simulée : choix affichés, partage personnel signalé, cases, enregistrement, refus par défaut.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const auth = vi.hoisted(() => ({ choixPerimetre: vi.fn(), perimetreJeton: vi.fn(), remplacerPerimetreJeton: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ authApi: auth }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import PerimetreJeton, { resumePerimetre } from '../../components/settings/PerimetreJeton'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const SRC = 'aaaaaaaa-0000-0000-0000-000000000001'
const CHOIX = {
  sources: [{ id: SRC, libelle: 'NAS-MATO', type: 'smb', hote: 'nas', chemin_base: null, actif: true }],
  partages: [
    { source_id: SRC, partage: 'docker', suivi: true, personnel: false },
    { source_id: SRC, partage: 'homes', suivi: true, personnel: true },
  ],
  categories: [{ categorie: 'Technique', nb_documents: 12 }, { categorie: 'Factures', nb_documents: 3 }],
}
const VIDE = { jeton_id: 'j1', nom: 'NetSight MATO', entrees: [], vide: true, resume: { source: 0, partage: 0, categorie: 0 }, nb_documents: 0 }

let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  vi.clearAllMocks()
  auth.choixPerimetre.mockResolvedValue(CHOIX)
  auth.perimetreJeton.mockResolvedValue(VIDE)
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = async () => { await act(async () => { racine.render(<PerimetreJeton jetonId="j1" nom="NetSight MATO" />) }) }
const caseDe = (texte: string) =>
  Array.from(hote.querySelectorAll('label')).find(l => l.textContent?.includes(texte))!.querySelector('input')!
const bouton = () => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes('Enregistrer'))!

describe('résumé', () => {
  it('dit « rien d\'ouvert » ou compte les éléments', () => {
    expect(resumePerimetre(VIDE)).toBe("rien d'ouvert")
    expect(resumePerimetre({ vide: false, resume: { source: 0, partage: 2, categorie: 1 } })).toBe('2 partages, 1 catégorie')
  })
})

describe('volet Périmètre GED', () => {
  it('montre sources, partages (le personnel signalé) et catégories ; rien d\'ouvert au départ', async () => {
    await rendre()
    expect(auth.perimetreJeton).toHaveBeenCalledWith('j1')
    expect(hote.textContent).toContain('NAS-MATO')
    expect(hote.textContent).toContain('docker')
    const homes = Array.from(hote.querySelectorAll('label')).find(l => l.textContent?.includes('homes'))!
    expect(homes.textContent).toContain('personnel')
    expect(hote.textContent).toContain('Technique')
    expect(hote.textContent).toContain("Rien d'ouvert")
    expect(bouton().disabled).toBe(true)                      // rien n'a changé : rien à enregistrer
    expect(Array.from(hote.querySelectorAll<HTMLInputElement>('input[type=checkbox]')).every(c => !c.checked)).toBe(true)
  })

  it('cocher un partage et une catégorie puis enregistrer envoie les entrées et affiche le compte', async () => {
    auth.remplacerPerimetreJeton.mockResolvedValue({
      ...VIDE, vide: false, nb_documents: 12,
      entrees: [{ type: 'partage', valeur: `${SRC}:docker` }, { type: 'categorie', valeur: 'Technique' }],
      resume: { source: 0, partage: 1, categorie: 1 },
    })
    await rendre()
    await act(async () => { caseDe('docker').click() })
    await act(async () => { caseDe('Technique').click() })
    expect(bouton().disabled).toBe(false)
    await act(async () => { bouton().click() })
    expect(auth.remplacerPerimetreJeton).toHaveBeenCalledWith('j1', expect.arrayContaining([
      { type: 'partage', valeur: `${SRC}:docker` }, { type: 'categorie', valeur: 'Technique' },
    ]))
    expect(auth.remplacerPerimetreJeton.mock.calls[0][1]).toHaveLength(2)
    expect(hote.textContent).toContain('1 partage, 1 catégorie')
    expect(hote.textContent).toContain('12')
    expect(toast.success).toHaveBeenCalled()
  })

  it('une catégorie seule prévient qu\'aucun lieu n\'est coché', async () => {
    await rendre()
    await act(async () => { caseDe('Factures').click() })
    expect(hote.textContent).toContain('aucun lieu coché')
  })

  it('les cases reflètent le périmètre enregistré', async () => {
    auth.perimetreJeton.mockResolvedValue({
      ...VIDE, vide: false, nb_documents: null, entrees: [{ type: 'source', valeur: SRC }],
      resume: { source: 1, partage: 0, categorie: 0 },
    })
    await rendre()
    expect(caseDe('NAS-MATO').checked).toBe(true)
    expect(caseDe('docker').checked).toBe(false)
    expect(hote.textContent).toContain('1 source')
    expect(hote.textContent).not.toMatch(/\d+ documents? visibles?/)   // compte indisponible : rien d'affiché
  })
})
