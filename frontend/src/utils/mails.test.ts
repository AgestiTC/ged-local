import { describe, expect, it } from 'vitest'
import { citer, dateCourte, libelleStatut, lienRepondre, lienTransferer, nomAffiche, pouvoirsBoite, prefixer, remplirModele } from './mails'

describe('écran Mes mails', () => {
  it('dit qui a posé le statut', () => {
    expect(libelleStatut('traite', 'Camille')).toBe('Traité · Camille')
    expect(libelleStatut('a_repondre', null)).toBe('À répondre')
    expect(libelleStatut(null, 'Camille')).toBe('')
    expect(libelleStatut('inconnu', null)).toBe('')
  })

  it("n'empile pas les Re: / Tr:", () => {
    expect(prefixer('Facture', 'Re')).toBe('Re: Facture')
    expect(prefixer('RE: Facture', 'Re')).toBe('RE: Facture')
    expect(prefixer('Fwd: Facture', 'Tr')).toBe('Fwd: Facture')
    expect(prefixer(null, 'Tr')).toBe('Tr:')
  })

  it('cite et plafonne le texte', () => {
    expect(citer('a\nb')).toBe('> a\n> b')
    expect(citer('x'.repeat(5000), 10)).toBe('> ' + 'x'.repeat(10))
  })

  it('prépare les liens de réponse et de transfert', () => {
    const r = lienRepondre('alice@exemple.test', 'Facture', 'Bonjour')
    expect(r.startsWith('mailto:alice%40exemple.test?subject=Re%3A%20Facture&body=')).toBe(true)
    expect(decodeURIComponent(r.split('body=')[1])).toBe('\n\n> Bonjour')
    const t = lienTransferer('Facture', 'Alice <alice@exemple.test>', 'Bonjour')
    expect(t.startsWith('mailto:?subject=Tr%3A%20Facture')).toBe(true)
    expect(decodeURIComponent(t.split('body=')[1])).toContain('De : Alice <alice@exemple.test>')
  })

  it('affiche les dates courtes', () => {
    const maintenant = new Date('2026-11-25T15:00:00')
    expect(dateCourte('2026-11-25T09:05:00', maintenant)).toMatch(/09:05/)
    expect(dateCourte('2026-11-20T09:05:00', maintenant)).toMatch(/20 nov/)
    expect(dateCourte(null)).toBe('')
  })
})

describe('remplirModele (étape 16)', () => {
  const maintenant = new Date(2026, 10, 29)
  it('remplit les marqueurs connus', () => {
    const t = remplirModele('Bonjour [[EXPEDITEUR]], au sujet de « [[OBJET]] » ([[DATE]]). [[PRENOM]] / [[NOM]]',
      { personne: 'Camille Durand', expediteur: 'Dominique Martin <dominique@exemple.test>', objet: 'Re: Devis', maintenant })
    expect(t).toBe('Bonjour Dominique Martin, au sujet de « Devis » (29/11/2026). Camille / Camille Durand')
  })
  it('un marqueur sans valeur disparaît avec son espace', () => {
    expect(remplirModele('Bonjour [[EXPEDITEUR]],', { personne: 'Camille' })).toBe('Bonjour,')
  })
  it('laisse un marqueur inconnu tel quel', () => {
    expect(remplirModele('[[INCONNU]]', { personne: 'Camille' })).toBe('[[INCONNU]]')
  })
  it('adresse seule : prise telle quelle', () => {
    expect(nomAffiche('dominique@exemple.test')).toBe('dominique@exemple.test')
    expect(nomAffiche('"Martin, Dominique" <d@exemple.test>')).toBe('Martin, Dominique')
  })
})

describe('pouvoirsBoite — ce que le droit permet sur une boîte commune', () => {
  it('ma boîte : tout est permis', () => {
    expect(pouvoirsBoite({ droit: 'proprietaire', proprietaire: null })).toMatchObject({ aMoi: true, traiter: true, envoyer: true })
  })
  it('membre en lecture : ni traiter ni envoyer', () => {
    expect(pouvoirsBoite({ droit: 'lecture', proprietaire: 'Camille' })).toMatchObject({ aMoi: false, traiter: false, envoyer: false, proprietaire: 'Camille' })
  })
  it('traitement contient la lecture, envoi contient le traitement', () => {
    expect(pouvoirsBoite({ droit: 'traitement', proprietaire: 'Camille' })).toMatchObject({ traiter: true, envoyer: false })
    expect(pouvoirsBoite({ droit: 'envoi', proprietaire: 'Camille' })).toMatchObject({ traiter: true, envoyer: true, aMoi: false })
  })
  it('boîte inconnue : rien que lire', () => {
    expect(pouvoirsBoite(undefined)).toMatchObject({ aMoi: false, traiter: false, envoyer: false })
  })
})
