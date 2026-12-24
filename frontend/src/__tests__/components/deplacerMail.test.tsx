/**
 * Tests — « Déplacer vers… » (plan mails-ecrire-boite, étape 3) : l'arbre de la boîte, le dossier d'origine et les
 * dossiers sans mails interdits, l'appel à l'API avec les ids et le dossier choisi, le toast et le rappel à la page ;
 * l'erreur du serveur montrée ; plusieurs boîtes refusées. API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ dossiers: vi.fn(), deplacerMails: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (e: unknown, d = 'Erreur') => (e as Error)?.message ?? d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Fenetre', () => ({
  default: ({ titre, children }: { titre: string; children: unknown }) => <div role="dialog" aria-label={titre}>{children as never}</div>,
}))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import DeplacerMail, { estLeDossierDe } from '../../components/mails/DeplacerMail'
import type { MailDossier } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const d = (nom: string, extra: Partial<MailDossier> = {}): MailDossier => ({
  id: `id-${nom}`, compte_id: 'b1', nom, chemin: nom.replace('/', ' / '), libelle: nom.split('/').pop()!,
  parent_nom: nom.includes('/') ? nom.split('/')[0] : null, delimiteur: '/', usage: null, selectionnable: true,
  suivi: false, toujours_suivi: false, rang: 0, nb: 0, non_lus: 0, vu_le: null, ...extra,
})
const DOSSIERS: MailDossier[] = [
  d('INBOX', { usage: 'inbox', suivi: true, toujours_suivi: true, rang: 0 }),
  d('Factures', { rang: 1 }),
  d('Factures/2026', { rang: 2, suivi: true }),
  d('Spam', { usage: 'junk', suivi: true, toujours_suivi: true, rang: 3 }),
  d('Archives', { selectionnable: false, rang: 4 }),
  d('Autre', { compte_id: 'b2', id: 'id-autre', rang: 0 }),
]
const MAIL = { id: 'm1', compte_id: 'b1', dossier: 'INBOX' }

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })
// Un dossier de l'arbre, par son chemin (le titre commence par lui ; le libellé peut être suivi de « non suivi »).
const bouton = (chemin: string) => [...hote.querySelectorAll('button')].find(b => b.getAttribute('title')?.split(' — ')[0] === chemin) as HTMLButtonElement
const boutonCommencant = (texte: string) => [...hote.querySelectorAll('button')].find(b => b.textContent?.trim().startsWith(texte)) as HTMLButtonElement

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(api).forEach(f => f.mockReset())
  Object.values(toast).forEach(f => f.mockReset())
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = async (mails: { id: string; compte_id: string; dossier?: string }[] = [MAIL]) => {
  const onFermer = vi.fn(); const onDeplace = vi.fn()
  await act(async () => { racine.render(<DeplacerMail mails={mails} onFermer={onFermer} onDeplace={onDeplace} />) })
  await attendre()
  return { onFermer, onDeplace }
}

describe('estLeDossierDe', () => {
  it('reconnaît la réception, le Spam et un dossier suivi par son nom serveur', () => {
    expect(estLeDossierDe(DOSSIERS[0], { dossier: 'INBOX' })).toBe(true)
    expect(estLeDossierDe(DOSSIERS[0], {})).toBe(true)
    expect(estLeDossierDe(DOSSIERS[3], { dossier: 'Spam' })).toBe(true)
    expect(estLeDossierDe(DOSSIERS[2], { dossier: 'Factures/2026' })).toBe(true)
    expect(estLeDossierDe(DOSSIERS[1], { dossier: 'Factures/2026' })).toBe(false)
  })
})

describe('DeplacerMail', () => {
  it('montre l’arbre de la boîte seulement, interdit le dossier d’origine et les dossiers sans mails', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    await rendre()
    expect(api.dossiers).toHaveBeenCalledWith('b1')
    expect(hote.textContent).not.toContain('Autre')          // l'autre boîte
    expect(bouton('INBOX').disabled).toBe(true)
    expect(bouton('Archives').disabled).toBe(true)
    expect(bouton('Factures').disabled).toBe(false)
    expect(boutonCommencant('Déplacer').disabled).toBe(true)  // rien de choisi
    expect(hote.textContent).toContain('non suivi')           // Factures n'est pas suivi : dit
  })

  it('déplace vers le dossier choisi, prévient, et rappelle la page puis ferme', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    api.deplacerMails.mockResolvedValue({ deplaces: 2, actions: [], dossier: { ...DOSSIERS[1], suivi: true } })
    const { onFermer, onDeplace } = await rendre([MAIL, { id: 'm2', compte_id: 'b1', dossier: 'Spam' }])
    expect(hote.querySelector('[role="dialog"]')?.getAttribute('aria-label')).toBe('Déplacer 2 mails vers…')
    expect(bouton('INBOX').disabled).toBe(false)              // un seul des deux y est : permis
    await act(async () => { bouton('Factures').click() })
    expect(boutonCommencant('Déplacer').textContent).toContain('« Factures »')
    await act(async () => { boutonCommencant('Déplacer').click() })
    await attendre()
    expect(api.deplacerMails).toHaveBeenCalledWith(['m1', 'm2'], 'id-Factures')
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining('2 mails déplacés vers « Factures »'))
    expect(onDeplace).toHaveBeenCalledWith(expect.objectContaining({ nom: 'Factures' }), 2)
    expect(onFermer).toHaveBeenCalled()
  })

  it('montre l’erreur du serveur et reste ouvert', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    api.deplacerMails.mockRejectedValue(new Error('Le dossier « INBOX » a changé sur le serveur'))
    const { onFermer, onDeplace } = await rendre()
    await act(async () => { bouton('Factures / 2026').click() })
    await act(async () => { boutonCommencant('Déplacer').click() })
    await attendre()
    expect(api.deplacerMails).toHaveBeenCalledWith(['m1'], 'id-Factures/2026')
    expect(toast.error).toHaveBeenCalledWith(expect.stringContaining('a changé'))
    expect(onDeplace).not.toHaveBeenCalled()
    expect(onFermer).not.toHaveBeenCalled()
  })

  it('plusieurs boîtes : refuse et n’appelle rien', async () => {
    api.dossiers.mockResolvedValue(DOSSIERS)
    await rendre([MAIL, { id: 'm9', compte_id: 'b2' }])
    expect(hote.textContent).toContain('plusieurs boîtes')
    expect(boutonCommencant('Déplacer').disabled).toBe(true)
    expect(api.deplacerMails).not.toHaveBeenCalled()
  })
})
