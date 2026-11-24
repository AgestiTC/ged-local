/**
 * Tests — CollapsibleSection repliée en `hidden="until-found"` (backlog, 24/11/2026) : Ctrl+F trouve le
 * contenu replié et le navigateur déplie la section (`beforematch`) ; l'état React doit suivre.
 * Rendu réel (createRoot + act) : les effets posent l'attribut et l'écouteur.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

// setup.ts remplace useEffect/useRef par des bouchons (hooks appelés hors composant) : ici on veut
// le VRAI React, puisque c'est précisément l'effet et la ref qu'on vérifie.
vi.unmock('react')
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import CollapsibleSection, { valeurHiddenReplie } from '../../components/common/CollapsibleSection'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root

function simulerSupport() {
  if (!('onbeforematch' in document.body))
    Object.defineProperty(document.body, 'onbeforematch', { value: null, configurable: true, writable: true })
}

function rendre(el: JSX.Element) {
  act(() => { racine.render(el) })
}

const contenu = () => hote.querySelector('section > div') as HTMLDivElement | null
const chevronOuvert = () => hote.querySelector('button')?.getAttribute('aria-expanded') === 'true'

beforeEach(() => {
  localStorage.clear()
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  simulerSupport()
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
})

describe('valeurHiddenReplie', () => {
  it('until-found là où le navigateur connaît beforematch', () => {
    expect(valeurHiddenReplie()).toBe('until-found')
  })
  it('un hidden ordinaire ailleurs (Firefox/Safari anciens) : jamais de contenu replié affiché', () => {
    expect(valeurHiddenReplie({})).toBe('')
    expect(valeurHiddenReplie(null)).toBe('')
  })
})

describe('CollapsibleSection repliée', () => {
  it('garde le contenu dans le DOM, en hidden="until-found"', () => {
    rendre(<CollapsibleSection title="Titre" defaultOpen={false}><p>mot cherché</p></CollapsibleSection>)
    expect(contenu()?.getAttribute('hidden')).toBe('until-found')
    expect(contenu()?.textContent).toBe('mot cherché')
  })

  it('ouverte : aucun attribut hidden ; repliée au clic : until-found', () => {
    rendre(<CollapsibleSection title="Titre"><p>x</p></CollapsibleSection>)
    expect(contenu()?.hasAttribute('hidden')).toBe(false)
    act(() => { (hote.querySelector('button') as HTMLButtonElement).click() })
    expect(contenu()?.getAttribute('hidden')).toBe('until-found')
  })

  it('beforematch (Ctrl+F a trouvé) déplie la section, et le mémorise', () => {
    rendre(<CollapsibleSection id="essai" title="Titre" defaultOpen={false}><p>x</p></CollapsibleSection>)
    expect(chevronOuvert()).toBe(false)
    act(() => { contenu()!.dispatchEvent(new Event('beforematch')) })
    expect(contenu()?.hasAttribute('hidden')).toBe(false)
    expect(chevronOuvert()).toBe(true)
    expect(localStorage.getItem('collapse:essai')).toBe('1')
  })

  it('mode contrôlé : beforematch demande au parent d\'ouvrir', () => {
    const demandes: boolean[] = []
    rendre(<CollapsibleSection title="Titre" open={false} onToggle={n => demandes.push(n)}><p>x</p></CollapsibleSection>)
    act(() => { contenu()!.dispatchEvent(new Event('beforematch')) })
    expect(demandes).toEqual([true])
  })

  it('demonterSiReplie : rien de monté tant que c\'est replié (until-found rendrait le contenu)', () => {
    rendre(<CollapsibleSection title="Titre" defaultOpen={false} demonterSiReplie><p>x</p></CollapsibleSection>)
    expect(contenu()).toBeNull()
  })

  it('section masquée puis réaffichée : l\'attribut est reposé', () => {
    rendre(<CollapsibleSection title="Titre" defaultOpen={false} hidden><p>x</p></CollapsibleSection>)
    expect(contenu()).toBeNull()
    rendre(<CollapsibleSection title="Titre" defaultOpen={false}><p>x</p></CollapsibleSection>)
    expect(contenu()?.getAttribute('hidden')).toBe('until-found')
  })
})
