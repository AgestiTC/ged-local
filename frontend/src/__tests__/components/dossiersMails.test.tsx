/**
 * Tests — dossiers du serveur dans « Mes mails » (plan mails-ecrire-boite, étape 1) : arbre (parents, ordre, réception
 * en tête), clic = filtre, case « suivre » (B5 : lance la relève ; décocher demande confirmation), réception / Spam /
 * dossier sans mails sans case, dossiers absents avant la première relève. Étape 3 : menu « ⋯ » (nouveau sous-dossier,
 * renommer, supprimer — désactivés selon l'usage et le contenu), « Nouveau dossier ». API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ dossiers: vi.fn(), suivreDossier: vi.fn(), creerDossier: vi.fn(), renommerDossier: vi.fn(), supprimerDossier: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
const confirmer = vi.hoisted(() => vi.fn())
const saisir = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (e: unknown, d = 'Erreur') => (e as Error)?.message ?? d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: confirmer, saisirTexte: saisir }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import DossiersMails, { arbreDe } from '../../components/mails/DossiersMails'
import type { MailDossier } from '../../api'
import { useAuthStore } from '../../stores/authStore'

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
  saisir.mockReset()
})
const menuDe = async (chemin: string) => {
  await act(async () => { (hote.querySelector(`button[aria-label="Gérer ${chemin}"]`) as HTMLButtonElement).click() })
  return [...hote.querySelectorAll('[role="menuitem"]')] as HTMLButtonElement[]
}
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

  it('le menu « ⋯ » crée un sous-dossier (nom demandé), renomme, et désactive ce que le serveur refuserait', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    api.creerDossier.mockResolvedValue(d('Factures/Devis'))
    api.renommerDossier.mockResolvedValue(d('Compta'))
    const { onChange } = await rendre()
    // Réception : ni renommer ni supprimer ; Factures : pas de suppression (sous-dossier) ; 2026 : pas de suppression (4 mails).
    let items = await menuDe('INBOX')
    expect(items.map(i => [i.textContent?.trim(), i.disabled])).toEqual([
      ['Nouveau sous-dossier…', false], ['Renommer…', true], ['Supprimer', true]])
    items = await menuDe('Factures')
    expect(items.map(i => i.disabled)).toEqual([false, false, true])
    items = await menuDe('Factures / 2026')
    expect(items.map(i => i.disabled)).toEqual([false, false, true])
    // Nouveau sous-dossier de Factures : le nom est demandé, l'API appelée avec le parent, l'arbre relu.
    saisir.mockResolvedValueOnce('Devis')
    items = await menuDe('Factures')
    await act(async () => { items[0].click() })
    await attendre()
    expect(saisir).toHaveBeenCalledWith(expect.stringContaining('« Factures »'))
    expect(api.creerDossier).toHaveBeenCalledWith({ compte_id: 'b1', libelle: 'Devis', parent_id: 'id-Factures' })
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining('Factures / Devis'))
    expect(api.dossiers).toHaveBeenCalledTimes(2)
    expect(onChange).toHaveBeenCalled()
    // Renommer : nom proposé = libellé actuel ; même nom ou vide = rien ; nouveau nom = API.
    saisir.mockResolvedValueOnce('Factures')
    items = await menuDe('Factures')
    await act(async () => { items[1].click() })
    await attendre()
    expect(api.renommerDossier).not.toHaveBeenCalled()
    saisir.mockResolvedValueOnce('Compta')
    items = await menuDe('Factures')
    await act(async () => { items[1].click() })
    await attendre()
    expect(saisir).toHaveBeenLastCalledWith(expect.stringContaining('Nouveau nom'), 'Factures')
    expect(api.renommerDossier).toHaveBeenCalledWith('id-Factures', 'Compta')
    expect(toast.success).toHaveBeenLastCalledWith('Dossier renommé « Compta ».')
    // « Nouveau dossier » à la racine de la boîte ; annulé (null) = rien.
    saisir.mockResolvedValueOnce(null)
    await act(async () => { bouton('Nouveau dossier').click() })
    await attendre()
    expect(api.creerDossier).toHaveBeenCalledTimes(1)
    saisir.mockResolvedValueOnce('Perso')
    await act(async () => { bouton('Nouveau dossier').click() })
    await attendre()
    expect(api.creerDossier).toHaveBeenLastCalledWith({ compte_id: 'b1', libelle: 'Perso', parent_id: undefined })
  })

  it('supprimer demande confirmation, appelle l’API, et montre le refus du serveur', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    api.supprimerDossier.mockRejectedValueOnce(new Error('Ce dossier n’est pas vide sur le serveur'))
    confirmer.mockResolvedValueOnce(false)
    const { onChoisir } = await rendre({ choisi: DOSSIERS[3] })
    let items = await menuDe('Corbeille')
    expect(items[2].disabled).toBe(true)            // usage spécial
    items = await menuDe('Corbeille')               // referme
    // Un dossier vide sans enfant : Archives n'a pas de mails mais n'est pas sélectionnable… prenons Corbeille sans usage.
    api.dossiers.mockResolvedValue([...DOSSIERS.filter(x => x.nom !== 'Corbeille'), d('Corbeille', { rang: 3 })])
    await act(async () => { racine.render(<DossiersMails compteId="" boites={BOITES} choisi={DOSSIERS[3]} onChoisir={onChoisir} onFermer={vi.fn()} cle={1} />) })
    await attendre()
    items = await menuDe('Corbeille')
    expect(items[2].disabled).toBe(false)
    await act(async () => { items[2].click() })
    await attendre()
    expect(confirmer).toHaveBeenCalledWith(expect.stringContaining('« Corbeille »'), 'Supprimer', 'Garder')
    expect(api.supprimerDossier).not.toHaveBeenCalled()
    confirmer.mockResolvedValueOnce(true)
    items = await menuDe('Corbeille')
    await act(async () => { items[2].click() })
    await attendre()
    expect(api.supprimerDossier).toHaveBeenCalledWith('id-Corbeille')
    expect(toast.error).toHaveBeenCalledWith(expect.stringContaining('pas vide'))
    expect(onChoisir).not.toHaveBeenCalled()
    confirmer.mockResolvedValueOnce(true)
    api.supprimerDossier.mockResolvedValueOnce({ supprime: 'Corbeille' })
    items = await menuDe('Corbeille')
    await act(async () => { items[2].click() })
    await attendre()
    expect(toast.success).toHaveBeenCalledWith('Dossier « Corbeille » supprimé.')
    expect(onChoisir).toHaveBeenCalledWith(null)    // c'était le dossier qui filtrait la liste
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

describe('DossiersMails — aide du wiki (écrire dans la boîte, étape 7)', () => {
  let hote: HTMLDivElement
  let racine: Root
  beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote); api.dossiers.mockResolvedValue(DOSSIERS) })
  afterEach(() => { act(() => racine.unmount()); hote.remove(); useAuthStore.setState({ wikiUrl: '' }) })

  async function rendre() {
    await act(async () => { racine.render(<DossiersMails compteId="b1" boites={BOITES} choisi={null} onChoisir={vi.fn()} onFermer={vi.fn()} />) })
    await act(async () => { await Promise.resolve() })
  }

  it('sans wiki réglé, aucun lien externe ; avec un wiki, « Comment ça marche ? » cherche la page par son titre exact', async () => {
    await rendre()
    expect(hote.querySelector('a[target="_blank"]')).toBeNull()
    act(() => racine.unmount()); racine = createRoot(hote)
    useAuthStore.setState({ wikiUrl: 'https://wiki.test/' })
    await rendre()
    const lien = hote.querySelector('a[target="_blank"]') as HTMLAnchorElement
    expect(lien).not.toBeNull()
    expect(lien.textContent).toContain('Comment ça marche ?')
    expect(lien.getAttribute('href')).toBe(`https://wiki.test/search?term=${encodeURIComponent('"Comment Matothèque range, archive et nettoie votre boîte mail"')}`)
  })
})
