import { describe, expect, it } from 'vitest'
import { citer, dateCourte, libelleStatut, lienRepondre, lienTransferer, prefixer, tailleLisible } from './mails'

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

  it('affiche dates et tailles courtes', () => {
    const maintenant = new Date('2026-11-25T15:00:00')
    expect(dateCourte('2026-11-25T09:05:00', maintenant)).toMatch(/09:05/)
    expect(dateCourte('2026-11-20T09:05:00', maintenant)).toMatch(/20 nov/)
    expect(dateCourte(null)).toBe('')
    expect(tailleLisible(512)).toBe('512 o')
    expect(tailleLisible(2048)).toBe('2 Ko')
    expect(tailleLisible(3 * 1024 * 1024)).toBe('3,0 Mo')
  })
})
