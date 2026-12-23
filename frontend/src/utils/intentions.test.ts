import { describe, expect, it } from 'vitest'
import { USAGES_NOMMES, aliasIntention, estIntention } from './intentions'

describe('usage confié à l\'AIGUILLEUR', () => {
  it('reconnaît un alias, pas un nom de modèle', () => {
    expect(estIntention('usage:enrichissement')).toBe(true)
    expect(estIntention(' Usage:Rapport ')).toBe(true)
    expect(estIntention('ministral-3:14b')).toBe(false)
    expect(estIntention('usage:')).toBe(false)
    expect(estIntention(undefined)).toBe(false)
  })

  it('fabrique l\'alias d\'un usage', () => {
    expect(aliasIntention('Enrichissement')).toBe('usage:enrichissement')
  })

  it('garde un modèle nommé pour les embeddings et la vision', () => {
    expect(USAGES_NOMMES).toEqual(['embeddings', 'vision'])
  })
})
