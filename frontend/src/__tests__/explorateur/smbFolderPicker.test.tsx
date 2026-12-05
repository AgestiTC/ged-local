/**
 * Tests — SmbFolderPicker sur l'explorateur commun + adaptateur sourceSmb (étape 8).
 * Rendu réel, API simulée : choix d'un dossier SMB / local, échec de lecture.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const browse = vi.fn()
const shares = vi.fn()
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() }
vi.mock('../../api', () => ({
  sourcesApi: { browse: (...a: unknown[]) => browse(...a), shares: (...a: unknown[]) => shares(...a) },
  extractApiError: (e: unknown, d: string) => (e as Error)?.message || d,
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import SmbFolderPicker from '../../components/ged/SmbFolderPicker'
import { choixDepuis, decouperUriSmb, uriSmb } from '../../components/ged/sourceSmb'
import type { Source } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const base = { libelle: 'NAS', secret_defini: true, actif: true }
const smb = { ...base, id: 's1', type: 'smb', hote: 'nas' } as Source
const local = { ...base, id: 'l1', type: 'local' } as Source
const dossier = (nom: string) => ({ nom, dossier: true, taille: 0 })

let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  browse.mockReset(); shares.mockReset(); toast.error.mockReset()
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const bouton = (texte: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === texte)
const cliquer = async (texte: string) => {
  const b = bouton(texte)
  if (!b) throw new Error(`bouton « ${texte} » introuvable`)
  await act(async () => { b.click() })
}
const monter = async (source: Source, onPick = vi.fn()) => {
  await act(async () => { racine.render(<SmbFolderPicker source={source} onPick={onPick} onClose={() => undefined} />) })
  return onPick
}

describe('sourceSmb — URI', () => {
  it('uriSmb et decouperUriSmb font l’aller-retour', () => {
    expect(uriSmb('nas', 'homes', '/')).toBe('smb://nas/homes')
    expect(uriSmb('nas', 'homes', '/Tom/Docs')).toBe('smb://nas/homes/Tom/Docs')
    expect(decouperUriSmb('smb://nas/homes', 'nas')).toEqual({ partage: 'homes', chemin: '/' })
    expect(decouperUriSmb('smb://nas/homes/Tom/Docs', 'nas')).toEqual({ partage: 'homes', chemin: '/Tom/Docs' })
    expect(decouperUriSmb(uriSmb('nas', 'p', '/a b'), 'nas')).toEqual({ partage: 'p', chemin: '/a b' })
  })
  it('choixDepuis : null à la racine SMB, sinon préfixe / libellé / choix', () => {
    expect(choixDepuis(smb, '')).toBeNull()
    expect(choixDepuis(smb, 'smb://nas/homes')).toEqual(['smb://nas/homes', 'homes', { partage: 'homes', chemin: '/' }])
    expect(choixDepuis(smb, 'smb://nas/homes/Tom')).toEqual(['smb://nas/homes/Tom', 'homes/Tom', { partage: 'homes', chemin: '/Tom' }])
    expect(choixDepuis(local, '/docs')).toEqual(['/docs', '/docs', { partage: null, chemin: '/docs' }])
  })
})

describe('SmbFolderPicker', () => {
  it('SMB : partages → dossier → « Choisir » renvoie l’URI, le libellé et le choix', async () => {
    shares.mockResolvedValue(['homes'])
    browse.mockImplementation(async (_id: string, chemin: string) => (chemin === '/' ? [dossier('Tom')] : []))
    const onPick = await monter(smb)
    expect(bouton('Choisir ce dossier')).toBeUndefined()   // pas de choix sur la liste des partages

    await cliquer('homes')
    expect(browse).toHaveBeenCalledWith('s1', '/', 'homes')
    await cliquer('Tom')
    expect(browse).toHaveBeenCalledWith('s1', '/Tom', 'homes')
    await cliquer('Choisir ce dossier')
    expect(onPick).toHaveBeenCalledWith('smb://nas/homes/Tom', 'homes/Tom', { partage: 'homes', chemin: '/Tom' })
  })

  it('SMB : à la racine d’un partage, le préfixe est celui du partage', async () => {
    shares.mockResolvedValue(['homes'])
    browse.mockResolvedValue([])
    const onPick = await monter(smb)
    await cliquer('homes')
    await cliquer('Choisir ce dossier')
    expect(onPick).toHaveBeenCalledWith('smb://nas/homes', 'homes', { partage: 'homes', chemin: '/' })
  })

  it('local : racine puis sous-dossier', async () => {
    browse.mockImplementation(async (_id: string, chemin: string) => (chemin === '/' ? [dossier('docs')] : []))
    const onPick = await monter(local)
    await cliquer('Choisir ce dossier')
    expect(onPick).toHaveBeenLastCalledWith('/', '/', { partage: null, chemin: '/' })
    await cliquer('docs')
    await cliquer('Choisir ce dossier')
    expect(onPick).toHaveBeenLastCalledWith('/docs', '/docs', { partage: null, chemin: '/docs' })
  })

  it('un dossier illisible : toast, et on reste dans le dossier courant', async () => {
    shares.mockResolvedValue(['homes'])
    browse.mockImplementation(async (_id: string, chemin: string) => {
      if (chemin === '/Tom') throw new Error('refusé')
      return [dossier('Tom')]
    })
    await monter(smb)
    await cliquer('homes')
    await cliquer('Tom')
    expect(toast.error).toHaveBeenCalledWith('Dossier illisible')
    expect(hote.querySelector('[aria-current="page"]')?.textContent).toBe('homes')
  })

  it('les partages illisibles : toast « Exploration impossible »', async () => {
    shares.mockRejectedValue(new Error('non'))
    await monter(smb)
    expect(toast.error).toHaveBeenCalledWith('Exploration impossible')
  })
})

describe('SmbFolderPicker — cause de l’échec', () => {
  it('la racine SMB en échec affiche la cause, pas « Aucun partage »', async () => {
    shares.mockRejectedValue(new Error('Mot de passe à re-saisir'))
    await monter(smb)
    expect(hote.textContent).toContain('Mot de passe à re-saisir')
    expect(hote.textContent).not.toContain('Aucun partage')
    expect(hote.querySelector('button[aria-label="Fermer"]')).not.toBeNull()
  })
})
