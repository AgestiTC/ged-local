/**
 * Tests — Nouveautés, Découvrir et Veille de lycostorrent (étape 7b) : onglets de la page, lecture sans confirmation,
 * envoi avec confirmation Internet (annuler = aucun appel), badges Plex, veille (vérifier avec confirmation, pause/reprise,
 * proposition déjà envoyée), « Ouvrir lycostorrent ». Aucun lien de torrent n'est jamais à l'écran ni envoyé.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { api, toasts } = vi.hoisted(() => ({
  api: {
    reglages: vi.fn(), clients: vi.fn(), modules: vi.fn(), nouveautes: vi.fn(), envoyerNouveaute: vi.fn(), grille: vi.fn(), fiche: vi.fn(),
    torrentsDecouvrir: vi.fn(), envoyerDecouvrir: vi.fn(), veilles: vi.fn(), verifierVeille: vi.fn(), pauseVeille: vi.fn(),
    reprendreVeille: vi.fn(), envoyerProposition: vi.fn(), trackers: vi.fn(),
  },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('../../api/medias', () => ({ mediasApi: api }))
vi.mock('../../api/telechargements', () => ({ lireEtatTelechargements: vi.fn().mockResolvedValue({ reglee: false }), seedmoverActions: {} }))
vi.mock('../../api', () => ({ extractApiError: (e: unknown, d = 'erreur') => (e as { detail?: string })?.detail ?? d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: vi.fn() }))
vi.mock('../../stores/iaDestinationStore', () => ({ useIaDestinationStore: (f: (s: unknown) => unknown) => f({ destination: 'local' }) }))
vi.mock('../../components/common/ConfirmationSortieInternet', () => ({
  ConfirmationSortieInternet: (p: { titre: string; message?: unknown; onConfirmer: () => void; onAnnuler: () => void }) => (
    <div role="alertdialog"><span>{p.titre}</span>{p.message as never}
      <button type="button" onClick={p.onConfirmer}>Continuer</button><button type="button" onClick={p.onAnnuler}>Annuler</button></div>),
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import TelechargementsPage, { adresseOnglet } from '../../pages/TelechargementsPage'
import Nouveautes from '../../components/telechargements/Nouveautes'
import DecouvrirMedias from '../../components/telechargements/DecouvrirMedias'
import VeilleMedias, { lienVeille } from '../../components/telechargements/VeilleMedias'
import { envoiIncertain, useChargement } from '../../components/telechargements/EnvoiClient'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(api.reglages).mockResolvedValue({ reglages: { url: 'http://192.168.0.10:5002', cle_definie: true } })
  api.clients.mockResolvedValue({ clients: [{ id: '1', label: 'qbit', provider: 'qbittorrent' }, { id: '2', label: 'deluge', provider: 'deluge' }] })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = (el: React.ReactElement, url = '/') => act(async () => { racine.render(<MemoryRouter initialEntries={[url]}>{el}</MemoryRouter>) })
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes(t)) as HTMLButtonElement
const carte = (texte: string) => Array.from(hote.querySelectorAll<HTMLButtonElement>('ul button')).find(b => b.textContent?.includes(texte))!
const fermerFiche = () => hote.querySelector('[role=dialog] button[data-modale-fermer]')
const parLabel = (debut: string) => hote.querySelector<HTMLButtonElement>(`button[aria-label^="${debut}"]`)!
const clic = (el: Element | null | undefined) => act(async () => { (el as HTMLElement).click() })

const T = (o: object = {}) => ({ titre: 'Dune.2021.1080p', lien: null, info_url: 'http://192.168.0.5/t/1', guid: 'g1', taille: 4_294_967_296,
  sources: 50, clients: 2, date: 'il y a 2 j', date_ts: 1, indexeur: 'Idx', facettes: {}, deja_possede: false, possede_type: null,
  badges: ['1080p', 'WEB'], ...o })
const G = (o: object = {}) => ({ titre: 'Dune', annee: 2021, media_type: 'movie', tmdb_id: 42, artiste: null,
  sources: 50, deja_possede: true, possede_type: 'film', torrents: [T(), T({ titre: 'Dune.2021.2160p', guid: 'g2', deja_possede: false })], ...o })

// ─── Page : onglets ──────────────────────────────────────────────────────────────────────────────

describe('onglets de la page Téléchargements', () => {
  it('propose Nouveautés, Découvrir et Veille, au même style que les autres', async () => {
    await rendre(<TelechargementsPage />)
    const libelles = Array.from(hote.querySelectorAll('[aria-label=Section] button')).map(b => b.textContent)
    expect(libelles).toEqual(['Transferts', 'Recherche', 'Nouveautés', 'Découvrir', 'Veille'])
    expect(hote.querySelector('[aria-label=Section] button[aria-pressed=true]')?.textContent).toBe('Transferts')
  })

  it.each([['nouveautes', 'Nouveautés'], ['decouvrir', 'Découvrir'], ['veille', 'Veille']])('?onglet=%s ouvre « %s »', async (cle, libelle) => {
    api.modules.mockResolvedValue({ modules: [] }); api.grille.mockResolvedValue({ items: [], en_cache: true, plex: 'ok' })
    api.veilles.mockResolvedValue({ veilles: [], plex: 'ok' })
    await rendre(<TelechargementsPage />, `/?onglet=${cle}`)
    expect(hote.querySelector('[aria-label=Section] button[aria-pressed=true]')?.textContent).toBe(libelle)
    expect(hote.querySelector('h1')?.textContent).toContain(libelle)
  })

  it('cliquer sur un onglet le montre', async () => {
    api.modules.mockResolvedValue({ modules: [{ id: 'movies', label: 'Films', media_type: 'movie' }] })
    api.nouveautes.mockResolvedValue({ groupes: [], trackers_en_erreur: [], plex: 'ok' })
    await rendre(<TelechargementsPage />)
    await clic(bouton('Nouveautés'))
    expect(bouton('Nouveautés').getAttribute('aria-pressed')).toBe('true')
    expect(api.modules).toHaveBeenCalled()
  })

  it('/medias (menu « Chercher un média ») ouvre la Recherche, et « Transferts » ramène à SeedMover', async () => {
    api.trackers.mockRejectedValue({ detail: 'lycostorrent non réglé' })
    await rendre(<TelechargementsPage />, '/medias')
    expect(hote.querySelector('[aria-label=Section] button[aria-pressed=true]')?.textContent).toBe('Recherche')
    expect(hote.querySelector('h1')?.textContent).toContain('Recherche de médias')
    await clic(bouton('Transferts'))
    expect(hote.querySelector('[aria-label=Section] button[aria-pressed=true]')?.textContent).toBe('Transferts')
  })

  it('chaque onglet a son adresse : SeedMover pour les transferts, lycostorrent pour le reste', () => {
    expect(adresseOnglet('transferts')).toBe('/telechargements')
    expect(adresseOnglet('recherche')).toBe('/medias')
    expect(adresseOnglet('veille')).toBe('/medias?onglet=veille')
  })

  it('un onglet inconnu retombe sur Transferts', async () => {
    await rendre(<TelechargementsPage />, '/?onglet=nimporte')
    expect(hote.querySelector('[aria-label=Section] button[aria-pressed=true]')?.textContent).toBe('Transferts')
  })
})

// ─── Nouveautés ──────────────────────────────────────────────────────────────────────────────────

describe('Nouveautés', () => {
  beforeEach(() => {
    api.modules.mockResolvedValue({ modules: [{ id: 'movies', label: 'Films', media_type: 'movie' }, { id: 'tv', label: 'Séries', media_type: 'tv' }] })
    api.nouveautes.mockResolvedValue({ groupes: [G()], trackers_en_erreur: ['T1'], plex: 'ok' })
  })

  it('non réglé : renvoie vers les Paramètres', async () => {
    api.modules.mockRejectedValue({ response: { status: 409 }, detail: 'Règle' })
    await rendre(<Nouveautes />)
    expect(hote.querySelector('a[href="/settings?section=set-telechargements"]')).not.toBeNull()
  })

  it('lit le premier module SANS confirmation Internet, avec badge Plex et trackers en erreur', async () => {
    await rendre(<Nouveautes />)
    expect(api.nouveautes).toHaveBeenCalledWith('movies')
    expect(hote.querySelector('[role=alertdialog]')).toBeNull()
    expect(hote.textContent).toContain('Dune (2021)')
    expect(hote.textContent).toContain('Déjà dans Plex')
    expect(hote.textContent).toContain('Trackers en erreur chez lycostorrent : T1')
    expect(hote.querySelector('[aria-label=Module] button[aria-pressed=true]')?.textContent).toBe('Films')
  })

  it('changer de module relit', async () => {
    await rendre(<Nouveautes />)
    await clic(bouton('Séries'))
    expect(api.nouveautes).toHaveBeenLastCalledWith('tv')
  })

  it('envoi : client → confirmation → appel avec module, guid, client (jamais un lien) puis « Envoyé à »', async () => {
    api.envoyerNouveaute.mockResolvedValue({ envoye: true, client: 'deluge' })
    await rendre(<Nouveautes />)
    await clic(hote.querySelector('li button[aria-expanded]'))
    await clic(parLabel('Envoyer « Dune.2021.2160p'))
    await act(async () => { const s = hote.querySelector<HTMLSelectElement>('[role=dialog] select')!; s.value = '2'; s.dispatchEvent(new Event('change', { bubbles: true })) })
    await clic(bouton('Envoyer au client'))
    expect(api.envoyerNouveaute).not.toHaveBeenCalled()
    expect(hote.querySelector('[role=alertdialog]')).not.toBeNull()
    await clic(bouton('Continuer'))
    expect(api.envoyerNouveaute).toHaveBeenCalledWith({ module: 'movies', guid: 'g2', client_id: '2' })
    expect(hote.textContent).toContain('Envoyé à deluge')
    expect(hote.textContent).not.toMatch(/magnet:|apikey/)
  })

  it('annuler la confirmation : aucun appel d\'envoi', async () => {
    await rendre(<Nouveautes />)
    await clic(hote.querySelector('li button[aria-expanded]'))
    await clic(parLabel('Envoyer « Dune.2021.1080p'))
    await clic(bouton('Envoyer au client')); await clic(bouton('Annuler'))
    expect(api.envoyerNouveaute).not.toHaveBeenCalled()
    expect(hote.textContent).not.toContain('Envoyé à')
  })

  it('torrent introuvable (404) : message, pas de « Envoyé »', async () => {
    api.envoyerNouveaute.mockRejectedValue({ response: { status: 404 }, detail: 'Torrent introuvable dans les Nouveautés : elles ont changé, recharge-les.' })
    await rendre(<Nouveautes />)
    await clic(hote.querySelector('li button[aria-expanded]'))
    await clic(parLabel('Envoyer « Dune.2021.1080p'))
    await clic(bouton('Envoyer au client')); await clic(bouton('Continuer'))
    expect(hote.textContent).toContain('elles ont changé')
    expect(hote.textContent).not.toContain('Envoyé à')
  })

  it('panne de lycostorrent : message et « Réessayer »', async () => {
    api.nouveautes.mockRejectedValueOnce({ detail: 'lycostorrent ne répond pas : est-il démarré ?' })
    await rendre(<Nouveautes />)
    expect(hote.textContent).toContain('est-il démarré')
    await clic(bouton('Réessayer'))
    expect(hote.textContent).toContain('Dune (2021)')
  })
})

// ─── Découvrir ───────────────────────────────────────────────────────────────────────────────────

describe('Découvrir', () => {
  const CARTE = { tmdb_id: 42, media_type: 'movie', titre: 'Dune', annee: 2021, note: 8, nb_torrents: 2, deja_possede: true, possede_type: 'film' }
  beforeEach(() => {
    api.grille.mockResolvedValue({ items: [CARTE, { ...CARTE, tmdb_id: 43, titre: 'Autre', deja_possede: false, nb_torrents: 0 }], en_cache: true, plex: 'ok' })
    api.fiche.mockResolvedValue({ fiche: { tmdb_id: 42, media_type: 'movie', titre: 'Dune', annee: 2021, resume: 'Sur Arrakis', genres: ['SF'], note: 8, deja_possede: true, possede_type: 'film' } })
    api.torrentsDecouvrir.mockResolvedValue({ torrents: [T()] })
  })

  it('grille lue sans confirmation, badge Plex une seule fois', async () => {
    await rendre(<DecouvrirMedias />)
    expect(api.grille).toHaveBeenCalledWith('movies')
    expect(hote.querySelector('[role=alertdialog]')).toBeNull()
    expect(hote.textContent).toContain('Dune (2021)')
    expect(hote.textContent?.match(/Déjà dans Plex/g)?.length).toBe(1)
  })

  it('Séries relit la grille', async () => {
    await rendre(<DecouvrirMedias />)
    await clic(bouton('Séries'))
    expect(api.grille).toHaveBeenLastCalledWith('tv')
  })

  it('dit quand lycostorrent n\'avait pas de cache', async () => {
    api.grille.mockResolvedValue({ items: [], en_cache: false, plex: 'ok' })
    await rendre(<DecouvrirMedias />)
    expect(hote.textContent).toContain("n'avait pas encore cette grille en réserve")
  })

  it('cartes de texte : aucune image, nom accessible = titre, année, note et nombre de torrents', async () => {
    await rendre(<DecouvrirMedias />)
    expect(hote.querySelector('img')).toBeNull()
    const c = carte('Dune')
    expect(c.getAttribute('aria-label')).toBeNull()
    expect(c.textContent).toContain('(2021)'); expect(c.textContent).toContain('Note 8'); expect(c.textContent).toContain('2 torrents')
    expect(carte('Autre').textContent).toContain('aucun torrent')
  })

  it('la fiche demande une confirmation Internet AVANT le premier appel ; les torrents (cache) se lisent tout de suite', async () => {
    await rendre(<DecouvrirMedias />)
    await clic(carte('Dune'))
    expect(api.torrentsDecouvrir).toHaveBeenCalledWith('movie', 42)
    expect(api.fiche).not.toHaveBeenCalled()
    await clic(bouton('Voir la fiche détaillée'))
    expect(hote.querySelector('[role=alertdialog]')).not.toBeNull()
    expect(api.fiche).not.toHaveBeenCalled()
    await clic(bouton('Annuler'))
    expect(api.fiche).not.toHaveBeenCalled()
    await clic(bouton('Voir la fiche détaillée')); await clic(bouton('Continuer'))
    expect(api.fiche).toHaveBeenCalledWith('movie', 42)
    expect(hote.textContent).toContain('Sur Arrakis')
    expect(bouton('Voir la fiche détaillée')).toBeUndefined()
  })

  it('un titre déjà confirmé ne redemande rien à la réouverture', async () => {
    await rendre(<DecouvrirMedias />)
    await clic(carte('Dune')); await clic(bouton('Voir la fiche détaillée')); await clic(bouton('Continuer'))
    await clic(fermerFiche())
    await clic(carte('Dune'))
    expect(hote.querySelector('[role=alertdialog]')).toBeNull()
    expect(api.fiche).toHaveBeenCalledTimes(2)
    expect(hote.textContent).toContain('Sur Arrakis')
    await clic(fermerFiche())
    await clic(carte('Autre'))                                                    // un autre titre : on redemande
    expect(bouton('Voir la fiche détaillée')).toBeDefined()
    expect(api.fiche).toHaveBeenCalledTimes(2)
  })

  it('envoi d\'un torrent depuis la fiche : confirmation, appel, « Envoyé à »', async () => {
    api.envoyerDecouvrir.mockResolvedValue({ envoye: true, client: 'qbit' })
    await rendre(<DecouvrirMedias />)
    await clic(carte('Dune'))
    await clic(parLabel('Envoyer « Dune.2021.1080p'))
    await clic(bouton('Envoyer au client'))
    expect(api.envoyerDecouvrir).not.toHaveBeenCalled()
    await clic(bouton('Continuer'))
    expect(api.envoyerDecouvrir).toHaveBeenCalledWith({ media_type: 'movie', tmdb_id: 42, guid: 'g1', client_id: '1' })
    expect(hote.textContent).toContain('Envoyé à qbit')
  })

  it('annuler l\'envoi : aucun appel', async () => {
    await rendre(<DecouvrirMedias />)
    await clic(carte('Dune'))
    await clic(parLabel('Envoyer « Dune.2021.1080p'))
    await clic(bouton('Envoyer au client')); await clic(bouton('Annuler'))
    expect(api.envoyerDecouvrir).not.toHaveBeenCalled()
  })

  it('titre sans torrent : le dit', async () => {
    api.torrentsDecouvrir.mockResolvedValue({ torrents: [] })
    await rendre(<DecouvrirMedias />)
    await clic(carte('Autre'))
    expect(hote.textContent).toContain("pas (encore) dans les Nouveautés")
  })
})

// ─── Veille ──────────────────────────────────────────────────────────────────────────────────────

describe('Veille', () => {
  const P = (o: object = {}) => ({ id: 31, titre: 'Dune.2021.2160p.UHD', date: '2026-12-16', info_url: 'http://192.168.0.5/t/9', indexeur: 'Idx', sources: 12,
    taille: 8_000_000_000, envoyee: false, deja_possede: false, possede_type: null, ...o })
  const V = (o: object = {}) => ({ id: 3, titre: 'Dune', annee: 2021, media_type: 'movie', statut: 'active', continue: false,
    derniere_verification: '2026-12-16 10:00', derniere_trouvaille: null, propositions: [P(), P({ id: 32, titre: 'Dune.2021.1080p', envoyee: true })], ...o })
  beforeEach(() => { api.veilles.mockResolvedValue({ veilles: [V()], plex: 'ok' }) })

  it('non réglé : renvoie vers les Paramètres', async () => {
    api.veilles.mockRejectedValue({ response: { status: 409 } })
    await rendre(<VeilleMedias />)
    expect(hote.querySelector('a[href="/settings?section=set-telechargements"]')).not.toBeNull()
  })

  it('liste les veilles et propositions ; « Déjà envoyée » ; lien Ouvrir lycostorrent (en-tête de la page) vers /veille/', async () => {
    await rendre(<TelechargementsPage />, '/medias?onglet=veille')
    expect(hote.textContent).toContain('Dune (2021)')
    expect(hote.textContent).toContain('Dune.2021.2160p.UHD')
    expect(hote.textContent).toContain('Déjà envoyée')
    expect(parLabel('Envoyer « Dune.2021.1080p')).toBeNull()                  // celle déjà envoyée n'a pas de bouton
    const a = Array.from(hote.querySelectorAll('a')).find(x => x.textContent?.includes('Ouvrir lycostorrent'))!
    expect(a.getAttribute('href')).toBe('http://192.168.0.10:5002/veille/')
    expect(a.getAttribute('rel')).toContain('noopener'); expect(a.getAttribute('target')).toBe('_blank')
    expect(hote.querySelector('[role=alertdialog]')).toBeNull()               // lire ne demande rien
  })

  it('vérifier maintenant : confirmation Internet, annuler = aucun appel, puis le résultat', async () => {
    api.verifierVeille.mockResolvedValue({ occupe: false, trouve: true })
    await rendre(<VeilleMedias />)
    await clic(parLabel('Vérifier « Dune » maintenant'))
    expect(api.verifierVeille).not.toHaveBeenCalled()
    await clic(bouton('Annuler'))
    expect(api.verifierVeille).not.toHaveBeenCalled()
    await clic(parLabel('Vérifier « Dune » maintenant')); await clic(bouton('Continuer'))
    expect(api.verifierVeille).toHaveBeenCalledWith(3)
    expect(hote.textContent).toContain('une nouvelle proposition a été trouvée')
    expect(api.veilles).toHaveBeenCalledTimes(2)                                 // la liste est relue après
  })

  it('vérification : occupé, rien de nouveau, délai dépassé', async () => {
    await rendre(<VeilleMedias />)
    api.verifierVeille.mockResolvedValueOnce({ occupe: true, trouve: false })
    await clic(parLabel('Vérifier « Dune »')); await clic(bouton('Continuer'))
    expect(hote.textContent).toContain('déjà en cours')
    api.verifierVeille.mockResolvedValueOnce({ occupe: false, trouve: false })
    await clic(parLabel('Vérifier « Dune »')); await clic(bouton('Continuer'))
    expect(hote.textContent).toContain('rien de nouveau')
    api.verifierVeille.mockRejectedValueOnce({ response: { status: 504 } })
    await clic(parLabel('Vérifier « Dune »')); await clic(bouton('Continuer'))
    expect(hote.textContent).toContain('dans quelques minutes')
  })

  it('pause puis reprise, sans confirmation Internet', async () => {
    api.pauseVeille.mockResolvedValue({ statut: 'paused' }); api.reprendreVeille.mockResolvedValue({ statut: 'active' })
    await rendre(<VeilleMedias />)
    await clic(parLabel('Mettre « Dune » en pause'))
    expect(api.pauseVeille).toHaveBeenCalledWith(3)
    expect(hote.querySelector('[role=alertdialog]')).toBeNull()
    api.veilles.mockResolvedValue({ veilles: [V({ statut: 'paused' })], plex: 'ok' })
    await clic(parLabel('Mettre « Dune » en pause'))                           // la liste n'a pas encore changé : même bouton
    await act(async () => { await Promise.resolve() })
    expect(parLabel('Reprendre « Dune »')).not.toBeNull()
    await clic(parLabel('Reprendre « Dune »'))
    expect(api.reprendreVeille).toHaveBeenCalledWith(3)
  })

  it('envoyer une proposition : client, confirmation, appel (id + client), « Envoyé à »', async () => {
    api.envoyerProposition.mockResolvedValue({ envoye: true, client: 'qbit' })
    await rendre(<VeilleMedias />)
    await clic(parLabel('Envoyer « Dune.2021.2160p'))
    await clic(bouton('Envoyer au client'))
    expect(api.envoyerProposition).not.toHaveBeenCalled()
    await clic(bouton('Continuer'))
    expect(api.envoyerProposition).toHaveBeenCalledWith(31, { client_id: '1' })
    expect(hote.textContent).toContain('Envoyé à qbit')
    expect(api.veilles).toHaveBeenCalledTimes(2)                                 // la liste est relue après un envoi réussi
  })

  it('annuler l\'envoi d\'une proposition : aucun appel', async () => {
    await rendre(<VeilleMedias />)
    await clic(parLabel('Envoyer « Dune.2021.2160p'))
    await clic(bouton('Envoyer au client')); await clic(bouton('Annuler'))
    expect(api.envoyerProposition).not.toHaveBeenCalled()
  })

  it('proposition déjà envoyée (409) : message lisible, la liste est relue et la proposition passe en « Déjà envoyée »', async () => {
    api.envoyerProposition.mockRejectedValue({ response: { status: 409 }, detail: 'Cette proposition a déjà été envoyée.' })
    await rendre(<VeilleMedias />)
    api.veilles.mockResolvedValue({ veilles: [V({ propositions: [P({ envoyee: true })] })], plex: 'ok' })
    await clic(parLabel('Envoyer « Dune.2021.2160p'))
    await clic(bouton('Envoyer au client')); await clic(bouton('Continuer'))
    expect(hote.textContent).toContain('déjà été envoyée')
    expect(api.veilles).toHaveBeenCalledTimes(2)
    expect(hote.textContent).not.toContain('Envoyé à')
  })

  it('aucune veille : renvoie vers lycostorrent pour en créer', async () => {
    api.veilles.mockResolvedValue({ veilles: [], plex: 'ok' })
    await rendre(<TelechargementsPage />, '/medias?onglet=veille')
    expect(hote.textContent).toContain('Aucune veille')
    expect(hote.textContent).toContain('Ouvrir lycostorrent')
  })

  it('adresse de lycostorrent illisible : pas de lien cliquable', async () => {
    api.reglages.mockResolvedValue({ reglages: { url: 'javascript:alert(1)', cle_definie: true } })
    await rendre(<TelechargementsPage />, '/medias?onglet=veille')
    expect(Array.from(hote.querySelectorAll('a')).some(x => x.textContent?.includes('Ouvrir lycostorrent'))).toBe(false)
    expect(hote.textContent).toContain('Adresse de lycostorrent inconnue')
  })

  it("« Ouvrir lycostorrent » dans l'en-tête des autres onglets aussi, vers la racine ; absent sur Transferts et quand rien n'est réglé", async () => {
    api.trackers.mockResolvedValue({ trackers: [] })
    await rendre(<TelechargementsPage />, '/medias')
    const a = Array.from(hote.querySelectorAll('a')).find(x => x.textContent?.includes('Ouvrir lycostorrent'))!
    expect(a.getAttribute('href')).toBe('http://192.168.0.10:5002/')
    expect(a.getAttribute('target')).toBe('_blank')
    act(() => racine.unmount()); racine = createRoot(hote)
    await rendre(<TelechargementsPage />, '/telechargements')
    expect(hote.textContent).not.toContain('Ouvrir lycostorrent')
    act(() => racine.unmount()); racine = createRoot(hote)
    api.reglages.mockResolvedValue({ reglages: null })
    await rendre(<TelechargementsPage />, '/medias')
    expect(hote.textContent).not.toContain('Ouvrir lycostorrent')
    expect(hote.textContent).not.toContain('Adresse de lycostorrent inconnue')
  })
})


// ─── Relectures du 17/12 ─────────────────────────────────────────────────────────────────────────

describe('état « Envoyé » monté au-dessus des onglets', () => {
  const CARTE = { tmdb_id: 42, media_type: 'movie', titre: 'Dune', annee: 2021, note: 8, nb_torrents: 2, deja_possede: false, possede_type: null }
  beforeEach(() => {
    api.grille.mockResolvedValue({ items: [CARTE], en_cache: true, plex: 'ok' })
    api.torrentsDecouvrir.mockResolvedValue({ torrents: [T()] })
    api.envoyerDecouvrir.mockResolvedValue({ envoye: true, client: 'qbit' })
    api.modules.mockResolvedValue({ modules: [] }); api.veilles.mockResolvedValue({ veilles: [], plex: 'ok' })
  })
  const envoyerUn = async () => {
    await clic(carte('Dune'))
    await clic(parLabel('Envoyer « Dune.2021.1080p')); await clic(bouton('Envoyer au client')); await clic(bouton('Continuer'))
  }

  it('envoyer, fermer la fiche, la rouvrir : toujours « Envoyé »', async () => {
    await rendre(<TelechargementsPage />, '/?onglet=decouvrir')
    await envoyerUn()
    expect(hote.textContent).toContain('Envoyé à qbit')
    await clic(fermerFiche())
    await clic(carte('Dune'))
    expect(hote.textContent).toContain('Envoyé à qbit')
    expect(parLabel('Envoyer « Dune.2021.1080p')).toBeNull()
  })

  it('changer d\'onglet puis revenir : toujours « Envoyé »', async () => {
    await rendre(<TelechargementsPage />, '/?onglet=decouvrir')
    await envoyerUn()
    await clic(fermerFiche())
    await clic(bouton('Veille'))
    expect(hote.querySelector('h1')?.textContent).toContain('Veille')
    await clic(bouton('Découvrir'))
    await clic(carte('Dune'))
    expect(hote.textContent).toContain('Envoyé à qbit')
  })

  it('chaque onglet a une icône dans son titre', async () => {
    await rendre(<TelechargementsPage />, '/?onglet=veille')
    expect(hote.querySelector('h1 svg')).not.toBeNull()
  })
})

describe('envoi : incertain seulement sur coupure, délai, 504 ou 524', () => {
  it('envoiIncertain', () => {
    expect(envoiIncertain({ response: { status: 504 } })).toBe(true)
    expect(envoiIncertain({ response: { status: 524 } })).toBe(true)
    expect(envoiIncertain({ code: 'ECONNABORTED' })).toBe(true)
    expect(envoiIncertain({ message: 'Network Error' })).toBe(true)
    expect(envoiIncertain({ request: {}, message: 'x' })).toBe(true)
    expect(envoiIncertain({ response: { status: 502 } })).toBe(false)
    expect(envoiIncertain({ response: { status: 404 } })).toBe(false)
    expect(envoiIncertain(new Error('levée avant l\'envoi'))).toBe(false)
  })

  const ouvrirEnvoi = async () => {
    api.modules.mockResolvedValue({ modules: [{ id: 'movies', label: 'Films', media_type: 'movie' }] })
    api.nouveautes.mockResolvedValue({ groupes: [G()], trackers_en_erreur: [], plex: 'ok' })
    await rendre(<Nouveautes />)
    await clic(hote.querySelector('li button[aria-expanded]'))
    await clic(parLabel('Envoyer « Dune.2021.1080p')); await clic(bouton('Envoyer au client')); await clic(bouton('Continuer'))
  }
  it('erreur levée avant l\'envoi : son message, bouton « Réessayer l\'envoi »', async () => {
    api.envoyerNouveaute.mockRejectedValue(new Error('boum'))
    await ouvrirEnvoi()
    expect(hote.textContent).toContain('Envoi impossible')
    expect(hote.textContent).not.toContain('peut-être abouti')
    expect(bouton('Réessayer l\'envoi')).toBeDefined()
  })
  it('coupure : « peut-être abouti » et bouton « Renvoyer malgré tout »', async () => {
    api.envoyerNouveaute.mockRejectedValue({ code: 'ECONNABORTED' })
    await ouvrirEnvoi()
    expect(hote.textContent).toContain('peut-être abouti')
    expect(bouton('Renvoyer malgré tout')).toBeDefined()
    expect(bouton('Réessayer l\'envoi')).toBeUndefined()
  })
})

describe('useChargement', () => {
  function Banc({ cle, charger }: { cle: string; charger: () => Promise<string> }) {
    const r = useChargement(charger, [cle])
    return <p data-testid="etat">{r.nonRegle ? 'NON-REGLE' : r.erreur ? `ERR:${r.erreur}` : r.donnees ?? (r.enCours ? '...' : 'vide')}</p>
  }
  const etat = () => hote.querySelector('[data-testid=etat]')?.textContent
  const maj = (cle: string, charger: () => Promise<string>) => rendre(<Banc cle={cle} charger={charger} />)

  it('« non réglé » ne survit pas à un changement de clé, et l\'ancienne donnée n\'est jamais montrée', async () => {
    await maj('a', () => Promise.reject({ response: { status: 409 } }))
    expect(etat()).toBe('NON-REGLE')
    await maj('b', () => Promise.resolve('B'))
    expect(etat()).toBe('B')
    let fin: (v: string) => void = () => {}
    await maj('c', () => new Promise<string>(r => { fin = r }))
    expect(etat()).toBe('...')                                                    // ni « B » ni « non réglé » pendant la lecture de « c »
    await act(async () => fin('C'))
    expect(etat()).toBe('C')
  })
})

describe('lienVeille', () => {
  it('construit /veille/ seulement pour une adresse nue', () => {
    expect(lienVeille('http://192.168.0.10:5002')).toBe('http://192.168.0.10:5002/veille/')
    expect(lienVeille('https://lyco.example/')).toBe('https://lyco.example/veille/')
    for (const mauvais of ['http://u:p@192.168.0.10:5002', 'http://h:5002/?a=1', 'http://h:5002/#x', 'javascript:alert(1)', 'ftp://h/', '', undefined, 'pas une url'])
      expect(lienVeille(mauvais as string | undefined)).toBeNull()
  })
})
