/** Rangement › Plan — encart « Livres audio » (09/12/2026). Logique pure + rendu réel, API simulée, données fictives. */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { LigneLivre } from '../../api/inventaire'

vi.unmock('react')
const api = {
  lister: vi.fn(), chercher: vi.fn(), numeroter: vi.fn(), accepter: vi.fn(), ignorer: vi.fn(), reprendre: vi.fn(), corriger: vi.fn(),
}
const confirmer = vi.fn()
vi.mock('../../api/inventaire', () => ({ livresApi: new Proxy({}, { get: (_, k: string) => (...a: unknown[]) => api[k as keyof typeof api](...a) }) }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn() }) }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: (...a: unknown[]) => confirmer(...a) }))

import LivresAudio, { bandeauLivres, intitule, parAuteur } from '../../components/rangement/LivresAudio'

const ligne = (c: Partial<LigneLivre> = {}): LigneLivre => ({
  id: 1, emplacement_id: 4, type: 'livre', chemin: 'Livres Audio/Jules Verne/Le Tour', fichiers: null, auteur: 'Jules Verne',
  titre: 'Le Tour du monde', cycle: '', numero: null,
  disques: [{ chemin: 'Livres Audio/Jules Verne/Le Tour/CD1', fichiers: null, disque: 'CD 1' },
    { chemin: 'Livres Audio/Jules Verne/Le Tour/CD2', fichiers: null, disque: 'CD 2' }],
  destination: 'Livres Audio/Jules Verne/Le Tour du monde', source: 'noms', confiance: 0.9, douteux: false, raison: null,
  nb_pistes: 10, taille: 1000, corrige: false, statut: 'proposee', ...c,
})
const LIGNES = [
  ligne(),
  ligne({ id: 2, titre: 'Michel Strogoff', disques: [], douteux: true, confiance: 0.5 }),
  ligne({ id: 3, auteur: 'Émile Zola', titre: 'Nana', cycle: 'Les Rougon-Macquart', numero: 9, disques: [] }),
  ligne({ id: 4, type: 'livre_copie', chemin: 'Livres Audio/a trier', auteur: '', titre: '', disques: [] }),
  ligne({ id: 5, statut: 'ignoree' }),
]

describe('logique', () => {
  it('par auteur, puis cycle et tome ; filtre ; cas douteux seuls', () => {
    const l = [ligne({ id: 7, cycle: 'C', numero: 2, titre: 'B' }), ligne({ id: 8, cycle: 'C', numero: 1, titre: 'Z' }),
      ligne({ id: 9, auteur: 'Agatha Christie', douteux: true })]
    const g = parAuteur(l)
    expect(g.map(x => x.auteur)).toEqual(['Agatha Christie', 'Jules Verne'])
    expect(g[1].livres.map(x => x.id)).toEqual([8, 7])
    expect(parAuteur(l, 'agatha').map(x => x.auteur)).toEqual(['Agatha Christie'])
    expect(parAuteur(l, '', true).map(x => x.auteur)).toEqual(['Agatha Christie'])
  })
  it('intitulé avec cycle et tome', () => {
    expect(intitule({ titre: 'Nana', cycle: 'Les Rougon-Macquart', numero: 9 })).toBe('Les Rougon-Macquart, tome 9 — Nana')
    expect(intitule({ titre: 'Nana', cycle: '', numero: null })).toBe('Nana')
  })
  it('bandeau', () => {
    expect(bandeauLivres({})).toBeNull()
    expect(bandeauLivres({ plan_livres: { statut: 'running', resultat: {} } })).toContain('en cours')
    expect(bandeauLivres({ plan_livres_ia: { statut: 'pending', resultat: {} } })).toContain('cette nuit')
    expect(bandeauLivres({ plan_livres: { statut: 'completed', resultat: { recueils: 361, vrac: 1 } } }))
      .toBe('361 piste(s) de recueils (radio, conférences…) restent où elles sont. 1 piste(s) sans livre reconnaissable restent où elles sont.')
    expect(bandeauLivres({ plan_livres_numeros: { statut: 'completed', resultat: { message: '4 piste(s) à numéroter', ambigus: 1 } } }))
      .toContain('1 dossier(s) à l’ordre incertain')
  })
})

