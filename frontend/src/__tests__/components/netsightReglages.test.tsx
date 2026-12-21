/** Tests — Paramètres › NetSight (MATO) : la clé n'est envoyée que saisie, jamais réaffichée ; le relevé s'affiche. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const { api, toasts } = vi.hoisted(() => ({
  api: { reglages: vi.fn(), regler: vi.fn(), tester: vi.fn(), oublier: vi.fn(), relever: vi.fn(), importer: vi.fn(), releves: vi.fn() },
  toasts: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))
vi.mock('../../api/netsight', () => ({ netsightApi: api }))
vi.mock('../../api', () => ({ extractApiError: (_e: unknown, d = 'erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toasts }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import NetsightReglages from '../../components/settings/NetsightReglages'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
let hote: HTMLDivElement
let racine: Root
const R = { url: 'http://192.168.42.83:8095', site_id: 3, cle_definie: true, dernier_essai: null, dernier_etat: null }
const RELEVE = {
  id: 'r1', source: 'netsight', releve_le: '2026-12-21T10:00:00+00:00', recu_le: '2026-12-21T10:05:00+00:00',
  hostname: 'NAS-FICTIF', site_nom: 'MATO', actif: true, raison: null, nb_comptes: 18, nb_groupes: 9, nb_partages: 12,
  nb_alertes: 2, empreinte: 'abcdef123456',
}
beforeEach(() => {
  vi.resetAllMocks()
  api.reglages.mockResolvedValue({ reglages: R, dernier_releve: null }); api.regler.mockResolvedValue({ reglages: R, dernier_releve: null })
  api.tester.mockResolvedValue({ ok: true, message: 'Connexion réussie : MATO, 18 comptes, 9 groupes, 12 partages.', reglages: { ...R, dernier_etat: 'ok' }, dernier_releve: null })
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = () => act(async () => { racine.render(<NetsightReglages />) })
const bouton = (t: string) => Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes(t)) as HTMLButtonElement
const champs = () => Array.from(hote.querySelectorAll<HTMLInputElement>('input:not([type=file])'))
const ecrire = (el: HTMLInputElement, v: string) => act(async () => {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!.set!.call(el, v)
  el.dispatchEvent(new Event('input', { bubbles: true }))
})

describe('réglages NetSight', () => {
  it('rien de prérempli quand rien n\'est réglé ; le dépôt d\'un JSON reste possible', async () => {
    api.reglages.mockResolvedValue({ reglages: null, dernier_releve: null })
    await rendre()
    expect(champs()[0].value).toBe('')
    expect(champs()[0].placeholder).toBe('http://192.168.…:8095')
    expect(bouton('Enregistrer').disabled).toBe(true)
    expect(bouton('Relever maintenant')).toBeUndefined()
    expect(bouton('Déposer un relevé JSON')).toBeDefined()
  })

  it('n\'envoie la clé que si elle est saisie, avec le numéro du site, puis teste', async () => {
    await rendre()
    expect(champs()[1].value).toBe('3')                                // le site, lui, est réaffiché
    expect(champs()[2].value).toBe('')                                 // la clé, jamais
    expect(hote.textContent).toContain('Enregistré (chiffré en base)')
    await act(async () => { bouton('Enregistrer').click() })
    expect(api.regler).toHaveBeenLastCalledWith({ url: 'http://192.168.42.83:8095', site_id: 3 })
    await ecrire(champs()[2], ' nouvelle-cle ')
    await ecrire(champs()[1], '5')
    await act(async () => { bouton('Enregistrer').click() })
    expect(api.regler).toHaveBeenLastCalledWith({ url: 'http://192.168.42.83:8095', site_id: 5, cle: 'nouvelle-cle' })
    expect(champs()[2].value).toBe('')
    expect(api.tester).toHaveBeenCalled()
    expect(hote.textContent).toContain('18 comptes, 9 groupes, 12 partages')
  })

  it('adresse changée ou site vide : rien ne part', async () => {
    await rendre()
    await ecrire(champs()[0], 'http://192.168.42.99:8095')
    expect(hote.textContent).toContain('ressaisis')
    expect(bouton('Enregistrer').disabled).toBe(true)
    await ecrire(champs()[2], 'k')
    expect(bouton('Enregistrer').disabled).toBe(false)
    await ecrire(champs()[1], 'abc')
    expect(bouton('Enregistrer').disabled).toBe(true)
  })

  it('essai refusé : message lisible, sans la clé', async () => {
    api.tester.mockResolvedValue({ ok: false, message: 'NetSight refuse la clé (absente, invalide, ou liée à un autre site)', reglages: { ...R, dernier_etat: 'refuse' }, dernier_releve: null })
    await rendre()
    await act(async () => { bouton('Tester').click() })
    expect(hote.textContent).toContain('refuse la clé')
  })

  it('relever maintenant : le relevé s\'affiche avec ses comptes, groupes, partages et alertes', async () => {
    api.relever.mockResolvedValue({ nouveau: true, releve: RELEVE })
    api.reglages.mockResolvedValueOnce({ reglages: R, dernier_releve: null }).mockResolvedValue({ reglages: { ...R, dernier_etat: 'ok' }, dernier_releve: RELEVE })
    await rendre()
    expect(hote.textContent).not.toContain('Dernier relevé')
    await act(async () => { bouton('Relever maintenant').click() })
    expect(api.relever).toHaveBeenCalled()
    expect(hote.textContent).toContain('Dernier relevé · MATO (NAS-FICTIF) · lu dans NetSight')
    expect(hote.textContent).toContain('18 comptes · 9 groupes · 12 partages')
    expect(hote.textContent).toContain('2 alertes au diagnostic')
    expect(toasts.success).toHaveBeenLastCalledWith('Relevé enregistré')
  })

  it('module inactif sur le proxy : la raison est dite', async () => {
    api.reglages.mockResolvedValue({ reglages: R, dernier_releve: { ...RELEVE, source: 'import', actif: false, raison: 'Module « comptes et droits » non activé', nb_comptes: null, nb_groupes: null, nb_partages: 0, nb_alertes: null } })
    await rendre()
    expect(hote.textContent).toContain('fichier déposé')
    expect(hote.textContent).toContain('non activé')
  })
})
