/**
 * Tests — Mes mails : volets réglables (liste | lecture) et icône ✉ (non-lus ; prioritaires non traités, D9).
 * Rendu réel (createRoot + act), API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ tableau: vi.fn() }))
vi.mock('../../api', () => ({ mailApi: api }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import { useRef } from 'react'
import BoutonMails from '../../components/layout/BoutonMails'
import SeparateurVolets, { useLargeurVolet } from '../../components/common/SeparateurVolets'
import { bornerPourcent, lirePourcent, pourcentDepuisPointeur, type BornesVolet } from '../../utils/volets'
import { libellePastille } from '../../utils/mails'
import { useMailsEnteteStore, type CompteursMailsEntete } from '../../stores/mailsEnteteStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const B: BornesVolet = { min: 25, max: 70, defaut: 40 }
let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  window.localStorage.clear()
  api.tableau.mockReset()
})
afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
})

describe('volets : fonctions pures', () => {
  it('borne la largeur et retombe sur le défaut si illisible', () => {
    expect(bornerPourcent(10, B)).toBe(25)
    expect(bornerPourcent(90, B)).toBe(70)
    expect(bornerPourcent(55.55, B)).toBe(55.6)
    expect(bornerPourcent(Number.NaN, B)).toBe(40)
  })
  it('convertit la position du pointeur en % de la zone', () => {
    expect(pourcentDepuisPointeur(600, 100, 1000, B)).toBe(50)
    expect(pourcentDepuisPointeur(50, 100, 1000, B)).toBe(25)        // à gauche de la zone : borne basse
    expect(pourcentDepuisPointeur(600, 100, 0, B)).toBe(40)          // zone sans largeur : défaut
  })
  it('relit le réglage mémorisé', () => {
    expect(lirePourcent('55', B)).toBe(55)
    expect(lirePourcent(null, B)).toBe(40)
    expect(lirePourcent('abc', B)).toBe(40)
    expect(lirePourcent('5', B)).toBe(25)
  })
})

function Banc() {
  const zone = useRef<HTMLDivElement>(null)
  const [v, setV] = useLargeurVolet('test.volet', B)
  return (
    <div ref={zone}>
      <span data-testid="valeur">{v}</span>
      <SeparateurVolets zone={zone} valeur={v} bornes={B} onChange={setV} libelle="Largeur de la liste" />
    </div>
  )
}

describe('séparateur', () => {
  const sep = () => hote.querySelector('[role="separator"]') as HTMLElement
  const valeur = () => hote.querySelector('[data-testid="valeur"]')?.textContent
  const touche = async (key: string) => {
    await act(async () => { sep().dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })) })
  }

  it('clavier, bornes, double-clic, et mémorisation dans le navigateur', async () => {
    await act(async () => { racine.render(<Banc />) })
    expect(valeur()).toBe('40')
    expect(sep().getAttribute('aria-valuenow')).toBe('40')
    await touche('ArrowRight'); await touche('ArrowRight')
    expect(valeur()).toBe('44')
    expect(window.localStorage.getItem('test.volet')).toBe('44')
    await touche('End')
    expect(valeur()).toBe('70')
    await touche('Home')
    expect(valeur()).toBe('25')
    await act(async () => { sep().dispatchEvent(new MouseEvent('dblclick', { bubbles: true })) })
    expect(valeur()).toBe('40')
  })

  it('reprend la largeur mémorisée au prochain affichage', async () => {
    window.localStorage.setItem('test.volet', '62')
    await act(async () => { racine.render(<Banc />) })
    expect(valeur()).toBe('62')
  })
})

describe('icône ✉ Mes mails', () => {
  // Les compteurs arrivent avec la cloche (D9) : le test les pose dans le store, comme elle.
  const relire = vi.fn()
  const rendre = async (compteurs: CompteursMailsEntete | null) => {
    useMailsEnteteStore.setState({ compteurs, relire })
    await act(async () => { racine.render(<MemoryRouter><BoutonMails /></MemoryRouter>) })
    await attendre()
  }

  it('pastille bleue des non-lus, lien vers Mes mails', async () => {
    await rendre({ boites: 1, non_lus: 7, prioritaires: 0 })
    const lien = hote.querySelector('a') as HTMLAnchorElement
    expect(lien.getAttribute('href')).toBe('/mails')
    expect(lien.textContent).toBe('7')
    expect(lien.querySelector('span')?.className).toContain('bg-blue-600')
    expect(lien.getAttribute('aria-label')).toBe('Mes mails — 7 non lus')
    expect(relire).toHaveBeenCalled()   // relu à l'affichage (et à chaque changement de page)
    expect(api.tableau).not.toHaveBeenCalled()   // plus d'interrogation propre au ✉
  })

  it('D9 : pastille ROUGE des prioritaires non traités, lien filtré sur « Prioritaire »', async () => {
    await rendre({ boites: 2, non_lus: 7, prioritaires: 2 })
    const lien = hote.querySelector('a') as HTMLAnchorElement
    expect(lien.getAttribute('href')).toBe('/mails?categorie=prioritaire')
    expect(lien.textContent).toBe('2')
    expect(lien.querySelector('span')?.className).toContain('bg-red-600')
    expect(lien.getAttribute('aria-label')).toBe('Mes mails — 2 prioritaires non traités · 7 non lus')
  })

  it('le compteur baisse quand un mail est traité, sans recharger', async () => {
    await rendre({ boites: 1, non_lus: 0, prioritaires: 1 })
    expect(hote.querySelector('a')?.textContent).toBe('1')
    // La cloche relue pose les nouveaux compteurs. (setup.ts lit zustand par instantané, sans abonnement :
    // on redessine à la main ; dans l'appli, zustand redessine seul.)
    useMailsEnteteStore.getState().poser({ boites: 1, non_lus: 0, prioritaires: 0 })
    await act(async () => { racine.render(<MemoryRouter><BoutonMails /></MemoryRouter>) })
    const lien = hote.querySelector('a') as HTMLAnchorElement
    expect(lien.textContent).toBe('')
    expect(lien.getAttribute('href')).toBe('/mails')
  })

  it('pas de pastille à 0, « 99+ » au-delà de 99', async () => {
    await rendre({ boites: 1, non_lus: 0, prioritaires: 0 })
    expect(hote.querySelector('a')?.textContent).toBe('')
    expect(libellePastille(150)).toBe('99+')
    expect(libellePastille(1)).toBe('1')
    expect(libellePastille(-3)).toBe('')
    expect(libellePastille(undefined)).toBe('')
  })

  it('invisible sans boîte connectée, ou sans session (compteurs absents)', async () => {
    await rendre({ boites: 0, non_lus: 0, prioritaires: 0 })
    expect(hote.querySelector('a')).toBeNull()
    await rendre(null)
    expect(hote.querySelector('a')).toBeNull()
  })
})
