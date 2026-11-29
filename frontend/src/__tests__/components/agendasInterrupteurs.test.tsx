/**
 * Tests — Paramètres › Agendas et contacts : l'interrupteur « affiché dans Agenda » de chaque agenda d'un
 * compte DAV (29/11/2026). Rendu réel, API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const dav = vi.hoisted(() => ({ lister: vi.fn(), tester: vi.fn(), creer: vi.fn(), modifier: vi.fn(), supprimer: vi.fn() }))
const agenda = vi.hoisted(() => ({ sources: vi.fn(), ajouterCaldav: vi.fn(), modifier: vi.fn(), synchroniserSource: vi.fn() }))
const confirmations = vi.hoisted(() => ({ reponses: [] as boolean[], messages: [] as string[] }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ davApi: dav, agendaApi: agenda, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({
  confirmerTexte: vi.fn((m: string) => {
    confirmations.messages.push(m)
    return Promise.resolve(confirmations.reponses.length ? confirmations.reponses.shift() as boolean : true)
  }),
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import AgendasContactsDav, { estAgendaEvenements, sourceDeCollection } from '../../components/settings/AgendasContactsDav'
import type { AgendaSource, DavCollection } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const PERSO: DavCollection = { type: 'agenda', nom: 'Perso', url: 'https://nas.test/caldav/perso/', composants: ['VEVENT', 'VTODO'] }
const FAMILLE: DavCollection = { type: 'agenda', nom: 'Famille', url: 'https://nas.test/caldav/famille/', composants: ['VEVENT'] }
const TACHES: DavCollection = { type: 'agenda', nom: 'Tâches', url: 'https://nas.test/caldav/taches/', composants: ['VTODO'] }
const CARNET: DavCollection = { type: 'carnet', nom: 'Contacts', url: 'https://nas.test/carddav/c/', composants: [] }

const source = (champs: Partial<AgendaSource> = {}): AgendaSource => ({
  id: 's1', type: 'caldav', libelle: 'Famille', couleur: '#2563eb', actif: true, ecriture: false,
  dav_compte_id: 'c1', url: FAMILLE.url, intervalle_minutes: 15, erreur: null, derniere_synchro: null,
  jalons_dossiers: [], ...champs,
} as AgendaSource)

describe('logique', () => {
  it('seuls les agendas d\'événements ont un interrupteur', () => {
    expect(estAgendaEvenements(PERSO)).toBe(true)
    expect(estAgendaEvenements(TACHES)).toBe(false)
    expect(estAgendaEvenements(CARNET)).toBe(false)
    expect(estAgendaEvenements({ ...PERSO, composants: [] })).toBe(true)     // non précisé = événements
  })
  it('retrouve l\'agenda affiché par compte + adresse', () => {
    const s = source()
    expect(sourceDeCollection([s], 'c1', FAMILLE.url)).toBe(s)
    expect(sourceDeCollection([s], 'c2', FAMILLE.url)).toBeUndefined()
    expect(sourceDeCollection([s], 'c1', PERSO.url)).toBeUndefined()
  })
})

let conteneur: HTMLDivElement
let racine: Root

beforeEach(() => {
  conteneur = document.createElement('div')
  document.body.appendChild(conteneur)
  racine = createRoot(conteneur)
  for (const f of [...Object.values(dav), ...Object.values(agenda), toast.success, toast.error]) f.mockReset()
  confirmations.reponses = []
  confirmations.messages = []
  dav.lister.mockResolvedValue([{ id: 'c1', libelle: 'Synology', url_caldav: 'https://nas.test/caldav/', url_carddav: null,
    identifiant: 'thomas', secret_defini: true, tls_verifier: true, collections: [PERSO, FAMILLE, TACHES, CARNET],
    verifie_le: null, erreur: null }])
  agenda.sources.mockResolvedValue({ sources: [source()], disponibles: [], dossiers: [] })
  agenda.ajouterCaldav.mockResolvedValue(source({ id: 's2', libelle: 'Perso', url: PERSO.url }))
  agenda.modifier.mockResolvedValue(source())
  agenda.synchroniserSource.mockResolvedValue({ ok: true, erreur: null, source: source() })
})

afterEach(() => {
  act(() => racine.unmount())
  conteneur.remove()
})

const interrupteurs = () => [...conteneur.querySelectorAll<HTMLButtonElement>('button[role="switch"]')]
const interrupteur = (nom: string) => interrupteurs().find(b => b.getAttribute('aria-label')?.includes(`« ${nom} »`))!

async function rendre(apres = vi.fn()) {
  await act(async () => { racine.render(<AgendasContactsDav apresChangement={apres} />) })
  return apres
}

describe('interrupteurs « affiché dans Agenda »', () => {
  it('un interrupteur par agenda d\'événements, allumé seulement pour ceux affichés', async () => {
    await rendre()
    expect(interrupteurs()).toHaveLength(2)                      // Perso, Famille — pas Tâches ni le carnet
    expect(interrupteur('Famille').getAttribute('aria-checked')).toBe('true')
    expect(interrupteur('Perso').getAttribute('aria-checked')).toBe('false')
  })

  it('allumer un agenda jamais affiché l\'ajoute à la vue Agenda', async () => {
    const apres = await rendre()
    await act(async () => { interrupteur('Perso').click() })
    expect(agenda.ajouterCaldav).toHaveBeenCalledWith('c1', PERSO.url, 'Perso')
    expect(agenda.modifier).not.toHaveBeenCalled()
    expect(apres).toHaveBeenCalled()
    expect(toast.success.mock.calls[0][0]).toContain('affiché')
  })

  it('éteindre masque sans retirer ; rallumer relit l\'agenda', async () => {
    await rendre()
    await act(async () => { interrupteur('Famille').click() })
    expect(agenda.modifier).toHaveBeenCalledWith('s1', { actif: false })
    expect(agenda.synchroniserSource).not.toHaveBeenCalled()

    agenda.sources.mockResolvedValue({ sources: [source({ actif: false })], disponibles: [], dossiers: [] })
    await act(async () => { racine.render(<AgendasContactsDav version={1} />) })
    expect(interrupteur('Famille').getAttribute('aria-checked')).toBe('false')
    await act(async () => { interrupteur('Famille').click() })
    expect(agenda.modifier).toHaveBeenLastCalledWith('s1', { actif: true })
    expect(agenda.synchroniserSource).toHaveBeenCalledWith('s1')
  })

  it('masquer l\'agenda Matothèque demande confirmation', async () => {
    agenda.sources.mockResolvedValue({ sources: [source({ ecriture: true })], disponibles: [], dossiers: [] })
    confirmations.reponses = [false]
    await rendre()
    await act(async () => { interrupteur('Famille').click() })
    expect(confirmations.messages[0]).toContain('agenda Matothèque')
    expect(agenda.modifier).not.toHaveBeenCalled()
  })
})
