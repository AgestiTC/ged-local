/**
 * Tests — bandeau « Indésirable — pourquoi » (plan mails-tri-pj, M2). Rendu réel, API simulée, données fictives.
 * Le verdict et sa raison sont dits ; les gestes posent la liste blanche ou noire de l'expéditeur.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ jugerIndesirable: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import BandeauIndesirable from '../../components/mails/BandeauIndesirable'
import type { MailResume } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const mail = (champs: Partial<MailResume> = {}): MailResume => ({
  id: 'm1', compte_id: 'c1', expediteur: 'promo@exemple.test', expediteur_nom: 'Promo', destinataires: null,
  objet: 'Gagnez', date: null, lu: false, a_pj: false, taille: null, statut: null, statut_par: null, statut_le: null,
  dossier: 'INBOX', indesirable: null, indesirable_par: null, indesirable_raison: null, ...champs,
})

let hote: HTMLDivElement
let racine: Root
const boutons = () => Array.from(hote.querySelectorAll('button')).map(b => b.textContent ?? '')
const bouton = (texte: string) => Array.from(hote.querySelectorAll('button')).find(b => (b.textContent ?? '') === texte)!

async function rendre(m: MailResume, onChange = vi.fn()) {
  await act(async () => { racine.render(<BandeauIndesirable m={m} onChange={onChange} />) })
  return onChange
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  api.jugerIndesirable.mockReset()
  toast.success.mockReset()
  toast.error.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('BandeauIndesirable', () => {
  it('dit le verdict, sa raison, et propose les deux gestes', async () => {
    await rendre(mail({ indesirable: true, indesirable_par: 'regle', indesirable_raison: 'marqué comme spam par le serveur (X-Spam-Flag)' }))
    expect(hote.textContent).toContain('Indésirable — marqué comme spam par le serveur (X-Spam-Flag)')
    expect(boutons()).toEqual(["Ce n'est pas indésirable", 'Toujours indésirable'])
  })

  it('« Ce n\'est pas indésirable » pose la liste blanche et rafraîchit', async () => {
    api.jugerIndesirable.mockResolvedValue({ liste: 'blanche', motif: 'promo@exemple.test', rejuges: 2 })
    const onChange = await rendre(mail({ indesirable: true, indesirable_par: 'ia' }))
    await act(async () => { bouton("Ce n'est pas indésirable").click() })
    expect(api.jugerIndesirable).toHaveBeenCalledWith('m1', false)
    expect(toast.success).toHaveBeenCalledWith('promo@exemple.test ne sera plus jamais indésirable — 2 autres mails rejugés')
    expect(onChange).toHaveBeenCalledTimes(1)
  })

  it('un douteux attend l\'IA locale mais se tranche à la main', async () => {
    api.jugerIndesirable.mockResolvedValue({ liste: 'noire', motif: 'promo@exemple.test', rejuges: 0 })
    await rendre(mail({ indesirable_par: 'douteux', indesirable_raison: 'SPF en échec (softfail)' }))
    expect(hote.textContent).toContain("À vérifier — SPF en échec (softfail) ; l'IA locale va trancher.")
    await act(async () => { bouton('Toujours indésirable').click() })
    expect(api.jugerIndesirable).toHaveBeenCalledWith('m1', true)
    expect(toast.success).toHaveBeenCalledWith('promo@exemple.test sera toujours indésirable')
  })

  it('un mail sain sorti du Spam du fournisseur le dit, sans rien déplacer', async () => {
    await rendre(mail({ dossier: 'Spam', indesirable: false, indesirable_par: 'regle', indesirable_raison: 'liste blanche (promo@exemple.test)' }))
    expect(hote.textContent).toContain('Rangé en Spam par votre fournisseur, gardé ici (liste blanche (promo@exemple.test)).')
    expect(boutons()).toEqual(['Toujours indésirable'])
  })

  it('une erreur du serveur est dite, rien n\'est rafraîchi', async () => {
    api.jugerIndesirable.mockRejectedValue(new Error('x'))
    const onChange = await rendre(mail({ indesirable: true, indesirable_par: 'regle' }))
    await act(async () => { bouton('Toujours indésirable').click() })
    expect(toast.error).toHaveBeenCalledTimes(1)
    expect(onChange).not.toHaveBeenCalled()
  })
})
