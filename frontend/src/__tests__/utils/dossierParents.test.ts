import { describe, it, expect } from 'vitest'
import { slugDossierParents } from '../../utils/dossierParents'

describe('slugDossierParents', () => {
  it('rend le slug du dossier issu du seed, même renommé', () => {
    expect(slugDossierParents([{ slug: 'x', origine: 'manuel' }, { slug: 'bebe', origine: 'seed:devenir-parent' }])).toBe('bebe')
  })
  it('rend null si le dossier n\'est pas installé ou la liste vide', () => {
    expect(slugDossierParents([{ slug: 'devenir-parent', origine: 'manuel' }])).toBeNull()
    expect(slugDossierParents([])).toBeNull()
  })
})
