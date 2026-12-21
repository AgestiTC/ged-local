/**
 * Tests — lien « Comment ça marche ? » du réglage IA GECO vers la page d'aide du wiki (jsdom).
 * Montage réel : le rendu statique lirait l'état INITIAL des stores, pas celui posé par le test.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'

vi.mock('../../components/ia/BoutonIaDestination', () => ({ default: () => null }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: () => {}, error: () => {} }) }))

import { ReglageIaGeco } from '../../components/ia/ReglageIaGeco'
import { useAuthStore } from '../../stores/authStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

describe('réglage IA GECO : lien vers l’aide', () => {
  let hote: HTMLDivElement
  let racine: Root
  beforeEach(() => { hote = document.createElement('div'); racine = createRoot(hote) })
  afterEach(() => { act(() => racine.unmount()); useAuthStore.setState({ wikiUrl: null }) })

  const lien = (wikiUrl: string | null) => {
    useAuthStore.setState({ wikiUrl })
    act(() => racine.render(<ReglageIaGeco externes={[]} externesEtat="disponible" />))
    return hote.querySelector('a')
  }

  it('ouvre la page du wiki, trouvée par son titre exact, dans un nouvel onglet', () => {
    const a = lien('https://wiki.exemple/')
    expect(a?.textContent).toBe('Comment ça marche ?')
    expect(a?.target).toBe('_blank')
    const url = new URL(a!.href)
    expect(url.origin + url.pathname).toBe('https://wiki.exemple/search')
    expect(url.searchParams.get('term')).toBe('"IA GECO : l\'IA de secours quand PC-GAME est arrêté"')
  })

  it('aucun lien quand le wiki n’est pas réglé', () => {
    expect(lien(null)).toBeNull()
  })
})
