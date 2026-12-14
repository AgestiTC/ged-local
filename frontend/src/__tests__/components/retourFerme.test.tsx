/** Tests — geste « retour » du téléphone : ferme ce qui est ouvert, puis seulement quitte la page. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { useState } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { useRetourFerme } from '../../hooks/useRetourFerme'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
let etat: Record<string, boolean>
let poser: (s: Record<string, boolean>) => void
const refuse = { actif: false }

function Page() {
  const [s, setS] = useState<Record<string, boolean>>({})
  etat = s
  poser = v => setS(x => ({ ...x, ...v }))
  useRetourFerme(!!s.volet, () => setS(x => ({ ...x, volet: false })))
  useRetourFerme(!!s.fenetre, () => { if (!refuse.actif) setS(x => ({ ...x, fenetre: false })) })
  return null
}
const ecran = (petit: boolean) => {
  window.matchMedia = vi.fn().mockReturnValue({ matches: petit }) as unknown as typeof window.matchMedia
}
const attendre = (ms = 120) => act(async () => { await new Promise(r => setTimeout(r, ms)) })
const mettre = async (s: Record<string, boolean>) => { await act(async () => poser(s)); await attendre() }
const retour = async () => { await act(async () => { window.history.back() }); await attendre(); await attendre(450) }
const volets = () => window.history.state?.volets ?? 0

beforeEach(async () => {
  ecran(true); refuse.actif = false
  window.history.pushState({ idx: 4, page: 'avant' }, '')
  window.history.pushState({ idx: 5, page: 'mails' }, '')
  hote = document.createElement('div'); racine = createRoot(hote)
  await act(async () => { racine.render(<Page />) })
})
afterEach(async () => { await act(async () => racine.unmount()); await attendre() })

describe('geste retour', () => {
  it('ferme le volet et reste sur la page ; le suivant la quitte', async () => {
    await mettre({ volet: true })
    expect(window.history.state).toEqual({ idx: 5, page: 'mails', volets: 1 })
    await retour()
    expect(etat.volet).toBe(false)
    expect(window.history.state.page).toBe('mails')
    await retour()
    expect(window.history.state.page).toBe('avant')
  })

  it('ferme d\'abord la fenêtre du dessus, puis le volet', async () => {
    await mettre({ volet: true })
    await mettre({ fenetre: true })
    expect(volets()).toBe(2)
    await retour()
    expect(etat).toMatchObject({ volet: true, fenetre: false })
    await retour()
    expect(etat.volet).toBe(false)
  })

  it('fermé par la croix : aucun « retour » sans effet ensuite', async () => {
    await mettre({ volet: true })
    await mettre({ volet: false })
    expect(volets()).toBe(0)
    await retour()
    expect(window.history.state.page).toBe('avant')
  })

  it('une fenêtre remplacée par une autre dans le même geste reste ouverte', async () => {
    await mettre({ volet: true })
    await mettre({ volet: false, fenetre: true })
    expect(etat.fenetre).toBe(true)
    expect(volets()).toBe(1)
  })

  it('fermeture refusée (envoi en cours) : la fenêtre reste et « retour » reste gardé', async () => {
    refuse.actif = true
    await mettre({ fenetre: true })
    await retour()
    expect(etat.fenetre).toBe(true)
    expect(volets()).toBe(1)
  })

  it('sur ordinateur, l\'historique n\'est pas touché', async () => {
    ecran(false)
    await mettre({ volet: true })
    expect(volets()).toBe(0)
  })
})
