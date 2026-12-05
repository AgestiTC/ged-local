import { describe, expect, it } from 'vitest'
import { formatOctets } from '../../utils/format'

describe('formatOctets', () => {
  it('valeur absente ou non numérique → texte « absent » (défaut « — »)', () => {
    expect(formatOctets(null)).toBe('—')
    expect(formatOctets(undefined)).toBe('—')
    expect(formatOctets(Number.NaN)).toBe('—')
    expect(formatOctets(null, { absent: '' })).toBe('')
  })

  it('zéro et octets bruts', () => {
    expect(formatOctets(0)).toBe('0 o')
    expect(formatOctets(512)).toBe('512 o')
  })

  it('base 1024, virgule, « ,0 » retiré', () => {
    expect(formatOctets(1536)).toBe('1,5 Ko')
    expect(formatOctets(2048)).toBe('2 Ko')
    expect(formatOctets(5 * 1024 ** 2)).toBe('5 Mo')
    expect(formatOctets(3.2 * 1024 ** 4)).toBe('3,2 To')
    expect(formatOctets(1024 ** 2 - 1)).toBe('1024 Ko')
  })

  it('base 1000 pour les modèles IA', () => {
    expect(formatOctets(4_900_000_000, { base: 1000 })).toBe('4,9 Go')
    expect(formatOctets(274_000_000, { base: 1000 })).toBe('274 Mo')
  })
})
