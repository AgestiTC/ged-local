import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
vi.unmock('react')
import { act } from 'react-dom/test-utils'
import { createRoot, type Root } from 'react-dom/client'
import { ToastProvider, useToast } from '../../components/common/Toast'

function Boutons() {
  const toast = useToast()
  return <><button id="e" onClick={() => toast.error('carte occupée')} /><button id="r" onClick={() => toast.success('fait')} /></>
}

describe('durée des messages', () => {
  let racine: Root, boite: HTMLDivElement
  beforeEach(() => {
    ;(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true
    vi.useFakeTimers()
    boite = document.createElement('div'); document.body.appendChild(boite); racine = createRoot(boite)
  })
  afterEach(() => { act(() => racine.unmount()); boite.remove(); vi.useRealTimers() })

  it('une erreur reste affichée 12 secondes, une réussite 4', () => {
    act(() => racine.render(<ToastProvider><Boutons /></ToastProvider>))
    act(() => { boite.querySelector<HTMLButtonElement>('#e')!.click(); boite.querySelector<HTMLButtonElement>('#r')!.click() })
    expect(boite.textContent).toContain('fait')
    act(() => { vi.advanceTimersByTime(5000) })
    expect(boite.textContent).toBe('carte occupée')
    act(() => { vi.advanceTimersByTime(7500) })
    expect(boite.textContent).toBe('')
  })
})
