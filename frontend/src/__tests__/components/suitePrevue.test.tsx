/**
 * Tests — suite prévue d'un mail (plan mails-traitement-automatique, étape 1). Rendu réel, données fictives.
 * À blanc, la ligne dit qu'elle montre sans rien faire ; une suite « à décider » porte sa raison et sa confiance.
 */
import { describe, it, expect, beforeEach, afterEach } from 'vitest'

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import SuitePrevue, { PAGE_AIDE_TRAITEMENT, explicationAnnuler, explicationFaire, libelleAnnuler } from '../../components/mails/SuitePrevue'
import type { MailResume, MailSuiteAction } from '../../api'
import { useAuthStore } from '../../stores/authStore'
import { resumeSuite, suiteADecider, ACTIONS_MAIL } from '../../utils/mails'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const action = (champs: Partial<MailSuiteAction>): MailSuiteAction => ({
  id: 'a1', action: 'creer_tache', libelle: 'créer une tâche', cible: null, raison: 'Factures : à payer', confiance: 1,
  etat: 'prevue', mode: 'a_blanc', faite_le: null, annulee_le: null, ...champs,
})
const mail = (suite: MailSuiteAction[], champs: Partial<MailResume> = {}): MailResume => ({
  id: 'm1', compte_id: 'c1', expediteur: 'compta@edf.test', expediteur_nom: 'EDF', destinataires: null, objet: 'Votre facture',
  date: null, lu: false, a_pj: true, taille: null, statut: null, statut_par: null, statut_le: null, dossier: 'INBOX',
  indesirable: false, indesirable_par: 'regle', indesirable_raison: null, categorie: 'factures', categorie_par: 'regle',
  tri_raison: null, statut_propose: 'a_traiter', suite, ...champs,
})

let hote: HTMLDivElement
let racine: Root
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove(); useAuthStore.setState({ wikiUrl: null }) })

describe('SuitePrevue', () => {
  it('à blanc : montre chaque action, sa raison et dit que rien n’est fait', async () => {
    const suite = [action({}), action({ id: 'a2', action: 'ranger_piece', libelle: 'ranger la pièce jointe', cible: 'p1',
      raison: 'cgv.pdf : proposition de rangement peu sûre', confiance: 0.4, etat: 'a_decider' })]
    await act(async () => { racine.render(<SuitePrevue m={mail(suite)} mode="a_blanc" />) })
    const texte = hote.textContent ?? ''
    expect(texte).toContain('Suite prévue')
    expect(texte).toContain("rien n'est fait")
    expect(texte).toContain('créer une tâche')
    expect(texte).toContain('Factures : à payer')
    expect(texte).toContain('à décider')
    expect(texte).toContain('confiance 40 %')
    expect(hote.querySelectorAll('li')).toHaveLength(2)
  })

  it('rien sans suite, ni pour un indésirable', async () => {
    await act(async () => { racine.render(<SuitePrevue m={mail([])} mode="a_blanc" />) })
    expect(hote.textContent).toBe('')
    await act(async () => { racine.render(<SuitePrevue m={mail([action({})], { indesirable: true })} mode="a_blanc" />) })
    expect(hote.textContent).toBe('')
  })

  it('étape 2 : une suite faite porte « Annuler », qui rend l’action ; une prévue non', async () => {
    const faite = action({ id: 'f1', action: 'marquer_traite', libelle: 'marquer traité', etat: 'faite', mode: 'actif',
      faite_le: '2026-12-23T10:00:00Z' })
    const annulees: string[] = []
    await act(async () => {
      racine.render(<SuitePrevue m={mail([faite, action({ id: 'p1', mode: 'actif' })])} mode="actif" onAnnuler={s => annulees.push(s.id)} />)
    })
    const boutons = Array.from(hote.querySelectorAll('button'))
    expect(boutons.map(b => b.textContent?.trim())).toEqual(['Annuler'])
    expect(boutons[0].title).toContain('statut proposé')
    expect(hote.textContent).toContain('faite')
    await act(async () => { boutons[0].click() })
    expect(annulees).toEqual(['f1'])
    // Sans gestionnaire (écran qui ne sait pas annuler) : pas de bouton.
    await act(async () => { racine.render(<SuitePrevue m={mail([faite])} mode="actif" />) })
    expect(hote.querySelectorAll('button')).toHaveLength(0)
  })

  it('actif et suite active : plus la mention « à blanc »', async () => {
    await act(async () => { racine.render(<SuitePrevue m={mail([action({ mode: 'actif' })])} mode="actif" />) })
    expect(hote.textContent).not.toContain("rien n'est fait")
    await act(async () => { racine.render(<SuitePrevue m={mail([action({ mode: 'a_blanc' })])} mode="actif" />) })
    expect(hote.textContent).toContain("rien n'est fait")
  })
})

