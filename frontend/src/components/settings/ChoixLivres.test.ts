import { describe, expect, it } from 'vitest'
import { basculerLivre, livresHorsWiki, nomCanonique } from './ChoixLivres'

describe('ChoixLivres — règles de choix', () => {
  it('coche un livre absent et décoche un livre présent', () => {
    expect(basculerLivre(['NetSight'], 'Sapyn')).toEqual(['NetSight', 'Sapyn'])
    expect(basculerLivre(['NetSight', 'Sapyn'], 'NetSight')).toEqual(['Sapyn'])
  })

  it('ne crée pas de doublon à la casse près', () => {
    expect(basculerLivre(['NetSight'], ' netsight ')).toEqual([])
    expect(basculerLivre([], '   ')).toEqual([])
  })

  it('repère les livres choisis que le wiki ne contient pas', () => {
    expect(livresHorsWiki(['NetSight', 'Nouveau livre'], ['Netsight', 'Sapyn'])).toEqual(['Nouveau livre'])
  })

  it('reprend le nom exact du wiki pour une saisie libre', () => {
    expect(nomCanonique(' netsight ', ['NetSight', 'Sapyn'])).toBe('NetSight')
    expect(nomCanonique(' Inédit ', ['NetSight'])).toBe('Inédit')
  })
})
