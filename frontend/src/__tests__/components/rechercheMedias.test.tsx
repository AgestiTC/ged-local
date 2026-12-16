/** Tests — Recherche de médias (lycostorrent, étape 6) : confirmation Internet, polling, badge Plex, panne lisible, jamais d'Adulte. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { api, toasts } = vi.hoisted(() => ({
  api: { trackers: vi.fn(), lancer: vi.fn(), lire: vi.fn() },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('../../api/medias', () => ({ mediasApi: api }))
vi.mock('../../api', () => ({ extractApiError: (e: unknown, d = 'erreur') => (e as { detail?: string })?.detail ?? d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))
vi.mock('../../components/common/ConfirmationSortieInternet', () => ({
  ConfirmationSortieInternet: (p: { titre: string; message?: unknown; onConfirmer: () => void; onAnnuler: () => void }) => (
    <div role="alertdialog"><span>{p.titre}</span>{p.message as never}
      <button type="button" onClick={p.onConfirmer}>Continuer</button><button type="button" onClick={p.onAnnuler}>Annuler</button></div>),
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import RechercheMedias from '../../components/telechargements/RechercheMedias'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  vi.resetAllMocks(); vi.useFakeTimers()
  api.trackers.mockResolvedValue({ trackers: [{ id: '12', label: 'Tracker A' }, { id: '13', label: 'Tracker B' }] })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove(); vi.useRealTimers() })

const rendre = () => act(async () => { racine.render(<MemoryRouter><RechercheMedias /></MemoryRouter>) })
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes(t)) as HTMLButtonElement
const clic = (el: Element) => act(async () => { (el as HTMLElement).click() })
const ecrire = (el: HTMLInputElement, v: string) => act(async () => {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!.set!.call(el, v)
  el.dispatchEvent(new Event('input', { bubbles: true }))
})
const avancer = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

const R = (o: object = {}) => ({ titre: 'Dune.2021.1080p', lien: 'magnet:?xt=1', info_url: 'http://192.168.0.5/t/1', guid: 'g', taille: 4_294_967_296,
  sources: 50, clients: 2, date: 'il y a 2 j', date_ts: 1, indexeur: 'Idx', facettes: {}, deja_possede: false, possede_type: null, ...o })

async function chercher(texte = 'dune') {
  await rendre()
  await ecrire(hote.querySelector<HTMLInputElement>('input[type=search]')!, texte)
  await clic(bouton('Rechercher'))
}

describe('recherche de médias', () => {
  it('non réglé : renvoie vers les Paramètres', async () => {
    api.trackers.mockRejectedValue({ status: 409, detail: "Règle d'abord lycostorrent" })
    await rendre()
    expect(hote.querySelector('a[href="/settings?section=set-medias"]')).not.toBeNull()
  })

  it('jamais de catégorie Adulte, et les trackers sont proposés', async () => {
    await rendre()
    const options = Array.from(hote.querySelectorAll('select option')).map(o => o.textContent ?? '')
    expect(options.length).toBeGreaterThan(2)
    expect(options.join('|').toLowerCase()).not.toMatch(/adulte|adult|xxx/)
    expect(hote.textContent).toContain('Tracker A')
    expect(hote.querySelectorAll('input[type=checkbox]').length).toBe(2)
  })

  it('demande la confirmation Internet avant de lancer, et Annuler ne lance rien', async () => {
    await chercher()
    expect(api.lancer).not.toHaveBeenCalled()
    expect(hote.querySelector('[role=alertdialog]')).not.toBeNull()
    expect(hote.textContent).toContain('Seuls le texte de la recherche')
    await clic(bouton('Annuler'))
    expect(api.lancer).not.toHaveBeenCalled()
    expect(hote.querySelector('[role=alertdialog]')).toBeNull()
  })

  it('lance, relit toutes les 2 s, puis affiche résultats, badge Plex et lien Voir', async () => {
    api.lancer.mockResolvedValue({ cle: 'abc', aucun_tracker: false })
    api.lire.mockResolvedValueOnce({ statut: 'en_cours', resultats: [], adultes_masques: 0, plex: null })
      .mockResolvedValue({ statut: 'terminee', adultes_masques: 2, plex: 'ok',
        resultats: [R({ deja_possede: true, possede_type: 'film' }), R({ titre: 'Autre.2020', deja_possede: false, sources: 3, info_url: null, taille: 1_500_000 })] })
    await chercher()
    await clic(bouton('Continuer'))
    expect(api.lancer).toHaveBeenCalledWith({ q: 'dune', cat: null, trackers: [] })
    expect(hote.textContent).toContain('Recherche en cours')
    await avancer(2100)
    await avancer(2100)
    expect(api.lire).toHaveBeenCalledWith('abc')
    expect(hote.textContent).toContain('Dune.2021.1080p')
    expect(hote.textContent).toContain('Déjà dans Plex')
    expect(hote.textContent?.match(/Déjà dans Plex/g)?.length).toBe(1)
    expect(hote.textContent).toContain('4 Go')
    expect(hote.textContent).toContain('2 résultats pour adultes masqués')
    const voir = hote.querySelectorAll<HTMLAnchorElement>('a[href="http://192.168.0.5/t/1"]')
    expect(voir.length).toBe(1)
    expect(voir[0].rel).toContain('noopener')
    expect(hote.textContent).not.toContain('Recherche en cours')
    const n = api.lire.mock.calls.length
    await avancer(6000)
    expect(api.lire.mock.calls.length).toBe(n)         // terminée : on ne relit plus
  })

  it('envoie seulement les trackers cochés, et la catégorie choisie', async () => {
    api.lancer.mockResolvedValue({ cle: null, aucun_tracker: true })
    await rendre()
    await clic(hote.querySelectorAll('input[type=checkbox]')[1])           // décoche B
    await ecrire(hote.querySelector<HTMLInputElement>('input[type=search]')!, 'album')
    const sel = hote.querySelector('select')!
    await act(async () => { sel.value = 'music'; sel.dispatchEvent(new Event('change', { bubbles: true })) })
    await clic(bouton('Rechercher')); await clic(bouton('Continuer'))
    expect(api.lancer).toHaveBeenCalledWith({ q: 'album', cat: 'music', trackers: ['12'] })
    expect(hote.textContent).toContain('Aucun tracker')
  })

  it('lycostorrent injoignable : message lisible, pas de page blanche, et on arrête de relire', async () => {
    api.lancer.mockResolvedValue({ cle: 'abc', aucun_tracker: false })
    api.lire.mockRejectedValue({ detail: 'lycostorrent ne répond pas : est-il démarré ?' })
    await chercher()
    await clic(bouton('Continuer'))
    await avancer(2100); await avancer(2100); await avancer(2100)
    expect(hote.textContent).toContain('lycostorrent ne répond pas')
    const n = api.lire.mock.calls.length
    await avancer(6000)
    expect(api.lire.mock.calls.length).toBe(n)
    expect(hote.querySelector('input[type=search]')).not.toBeNull()
  })

  it('échec au lancement : message lisible', async () => {
    api.lancer.mockRejectedValue({ detail: "lycostorrent refuse la clé d'API" })
    await chercher()
    await clic(bouton('Continuer'))
    expect(hote.textContent).toContain("refuse la clé d'API")
  })

  it('recherche perdue ou en erreur : le dit', async () => {
    api.lancer.mockResolvedValue({ cle: 'abc', aucun_tracker: false })
    api.lire.mockResolvedValue({ statut: 'inconnue', resultats: [], adultes_masques: 0, plex: null })
    await chercher()
    await clic(bouton('Continuer'))
    await avancer(2100)
    expect(hote.textContent).toContain('Relance la recherche')
  })

  it('Plex indisponible : le badge est remplacé par une note, la liste reste', async () => {
    api.lancer.mockResolvedValue({ cle: 'abc', aucun_tracker: false })
    api.lire.mockResolvedValue({ statut: 'terminee', adultes_masques: 0, plex: 'indisponible', resultats: [R({ deja_possede: null })] })
    await chercher()
    await clic(bouton('Continuer'))
    await avancer(2100)
    expect(hote.textContent).toContain('Dune.2021.1080p')
    expect(hote.textContent).not.toContain('Déjà dans Plex')
    expect(hote.textContent).toContain('Plex ne répond pas')
  })

  it('repérage Plex pas encore prêt (juste après un démarrage) : une note discrète l’explique', async () => {
    api.lancer.mockResolvedValue({ cle: 'abc', aucun_tracker: false })
    api.lire.mockResolvedValue({ statut: 'terminee', adultes_masques: 0, plex: 'en_attente', resultats: [R({ deja_possede: null })] })
    await chercher()
    await clic(bouton('Continuer'))
    await avancer(2100)
    expect(hote.textContent).toContain('Dune.2021.1080p')
    expect(hote.textContent).toContain('en préparation')
    expect(hote.textContent).not.toContain('Plex ne répond pas')
  })

  it('aucun résultat', async () => {
    api.lancer.mockResolvedValue({ cle: 'abc', aucun_tracker: false })
    api.lire.mockResolvedValue({ statut: 'terminee', adultes_masques: 0, plex: 'ok', resultats: [] })
    await chercher()
    await clic(bouton('Continuer'))
    await avancer(2100)
    expect(hote.textContent).toContain('Aucun résultat')
  })

  it('une série possédée dit « Série dans Plex », pas « Déjà dans Plex »', async () => {
    api.lancer.mockResolvedValue({ cle: 'abc', aucun_tracker: false })
    api.lire.mockResolvedValue({ statut: 'terminee', adultes_masques: 0, plex: 'ok',
      resultats: [R({ titre: 'Young.Sherlock.S01', deja_possede: true, possede_type: 'serie' })] })
    await chercher(); await clic(bouton('Continuer')); await avancer(2100)
    expect(hote.textContent).toContain('Série dans Plex')
    expect(hote.textContent).not.toContain('Déjà dans Plex')
  })

  it('n\'affiche jamais un lien « Voir » qui n\'est pas http(s)', async () => {
    api.lancer.mockResolvedValue({ cle: 'abc', aucun_tracker: false })
    api.lire.mockResolvedValue({ statut: 'terminee', adultes_masques: 0, plex: 'ok',
      resultats: [R({ info_url: 'javascript:alert(1)' }), R({ titre: 'B', info_url: 'HTTPS://192.168.0.5/x' })] })
    await chercher(); await clic(bouton('Continuer')); await avancer(2100)
    expect(hote.querySelector('a[href^="javascript"]')).toBeNull()
    expect(hote.querySelectorAll('a[target=_blank]').length).toBe(1)
  })

  it('une réponse périmée d\'une ancienne recherche est ignorée', async () => {
    let finLente: (v: unknown) => void = () => {}
    api.lancer.mockResolvedValueOnce({ cle: 'ancienne', aucun_tracker: false }).mockResolvedValueOnce({ cle: 'nouvelle', aucun_tracker: false })
    api.lire.mockImplementation((cle: string) => cle === 'ancienne'
      ? new Promise(r => { finLente = r })
      : Promise.resolve({ statut: 'terminee', adultes_masques: 0, plex: 'ok', resultats: [R({ titre: 'NOUVEAU' })] }))
    await chercher('un'); await clic(bouton('Continuer'))
    await avancer(2100)                                                // lecture lente de l'ancienne en vol
    await ecrire(hote.querySelector<HTMLInputElement>('input[type=search]')!, 'deux')
    await clic(bouton('Rechercher')); await clic(bouton('Continuer'))
    await act(async () => { finLente({ statut: 'terminee', adultes_masques: 0, plex: 'ok', resultats: [R({ titre: 'ANCIEN' })] }) })
    expect(hote.textContent).not.toContain('ANCIEN')                   // réponse périmée : ignorée
    await avancer(2100)
    expect(hote.textContent).toContain('NOUVEAU')
    expect(hote.textContent).not.toContain('ANCIEN')
  })

  it('échec du chargement des trackers : message et bouton Réessayer', async () => {
    api.trackers.mockRejectedValueOnce({ detail: 'lycostorrent ne répond pas' }).mockResolvedValue({ trackers: [{ id: '12', label: 'Tracker A' }] })
    await rendre()
    expect(hote.textContent).toContain('lycostorrent ne répond pas')
    await clic(bouton('Réessayer'))
    expect(hote.textContent).toContain('Tracker A')
    expect(hote.textContent).not.toContain('lycostorrent ne répond pas')
  })

  it('deux échecs de lecture sont tolérés, le troisième affiche la panne et « Réessayer la lecture »', async () => {
    api.lancer.mockResolvedValue({ cle: 'abc', aucun_tracker: false })
    const fin = { statut: 'terminee', adultes_masques: 0, plex: 'ok', resultats: [R({ titre: 'ENFIN' })] }
    api.lire.mockRejectedValueOnce({ detail: 'coupure' }).mockRejectedValueOnce({ detail: 'coupure' })
      .mockRejectedValueOnce({ detail: 'coupure' }).mockResolvedValue(fin)
    await chercher(); await clic(bouton('Continuer'))
    await avancer(2100); await avancer(2100)
    expect(hote.textContent).not.toContain('coupure')                  // 2 échecs : toujours « en cours »
    expect(hote.textContent).toContain('Recherche en cours')
    await avancer(2100)
    expect(hote.textContent).toContain('coupure')
    expect(bouton('Réessayer la lecture')).toBeDefined()
    await clic(bouton('Réessayer la lecture'))
    expect(api.lancer).toHaveBeenCalledTimes(1)                        // pas de nouvelle recherche ni de confirmation
    expect(hote.textContent).toContain('ENFIN')
  })
})
