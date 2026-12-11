/**
 * Tests — Paramètres › Maintenance : phrase de protection des sauvegardes (09/12/2026).
 * Rendu réel, API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const sys = vi.hoisted(() => ({
  backupProtection: vi.fn(), definirPhraseBackup: vi.fn(), reglerChiffrementBackup: vi.fn(), supprimerBackup: vi.fn(),
}))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ systemApi: sys }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { ProtectionSauvegardes, SupprimerSauvegarde } from '../../components/settings/ProtectionSauvegardes'
import type { ProtectionSauvegardes as Etat } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let conteneur: HTMLDivElement
let racine: Root

beforeEach(() => {
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
  Object.values(sys).forEach(f => f.mockReset())
  Object.values(toast).forEach(f => f.mockReset())
  sys.definirPhraseBackup.mockResolvedValue({ ok: true })
  sys.reglerChiffrementBackup.mockResolvedValue({ ok: true })
  sys.supprimerBackup.mockResolvedValue({ ok: true })
})
afterEach(() => { act(() => racine.unmount()); conteneur.remove() })

const saisir = (label: string, valeur: string) => {
  const champ = conteneur.querySelector(`input[aria-label="${label}"]`) as HTMLInputElement
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
  act(() => { setter.call(champ, valeur); champ.dispatchEvent(new Event('input', { bubbles: true })) })
}
const bouton = (texte: string) =>
  Array.from(conteneur.querySelectorAll('button')).find(b => b.textContent?.trim() === texte) as HTMLButtonElement

const SANS: Etat = { phrase_definie: false, chiffrement_actif: false, phrase_min: 12 }
const DEFINIE: Etat = { phrase_definie: true, chiffrement_actif: true, phrase_min: 12 }

describe('phrase de protection', () => {
  it('définir : bouton actif seulement si la phrase est assez longue et confirmée', async () => {
    const recharger = vi.fn()
    act(() => racine.render(<ProtectionSauvegardes etat={SANS} recharger={recharger} />))
    saisir('Nouvelle phrase', 'trop court')
    saisir('Confirmer la phrase', 'trop court')
    expect(bouton('Définir la phrase').disabled).toBe(true)
    saisir('Nouvelle phrase', 'cheval correct batterie')
    expect(bouton('Définir la phrase').disabled).toBe(true)          // confirmation différente
    expect(conteneur.textContent).toContain('Les deux saisies diffèrent')
    saisir('Confirmer la phrase', 'cheval correct batterie')
    await act(async () => { bouton('Définir la phrase').click() })
    expect(sys.definirPhraseBackup).toHaveBeenCalledWith('cheval correct batterie', undefined)
    expect(recharger).toHaveBeenCalled()
  })

  it('couper le chiffrement exige la phrase', async () => {
    act(() => racine.render(<ProtectionSauvegardes etat={DEFINIE} recharger={vi.fn()} />))
    expect(conteneur.textContent).toContain('Nouvelles sauvegardes chiffrées')
    act(() => bouton('Couper le chiffrement').click())
    expect(bouton('Confirmer la coupure').disabled).toBe(true)
    saisir('Phrase pour couper le chiffrement', 'cheval correct batterie')
    await act(async () => { bouton('Confirmer la coupure').click() })
    expect(sys.reglerChiffrementBackup).toHaveBeenCalledWith(false, 'cheval correct batterie')
  })

  it('la phrase saisie n\'est jamais affichée en clair', () => {
    act(() => racine.render(<ProtectionSauvegardes etat={SANS} recharger={vi.fn()} />))
    const champs = Array.from(conteneur.querySelectorAll('input'))
    expect(champs.length).toBeGreaterThan(0)
    expect(champs.every(c => c.type === 'password')).toBe(true)
  })
})

describe('supprimer une sauvegarde', () => {
  it('désactivé tant que la phrase n\'est pas définie', () => {
    act(() => racine.render(<SupprimerSauvegarde fichier="matotheque-1.dump" phraseDefinie={false} onSupprimee={vi.fn()} />))
    const b = conteneur.querySelector('button') as HTMLButtonElement
    expect(b.disabled).toBe(true)
  })

  it('demande la phrase puis supprime', async () => {
    const onSupprimee = vi.fn()
    act(() => racine.render(<SupprimerSauvegarde fichier="matotheque-1.dump" phraseDefinie onSupprimee={onSupprimee} />))
    act(() => (conteneur.querySelector('button[aria-label="Supprimer matotheque-1.dump"]') as HTMLButtonElement).click())
    expect(bouton('Supprimer').disabled).toBe(true)
    saisir('Phrase pour supprimer matotheque-1.dump', 'cheval correct batterie')
    await act(async () => { bouton('Supprimer').click() })
    expect(sys.supprimerBackup).toHaveBeenCalledWith('matotheque-1.dump', 'cheval correct batterie')
    expect(onSupprimee).toHaveBeenCalled()
  })

  it('une phrase refusée ne retire rien de la liste', async () => {
    sys.supprimerBackup.mockRejectedValue(new Error('403'))
    const onSupprimee = vi.fn()
    act(() => racine.render(<SupprimerSauvegarde fichier="matotheque-1.dump" phraseDefinie onSupprimee={onSupprimee} />))
    act(() => (conteneur.querySelector('button[aria-label="Supprimer matotheque-1.dump"]') as HTMLButtonElement).click())
    saisir('Phrase pour supprimer matotheque-1.dump', 'mauvaise')
    await act(async () => { bouton('Supprimer').click() })
    expect(onSupprimee).not.toHaveBeenCalled()
    expect(toast.error).toHaveBeenCalled()
  })
})
