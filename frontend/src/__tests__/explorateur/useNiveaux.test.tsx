/**
 * Tests — useNiveaux (étape 8) : validation après lecture réussie, pile tronquée, réponse périmée, pourcentages.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { avecPourcent, useNiveaux, type EtatNiveaux } from '../../components/explorateur/useNiveaux'
import type { LigneDossier, SourceExplorateur } from '../../components/explorateur/types'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

type Brute = Omit<LigneDossier, 'pourcent'>
const brute = (chemin: string, poids = 1): Brute => ({ chemin, nom: chemin.split('/').pop() || chemin, est_dossier: true, poids })

let hote: HTMLDivElement
let racine: Root
let etat: EtatNiveaux<LigneDossier>
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

function Sonde({ source, onErreur }: { source: SourceExplorateur<LigneDossier>; onErreur?: (e: unknown, c: string, p: boolean) => void }) {
  etat = useNiveaux(source, { onErreur })
  return null
}
const monter = async (source: SourceExplorateur<LigneDossier>, onErreur?: (e: unknown, c: string, p: boolean) => void) => {
  await act(async () => { racine.render(<Sonde source={source} onErreur={onErreur} />) })
}
const racineSource = { libelle: 'Racine', chemin: '' }

describe('avecPourcent', () => {
  it('arrondit la part dans le niveau ; poids nuls = 0 %', () => {
    expect(avecPourcent<LigneDossier>([brute('a', 1), brute('b', 2)]).map(l => l.pourcent)).toEqual([33, 67])
    expect(avecPourcent<LigneDossier>([brute('a', 0)]).map(l => l.pourcent)).toEqual([0])
  })
})

describe('useNiveaux', () => {
  it('charge la racine, descend, puis remonte en tronquant la pile', async () => {
    const enfants = vi.fn(async (c: string) => (c === '' ? [brute('/a', 3), brute('/b', 1)] : c === '/a' ? [brute('/a/x')] : [brute('/a/x/y')]))
    await monter({ racine: racineSource, enfants })
    expect(etat.fil.map(e => e.libelle)).toEqual(['Racine'])
    expect(etat.lignes.map(l => l.pourcent)).toEqual([75, 25])

    await act(async () => { etat.ouvrir(etat.lignes[0]) })
    expect(etat.courant).toBe('/a')
    await act(async () => { etat.ouvrir(etat.lignes[0]) })
    expect(etat.fil.map(e => e.chemin)).toEqual(['', '/a', '/a/x'])

    await act(async () => { etat.aller('/a') })
    expect(etat.fil.map(e => e.chemin)).toEqual(['', '/a'])
    expect(etat.lignes.map(l => l.chemin)).toEqual(['/a/x'])
  })

  it('un échec ne change ni le chemin ni le fil, et signale l’erreur', async () => {
    const enfants = vi.fn(async (c: string) => {
      if (c === '/mauvais') throw new Error('illisible')
      return c === '' ? [brute('/bon'), brute('/mauvais')] : []
    })
    const onErreur = vi.fn()
    await monter({ racine: racineSource, enfants }, onErreur)
    await act(async () => { etat.ouvrir(etat.lignes.find(l => l.chemin === '/mauvais')!) })
    expect(etat.courant).toBe('')
    expect(etat.fil).toHaveLength(1)
    expect(etat.erreur).toBeInstanceOf(Error)
    expect(onErreur).toHaveBeenCalledWith(expect.any(Error), '/mauvais', false)
    expect(etat.chargement).toBe(false)
  })

  it('l’échec de la racine est signalé comme « premier »', async () => {
    const onErreur = vi.fn()
    await monter({ racine: racineSource, enfants: async () => { throw new Error('non') } }, onErreur)
    expect(onErreur).toHaveBeenCalledWith(expect.any(Error), '', true)
  })

  it('ignore une réponse périmée', async () => {
    const attentes: Record<string, (l: Brute[]) => void> = {}
    const enfants = (c: string) => c === ''
      ? Promise.resolve([brute('/a'), brute('/b')])
      : new Promise<Brute[]>(res => { attentes[c] = res })
    await monter({ racine: racineSource, enfants })
    const [a, b] = etat.lignes
    await act(async () => { etat.ouvrir(a); etat.ouvrir(b) })
    // La réponse de « /b » (la plus récente) arrive d'abord, puis celle de « /a » (périmée).
    await act(async () => { attentes[b.chemin]([brute('/b/enfant')]) })
    await act(async () => { attentes[a.chemin]([brute('/a/enfant')]) })
    expect(etat.courant).toBe(b.chemin)
    expect(etat.lignes.map(l => l.chemin)).toEqual(['/b/enfant'])
  })
})

describe('useNiveaux — état initial', () => {
  it('chargement vaut true dès le premier rendu', async () => {
    let fin: (l: Brute[]) => void = () => undefined
    const vus: boolean[] = []
    function Espion({ source }: { source: SourceExplorateur<LigneDossier> }) {
      vus.push(useNiveaux(source).chargement)
      return null
    }
    await act(async () => {
      racine.render(<Espion source={{ racine: racineSource, enfants: () => new Promise<Brute[]>(res => { fin = res }) }} />)
    })
    expect(vus[0]).toBe(true)
    await act(async () => { fin([]) })
    expect(vus[vus.length - 1]).toBe(false)
  })
})
