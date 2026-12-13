/** Tests — les différences proposées par l'IA sur une note : tout refuser = l'original, tout accepter = la proposition. */
import { describe, it, expect } from 'vitest'
import { appliquer, comparer, commeLaPremiere } from '../../utils/differences'

const tous = (m: ReturnType<typeof comparer>) => new Set(m.map((_, i) => i))

describe('comparer', () => {
  it.each([
    ['Réunon mardi', 'Réunion mardi'], ['', 'abc'], ['abc', ''], ['a b c', 'a c'],
    ['- pain\n- lait  demi', '- pain\n- lait demi\n- œufs'], ['un deux trois', 'quatre cinq'], ['x\n\ny', 'x\ny'],
  ])('« %s » ↔ « %s »', (a, b) => {
    const m = comparer(a, b)
    expect(appliquer(m, new Set())).toBe(a)
    expect(appliquer(m, tous(m))).toBe(b)
  })

  it('isole chaque mot changé', () => {
    const m = comparer('Réunon mardi avec le plombler', 'Réunion mardi avec le plombier')
    expect(m.filter(x => x.type === 'change')).toEqual([
      { type: 'change', avant: 'Réunon', apres: 'Réunion' }, { type: 'change', avant: 'plombler', apres: 'plombier' }])
    expect(appliquer(m, new Set([0]))).toBe('Réunion mardi avec le plombler')
  })

  it('des mots voisins changés forment une seule différence, pas au-delà d\'une ligne', () => {
    expect(comparer('a b', 'c d').filter(x => x.type === 'change')).toHaveLength(1)
    expect(comparer('a\nb', 'c\nd').filter(x => x.type === 'change')).toHaveLength(2)
  })

  it('textes identiques : rien ; textes énormes et différents : une seule différence', () => {
    expect(comparer('a b', 'a b')).toEqual([{ type: 'egal', texte: 'a b' }])
    const m = comparer(Array(3000).fill('a').join(' '), Array(3000).fill('b').join(' ').replace(/ /g, '  '))
    expect(m).toHaveLength(1)
  })
})

describe('commeLaPremiere', () => {
  it('retire la mise en forme que la première lecture n\'a pas', () => {
    expect(commeLaPremiere('- L’artisan veut la **chaux**\n  - contrat 77', "L'artisan veut la chaux\ncontrat 71")).toBe("L'artisan veut la chaux\ncontrat 77")
  })
  it('garde les tirets et le signe moins quand ils y sont déjà', () => {
    expect(commeLaPremiere('- pain\n- sel', '- pain\n- miel')).toBe('- pain\n- sel')
    expect(commeLaPremiere('-5 degrés', 'froid')).toBe('-5 degrés')
  })
})
