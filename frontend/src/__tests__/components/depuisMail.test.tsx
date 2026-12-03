/**
 * Tests — RDV et tâche DEPUIS un mail (plan mails/agenda, D5c / D6c) : la fenêtre pré-remplie par l'IA
 * locale, rien de créé sans clic, le lien vers le mail envoyé à la création. API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({
  mail: { proposerRdv: vi.fn(), proposerTache: vi.fn() },
  agenda: { creer: vi.fn() },
  taches: { creer: vi.fn() },
}))
vi.mock('../../api', () => ({
  mailApi: api.mail, agendaApi: api.agenda, tachesApi: api.taches,
  extractApiError: (e: unknown) => String((e as Error)?.message ?? e),
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import DepuisMail from '../../components/mails/DepuisMail'
import { valeursDepuisMail } from '../../utils/agenda'
import type { MailResume } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const MAIL = { id: 'm1', objet: 'Réunion de rentrée', expediteur: 'direction@lutins.test', expediteur_nom: 'Crèche Les Lutins' } as MailResume
const SOURCE = 'Depuis le mail « Réunion de rentrée » de Crèche Les Lutins <direction@lutins.test>, reçu le 02/12/2026.'
let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const champ = (libelle: string) =>
  [...hote.querySelectorAll('label')].find(l => l.textContent?.startsWith(libelle))?.querySelector('input, textarea, select') as
    HTMLInputElement
const bouton = (texte: string) => [...hote.querySelectorAll('button')].find(b => b.textContent?.includes(texte)) as HTMLButtonElement

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(api).forEach(g => Object.values(g).forEach(f => f.mockReset()))
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = async (quoi: 'rdv' | 'tache', onCree = vi.fn(), onFermer = vi.fn()) => {
  await act(async () => {
    racine.render(<MemoryRouter><DepuisMail quoi={quoi} mail={MAIL} onFermer={onFermer} onCree={onCree} /></MemoryRouter>)
  })
  return { onCree, onFermer }
}

describe('valeursDepuisMail (pur)', () => {
  const base = { titre: 'T', journee: false, jour: null, jour_fin: null, heure: null, heure_fin: null, lieu: null, note: 'N' }

  it('date et heures de l’IA reprises telles quelles', () => {
    const v = valeursDepuisMail({ ...base, jour: '2026-12-08', jour_fin: '2026-12-08', heure: '18:30', heure_fin: '19:30', lieu: 'Salle' }, '2026-12-03')
    expect(v).toEqual({ titre: 'T', journee: false, jour: '2026-12-08', jourFin: '2026-12-08', heure: '18:30', heureFin: '19:30',
      lieu: 'Salle', description: 'N' })
  })

  it('sans date : aujourd’hui, 9 h – 10 h, jamais « journée entière »', () => {
    const v = valeursDepuisMail({ ...base, journee: true }, '2026-12-03')
    expect([v.jour, v.jourFin, v.heure, v.heureFin, v.journee]).toEqual(['2026-12-03', '2026-12-03', '09:00', '10:00', false])
  })

  it('journée entière gardée quand l’IA a une date sans heure ; une fin avant le début est ramenée', () => {
    const v = valeursDepuisMail({ ...base, journee: true, jour: '2026-12-12', jour_fin: '2026-12-10' }, '2026-12-03')
    expect([v.journee, v.jour, v.jourFin]).toEqual([true, '2026-12-12', '2026-12-12'])
  })
})

describe('fenêtre « Rendez-vous depuis ce mail »', () => {
  it('l’IA lit, la fenêtre se pré-remplit, rien n’est créé avant le clic, le lien part avec', async () => {
    let repondre: (v: unknown) => void = () => {}
    api.mail.proposerRdv.mockReturnValue(new Promise(r => { repondre = r }))
    api.agenda.creer.mockResolvedValue({ id: 'e1' })
    const { onCree, onFermer } = await rendre('rdv')
    expect(hote.textContent).toContain('L’IA locale lit le mail')
    expect(api.mail.proposerRdv).toHaveBeenCalledWith('m1')

    await act(async () => {
      repondre({ ia: true, motif: null, modele: 'llama3.1', mail: { id: 'm1' }, proposition: {
        titre: 'Réunion des parents', journee: false, jour: '2026-12-08', jour_fin: '2026-12-08', heure: '18:30',
        heure_fin: '19:30', lieu: 'Salle des fêtes', note: SOURCE, trouve: true } })
    })
    await attendre()
    expect(champ('Titre').value).toBe('Réunion des parents')
    expect(champ('Le').value).toBe('2026-12-08')
    expect(champ('De').value).toBe('18:30')
    expect(champ('Lieu').value).toBe('Salle des fêtes')
    expect(champ('Note').value).toBe(SOURCE)
    expect(hote.textContent).toContain('Proposé par l’IA locale')
    expect(api.agenda.creer).not.toHaveBeenCalled()

    await act(async () => { bouton('Enregistrer').click() })
    await attendre()
    expect(api.agenda.creer).toHaveBeenCalledTimes(1)
    const corps = api.agenda.creer.mock.calls[0][0]
    expect(corps).toMatchObject({ titre: 'Réunion des parents', journee: false, lieu: 'Salle des fêtes', description: SOURCE,
      mail_id: 'm1' })
    expect(new Date(corps.debut).getHours()).toBe(18)
    expect(onCree).toHaveBeenCalled()
    expect(onFermer).toHaveBeenCalled()
  })

  it('IA muette : la fenêtre s’ouvre quand même et dit pourquoi', async () => {
    api.mail.proposerRdv.mockResolvedValue({ ia: false, motif: 'L’IA locale n’a pas répondu : complétez à la main.', modele: null,
      mail: { id: 'm1' }, proposition: { titre: 'Réunion de rentrée', journee: false, jour: null, jour_fin: null, heure: null,
        heure_fin: null, lieu: null, note: SOURCE, trouve: false } })
    await rendre('rdv')
    await attendre()
    expect(hote.textContent).toContain('complétez à la main')
    expect(champ('Titre').value).toBe('Réunion de rentrée')
    expect(champ('De').value).toBe('09:00')
  })

  it('mail illisible sur la boîte : l’erreur, pas de formulaire', async () => {
    api.mail.proposerRdv.mockRejectedValue(new Error('Ce mail n’est plus sur le serveur'))
    await rendre('rdv')
    await attendre()
    expect(hote.textContent).toContain('plus sur le serveur')
    expect(bouton('Enregistrer')).toBeUndefined()
  })
})

describe('fenêtre « Tâche depuis ce mail »', () => {
  it('titre, échéance et priorité proposés, envoyés avec le lien', async () => {
    api.mail.proposerTache.mockResolvedValue({ ia: true, motif: null, modele: 'llama3.1', mail: { id: 'm1' },
      proposition: { titre: 'Répondre à la crèche', echeance: '2026-12-05', priorite: 1, note: SOURCE, trouve: true } })
    api.taches.creer.mockResolvedValue({ id: 't1' })
    await rendre('tache')
    await attendre()
    expect(champ('Titre').value).toBe('Répondre à la crèche')
    expect(champ('Échéance').value).toBe('2026-12-05')
    expect((champ('Priorité') as unknown as HTMLSelectElement).value).toBe('1')
    await act(async () => { bouton('Enregistrer').click() })
    await attendre()
    expect(api.taches.creer).toHaveBeenCalledWith({ titre: 'Répondre à la crèche', echeance: '2026-12-05', priorite: 1,
      description: SOURCE, mail_id: 'm1' })
  })
})
