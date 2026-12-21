/** Rangement › Photos : descendre dans les dossiers, et ce qui s'affiche. Chemins fictifs. */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DossierPhotos } from '../../api/photosARanger'
import PhotosARanger from '../../components/rangement/PhotosARanger'
import { additionner, filAriane, lieuxLisibles, niveau, periode } from '../../components/rangement/niveauxPhotos'

vi.unmock('react')
const { toast, copierTexte, photosApi } = vi.hoisted(() => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() }, copierTexte: vi.fn(), photosApi: { lister: vi.fn() } }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../utils/clipboard', () => ({ copierTexte }))
vi.mock('../../api', () => ({ extractApiError: (e: Error) => e.message }))
vi.mock('../../api/photosARanger', () => ({ photosApi }))

const TOM = 'smb://nas/homes/Tom', MLB = 'smb://nas/homes/MLB'
const d = (endroit: string, sous: string, photos: number, de: string, a: string, plus: Partial<DossierPhotos> = {}): DossierPhotos => ({
  chemin: sous ? `${endroit}/${sous}` : endroit, endroit, photos, autres: 0, a_lire: 0, octets: 1024, de, a, lieux: {}, deja: 0, doubles: 0, ...plus })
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
    photosApi.lister.mockResolvedValue({ telephone: 7, dossiers: DOSSIERS, endroits: [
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
  it('rien à ranger, puis une panne', async () => {
    photosApi.lister.mockResolvedValue({ telephone: 0, dossiers: [], endroits: [] })
    await monter()
    expect(hote.textContent).toContain('Toutes les images du NAS sont dans Synology Photos')
    act(() => racine.unmount())
    racine = createRoot(hote)
    photosApi.lister.mockRejectedValue(new Error('panne'))
    await monter()
    expect(hote.textContent).toContain('panne')
    expect(bouton('Réessayer')).toBeTruthy()
  })
})
