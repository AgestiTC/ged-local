/**
 * Tests — fenêtre « Répondre » (plan mails, étapes 16 et 18). Rendu réel, API simulée, données fictives.
 * L'IA rédige sur demande ; rien ne part sans « Créer le brouillon » ou « Envoyer maintenant » ;
 * sans serveur d'envoi, seul le brouillon est proposé.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({
  preparerReponse: vi.fn(), redigerReponse: vi.fn(), brouillonReponse: vi.fn(), envoyerReponse: vi.fn(),
}))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
const confirmer = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: confirmer }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import FenetreRepondre from '../../components/mails/FenetreRepondre'
import type { MailResume } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const MAIL = { id: 'm1', objet: 'Devis cuisine', expediteur: 'dominique@exemple.test' } as MailResume
const PRET = {
  a: 'dominique@exemple.test', objet: 'Re: Devis cuisine', personne: 'Camille', signature: 'Camille Durand',
  signature_de_la_boite: true, envoi_possible: true, boite: { libelle: 'Perso', adresse: 'camille@exemple.test' },
}

let hote: HTMLDivElement
let racine: Root
const bouton = (texte: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '').trim() === texte)
const champ = (label: string) => hote.querySelector(`[aria-label="${label}"]`) as HTMLInputElement | HTMLTextAreaElement

function saisir(el: HTMLInputElement | HTMLTextAreaElement, valeur: string) {
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value')!.set!.call(el, valeur)
  el.dispatchEvent(new Event('input', { bubbles: true }))
}

async function rendre(pret = PRET) {
  api.preparerReponse.mockResolvedValue(pret)
  const onFermer = vi.fn()
  const onEnvoye = vi.fn()
  await act(async () => { racine.render(<FenetreRepondre mail={MAIL} onFermer={onFermer} onEnvoye={onEnvoye} />) })
  return { onFermer, onEnvoye }
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(api).forEach(f => f.mockReset())
  toast.success.mockReset(); toast.error.mockReset(); confirmer.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('FenetreRepondre', () => {
  it('pré-remplit, rédige avec la consigne et affiche le bandeau', async () => {
    api.redigerReponse.mockResolvedValue({ texte: "Bonjour Dominique,\nC'est noté.", modele: 'm', au_nom_de: 'Camille',
      le: '2026-11-27T16:10:00Z' })
    await rendre()
    expect((champ('Répondre à') as HTMLInputElement).value).toBe('dominique@exemple.test')
    expect(hote.textContent).toContain('Répondre — Re: Devis cuisine')
    expect(hote.textContent).toContain('Camille Durand')
    await act(async () => { saisir(champ("Consigne pour l'IA"), 'tutoie-la') })
    await act(async () => { bouton('Rédiger')!.click() })
    expect(api.redigerReponse).toHaveBeenCalledWith('m1', 'tutoie-la')
    expect((champ('Texte de la réponse') as HTMLTextAreaElement).value).toContain('Bonjour Dominique')
    expect(hote.textContent).toContain("Réponse préparée par l'IA locale")
    expect(hote.textContent).toContain('nom de Camille')
    expect(api.envoyerReponse).not.toHaveBeenCalled()
    expect(api.brouillonReponse).not.toHaveBeenCalled()
  })

  it('un texte écrit à la main n’est remplacé qu’avec accord', async () => {
    await rendre()
    await act(async () => { saisir(champ('Texte de la réponse'), 'Mon texte') })
    confirmer.mockResolvedValue(false)
    await act(async () => { bouton('Rédiger')!.click() })
    expect(api.redigerReponse).not.toHaveBeenCalled()
  })

  it('envoie, puis signale le mail traité', async () => {
    api.envoyerReponse.mockResolvedValue({ envoye: true, copie: null, mail: { ...MAIL, statut: 'traite' } })
    const { onFermer, onEnvoye } = await rendre()
    expect(bouton('Envoyer maintenant')!.disabled).toBe(true)   // rien à envoyer tant que le texte est vide
    await act(async () => { saisir(champ('Texte de la réponse'), 'Bonjour,\nOui.') })
    await act(async () => { bouton('Envoyer maintenant')!.click() })
    expect(api.envoyerReponse).toHaveBeenCalledWith('m1', 'dominique@exemple.test', 'Bonjour,\nOui.')
    expect(onEnvoye).toHaveBeenCalledWith(expect.objectContaining({ statut: 'traite' }))
    expect(onFermer).toHaveBeenCalled()
  })

  it('sans serveur d’envoi : seulement le brouillon', async () => {
    api.brouillonReponse.mockResolvedValue({ dossier: 'Drafts' })
    await rendre({ ...PRET, envoi_possible: false })
    expect(bouton('Envoyer maintenant')).toBeUndefined()
    await act(async () => { saisir(champ('Texte de la réponse'), 'Oui.') })
    await act(async () => { bouton('Créer le brouillon')!.click() })
    expect(api.brouillonReponse).toHaveBeenCalledWith('m1', 'dominique@exemple.test', 'Oui.')
    expect(toast.success).toHaveBeenCalledWith('Brouillon déposé dans « Drafts »')
  })
})
