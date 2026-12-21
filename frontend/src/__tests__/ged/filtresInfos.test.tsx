/** Filtres « Année » et « Lieu » de la GED (plan métadonnées en masse, étape 6). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.unmock('react')
const filtres = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ documentsApi: { filtres } }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import FiltresInfos, { PucesInfos } from '../../components/ged/FiltresInfos'
import { infosLisibles, lieuxParPays, paramsInfos, type ChoixInfos } from '../../utils/filtresInfos'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const FRANCE = { nom: 'Quiberon', pays: 'France' }
const QUIBERON = { lieu: 'Quiberon', pays: 'France', nb: 1200 }
let hote: HTMLDivElement
let racine: Root
const onChange = vi.fn()

beforeEach(() => {
  onChange.mockReset()
  filtres.mockReset().mockResolvedValue({
    annees: [{ annee: 2020, nb: 1 }, { annee: 2019, nb: 3 }],
    lieux: [{ lieu: 'London', pays: 'Royaume-Uni', nb: 1 }, { lieu: 'London', pays: 'Canada', nb: 2 }, QUIBERON],
  })
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const montrer = (choisis: ChoixInfos) => act(async () => { racine.render(<FiltresInfos choisis={choisis} onChange={onChange} />) })
const liste = (nom: string) => hote.querySelector<HTMLSelectElement>(`select[aria-label="Filtrer par ${nom}"]`)!
const choisir = (nom: string, valeur: string) => act(async () => {
  liste(nom).value = valeur
  liste(nom).dispatchEvent(new Event('change', { bubbles: true }))
})

describe('Filtres Année et Lieu', () => {
  it('choisit une année en gardant le lieu, et un lieu avec son pays', async () => {
    await montrer({ lieu: FRANCE })
    expect(filtres).toHaveBeenCalledWith({ annee: undefined, lieu: FRANCE })
    await choisir('année', '2019')
    expect(onChange).toHaveBeenLastCalledWith({ annee: 2019, lieu: FRANCE })
    await choisir('lieu', 'London|Canada')
    expect(onChange).toHaveBeenLastCalledWith({ annee: undefined, lieu: { nom: 'London', pays: 'Canada' } })
    await choisir('lieu', '')
    expect(onChange).toHaveBeenLastCalledWith({ annee: undefined, lieu: undefined })
  })

  it('n’affiche rien quand rien n’est connu ou que le serveur ne répond pas', async () => {
    filtres.mockResolvedValueOnce({ annees: [], lieux: [] })
    await montrer({})
    expect(hote.textContent).toBe('')
    act(() => racine.unmount()); racine = createRoot(hote)
    filtres.mockRejectedValueOnce(new Error('panne'))
    await montrer({})
    expect(hote.textContent).toBe('')
  })

  it('garde le choix en cours dans sa liste même sans document', async () => {
    await montrer({ annee: 1987 })
    expect(liste('année').value).toBe('1987')
    expect(liste('année').textContent).toContain('2020 (1)')
  })

  it('retire un filtre sans toucher à l’autre', async () => {
    await act(async () => { racine.render(<PucesInfos choisis={{ annee: 2019, lieu: FRANCE }} onChange={onChange} />) })
    await act(async () => { hote.querySelector<HTMLButtonElement>('[aria-label="Retirer le filtre 2019"]')!.click() })
    expect(onChange).toHaveBeenCalledWith({ lieu: FRANCE })
  })
})

describe('Fonctions', () => {
  it('range les lieux par pays, la France d’abord', () => {
    const g = lieuxParPays([{ lieu: 'X', pays: null, nb: 1 }, { lieu: 'Bonn', pays: 'Allemagne', nb: 1 }, QUIBERON, { lieu: 'Évian', pays: 'France', nb: 1 }])
    expect(g.map(x => x.pays)).toEqual(['France', 'Allemagne', 'Pays inconnu'])
    expect(g[0].lieux.map(l => l.lieu)).toEqual(['Évian', 'Quiberon'])
  })
  it('écrit une ligne lisible', () => {
    expect(infosLisibles({ date: '2019-07-01', precision: 'mois', lieu: 'Quiberon', pays: 'France', evenement: 'Vacances' }))
      .toBe('07/2019 · Quiberon · Vacances')
    expect(infosLisibles({ lieu: 'London', pays: 'Canada' })).toBe('London (Canada)')
    expect(infosLisibles(null)).toBe('')
  })
  it('n’envoie que les filtres choisis', () => {
    expect(paramsInfos({ lieu: { nom: 'X', pays: null } })).toEqual({ annee: undefined, lieu: 'X', pays: undefined })
  })
})
