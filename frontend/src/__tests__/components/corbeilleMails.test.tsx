/**
 * Tests — corbeille et suppression définitive (plan mails-ecrire-boite, étape 4) : « Supprimer » appelle la mise à la
 * corbeille et rappelle la page ; dans la corbeille, « Restaurer » et « Supprimer définitivement » (confirmation simple
 * pour un mail, texte SUPPRIMER dès deux, abandon si le texte ne correspond pas) ; « Vider la corbeille » exige le texte,
 * envoie tout ou « plus de N jours », montre la trace ; une erreur du serveur est dite. API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({
  supprimerMails: vi.fn(), restaurerMails: vi.fn(), supprimerDefinitivement: vi.fn(), viderCorbeille: vi.fn(), tracesCorbeille: vi.fn(),
}))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
const confirmation = vi.hoisted(() => ({ confirmerTexte: vi.fn(), saisirTexte: vi.fn() }))
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (e: unknown, d = 'Erreur') => (e as Error)?.message ?? d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => confirmation)
vi.mock('../../components/common/Fenetre', () => ({
  default: ({ titre, children }: { titre: string; children: unknown }) => <div role="dialog" aria-label={titre}>{children as never}</div>,
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { BoutonSupprimer, BoutonsCorbeille, ViderCorbeille, confirmationValide, estDansLaCorbeille } from '../../components/mails/CorbeilleMails'
import type { MailDossier } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const CORBEILLE: MailDossier = {
  id: 'id-trash', compte_id: 'b1', nom: 'Trash', chemin: 'Trash', libelle: 'Trash', parent_nom: null, delimiteur: '/', usage: 'trash',
  selectionnable: true, suivi: true, toujours_suivi: false, rang: 3, nb: 2, non_lus: 0, vu_le: null,
}
const MAILS = [{ id: 'm1', objet: 'Facture EDF' }, { id: 'm2', objet: 'Devis' }]

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
const bouton = (texte: string) => [...hote.querySelectorAll('button')].find(b => b.textContent?.trim().startsWith(texte)) as HTMLButtonElement
const cliquer = async (b: HTMLButtonElement) => { await act(async () => { b.click() }); await attendre() }
const saisir = async (champ: HTMLInputElement, valeur: string) => {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
  await act(async () => { setter.call(champ, valeur); champ.dispatchEvent(new Event('input', { bubbles: true })) })
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(api).forEach(f => f.mockReset())
  Object.values(toast).forEach(f => f.mockReset())
  Object.values(confirmation).forEach(f => f.mockReset())
  api.tracesCorbeille.mockResolvedValue({ traces: [], jours: 30 })
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('règles', () => {
  it('reconnaît la corbeille par son usage et valide le texte sans casse ni espaces', () => {
    expect(estDansLaCorbeille(CORBEILLE)).toBe(true)
    expect(estDansLaCorbeille({ usage: 'inbox' })).toBe(false)
    expect(estDansLaCorbeille(null)).toBe(false)
    expect(confirmationValide(' supprimer ')).toBe(true)
    expect(confirmationValide('oui')).toBe(false)
    expect(confirmationValide(null)).toBe(false)
  })
})

describe('BoutonSupprimer', () => {
  it('met la sélection à la corbeille, le dit, et rappelle la page', async () => {
    api.supprimerMails.mockResolvedValue({ supprimes: 2, actions: [], dossier: CORBEILLE })
    const onFait = vi.fn()
    await act(async () => { racine.render(<BoutonSupprimer mails={MAILS} variante="lien" onFait={onFait} />) })
    await cliquer(bouton('Supprimer'))
    expect(api.supprimerMails).toHaveBeenCalledWith(['m1', 'm2'])
    expect(toast.success.mock.calls[0][0]).toContain('2 mails mis à la corbeille du serveur')
    expect(onFait).toHaveBeenCalledTimes(1)
  })

  it('dit l’erreur du serveur (pas de corbeille connue) sans rappeler la page', async () => {
    api.supprimerMails.mockRejectedValue(new Error('Aucune corbeille connue sur cette boîte'))
    const onFait = vi.fn()
    await act(async () => { racine.render(<BoutonSupprimer mails={[MAILS[0]]} variante="bouton" onFait={onFait} />) })
    await cliquer(bouton('Supprimer'))
    expect(toast.error).toHaveBeenCalledWith('Aucune corbeille connue sur cette boîte')
    expect(onFait).not.toHaveBeenCalled()
  })
})

describe('BoutonsCorbeille', () => {
  it('« Restaurer » sort les mails de la corbeille', async () => {
    api.restaurerMails.mockResolvedValue({ restaures: 2 })
    const onFait = vi.fn()
    await act(async () => { racine.render(<BoutonsCorbeille mails={MAILS} variante="lien" onFait={onFait} />) })
    await cliquer(bouton('Restaurer'))
    expect(api.restaurerMails).toHaveBeenCalledWith(['m1', 'm2'])
    expect(toast.success.mock.calls[0][0]).toContain('2 mails restaurés')
    expect(onFait).toHaveBeenCalledTimes(1)
  })

  it('un seul mail : confirmation simple, puis suppression définitive sans texte', async () => {
    confirmation.confirmerTexte.mockResolvedValue(true)
    api.supprimerDefinitivement.mockResolvedValue({ supprimes: 1, traces: [] })
    const onFait = vi.fn()
    await act(async () => { racine.render(<BoutonsCorbeille mails={[MAILS[0]]} variante="bouton" onFait={onFait} />) })
    await cliquer(bouton('Supprimer définitivement'))
    expect(confirmation.confirmerTexte.mock.calls[0][0]).toContain('« Facture EDF »')
    expect(api.supprimerDefinitivement).toHaveBeenCalledWith(['m1'], undefined)
    expect(onFait).toHaveBeenCalledTimes(1)
    // Refusé dans la fenêtre : rien ne part.
    confirmation.confirmerTexte.mockResolvedValue(false)
    await cliquer(bouton('Supprimer définitivement'))
    expect(api.supprimerDefinitivement).toHaveBeenCalledTimes(1)
  })

  it('dès deux mails : le texte SUPPRIMER est exigé ; un autre texte abandonne', async () => {
    confirmation.saisirTexte.mockResolvedValue('oui')
    api.supprimerDefinitivement.mockResolvedValue({ supprimes: 2, traces: [] })
    const onFait = vi.fn()
    await act(async () => { racine.render(<BoutonsCorbeille mails={MAILS} variante="lien" onFait={onFait} />) })
    await cliquer(bouton('Supprimer définitivement'))
    expect(confirmation.saisirTexte.mock.calls[0][0]).toContain('Tapez SUPPRIMER')
    expect(api.supprimerDefinitivement).not.toHaveBeenCalled()
    expect(toast.info).toHaveBeenCalledWith('Suppression annulée : le texte ne correspond pas.')
    confirmation.saisirTexte.mockResolvedValue(' supprimer')
    await cliquer(bouton('Supprimer définitivement'))
    expect(api.supprimerDefinitivement).toHaveBeenCalledWith(['m1', 'm2'], 'SUPPRIMER')
    expect(onFait).toHaveBeenCalledTimes(1)
    // Le serveur refuse (pièce jointe non rangée) : dit tel quel.
    api.supprimerDefinitivement.mockRejectedValue(new Error('Rien n’est supprimé : « Devis » : pièce jointe « devis.pdf » non rangée'))
    await cliquer(bouton('Supprimer définitivement'))
    expect(toast.error.mock.calls[0][0]).toContain('devis.pdf')
  })
})

describe('ViderCorbeille', () => {
  it('exige le texte, envoie « tout » ou « plus de N jours », montre la trace et rappelle la page', async () => {
    api.tracesCorbeille.mockResolvedValue({ traces: [
      { id: 't1', objet: 'Pub', expediteur: 'pub@exemple.test', categorie: null, dossier: 'Trash', message_id: '<p@x>', date: null, faite_le: '2026-12-20T10:00:00Z', par: 'Camille', raison: null },
    ], jours: 30 })
    api.viderCorbeille.mockResolvedValue({ supprimes: 3, gardes: 1, motifs: '« Devis » : pièce jointe « devis.pdf » non rangée', traces: 2 })
    const onFait = vi.fn()
    await act(async () => { racine.render(<ViderCorbeille dossier={CORBEILLE} onFait={onFait} />) })
    await cliquer(bouton('Vider la corbeille…'))
    expect(hote.querySelector('[role="dialog"]')?.getAttribute('aria-label')).toBe('Vider « Trash »')
    expect(api.tracesCorbeille).toHaveBeenCalledWith('b1')
    expect(hote.textContent).toContain('1 suppression définitive ces 30 derniers jours')
    expect(hote.textContent).toContain('« Pub » de pub@exemple.test')
    const valider = bouton('Vider la corbeille') // le bouton rouge de la fenêtre (le premier est celui qui l'ouvre)
    const rouge = [...hote.querySelectorAll('button')].filter(b => b.textContent?.trim().startsWith('Vider la corbeille'))[1]
    expect(valider).toBeTruthy()
    expect(rouge.disabled).toBe(true)
    await saisir(hote.querySelector('input[aria-label="Texte de confirmation"]') as HTMLInputElement, 'supprimer')
    expect(rouge.disabled).toBe(false)
    // « Plus de N jours » : le nombre tapé part avec la confirmation.
    const jours = hote.querySelector('input[aria-label="Nombre de jours"]') as HTMLInputElement
    await saisir(jours, '45')
    await act(async () => { (hote.querySelectorAll('input[name="vider-mode"]')[1] as HTMLInputElement).click() })
    await cliquer(bouton('Vider (plus de 45 jours)'))
    expect(api.viderCorbeille).toHaveBeenCalledWith('id-trash', { confirmation: 'SUPPRIMER', jours: 45 })
    expect(toast.success.mock.calls[0][0]).toContain('3 mails supprimés définitivement')
    expect(toast.success.mock.calls[0][0]).toContain('1 gardé (« Devis »')
    expect(onFait).toHaveBeenCalledTimes(1)
    expect(hote.querySelector('[role="dialog"]')).toBeNull()
  })

  it('« tout » part sans jours ; l’erreur du serveur est dite et la fenêtre reste ouverte', async () => {
    api.viderCorbeille.mockRejectedValue(new Error('La corbeille a changé sur le serveur'))
    const onFait = vi.fn()
    await act(async () => { racine.render(<ViderCorbeille dossier={CORBEILLE} onFait={onFait} />) })
    await cliquer(bouton('Vider la corbeille…'))
    await saisir(hote.querySelector('input[aria-label="Texte de confirmation"]') as HTMLInputElement, 'SUPPRIMER')
    const rouge = [...hote.querySelectorAll('button')].filter(b => b.textContent?.trim().startsWith('Vider la corbeille'))[1]
    await cliquer(rouge)
    expect(api.viderCorbeille).toHaveBeenCalledWith('id-trash', { confirmation: 'SUPPRIMER' })
    expect(toast.error).toHaveBeenCalledWith('La corbeille a changé sur le serveur')
    expect(onFait).not.toHaveBeenCalled()
    expect(hote.querySelector('[role="dialog"]')).not.toBeNull()
  })
})
