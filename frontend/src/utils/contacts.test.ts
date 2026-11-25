import { describe, expect, it } from 'vitest'
import { couleurAvatar, initiales, lienTel, lignes, sousTitre } from './contacts'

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
