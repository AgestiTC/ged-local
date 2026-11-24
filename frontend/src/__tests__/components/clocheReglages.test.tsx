/**
 * Tests — « Régler mes alertes » dans la cloche (24/11/2026). Un utilisateur non administrateur n'a pas la
 * page Paramètres mais reçoit les alertes du planning : il doit pouvoir les régler depuis la cloche.
 * Rendu réel (createRoot + act), API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
vi.mock('../../api', () => ({
  notificationsApi: {
    list: vi.fn(() => Promise.resolve({ notifications: [], non_lues: 0 })),
    preferences: vi.fn(() => Promise.resolve({
      alertes: [{ type: 'jalons_echeance', libelle: 'Échéances du planning (fictif)', active: true }],
      seuil_disque_pct: 80, seuil_croissance_pct: 50, seuil_croissance_gio: 5,
      silence_debut: null, silence_fin: null,
    })),
  },
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn() }) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import NotificationsBell from '../../components/layout/NotificationsBell'
import { useAuthStore } from '../../stores/authStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root

async function rendre() {
  await act(async () => { racine.render(<MemoryRouter><NotificationsBell /></MemoryRouter>) })
}

const bouton = (texte: string) =>
  Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').includes(texte) || b.getAttribute('aria-label') === texte)

async function cliquer(el: Element | null | undefined) {
  expect(el).toBeTruthy()
  await act(async () => { (el as HTMLElement).click() })
}

function role(r: 'admin' | 'utilisateur') {
  useAuthStore.setState({ authActive: true, utilisateur: { role: r } as never })
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
  useAuthStore.setState({ authActive: false, utilisateur: null })
})

describe('Cloche — Régler mes alertes', () => {
  it('un utilisateur ouvre ses préférences dans la cloche, sans lien vers les Paramètres', async () => {
    role('utilisateur')
    await rendre()
    await cliquer(bouton('Notifications'))
    await cliquer(bouton('Régler mes alertes'))
    const fenetre = hote.querySelector('[role="dialog"][aria-label="Mes alertes"]')
    expect(fenetre).toBeTruthy()
    expect(fenetre?.textContent).toContain('Échéances du planning (fictif)')
    expect(fenetre?.querySelector('a[href^="/settings"]')).toBeNull()
  })

  it("l'icône ⚙ ouvre la même fenêtre ; l'administrateur y a en plus le lien vers tous les réglages", async () => {
    role('admin')
    await rendre()
    await cliquer(bouton('Notifications'))
    await cliquer(hote.querySelector('button[aria-label="Régler mes alertes"]'))
    const fenetre = hote.querySelector('[role="dialog"]')
    expect(fenetre?.querySelector('a[href="/settings?section=set-notifications"]')).toBeTruthy()
  })

  it('Fermer referme la fenêtre', async () => {
    role('utilisateur')
    await rendre()
    await cliquer(bouton('Notifications'))
    await cliquer(bouton('Régler mes alertes'))
    await cliquer(hote.querySelector('[role="dialog"] button[aria-label="Fermer"]'))
    expect(hote.querySelector('[role="dialog"]')).toBeNull()
  })
})
