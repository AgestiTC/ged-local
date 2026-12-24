/**
 * Tests — Paramètres › Traitement automatique des mails (étape 1). Rendu réel, API simulée.
 * Les réglages se lisent dans la configuration système et s'y écrivent en une fois.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const systeme = vi.hoisted(() => ({ getConfig: vi.fn(), updateConfig: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ systemApi: systeme, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import MailsTraitementAuto from '../../components/settings/MailsTraitementAuto'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  systeme.getConfig.mockReset(); systeme.updateConfig.mockReset(); toast.success.mockReset()
  systeme.getConfig.mockResolvedValue({
    mail_auto_mode: { valeur: 'eteint', source: 'env' }, mail_auto_categories: { valeur: '', source: 'env' },
    mail_auto_seuil: { valeur: '0.8', source: 'env' },
  })
  systeme.updateConfig.mockResolvedValue({ config: {}, mis_a_jour: [] })
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = () => act(async () => { racine.render(<MemoryRouter><MailsTraitementAuto /></MemoryRouter>) })
const bouton = () => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').includes('Enregistrer'))!

describe('MailsTraitementAuto', () => {
  it('lit les réglages ; rien à enregistrer tant que rien ne change', async () => {
    await rendre()
    expect(systeme.getConfig).toHaveBeenCalled()
    expect((hote.querySelector('input[value="eteint"]') as HTMLInputElement).checked).toBe(true)
    expect(bouton().disabled).toBe(true)
  })

  it('passe à blanc, ouvre Factures et Banque, règle le seuil, écrit tout en une fois', async () => {
    await rendre()
    await act(async () => { (hote.querySelector('input[value="a_blanc"]') as HTMLInputElement).click() })
    const cases = Array.from(hote.querySelectorAll('input[type="checkbox"]')) as HTMLInputElement[]
    const coche = (label: string) => cases.find(c => c.parentElement?.textContent?.trim() === label)!
    await act(async () => { coche('Factures').click(); coche('Banque').click() })
    const seuil = hote.querySelector('input[type="number"]') as HTMLInputElement
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    await act(async () => { setter.call(seuil, '0.7'); seuil.dispatchEvent(new Event('input', { bubbles: true })) })
    expect(bouton().disabled).toBe(false)
    await act(async () => { bouton().click() })
    expect(systeme.updateConfig).toHaveBeenCalledWith({ mail_auto_mode: 'a_blanc', mail_auto_categories: 'factures,banque', mail_auto_seuil: '0.7',
      mail_archive_racine: '' })
    expect(toast.success).toHaveBeenCalled()
    expect(bouton().disabled).toBe(true)
  })
})
