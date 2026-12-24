/**
 * Tests — actions sur un modèle (Paramètres › Services & modèles IA) : saisie libre et suppression confirmée
 * par la recopie du nom. L'API et la boîte de saisie sont simulées ; aucun appel réseau.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const supprimerModeleIa = vi.fn(async () => ({ supprime: 'vieux:7b' }))
const saisirTexte = vi.fn<(q: string, d?: string) => Promise<string | null>>()
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() }
vi.mock('../../api', () => ({ systemApi: { supprimerModeleIa: (...a: unknown[]) => supprimerModeleIa(...(a as [])) } }))
vi.mock('../../components/common/Confirmation', () => ({ saisirTexte: (...a: unknown[]) => saisirTexte(...(a as [string])) }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { BoutonModeleLibre, BoutonSupprimerModele } from '../../components/settings/ActionsModele'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  vi.clearAllMocks()
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const bouton = () => hote.querySelector('button') as HTMLButtonElement
const cliquer = async () => { await act(async () => { bouton().click(); await Promise.resolve() }) }

describe('BoutonSupprimerModele', () => {
  it('grisé, avec les réglages qui le désignent, quand le modèle est encore référencé', () => {
    act(() => racine.render(<BoutonSupprimerModele nom="vieux:7b" references={['modèle par défaut', 'usage « chat »']} onSupprime={() => {}} />))
    expect(bouton().disabled).toBe(true)
    expect(bouton().title).toContain('modèle par défaut, usage « chat »')
    expect(bouton().title).toContain('Enregistrer')
  })

  it('nom recopié exact : appel de l\'API puis rechargement', async () => {
    const onSupprime = vi.fn()
    saisirTexte.mockResolvedValueOnce(' vieux:7b ')
    act(() => racine.render(<BoutonSupprimerModele nom="vieux:7b" references={[]} onSupprime={onSupprime} />))
    expect(bouton().disabled).toBe(false)
    await cliquer()
    expect(saisirTexte.mock.calls[0][0]).toContain('partagé (JARVIS, Foulée)')
    expect(supprimerModeleIa).toHaveBeenCalledWith('vieux:7b', 'vieux:7b')
    expect(onSupprime).toHaveBeenCalledTimes(1)
    expect(toast.success).toHaveBeenCalled()
  })

  it('nom recopié différent : rien n\'est envoyé', async () => {
    saisirTexte.mockResolvedValueOnce('vieux')
    act(() => racine.render(<BoutonSupprimerModele nom="vieux:7b" references={[]} onSupprime={() => {}} />))
    await cliquer()
    expect(supprimerModeleIa).not.toHaveBeenCalled()
    expect(toast.error).toHaveBeenCalled()
  })

  it('annulation : rien n\'est envoyé, aucun message', async () => {
    saisirTexte.mockResolvedValueOnce(null)
    act(() => racine.render(<BoutonSupprimerModele nom="vieux:7b" references={[]} onSupprime={() => {}} />))
    await cliquer()
    expect(supprimerModeleIa).not.toHaveBeenCalled()
    expect(toast.error).not.toHaveBeenCalled()
  })

  it('refus du serveur (409) : message d\'erreur, pas de rechargement', async () => {
    const onSupprime = vi.fn()
    saisirTexte.mockResolvedValueOnce('vieux:7b')
    supprimerModeleIa.mockRejectedValueOnce({ response: { data: { detail: 'encore désigné par : usage « vision »' } } })
    act(() => racine.render(<BoutonSupprimerModele nom="vieux:7b" references={[]} onSupprime={onSupprime} />))
    await cliquer()
    expect(onSupprime).not.toHaveBeenCalled()
    expect(String(toast.error.mock.calls[0][0])).toContain('usage « vision »')
  })
})

describe('BoutonModeleLibre', () => {
  it('transmet le nom saisi, épuré ; rien sur annulation ou saisie vide', async () => {
    const onChoix = vi.fn()
    act(() => racine.render(<BoutonModeleLibre pour="le modèle par défaut" onChoix={onChoix} />))
    saisirTexte.mockResolvedValueOnce('  usage:rapport ')
    await cliquer()
    expect(onChoix).toHaveBeenCalledWith('usage:rapport')
    saisirTexte.mockResolvedValueOnce(null)
    await cliquer()
    saisirTexte.mockResolvedValueOnce('   ')
    await cliquer()
    expect(onChoix).toHaveBeenCalledTimes(1)
    expect(saisirTexte.mock.calls[0][0]).toContain('usage:<intention>')
  })
})
