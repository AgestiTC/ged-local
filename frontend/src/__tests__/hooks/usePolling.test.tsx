/**
 * Tests — usePolling : relève périodique qui se tait (onglet caché, rien en cours), sans recouvrement.
 * Rendu réel (createRoot + act), faux minuteurs. Données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { usePolling, type OptionsPolling } from '../../hooks/usePolling'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
let cache = false

function Sonde({ fn, options }: { fn: () => unknown; options: OptionsPolling }) {
  usePolling(fn, options)
  return null
}

const monter = async (fn: () => unknown, options: OptionsPolling) => {
  await act(async () => { racine.render(<Sonde fn={fn} options={options} />) })
}
const avancer = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms) }) }
const basculer = async (hidden: boolean) => {
  cache = hidden
  await act(async () => { document.dispatchEvent(new Event('visibilitychange')) })
}

beforeEach(() => {
  vi.useFakeTimers()
  cache = false
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => cache })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => {
  act(() => racine.unmount()); hote.remove(); vi.useRealTimers()
})

describe('usePolling', () => {
  it('appelle tout de suite puis à chaque intervalle', async () => {
    const fn = vi.fn()
    await monter(fn, { intervalle: 1000 })
    expect(fn).toHaveBeenCalledTimes(1)
    await avancer(1000)
    expect(fn).toHaveBeenCalledTimes(2)
    await avancer(2000)
    expect(fn).toHaveBeenCalledTimes(4)
  })

  it("n'appelle rien quand l'onglet est caché, et reprend immédiatement au retour", async () => {
    const fn = vi.fn()
    await monter(fn, { intervalle: 1000 })
    expect(fn).toHaveBeenCalledTimes(1)
    await basculer(true)
    await avancer(10_000)
    expect(fn).toHaveBeenCalledTimes(1)
    await basculer(false)
    expect(fn).toHaveBeenCalledTimes(2)       // reprise immédiate, sans attendre l'intervalle
    await avancer(1000)
    expect(fn).toHaveBeenCalledTimes(3)
  })

  it('monté onglet caché : attend le retour pour appeler', async () => {
    cache = true
    const fn = vi.fn()
    await monter(fn, { intervalle: 1000 })
    await avancer(5000)
    expect(fn).not.toHaveBeenCalled()
    await basculer(false)
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it("ralentit à l'intervalle au repos quand rien ne tourne (défaut 4 ×)", async () => {
    const fn = vi.fn()
    await monter(fn, { intervalle: 1000, actif: false })
    expect(fn).toHaveBeenCalledTimes(1)
    await avancer(3999)
    expect(fn).toHaveBeenCalledTimes(1)
    await avancer(1)
    expect(fn).toHaveBeenCalledTimes(2)
  })

  it("respecte un intervalleAuRepos explicite et repasse au rythme normal quand actif", async () => {
    const fn = vi.fn()
    await monter(fn, { intervalle: 1000, intervalleAuRepos: 10_000, actif: false })
    await avancer(9000)
    expect(fn).toHaveBeenCalledTimes(1)
    await monter(fn, { intervalle: 1000, intervalleAuRepos: 10_000, actif: true })
    expect(fn).toHaveBeenCalledTimes(1)       // changement de rythme : on replanifie, sans rappeler aussitôt
    await avancer(1000)
    expect(fn).toHaveBeenCalledTimes(2)
  })

  it("ne recouvre pas : pas de nouvel appel tant que le précédent n'est pas fini", async () => {
    let fin: () => void = () => {}
    const fn = vi.fn(() => new Promise<void>(r => { fin = r }))
    await monter(fn, { intervalle: 1000 })
    await avancer(5000)
    expect(fn).toHaveBeenCalledTimes(1)
    await act(async () => { fin() })
    await avancer(1000)
    expect(fn).toHaveBeenCalledTimes(2)
  })

  it('un appel qui échoue ne tue pas la boucle', async () => {
    const fn = vi.fn().mockRejectedValueOnce(new Error('réseau')).mockResolvedValue(undefined)
    await monter(fn, { intervalle: 1000 })
    await avancer(1000)
    expect(fn).toHaveBeenCalledTimes(2)
  })

  it("appelle toujours la dernière version de fn", async () => {
    const a = vi.fn(); const b = vi.fn()
    await monter(a, { intervalle: 1000 })
    await monter(b, { intervalle: 1000 })
    await avancer(1000)
    expect(b).toHaveBeenCalled()
    expect(a).toHaveBeenCalledTimes(1)
  })

  it("nettoie à l'unmount : plus aucun appel, plus d'écouteur", async () => {
    const fn = vi.fn()
    await monter(fn, { intervalle: 1000 })
    await act(async () => { racine.unmount() })
    await avancer(5000)
    await basculer(false)
    expect(fn).toHaveBeenCalledTimes(1)
    racine = createRoot(hote)   // pour le démontage de afterEach
  })

  it("`desactive` : aucun appel, jusqu'à ce qu'il retombe", async () => {
    const fn = vi.fn()
    await monter(fn, { intervalle: 1000, desactive: true })
    await avancer(10_000)
    expect(fn).not.toHaveBeenCalled()
    await monter(fn, { intervalle: 1000, desactive: false, immediat: false })
    expect(fn).not.toHaveBeenCalled()         // `immediat: false` : premier appel à l'échéance
    await avancer(1000)
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it("`immediat: false` : pas d'appel au montage, premier appel après l'intervalle", async () => {
    const fn = vi.fn()
    await monter(fn, { intervalle: 1000, immediat: false })
    expect(fn).not.toHaveBeenCalled()
    await avancer(1000)
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it("`reveil` : un changement déclenche un relevé immédiat, pas le montage", async () => {
    const fn = vi.fn()
    const rendre = (reveil: number) => act(async () => { racine.render(<Sonde fn={fn} options={{ intervalle: 60_000, reveil }} />) })
    await rendre(0)
    expect(fn).toHaveBeenCalledTimes(1)
    await rendre(0)
    expect(fn).toHaveBeenCalledTimes(1)
    await rendre(1)
    expect(fn).toHaveBeenCalledTimes(2)       // sans attendre l'intervalle
  })
})
