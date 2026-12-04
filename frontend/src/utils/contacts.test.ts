import { describe, expect, it } from 'vitest'
import { champsDepuisInvitation, couleurAvatar, initiales, lienNouveauContact, lienTel, lignes, sousTitre } from './contacts'

describe('écran Contacts', () => {
  it('fait des initiales', () => {
    expect(initiales('Alice Exemple')).toBe('AE')
    expect(initiales('Jean-Pierre de la Fontaine')).toBe('JF')
    expect(initiales('crèche')).toBe('C')
    expect(initiales('')).toBe('?')
    expect(initiales(null)).toBe('?')
  })

  it("prépare un lien d'appel", () => {
    expect(lienTel('+33 6 12-34.56 78')).toBe('tel:+33612345678')
  })

  it('lit une saisie « une valeur par ligne »', () => {
    expect(lignes(' a@exemple.test \n\nA@exemple.test\r\nb@exemple.test')).toEqual(['a@exemple.test', 'b@exemple.test'])
    expect(lignes('')).toEqual([])
  })

  it('garde une couleur stable par nom', () => {
    expect(couleurAvatar('Alice')).toBe(couleurAvatar('Alice'))
    expect(couleurAvatar(undefined)).toMatch(/^bg-/)
  })

  it('choisit le sous-titre de la liste', () => {
    expect(sousTitre({ organisation: 'Mairie', emails: ['a@x'], telephones: [] })).toBe('Mairie')
    expect(sousTitre({ organisation: null, emails: [], telephones: ['06'] })).toBe('06')
    expect(sousTitre({ organisation: null, emails: [], telephones: [] })).toBe('')
  })
})

describe('fiche depuis une invitation', () => {
  it('coupe prénom / nom au premier espace', () => {
    expect(champsDepuisInvitation('  Alix   de la Tour ', 'a@exemple.test'))
      .toEqual({ prenom: 'Alix', nom: 'de la Tour', emails: 'a@exemple.test', telephones: '' })
    expect(champsDepuisInvitation(null, 'a@exemple.test')).toEqual({ prenom: '', nom: '', emails: 'a@exemple.test', telephones: '' })
    expect(champsDepuisInvitation('Dominique', null, ' 06 00 00 00 01 '))
      .toEqual({ prenom: 'Dominique', nom: '', emails: '', telephones: '06 00 00 00 01' })
  })

  it("prépare la fiche d'une personne pas encore dans les contacts", () => {
    expect(lienNouveauContact({ nom: 'Alix Martin', email: null, telephone: '06 00 00 00 01' }))
      .toBe('/contacts?nouveau=1&nom=Alix+Martin&telephone=06+00+00+00+01')
    expect(lienNouveauContact({ nom: ' ', email: 'a@exemple.test' })).toBe('/contacts?nouveau=1&email=a%40exemple.test')
  })
})