let el: HTMLDivElement
let racine: Root
const apres = vi.fn()
const monter = async () => { await act(async () => { racine.render(<LivresAudio emplacementId={4} apresChangement={apres} />) }) }
const cliquer = async (nom: string) => {
  const b = [...el.querySelectorAll('button')].find(x => (x.getAttribute('aria-label') ?? x.textContent ?? '').trim().startsWith(nom))
  if (!b) throw new Error(`bouton absent : ${nom}`)
  await act(async () => { b.click() })
}

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  el = document.createElement('div'); document.body.appendChild(el); racine = createRoot(el)
  for (const f of [...Object.values(api), confirmer, apres]) f.mockReset()
  api.lister.mockResolvedValue({ concerne: true, livres: true, lignes: LIGNES, derniers: {} })
  api.accepter.mockResolvedValue({ acceptees: 2, elements: 3, deja_decides: 0, introuvables: 0 })
  confirmer.mockResolvedValue(true)
})
afterEach(() => { act(() => racine.unmount()); el.remove() })

describe('encart', () => {
  it('absent quand l’emplacement n’a pas de livres audio', async () => {
    api.lister.mockResolvedValue({ concerne: false, livres: false, lignes: [], derniers: {} })
    await monter()
    expect(el.textContent).toBe('')
  })
  it('visible avant toute recherche, et « Chercher » lance la tâche', async () => {
    api.lister.mockResolvedValue({ concerne: true, livres: true, lignes: [], derniers: {} })
    api.chercher.mockResolvedValue({ job_id: 'j', statut: 'demarre' })
    await monter()
    expect(el.textContent).toContain('lance une recherche')
    await cliquer('Chercher')
    expect(api.chercher).toHaveBeenCalledWith(4)
  })
  it('accepter un auteur : confirmation, puis ses seuls livres', async () => {
    await monter()
    expect(el.textContent).toContain('3 livres, 2 auteurs, 30 pistes')
    await cliquer('Accepter Jules Verne')
    expect(confirmer).toHaveBeenCalledOnce()
    expect(api.accepter).toHaveBeenCalledWith(4, [1, 2])
    expect(apres).toHaveBeenCalled()
  })
  it('« Tout accepter » ne prend jamais les copies ; le filtre « à vérifier » restreint', async () => {
    await monter()
    await cliquer('Tout accepter'); expect(api.accepter).toHaveBeenLastCalledWith(4, [3, 1, 2])   // Émile avant Jules
    await cliquer('Tout mettre de côté'); expect(api.accepter).toHaveBeenLastCalledWith(4, [4])
    const case_ = el.querySelector<HTMLInputElement>('input[type=checkbox]')!
    expect(case_.parentElement?.textContent).toContain('Seulement les 1 à vérifier')
    await act(async () => { case_.click() })
    await cliquer('Tout accepter'); expect(api.accepter).toHaveBeenLastCalledWith(4, [2])
  })
  it('déplier montre les CD et la destination ; corriger envoie la saisie ; reprendre une ignorée', async () => {
    api.corriger.mockResolvedValue(LIGNES[0]); api.reprendre.mockResolvedValue({ reprises: 1, deja_rangees: 0 })
    await monter(); await cliquer('Jules Verne')
    expect(el.textContent).toContain('Livres Audio/Jules Verne/Le Tour/CD2 → CD 2')
    expect(el.textContent).toContain('→ Livres Audio/Jules Verne/Le Tour du monde')
    expect(el.textContent).toContain('à vérifier')
    await cliquer('Corriger'); await cliquer('Enregistrer')
    expect(api.corriger).toHaveBeenCalledWith(4, 1, { auteur: 'Jules Verne', titre: 'Le Tour du monde', cycle: '', numero: null })
    await cliquer('Voir les'); await cliquer('Reprendre')
    expect(api.reprendre).toHaveBeenCalledWith(4, [5])
  })
  it('numéroter les pistes lance la tâche', async () => {
    api.numeroter.mockResolvedValue({ job_id: 'j', statut: 'demarre' })
    await monter(); await cliquer('Numéroter les pistes')
    expect(api.numeroter).toHaveBeenCalledWith(4)
  })
})
