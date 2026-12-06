/**
 * Tests — Modale (étape 9 du plan cohérence-structure) : fermeture (Échap, fond, ✕), état occupé,
 * rôle ARIA, focus déplacé puis rendu, autoFocus respecté, deux modales empilées.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import Modale from '../../components/common/Modale'
import { ConfirmationProvider, confirmerTexte } from '../../components/common/Confirmation'
import { ConfirmationSortieInternet, CLIC_IGNORE_MS } from '../../components/common/ConfirmationSortieInternet'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

/** Un vrai clic sur le fond : mousedown PUIS click sur lui. */
const clicFond = () => act(() => {
  const fond = hote.querySelector('[role="dialog"]')!.parentElement as HTMLElement
  fond.dispatchEvent(new MouseEvent('mousedown', { bubbles: true })); fond.click()
})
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
    clicFond(); expect(f).toHaveBeenCalledTimes(2)
    act(() => { (hote.querySelector('button[aria-label="Fermer"]') as HTMLElement).click() }); expect(f).toHaveBeenCalledTimes(3)
  })

  it('occupe : Échap, fond et ✕ sont inopérants', () => {
    const f = vi.fn()
    act(() => racine.render(<Modale titre="T" occupe onFermer={f}>x</Modale>))
    echap()
    clicFond()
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

  it("focus rendu au bouton d'ouverture même avec un champ autoFocus", () => {
    const declencheur = document.createElement('button'); document.body.appendChild(declencheur); declencheur.focus()
    act(() => racine.render(<Modale titre="T" onFermer={() => {}}><input id="auto" autoFocus /></Modale>))
    expect((document.activeElement as HTMLElement).id).toBe('auto')
    act(() => racine.render(<div />))
    expect(document.activeElement).toBe(declencheur)
    declencheur.remove()
  })

  it("un mousedown dans le panneau suivi d'un click sur le fond ne ferme pas", () => {
    const f = vi.fn()
    act(() => racine.render(<Modale titre="T" onFermer={f}><p id="dedans">x</p></Modale>))
    const fond = hote.querySelector('[role="dialog"]')!.parentElement as HTMLElement
    act(() => { (hote.querySelector('#dedans') as HTMLElement).dispatchEvent(new MouseEvent('mousedown', { bubbles: true })); fond.click() })
    expect(f).not.toHaveBeenCalled()
  })

  it('Confirmation ouverte au-dessus : un Échap ne ferme que la confirmation', async () => {
    const f = vi.fn()
    act(() => racine.render(<ConfirmationProvider><Modale titre="T" onFermer={f}>x</Modale></ConfirmationProvider>))
    let reponse: boolean | null = null
    await act(async () => { void confirmerTexte('Sûr ?').then(r => { reponse = r }) })
    expect(document.querySelector('[role="alertdialog"]')).not.toBeNull()
    await act(async () => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })) })
    expect(reponse).toBe(false)
    expect(f).not.toHaveBeenCalled()
    echap()
    expect(f).toHaveBeenCalledTimes(1)
  })

  it('focus initial : le champ de saisie, jamais le ✕ (Entrée ne doit pas fermer)', () => {
    act(() => racine.render(<Modale titre="T" onFermer={() => {}}><button type="button" id="b">ok</button><input id="champ" /></Modale>))
    expect(document.activeElement?.id).toBe('champ')
    expect(document.activeElement?.getAttribute('aria-label')).not.toBe('Fermer')
  })

  it('focus initial sans champ : le premier focalisable du corps, pas le ✕', () => {
    act(() => racine.render(<Modale titre="T" onFermer={() => {}}><button type="button" id="b">ok</button></Modale>))
    expect(document.activeElement?.id).toBe('b')
  })

  it("Confirmation : le nom accessible de l'alertdialog est son titre", async () => {
    act(() => racine.render(<ConfirmationProvider><p>page</p></ConfirmationProvider>))
    await act(async () => { void confirmerTexte('Supprimer ce dossier ?\nDétail.') })
    const d = document.querySelector('[role="alertdialog"]') as HTMLElement
    expect(d.getAttribute('aria-label') ?? '').toBe('')
    const nom = document.getElementById(d.getAttribute('aria-labelledby')!)?.textContent
    expect(nom).toBe('Supprimer ce dossier ?')
    await act(async () => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })) })
  })

  it("ConfirmationSortieInternet occupée : ni Échap ni clic sur le fond n'annulent", () => {
    vi.useFakeTimers()
    try {
      const annuler = vi.fn()
      act(() => racine.render(<ConfirmationSortieInternet titre="T" message="m" occupe onAnnuler={annuler} onConfirmer={() => {}} />))
      act(() => { vi.advanceTimersByTime(CLIC_IGNORE_MS + 50) })
      echap()
      const fond = hote.querySelector('[role="alertdialog"]')!.parentElement as HTMLElement
      act(() => { fond.dispatchEvent(new MouseEvent('mousedown', { bubbles: true })); fond.click() })
      expect(annuler).not.toHaveBeenCalled()
    } finally { vi.useRealTimers() }
  })
})
