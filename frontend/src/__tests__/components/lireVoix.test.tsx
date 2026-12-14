/** Tests — « Lire à voix haute » une réponse de l'IA (Home Assistant). Rendu réel, API simulée. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
vi.unmock('use-sync-external-store/shim/with-selector.js')   // sinon un changement du store ne redessine rien
vi.mock('../../api', () => ({ extractApiError: () => 'Home Assistant injoignable' }))
const api = vi.hoisted(() => ({ etat: vi.fn(), appareils: vi.fn(), choisir: vi.fn(), lire: vi.fn(), arreter: vi.fn() }))
vi.mock('../../api/lectureVoix', () => ({ lectureVoixApi: api }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
const role = vi.hoisted(() => ({ valeur: 'utilisateur' }))
vi.mock('../../stores/authStore', () => ({
  useAuthStore: (f: (s: unknown) => unknown) => f({ authActive: true, utilisateur: { role: role.valeur } }),
}))
vi.mock('../../stores/iaDestinationStore', () => ({
  useIaDestinationStore: (f: (s: unknown) => unknown) => f({ destination: 'local' }),
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import LireVoix from '../../components/ia/LireVoix'
import { useLectureVoixStore } from '../../stores/lectureVoixStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
const CHOIX = { cible: 'media_player.g', nom: 'HA-GOOGLEHOME', tts: 'tts.piper', voix_locale: false, locale: true, arretable: true }
const APPAREILS = {
  assistants: [{ entity_id: 'assist_satellite.j', nom: 'HA-JABRA', etat: 'idle' }],
  enceintes: [{ entity_id: 'media_player.g', nom: 'HA-GOOGLEHOME', etat: 'off' }],
  voix: [{ entity_id: 'tts.google', nom: 'Google', etat: null, locale: false },
    { entity_id: 'tts.piper', nom: 'Piper', etat: null, locale: true }],
}
const rendre = (choix: unknown, configure = true) => act(async () => {
  useLectureVoixStore.setState({ etat: { configure, choix } as never, enLecture: null })
  racine.render(<LireVoix texte="Bonjour" />)
})
const bouton = (nom: string) => [...hote.querySelectorAll('button')]
  .find(b => b.getAttribute('aria-label') === nom || b.textContent === nom)
const cliquer = (nom: string) => act(async () => { bouton(nom)!.click(); await new Promise(r => setTimeout(r, 0)) })
const choisirAppareil = (valeur: string) => act(async () => {
  const s = hote.querySelector('select')!
  s.value = valeur
  s.dispatchEvent(new Event('change', { bubbles: true }))
})

beforeEach(() => {
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  vi.clearAllMocks(); role.valeur = 'utilisateur'
  api.etat.mockResolvedValue({ configure: false, choix: null })
  api.appareils.mockResolvedValue(APPAREILS)
  api.lire.mockResolvedValue({ nom: 'HA-GOOGLEHOME', coupe: false, secondes: 60 })
  api.arreter.mockResolvedValue({})
})
afterEach(() => { act(() => racine.unmount()); hote.remove(); vi.useRealTimers() })

describe('Lire à voix haute', () => {
  it("n'apparaît ni sans Home Assistant, ni pour un enfant", async () => {
    await rendre(null, false); expect(hote.querySelector('button')).toBeNull()
    role.valeur = 'enfant'
    await rendre(CHOIX); expect(hote.querySelector('button')).toBeNull()
  })

  it("lit d'un clic, puis s'arrête", async () => {
    await rendre(CHOIX); await cliquer('Lire à voix haute')
    expect(api.lire).toHaveBeenCalledWith('Bonjour', false, false)
    await cliquer('Arrêter la lecture')
    expect(api.arreter).toHaveBeenCalled()
    expect(bouton('Lire à voix haute')).toBeTruthy()
  })

  it('un assistant vocal ne propose pas « Arrêter »', async () => {
    await rendre({ ...CHOIX, arretable: false }); await cliquer('Lire à voix haute')
    expect(api.lire).toHaveBeenCalled()
    expect(bouton('Arrêter la lecture')).toBeUndefined()
  })

  it("premier clic : choix de l'appareil, voix locale par défaut, puis lecture", async () => {
    api.choisir.mockResolvedValue({ configure: true, choix: CHOIX })
    await rendre(null); await cliquer('Lire à voix haute')
    expect(api.lire).not.toHaveBeenCalled()
    await choisirAppareil('media_player.g')
    expect(hote.querySelector('input[type=checkbox]')).toBeNull()   // Piper est reconnu local
    await cliquer('Choisir et lire')
    expect(api.choisir).toHaveBeenCalledWith({ cible: 'media_player.g', nom: 'HA-GOOGLEHOME', tts: 'tts.piper', voix_locale: false })
    expect(api.lire).toHaveBeenCalledWith('Bonjour', false, false)
  })

  it("changer d'appareil pendant une lecture retire « Arrêter », qui viserait le nouveau", async () => {
    api.choisir.mockResolvedValue({ configure: true, choix: CHOIX })
    await rendre(CHOIX); await cliquer('Lire à voix haute')
    await cliquer("Changer d'appareil de lecture"); await cliquer('Enregistrer')
    expect(bouton('Arrêter la lecture')).toBeUndefined()
    expect(api.lire).toHaveBeenCalledTimes(1)
  })

  it("une voix inconnue se confirme avant chaque lecture", async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    await rendre({ ...CHOIX, locale: false }); await cliquer('Lire à voix haute')
    expect(api.lire).not.toHaveBeenCalled()
    expect(hote.textContent).toContain('envoyé sur Internet')
    vi.setSystemTime(Date.now() + 1000)
    await cliquer('Continuer')
    expect(api.lire).toHaveBeenCalledWith('Bonjour', true, false)
  })

  it("un document : son texte est cherché au clic, et un document sans texte le dit", async () => {
    const chercher = vi.fn().mockResolvedValueOnce('a'.repeat(40_000)).mockResolvedValueOnce(' ')
    await act(async () => {
      useLectureVoixStore.setState({ etat: { configure: true, choix: { ...CHOIX, arretable: false } } as never, enLecture: null })
      racine.render(<LireVoix document texte={chercher} />)
    })
    expect(chercher).not.toHaveBeenCalled()
    await cliquer('Lire à voix haute')
    expect(api.lire).toHaveBeenCalledWith('a'.repeat(31_000), false, true)
    await cliquer('Lire à voix haute')
    expect(api.lire).toHaveBeenCalledTimes(1)
    expect(toast.info).toHaveBeenCalledWith(expect.stringContaining('Aucun texte à lire'))
  })

  it("dit l'échec et rend le bouton", async () => {
    api.lire.mockRejectedValue(new Error('x'))
    await rendre(CHOIX); await cliquer('Lire à voix haute')
    expect(toast.error).toHaveBeenCalledWith('Home Assistant injoignable')
    expect(bouton('Lire à voix haute')!.hasAttribute('disabled')).toBe(false)
  })
})
