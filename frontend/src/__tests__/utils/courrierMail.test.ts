// Tuile « Courrier / mail » : le texte rédigé (Markdown) préparé pour la messagerie (mailto:).
import { describe, expect, it } from 'vitest'
import { lienMailto, partiesMail, texteBrut } from '../../utils/courrier'

describe('texteBrut', () => {
  it('retire gras, titres et citations, garde les paragraphes', () => {
    expect(texteBrut('# Demande\n\n**Madame**,\n\n> Corps du texte.\n\n\n\nCordialement'))
      .toBe('Demande\n\nMadame,\n\nCorps du texte.\n\nCordialement')
  })
})

describe('partiesMail', () => {
  it('sort la ligne « Objet : » du corps', () => {
    expect(partiesMail('**Objet :** Aménagement d’horaires\n\nMadame,\n\nMerci.', 'saisi'))
      .toEqual({ objet: 'Aménagement d’horaires', corps: 'Madame,\n\nMerci.' })
  })
  it('sans ligne d’objet, garde l’objet saisi', () => {
    expect(partiesMail('Bonjour,\n\nMerci.', ' Relance ')).toEqual({ objet: 'Relance', corps: 'Bonjour,\n\nMerci.' })
  })
})

describe('lienMailto', () => {
  it('encode objet et corps, sans destinataire imposé', () => {
    const lien = lienMailto('Objet : Congé & horaires\n\nBonjour,\nMerci.')
    expect(lien.startsWith('mailto:?subject=Cong%C3%A9%20%26%20horaires&body=')).toBe(true)
    expect(decodeURIComponent(lien.split('body=')[1])).toBe('Bonjour,\nMerci.')
  })
  it('texte vide → simple mailto:', () => {
    expect(lienMailto('')).toBe('mailto:')
  })
})
