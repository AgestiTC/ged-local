/**
 * Scènes animées qui traversent la barre (Père Noël, boules de neige, chauve-souris…) :
 * lancées après un délai aléatoire, jamais si réduction des animations / interrupteur coupé /
 * thème neutre / onglet caché, timers nettoyés, aucun clic capté, SVG embarqué seulement.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')   // le setup global neutralise useEffect : ici on veut les vrais effets

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { renderToStaticMarkup } from 'react-dom/server'
import ScenesBarre, { SCENES, DELAI_PREMIER_MS, DELAI_ENTRE_MS } from '../../themes/ScenesBarre'
import { DECORS, Particules } from '../../themes/Frise'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
let reduit = false
let cache = false

const rendre = (props: Partial<React.ComponentProps<typeof ScenesBarre>> = {}) =>
  act(() => { racine.render(<ScenesBarre theme="noel" actif alea={() => 0} {...props} />) })
const scene = () => hote.querySelector('[data-scene]')
/** Juste après la 1re apparition quand alea = 0 (délai minimal). */
const LANCE = () => DELAI_PREMIER_MS[0] + 100
const avancer = (ms: number) => act(() => { vi.advanceTimersByTime(ms) })

beforeEach(() => {
  vi.useFakeTimers()
  reduit = false
  cache = false
  window.matchMedia = vi.fn((q: string) => ({
    matches: q.includes('prefers-reduced-motion') ? reduit : false,
    addEventListener: vi.fn(), removeEventListener: vi.fn(),
  })) as unknown as typeof window.matchMedia
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => cache })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => {
  act(() => racine.unmount()); hote.remove()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('catalogue des scènes', () => {
  it('Noël : le traîneau et les boules de neige ; jamais de scène pour un thème sans décor', () => {
    const ids = SCENES.noel.map(s => s.id)
    expect(ids).toEqual(expect.arrayContaining(['traineau', 'boules-de-neige']))
    for (const t of Object.keys(SCENES)) expect(DECORS[t]).toBeDefined()
    expect(SCENES.neutre).toBeUndefined()
  })

  it('chaque scène est un SVG embarqué : aucune URL, aucune image, aucun clic capté', () => {
    for (const [theme, liste] of Object.entries(SCENES)) {
      for (const s of liste) {
        const html = renderToStaticMarkup(<>{s.rendu}</>)
        expect(html, `${theme}/${s.id}`).toContain('<svg')
        expect(html, `${theme}/${s.id}`).not.toMatch(/https?:|<img|<image|xlink:href|href=|url\(http|<foreignObject/i)
        expect(html, `${theme}/${s.id}`).toContain('pointer-events-none')
        expect(s.duree).toBeGreaterThanOrEqual(8)
        expect(s.duree).toBeLessThanOrEqual(12)
      }
    }
  })
})

describe('lancement', () => {
  it('rien au départ, puis une scène après le délai de première apparition', async () => {
    await rendre()
    expect(scene()).toBeNull()
    await avancer(LANCE())
    const s = scene()!
    expect(s).not.toBeNull()
    expect(s.getAttribute('aria-hidden')).toBe('true')
    expect(s.className).toContain('pointer-events-none')
    expect(s.querySelector('svg')!.getAttribute('class')).toContain('pointer-events-none')
  })

  it('délai de première apparition : alea à 0 → minimum, pas de scène avant', async () => {
    await rendre()
    await avancer(DELAI_PREMIER_MS[0] - 100)
    expect(scene()).toBeNull()
    await avancer(200)
    expect(scene()).not.toBeNull()
  })

  it('la scène disparaît au bout de sa durée, puis la suivante revient dans l’intervalle 45 s – 3 min', async () => {
    expect(DELAI_ENTRE_MS).toEqual([45_000, 180_000])
    const debut = DELAI_PREMIER_MS[0]                   // alea = 0 → délais minimaux
    const fin = debut + SCENES.noel[0].duree * 1000
    const prochain = fin + DELAI_ENTRE_MS[0]
    await rendre()
    await avancer(debut + 100)
    expect(scene()).not.toBeNull()
    await avancer(fin + 100 - (debut + 100))
    expect(scene()).toBeNull()
    await avancer(prochain - 100 - (fin + 100))         // trop tôt : 45 s mini après la FIN de la scène
    expect(scene()).toBeNull()
    await avancer(300)
    expect(scene()).not.toBeNull()
  })

  it('le hasard choisit la scène : alea bas = traîneau, alea haut = boules de neige', async () => {
    await rendre({ alea: () => 0 })
    await avancer(LANCE())
    expect(scene()!.getAttribute('data-scene')).toBe(SCENES.noel[0].id)
    act(() => racine.unmount()); racine = createRoot(hote)
    await rendre({ alea: () => 0.999 })
    await avancer(DELAI_PREMIER_MS[1] + 10)
    expect(scene()!.getAttribute('data-scene')).toBe(SCENES.noel[SCENES.noel.length - 1].id)
  })

  it('utilise Math.random quand alea n’est pas fourni', async () => {
    const alea = vi.spyOn(Math, 'random').mockReturnValue(0)
    await act(async () => { racine.render(<ScenesBarre theme="noel" actif />) })
    await avancer(LANCE())
    expect(alea).toHaveBeenCalled()
    expect(scene()).not.toBeNull()
  })

  it('les autres thèmes décorés ont leur scène', async () => {
    for (const t of ['halloween', 'paques', 'ete', 'nouvel-an', 'mardi-gras', 'epiphanie', 'chandeleur', 'rentree']) {
      expect(SCENES[t]?.length, t).toBeGreaterThan(0)
    }
    await rendre({ theme: 'halloween' })
    await avancer(LANCE())
    expect(scene()!.getAttribute('data-scene')).toBe(SCENES.halloween[0].id)
  })
})

describe('jamais de scène', () => {
  const rien = async () => {
    await avancer(DELAI_PREMIER_MS[1] + DELAI_ENTRE_MS[1] + 20_000)
    expect(scene()).toBeNull()
    expect(vi.getTimerCount()).toBe(0)
  }

  it('thème neutre ou sans scène', async () => {
    await rendre({ theme: 'neutre' }); await rien()
    await rendre({ theme: 'inconnu' }); await rien()
  })

  it('interrupteur coupé', async () => {
    await rendre({ actif: false }); await rien()
  })

  it('le système demande de réduire les animations', async () => {
    reduit = true
    await rendre(); await rien()
  })

  it('réduction demandée entre-temps : la scène prévue n’est pas lancée', async () => {
    await rendre()
    reduit = true
    await avancer(LANCE())
    expect(scene()).toBeNull()
  })

  it('onglet caché : rien n’est lancé, la planification continue et la scène vient au retour', async () => {
    cache = true
    await rendre()
    await avancer(LANCE())
    expect(scene()).toBeNull()
    cache = false
    await avancer(DELAI_ENTRE_MS[0])                    // alea = 0 : la tentative suivante tombe 45 s plus tard
    expect(scene()).not.toBeNull()
  })

  it('matchMedia absent (vieux navigateur) : on joue la scène sans planter', async () => {
    ;(window as { matchMedia?: unknown }).matchMedia = undefined
    await rendre()
    await avancer(LANCE())
    expect(scene()).not.toBeNull()
  })
})

describe('nettoyage', () => {
  it('démontage : plus aucun timer, plus de scène', async () => {
    await rendre()
    expect(vi.getTimerCount()).toBeGreaterThan(0)
    await act(async () => racine.unmount())
    expect(vi.getTimerCount()).toBe(0)
    racine = createRoot(hote)
  })

  it('démontage pendant une scène : timers de fin nettoyés', async () => {
    await rendre()
    await avancer(LANCE())
    expect(scene()).not.toBeNull()
    await act(async () => racine.unmount())
    expect(vi.getTimerCount()).toBe(0)
    racine = createRoot(hote)
  })

  it('interrupteur coupé en cours de route : la scène s’en va et les timers aussi', async () => {
    await rendre()
    await avancer(LANCE())
    await rendre({ actif: false })
    expect(scene()).toBeNull()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('changement de thème : l’ancienne planification est annulée', async () => {
    await rendre({ theme: 'noel' })
    await rendre({ theme: 'neutre' })
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('neige et confettis dans la barre', () => {
  it('zone « barre » : calque borné à la barre, sans clic, décoratif', () => {
    const html = renderToStaticMarkup(<Particules theme="noel" zone="barre" />)
    expect(html).toContain('data-particules="neige"')
    expect(html).toContain('absolute')
    expect(html).not.toContain('fixed')
    expect(html).toContain('pointer-events-none')
    expect(html).toContain('aria-hidden="true"')
    expect(html).toContain('overflow-hidden')
  })

  it('zone par défaut inchangée (plein écran) ; rien pour un thème sans particules', () => {
    expect(renderToStaticMarkup(<Particules theme="noel" />)).toContain('fixed inset-0')
    expect(renderToStaticMarkup(<Particules theme="ete" zone="barre" />)).toBe('')
  })
})

describe('animation composée par le navigateur (pas de recalcul de mise en page)', () => {
  it('la traversée ne pose aucun `left` en ligne : elle couvre la barre et glisse en translateX', async () => {
    await rendre({ alea: () => 0 })
    await avancer(LANCE())
    const el = scene() as HTMLElement
    expect(el.className).toContain('scene-traverse')
    expect(el.style.left).toBe('')
  })

  it('index.css : la traversée anime `transform`, jamais `left`', async () => {
    const { readFileSync } = await import('node:fs')
    const { resolve } = await import('node:path')
    const css = readFileSync(resolve(__dirname, '../../index.css'), 'utf-8')
    const images = css.match(/@keyframes scene-traverse\s*\{[^@]*?\}\s*\}/)?.[0] ?? ''
    expect(images).toMatch(/translateX\(-180px\)/)
    expect(images).toMatch(/translateX\(100%\)/)
    expect(images).not.toMatch(/\bleft\s*:/)
  })
})

describe('Jour de l’an', () => {
  it('un feu d’artifice, ponctuel, qui éclate en gerbes de couleur', async () => {
    const feu = SCENES['nouvel-an']?.find(sc => sc.id === 'feu-d-artifice')
    expect(feu?.mode).toBe('ponctuelle')
    const html = renderToStaticMarkup(<>{feu!.rendu}</>)
    expect((html.match(/scene-gerbe/g) ?? []).length).toBeGreaterThanOrEqual(3)
    expect(html).toContain('scene-fusee')
    await rendre({ theme: 'nouvel-an' })
    await avancer(LANCE())
    expect(scene()!.getAttribute('data-scene')).toBe('feu-d-artifice')
  })

  it('index.css : les gerbes et les fusées animent transform et opacity seulement', async () => {
    const { readFileSync } = await import('node:fs')
    const { resolve } = await import('node:path')
    const css = readFileSync(resolve(__dirname, '../../index.css'), 'utf-8')
    for (const nom of ['scene-gerbe', 'scene-fusee']) {
      const images = css.match(new RegExp(`@keyframes ${nom}\\s*\\{[^@]*?\\}\\s*\\}`))?.[0] ?? ''
      expect(images, nom).toMatch(/transform/)
      expect(images, nom).not.toMatch(/\b(left|top|width|height)\s*:/)
    }
  })
})

describe('Mardi gras', () => {
  it('un char de carnaval traverse la barre : masque, roues qui tournent, confettis', async () => {
    const char = SCENES['mardi-gras']?.find(sc => sc.id === 'char-carnaval')
    expect(char?.mode).toBe('traverse')
    const html = renderToStaticMarkup(<>{char!.rendu}</>)
    expect(html).toContain('scene-roue')
    expect((html.match(/scene-confetti/g) ?? []).length).toBeGreaterThanOrEqual(5)
    await rendre({ theme: 'mardi-gras' })
    await avancer(LANCE())
    expect(scene()!.getAttribute('data-scene')).toBe('char-carnaval')
  })

  it('le char reste dans le départ hors champ (≤ 180 px de large)', () => {
    const char = SCENES['mardi-gras']!.find(sc => sc.id === 'char-carnaval')!
    const largeur = Number(renderToStaticMarkup(<>{char.rendu}</>).match(/<svg[^>]*width="([\d.]+)"/)?.[1])
    expect(largeur).toBeGreaterThan(0)
    expect(largeur).toBeLessThanOrEqual(180)
  })

  it('index.css : roues et confettis animent transform et opacity seulement', async () => {
    const { readFileSync } = await import('node:fs')
    const { resolve } = await import('node:path')
    const css = readFileSync(resolve(__dirname, '../../index.css'), 'utf-8')
    for (const nom of ['scene-roue', 'scene-confetti']) {
      const images = css.match(new RegExp(`@keyframes ${nom}\\s*\\{[^@]*?\\}\\s*\\}`))?.[0] ?? ''
      expect(images, nom).toMatch(/transform/)
      expect(images, nom).not.toMatch(/\b(left|top|width|height)\s*:/)
    }
  })
})

describe('Épiphanie, Chandeleur, rentrée', () => {
  const CAS: [string, string, 'traverse' | 'ponctuelle', string[]][] = [
    ['epiphanie', 'rois-mages', 'traverse', ['scene-etoile', 'scene-galop']],
    ['chandeleur', 'crepe-sautee', 'ponctuelle', ['scene-crepe']],
    ['rentree', 'avion-papier', 'traverse', ['scene-vol']],
  ]

  it.each(CAS)('%s : la scène %s (%s) avec ses animations', async (theme, id, mode, classes) => {
    const sc = SCENES[theme]?.find(x => x.id === id)
    expect(sc?.mode).toBe(mode)
    const html = renderToStaticMarkup(<>{sc!.rendu}</>)
    for (const c of classes) expect(html, c).toContain(c)
    const largeur = Number(html.match(/<svg[^>]*width="([\d.]+)"/)?.[1])
    expect(largeur).toBeGreaterThan(0)
    expect(largeur).toBeLessThanOrEqual(180)
    await rendre({ theme })
    await avancer(LANCE())
    expect(scene()!.getAttribute('data-scene')).toBe(id)
  })

  it('toutes les fêtes décorées ont désormais une scène', () => {
    for (const t of Object.keys(DECORS)) expect(SCENES[t]?.length, t).toBeGreaterThan(0)
  })

  it('index.css : étoile et crêpe animent transform et opacity seulement', async () => {
    const { readFileSync } = await import('node:fs')
    const { resolve } = await import('node:path')
    const css = readFileSync(resolve(__dirname, '../../index.css'), 'utf-8')
    for (const nom of ['scene-etoile', 'scene-crepe']) {
      const images = css.match(new RegExp(`@keyframes ${nom}\\s*\\{[^@]*?\\}\\s*\\}`))?.[0] ?? ''
      expect(images, nom).toMatch(/transform/)
      expect(images, nom).not.toMatch(/\b(left|top|width|height)\s*:/)
    }
  })
})

describe('neige dans la barre : chute lente', () => {
  it('chaque flocon met 8 à 12 s à traverser la barre, avec des vitesses variées', () => {
    const html = renderToStaticMarkup(<Particules theme="noel" zone="barre" />)
    const durees = [...html.matchAll(/animation-duration:\s*([\d.]+)s/g)].map(m => Number(m[1]))
    expect(durees.length).toBeGreaterThan(0)
    for (const d of durees) {
      expect(d).toBeGreaterThanOrEqual(8)
      expect(d).toBeLessThanOrEqual(12)
    }
    expect(new Set(durees).size).toBeGreaterThan(2)
  })
})

describe('neige dans la barre : flocons un peu plus gros', () => {
  it('chaque flocon fait 6 à 9 px, de tailles variées ; les confettis ne changent pas', () => {
    const html = renderToStaticMarkup(<Particules theme="noel" zone="barre" />)
    const tailles = [...html.matchAll(/width:\s*([\d.]+)px/g)].map(m => Number(m[1]))
    expect(tailles.length).toBeGreaterThan(0)
    for (const t of tailles) {
      expect(t).toBeGreaterThanOrEqual(6)
      expect(t).toBeLessThanOrEqual(9)
    }
    expect(new Set(tailles).size).toBeGreaterThan(2)
    const confettis = renderToStaticMarkup(<Particules theme="nouvel-an" zone="barre" />)
    for (const m of confettis.matchAll(/width:\s*([\d.]+)px/g)) expect(Number(m[1])).toBe(6)
  })
})
