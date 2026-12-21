import { describe, expect, it } from 'vitest'
import { TYPE_META, meta } from './typesRessource'

describe('typesRessource', () => {
  it('propose « Site » dans la liste des types', () => {
    expect(Object.keys(TYPE_META)).toContain('site')
    expect(meta('site').label).toBe('Site')
  })
  it('un type inconnu garde son nom', () => {
    expect(meta('truc').label).toBe('truc')
  })
})
