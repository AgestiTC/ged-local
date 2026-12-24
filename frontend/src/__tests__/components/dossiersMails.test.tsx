/**
 * Tests — dossiers du serveur dans « Mes mails » (plan mails-ecrire-boite, étape 1) : arbre (parents, ordre, réception
 * en tête), clic = filtre, case « suivre » (B5 : lance la relève ; décocher demande confirmation), réception / Spam /
 * dossier sans mails sans case, dossiers absents avant la première relève. API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ dossiers: vi.fn(), suivreDossier: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
const confirmer = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (e: unknown, d = 'Erreur') => (e as Error)?.message ?? d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: confirmer }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import DossiersMails, { arbreDe } from '../../components/mails/DossiersMails'
import type { MailDossier } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const d = (nom: string, extra: Partial<MailDossier> = {}): MailDossier => ({
  id: `id-${nom}`, compte_id: 'b1', nom, chemin: nom.replace('/', ' / '), libelle: nom.split('/').pop()!,
  parent_nom: nom.includes('/') ? nom.split('/')[0] : null, delimiteur: '/', usage: null, selectionnable: true,
  suivi: false, toujours_suivi: false, rang: 0, nb: 0, non_lus: 0, vu_le: null, ...extra,
})
const DOSSIERS: MailDossier[] = [
  d('Factures', { rang: 1 }),
  d('INBOX', { usage: 'inbox', suivi: true, toujours_suivi: true, rang: 0, nb: 12, non_lus: 3 }),
  d('Factures/2026', { rang: 2, suivi: true, nb: 4 }),
  d('Corbeille', { usage: 'trash', rang: 3 }),
  d('Spam', { usage: 'junk', suivi: true, toujours_suivi: true, rang: 4, nb: 2 }),
  d('Archives', { selectionnable: false, rang: 5 }),
]
const BOITES = [{ id: 'b1', libelle: 'Perso' }]

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const bouton = (texte: string) => [...hote.querySelectorAll('button')].find(b => b.textContent?.trim() === texte) as HTMLButtonElement
const caseDe = (chemin: string) => hote.querySelector(`input[aria-label="Suivre ${chemin}"]`) as HTMLInputElement | null

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(api).forEach(f => f.mockReset())
  Object.values(toast).forEach(f => f.mockReset())
  confirmer.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = async (props: Partial<Parameters<typeof DossiersMails>[0]> = {}) => {
  const onChoisir = vi.fn(); const onChange = vi.fn(); const onFermer = vi.fn()
  await act(async () => {
    racine.render(<DossiersMails compteId="" boites={BOITES} choisi={null} onChoisir={onChoisir} onChange={onChange} onFermer={onFermer} {...props} />)
  })
  await attendre()
  return { onChoisir, onChange, onFermer }
}

describe('arbreDe', () => {
  it('range les sous-dossiers sous leur parent et met la réception en tête', () => {
    const arbre = arbreDe(DOSSIERS)
    expect(arbre.map(n => n.d.nom)).toEqual(['INBOX', 'Factures', 'Corbeille', 'Spam', 'Archives'])
    expect(arbre[1].enfants.map(n => n.d.nom)).toEqual(['Factures/2026'])
  })
  it('un parent absent de la liste fait un dossier racine', () => {
    expect(arbreDe([d('Orphelin/Fils')]).map(n => n.d.nom)).toEqual(['Orphelin/Fils'])
  })
})

describe('DossiersMails', () => {
  it('affiche l’arbre, les compteurs des dossiers suivis, et laisse la réception et le Spam sans case', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    await rendre()
    expect(api.dossiers).toHaveBeenCalledWith(undefined)
    const texte = hote.textContent ?? ''
    for (const nom of ['INBOX', 'Factures', '2026', 'Corbeille', 'Spam', 'Archives']) expect(texte).toContain(nom)
    expect(texte).toContain('3')            // INBOX : 3 non lus
    expect(texte).toContain('4')            // Factures/2026 : 4 mails relevés
    expect(caseDe('INBOX')).toBeNull()
    expect(caseDe('Spam')).toBeNull()
    expect(caseDe('Archives')).toBeNull()   // ne contient que des sous-dossiers
    expect(caseDe('Factures')?.checked).toBe(false)
    expect(caseDe('Factures / 2026')?.checked).toBe(true)
    expect(bouton('Archives').disabled).toBe(true)
  })

  it('un clic choisit le dossier, un second clic revient à la vue principale', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    const { onChoisir } = await rendre()
    await act(async () => { bouton('Factures').click() })
    expect(onChoisir).toHaveBeenCalledWith(expect.objectContaining({ nom: 'Factures' }))
    await act(async () => { racine.render(<DossiersMails compteId="" boites={BOITES} choisi={DOSSIERS[0]} onChoisir={onChoisir} onFermer={vi.fn()} />) })
    await act(async () => { bouton('Factures').click() })
    expect(onChoisir).toHaveBeenLastCalledWith(null)
    await act(async () => { bouton('Vue principale').click() })
    expect(onChoisir).toHaveBeenLastCalledWith(null)
  })

  it('cocher « suivre » appelle l’API, prévient que la relève part, et relit la page', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    api.suivreDossier.mockResolvedValue({ dossier: { ...DOSSIERS[0], suivi: true }, releve_lancee: true })
    const { onChange } = await rendre()
    await act(async () => { caseDe('Factures')!.click() })
    await attendre()
    expect(api.suivreDossier).toHaveBeenCalledWith('id-Factures', true)
    expect(confirmer).not.toHaveBeenCalled()
    expect(toast.info).toHaveBeenCalledWith(expect.stringContaining('dans un instant'))
    expect(onChange).toHaveBeenCalled()
    expect(caseDe('Factures')?.checked).toBe(true)
  })

  it('décocher demande confirmation ; refusée, rien n’est appelé', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    confirmer.mockResolvedValue(false)
    await rendre()
    await act(async () => { caseDe('Factures / 2026')!.click() })
    await attendre()
    expect(confirmer).toHaveBeenCalledWith(expect.stringContaining('quitteront Matothèque'), 'Ne plus suivre', 'Garder')
    expect(api.suivreDossier).not.toHaveBeenCalled()
    expect(caseDe('Factures / 2026')?.checked).toBe(true)
  })

  it('décocher, confirmé : l’API est appelée et l’erreur du serveur est montrée', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    confirmer.mockResolvedValue(true)
    api.suivreDossier.mockRejectedValue(new Error('Boîte injoignable'))
    await rendre()
    await act(async () => { caseDe('Factures / 2026')!.click() })
    await attendre()
    expect(api.suivreDossier).toHaveBeenCalledWith('id-Factures/2026', false)
    expect(toast.error).toHaveBeenCalledWith('Boîte injoignable')
  })

  it('sans dossier encore relevé, le dit ; le bouton de fermeture prévient la page', async () => {
    api.dossiers.mockResolvedValue([])
    const { onFermer } = await rendre({ compteId: 'b1' })
    expect(api.dossiers).toHaveBeenCalledWith('b1')
    expect(hote.textContent).toContain('après la prochaine relève')
    await act(async () => { (hote.querySelector('[aria-label="Masquer les dossiers"]') as HTMLButtonElement).click() })
    expect(onFermer).toHaveBeenCalled()
  })
})
