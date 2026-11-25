/**
 * Tests — nom de dossier enregistré automatiquement (26/11/2026). Rendu réel (createRoot + act),
 * horloge simulée, enregistrement simulé. Données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import TitreAutoEnregistre, { DELAI_AUTO_MS } from '../../components/dossiers/TitreAutoEnregistre'
import { motifEchecEnregistrement } from '../../utils/dossierSections'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root

beforeEach(() => {
  vi.useFakeTimers()
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => {
  act(() => racine.unmount()); hote.remove(); vi.useRealTimers()
})

async function rendre(enregistrer: (t: string) => Promise<void>, onFermer = vi.fn()) {
  await act(async () => {
    racine.render(<TitreAutoEnregistre initial="langue-des-signes" enregistrer={enregistrer} onFermer={onFermer} />)
  })
  return onFermer
}

const champ = () => hote.querySelector('input') as HTMLInputElement
const statut = () => hote.querySelector('[role=status]')?.textContent ?? ''

async function taper(texte: string) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
  await act(async () => { setter.call(champ(), texte); champ().dispatchEvent(new Event('input', { bubbles: true })) })
}
async function touche(key: string) {
  await act(async () => { champ().dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })) })
}
async function avancer(ms: number) { await act(async () => { await vi.advanceTimersByTimeAsync(ms) }) }

describe('TitreAutoEnregistre', () => {
  it('enregistre tout seul après la pause de frappe, sans fermer le champ', async () => {
    const enregistrer = vi.fn(() => Promise.resolve())
    const fermer = await rendre(enregistrer)
    await taper('Langue des signes')
    expect(enregistrer).not.toHaveBeenCalled()
    await avancer(DELAI_AUTO_MS)
    expect(enregistrer).toHaveBeenCalledWith('Langue des signes')
    expect(statut()).toContain('Enregistré')
    expect(fermer).not.toHaveBeenCalled()
  })

  it('une seule requête pour une rafale de frappes', async () => {
    const enregistrer = vi.fn(() => Promise.resolve())
    await rendre(enregistrer)
    await taper('Lan'); await avancer(300)
    await taper('Langue'); await avancer(300)
    await taper('Langue des signes'); await avancer(DELAI_AUTO_MS)
    expect(enregistrer).toHaveBeenCalledTimes(1)
  })

  it('Entrée enregistre tout de suite puis ferme', async () => {
    const enregistrer = vi.fn(() => Promise.resolve())
    const fermer = await rendre(enregistrer)
    await taper('Langue des signes')
    await touche('Enter')
    expect(enregistrer).toHaveBeenCalledTimes(1)
    expect(fermer).toHaveBeenCalled()
  })

  it('un échec laisse le champ ouvert avec la raison', async () => {
    const enregistrer = vi.fn(() => Promise.reject({ response: { status: 502 } }))
    const fermer = await rendre(enregistrer)
    await taper('Langue des signes')
    await touche('Enter')
    expect(fermer).not.toHaveBeenCalled()
    expect(statut()).toContain('redémarre')
  })

  it('vide : rien n\'est envoyé, le champ le dit', async () => {
    const enregistrer = vi.fn(() => Promise.resolve())
    const fermer = await rendre(enregistrer)
    await taper('   ')
    await avancer(DELAI_AUTO_MS)
    await touche('Enter')
    expect(enregistrer).not.toHaveBeenCalled()
    expect(fermer).not.toHaveBeenCalled()
    expect(statut()).toContain('vide')
  })

  it('Échap après un enregistrement remet l\'ancien nom', async () => {
    const enregistrer = vi.fn(() => Promise.resolve())
    const fermer = await rendre(enregistrer)
    await taper('Langue des signes'); await avancer(DELAI_AUTO_MS)
    await touche('Escape')
    expect(enregistrer).toHaveBeenLastCalledWith('langue-des-signes')
    expect(fermer).toHaveBeenCalled()
  })

  it('inchangé : Entrée ferme sans requête', async () => {
    const enregistrer = vi.fn(() => Promise.resolve())
    const fermer = await rendre(enregistrer)
    await touche('Enter')
    expect(enregistrer).not.toHaveBeenCalled()
    expect(fermer).toHaveBeenCalled()
  })
})

describe('motifEchecEnregistrement', () => {
  it('distingue réseau, redémarrage et refus du serveur', () => {
    expect(motifEchecEnregistrement(new Error('Network Error'))).toContain('injoignable')
    expect(motifEchecEnregistrement({ response: { status: 503 } })).toContain('redémarre')
    expect(motifEchecEnregistrement({ response: { status: 422, data: { detail: 'Titre refusé (fictif)' } } }))
      .toBe('Titre refusé (fictif)')
    expect(motifEchecEnregistrement({ response: { status: 403 } })).toContain('403')
  })
})
