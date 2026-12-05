/**
 * Tests — useGlisserDeposer (étape 9 du plan cohérence-structure). jsdom n'a ni DataTransfer ni
 * DragEvent : les gestionnaires sont appelés directement avec de faux événements.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { deplacerElement, TYPE_GLISSE_DEFAUT, useGlisserDeposer } from '../../hooks/useGlisserDeposer'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

type Item = { nature: 'a'; id: string } | { nature: 'b'; nom: string }
type Hook = ReturnType<typeof useGlisserDeposer<Item>>

let hote: HTMLDivElement
let racine: Root
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

function monter(options?: Parameters<typeof useGlisserDeposer<Item>>[0]) {
  const ref: { courant: Hook | null } = { courant: null }
  function Sonde() { ref.courant = useGlisserDeposer<Item>(options); return null }
  act(() => racine.render(<Sonde />))
  return ref as { courant: Hook }
}

function faux(over: Record<string, unknown> = {}) {
  const donnees: Record<string, string> = {}
  const dt = {
    effectAllowed: '', dropEffect: '', types: [] as string[],
    setData: vi.fn((t: string, v: string) => { donnees[t] = v; dt.types.push(t) }),
    getData: (t: string) => donnees[t] ?? '',
  }
  return { dataTransfer: dt, preventDefault: vi.fn(), stopPropagation: vi.fn(), relatedTarget: null, currentTarget: document.body, ...over } as never
}
const A: Item = { nature: 'a', id: 'x' }

describe('useGlisserDeposer', () => {
  it('dragstart : move, donnée écrite, élément gardé ; dragend remet à zéro', () => {
    const h = monter()
    const e = faux()
    act(() => { h.courant.source(A).onDragStart(e) })
    expect((e as never as { dataTransfer: { effectAllowed: string } }).dataTransfer.effectAllowed).toBe('move')
    expect((e as never as { dataTransfer: { setData: ReturnType<typeof vi.fn> } }).dataTransfer.setData).toHaveBeenCalledWith(TYPE_GLISSE_DEFAUT, '1')
    expect(h.courant.pris).toEqual(A); expect(h.courant.enCours).toBe(true)
    act(() => { h.courant.source(A).onDragEnd() })
    expect(h.courant.pris).toBeNull(); expect(h.courant.enCours).toBe(false)
  })

  it('dragover : rien si rien n\'est pris ; sinon preventDefault + survol ; marquer:false', () => {
    const h = monter()
    const deposer = vi.fn()
    const e0 = faux()
    act(() => { h.courant.cible('t', deposer).onDragOver(e0) })
    expect((e0 as never as { preventDefault: ReturnType<typeof vi.fn> }).preventDefault).not.toHaveBeenCalled()
    act(() => { h.courant.source(A).onDragStart(faux()) })
    const e1 = faux()
    act(() => { h.courant.cible('t', deposer, { arreterPropagation: true }).onDragOver(e1) })
    const x = e1 as never as { preventDefault: ReturnType<typeof vi.fn>; stopPropagation: ReturnType<typeof vi.fn>; dataTransfer: { dropEffect: string } }
    expect(x.preventDefault).toHaveBeenCalled(); expect(x.stopPropagation).toHaveBeenCalled()
    expect(x.dataTransfer.dropEffect).toBe('move'); expect(h.courant.survol).toBe('t')
    act(() => { h.courant.cible('u', deposer, { marquer: false }).onDragOver(faux()) })
    expect(h.courant.survol).toBe('t')
  })

  it('accepte : une cible qui refuse laisse remonter (pas de preventDefault, pas de dépôt)', () => {
    const h = monter()
    const deposer = vi.fn()
    act(() => { h.courant.source(A).onDragStart(faux()) })
    const e = faux()
    act(() => { h.courant.cible('t', deposer, { accepte: it => it?.nature === 'b' }).onDrop(e) })
    expect((e as never as { preventDefault: ReturnType<typeof vi.fn> }).preventDefault).not.toHaveBeenCalled()
    expect(deposer).not.toHaveBeenCalled()
    expect(h.courant.pris).toEqual(A)
  })

  it('drop : remise à zéro puis onDeposer(élément pris)', () => {
    const h = monter()
    const deposer = vi.fn()
    act(() => { h.courant.source(A).onDragStart(faux()) })
    act(() => { h.courant.cible('t', deposer).onDragOver(faux()) })
    act(() => { h.courant.cible('t', deposer).onDrop(faux()) })
    expect(deposer).toHaveBeenCalledWith(A)
    expect(h.courant.pris).toBeNull(); expect(h.courant.survol).toBeNull()
  })

  it('dragleave : ignoré vers un descendant, efface le survol sinon', () => {
    const h = monter()
    act(() => { h.courant.source(A).onDragStart(faux()) })
    act(() => { h.courant.cible('t', vi.fn()).onDragOver(faux()) })
    const enfant = document.createElement('span'); document.body.appendChild(enfant)
    act(() => { h.courant.cible('t', vi.fn()).onDragLeave(faux({ relatedTarget: enfant })) })
    expect(h.courant.survol).toBe('t')
    act(() => { h.courant.cible('t', vi.fn()).onDragLeave(faux({ relatedTarget: null })) })
    expect(h.courant.survol).toBeNull()
    enfant.remove()
  })

  it('glissé étranger : reconnu par types, relu par lire', () => {
    const h = monter({ reconnait: t => t.includes('x/etranger'), lire: dt => (dt.getData('x/etranger') ? { nature: 'b', nom: dt.getData('x/etranger') } : null) })
    const deposer = vi.fn()
    const e = faux(); (e as never as { dataTransfer: { types: string[] } }).dataTransfer.types.push('x/etranger')
    ;(e as never as { dataTransfer: { getData: (t: string) => string } }).dataTransfer.getData = (t: string) => (t === 'x/etranger' ? 'S' : '')
    act(() => { h.courant.cible('t', deposer).onDrop(e) })
    expect(deposer).toHaveBeenCalledWith({ nature: 'b', nom: 'S' })
  })

  it('actif=false : tout est inerte ; desactive : draggable=false', () => {
    const h = monter({ actif: false })
    expect(h.courant.source(A).draggable).toBe(false)
    const deposer = vi.fn()
    act(() => { h.courant.cible('t', deposer).onDrop(faux()) })
    expect(deposer).not.toHaveBeenCalled()
    const h2 = monter()
    expect(h2.courant.source(A).draggable).toBe(true)
    expect(h2.courant.source(A, { desactive: true }).draggable).toBe(false)
  })

  it('annuler remet tout à zéro', () => {
    const h = monter()
    act(() => { h.courant.source(A).onDragStart(faux()) })
    act(() => { h.courant.annuler() })
    expect(h.courant.pris).toBeNull()
  })
})

describe('deplacerElement', () => {
  it('déplace, transforme, et renvoie la même liste si rien ne bouge', () => {
    const l = ['a', 'b', 'c']
    expect(deplacerElement(l, 0, 2)).toEqual(['b', 'c', 'a'])
    expect(deplacerElement(l, 2, 0, x => x.toUpperCase())).toEqual(['C', 'a', 'b'])
    expect(deplacerElement(l, 1, 1)).toBe(l)
    expect(deplacerElement(l, 5, 0)).toBe(l)
    expect(l).toEqual(['a', 'b', 'c'])
  })
})
