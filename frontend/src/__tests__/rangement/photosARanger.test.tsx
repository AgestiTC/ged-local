/** Rangement › Photos : descendre dans les dossiers, ce qui s'affiche, et à qui sont les photos (étape 3). Chemins fictifs. */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DecisionPhotos, DossierPhotos } from '../../api/photosARanger'
import PhotosARanger from '../../components/rangement/PhotosARanger'
import { additionner, decisionDe, devenir, filAriane, lieuxLisibles, niveau, periode } from '../../components/rangement/niveauxPhotos'
import { bilanPreparation } from '../../components/rangement/RangerPhotos'
import { texteAttente } from '../../components/rangement/DecisionPhotos'
import { useAuthStore } from '../../stores/authStore'

vi.unmock('react')
const { toast, copierTexte, photosApi } = vi.hoisted(() => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() }, copierTexte: vi.fn(), photosApi: { lister: vi.fn(), decider: vi.fn(), preparer: vi.fn() } }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../utils/clipboard', () => ({ copierTexte }))
vi.mock('../../api', () => ({ extractApiError: (e: Error) => e.message }))
vi.mock('../../api/photosARanger', () => ({ photosApi }))
// Le lot a ses propres tests : ici, on regarde seulement ce que l'onglet lui passe.
vi.mock('../../components/rangement/LotsRangement', () => ({
  default: (p: { emplacementId: number; origine?: string; sous?: string }) =>
    <div data-testid="lots">{`lot ${p.emplacementId} ${p.origine} [${p.sous}]`}</div>,
}))

const TOM = 'smb://nas/homes/Tom', MLB = 'smb://nas/homes/MLB'
const d = (endroit: string, sous: string, photos: number, de: string, a: string, plus: Partial<DossierPhotos> = {}): DossierPhotos => ({
  chemin: sous ? `${endroit}/${sous}` : endroit, endroit, photos, autres: 0, a_lire: 0, octets: 1024, de, a, lieux: {}, deja: 0, doubles: 0, ...plus })
const dec = (chemin: string, choix: DecisionPhotos['choix'], plus: Partial<DecisionPhotos> = {}): DecisionPhotos => ({
  chemin, choix, mode: 'dossier', decide_par: null, decide_le: null, emplacement_id: 3, attente: null, ...plus })
const DOSSIERS = [
  d(TOM, '', 1, '2020-01-01', '2020-01-01'),
  d(TOM, 'site/amis/Irlande', 30, '2006-08-20', '2006-08-27', { lieux: { Dublin: 3 }, deja: 2 }),
  d(TOM, 'site/amis/Irlande/fin', 9, '2006-09-01', '2006-09-01', { lieux: { Dublin: 1, Cork: 5 } }),
  d(TOM, 'site2', 60, '2019-07-14', '2019-07-14', { autres: 4 }),
  d(MLB, 'Canada', 5, '2024-10-02', '2024-10-09', { doubles: 5 }),
]

