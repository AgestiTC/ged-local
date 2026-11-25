/**
 * Tests — utils/themesParametres (tableau de bord de Paramètres regroupé par thème)
 * ================================================================================
 * Le regroupement ne décide que de l'AFFICHAGE : ordre des thèmes, ordre des cartes dans
 * un thème, thèmes vides retirés (recherche), section au thème inconnu jamais perdue.
 */
import { describe, it, expect } from 'vitest'
import { THEMES_PARAMETRES, grouperSections, libelleTheme, type ThemeParametres } from '../../utils/themesParametres'

const s = (id: string, groupe: string) => ({ id, groupe: groupe as ThemeParametres })

describe('THEMES_PARAMETRES', () => {
  it('a 7 thèmes aux ids uniques', () => {
    const ids = THEMES_PARAMETRES.map(t => t.id)
    expect(ids).toHaveLength(7)
    expect(new Set(ids).size).toBe(ids.length)
  })
})

describe('grouperSections', () => {
  it("suit l'ordre des thèmes, pas l'ordre des sections", () => {
    const g = grouperSections([s('a', 'systeme'), s('b', 'documents'), s('c', 'ia')])
    expect(g.map(x => x.theme.id)).toEqual(['documents', 'ia', 'systeme'])
  })

  it("garde l'ordre des sections à l'intérieur d'un thème", () => {
    const g = grouperSections([s('b', 'ia'), s('a', 'ia'), s('c', 'ia')])
    expect(g[0].sections.map(x => x.id)).toEqual(['b', 'a', 'c'])
  })

  it('retire les thèmes sans carte (résultat de recherche)', () => {
    const g = grouperSections([s('mail', 'communication')])
    expect(g).toHaveLength(1)
    expect(g[0].theme.id).toBe('communication')
  })

  it('ne rend rien pour une liste vide', () => {
    expect(grouperSections([])).toEqual([])
  })

  it('ne perd jamais une section au thème inconnu : elle va dans « Autres », en dernier', () => {
    const g = grouperSections([s('x', 'inexistant'), s('a', 'documents')])
    expect(g.map(x => x.theme.id)).toEqual(['documents', 'autres'])
    expect(g[1].sections.map(x => x.id)).toEqual(['x'])
  })
})

describe('libelleTheme', () => {
  it('donne le libellé du thème, « Autres » si inconnu', () => {
    expect(libelleTheme('securite')).toBe('Sécurité & accès')
    expect(libelleTheme('???')).toBe('Autres')
  })
})
