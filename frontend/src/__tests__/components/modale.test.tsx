/**
 * Tests — Modale (étape 9 du plan cohérence-structure) : fermeture (Échap, fond, ✕), état occupé,
 * rôle ARIA, focus déplacé puis rendu, autoFocus respecté, deux modales empilées.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import Modale from '../../components/common/Modale'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const echap = () => act(() => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })) })

describe('Modale', () => {
  it('rôle dialog, aria-modal, nommée par son titre (aria-labelledby)', () => {
    act(() => racine.render(<Modale titre="Mon titre" onFermer={() => {}}><p>corps</p></Modale>))
    const d = hote.querySelector('[role="dialog"]')!
    expect(d.getAttribute('aria-modal')).toBe('true')
    const id = d.getAttribute('aria-labelledby')!
    expect(document.getElementById(id)?.textContent).toBe('Mon titre')
    expect(d.getAttribute('aria-label')).toBeNull()
  })

  it('etiquette → aria-label, role alertdialog', () => {
    act(() => racine.render(<Modale titre="T" etiquette="Mes alertes" role="alertdialog" onFermer={() => {}}>x</Modale>))
    const d = hote.querySelector('[role="alertdialog"][aria-label="Mes alertes"]')
    expect(d).not.toBeNull()
    expect(d!.getAttribute('aria-labelledby')).toBeNull()
  })

  it('Échap, clic sur le fond et ✕ ferment ; clic dans le panneau non', () => {
    const f = vi.fn()
    act(() => racine.render(<Modale titre="T" onFermer={f}><p id="dedans">corps</p></Modale>))
    echap(); expect(f).toHaveBeenCalledTimes(1)
    act(() => { (hote.querySelector('#dedans') as HTMLElement).click() }); expect(f).toHaveBeenCalledTimes(1)
    act(() => { (hote.querySelector('[role="dialog"]')!.parentElement as HTMLElement).click() }); expect(f).toHaveBeenCalledTimes(2)
    act(() => { (hote.querySelector('button[aria-label="Fermer"]') as HTMLElement).click() }); expect(f).toHaveBeenCalledTimes(3)
  })

  it('occupe : Échap, fond et ✕ sont inopérants', () => {
    const f = vi.fn()
    act(() => racine.render(<Modale titre="T" occupe onFermer={f}>x</Modale>))
    echap()
    act(() => { (hote.querySelector('[role="dialog"]')!.parentElement as HTMLElement).click() })
    expect(hote.querySelector('button[aria-label="Fermer"]')).toBeNull()
    expect(f).not.toHaveBeenCalled()
  })

  it('focus : déplacé dans le panneau, puis rendu à la fermeture', () => {
    const declencheur = document.createElement('button'); document.body.appendChild(declencheur); declencheur.focus()
    act(() => racine.render(<Modale titre="T" onFermer={() => {}}><input id="champ" /></Modale>))
    expect(hote.querySelector('[role="dialog"]')!.contains(document.activeElement)).toBe(true)
    act(() => racine.render(<div />))
    expect(document.activeElement).toBe(declencheur)
    declencheur.remove()
  })

  it('un élément déjà focalisé (autoFocus) est respecté', () => {
    act(() => racine.render(<Modale titre="T" onFermer={() => {}}><button type="button">un</button><input id="auto" autoFocus /></Modale>))
    expect((document.activeElement as HTMLElement).id).toBe('auto')
  })

  it('deux modales empilées : Échap ne ferme que celle du dessus', () => {
    const bas = vi.fn(), haut = vi.fn()
    act(() => racine.render(
      <><Modale titre="Bas" onFermer={bas}>a</Modale><Modale titre="Haut" onFermer={haut}>b</Modale></>))
    echap(); expect(haut).toHaveBeenCalledTimes(1); expect(bas).not.toHaveBeenCalled()
  })

  it('actions : pied rendu', () => {
    act(() => racine.render(<Modale titre="T" onFermer={() => {}} actions={<button type="button" id="ok">OK</button>}>x</Modale>))
    expect(hote.querySelector('#ok')).not.toBeNull()
  })
})