describe('niveaux', () => {
  it('additionne les sous-dossiers et réunit les dossiers qui n’en ont qu’un', () => {
    expect(niveau(DOSSIERS, TOM).map(l => [l.nom, l.chemin, l.est_dossier, l.photos, l.pourcent])).toEqual([
      ['Photos directement dans ce dossier', TOM, false, 1, 1],
      ['site / amis / Irlande', `${TOM}/site/amis/Irlande`, true, 39, 39],      // s'arrête où il y a des photos
      ['site2', `${TOM}/site2`, true, 60, 60],                                  // « site » n'avale pas « site2 »
    ])
    expect(niveau(DOSSIERS, `${TOM}/site2`).map(l => [l.nom, l.photos])).toEqual([['Photos directement dans ce dossier', 60]])
    expect(niveau(DOSSIERS, `${TOM}/rien`)).toEqual([])
  })
  it('somme, dates et lieux', () => {
    const s = additionner(DOSSIERS.slice(1, 3))
    expect(s).toMatchObject({ photos: 39, deja: 2, de: '2006-08-20', a: '2006-09-01', lieux: { Dublin: 4, Cork: 5 } })
    expect(lieuxLisibles(s.lieux)).toBe('Cork, Dublin')
    expect(lieuxLisibles({ A: 1, B: 3, C: 2 })).toBe('B, C…')
    expect([periode('2019-07-14', '2019-07-14'), periode('2024-10-02', '2024-10-09'), periode('2006-08-20', '2006-09-01')])
      .toEqual(['14/07/2019', '10/2024', '08/2006 – 09/2006'])
  })
  it('la décision d’un parent vaut pour ses sous-dossiers', () => {
    const decisions = [dec(`${TOM}/site`, 'thomas'), dec(`${TOM}/site/amis/Irlande`, 'laisser')]
    expect(decisionDe(`${TOM}/site/amis`, decisions)?.chemin).toBe(`${TOM}/site`)
    expect(decisionDe(`${TOM}/SITE/amis/irlande/fin`, decisions)?.choix).toBe('laisser')   // sans casse, la plus proche
    expect(decisionDe(`${TOM}/site2`, decisions)).toBeNull()                                 // un voisin au nom proche : non
    expect(devenir(dec(TOM, 'thomas'), 'Canada')).toBe('Thomas, « Canada »')
    expect(devenir(dec(TOM, 'commun', { mode: 'mois' }), 'Canada')).toBe('Photos communes, par mois')
    expect(bilanPreparation({ preparees: 3, doublons: 1, sans_arrivee: 0, laissees: 2, introuvables: 0, deja_decidees: 0, retirees: 0 }))
      .toBe('3 photos préparées ; 1 probablement déjà dans Synology Photos, laissées où elles sont.')
  })
  it('étape 4 : ce qu’attend une décision vers un autre compte ou vers « photo »', () => {
    expect(texteAttente(dec(`${TOM}/site`, 'commun', { emplacement_id: null, attente: 'arrivee' })))
      .toMatch(/partage « photo » n'est pas un emplacement/)
    expect(texteAttente(dec(`${TOM}/site`, 'marie_laure', { emplacement_id: null, attente: 'arrivee' })))
      .toMatch(/compte de destination/)
    expect(texteAttente(dec(`${TOM}/site`, 'commun'))).toBeNull()
    expect(bilanPreparation({ preparees: 0, doublons: 0, sans_arrivee: 4, laissees: 0, introuvables: 0, deja_decidees: 0, retirees: 0 }))
      .toBe('0 photos préparées ; 4 attendent que leur destination soit déclarée dans le Rangement.')
  })

  it('fil d’Ariane', () => {
    expect(filAriane(TOM, `${TOM}/site/amis`)).toEqual([{ libelle: 'homes/Tom', chemin: TOM },
      { libelle: 'site', chemin: `${TOM}/site` }, { libelle: 'amis', chemin: `${TOM}/site/amis` }])
  })
})

describe('à l’écran', () => {
  let hote: HTMLDivElement
  let racine: Root
  beforeEach(() => {
    vi.resetAllMocks()
    ;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
    hote = document.body.appendChild(document.createElement('div'))
    racine = createRoot(hote)
  })
  afterEach(() => { act(() => racine.unmount()); hote.remove() })
  const monter = () => act(async () => { racine.render(<PhotosARanger />) })
  const bouton = (texte: string) => [...hote.querySelectorAll('button')].find(b => b.textContent?.includes(texte))!

  it('descend dans un dossier, change d’endroit, copie le chemin', async () => {
    photosApi.lister.mockResolvedValue({ telephone: 7, dossiers: DOSSIERS, decisions: [], emplacements: [], endroits: [
      { chemin: TOM, images: 200, photos: 100, a_lire: 12 }, { chemin: MLB, images: 5, photos: 5, a_lire: 0 }] })
    copierTexte.mockResolvedValue(true)
    await monter()
    expect(hote.textContent).toContain("12 images n'ont pas encore été lues")
    expect(hote.textContent).toContain('7 images de sauvegardes de téléphone')
    expect(hote.querySelectorAll('tbody tr')[0].textContent).toContain('site2')      // le plus gros d'abord
    await act(async () => bouton('site / amis / Irlande').click())
    expect([...hote.querySelectorAll('tbody tr')].map(l => l.querySelector('td')!.textContent)).toEqual(
      ['Photos directement dans ce dossier', 'fin'])
    await act(async () => bouton('Copier le chemin').click())
    expect(copierTexte).toHaveBeenCalledWith(`${TOM}/site/amis/Irlande`)
    await act(async () => bouton('homes/MLB').click())
    expect(hote.querySelector('tbody')!.textContent).toContain('Canada')
  })
  it('« Comment ça marche ? » mène à la page du wiki, et disparaît sans wiki réglé', async () => {
    photosApi.lister.mockResolvedValue({ telephone: 0, dossiers: DOSSIERS, decisions: [], emplacements: [], endroits: [
      { chemin: TOM, images: 200, photos: 100, a_lire: 0 }] })
    const lien = () => [...hote.querySelectorAll('a')].find(x => x.textContent === 'Comment ça marche ?')
    await monter()
    expect(lien()).toBeUndefined()
    act(() => { useAuthStore.setState({ wikiUrl: 'https://wiki.test/' }) })
    await monter()
    expect(decodeURIComponent(lien()!.href)).toBe('https://wiki.test/search?term="Retrouver ses photos par date et par lieu"')
    act(() => { useAuthStore.setState({ wikiUrl: null }) })
  })
  it('rien à ranger, puis une panne', async () => {
    photosApi.lister.mockResolvedValue({ telephone: 0, dossiers: [], endroits: [], decisions: [], emplacements: [] })
    await monter()
    expect(hote.textContent).toContain('Toutes les images du NAS sont dans Synology Photos')
    act(() => racine.unmount())
    racine = createRoot(hote)
    photosApi.lister.mockRejectedValue(new Error('panne'))
    await monter()
    expect(hote.textContent).toContain('panne')
    expect(bouton('Réessayer')).toBeTruthy()
  })

  it('décider à qui sont les photos, puis préparer le rangement', async () => {
    photosApi.lister.mockResolvedValue({ telephone: 0, dossiers: DOSSIERS, endroits: [
      { chemin: TOM, images: 200, photos: 100, a_lire: 0 }, { chemin: MLB, images: 5, photos: 5, a_lire: 0 }],
    decisions: [dec(`${TOM}/site`, 'thomas'), dec(`${MLB}/Canada`, 'marie_laure', { emplacement_id: null, attente: 'emplacement' })],
    emplacements: [{ id: 3, libelle: 'Home-TOM', racine: TOM, preparees: 39 }] })
    photosApi.decider.mockResolvedValue({ dossiers: 1, propositions_retirees: 0 })
    photosApi.preparer.mockResolvedValue({ preparees: 39, doublons: 2, sans_arrivee: 0, laissees: 0, introuvables: 0, deja_decidees: 0, retirees: 0 })
    await monter()
    // À la racine du compte : rangées par mois, sans choix possible du mode.
    expect(hote.textContent).toContain('À qui sont les photos de « homes/Tom » ?')
    expect(hote.querySelector('select')!.disabled).toBe(true)
    // La colonne « À qui » montre la décision héritée par « site / amis / Irlande ».
    const ligne = [...hote.querySelectorAll('tbody tr')].find(l => l.textContent?.includes('Irlande'))!
    expect(ligne.textContent).toContain('Thomas')
    expect(hote.querySelector('[data-testid="lots"]')!.textContent).toBe('lot 3 photos []')
    await act(async () => bouton('site / amis / Irlande').click())
    expect(hote.textContent).toContain('Décidé plus haut, sur « site » : Thomas')
    expect(hote.querySelector('[data-testid="lots"]')!.textContent).toBe('lot 3 photos [site/amis/Irlande]')
    await act(async () => bouton('Laisser ici').click())
    expect(photosApi.decider).toHaveBeenCalledWith([`${TOM}/site/amis/Irlande`], 'laisser', 'dossier')
    expect(photosApi.lister).toHaveBeenCalledTimes(2)   // rechargé après la décision
    await act(async () => bouton('Préparer').click())
    expect(photosApi.preparer).toHaveBeenCalledWith(3)
    expect(hote.textContent).toContain('39 photos préparées ; 2 probablement déjà dans Synology Photos')
    // Marie-Laure : son compte n'est pas un emplacement, on le dit, et rien à ranger d'ici.
    await act(async () => bouton('homes/MLB').click())
    await act(async () => bouton('Canada').click())
    expect(hote.textContent).toContain("n'est dans aucun emplacement du Rangement")
    expect(hote.querySelector('[data-testid="lots"]')).toBeNull()
  })
  it('une décision refusée s’affiche', async () => {
    photosApi.lister.mockResolvedValue({ telephone: 0, dossiers: DOSSIERS, decisions: [], emplacements: [], endroits: [
      { chemin: TOM, images: 200, photos: 100, a_lire: 0 }] })
    photosApi.decider.mockRejectedValue(new Error('refusé'))
    await monter()
    await act(async () => bouton('Photos communes').click())
    expect(toast.error).toHaveBeenCalledWith('refusé')
  })
})
