import { describe, expect, it } from 'vitest'
import { prenomOuRole } from '../../components/dossiers/CongesNaissance'

/** Congés de naissance (25/12/2026) : le prénom renseigné remplace le rôle, un prénom vide ne le remplace pas. */
describe('prenomOuRole', () => {
  it('rend le prénom quand il est renseigné', () => {
    expect(prenomOuRole({ prenom: 'Marie-Laure' }, 'Mère')).toBe('Marie-Laure')
  })
  it('revient au rôle sans prénom, ou avec un prénom vide', () => {
    expect(prenomOuRole({}, 'Co-parent')).toBe('Co-parent')
    expect(prenomOuRole({ prenom: '   ' }, 'Co-parent')).toBe('Co-parent')
    expect(prenomOuRole({ prenom: null }, 'Mère')).toBe('Mère')
  })
})
