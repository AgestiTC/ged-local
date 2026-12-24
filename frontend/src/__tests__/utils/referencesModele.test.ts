import { describe, expect, it } from 'vitest'
import { referencesModele } from '../../utils/modeles'

describe('referencesModele', () => {
  it('vide quand ni le défaut ni un usage ne nomment le modèle', () => {
    expect(referencesModele('x:1b', { default_model: 'llama3.1:latest', usage_models: '{"chat":"autre"}' })).toEqual([])
    expect(referencesModele('x:1b', {})).toEqual([])
  })

  it('défaut puis usages triés, espaces tolérés', () => {
    const refs = referencesModele('x:1b', { default_model: ' x:1b ', usage_models: '{"vision":"x:1b","rapport":"x:1b","chat":"autre"}' })
    expect(refs).toEqual(['modèle par défaut', 'usage « rapport »', 'usage « vision »'])
  })

  it('un JSON illisible ou non-objet ne plante pas', () => {
    expect(referencesModele('x:1b', { usage_models: '{pas du json' })).toEqual([])
    expect(referencesModele('x:1b', { usage_models: '"x:1b"' })).toEqual([])
    expect(referencesModele('x:1b', { usage_models: '[1]' })).toEqual([])
  })
})
