/**
 * Tests — recherche d'un document à ajouter à un candidat du comparatif, côté serveur (25/11/2026).
 * Avant : filtre en mémoire sur une liste « des 500 premiers » qui ne chargeait jamais (422, page_size
 * plafonné à 100). Rendu réel (createRoot + act), API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
const list = vi.fn()
vi.mock('../../api', () => ({ documentsApi: { list: (...a: unknown[]) => list(...a) } }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import RechercheDocumentsGroupe, { RESULTATS_MAX } from '../../components/reports/RechercheDocumentsGroupe'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const ajoutes: string[] = []

const doc = (id: string, nom: string) => ({ id, nom, chemin: `/fictif/${nom}` })

async function rendre(exclus: string[] = []) {
  await act(async () => {
    racine.render(<RechercheDocumentsGroupe exclus={exclus} onAjouter={d => ajoutes.push(d.id)} />)
  })
}

async function taper(texte: string) {
  const champ = hote.querySelector('input[type="text"]') as HTMLInputElement
  await act(async () => {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    setter.call(champ, texte)
    champ.dispatchEvent(new Event('input', { bubbles: true }))
  })
  // délai de frappe écoulé, puis réponse du serveur
  await act(async () => { vi.advanceTimersByTime(400) })
  await act(async () => { await Promise.resolve() })
}

beforeEach(() => {
  vi.useFakeTimers()
  list.mockReset()
  ajoutes.length = 0
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
})

afterEach(() => {
  act(() => racine.unmount())
  hote.remove()
  vi.useRealTimers()
})

describe('Comparatif — chercher un document à ajouter', () => {
  it("n'interroge pas le serveur avant 2 lettres", async () => {
    await rendre()
    await taper('a')
    expect(list).not.toHaveBeenCalled()
    expect(hote.textContent).toContain('Tapez au moins 2 lettres')
  })

  it('cherche par nom sur le serveur, dans la limite acceptée par l’API', async () => {
    list.mockResolvedValue({ documents: [doc('1', 'offre-alpha.pdf'), doc('2', 'offre-beta.pdf')], total: 2 })
    await rendre()
    await taper('offre')
    expect(list).toHaveBeenCalledTimes(1)
    const params = list.mock.calls[0][0] as { q: string; page_size: number }
    expect(params.q).toBe('offre')
    expect(params.page_size).toBeLessThanOrEqual(100)   // au-delà, l'API répond 422
    expect(hote.textContent).toContain('offre-alpha.pdf')
    expect(hote.textContent).toContain('offre-beta.pdf')
  })

  it('ne propose pas un document déjà dans le groupe, et ajoute celui qu’on coche', async () => {
    list.mockResolvedValue({ documents: [doc('1', 'offre-alpha.pdf'), doc('2', 'offre-beta.pdf')], total: 2 })
    await rendre(['1'])
    await taper('offre')
    expect(hote.textContent).not.toContain('offre-alpha.pdf')
    const caseBeta = hote.querySelector('input[type="checkbox"]') as HTMLInputElement
    await act(async () => { caseBeta.click() })
    expect(ajoutes).toEqual(['2'])
  })

  it('dit quand rien ne correspond, et quand le serveur ne répond pas', async () => {
    list.mockResolvedValueOnce({ documents: [], total: 0 })
    await rendre()
    await taper('zz')
    expect(hote.textContent).toContain('Aucun document dont le nom contient « zz »')

    list.mockRejectedValueOnce(new Error('réseau'))
    await taper('zzz')
    expect(hote.textContent).toContain('Recherche impossible')
  })

  it('invite à préciser quand il y a plus de résultats que la liste n’en montre', async () => {
    const docs = Array.from({ length: RESULTATS_MAX }, (_, i) => doc(String(i), `facture-${i}.pdf`))
    list.mockResolvedValue({ documents: docs, total: RESULTATS_MAX + 12 })
    await rendre()
    await taper('facture')
    expect(hote.textContent).toContain('12 autre(s) : précisez le nom')
  })
})
