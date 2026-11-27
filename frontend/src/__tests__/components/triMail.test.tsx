/**
 * Tests — tri d'un mail dans le volet de lecture (plan mails-tri-pj, M4). Rendu réel, API simulée, données fictives.
 * La catégorie se corrige dans la liste fermée ; un statut proposé se confirme ou se retire.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ poserCategorie: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import TriMail from '../../components/mails/TriMail'
import type { MailResume } from '../../api'
import { statutAffiche, origineTri, CHOIX_CATEGORIES } from '../../utils/mails'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const mail = (champs: Partial<MailResume> = {}): MailResume => ({
  id: 'm1', compte_id: 'c1', expediteur: 'camille@exemple.test', expediteur_nom: 'Camille', destinataires: null,
  objet: 'On se voit samedi ?', date: null, lu: false, a_pj: false, taille: null, statut: null, statut_par: null,
  statut_le: null, dossier: 'INBOX', indesirable: false, indesirable_par: 'regle', indesirable_raison: null,
  categorie: 'famille', categorie_par: 'ia', tri_raison: "IA locale : question d'une amie", statut_propose: 'a_repondre',
  ...champs,
})

let hote: HTMLDivElement
let racine: Root
const bouton = (texte: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '') === texte)

async function rendre(m: MailResume) {
  const onStatut = vi.fn()
  const onChange = vi.fn()
  await act(async () => { racine.render(<TriMail m={m} onStatut={onStatut} onChange={onChange} />) })
  return { onStatut, onChange }
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  api.poserCategorie.mockReset()
  toast.error.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('TriMail', () => {
  it('montre la proposition et la confirme ou la retire', async () => {
    const { onStatut } = await rendre(mail())
    expect(hote.textContent).toContain('Proposé : À répondre (IA locale)')
    await act(async () => { bouton('Confirmer')!.click() })
    expect(onStatut).toHaveBeenLastCalledWith('m1', 'a_repondre')
    await act(async () => { bouton('Rien à faire')!.click() })
    expect(onStatut).toHaveBeenLastCalledWith('m1', null)
  })

  it('un statut posé à la main fait taire la proposition', async () => {
    await rendre(mail({ statut: 'traite', statut_par: 'Camille' }))
    expect(bouton('Confirmer')).toBeUndefined()
  })

  it('corriger la catégorie appelle le serveur et rend le mail à jour', async () => {
    const r = mail({ categorie: 'ecole', categorie_par: 'utilisateur', statut_propose: null })
    api.poserCategorie.mockResolvedValue(r)
    const { onChange } = await rendre(mail())
    const select = hote.querySelector('select')!
    await act(async () => {
      select.value = 'ecole'
      select.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(api.poserCategorie).toHaveBeenCalledWith('m1', 'ecole')
    expect(onChange).toHaveBeenCalledWith(r)
  })

  it('un mail pas encore trié attend l\'IA locale ; un indésirable n\'est pas trié', async () => {
    await rendre(mail({ categorie: null, categorie_par: null, statut_propose: null }))
    expect(hote.textContent).toContain("En attente de l'IA locale…")
    await rendre(mail({ indesirable: true }))
    expect(hote.textContent).toBe('')
  })
})

describe('utilitaires du tri', () => {
  it('statut affiché : posé, sinon proposé', () => {
    expect(statutAffiche({ statut: 'traite', statut_propose: 'a_traiter' })).toEqual({ statut: 'traite', propose: false })
    expect(statutAffiche({ statut: null, statut_propose: 'a_traiter' })).toEqual({ statut: 'a_traiter', propose: true })
    expect(statutAffiche({ statut: null })).toBeNull()
  })

  it('origine en clair et liste fermée sans « Indésirable »', () => {
    expect(origineTri('ia')).toBe('IA locale')
    expect(origineTri(null)).toBe('')
    expect(CHOIX_CATEGORIES.map(c => c.code)).not.toContain('indesirable')
    expect(CHOIX_CATEGORIES).toHaveLength(12)
  })
})
