/** Lien vers Synology Photos : où il apparaît, et où il ne doit pas. Chemins fictifs. */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import PlaceSynologyPhotos from '../../components/ged/PlaceSynologyPhotos'
import SynologyPhotosReglage from '../../components/settings/SynologyPhotosReglage'
import { useAuthStore } from '../../stores/authStore'
import { placeDeLaPhoto, placeDuDossier, placeLisible } from '../../utils/synologyPhotos'

vi.unmock('react')
const { toast, copierTexte, systemApi, authApi } = vi.hoisted(() => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() }, copierTexte: vi.fn(),
  systemApi: { getConfig: vi.fn(), updateConfig: vi.fn() }, authApi: { me: vi.fn() },
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../utils/clipboard', () => ({ copierTexte }))
vi.mock('../../api', () => ({ systemApi, authApi, extractApiError: (e: Error) => e.message }))

const URL_PHOTOS = 'https://photos.test/'

describe('la place d’une photo', () => {
  it('espace partagé et espaces personnels, chemin SMB ou Windows', () => {
    expect(placeDeLaPhoto('smb://192.0.2.1/photo/MaTo/livres/a.JPG')).toEqual({ espace: 'Espace partagé', dossier: 'MaTo/livres' })
    expect(placeDeLaPhoto('\\\\192.0.2.1\\homes\\Tom\\Photos\\2019\\a.heic')).toEqual({ espace: 'Espace personnel de Tom', dossier: '2019' })
    expect(placeDeLaPhoto('smb://192.0.2.1/photo/a.jpg')).toEqual({ espace: 'Espace partagé', dossier: '' })
  })
  it('rien ailleurs, ni pour un fichier qui n’est pas une photo', () => {
    for (const c of ['smb://192.0.2.1/homes/Tom/images/a.jpg', 'smb://192.0.2.1/music/a/cover.jpg', 'smb://192.0.2.1/photo/liste.pdf',
      'smb://192.0.2.1/photos/a.jpg', '/app/storage/photo/a.jpg', 'smb://192.0.2.1/', '', null]) expect(placeDeLaPhoto(c)).toBeNull()
  })
  it('un dossier du Rangement', () => {
    expect(placeDuDossier('smb://192.0.2.1/photo/')).toEqual({ espace: 'Espace partagé', dossier: '' })
    expect(placeDuDossier('smb://192.0.2.1/homes/Tom/')).toBeNull()
    expect(placeLisible({ espace: 'Espace partagé', dossier: 'MaTo/livres' })).toBe('Espace partagé › MaTo › livres')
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
    useAuthStore.setState({ photosUrl: URL_PHOTOS })
  })
  afterEach(() => { act(() => racine.unmount()); hote.remove(); useAuthStore.setState({ photosUrl: null }) })
  const bouton = (nom: string) => [...hote.querySelectorAll('button')].find(b => (b.getAttribute('aria-label') ?? b.textContent) === nom)!

  it('la fiche donne le dossier, à copier, et le lien', async () => {
    copierTexte.mockResolvedValue(true)
    await act(async () => racine.render(<PlaceSynologyPhotos chemin="smb://192.0.2.1/photo/MaTo/livres/a.jpg" />))
    expect(hote.textContent).toContain('Espace partagé › MaTo › livres')
    const a = hote.querySelector('a')!
    expect([a.href, a.target, a.rel]).toEqual([URL_PHOTOS, '_blank', 'noopener noreferrer'])
    await act(async () => bouton('Copier le dossier').click())
    expect(copierTexte).toHaveBeenCalledWith('MaTo/livres')
  })
  it('rien sans adresse réglée', async () => {
    useAuthStore.setState({ photosUrl: null })
    await act(async () => racine.render(<PlaceSynologyPhotos chemin="smb://192.0.2.1/photo/a.jpg" />))
    expect(hote.innerHTML).toBe('')
  })
  it('le réglage enregistre l’adresse et rafraîchit le lien ; un refus est dit', async () => {
    systemApi.getConfig.mockResolvedValue({ synology_photos_url: { valeur: '' } })
    systemApi.updateConfig.mockResolvedValue({})
    authApi.me.mockResolvedValue({ auth_active: false, utilisateur: null, synology_photos_url: 'https://nouvelle.test/' })
    await act(async () => racine.render(<SynologyPhotosReglage />))
    expect(bouton('Enregistrer').disabled).toBe(true)
    const champ = hote.querySelector('input')!
    const saisir = (v: string) => act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(champ, v)
      champ.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await saisir(' https://nouvelle.test/ ')
    await act(async () => bouton('Enregistrer').click())
    expect(systemApi.updateConfig).toHaveBeenCalledWith({ synology_photos_url: 'https://nouvelle.test/' })
    expect(useAuthStore.getState().photosUrl).toBe('https://nouvelle.test/')
    systemApi.updateConfig.mockRejectedValue(new Error('refus'))
    await saisir('photos')
    await act(async () => bouton('Enregistrer').click())
    expect(toast.error).toHaveBeenCalledWith('refus')
  })
})
