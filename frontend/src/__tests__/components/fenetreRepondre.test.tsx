/**
 * Tests — fenêtre de rédaction (plan mails, étapes 16 et 18). Rendu réel, API simulée, données fictives.
 * L'IA rédige sur demande ; rien ne part sans « Créer le brouillon » ou « Envoyer maintenant » ;
 * sans serveur d'envoi, seul le brouillon est proposé. Étape 16 (29/11/2026) : répondre à tous (Cc),
 * transférer (pièces d'origine jointes, pas de texte obligatoire), nouveau mail (boîte, objet), pièces ajoutées.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({
  preparerReponse: vi.fn(), redigerReponse: vi.fn(), brouillonReponse: vi.fn(), envoyerReponse: vi.fn(),
  preparerNouveau: vi.fn(), brouillonNouveau: vi.fn(), envoyerNouveau: vi.fn(), modeles: vi.fn(),
}))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
const confirmer = vi.hoisted(() => vi.fn())
vi.mock('../../api', () => ({ mailApi: api, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: confirmer }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import FenetreRepondre, { type CibleRedaction } from '../../components/mails/FenetreRepondre'
import type { MailResume } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const MAIL = { id: 'm1', objet: 'Devis cuisine', expediteur: 'dominique@exemple.test' } as MailResume
const PRET = {
  mode: 'repondre', a: 'dominique@exemple.test', cc: '', objet: 'Re: Devis cuisine', pieces_origine: [],
  personne: 'Camille', signature: 'Camille Durand',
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

async function rendre(pret: object = PRET, cible: CibleRedaction = { mode: 'repondre', mail: MAIL }) {
  api.preparerReponse.mockResolvedValue(pret)
  api.preparerNouveau.mockResolvedValue(pret)
  const onFermer = vi.fn()
  const onEnvoye = vi.fn()
  await act(async () => { racine.render(<FenetreRepondre cible={cible} onFermer={onFermer} onEnvoye={onEnvoye} />) })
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
    expect(api.preparerReponse).toHaveBeenCalledWith('m1', 'repondre')
    expect((champ('Destinataires') as HTMLInputElement).value).toBe('dominique@exemple.test')
    expect(hote.textContent).toContain('Répondre — Re: Devis cuisine')
    expect(hote.textContent).toContain('Camille Durand')
    await act(async () => { saisir(champ("Consigne pour l'IA"), 'tutoie-la') })
    await act(async () => { bouton('Rédiger')!.click() })
    expect(api.redigerReponse).toHaveBeenCalledWith('m1', 'tutoie-la')
    expect((champ('Texte du mail') as HTMLTextAreaElement).value).toContain('Bonjour Dominique')
    expect(hote.textContent).toContain("Réponse préparée par l'IA locale")
    expect(hote.textContent).toContain('nom de Camille')
    expect(api.envoyerReponse).not.toHaveBeenCalled()
    expect(api.brouillonReponse).not.toHaveBeenCalled()
  })

  it('un texte écrit à la main n’est remplacé qu’avec accord', async () => {
    await rendre()
    await act(async () => { saisir(champ('Texte du mail'), 'Mon texte') })
    confirmer.mockResolvedValue(false)
    await act(async () => { bouton('Rédiger')!.click() })
    expect(api.redigerReponse).not.toHaveBeenCalled()
  })

  it('rien d’écrit : se ferme sans question', async () => {
    const { onFermer } = await rendre()
    await act(async () => { bouton('Annuler')!.click() })
    expect(confirmer).not.toHaveBeenCalled()
    expect(onFermer).toHaveBeenCalledOnce()
  })

  it('mail commencé : demande avant de l’abandonner, une seule fois par geste', async () => {
    const { onFermer } = await rendre()
    await act(async () => { saisir(champ('Texte du mail'), 'Mon texte') })
    confirmer.mockResolvedValue(false)
    await act(async () => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })) })
    expect(confirmer).toHaveBeenCalledOnce()
    expect(confirmer.mock.calls[0][0]).toContain('Abandonner ce mail ?')
    expect(onFermer).not.toHaveBeenCalled()
    expect((champ('Texte du mail') as HTMLTextAreaElement).value).toBe('Mon texte')
    confirmer.mockResolvedValue(true)
    await act(async () => { bouton('Annuler')!.click() })
    expect(onFermer).toHaveBeenCalledOnce()
  })

  it('envoie, puis signale le mail traité', async () => {
    api.envoyerReponse.mockResolvedValue({ envoye: true, copie: null, mail: { ...MAIL, statut: 'traite' } })
    const { onFermer, onEnvoye } = await rendre()
    expect(bouton('Envoyer maintenant')!.disabled).toBe(true)   // rien à envoyer tant que le texte est vide
    await act(async () => { saisir(champ('Texte du mail'), 'Bonjour,\nOui.') })
    await act(async () => { bouton('Envoyer maintenant')!.click() })
    expect(api.envoyerReponse).toHaveBeenCalledWith('m1', expect.objectContaining({
      a: 'dominique@exemple.test', texte: 'Bonjour,\nOui.', objet: 'Re: Devis cuisine', mode: 'repondre', fichiers: [] }))
    expect(onEnvoye).toHaveBeenCalledWith(expect.objectContaining({ statut: 'traite' }))
    expect(onFermer).toHaveBeenCalled()
  })

  it('sans serveur d’envoi : seulement le brouillon', async () => {
    api.brouillonReponse.mockResolvedValue({ dossier: 'Drafts' })
    await rendre({ ...PRET, envoi_possible: false })
    expect(bouton('Envoyer maintenant')).toBeUndefined()
    await act(async () => { saisir(champ('Texte du mail'), 'Oui.') })
    await act(async () => { bouton('Créer le brouillon')!.click() })
    expect(api.brouillonReponse).toHaveBeenCalledWith('m1', expect.objectContaining({ texte: 'Oui.' }))
    expect(toast.success).toHaveBeenCalledWith('Brouillon déposé dans « Drafts »')
  })

  it('répondre à tous : la copie est pré-remplie', async () => {
    await rendre({ ...PRET, mode: 'tous', cc: 'sacha@exemple.test' }, { mode: 'tous', mail: MAIL })
    expect(api.preparerReponse).toHaveBeenCalledWith('m1', 'tous')
    expect((champ('Copie à') as HTMLInputElement).value).toBe('sacha@exemple.test')
    expect(hote.textContent).toContain('Répondre à tous')
  })

  it('transférer : sans IA, sans texte obligatoire, pièces d’origine jointes (décochables)', async () => {
    api.envoyerReponse.mockResolvedValue({ envoye: true, copie: null, mail: MAIL })
    await rendre({ ...PRET, mode: 'transferer', a: '', objet: 'Tr: Devis cuisine',
      pieces_origine: [{ nom: 'devis.pdf', taille: 2048 }] }, { mode: 'transferer', mail: MAIL })
    expect(champ("Consigne pour l'IA")).toBeNull()
    expect(hote.textContent).toContain('devis.pdf (2 Ko)')
    expect(bouton('Envoyer maintenant')!.disabled).toBe(true)          // pas encore de destinataire
    await act(async () => { saisir(champ('Destinataires'), 'sacha@exemple.test') })
    expect(bouton('Envoyer maintenant')!.disabled).toBe(false)         // texte vide : permis pour un transfert
    const caseOrigine = hote.querySelector('input[type="checkbox"]') as HTMLInputElement
    await act(async () => { caseOrigine.click() })
    await act(async () => { bouton('Envoyer maintenant')!.click() })
    expect(api.envoyerReponse).toHaveBeenCalledWith('m1', expect.objectContaining({
      mode: 'transferer', a: 'sacha@exemple.test', objet: 'Tr: Devis cuisine', garder_pj: false }))
    expect(toast.success).toHaveBeenCalledWith('Mail transféré')
  })

  it('nouveau mail : choix de la boîte, objet exigé, envoi depuis la boîte choisie', async () => {
    api.envoyerNouveau.mockResolvedValue({ envoye: true, copie: 'Sent' })
    const comptes = [{ id: 'c1', libelle: 'Perso', adresse: 'camille@exemple.test' },
      { id: 'c2', libelle: 'Pro', adresse: 'camille@pro.test' }]
    await rendre({ ...PRET, mode: 'nouveau', a: '', objet: '' }, { mode: 'nouveau', comptes, compteId: 'c2' })
    expect(api.preparerNouveau).toHaveBeenCalledWith('c2')
    expect((champ("Boîte d'envoi") as unknown as HTMLSelectElement).value).toBe('c2')
    await act(async () => { saisir(champ('Destinataires'), 'dominique@exemple.test') })
    await act(async () => { saisir(champ('Texte du mail'), 'Bonjour') })
    expect(bouton('Envoyer maintenant')!.disabled).toBe(true)          // sans objet
    await act(async () => { saisir(champ('Objet'), 'Facture') })
    await act(async () => { bouton('Envoyer maintenant')!.click() })
    expect(api.envoyerNouveau).toHaveBeenCalledWith('c2', expect.objectContaining({
      mode: 'nouveau', objet: 'Facture', a: 'dominique@exemple.test' }))
    expect(toast.success).toHaveBeenCalledWith('Mail envoyé')
  })

  it('pièces ajoutées : listées, retirables, plus de 10 Mo refusés', async () => {
    await rendre()
    const entree = hote.querySelector('input[type="file"]') as HTMLInputElement
    const lourd = new File(['x'], 'gros.zip')
    Object.defineProperty(lourd, 'size', { value: 11 * 1024 * 1024 })
    await act(async () => {
      Object.defineProperty(entree, 'files', { value: [new File(['abc'], 'note.txt'), lourd], configurable: true })
      entree.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(hote.textContent).toContain('note.txt')
    expect(hote.textContent).toContain('au plus 10 Mo depuis le poste')
    await act(async () => { saisir(champ('Texte du mail'), 'Oui.') })
    expect(bouton('Envoyer maintenant')!.disabled).toBe(true)
    await act(async () => { (hote.querySelector('[aria-label="Retirer gros.zip"]') as HTMLButtonElement).click() })
    expect(bouton('Envoyer maintenant')!.disabled).toBe(false)
  })
})

describe('FenetreRepondre — modèles (étape 16)', () => {
  const MODELES = { marqueurs: [], modeles: [
    { id: 'defaut:remerciement', cle_defaut: 'remerciement', a_moi: false, modifie: false, nom: 'Remerciement',
      objet: '', texte: 'Bonjour [[EXPEDITEUR]],\nMerci.', defaut: null },
    { id: 'u1', cle_defaut: null, a_moi: true, modifie: false, nom: 'Devis', objet: 'Votre devis [[DATE]]',
      texte: 'Bonjour [[EXPEDITEUR]], voici le devis. [[PRENOM]]', defaut: null },
  ] }
  const choisir = async (id: string) => {
    const s = champ('Insérer un modèle') as unknown as HTMLSelectElement
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')!.set!.call(s, id)
      s.dispatchEvent(new Event('change', { bubbles: true }))
    })
  }

  it('sans modèles chargés : pas de choix', async () => {
    api.modeles.mockRejectedValue(new Error('hors ligne'))
    await rendre()
    expect(champ('Insérer un modèle')).toBeNull()
  })

  it('insère un modèle en remplissant les marqueurs, sans toucher l’objet d’une réponse', async () => {
    api.modeles.mockResolvedValue(MODELES)
    await rendre(PRET, { mode: 'repondre', mail: { ...MAIL, expediteur_nom: 'Dominique Martin' } as MailResume })
    await choisir('u1')
    expect((champ('Texte du mail') as HTMLTextAreaElement).value).toBe('Bonjour Dominique Martin, voici le devis. Camille')
    expect((champ('Objet') as HTMLInputElement).value).toBe('Re: Devis cuisine')
  })

  it('nouveau mail : l’objet du modèle remplit un objet vide ; un texte écrit n’est remplacé qu’avec accord', async () => {
    api.modeles.mockResolvedValue(MODELES)
    await rendre({ ...PRET, mode: 'nouveau', a: '', objet: '' },
      { mode: 'nouveau', comptes: [{ id: 'c1', libelle: 'Perso', adresse: 'camille@exemple.test' }] })
    await act(async () => { saisir(champ('Texte du mail'), 'Mon texte') })
    confirmer.mockResolvedValue(false)
    await choisir('defaut:remerciement')
    expect((champ('Texte du mail') as HTMLTextAreaElement).value).toBe('Mon texte')
    confirmer.mockResolvedValue(true)
    await choisir('u1')
    expect((champ('Texte du mail') as HTMLTextAreaElement).value).toBe('Bonjour, voici le devis. Camille')
    expect((champ('Objet') as HTMLInputElement).value).toMatch(/^Votre devis \d{2}\/\d{2}\/\d{4}$/)
  })
})