describe('utils', () => {
  it('résume une suite et repère ce qui attend la personne', () => {
    const suite = [action({}), action({ id: 'a2', action: 'ranger_piece', libelle: '', etat: 'a_decider' })]
    expect(resumeSuite(suite)).toBe('créer une tâche · ranger la pièce jointe ?')
    expect(resumeSuite(undefined)).toBe('')
    expect(suiteADecider(suite)).toBe(true)
    expect(suiteADecider([action({})])).toBe(false)
    expect(Object.keys(ACTIONS_MAIL)).toEqual(['ranger_piece', 'creer_tache', 'proposer_rdv', 'preparer_reponse', 'marquer_traite', 'classer_dossier', 'supprimer', 'supprimer_definitivement', 'archiver_ged', 'desinscrire', 'marquer_indesirable'])
  })

  it('étape 3 : une tâche créée est montrée sous la ligne et se « Refuse »', async () => {
    const faite = action({ id: 't1', action: 'creer_tache', etat: 'faite', mode: 'actif', faite_le: '2026-12-23T10:00:00Z',
      objet: { quoi: 'tache', titre: 'Payer la crèche', date: '2026-12-15', id: 'x' } })
    const refusees: string[] = []
    await act(async () => { racine.render(<SuitePrevue m={mail([faite])} mode="actif" onAnnuler={s => refusees.push(s.id)} />) })
    const texte = hote.textContent ?? ''
    expect(texte).toContain('tâche « Payer la crèche » pour le 15/12/2026')
    const bouton = hote.querySelector('button')!
    expect(bouton.textContent).toContain('Refuser')
    expect(bouton.title).toContain('Supprime la tâche proposée')
    await act(async () => { bouton.click() })
    expect(refusees).toEqual(['t1'])
    expect(explicationAnnuler(action({ action: 'proposer_rdv' }))).toContain('rendez-vous proposé')
    expect(libelleAnnuler(action({ action: 'marquer_traite' }))).toBe('Annuler')
  })

  it('étape 4 : un brouillon préparé montre son aperçu, s’« Ouvre » et s’« Oublie »', async () => {
    const faite = action({ id: 'b1', action: 'preparer_reponse', libelle: 'préparer un brouillon de réponse', etat: 'faite',
      mode: 'actif', faite_le: '2026-12-24T06:00:00Z',
      brouillon: { redige_le: '2026-12-24T06:00:00Z', modele: 'llama3.1:latest', apercu: 'Bonjour, Merci pour l’information…' } })
    const ouverts: string[] = []
    const oublies: string[] = []
    await act(async () => {
      racine.render(<SuitePrevue m={mail([faite])} mode="actif" onAnnuler={s => oublies.push(s.id)} onOuvrirBrouillon={s => ouverts.push(s.id)} />)
    })
    expect(hote.textContent).toContain('brouillon de réponse prêt : « Bonjour, Merci pour l’information… »')
    const boutons = Array.from(hote.querySelectorAll('button'))
    expect(boutons.map(b => b.textContent?.trim())).toEqual(['Ouvrir', 'Oublier'])
    expect(boutons[1].title).toContain('Rien n\'avait été écrit dans la boîte')
    await act(async () => { boutons[0].click() })
    await act(async () => { boutons[1].click() })
    expect(ouverts).toEqual(['b1'])
    expect(oublies).toEqual(['b1'])
    // Sans gestionnaire d'ouverture : l'aperçu reste, le bouton « Ouvrir » non.
    await act(async () => { racine.render(<SuitePrevue m={mail([faite])} mode="actif" onAnnuler={() => undefined} />) })
    expect(Array.from(hote.querySelectorAll('button')).map(b => b.textContent?.trim())).toEqual(['Oublier'])
  })

  it('étape 5 : une suite à décider porte « Faire quand même » et « Ne rien faire »', async () => {
    const douteuse = action({ id: 'd1', action: 'ranger_piece', libelle: 'ranger la pièce jointe', cible: 'p1', etat: 'a_decider',
      mode: 'actif', raison: 'facture.pdf → /Factures — expéditeur jamais validé vers ce dossier par vous', confiance: 0.95 })
    const faites: string[] = []
    const rien: string[] = []
    await act(async () => {
      racine.render(<SuitePrevue m={mail([douteuse, action({ id: 'p2', mode: 'actif' })])} mode="actif"
        onFaire={s => faites.push(s.id)} onAnnuler={s => rien.push(s.id)} />)
    })
    const boutons = Array.from(hote.querySelectorAll('button'))
    expect(boutons.map(b => b.textContent?.trim())).toEqual(['Faire quand même', 'Ne rien faire'])
    expect(boutons[0].title).toContain('votre clic vaut validation')
    await act(async () => { boutons[0].click() })
    await act(async () => { boutons[1].click() })
    expect(faites).toEqual(['d1'])
    expect(rien).toEqual(['d1'])
    expect(explicationFaire(action({ action: 'creer_tache' }))).toContain('boutons Tâche / Rendez-vous')
    // Une suite prévue (pas à décider) n'a aucun bouton.
    await act(async () => { racine.render(<SuitePrevue m={mail([action({ mode: 'actif' })])} mode="actif" onFaire={() => undefined} onAnnuler={() => undefined} />) })
    expect(hote.querySelectorAll('button')).toHaveLength(0)
    // Écrire-boîte, étape 6 : « se désinscrire » (sortie Internet) ne se force pas ici — « Voir Mes abonnements » à la place.
    let ouverts = 0
    const desinscrire = action({ id: 'u1', action: 'desinscrire', libelle: 'se désinscrire', cible: 'news@exemple.test', etat: 'a_decider',
      mode: 'actif', raison: '6 lettres en 60 jours, aucune ouverte — se désinscrire ?', confiance: null })
    await act(async () => {
      racine.render(<SuitePrevue m={mail([desinscrire], { categorie: 'lettres_info' })} mode="actif"
        onFaire={s => faites.push(s.id)} onAnnuler={s => rien.push(s.id)} onOuvrirAbonnements={() => { ouverts += 1 }} />)
    })
    const b6 = Array.from(hote.querySelectorAll('button'))
    expect(b6.map(b => b.textContent?.trim())).toEqual(['Voir Mes abonnements', 'Ne rien faire'])
    expect(b6[0].title).toContain('Internet')
    await act(async () => { b6[0].click() })
    expect(ouverts).toBe(1)
    expect(faites).toEqual(['d1'])
    expect(explicationFaire(action({ action: 'marquer_indesirable' }))).toContain('liste noire')
    expect(explicationAnnuler(action({ action: 'marquer_indesirable' }))).toContain('liste noire')
  })

  it('étape 6 : « Comment ça marche ? » mène à la page d’aide du wiki, par son titre, seulement si un wiki est réglé', async () => {
    await act(async () => { racine.render(<SuitePrevue m={mail([action({})])} mode="a_blanc" />) })
    expect(hote.querySelector('a')).toBeNull()
    useAuthStore.setState({ wikiUrl: 'https://wiki.test/' })
    await act(async () => { racine.render(<SuitePrevue m={mail([action({ id: 'a2' })])} mode="a_blanc" />) })
    const lien = hote.querySelector('a') as HTMLAnchorElement
    expect(lien.textContent?.trim()).toBe('Comment ça marche ?')
    expect(lien.href).toBe(`https://wiki.test/search?term=${encodeURIComponent(`"${PAGE_AIDE_TRAITEMENT}"`)}`)
    expect(lien.target).toBe('_blank')
  })
})
